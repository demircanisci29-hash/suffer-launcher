from __future__ import annotations
from PySide6.QtCore import QObject, QTimer, Signal
from ..downloads.center import DownloadCenter


class DownloadService(QObject):
    """Bridges the thread-based DownloadCenter to the GUI: coalesces change notifications to ~7 per second."""
    changed = Signal()

    def __init__(self, center: DownloadCenter, parent=None):
        super().__init__(parent)
        self.center = center
        self._dirty = False
        center.add_listener(self._mark)                       # called from worker threads: only sets a flag
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _mark(self):
        self._dirty = True

    def _tick(self):
        if self._dirty:
            self._dirty = False
            self.changed.emit()
