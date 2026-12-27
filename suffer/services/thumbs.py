"""Thumbnails for screenshots: decoded on worker threads (QImage is thread-safe), converted to QPixmap in the GUI thread,
small LRU in memory. Large images are scaled while reading so memory stays low."""
from __future__ import annotations
import os
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap


class ThumbnailService(QObject):
    _decoded = Signal(str, int, object)       # path, size, QImage (worker -> GUI)
    loaded = Signal(str)                      # path (GUI): get() will now return the pixmap

    def __init__(self, parent=None, workers: int = 3, mem_items: int = 300):
        super().__init__(parent)
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="thumb")
        self._mem: OrderedDict = OrderedDict()
        self._max = mem_items
        self._pending: set = set()
        self._lock = threading.Lock()
        self._decoded.connect(self._on_decoded)

    @staticmethod
    def _key(path: str, size: int):
        try:
            return (path, os.stat(path).st_mtime_ns, size)
        except OSError:
            return (path, 0, size)

    def get(self, path, size: int = 190):
        path = str(path)
        key = self._key(path, size)
        pm = self._mem.get(key)
        if pm is not None:
            self._mem.move_to_end(key)
            return pm
        with self._lock:
            if key in self._pending:
                return None
            self._pending.add(key)
        self._pool.submit(self._decode, path, size, key)
        return None

    def _decode(self, path: str, size: int, key):
        img = QImage()
        try:
            r = QImageReader(path)
            r.setAutoTransform(True)
            s = r.size()
            if s.isValid() and (s.width() > size * 2 or s.height() > size * 2):
                r.setScaledSize(s.scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatio))     # 2x for HiDPI
            img = r.read()
        except Exception:  # noqa: BLE001 - a broken image must never take the app down
            img = QImage()
        finally:
            with self._lock:
                self._pending.discard(key)
        self._decoded.emit(path, size, img if not img.isNull() else None)

    def _on_decoded(self, path: str, size: int, img):
        if img is None:
            return
        self._mem[self._key(path, size)] = QPixmap.fromImage(img)
        while len(self._mem) > self._max:
            self._mem.popitem(last=False)
        self.loaded.emit(path)

    def clear(self):
        self._mem.clear()
