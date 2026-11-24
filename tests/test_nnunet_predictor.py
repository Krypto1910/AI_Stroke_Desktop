import sys
import types

import numpy as np
import torch

from core.config import load_model_config
from inference import nnunet_predictor as predictor_module
from inference.nnunet_predictor import NNUNetPredictor, _validate_checkpoint


def _checkpoint():
    return {
        "epoch": 1000,
        "config": {
            "data": {"input_channels": 1, "classes": 2},
            "preprocessing": {
                "transpose": [1, 0, 2], "spacing": [1, 1, 1],
                "clip": [0, 1], "mean": 0.5, "std": 0.25,
            },
            "augmentation": {"mirror_axes": [0, 1, 2]},
            "inference": {
                "patch_size": [8, 8, 8], "step_size": 0.5,
                "blending": "gaussian", "tta": False, "threshold": 0.5,
            },
            "model": {"id": "resenc_unet", "display_name": "Residual Encoder U-Net"},
        },
        "model_state": {"weight": torch.ones(1)},
    }


def test_checkpoint_validation_rejects_wrong_model():
    try:
        _validate_checkpoint(_checkpoint(), "unet")
    except RuntimeError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("Checkpoint sai model phải bị từ chối")


def test_restores_transposed_crop_directly_into_source_layout():
    logits = torch.arange(24, dtype=torch.float32).reshape(2, 2, 3, 2) / 10
    properties = {
        "cropped_shape": (2, 3, 2),
        "shape_before_cropping": (5, 6, 4),
        "original_spacing": (1.0, 1.0, 1.0),
        "target_spacing": (1.0, 1.0, 1.0),
        "transpose": (1, 2, 0),
        "bbox": ((1, 3), (3, 6), (2, 4)),
    }
    expected = np.zeros((5, 6, 4), dtype=np.float32)
    expected[1:3, 3:6, 2:4] = torch.softmax(logits, dim=0)[1].numpy()

    actual = predictor_module._restore_prediction(logits, properties)
    np.testing.assert_array_equal(actual, expected.transpose(2, 0, 1))
    assert actual.flags.c_contiguous


def test_predictor_uses_final_model_checkpoint(monkeypatch, synthetic_volume):
    calls = {}

    class FakeNetwork:
        def load_state_dict(self, state, strict):
            calls["strict"] = strict

    class FakeSlidingWindowPredictor:
        def __init__(self, **kwargs):
            calls["init"] = kwargs

        def predict_sliding_window_return_logits(self, data):
            calls["input_shape"] = tuple(data.shape)
            return self._internal_predict_sliding_window_return_logits(data, range(250), False)

        def _internal_predict_sliding_window_return_logits(self, data, slicers, do_on_device):
            for _ in slicers:
                self._internal_maybe_mirror_and_predict(data)
            return torch.zeros((2, *data.shape[1:]), dtype=torch.float32)

        def _internal_maybe_mirror_and_predict(self, data):
            return data

    fake = types.ModuleType("nnunetv2.inference.predict_from_raw_data")
    fake.nnUNetPredictor = FakeSlidingWindowPredictor
    monkeypatch.setitem(sys.modules, "nnunetv2.inference.predict_from_raw_data", fake)
    monkeypatch.setattr(torch, "load", lambda *args, **kwargs: _checkpoint())
    monkeypatch.setattr(predictor_module, "_build_network", lambda config: FakeNetwork())
    monkeypatch.setattr(
        predictor_module, "_preprocess",
        lambda volume, config: (np.zeros((1, 8, 8, 8), np.float32), {}),
    )
    monkeypatch.setattr(
        predictor_module, "_restore_prediction",
        lambda logits, properties: np.zeros(synthetic_volume.data.shape, np.float32),
    )

    progress = []
    result = NNUNetPredictor(load_model_config(), "cpu").predict(
        synthetic_volume, lambda value, message: progress.append((value, message))
    )

    assert calls["strict"] is True
    assert calls["init"]["device"].type == "cpu"
    assert calls["input_shape"] == (1, 8, 8, 8)
    assert result.mask.shape == synthetic_volume.data.shape
    assert progress[0][0] == 0.01
    assert progress[-1][0] == 1.0
    patch_progress = [round(value * 100) for value, message in progress
                      if message.startswith("Inference patches:")]
    assert patch_progress == list(range(26, 81))
