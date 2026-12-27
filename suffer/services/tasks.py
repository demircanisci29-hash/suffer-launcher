"""Run blocking work (network, disk, archives) on worker threads and deliver the result to the GUI thread."""
from __future__ import annotations
import logging
import threading
from typing import Callable, Optional
from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)


class TaskContext:
    def __init__(self, runner: "TaskRunner", token: int):
        self._r, self.token, self.cancel = runner, token, threading.Event()

    def progress(self, pct: float, text: str = ""):
        self._r.progress.emit(self.token, int(pct), text)


class TaskRunner(QObject):
    finished = Signal(int, object, str)       # token, result, error message ("" = ok)
    progress = Signal(int, int, str)          # token, percent (-1 = unknown), text

    def __init__(self, parent=None):
        super().__init__(parent)
        self._next = 0
        self._cb: dict[int, tuple] = {}
        self._ctx: dict[int, TaskContext] = {}
        self.finished.connect(self._dispatch)             # bound methods of this QObject -> always delivered in the GUI thread
        self.progress.connect(self._on_progress)

    def submit(self, fn: Callable[[TaskContext], object], callback: Callable[[object, str], None],
               progress_cb: Optional[Callable[[int, str], None]] = None) -> int:
        self._next += 1
        token = self._next
        ctx = TaskContext(self, token)
        self._cb[token], self._ctx[token] = (callback, progress_cb), ctx
        threading.Thread(target=self._run, args=(token, fn, ctx), daemon=True, name=f"task-{token}").start()
        return token

    def cancel(self, token: int):
        c = self._ctx.get(token)
        if c:
            c.cancel.set()

    def _run(self, token: int, fn, ctx: TaskContext):
        from ..accounts.microsoft import AuthError
        from ..core.instance_ops import Cancelled, InstanceOpError
        from ..core.modsets import ModSetError
        from ..downloads.engine import DownloadCancelled, DownloadError
        from ..mods.models import ProviderError
        try:
            self.finished.emit(token, fn(ctx), "")
        except (DownloadCancelled, Cancelled):
            self.finished.emit(token, None, "Cancelled")
        except (ProviderError, DownloadError, InstanceOpError, ModSetError, AuthError) as e:
            self.finished.emit(token, None, str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("background task failed")
            self.finished.emit(token, None, f"Unexpected error: {type(e).__name__}: {e}")

    def _dispatch(self, token: int, result, error: str):
        cb = self._cb.pop(token, None)
        self._ctx.pop(token, None)
        if cb and cb[0]:
            try:
                cb[0](result, error)
            except Exception:  # noqa: BLE001
                log.exception("task callback failed")

    def _on_progress(self, token: int, pct: int, text: str):
        cb = self._cb.get(token)
        if cb and cb[1]:
            cb[1](pct, text)
