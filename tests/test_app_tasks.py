from dataclasses import replace
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, sleep

import nibabel as nib
import numpy as np
from PIL import Image
import pytest

from app.state import tasks
from app.state import analysis_worker
from core.config import load_model_config
from core.nifti_io import load_nifti
from export import results
from inference.base_predictor import PredictionResult
from visualization.slices import slice_rasters, window_image


def test_reprocesses_original_probabilities_and_invalidates_checkpoint(monkeypatch, tmp_path,
                                                                    synthetic_volume):
    config = replace(load_model_config(), models_dir=tmp_path, closing_kernel=(1, 1, 1),
                     min_component_voxels=1)
    config.model_path.write_bytes(b"checkpoint")
    probability = np.full(synthetic_volume.data.shape, 0.4, dtype=np.float32)
    calls = []

    class Predictor:
        def predict(self, volume, progress):
            calls.append(volume)
            return PredictionResult(None, volume.affine, probability)

    monkeypatch.setattr(tasks, "create_predictor", lambda *args, **kwargs: Predictor())

    initial = tasks.analyze(tasks.Job("cta"), synthetic_volume, config, "cpu", 0.5, 0, None)
    cached = (initial.key, initial.prediction)
    lowered = tasks.analyze(tasks.Job("cta"), synthetic_volume, config, "cpu", 0.3, 0, cached)
    assert len(calls) == 1
    assert lowered.labels.all()
    assert initial.lesions.empty
    assert initial.prediction.metadata["threshold"] == 0.5
    filtered = tasks.analyze(tasks.Job("cta"), synthetic_volume, config, "cpu", 0.3, 1e6, cached)
    assert not filtered.labels.any()

    config.model_path.write_bytes(b"updated checkpoint")
    tasks.analyze(tasks.Job("cta"), synthetic_volume, config, "cpu", 0.5, 0, cached)
    assert len(calls) == 2


def test_rejects_scaled_nifti_before_decoding(tmp_path, synthetic_volume):
    path = tmp_path / "scaled.nii"
    unit = nib.Nifti1Image(synthetic_volume.data.astype(np.int16), synthetic_volume.affine)
    unit.header.set_slope_inter(3.0, 0.0)
    nib.save(unit, path)
    with pytest.raises(ValueError, match="available memory budget"):
        load_nifti(path, max_decoded_bytes=unit.get_data_dtype().itemsize * unit.shape[0]
                   * unit.shape[1] * unit.shape[2])


def test_cache_only_worker_reuses_probability_and_rejects_stale_checkpoint(
    monkeypatch, tmp_path, synthetic_volume,
):
    monkeypatch.setenv("AI_STROKE_UPLOAD_DIR", str(tmp_path))
    config = replace(load_model_config(), models_dir=tmp_path, closing_kernel=(1, 1, 1),
                     min_component_voxels=1)
    config.model_path.write_bytes(b"checkpoint")
    probability = np.full(synthetic_volume.data.shape, 0.4, dtype=np.float32)
    key = ("cta", tasks._checkpoint_version(config.model_path), config.model_id, "cpu", "cpu")
    cached = tasks.Analysis(PredictionResult(None, synthetic_volume.affine, probability),
                            None, None, key, "CPU", True)
    assert tasks.cached_analysis_matches(cached, "cta", config, "cpu")
    assert not tasks.cached_analysis_matches(cached, "other-cta", config, "cpu")

    job = tasks.Job("cta", reprocess_only=True)
    result = analysis_worker.run_analysis_process(job, synthetic_volume, config, "cpu", 0.3, 0, cached)
    assert isinstance(result, tasks.Analysis)
    assert result.prediction.probability is probability
    assert np.all(result.labels == 1)

    job = tasks.Job("cta", reprocess_only=True)
    filtered = analysis_worker.run_analysis_process(job, synthetic_volume, config, "cpu", 0.3, 0, result,
                                                    max_volume=1.0)
    assert isinstance(filtered, tasks.Analysis)
    assert filtered.prediction.probability is probability
    assert filtered.lesions.empty and not filtered.labels.any()
    assert filtered.prediction.metadata["max_component_mm3"] == 1.0

    config.model_path.write_bytes(b"replacement checkpoint")
    assert not tasks.cached_analysis_matches(cached, "cta", config, "cpu")
    stale_job = tasks.Job("cta", reprocess_only=True)
    rejected = analysis_worker.run_analysis_process(
        stale_job, synthetic_volume, config, "cpu", 0.3, 0, cached,
    )
    assert isinstance(rejected, tasks.JobFailure)
    assert "saved prediction is no longer available" in rejected.message
    assert "Loading inference libraries" not in stale_job.snapshot()[-1]


def test_rasters_match_heatmap_axes_and_preserve_mask():
    from base64 import b64decode

    cta = np.arange(60, dtype=np.int16).reshape(3, 4, 5)
    labels = np.zeros_like(cta)
    labels[1, 2, 1] = 1
    labels[1, 0, 4] = 2
    image, mask = slice_rasters(cta, labels, 0, 1, 30, 50)

    def open_png(url):
        return Image.open(BytesIO(b64decode(url.split(",")[1])))

    expected = window_image(cta[1].T[::-1], 30, 50)
    np.testing.assert_allclose(np.asarray(open_png(image)) / 255, expected, atol=0.5 / 255)
    overlay = np.asarray(open_png(mask).convert("RGBA"))
    np.testing.assert_array_equal(overlay[:, :, 3] > 0, labels[1].T[::-1] > 0)
    np.testing.assert_array_equal(overlay[:, :, :3][overlay[:, :, 3] > 0], [[255, 35, 35]] * 2)


