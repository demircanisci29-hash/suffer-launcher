"""Qt wrapper for the Microsoft device-code sign-in (runs on a worker thread; never blocks the GUI)."""
from __future__ import annotations
import logging
import threading
from PySide6.QtCore import QObject, Signal
from ..accounts.microsoft import AuthError
from ..accounts.store import AccountManager

log = logging.getLogger(__name__)


class AccountService(QObject):
    deviceCode = Signal(str, str, float)      # user code, verification url, seconds valid
    finished = Signal(bool, str)              # ok, username or error message

    def __init__(self, manager: AccountManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.busy = False
        self._cancel = threading.Event()

    def login_microsoft(self):
        if self.busy:
            return
        self.busy = True
        self._cancel.clear()
        threading.Thread(target=self._work, daemon=True, name="ms-login").start()

    def cancel(self):
        self._cancel.set()

    def _work(self):
        try:
            acc = self.manager.login_microsoft(lambda dc: self.deviceCode.emit(dc.user_code, dc.verification_uri, dc.expires_in), self._cancel)
            self.busy = False
            self.finished.emit(True, acc.username)
        except AuthError as e:
            self.busy = False
            self.finished.emit(False, str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("unexpected sign-in failure")
            self.busy = False
            self.finished.emit(False, f"Unexpected error: {type(e).__name__}")
