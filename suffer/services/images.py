"""Small, safe image cache for mod icons: only provider CDNs over https, size-limited, on disk + LRU in memory."""
from __future__ import annotations
import hashlib
import logging
import threading
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlparse
import requests
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtGui import QPixmap

log = logging.getLogger(__name__)
MAX_BYTES = 3 * 1024 * 1024


class ImageCache(QObject):
    loaded = Signal(str)

    def __init__(self, cache_dir: Path, parent=None, mem_items: int = 160):
        super().__init__(parent)
        self.dir = Path(cache_dir)
        self._mem: OrderedDict = OrderedDict()
        self._max = mem_items
        self._pending: set[str] = set()
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(4)

    @staticmethod
    def allowed(url: str) -> bool:
        u = urlparse(url or "")
        h = (u.hostname or "").lower()
        return u.scheme == "https" and (h == "cdn.modrinth.com" or h.endswith(".forgecdn.net"))

    def get(self, url: str, size: int = 64) -> QPixmap | None:
        if not self.allowed(url):
            return None
        key = (url, size)
        if key in self._mem:
            self._mem.move_to_end(key)
            return self._mem[key]
        f = self.dir / hashlib.sha1(url.encode()).hexdigest()
        if f.is_file():
            pm = QPixmap()
            if pm.loadFromData(f.read_bytes()):
                pm = pm.scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self._mem[key] = pm
                while len(self._mem) > self._max:
                    self._mem.popitem(last=False)
                return pm
            f.unlink(missing_ok=True)
            return None
        with self._lock:
            if url in self._pending:
                return None
            self._pending.add(url)
        threading.Thread(target=self._fetch, args=(url, f), daemon=True).start()
        return None

    def _fetch(self, url: str, dest: Path):
        try:
            with self._sem:
                r = requests.get(url, timeout=10, stream=True)
                if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/"):
                    data = r.raw.read(MAX_BYTES + 1, decode_content=True)
                    if 0 < len(data) <= MAX_BYTES:
                        self.dir.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(data)
                        self.loaded.emit(url)
        except (requests.RequestException, OSError):
            pass
        finally:
            with self._lock:
                self._pending.discard(url)
