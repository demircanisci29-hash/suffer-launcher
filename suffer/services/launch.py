"""Qt wrapper around the real engine (suffer.services.engine). No simulation: every state shown comes from real work."""
from __future__ import annotations
import contextlib
import dataclasses
import logging
import threading
from typing import Callable, Optional
from PySide6.QtCore import QObject, Signal
from ..accounts.microsoft import AuthError
from ..accounts.session import AuthSession
from ..core.instances import Instance
from ..downloads.engine import DownloadCancelled
from ..minecraft.launch import GameProcess, LaunchError
from ..minecraft.progress import ProgressEvent, fmt_eta, fmt_speed
from .engine import JavaError, LaunchConfig, prepare_launch, run_game

log = logging.getLogger(__name__)


def describe(e: ProgressEvent) -> str:
    extra = []
    if e.speed_bps > 0:
        extra.append(fmt_speed(e.speed_bps))
    if e.eta_s is not None:
        extra.append(f"{fmt_eta(e.eta_s)} left")
    return e.message + (f"  ·  {'  ·  '.join(extra)}" if extra else "")


class LaunchService(QObject):
    progress = Signal(str, int, str)         # instance id, percent (-1 = indeterminate), text
    log = Signal(str, str)                   # instance id, one line of game / launcher output
    finished = Signal(str, bool, str)        # instance id, success, message
    crashed = Signal(str, str, str)          # instance id, readable report, crash-report path ("" if none)
    phaseChanged = Signal(str)               # "idle" | "preparing" | "running"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running_id = ""
        self.phase = "idle"
        self._cancel = threading.Event()
        self._game: Optional[GameProcess] = None

    @property
    def busy(self) -> bool:
        return bool(self.running_id)

    def _set_phase(self, p: str):
        self.phase = p
        self.phaseChanged.emit(p)

    def launch(self, inst: Instance, cfg: LaunchConfig, auth_provider: Callable[[], AuthSession], game_dir):
        if self.busy:
            return
        self.running_id = inst.id
        self._cancel.clear()
        self._game = None
        self._set_phase("preparing")
        self.progress.emit(inst.id, -1, "Starting…")
        threading.Thread(target=self._work, args=(inst, cfg, auth_provider, game_dir), daemon=True, name="launch").start()

    def cancel(self):
        """Cancel preparation, or ask a running game to quit."""
        self._cancel.set()
        if self._game is not None:
            self._game.terminate()

    def _work(self, inst, cfg, auth_provider, game_dir):
        iid = inst.id
        try:
            self.progress.emit(iid, -1, "Signing in…")
            auth = auth_provider()                                   # may refresh Microsoft tokens (network)
            last = [""]

            def on_event(e: ProgressEvent):
                self.progress.emit(iid, int(e.percent), describe(e))
                if e.stage != "download" and e.message != last[0]:       # keep the log window informative, but not spammy
                    last[0] = e.message
                    self.log.emit(iid, f"[launcher] {e.message}")
            factory = cfg.tracker_factory
            with (factory(f"Minecraft {inst.mc_version}" + (f" · {inst.loader}" if inst.loader != "Vanilla" else ""), "game") if factory else contextlib.nullcontext(None)) as job:
                prep = prepare_launch(inst, dataclasses.replace(cfg, tracker=job), auth, game_dir, on_event, self._cancel)
            for w in prep.warnings:
                self.log.emit(iid, f"[launcher] {w}")
            self.log.emit(iid, f"[launcher] Java {prep.java.major} · {prep.java.path}")
            self._set_phase("running")
            self.progress.emit(iid, 100, "Running")
            code, crash = run_game(prep, lambda line: self.log.emit(iid, line), lambda gp: setattr(self, "_game", gp))
            if crash:
                self.crashed.emit(iid, crash.text(), str(crash.report_file or ""))
                self.finished.emit(iid, False, "")                          # empty message = crash dialog already shown
            else:
                self.finished.emit(iid, True, "")
        except DownloadCancelled:
            self.finished.emit(iid, False, "Cancelled")
        except AuthError as e:
            log.error("sign-in failed: %s", e)
            self.log.emit(iid, f"[launcher] Sign-in problem: {e}")
            self.finished.emit(iid, False, str(e))
        except (LaunchError, JavaError) as e:
            log.error("launch failed: %s", e)
            self.log.emit(iid, f"[launcher] ERROR: {e}")
            self.finished.emit(iid, False, str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("unexpected launch failure")
            self.log.emit(iid, f"[launcher] UNEXPECTED ERROR: {type(e).__name__}: {e}")
            self.finished.emit(iid, False, f"Unexpected error: {type(e).__name__}: {e}")

    def reset(self):
        self.running_id = ""
        self._game = None
        self._set_phase("idle")
