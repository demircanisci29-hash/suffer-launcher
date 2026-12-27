"""Thread-based download engine: resume, retries, sha1/sha256/size verification, atomic writes,
rate limiting, cancellation, speed/ETA. Qt-free so it can be tested and reused by every feature."""
from __future__ import annotations
import hashlib
import logging
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import requests
from requests.adapters import HTTPAdapter

log = logging.getLogger(__name__)
CHUNK = 64 * 1024
USER_AGENT = "SufferLauncher/0.4"


class DownloadError(Exception):
    pass


class HashMismatch(DownloadError):
    pass


class DownloadCancelled(Exception):
    pass


class _Retry(DownloadError):
    """Internal: transient condition, try again."""


@dataclass
class DownloadItem:
    url: str
    dest: Path
    sha1: Optional[str] = None
    sha256: Optional[str] = None
    size: Optional[int] = None
    name: str = ""
    quick: bool = False          # existing file with matching size counts as valid (content-addressed files)
    executable: bool = False

    def __post_init__(self):
        self.dest = Path(self.dest)
        self.name = self.name or self.dest.name


@dataclass
class Progress:
    files_done: int = 0
    files_total: int = 0
    bytes_done: int = 0
    bytes_total: int = 0
    speed_bps: float = 0.0
    eta_s: Optional[float] = None
    current: str = ""

    @property
    def percent(self) -> float:
        if self.bytes_total > 0:
            return max(0.0, min(100.0, self.bytes_done * 100.0 / self.bytes_total))
        return self.files_done * 100.0 / self.files_total if self.files_total else 0.0


def file_hash(path: Path, algo: str = "sha1") -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def verify_file(path: Path, sha1: str | None = None, sha256: str | None = None, size: int | None = None) -> bool:
    try:
        if not path.is_file():
            return False
        if size is not None and path.stat().st_size != size:
            return False
        if sha1 and file_hash(path, "sha1").lower() != sha1.lower():
            return False
        if sha256 and file_hash(path, "sha256").lower() != sha256.lower():
            return False
        return True
    except OSError:
        return False


class RateLimiter:
    """Shared bytes/second limiter (0 = unlimited)."""

    def __init__(self, bps: int = 0):
        self.bps = int(bps)
        self._next = time.monotonic()
        self._lock = threading.Lock()

    def set_limit(self, bps: int):
        self.bps = int(bps)

    def consume(self, n: int, cancel: Optional[threading.Event] = None):
        if self.bps <= 0:
            return
        with self._lock:
            now = time.monotonic()
            self._next = max(self._next, now) + n / self.bps
            wait = self._next - now - 0.25            # allow a small burst
        while wait > 0:
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled()
            step = min(wait, 0.1)
            time.sleep(step); wait -= step


class SpeedMeter:
    def __init__(self, window: float = 4.0):
        self.window = window
        self._pts: deque[tuple[float, int]] = deque()

    def add(self, total_bytes: int):
        now = time.monotonic()
        self._pts.append((now, total_bytes))
        while self._pts and now - self._pts[0][0] > self.window:
            self._pts.popleft()

    def speed(self) -> float:
        if len(self._pts) < 2:
            return 0.0
        (t0, b0), (t1, b1) = self._pts[0], self._pts[-1]
        return max(0.0, (b1 - b0) / (t1 - t0)) if t1 > t0 else 0.0


class _AnyEvent:
    """is_set() when any of the events is set (lets us stop siblings / honour a job's cancel without touching the caller's event)."""

    def __init__(self, *events):
        self.events = [e for e in events if e is not None]

    def is_set(self) -> bool:
        return any(e.is_set() for e in self.events)

    def wait(self, timeout: float) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.is_set():
                return True
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))
        return self.is_set()


class _Paused(Exception):
    """Internal: the pause flag was raised; the .part file is kept and the transfer resumes later with a Range request."""


def _sleep(sec: float, cancel):
    if cancel is not None:
        if cancel.wait(sec):
            raise DownloadCancelled()
    else:
        time.sleep(sec)


