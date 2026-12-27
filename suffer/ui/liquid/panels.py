"""Sheets of glass: panels, cards and the helpers to lay out their content."""
from __future__ import annotations
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .effects import LiveResize, Tween
from .painter import GlassSpec, body_rect, draw_light, glass
from .tokens import PANEL_PAD, Radius, Timing

LIGHT_RADIUS = 150


class LiquidGlassPanel(QFrame):
    """A static sheet of glass. The visible shape is smaller than the widget: `pad` around it belongs to the shadow."""
    takes_light = True

    def __init__(self, kind: str = "panel", radius: float = Radius.PANEL, pad: tuple = PANEL_PAD, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._spec = GlassSpec(kind, radius, pad)
        self._last: QPixmap | None = None
        self._light: QPointF | None = None
        self._glow = Tween(self, self._set_glow, Timing.LIGHT)

    def spec(self) -> GlassSpec:
        return self._spec

    def glass_rect(self) -> QRectF:
        return body_rect(self.width(), self.height(), self._spec)

    # ---- pointer light (driven by effects.PointerLight; only the lit area is repainted)
    def set_light(self, pos: QPointF | None) -> None:
        if pos is None:
            self._glow.to(0.0)
            return
        old, self._light = self._light, pos
        if old is not None:
            self.update(self._light_area(old))
        self.update(self._light_area(pos))
        self._glow.to(1.0)

    @staticmethod
    def _light_area(c: QPointF) -> QRect:
        return QRect(int(c.x()) - LIGHT_RADIUS - 2, int(c.y()) - LIGHT_RADIUS - 2, LIGHT_RADIUS * 2 + 4, LIGHT_RADIUS * 2 + 4)

    def _set_glow(self, _v: float) -> None:
        if self._light is not None:
            self.update(self._light_area(self._light))

    # ---- painting
    def paint_glass(self, p: QPainter, state: str = "rest", opacity: float = 1.0) -> None:
        """Blit the shared pixmap for one state, blended with `opacity`."""
        if opacity <= .004:
            return
        w, h, dpr = self.width(), self.height(), self.devicePixelRatioF()
        if state == "rest" and LiveResize.active and self._last is not None and self._last.deviceIndependentSize().toSize() != self.size():
            LiveResize.stretched(self)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(self.rect(), self._last)
            return
        s = self._spec
        pm = glass(w, h, dpr, s if state == "rest" else GlassSpec(s.kind, s.radius, s.pad, state))
        if state == "rest":
            self._last = pm
        old = p.opacity()
        p.setOpacity(old * min(1.0, opacity))
        p.drawPixmap(0, 0, pm)
        p.setOpacity(old)

    def paint_light(self, p: QPainter) -> None:
        if self._light is not None and self._glow.value > .01:
            draw_light(p, self.glass_rect(), self._spec.radius, self._light, self._glow.value, LIGHT_RADIUS)

    def paintEvent(self, _):
        p = QPainter(self)
        self.paint_glass(p)
        self.paint_light(p)


class LiquidGlassCard(LiquidGlassPanel):
    """A panel that reacts: hover light, selection and (if `clickable`) mouse, Enter and Space activation."""
    clicked = Signal()

    def __init__(self, kind: str = "card", radius: float = Radius.CARD, clickable: bool = True, selected: bool = False,
                 pad: tuple = PANEL_PAD, parent: QWidget | None = None):
        super().__init__(kind, radius, pad, parent)
        self._clickable, self._selected = clickable, selected
        self._key_focus = False
        self._hover = Tween(self, lambda _v: self.update(), Timing.HOVER)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def setSelected(self, on: bool) -> None:
        if on != self._selected:
            self._selected = on
            self.update()

    def isSelected(self) -> bool:
        return self._selected

    def enterEvent(self, e):
        self._hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover.to(0.0)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if self._clickable and self.hasFocus() and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        self._key_focus = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._key_focus = False
        self.update()
        super().focusOutEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        self.paint_glass(p)
        if self._selected:
            self.paint_glass(p, "selected")
        self.paint_glass(p, "hover", self._hover.value)
        self.paint_light(p)
        if self._key_focus:
            self.paint_glass(p, "focus")


def panel_layout(panel: QWidget, vertical: bool = True, margins: tuple = (20, 18, 20, 18), spacing: int = 12):
    """A layout for the content of a panel or card; `margins` count from the visible glass edge."""
    lay = QVBoxLayout(panel) if vertical else QHBoxLayout(panel)
    pad = panel.spec().pad if isinstance(panel, LiquidGlassPanel) else (0, 0, 0, 0)
    lay.setContentsMargins(*(m + int(q) for m, q in zip(margins, pad)))
    lay.setSpacing(spacing)
    return lay
