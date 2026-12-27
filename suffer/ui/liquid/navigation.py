"""The navigation rail: icon + label entries and one glass pill that glides to the selected entry."""
from __future__ import annotations
from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QVBoxLayout, QWidget

from .buttons import Interactive, LiquidGlassIconButton
from .effects import Tween
from .icons import draw_icon
from .painter import GlassSpec, glass, shape
from .panels import LiquidGlassPanel
from .theme import font, mix, theme, white
from .tokens import PANEL_PAD, Radius, Timing, Type

ROW = 40
_PILL = (4, 4, 4, 4)


class LiquidGlassNavButton(Interactive, QAbstractButton):
    def __init__(self, icon: str, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._icon, self._badge = icon, 0
        self._sel = 0.0
        self._sel_tw = Tween(self, self._set_sel, Timing.SELECT)
        self.setText(text); self.setAccessibleName(text)
        self.setCheckable(True)
        self.setFont(font(Type.LABEL, True))
        self.setFixedHeight(ROW)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(lambda on: self._sel_tw.to(1.0 if on else 0.0))

    def _set_sel(self, v: float):
        self._sel = v; self.update()

    def badge(self) -> int:
        return self._badge

    def setBadge(self, n: int) -> None:
        """A small counter at the right edge (0 hides it)."""
        if n != self._badge:
            self._badge = n
            self.setAccessibleDescription(f"{n} active" if n else "")
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(160, ROW)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._h * (1 - self._sel) > .01:
            p.fillPath(shape(r, Radius.CONTROL), white(.075 * self._h * (1 - self._sel)))
        lit = max(self._sel, self._h * .75)
        c = mix(theme.color("text2"), theme.color("text"), lit)
        draw_icon(p, self._icon, QRectF(14 - 1.0 * self._p, self.height() / 2 - 9.5, 19, 19), mix(c, theme.color("accent"), self._sel * .72), 1.8)
        p.setFont(self.font()); p.setPen(c)
        p.drawText(QRectF(44, 0, self.width() - 50, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self._badge:
            s = str(min(self._badge, 99)); w = 18 if len(s) == 1 else 25
            b = QRectF(self.width() - w - 11, self.height() / 2 - 9, w, 18)
            p.fillPath(shape(b, 9), theme.color("deep", .95))
            p.setFont(font(Type.MICRO, True)); p.setPen(theme.color("text")); p.drawText(b, Qt.AlignmentFlag.AlignCenter, s)
        if self._key_focus:
            p.setPen(theme.color("accent2", .95)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(shape(r, Radius.CONTROL))


class LiquidGlassNavRail(LiquidGlassPanel):
    """`chosen(index)` is emitted when the user picks an entry; `select()` changes the entry without emitting it."""
    chosen = Signal(int)

    def __init__(self, width: int = 190, parent: QWidget | None = None):
        super().__init__("bar", Radius.PANEL, PANEL_PAD, parent)
        self.setFixedWidth(width)
        self.buttons: list[LiquidGlassNavButton] = []
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        self.group.idClicked.connect(self.chosen)
        l, t, r, b = PANEL_PAD
        self._lay = QVBoxLayout(self); self._lay.setContentsMargins(l + 9, t + 10, r + 9, b + 10); self._lay.setSpacing(2)
        self._lay.addStretch(1)
        self._y = -1.0
        self._pill = Tween(self, self._set_y, Timing.SELECT)

    def add(self, icon: str, text: str) -> LiquidGlassNavButton:
        b = LiquidGlassNavButton(icon, text, self)
        self.group.addButton(b, len(self.buttons)); self.buttons.append(b)
        self._lay.insertWidget(self._lay.count() - 1, b)
        b.toggled.connect(lambda on, w=b: self._glide(w) if on else None)
        return b

    def select(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)

    def _pill_rect(self, y: float) -> QRect:
        b = self.buttons[0]
        return QRect(b.x() - _PILL[0] + 2, round(y) - _PILL[1] + 2, b.width() + _PILL[0] + _PILL[2] - 4, ROW + _PILL[1] + _PILL[3] - 4)

    def _glide(self, w: QWidget) -> None:
        self._lay.activate()
        if self._y < 0 or not self.isVisible():
            self._pill.jump(w.y())
        else:
            self._pill.to(w.y())

    def _set_y(self, v: float) -> None:
        old, self._y = self._y, v
        if self.buttons:
            self.update(self._pill_rect(old).united(self._pill_rect(v)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._lay.activate()
        w = self.group.checkedButton()
        if w is not None:
            self._pill.jump(w.y())

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.group.checkedButton() is not None and self._y >= 0:
            r = self._pill_rect(self._y)
            p = QPainter(self)
            p.drawPixmap(r.topLeft(), glass(r.width(), r.height(), self.devicePixelRatioF(), GlassSpec("nav", Radius.CONTROL, _PILL)))


class WindowButton(LiquidGlassIconButton):
    """Minimise / maximise / close."""

    def __init__(self, icon: str, tooltip: str, danger: bool = False, parent: QWidget | None = None):
        super().__init__(icon, tooltip, "ghost", "sm", parent)
        self._red = danger
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def paint_extra(self, p: QPainter, base: float) -> None:
        if self._red and self._h > .01:
            r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setOpacity(base * self._h)
            p.fillPath(shape(r, Radius.SMALL), theme.color("error", .55))
