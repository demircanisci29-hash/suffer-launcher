"""Download Center (Qt-free): a real job queue with concurrency limit, pause/resume/cancel/retry, one shared speed limit,
live progress and a persistent history. Two kinds of jobs:
  * queued jobs  - the center runs them (submit): limited by `max_jobs`, can be retried;
  * tracked jobs - another flow (game install, mod install ...) runs the downloads itself but reports through the same job
                   (`with center.tracked(...) as job`), so the user sees, pauses and cancels them here too. They start immediately and
                   stay invisible (and out of the history) if nothing had to be downloaded."""
from __future__ import annotations
import itertools
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .engine import Downloader, DownloadCancelled, Progress, RateLimiter

log = logging.getLogger(__name__)
ACTIVE = ("queued", "running", "paused")
FINISHED_KEPT = 20


def friendly(e: BaseException) -> str:
    if type(e).__module__.startswith("suffer."):
        return str(e)
    log.exception("download job failed unexpectedly")
    return f"Unexpected error: {type(e).__name__}: {e}"


@dataclass(frozen=True)
class JobInfo:
    id: int
    title: str
    kind: str
    status: str                       # queued | running | paused | done | failed | cancelled
    error: str
    message: str
    files_done: int
    files_total: int
    bytes_done: int
    bytes_total: int
    speed_bps: float
    eta_s: Optional[float]
    current: str
    network_bytes: int
    resumable: bool
    tracked: bool
    created: float
    started: float
    finished: float

    @property
    def percent(self) -> float:
        if self.bytes_total > 0:
            return max(0.0, min(100.0, self.bytes_done * 100.0 / self.bytes_total))
        if self.files_total:
            return self.files_done * 100.0 / self.files_total
        return 100.0 if self.status == "done" else 0.0

    @property
    def active(self) -> bool:
        return self.status in ACTIVE


class Job:
    """Also the tracker object handed to Downloader (cancel / pause events + progress hooks)."""

    def __init__(self, center: "DownloadCenter", jid: int, title: str, kind: str, runner=None, tracked: bool = False):
        self.center, self.id, self.title, self.kind, self.runner, self.tracked = center, jid, title, kind, runner, tracked
        self.cancel, self.pause = threading.Event(), threading.Event()
        self.status, self.error, self.message = ("running" if tracked else "queued"), "", ""
        self.created, self.started, self.finished = time.time(), (time.time() if tracked else 0.0), 0.0
        self.network_bytes, self.resumable, self.current = 0, True, ""
        self.speed, self.eta = 0.0, None
        self._done_f = self._done_b = self._tot_f = self._tot_b = 0          # folded (finished) batches
        self._bf_done = self._bb_done = self._bf_tot = self._bb_tot = 0      # current batch
        self._was_started = tracked

    # ---- tracker protocol (called from download threads)
    def on_start(self, files: int, bytes_: int):
        self._done_f += self._bf_done; self._done_b += self._bb_done; self._tot_f += self._bf_tot; self._tot_b += self._bb_tot
        self._bf_done = self._bb_done = 0
        self._bf_tot, self._bb_tot = files, bytes_
        self.center._notify()

    def on_progress(self, p: Progress):
        self._bf_done, self._bb_done, self.current = p.files_done, p.bytes_done, p.current
        self.speed = p.speed_bps if self.status == "running" else 0.0
        self.eta = p.eta_s if self.status == "running" else None
        self.center._notify()

    def add_network_bytes(self, n: int):
        first = self.network_bytes == 0
        self.network_bytes += n
        if first:
            self.center._notify()                 # a tracked job becomes visible once it really downloads

    def note_restart(self):
        self.resumable = False

    # ---- snapshot
    @property
    def visible(self) -> bool:
        return not self.tracked or self.network_bytes > 0 or self.status in ("failed", "cancelled")

    def snapshot(self) -> JobInfo:
        done_b, tot_b = self._done_b + self._bb_done, self._tot_b + self._bb_tot
        return JobInfo(self.id, self.title, self.kind, self.status, self.error, self.message, self._done_f + self._bf_done,
                       self._tot_f + self._bf_tot, done_b, tot_b, self.speed if self.status == "running" else 0.0,
                       self.eta if self.status == "running" else None, self.current, self.network_bytes, self.resumable,
                       self.tracked, self.created, self.started, self.finished)

    # ---- context manager for tracked jobs
    def __enter__(self) -> "Job":
        return self

    def __exit__(self, et, ev, tb):
        if et is None:
            self.center._finish(self, "done", "")
        elif issubclass(et, DownloadCancelled) or self.cancel.is_set():
            self.center._finish(self, "cancelled", "")
        else:
            self.center._finish(self, "failed", friendly(ev))
        return False


