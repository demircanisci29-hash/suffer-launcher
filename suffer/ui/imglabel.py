from __future__ import annotations
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget
from .liquid.icons import block_pixmap, draw_icon
from .liquid.painter import GlassSpec, glass
from .liquid.theme import theme
from .widgets import draw_picture


class ImageLabel(QWidget):
    """Rounded picture from a URL (via ImageCache) or a local file. Until there is one: an icon on glass, or a block
    ("block:World")."""

    def __init__(self, ctx, size: int = 64, fallback: str = "mods", parent=None):
        super().__init__(parent)
        self.ctx, self.fallback, self._url, self._pm = ctx, fallback, "", None
        self.setFixedSize(size, size)
        ctx.images.loaded.connect(self._on_loaded)

    def set_url(self, url: str):
        self._url = url or ""
        self._pm = self.ctx.images.get(self._url, self.width()) if self._url else None
        self.update()

    def set_path(self, path):
        pm = QPixmap(str(path)) if path else QPixmap()
        self._pm = pm if not pm.isNull() else None
        self.update()

    def has_picture(self) -> bool:
        return self._pm is not None

    def _on_loaded(self, url: str):
        if url == self._url and self._pm is None:
            self._pm = self.ctx.images.get(url, self.width())
            self.update()

    def paintEvent(self, _):
        p, r, s, d = QPainter(self), QRectF(self.rect()), self.width(), self.devicePixelRatioF()
        if self._pm is not None:
            draw_picture(p, self._pm, r, s * .2)
        elif self.fallback.startswith("block:"):
            p.drawPixmap(0, 0, block_pixmap(self.fallback[6:], s, d))
        else:
            p.drawPixmap(0, 0, glass(s, s, d, GlassSpec("chip", s * .24, (1, 1, 1, 1))))
            draw_icon(p, self.fallback, r.adjusted(s * .26, s * .26, -s * .26, -s * .26), theme.color("accent"))
