from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import pickle
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from traceback import format_exc
from weakref import finalize

import numpy as np

from app.state.tasks import Analysis, Job, JobFailure, _cleanup_upload, analyze_source
from core.device import DeviceInfo
from core.nifti_io import NiftiVolume, load_nifti
from inference.base_predictor import PredictionResult
from visualization.slices import pack_viewer_volume


_analysis_slot = Lock()


def _array_path(array, destination):
    if array is None:
        return None
    filename = getattr(array, "filename", None)
    if filename is not None and Path(filename).suffix == ".npy":
        return Path(filename)
    np.save(destination, array, allow_pickle=False)
    return destination


def _open_array(path):
    return np.load(path, mmap_mode="r", allow_pickle=False) if path is not None else None


def _keep_workspace(workspace, arrays):
    remaining = len(arrays)
    lock = Lock()

    def release():
        nonlocal remaining
        with lock:
            remaining -= 1
            if remaining == 0:
                _cleanup_upload(workspace)

    for array in arrays:
        finalize(array, release)


def run_analysis_process(job: Job, volume: NiftiVolume, config, preference, threshold,
                         min_volume, cached: Analysis | None, max_volume: float | None = None) -> Analysis | JobFailure | None:
    """Run detection outside the UI process and retain its state while paused."""
    job.report(0, "Waiting for the inference worker")
    while not job.cancelled.is_set():
        if job.paused.is_set():
            job.cancelled.wait(0.025)
            continue
        if _analysis_slot.acquire(timeout=0.025):
            try:
                if not job.cancelled.is_set():
                    return _run_worker(job, volume, config, preference, threshold, min_volume, cached, max_volume)
                return None
            finally:
                _analysis_slot.release()
    return None


def _run_worker(job, volume, config, preference, threshold, min_volume, cached, max_volume):
    workspace = TemporaryDirectory(prefix="ai_stroke_analysis_", dir=os.getenv("AI_STROKE_UPLOAD_DIR"),
                                   ignore_cleanup_errors=True)
    directory = Path(workspace.name)
    own_arrays = []
    cached_arrays = {}
    try:
        input_path = volume.path or _array_path(volume.data, directory / "input.npy")
        request = {
            "volume_id": job.volume_id, "input_path": input_path, "shape": volume.data.shape,
            "affine": volume.affine, "config": config, "preference": preference,
            "threshold": threshold, "min_volume": min_volume, "max_volume": max_volume, "cached": None,
            "reprocess_only": job.reprocess_only,
        }
        if cached is not None:
            prediction = cached.prediction
            paths = []
            for name in ("mask", "probability"):
                array = getattr(prediction, name)
                path = _array_path(array, directory / f"cached_{name}.npy")
                paths.append(path)
                if path is not None:
                    cached_arrays[path] = array
            request["cached"] = (cached.key, cached.device_label, prediction.affine, prediction.metadata,
                                 *paths)
        (directory / "request.pkl").write_bytes(pickle.dumps(request))
        if job.cancelled.is_set():
            return None
        job.report(0, "Starting the inference worker")
        _watch_process(job, directory)
        if job.cancelled.is_set():
            return None
        result = pickle.loads((directory / "result.pkl").read_bytes())
        if isinstance(result, JobFailure):
            return result
        key, device, save_probability, lesions, affine, metadata, mask_path, probability_path = result
        labels = _open_array(directory / "labels.npy")
        own_arrays.append(labels)
        arrays = []
        for path in (mask_path, probability_path):
            if path in cached_arrays:
                arrays.append(cached_arrays[path])
            else:
                array = _open_array(path)
                arrays.append(array)
                if array is not None:
                    own_arrays.append(array)
        prediction = PredictionResult(arrays[0], affine, arrays[1], metadata)
        viewer_mask = None
        with suppress(OSError, MemoryError):
            viewer_mask = (directory / "viewer_mask.gz").read_bytes()
        return Analysis(prediction, labels, lesions, key, device, save_probability, viewer_mask)
    finally:
        if own_arrays:
            _keep_workspace(workspace, own_arrays)
        else:
            _cleanup_upload(workspace)


