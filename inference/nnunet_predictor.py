from __future__ import annotations

import time
from inspect import signature
from types import SimpleNamespace
from typing import Callable

import numpy as np

from core.config import RESENC_UNET_MODEL_IDS, ModelConfig
from core.device import configure_determinism
from core.nifti_io import NiftiVolume
from inference.base_predictor import BasePredictor, PredictionResult, ProgressCallback


class NNUNetPredictor(BasePredictor):
    """Inference from models/final_{model}.pt without an nnU-Net results folder."""

    def __init__(self, config: ModelConfig, device: str, *, include_mask: bool = True,
                 wait_if_paused: Callable[[], None] | None = None):
        self.config = config
        self.device = device
        self.include_mask = include_mask
        self.wait_if_paused = wait_if_paused

    def predict(self, volume: NiftiVolume, progress: ProgressCallback | None = None) -> PredictionResult:
        missing = self.config.missing_artifacts()
        if missing:
            raise FileNotFoundError("Missing checkpoint:\n- " + "\n- ".join(missing))

        try:
            import torch
            from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor as SlidingWindowPredictor
        except ImportError as exc:
            raise RuntimeError("Compatible nnunetv2 and PyTorch installations are required.") from exc

        configure_determinism()
        callback = progress or (lambda *_: None)
        started = time.perf_counter()

        callback(0.01, f"Loading checkpoint {self.config.model_path.name}")
        checkpoint = torch.load(self.config.model_path, map_location="cpu", weights_only=False)
        checkpoint_config, state_dict = _validate_checkpoint(checkpoint, self.config.model_id)

        callback(0.05, f"Building {checkpoint_config['model']['display_name']} architecture")
        if self.config.model_id == "swinunetr" and self.device == "cuda" and torch.cuda.get_device_capability()[0] >= 8:
            network = _build_network(checkpoint_config, accelerated=True)
        else:
            network = _build_network(checkpoint_config)
        callback(0.08, "Loading model weights")
        try:
            network.load_state_dict(state_dict, strict=True)
        except RuntimeError as exc:
            raise RuntimeError(
                f"Weights in {self.config.model_path.name} do not match the declared architecture."
            ) from exc
        del state_dict, checkpoint

        callback(0.12, "Preprocessing CTA using checkpoint metadata")
        data, properties = _preprocess(volume, checkpoint_config)

        inference_config = checkpoint_config["inference"]
        patch_size = tuple(int(v) for v in inference_config["patch_size"])
        predictor = SlidingWindowPredictor(
            tile_step_size=float(inference_config.get("step_size", 0.5)),
            use_gaussian=str(inference_config.get("blending", "gaussian")).lower() == "gaussian",
            use_mirroring=bool(inference_config.get("tta", False)),
            perform_everything_on_device=self.device == "cuda",
            device=torch.device(self.device),
            verbose=False,
            verbose_preprocessing=False,
            allow_tqdm=False,
        )
        predictor.network = network
        predictor.configuration_manager = SimpleNamespace(patch_size=patch_size)
        predictor.label_manager = SimpleNamespace(
            num_segmentation_heads=int(checkpoint_config["data"].get("classes", 2))
        )
        predictor.allowed_mirroring_axes = tuple(
            int(v) for v in checkpoint_config.get("augmentation", {}).get("mirror_axes", (0, 1, 2))
        )

        original_sliding_window = predictor._internal_predict_sliding_window_return_logits
        original_patch_predict = predictor._internal_maybe_mirror_and_predict
        completed_patches = 0
        total_patches = 0
        last_reported_percent = 25
        last_attempt_percent = 25
        retrying = False

        def run_sliding_window(data, slicers, do_on_device=True):
            nonlocal completed_patches, total_patches, last_attempt_percent, retrying
            # nnU-Net can restart the patch loop using CPU accumulation.
            if total_patches:
                retrying = True
                callback(last_reported_percent / 100, "Retrying inference with CPU accumulation")
            completed_patches = 0
            total_patches = len(slicers)
            last_attempt_percent = 25
            return original_sliding_window(data, slicers, do_on_device)

        def predict_patch_with_progress(patch):
            nonlocal completed_patches, last_reported_percent, last_attempt_percent
            if self.wait_if_paused is not None:
                self.wait_if_paused()
            result = original_patch_predict(patch)
            completed_patches += 1
            if completed_patches == 1 and not retrying:
                callback(last_reported_percent / 100, f"First inference patch processed (1/{total_patches})")
            percent = 25 + 55 * completed_patches // total_patches
            if percent > last_attempt_percent:
                last_attempt_percent = percent
                last_reported_percent = max(percent, last_reported_percent)
                stage = "CPU accumulation retry" if retrying else "Inference patches"
                callback(
                    last_reported_percent / 100, f"{stage}: {completed_patches}/{total_patches}",
                )
            return result

        predictor._internal_predict_sliding_window_return_logits = run_sliding_window
        predictor._internal_maybe_mirror_and_predict = predict_patch_with_progress

        callback(0.20, f"Preparing network on {self.device.upper()}")
        if self.device == "cuda":
            predictor.network = network.to(predictor.device)
        callback(0.25, f"Starting sliding-window inference, patch={patch_size}")
        try:
            with torch.inference_mode():
                logits = predictor.predict_sliding_window_return_logits(torch.from_numpy(data))
        finally:
            del predictor._internal_predict_sliding_window_return_logits
            del predictor._internal_maybe_mirror_and_predict
            del original_sliding_window, original_patch_predict

        del data, predictor, network
        callback(0.82, "Restoring prediction to the source CTA geometry")
        probability = _restore_prediction(logits, properties)
        del logits
        mask = np.empty(probability.shape, dtype=np.uint8) if self.include_mask else None
        if mask is not None:
            np.greater_equal(probability, 0.5, out=mask)
        if self.device == "cuda":
            torch.cuda.empty_cache()

        callback(1.0, "Inference completed")
        return PredictionResult(mask, volume.affine.copy(), probability, {
            "model": checkpoint_config["model"]["display_name"],
            "model_id": self.config.model_id,
            "checkpoint": self.config.model_path.name,
            "epoch": int(checkpoint_config.get("epoch", 0)),
            "threshold": float(inference_config.get("threshold", self.config.threshold)),
            "device": self.device,
            "elapsed_seconds": time.perf_counter() - started,
        })


