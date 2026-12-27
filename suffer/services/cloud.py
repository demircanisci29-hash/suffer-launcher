from __future__ import annotations
import logging
from PySide6.QtCore import QObject, QTimer, Signal
from ..cloud.sync import SyncResult

log = logging.getLogger(__name__)


class CloudService(QObject):
    """Runs syncs on a worker thread, applies the outcome in the GUI thread and drives automatic sync."""
    changed = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx, self.busy, self.last = ctx, False, None
        self._applying = False
        self._auto = QTimer(self); self._auto.timeout.connect(lambda: self.sync_now(auto=True))
        self._debounce = QTimer(self); self._debounce.setSingleShot(True); self._debounce.setInterval(30_000)
        self._debounce.timeout.connect(lambda: self.sync_now(auto=True))
        for sig in (ctx.instancesChanged, ctx.accountsChanged, ctx.settingsChanged):
            sig.connect(self._local_changed)
        self.reschedule()

    @property
    def mgr(self):
        return self.ctx.cloud

    def reschedule(self):
        s = self.ctx.settings
        if s.cloud_auto_sync and self.mgr.configured and self.mgr.signed_in:
            self._auto.start(max(1, s.cloud_sync_minutes) * 60_000)
        else:
            self._auto.stop(); self._debounce.stop()

    def _local_changed(self, *_):
        if not self._applying and self._auto.isActive():
            self._debounce.start()                      # sync shortly after the user changed something

    def sync_now(self, auto: bool = False):
        if self.busy or not self.mgr.configured or not self.mgr.signed_in:
            return
        self.busy = True
        self.changed.emit()
        self.ctx.tasks.submit(lambda c: self.mgr.sync(), self._done)

    def _done(self, res, err):
        self.busy = False
        if err or res is None:
            res = SyncResult(); res.errors.append(err or "Sync failed.")
        self.last = res
        if res.applied or res.needs_login:
            self._applying = True
            try:
                self.ctx.apply_settings()
                self.ctx.instancesChanged.emit(); self.ctx.accountsChanged.emit()
            finally:
                self._applying = False
        self.reschedule()
        self.changed.emit()
