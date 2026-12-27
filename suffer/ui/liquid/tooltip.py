"""Glass tooltips. `set_tooltip(widget, text)` behaves like QWidget.setToolTip but shows a LiquidGlassTooltip."""
from __future__ import annotations
from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt
from PySide6.QtGui import QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from .effects import Tween
from .painter import GlassSpec, body_rect, glass
from .theme import font, theme
from .tokens import Radius, Type

_PAD = (8, 6, 8, 12)
_MAX_W = 380


class LiquidGlassTooltip(QWidget):
    _shared: "LiquidGlassTooltip | None" = None

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._text = ""
        self._fade = Tween(self, self.setWindowOpacity, 120)

    @classmethod
    def show_text(cls, pos: QPoint, text: str) -> None:
        """Show `text` next to the global position `pos`."""
        if not text:
            cls.hide_text()
            return
        try:
            tip = cls._shared or cls()
            tip._open(pos, text)
        except RuntimeError:                              # the C++ object died with a previous QApplication
            tip = cls()
            tip._open(pos, text)
        cls._shared = tip

    @classmethod
    def hide_text(cls) -> None:
        if cls._shared is not None:
            try:
                cls._shared.hide()
            except RuntimeError:
                cls._shared = None

    def text(self) -> str:
        return self._text

    def _open(self, pos: QPoint, text: str) -> None:
        self._text = text
        fm = QFontMetrics(font(Type.CAPTION))
        r = fm.boundingRect(0, 0, _MAX_W, 1000, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft, text)
        l, t, rr, b = _PAD
        self.resize(r.width() + 24 + l + rr, r.height() + 14 + t + b)
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(pos.x() + 8, area.right() - self.width()))
        y = pos.y() + 18
        if y + self.height() > area.bottom():
            y = pos.y() - self.height() - 6
        self.move(x, y)
        if not self.isVisible():
            self._fade.jump(0.0)
            self.show()
        self._fade.to(1.0)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        spec = GlassSpec("popup", Radius.SMALL, _PAD)
        p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), spec))
        p.setFont(font(Type.CAPTION)); p.setPen(theme.color("text"))
        r = body_rect(self.width(), self.height(), spec).adjusted(12, 7, -11, -6)
        p.drawText(QRectF(r), int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._text)


class _TipFilter(QObject):
    _HIDE = {QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide, QEvent.Type.WindowDeactivate, QEvent.Type.Wheel, QEvent.Type.KeyPress}

    def eventFilter(self, w, e) -> bool:
        t = e.type()
        if t == QEvent.Type.ToolTip:
            LiquidGlassTooltip.show_text(e.globalPos(), w.toolTip())
            return True
        if t in self._HIDE:
            LiquidGlassTooltip.hide_text()
        return False


_filter: _TipFilter | None = None


def set_tooltip(w: QWidget, text: str) -> None:
    global _filter
    QWidget.setToolTip(w, text)                           # keep the native property: accessibility tools read it
    if text and not w.property("liquidTip"):
        if _filter is None:
            _filter = _TipFilter()
        w.installEventFilter(_filter)
        w.setProperty("liquidTip", True)