def _validate_checkpoint(checkpoint: object, requested_model_id: str):
    if not isinstance(checkpoint, dict):
        raise RuntimeError("Checkpoint must be a dictionary.")
    if not isinstance(checkpoint.get("config"), dict):
        raise RuntimeError("Checkpoint is missing config.")
    if not isinstance(checkpoint.get("model_state"), dict):
        raise RuntimeError("Checkpoint is missing model_state.")

    config = dict(checkpoint["config"])
    config["epoch"] = checkpoint.get("epoch", 0)
    required = ("preprocessing", "inference", "model", "data")
    missing = [key for key in required if not isinstance(config.get(key), dict)]
    if missing:
        raise RuntimeError("Checkpoint is missing configuration sections: " + ", ".join(missing))

    checkpoint_model_id = str(config["model"].get("id", "")).lower()
    accepted_ids = RESENC_UNET_MODEL_IDS if requested_model_id in RESENC_UNET_MODEL_IDS else {requested_model_id}
    if checkpoint_model_id not in accepted_ids:
        raise RuntimeError(
            f"Checkpoint model {checkpoint_model_id!r} does not match {requested_model_id!r}."
        )
    state_dict = checkpoint["model_state"]
    if checkpoint_model_id == "swinunetr":
        # The training wrapper adds auxiliary heads, while inference uses the main MONAI output.
        state_dict = {key.removeprefix("network."): value for key, value in state_dict.items()
                      if not key.startswith("aux_dec")}
    return config, state_dict


def _build_network(config: dict, *, accelerated: bool = False):
    import torch
    from dynamic_network_architectures.architectures.unet import PlainConvUNet, ResidualEncoderUNet

    model_config = config["model"]
    model_id = str(model_config["id"]).lower()
    input_channels = int(config["data"].get("input_channels", 1))
    classes = int(config["data"].get("classes", 2))
    if model_id == "swinunetr":
        try:
            from monai.networks.nets import SwinUNETR
        except ImportError as exc:
            raise RuntimeError("SwinUNETR requires MONAI. Install the project dependencies.") from exc
        options = {}
        if accelerated and "use_flash_attention" in signature(SwinUNETR).parameters:
            options["use_flash_attention"] = True
        return SwinUNETR(in_channels=input_channels, out_channels=classes,
                         feature_size=int(model_config["feature_size"]),
                         depths=tuple(model_config["depths"]), num_heads=tuple(model_config["num_heads"]), **options)
    if model_id == "segnet":
        from inference.segnet import SegNet3D

        return SegNet3D(input_channels, classes, tuple(model_config["features_per_stage"]),
                        tuple(model_config["convs_per_stage"]))
    features = tuple(int(v) for v in model_config.get(
        "features_per_stage", (32, 64, 128, 256, 320, 320)
    ))
    n_stages = len(features)
    common = {
        "input_channels": input_channels,
        "n_stages": n_stages,
        "features_per_stage": features,
        "conv_op": torch.nn.Conv3d,
        "kernel_sizes": ((3, 3, 3),) * n_stages,
        "strides": ((1, 1, 1),) + ((2, 2, 2),) * (n_stages - 1),
        "num_classes": classes,
        "conv_bias": True,
        "norm_op": torch.nn.InstanceNorm3d,
        "norm_op_kwargs": {"eps": 1e-5, "affine": True},
        "dropout_op": None,
        "dropout_op_kwargs": None,
        "nonlin": torch.nn.LeakyReLU,
        "nonlin_kwargs": {"inplace": True},
        "deep_supervision": False,
    }
    if model_id in RESENC_UNET_MODEL_IDS:
        return ResidualEncoderUNet(
            **common,
            n_blocks_per_stage=(1, 3, 4, 6, 6, 6)[:n_stages],
            n_conv_per_stage_decoder=(1,) * (n_stages - 1),
        )
    if model_id == "unet":
        encoder_convs = tuple(int(v) for v in model_config.get("n_conv_per_stage", (2,) * n_stages))
        decoder_convs = tuple(
            int(v) for v in model_config.get("n_conv_per_stage_decoder", (2,) * (n_stages - 1))
        )
        return PlainConvUNet(
            **common,
            n_conv_per_stage=encoder_convs,
            n_conv_per_stage_decoder=decoder_convs,
        )
    raise RuntimeError(f"Unsupported model architecture: {model_id}")