def _watch_process(job, directory):
    args = ([sys.executable, "--analysis-worker"] if getattr(sys, "frozen", False)
            else [sys.executable, "-m", __spec__.name])
    with (directory / "events.jsonl").open("wb"):
        pass
    with (directory / "events.jsonl").open("rb") as events, subprocess.Popen(
        [*args, str(directory)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        def drain_events():
            while line := events.readline():
                if not line.endswith(b"\n"):
                    events.seek(-len(line), os.SEEK_CUR)
                    break
                kind, value, message = json.loads(line)
                if kind == "progress":
                    job.report(value, message)
                else:
                    job.log(value, message)

        sent_pause = False
        try:
            while process.poll() is None:
                if job.cancelled.wait(0.025):
                    return
                paused = job.paused.is_set()
                if paused != sent_pause:
                    with suppress(BrokenPipeError):
                        process.stdin.write(b"P" if paused else b"R")
                        process.stdin.flush()
                    sent_pause = paused
                drain_events()
            if job.cancelled.is_set():
                return
            drain_events()
            if process.returncode != 0:
                raise RuntimeError(f"Inference worker exited with code {process.returncode}.")
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()


class _WorkerEvents:
    def __init__(self, volume_id, stream, resume):
        self.volume_id = volume_id
        self.stream = stream
        self.wait_if_paused = resume.wait

    def log(self, level, message):
        self._write("log", level, message)

    def report(self, value, message):
        self.wait_if_paused()
        self._write("progress", value, message)

    def _write(self, kind, value, message):
        self.stream.write(json.dumps([kind, value, message]) + "\n")
        self.stream.flush()


def _read_worker_commands(fd, resume):
    while command := os.read(fd, 1):
        if command == b"P":
            resume.clear()
        elif command == b"R":
            resume.set()
    os._exit(1)


def _watch_parent(resume):
    # The same pipe carries pause/resume and detects a parent exit via EOF.
    try:
        _read_worker_commands(0, resume)
    except OSError:
        if os.name != "nt":
            return
        try:
            import ctypes
            import msvcrt

            get_std_handle = ctypes.windll.kernel32.GetStdHandle
            get_std_handle.restype = ctypes.c_void_p
            fd = msvcrt.open_osfhandle(get_std_handle(-10), os.O_RDONLY | os.O_BINARY)
            try:
                _read_worker_commands(fd, resume)
            finally:
                os.close(fd)
        except (OSError, TypeError):
            return


def worker_main(directory):
    directory = Path(directory)
    resume = Event()
    resume.set()
    Thread(target=_watch_parent, args=(resume,), daemon=True).start()
    request = pickle.loads((directory / "request.pkl").read_bytes())
    with (directory / "events.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
        events = _WorkerEvents(request["volume_id"], stream, resume)
        try:
            result = _analyze_request(events, request, directory)
        except Exception as exc:
            details = format_exc()
            message = f"{type(exc).__name__}: {exc}"
            events.log("ERROR", message)
            events.log("TRACEBACK", details)
            result = JobFailure(message, details)
    (directory / "result.pkl").write_bytes(pickle.dumps(result))


def _analyze_request(events, request, directory):
    path = request["input_path"]

    def load_volume():
        if path.suffix == ".npy":
            return NiftiVolume(_open_array(path), request["affine"], None)
        return load_nifti(path)

    cached, cached_device = None, None
    if request["cached"] is not None:
        key, label, affine, metadata, mask_path, probability_path = request["cached"]
        cached = (key, PredictionResult(_open_array(mask_path), affine, _open_array(probability_path), metadata))
        cached_device = DeviceInfo(key[-1], label, key[-1] == "cuda")
    analysis = analyze_source(
        events, request["shape"], request["affine"], load_volume, request["config"],
        request["preference"], request["threshold"], request["min_volume"], cached, cached_device,
        reprocess_only=request["reprocess_only"], wait_if_paused=events.wait_if_paused,
        max_volume=request.get("max_volume"),
    )
    events.report(0.99, "Preparing results")
    np.save(directory / "labels.npy", analysis.labels, allow_pickle=False)
    if not analysis.lesions.empty:
        viewer_mask = pack_viewer_volume(analysis.labels)
        if viewer_mask is not None:
            preview_path = directory / "viewer_mask.gz"
            try:
                preview_path.write_bytes(viewer_mask)
            except OSError:
                with suppress(OSError):
                    preview_path.unlink()
    prediction = analysis.prediction
    return (analysis.key, analysis.device_label, analysis.save_probability, analysis.lesions,
            prediction.affine, prediction.metadata,
            _array_path(prediction.mask, directory / "mask.npy"),
            _array_path(prediction.probability, directory / "probability.npy"))


if __name__ == "__main__":
    worker_main(sys.argv[1])
