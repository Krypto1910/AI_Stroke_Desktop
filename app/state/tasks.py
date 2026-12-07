from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Lock, Timer
from time import perf_counter
from weakref import finalize

import numpy as np
import pandas as pd

from app.state.jobs import AnalysisJobLease, Job, JobFailure, start_job

from core.config import ModelConfig
from core.coordinates import spacing_from_affine
from core.device import DeviceInfo, select_device
from core.nifti_io import NiftiVolume, load_nifti
from core.validation import validate_cta
from inference.base_predictor import PredictionResult
from inference.registry import create_predictor
from postprocessing.components import postprocess_mask
from postprocessing.measurements import measure_components
from visualization.slices import pack_viewer_volume, robust_window


# PyTorch runtime settings are process-wide. Serialize model execution across sessions.
_model_lock = Lock()


def _cleanup_upload(directory: TemporaryDirectory, attempts: int = 8) -> None:
    # A Windows memory map may still be closing when its ndarray is collected.
    try:
        shutil.rmtree(directory.name)
    except FileNotFoundError:
        pass
    except OSError:
        if attempts:
            retry = Timer(0.25, _cleanup_upload, args=(directory, attempts - 1))
            retry.daemon = True
            retry.start()
        return
    directory.cleanup()


def _decode_budget() -> int:
    if os.name == "nt":
        import ctypes

        status = (ctypes.c_ulonglong * 8)()
        status[0] = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status[2] // 2
    else:
        try:
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2
        except (ValueError, OSError):
            pass
    return 2 * 1024**3


def prepare_upload(job: Job, name: str, buffer: memoryview):
    suffix = ".nii.gz" if name.lower().endswith(".nii.gz") else ".nii"
    if not name.lower().endswith(suffix):
        raise ValueError("Only .nii and .nii.gz files are supported.")
    directory = TemporaryDirectory(prefix="ai_stroke_", dir=os.getenv("AI_STROKE_UPLOAD_DIR"),
                                   ignore_cleanup_errors=True)
    path = Path(directory.name) / f"input{suffix}"
    try:
        job.report(0.05, "Saving uploaded CTA")
        path.write_bytes(buffer)
        job.report(0.25, "Reading CTA")
        volume = load_nifti(path, max_decoded_bytes=_decode_budget())
    except Exception:
        _cleanup_upload(directory)
        raise
    finally:
        buffer.release()
    finalize(volume.data, _cleanup_upload, directory)
    job.report(0.70, "Validating CTA")
    validation = validate_cta(volume)
    if not validation.valid:
        raise ValueError("\n".join(validation.errors))
    job.report(0.90, "Preparing viewer")
    low, high = robust_window(volume.data)
    level, width = (low + high) / 2, max(high - low, 1.0)
    viewer_volume = pack_viewer_volume(volume.data, level, width)
    return volume, validation.warnings, level, width, viewer_volume


@dataclass(frozen=True)
class Analysis:
    prediction: PredictionResult
    labels: np.ndarray
    lesions: pd.DataFrame
    key: tuple
    device_label: str
    save_probability: bool
    viewer_mask: bytes | None = None


def _checkpoint_version(path: Path) -> tuple:
    resolved = path.resolve(strict=True)
    info = resolved.stat()
    return (resolved, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)


def cached_analysis_matches(cached: Analysis | None, volume_id: str, config: ModelConfig,
                            preference: str) -> bool:
    if (cached is None or cached.key[0] != volume_id
            or cached.key[2:4] != (config.model_id, preference)):
        return False
    try:
        return cached.key[1] == _checkpoint_version(config.model_path)
    except OSError:
        return False


def analyze(job: Job, volume: NiftiVolume, config: ModelConfig, preference: str,
            threshold: float, min_volume: float,
            cached: tuple[tuple, PredictionResult] | None, *, max_volume: float | None = None) -> Analysis:
    return analyze_source(job, volume.data.shape, volume.affine, lambda: volume, config,
                          preference, threshold, min_volume, cached, max_volume=max_volume)


def analyze_source(job, shape, affine, load_volume, config, preference, threshold,
                   min_volume, cached, cached_device: DeviceInfo | None = None,
                   *, reprocess_only: bool = False, wait_if_paused=None, max_volume: float | None = None) -> Analysis:
    job.report(0, "Selecting device")
    version = _checkpoint_version(config.model_path)
    prefix = (job.volume_id, version, config.model_id, preference)
    if cached_device is not None and cached is not None and cached[0] == (*prefix, cached_device.torch_device):
        device = cached_device
    elif reprocess_only:
        raise RuntimeError("The saved prediction is no longer available for these settings.")
    else:
        device = select_device(preference)
    job.log("INFO", f"Device: {device.label}. CTA shape={shape}.")
    job.log("INFO", f"Checkpoint: {config.model_path}")
    key = (*prefix, device.torch_device)
    if cached is not None and cached[0] == key:
        prediction = cached[1]
        job.report(0.90, "Reusing the probability map" if prediction.probability is not None
                   else "Reusing the predicted mask")
    else:
        job.report(0, "Waiting for the inference worker")
        with _model_lock:
            job.report(0, "Loading inference libraries")
            started = perf_counter()
            predictor = create_predictor("nnunet", config, device.torch_device, include_mask=False,
                                         wait_if_paused=wait_if_paused)
            prediction = predictor.predict(load_volume(), lambda value, text: job.report(min(0.94, value), text))
        if _checkpoint_version(config.model_path) != version:
            raise RuntimeError("The checkpoint changed during inference. Run detection again.")
        job.log("INFO", f"Model inference took {perf_counter() - started:.2f} seconds.")

    job.report(0.95, "Postprocessing mask")
    probability = prediction.probability
    if probability is None and prediction.mask is None:
        raise RuntimeError("The model did not return a probability map or a mask.")
    raw_mask = probability >= threshold if probability is not None else prediction.mask > 0
    labels, _ = postprocess_mask(
        raw_mask, spacing_from_affine(affine), closing_kernel=config.closing_kernel,
        min_volume_mm3=min_volume, min_voxels=config.min_component_voxels, max_volume_mm3=max_volume,
    )
    del raw_mask
    job.report(0.98, "Measuring suspicious regions")
    lesions = measure_components(labels, affine, probability)
    metadata = dict(
        prediction.metadata, threshold=float(threshold), min_component_mm3=float(min_volume),
        max_component_mm3=max_volume,
        min_component_voxels=config.min_component_voxels, closing_kernel=list(config.closing_kernel),
    )
    return Analysis(PredictionResult(prediction.mask, prediction.affine, probability, metadata),
                    labels, lesions, key, device.label, config.save_probability)