def _preprocess(volume: NiftiVolume, config: dict):
    from nnunetv2.preprocessing.cropping.cropping import crop_to_nonzero
    from nnunetv2.preprocessing.resampling.default_resampling import (
        compute_new_shape,
        determine_do_sep_z_and_axis,
        resample_data_or_seg_to_shape,
    )

    preprocessing = config["preprocessing"]
    transpose = tuple(int(v) for v in preprocessing.get("transpose", (0, 1, 2)))
    if sorted(transpose) != [0, 1, 2]:
        raise RuntimeError(f"Invalid transpose: {transpose}")

    data = np.asarray(volume.data)[None]
    data = data.transpose((0, *(axis + 1 for axis in transpose)))
    original_spacing = tuple(float(volume.spacing[axis]) for axis in transpose)
    shape_before_cropping = tuple(int(v) for v in data.shape[1:])
    is_swin = config.get("model", {}).get("id") == "swinunetr"
    if is_swin:
        from acvl_utils.cropping_and_padding.bounding_boxes import get_bbox_from_mask

        # Filling holes does not change the outer box. Only the cropped intensities are needed.
        bbox = get_bbox_from_mask(data[0])
        data = data[(slice(None), *(slice(start, stop) for start, stop in bbox))]
    else:
        data, _, bbox = crop_to_nonzero(data)
    # Normalize an owned cropped buffer; source CTA may be a read-only memory map.
    data = np.array(data, dtype=np.float32, copy=True)
    cropped_shape = tuple(int(v) for v in data.shape[1:])

    lower, upper = (float(v) for v in preprocessing["clip"])
    mean = float(preprocessing["mean"])
    std = max(float(preprocessing["std"]), 1e-8)
    np.clip(data, lower, upper, out=data)
    data -= mean
    data /= std

    target_spacing = tuple(float(v) for v in preprocessing["spacing"])
    new_shape = compute_new_shape(cropped_shape, original_spacing, target_spacing)
    if is_swin and np.array_equal(new_shape, cropped_shape):
        pass
    elif is_swin and not determine_do_sep_z_and_axis(None, original_spacing, target_spacing)[0]:
        from inference.cubic_resampling import resize_cta_cubic

        data = resize_cta_cubic(data[0], tuple(new_shape))[None]
    else:
        data = resample_data_or_seg_to_shape(
            data,
            new_shape,
            original_spacing,
            target_spacing,
            is_seg=False,
            order=3,
            order_z=0,
            force_separate_z=None,
        )
    data = np.ascontiguousarray(data, dtype=np.float32)
    return data, {
        "transpose": transpose,
        "original_spacing": original_spacing,
        "target_spacing": target_spacing,
        "shape_before_cropping": shape_before_cropping,
        "cropped_shape": cropped_shape,
        "bbox": bbox,
    }


def _restore_prediction(logits, properties: dict):
    import torch
    from nnunetv2.preprocessing.resampling.default_resampling import resample_data_or_seg_to_shape

    logits = resample_data_or_seg_to_shape(
        logits.to("cpu"),
        properties["cropped_shape"],
        properties["target_spacing"],
        properties["original_spacing"],
        is_seg=False,
        order=1,
        order_z=0,
        force_separate_z=None,
    )
    if not isinstance(logits, torch.Tensor):
        logits = torch.from_numpy(logits)
    probability_cropped = torch.softmax(logits, dim=0)[1].numpy().astype(np.float32, copy=False)

    inverse_transpose = tuple(int(v) for v in np.argsort(properties["transpose"]))
    input_shape = tuple(properties["shape_before_cropping"][axis] for axis in inverse_transpose)
    crop_slices = tuple(slice(*properties["bbox"][axis]) for axis in inverse_transpose)
    probability = np.zeros(input_shape, dtype=np.float32)
    probability[crop_slices] = probability_cropped.transpose(inverse_transpose)
    return probability