class DownloadCenter:
    def __init__(self, history_file: Optional[Path] = None, max_jobs: int = 2, limit_bps: int = 0, history_limit: int = 200):
        self.limiter = RateLimiter(limit_bps)
        self.max_jobs = max(1, max_jobs)
        self.history_file, self.history_limit = (Path(history_file) if history_file else None), history_limit
        self._jobs: dict[int, Job] = {}
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------ settings / plumbing
    def add_listener(self, cb: Callable[[], None]):
        self._listeners.append(cb)

    def _notify(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                log.exception("download listener failed")

    def set_max_jobs(self, n: int):
        self.max_jobs = max(1, int(n))
        self._schedule()

    def set_limit_bps(self, bps: int):
        self.limiter.set_limit(bps)

    def make_downloader(self, job: Job, workers: int = 4, **kw) -> Downloader:
        return Downloader(workers=workers, limiter=self.limiter, tracker=job, **kw)

    # ------------------------------------------------------------ creating jobs
    def submit(self, title: str, runner: Callable[[Job], None], kind: str = "other") -> Job:
        with self._lock:
            job = Job(self, next(self._ids), title, kind, runner)
            self._jobs[job.id] = job
        self._schedule()
        return job

    def tracked(self, title: str, kind: str = "other") -> Job:
        with self._lock:
            job = Job(self, next(self._ids), title, kind, tracked=True)
            self._jobs[job.id] = job
        return job

    def _schedule(self):
        start = []
        with self._lock:
            running = sum(1 for j in self._jobs.values() if not j.tracked and j.status == "running")
            for j in sorted(self._jobs.values(), key=lambda x: x.id):
                if running >= self.max_jobs:
                    break
                if not j.tracked and j.status == "queued":
                    j.status, j.started, j._was_started = "running", time.time(), True
                    running += 1
                    start.append(j)
        for j in start:
            threading.Thread(target=self._run, args=(j,), daemon=True, name=f"download-job-{j.id}").start()
        self._notify()

    def _run(self, job: Job):
        try:
            job.runner(job)
            self._finish(job, "done", "")
        except DownloadCancelled:
            self._finish(job, "cancelled", "")
        except Exception as e:  # noqa: BLE001
            self._finish(job, "cancelled" if job.cancel.is_set() else "failed", "" if job.cancel.is_set() else friendly(e))
        finally:
            self._schedule()

    def _finish(self, job: Job, status: str, error: str):
        with self._lock:
            job.status, job.error, job.finished, job.speed, job.eta = status, error, time.time(), 0.0, None
            if job.tracked and job.network_bytes == 0 and status == "done":
                self._jobs.pop(job.id, None)                       # nothing was downloaded: no noise, no history entry
            else:
                self._record(job)
                finished = sorted((j for j in self._jobs.values() if j.status not in ACTIVE), key=lambda x: x.finished)
                for old in finished[:-FINISHED_KEPT]:
                    self._jobs.pop(old.id, None)
        self._notify()

    # ------------------------------------------------------------ user actions
    def pause(self, jid: int):
        with self._lock:
            j = self._jobs.get(jid)
            if not j or j.status not in ("queued", "running"):
                return
            j.pause.set()
            j.status = "paused"
        self._notify()

    def resume(self, jid: int):
        with self._lock:
            j = self._jobs.get(jid)
            if not j or j.status != "paused":
                return
            j.pause.clear()
            j.status = "running" if j._was_started else "queued"
        self._schedule()

    def cancel(self, jid: int):
        with self._lock:
            j = self._jobs.get(jid)
            if not j or j.status not in ACTIVE:
                return
            j.cancel.set()
            never_ran = not j._was_started
            j.pause.clear()                                        # wake paused workers so they can see the cancel
        if never_ran:
            self._finish(j, "cancelled", "")
        else:
            self._notify()

    def retry(self, jid: int) -> Optional[Job]:
        with self._lock:
            j = self._jobs.get(jid)
        if j and j.runner and j.status in ("failed", "cancelled"):
            with self._lock:
                self._jobs.pop(jid, None)
            return self.submit(j.title, j.runner, j.kind)
        return None

    def remove(self, jid: int):
        with self._lock:
            j = self._jobs.get(jid)
            if j and j.status not in ACTIVE:
                self._jobs.pop(jid)
        self._notify()

    def clear_finished(self):
        with self._lock:
            for jid in [i for i, j in self._jobs.items() if j.status not in ACTIVE]:
                self._jobs.pop(jid)
        self._notify()

    # ------------------------------------------------------------ queries
    def jobs(self) -> list[JobInfo]:
        with self._lock:
            vis = [j for j in self._jobs.values() if j.visible]
        active = sorted((j for j in vis if j.status in ACTIVE), key=lambda j: j.id)
        done = sorted((j for j in vis if j.status not in ACTIVE), key=lambda j: -j.finished)
        return [j.snapshot() for j in active + done]

    def has_active(self) -> bool:
        return any(j.status in ACTIVE and j.visible for j in list(self._jobs.values()))

    def total_speed(self) -> float:
        return sum(j.speed for j in list(self._jobs.values()) if j.status == "running")

    # ------------------------------------------------------------ history
    def _read_history(self) -> list:
        if not self.history_file:
            return []
        try:
            d = json.loads(self.history_file.read_text(encoding="utf-8"))
            return d if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def _record(self, job: Job):
        if not self.history_file:
            return
        h = self._read_history()
        h.append({"title": job.title, "kind": job.kind, "status": job.status, "error": job.error, "bytes": job.network_bytes,
                  "files": job._done_f + job._bf_done, "seconds": round(max(0.0, job.finished - (job.started or job.created)), 1),
                  "finished": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(job.finished))})
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.history_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(h[-self.history_limit:], indent=1), encoding="utf-8")
            os.replace(tmp, self.history_file)
        except OSError:
            log.warning("could not write the download history")

    def history(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return list(reversed(self._read_history()[-limit:]))

    def clear_history(self):
        with self._lock:
            if self.history_file:
                self.history_file.unlink(missing_ok=True)
        self._notify()