class Downloader:
    def __init__(self, workers: int = 4, limit_bps: int = 0, retries: int = 3, timeout: float = 30.0,
                 session: Optional[requests.Session] = None, backoff: float = 0.5,
                 limiter: Optional[RateLimiter] = None, tracker=None):
        self.workers = max(1, workers)
        self.limiter = limiter or RateLimiter(limit_bps)
        self.tracker = tracker                      # object with cancel/pause events + on_start/on_progress/add_network_bytes/note_restart
        self.restarts = 0                           # times a resume had to restart because the server ignored Range
        self.retries = max(0, retries)
        self.timeout = timeout
        self.backoff = backoff
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        adapter = HTTPAdapter(pool_connections=self.workers, pool_maxsize=self.workers * 2)
        self.session.mount("http://", adapter); self.session.mount("https://", adapter)

    @staticmethod
    def _transient(status: int) -> bool:
        return status in (408, 425, 429) or status >= 500

    # ------------------------------------------------------------ helpers
    def get_json(self, url: str, cancel: Optional[threading.Event] = None):
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled()
            try:
                r = self.session.get(url, timeout=self.timeout)
                if r.status_code >= 400:
                    if self._transient(r.status_code):
                        raise _Retry(f"HTTP {r.status_code} for {url}")
                    raise DownloadError(f"HTTP {r.status_code} for {url}")
                return r.json()
            except (requests.RequestException, ValueError, _Retry) as e:
                last = e
                _sleep(self.backoff * 2 ** attempt, cancel)
            except DownloadError as e:
                last = e
                break
        raise DownloadError(f"Could not fetch {url}: {last}")

    @staticmethod
    def _is_valid(item: DownloadItem) -> bool:
        if not item.dest.is_file():
            return False
        if item.quick and item.size is not None:
            return item.dest.stat().st_size == item.size
        if item.sha1 or item.sha256 or item.size is not None:
            return verify_file(item.dest, item.sha1, item.sha256, item.size)
        return True                                        # nothing to verify against: keep what we have

    # ------------------------------------------------------------ single file
    def download(self, item: DownloadItem, cancel: Optional[threading.Event] = None,
                 on_bytes: Optional[Callable[[int], None]] = None, pause: Optional[threading.Event] = None) -> Path:
        on_bytes = on_bytes or (lambda n: None)
        if self.tracker is not None:
            cancel = _AnyEvent(cancel, self.tracker.cancel)
            pause = pause or self.tracker.pause
        dest = item.dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        if self._is_valid(item):
            on_bytes(item.size if item.size is not None else dest.stat().st_size)
            return dest
        if not item.url:
            raise DownloadError(f"File missing and no download URL: {dest.name}")
        part = dest.with_name(dest.name + ".part")
        counted = [0]
        last: Exception | None = None
        attempt = 0
        while attempt <= self.retries:
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled()
            try:
                self._attempt(item, part, cancel, on_bytes, counted, pause)
                os.replace(part, dest)
                if item.executable:
                    try:
                        os.chmod(dest, 0o755)
                    except OSError:
                        pass
                return dest
            except _Paused:
                while pause is not None and pause.is_set():          # blocked until resumed; not counted as a retry
                    if cancel is not None and cancel.is_set():
                        raise DownloadCancelled()
                    time.sleep(0.1)
                continue
            except DownloadCancelled:
                raise                                       # keep .part for a later resume
            except (requests.RequestException, _Retry, HashMismatch, OSError) as e:
                last = e
                if attempt < self.retries:
                    log.warning("download retry %d/%d for %s: %s", attempt + 1, self.retries, item.name, e)
                    _sleep(self.backoff * 2 ** attempt, cancel)
                else:
                    log.error("download gave up on %s: %s", item.name, e)
                attempt += 1
            except DownloadError as e:                      # permanent (4xx)
                last = e
                break
        if counted[0]:
            on_bytes(-counted[0])
        raise DownloadError(f"Download failed for {item.name}: {last}") from last

    def _attempt(self, item: DownloadItem, part: Path, cancel, on_bytes, counted: list, pause=None):
        if pause is not None and pause.is_set():
            raise _Paused()
        start = part.stat().st_size if part.exists() else 0
        if item.size is not None and start > item.size:
            part.unlink(missing_ok=True); start = 0
        headers = {"Range": f"bytes={start}-"} if start else {}
        with self.session.get(item.url, stream=True, headers=headers, timeout=self.timeout) as r:
            if r.status_code == 416:                       # stale partial file -> start over
                part.unlink(missing_ok=True)
                on_bytes(-counted[0]); counted[0] = 0
                raise _Retry("range not satisfiable; restarting")
            if r.status_code >= 400:
                if self._transient(r.status_code):
                    raise _Retry(f"HTTP {r.status_code} for {item.url}")
                raise DownloadError(f"HTTP {r.status_code} for {item.url}")
            if r.status_code == 206 and start:
                mode = "ab"
            else:
                if start:                                      # we asked to resume but the server sent the whole file again
                    self.restarts += 1
                    if self.tracker is not None:
                        self.tracker.note_restart()
                mode, start = "wb", 0
            delta = start - counted[0]
            if delta:
                on_bytes(delta); counted[0] = start
            with open(part, mode) as f:
                for chunk in r.iter_content(CHUNK):
                    if cancel is not None and cancel.is_set():
                        raise DownloadCancelled()
                    if pause is not None and pause.is_set():
                        f.write(chunk) if chunk else None          # keep what we already read, then release the connection
                        if chunk:
                            counted[0] += len(chunk); on_bytes(len(chunk))
                            if self.tracker is not None:
                                self.tracker.add_network_bytes(len(chunk))
                        raise _Paused()
                    if not chunk:
                        continue
                    self.limiter.consume(len(chunk), cancel)
                    f.write(chunk)
                    counted[0] += len(chunk)
                    on_bytes(len(chunk))
                    if self.tracker is not None:
                        self.tracker.add_network_bytes(len(chunk))
        actual = part.stat().st_size
        if item.size is not None and actual != item.size:
            part.unlink(missing_ok=True)
            on_bytes(-counted[0]); counted[0] = 0
            raise _Retry(f"size mismatch for {item.name}: got {actual} bytes, expected {item.size}")
        if (item.sha1 or item.sha256) and not verify_file(part, item.sha1, item.sha256):
            part.unlink(missing_ok=True)
            on_bytes(-counted[0]); counted[0] = 0
            raise HashMismatch(f"Hash mismatch for {item.name}")

    # ------------------------------------------------------------ many files
    def download_all(self, items: list[DownloadItem], on_progress: Optional[Callable[[Progress], None]] = None,
                     cancel: Optional[threading.Event] = None, raise_on_error: bool = True):
        items = list(items)
        prog = Progress(files_total=len(items), bytes_total=sum(i.size or 0 for i in items))
        meter, lock, last_emit = SpeedMeter(), threading.Lock(), [0.0]
        failures: list[tuple[DownloadItem, Exception]] = []
        internal = threading.Event()
        stop = _AnyEvent(internal, cancel, self.tracker.cancel if self.tracker is not None else None)
        pause = self.tracker.pause if self.tracker is not None else None
        if self.tracker is not None:
            self.tracker.on_start(len(items), prog.bytes_total)

        def emit(force=False, current=""):
            now = time.monotonic()
            if not force and now - last_emit[0] < 0.1:
                return
            last_emit[0] = now
            if current:
                prog.current = current
            prog.speed_bps = meter.speed()
            remaining = max(0, prog.bytes_total - prog.bytes_done)
            prog.eta_s = remaining / prog.speed_bps if prog.speed_bps > 1 and prog.bytes_total else None
            if on_progress:
                on_progress(prog)
            if self.tracker is not None:
                self.tracker.on_progress(prog)

        def on_bytes(n: int):
            with lock:
                prog.bytes_done = max(0, prog.bytes_done + n)
                meter.add(prog.bytes_done)
                emit()

        def work(item: DownloadItem):
            self.download(item, stop, on_bytes, pause)
            with lock:
                prog.files_done += 1
                emit(current=item.name)

        user_cancelled = False
        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            futs = {ex.submit(work, it): it for it in items}
            for fut in as_completed(futs):
                try:
                    fut.result()
                except DownloadCancelled:
                    user_cancelled = (cancel is not None and cancel.is_set()) or (self.tracker is not None and self.tracker.cancel.is_set())
                except Exception as e:  # noqa: BLE001
                    failures.append((futs[fut], e))
                    if raise_on_error:
                        internal.set()                       # stop siblings quickly
        if failures and raise_on_error:
            it, e = failures[0]
            raise DownloadError(f"{len(failures)} download(s) failed; first: {it.name}: {e}") from e
        if user_cancelled:
            raise DownloadCancelled()
        emit(force=True)
        return failures