def test_export_error_keeps_completed_bundles_intact(monkeypatch, tmp_path, synthetic_volume):
    existing = tmp_path / "analysis-existing"
    existing.mkdir()
    (existing / "metadata.json").write_text("previous")
    labels = np.ones(synthetic_volume.data.shape, dtype=np.int32)
    analysis = tasks.Analysis(PredictionResult(None, synthetic_volume.affine), labels,
                              None, (), "CPU", False)

    def fail(directory, *args):
        Path(directory).mkdir()
        (Path(directory) / "segmentation.nii.gz").write_bytes(b"incomplete")
        raise PermissionError("write failed")

    monkeypatch.setattr(results, "export_results", fail)
    with pytest.raises(PermissionError, match="write failed"):
        results.publish_results(tasks.Job(), tmp_path, synthetic_volume, analysis)
    assert list(tmp_path.iterdir()) == [existing]
    assert (existing / "metadata.json").read_text() == "previous"


def test_cancel_terminates_worker_and_allows_another_detection(monkeypatch, tmp_path,
                                                             synthetic_volume):
    monkeypatch.setenv("AI_STROKE_UPLOAD_DIR", str(tmp_path))
    config = replace(load_model_config(), models_dir=tmp_path, closing_kernel=(1, 1, 1),
                     min_component_voxels=1)
    config.model_path.write_bytes(b"checkpoint")
    probability = np.full(synthetic_volume.data.shape, 0.8, dtype=np.float32)
    key = ("cta", tasks._checkpoint_version(config.model_path), config.model_id, "cpu", "cpu")
    cached = tasks.Analysis(PredictionResult(None, synthetic_volume.affine, probability),
                            None, None, key, "CPU", True)

    started = Event()
    processes = []
    popen = subprocess.Popen

    def start_slow_process(args, **kwargs):
        process = popen([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)
        processes.append(process)
        started.set()
        return process

    cancelled = tasks.Job("cta")
    with monkeypatch.context() as patch:
        patch.setattr(analysis_worker.subprocess, "Popen", start_slow_process)
        tasks.start_job(cancelled, analysis_worker.run_analysis_process, synthetic_volume,
                        config, "cpu", 0.5, 0, cached)
        try:
            assert started.wait(5)
        finally:
            cancelled.cancelled.set()
        assert cancelled.future.result(timeout=5) is None
    assert processes[0].poll() is not None
    assert not list(tmp_path.glob("ai_stroke_analysis_*"))

    job = tasks.Job("cta")
    result = analysis_worker.run_analysis_process(job, synthetic_volume, config, "cpu", 0.5, 0, cached)
    assert isinstance(result, tasks.Analysis)
    assert result.prediction.probability is probability
    assert np.all(result.labels == 1)
    assert "Reusing the probability map" in job.snapshot()[-1]


def test_worker_can_pause_and_continue_without_restarting(monkeypatch, tmp_path):
    script = """
import json
from pathlib import Path
import sys
from threading import Event, Thread
from time import sleep

from app.state.analysis_worker import _watch_parent

directory = Path(sys.argv[1])

class ResumeGate(Event):
    def clear(self):
        super().clear()
        (directory / 'paused').touch()

gate = ResumeGate()
gate.set()
Thread(target=_watch_parent, args=(gate,), daemon=True).start()

with (directory / 'events.jsonl').open('a', encoding='utf-8') as stream:
    for progress in (0.4, 0.8):
        if progress == 0.8:
            while not (directory / 'next_patch').exists():
                sleep(0.01)
            (directory / 'waiting_for_gate').touch()
        gate.wait()
        stream.write(json.dumps(['progress', progress, 'Inference patches']) + '\\n')
        stream.flush()
"""
    popen = subprocess.Popen
    processes = []

    def start_test_process(args, **kwargs):
        process = popen([sys.executable, "-c", script, args[-1]], **kwargs)
        processes.append(process)
        return process

    def wait_until(condition):
        deadline = monotonic() + 10
        while not condition():
            assert monotonic() < deadline
            sleep(0.01)

    monkeypatch.setattr(analysis_worker.subprocess, "Popen", start_test_process)
    job = tasks.Job("cta")
    worker = Thread(target=analysis_worker._watch_process, args=(job, tmp_path), daemon=True)
    worker.start()
    try:
        wait_until(lambda: job.snapshot()[0] == 40)
        job.paused.set()
        wait_until((tmp_path / "paused").exists)
        (tmp_path / "next_patch").touch()
        wait_until((tmp_path / "waiting_for_gate").exists)
        assert processes[0].poll() is None
        assert job.snapshot()[0] == 40
        job.paused.clear()
        wait_until(lambda: job.snapshot()[0] == 80)
    finally:
        job.cancelled.set()
        worker.join(timeout=5)
    assert not worker.is_alive()
    assert len(processes) == 1
