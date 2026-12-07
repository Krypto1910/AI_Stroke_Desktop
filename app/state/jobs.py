from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event, Lock, Thread
from time import perf_counter
from traceback import format_exc
from typing import Callable
from uuid import uuid4
from weakref import finalize


@dataclass
class Job:
    volume_id: str | None = None
    id: str = field(default_factory=lambda: uuid4().hex)
    started: float = field(default_factory=perf_counter)
    future: Future = field(default_factory=Future)
    discarded: bool = False
    reprocess_only: bool = False
    cancelled: Event = field(default_factory=Event)
    paused: Event = field(default_factory=Event)
    _lock: Lock = field(default_factory=Lock)
    _progress: tuple[int, str, float] = (0, "Queued", 0.0)
    _logs: list[str] = field(default_factory=list)

    def log(self, level: str, message: str) -> None:
        with self._lock:
            self._append_log(level, message)

    def _append_log(self, level: str, message: str) -> None:
        elapsed = perf_counter() - self.started
        self._logs.append(f"[{datetime.now():%H:%M:%S}] [+{elapsed:.2f}s] [{level}] {message}")

    def report(self, value: float, message: str) -> None:
        percent = round(value * 100)
        with self._lock:
            self._progress = (percent, message, perf_counter())
            self._append_log("INFO", f"{percent}% - {message}")

    def snapshot(self):
        with self._lock:
            percent, message, since = self._progress
            return percent, message, since or self.started, "\n".join(self._logs)


@dataclass(frozen=True)
class JobFailure:
    message: str
    traceback: str


class AnalysisJobLease:
    def __init__(self, job: Job):
        # A disconnected session must not leave a paused worker holding the GPU.
        finalize(self, job.cancelled.set)


def start_job(job: Job, function: Callable, *args) -> None:
    def run():
        try:
            result = function(job, *args)
        except Exception as exc:
            details = format_exc()
            message = f"{type(exc).__name__}: {exc}"
            job.log("ERROR", message)
            job.log("TRACEBACK", details)
            result = JobFailure(message, details)
        job.future.set_result(result)

    Thread(target=run, daemon=True, name=f"ai-stroke-{function.__name__}").start()
