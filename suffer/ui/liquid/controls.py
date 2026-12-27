"""Slider, toggle, checkbox, radio button, progress bar, scroll bar and tabs. All keep the behaviour of their native Qt class."""
from __future__ import annotations
from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QProgressBar, QRadioButton, QScrollArea, QScrollBar,
                               QSizePolicy, QSlider, QStyle, QStyleOptionSlider, QWidget)

from .buttons import KEYBOARD, Interactive
from .effects import Motion, Tween
from .icons import draw_icon
from .painter import GlassSpec, glass, shape
from .theme import font, mix, theme, white
from .tokens import HALO, Radius, Timing, Type

_CTL = (HALO,) * 4


def _blit(p: QPainter, x: float, y: float, w: int, h: int, dpr: float, spec: GlassSpec, opacity: float = 1.0) -> None:
    if opacity > .004:
        old = p.opacity()
        p.setOpacity(old * opacity)
        p.drawPixmap(QPointF(x, y), glass(w, h, dpr, spec))
        p.setOpacity(old)


# ---------------------------------------------------------------- toggle / checkbox / radio
class _Switch(Interactive):
    """Shared by toggle, checkbox and radio: `_on` runs from 0 to 1 with the checked state."""

    def _init_switch(self, checked: bool) -> None:
        self._on = 1.0 if checked else 0.0
        self._on_tw: Tween | None = None
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(Type.LABEL))
        self.toggled.connect(self._animate_state)

    def _set_on(self, v: float):
        self._on = v
        self.update()

    def _animate_state(self, on: bool) -> None:
        if self._on_tw is None:
            self._on_tw = Tween(self, self._set_on, Timing.HOVER, initial=self._on)
        (self._on_tw.to if self.isVisible() else self._on_tw.jump)(1.0 if on else 0.0)

    def set_state(self, on: bool) -> None:
        """Change the state without emitting `toggled` and without an animation."""
        old = self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(old)
        shown = 1.0 if self.isChecked() else 0.0          # not `on`: the last checked radio button of a group cannot be unchecked
        if self._on_tw is not None:
            self._on_tw.jump(shown)
        self._on = shown
        self.update()

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)


class LiquidGlassToggle(_Switch, QCheckBox):
    W, H, KNOB = 44, 24, 18

    def __init__(self, checked: bool = False, name: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._init_switch(checked)
        self.setFixedSize(self.W + 2 * HALO, self.H + 2 * HALO)
        if name:
            self.setAccessibleName(name)

    def sizeHint(self) -> QSize:
        return QSize(self.W + 2 * HALO, self.H + 2 * HALO)

    def paintEvent(self, _):
        p, d = QPainter(self), self.devicePixelRatioF()
        if not self.isEnabled():
            p.setOpacity(.42)
        w, h, r = self.width(), self.height(), self.H / 2
        _blit(p, 0, 0, w, h, d, GlassSpec("track", r, _CTL), 1 - self._on)
        _blit(p, 0, 0, w, h, d, GlassSpec("track-on", r, _CTL), self._on)
        _blit(p, 0, 0, w, h, d, GlassSpec("track", r, _CTL, "hover"), self._h * .8)
        k = self.KNOB + 8                                 # the knob pixmap has 4 px of shadow around it
        gap = (self.H - self.KNOB) / 2
        x = HALO + gap + (self.W - self.KNOB - 2 * gap) * self._on
        _blit(p, x - 4, HALO + gap - 4, k, k, d, GlassSpec("knob", self.KNOB / 2, (4, 4, 4, 4)))
        if self._key_focus:
            _blit(p, 0, 0, w, h, d, GlassSpec("track", r, _CTL, "focus"))


class LiquidGlassCheckbox(_Switch, QCheckBox):
    BOX = 20

    def __init__(self, text: str = "", checked: bool = False, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._init_switch(checked)
        self.setFixedHeight(self.BOX + 2 * HALO + 4)

    def sizeHint(self) -> QSize:
        tw = QFontMetrics(self.font()).horizontalAdvance(self.text()) + 12 if self.text() else 0
        return QSize(self.BOX + 2 * HALO + tw, self.height())

    minimumSizeHint = sizeHint

    def _round(self) -> float:
        return 6.5

    def _mark(self, p: QPainter, box: QRectF) -> None:
        p.setOpacity(p.opacity() * self._on)
        s = 15 * (.6 + .4 * self._on)
        draw_icon(p, "check", QRectF(box.center().x() - s / 2, box.center().y() - s / 2, s, s), theme.color("text"), 2.8)

    def paintEvent(self, _):
        p, d = QPainter(self), self.devicePixelRatioF()
        if not self.isEnabled():
            p.setOpacity(.42)
        side, y, base = self.BOX + 2 * HALO, (self.height() - self.BOX) / 2 - HALO, p.opacity()
        rad = self._round()
        _blit(p, 0, y, side, side, d, GlassSpec("check", rad, _CTL))
        _blit(p, 0, y, side, side, d, GlassSpec("primary", rad, _CTL), self._on)
        _blit(p, 0, y, side, side, d, GlassSpec("check", rad, _CTL, "hover"), self._h)
        if self._on > .01:
            self._mark(p, QRectF(HALO, y + HALO, self.BOX, self.BOX))
            p.setOpacity(base)
        if self._key_focus:
            _blit(p, 0, y, side, side, d, GlassSpec("check", rad, _CTL, "focus"))
        if self.text():
            p.setFont(self.font()); p.setPen(theme.color("text"))
            x = side + 4
            text = QFontMetrics(self.font()).elidedText(self.text(), Qt.TextElideMode.ElideRight, max(10, self.width() - x))
            p.drawText(QRectF(x, 0, self.width() - x, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class LiquidGlassRadioButton(_Switch, QRadioButton):
    BOX = 20

    def __init__(self, text: str = "", checked: bool = False, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._init_switch(checked)
        self.setFixedHeight(self.BOX + 2 * HALO + 4)

    sizeHint = LiquidGlassCheckbox.sizeHint
    minimumSizeHint = LiquidGlassCheckbox.sizeHint
    paintEvent = LiquidGlassCheckbox.paintEvent

    def _round(self) -> float:
        return self.BOX / 2

    def _mark(self, p: QPainter, box: QRectF) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(theme.color("text"))
        r = 4.2 * self._on
        p.drawEllipse(box.center(), r, r)


# ---------------------------------------------------------------- slider
class LiquidGlassSlider(QSlider):
    """Horizontal slider that snaps to `step`. The wheel only works while it has the focus, so scrolling a page never changes a setting."""
    KNOB, TRACK = 20, 8

    def __init__(self, minimum: int, maximum: int, value: int, step: int = 1, name: str = "", parent: QWidget | None = None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._step = max(1, step)
        self.setRange(minimum, maximum)
        self.setSingleStep(self._step); self.setPageStep(self._step * 4)
        self.setValue(value)
        self._h, self._key_focus, self._drag = 0.0, False, False
        self._hover = Tween(self, self._set_h, Timing.HOVER)
        self.setFixedHeight(self.KNOB + 2 * HALO + 4)
        self.setMinimumWidth(150)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if name:
            self.setAccessibleName(name)

    def _set_h(self, v: float):
        self._h = v
        self.update()

    def _span(self) -> tuple[float, float]:
        m = HALO + self.KNOB / 2
        return m, max(1.0, self.width() - 2 * m)

    def _value_at(self, x: float) -> int:
        a, w = self._span()
        raw = self.minimum() + min(1.0, max(0.0, (x - a) / w)) * (self.maximum() - self.minimum())
        snapped = self.minimum() + round((raw - self.minimum()) / self._step) * self._step
        return int(min(self.maximum(), max(self.minimum(), snapped)))

    def enterEvent(self, e):
        self._hover.to(1.0); super().enterEvent(e)

    def leaveEvent(self, e):
        if not self._drag:
            self._hover.to(0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.isEnabled():
            e.ignore(); return
        self._drag = True
        self.setSliderDown(True)
        self.setValue(self._value_at(e.position().x()))
        e.accept()

    def mouseMoveEvent(self, e):
        if self._drag:
            self.setValue(self._value_at(e.position().x()))
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.setSliderDown(False)                     # emits sliderReleased
            if not self.rect().contains(e.position().toPoint()):
                self._hover.to(0.0)
        e.accept()

    def wheelEvent(self, e):
        if self.hasFocus() and e.angleDelta().y():
            self.setValue(self.value() + (self._step if e.angleDelta().y() > 0 else -self._step)); e.accept()
        else:
            e.ignore()

    def focusInEvent(self, e):
        self._key_focus = e.reason() in KEYBOARD
        super().focusInEvent(e); self.update()

    def focusOutEvent(self, e):
        self._key_focus = False
        super().focusOutEvent(e); self.update()

    def paintEvent(self, _):
        p, d = QPainter(self), self.devicePixelRatioF()
        if not self.isEnabled():
            p.setOpacity(.42)
        a, span = self._span()
        cy, frac = self.height() / 2, (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        x, th = a + span * frac, self.TRACK + 2 * HALO
        spec = GlassSpec("track", self.TRACK / 2, _CTL)
        _blit(p, 0, cy - th / 2, self.width(), th, d, spec)
        p.save()
        p.setClipRect(QRectF(0, 0, x, self.height()))
        _blit(p, 0, cy - th / 2, self.width(), th, d, GlassSpec("track-on", self.TRACK / 2, _CTL))
        p.restore()
        k = self.KNOB + 8
        if self._h > 0 or self._drag:                     # the knob glows while it is handled
            p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.color("accent", (.26 if self._drag else .16) * max(self._h, .6 if self._drag else 0)))
            p.drawEllipse(QPointF(x, cy), self.KNOB / 2 + 5, self.KNOB / 2 + 5)
        _blit(p, x - k / 2, cy - k / 2, k, k, d, GlassSpec("knob", self.KNOB / 2, (4, 4, 4, 4)))
        if self._key_focus:
            _blit(p, x - k / 2, cy - k / 2, k, k, d, GlassSpec("knob", self.KNOB / 2, (4, 4, 4, 4), "focus"))


# ---------------------------------------------------------------- progress
class LiquidGlassProgressBar(QProgressBar):
    """`set_value(0..100)`, or a negative value for "busy". The busy animation stops whenever the bar cannot be seen."""

    def __init__(self, parent: QWidget | None = None, height: int = 10):
        super().__init__(parent)
        self.setRange(0, 1000)
        self.setTextVisible(False)
        self._bar_h, self._busy, self._shown, self._phase = height, False, 0.0, 0.0
        self.setFixedHeight(height + 2 * HALO)
        self._tw = Tween(self, self._set_shown, 260)
        self._loop: QVariantAnimation | None = None

    def _set_shown(self, v: float):
        self._shown = v
        self.update()

    def isBusy(self) -> bool:
        return self._busy

    def percent(self) -> float:
        return self.value() / 10

    def set_value(self, v: float) -> None:
        self._busy = v < 0
        if self._busy:
            self.setRange(0, 0)                           # also tells accessibility tools that the length is unknown
        else:
            v = max(0.0, min(100.0, float(v)))
            if self.maximum() != 1000:
                self.setRange(0, 1000)
            self.setValue(round(v * 10))
            (self._tw.to if self.isVisible() else self._tw.jump)(v)
        self._run_loop()
        self.update()

    def _run_loop(self) -> None:
        run = self._busy and self.isVisible()
        if run and self._loop is None:
            a = self._loop = QVariantAnimation(self)
            a.setDuration(1500); a.setStartValue(0.0); a.setEndValue(1.0); a.setLoopCount(-1)
            a.setEasingCurve(QEasingCurve.Type.InOutSine)
            a.valueChanged.connect(self._set_phase)
            if Motion.enabled:
                a.start()
            else:
                self._phase = .5                          # reduced motion: a resting bar in the middle
        elif not run and self._loop is not None:
            self._loop.stop(); self._loop.deleteLater(); self._loop = None

    def _set_phase(self, v) -> None:
        self._phase = float(v)
        self.update()

    def showEvent(self, e):
        super().showEvent(e); self._run_loop()

    def hideEvent(self, e):
        super().hideEvent(e); self._run_loop()

    def paintEvent(self, _):
        p, d, w, h = QPainter(self), self.devicePixelRatioF(), self.width(), self.height()
        r = self._bar_h / 2
        _blit(p, 0, 0, w, h, d, GlassSpec("track", r, _CTL))
        full = QRectF(HALO, HALO, w - 2 * HALO, self._bar_h)
        if self._busy:
            bw = full.width() * .30
            x = full.left() + (full.width() + bw) * self._phase - bw
            part = QRectF(x, full.top(), bw, full.height()).intersected(full)
        else:
            part = QRectF(full.left(), full.top(), full.width() * self._shown / 100, full.height())
        if part.width() > 1:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setClipPath(shape(part, r))
            _blit(p, 0, 0, w, h, d, GlassSpec("track-on", r, _CTL))
            tip = QRectF(part.right() - 16, part.top(), 16, part.height())
            p.fillRect(tip, white(.16))                   # a brighter head


# ---------------------------------------------------------------- scrolling
class LiquidGlassScrollbar(QScrollBar):
    """A slim glass handle without arrows; it gets wider under the pointer."""

    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Vertical, parent: QWidget | None = None):
        super().__init__(orientation, parent)
        o, s = ("vertical", "width") if orientation == Qt.Orientation.Vertical else ("horizontal", "height")
        # the style sheet only defines the geometry (so native dragging and paging match); the painting is below
        self.setStyleSheet(f"QScrollBar:{o}{{background:transparent;{s}:12px;margin:0;border:none;}} QScrollBar::handle:{o}{{background:transparent;min-{'height' if s == 'width' else 'width'}:44px;}}"
                           f"QScrollBar::add-line:{o},QScrollBar::sub-line:{o}{{width:0;height:0;}} QScrollBar::add-page:{o},QScrollBar::sub-page:{o}{{background:transparent;}}")
        self._h = 0.0
        self._hover = Tween(self, self._set_h, Timing.HOVER)

    def _set_h(self, v: float):
        self._h = v
        self.update()

    def enterEvent(self, e):
        self._hover.to(1.0); super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover.to(0.0); super().leaveEvent(e)

    def handle_rect(self) -> QRectF:
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        return QRectF(self.style().subControlRect(QStyle.ComplexControl.CC_ScrollBar, opt, QStyle.SubControl.SC_ScrollBarSlider, self))

    def paintEvent(self, _):
        if self.maximum() <= self.minimum():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, thick = self.handle_rect(), 5 + 3 * self._h
        if self.orientation() == Qt.Orientation.Vertical:
            r = QRectF(self.width() - thick - 2, r.top() + 2, thick, max(12.0, r.height() - 4))
        else:
            r = QRectF(r.left() + 2, self.height() - thick - 2, max(12.0, r.width() - 4), thick)
        c = mix(white(.24), theme.color("accent", .72), max(self._h * .75, 1.0 if self.isSliderDown() else 0.0))
        path = shape(r, thick / 2)
        p.fillPath(path, c)
        p.setPen(white(.22 + .2 * self._h)); p.drawPath(path)


class LiquidScrollArea(QScrollArea):
    """Transparent, frameless scroll area with a glass scroll bar."""

    def __init__(self, content: QWidget | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBar(LiquidGlassScrollbar(Qt.Orientation.Vertical, self))
        self.viewport().setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if content is not None:
            self.setWidget(content)

    def setWidget(self, w: QWidget) -> None:
        super().setWidget(w)
        w.setAutoFillBackground(False)                    # QScrollArea switches this on, which would hide the background

    @staticmethod
    def _reveal(lay, depth: int = 2) -> None:
        """Show widgets that were just added. Qt does it one by one with queued events, and a layout ignores them until then."""
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if w is None:
                continue
            if w.isHidden() and not w.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide):
                w.setVisible(True)
            if depth and w.layout() is not None and not w.isHidden():
                LiquidScrollArea._reveal(w.layout(), depth - 1); w.layout().activate()

    def fit(self) -> None:
        """Give the content the height it needs right now. Call it after filling a list that is on screen."""
        w = self.widget()
        lay = w.layout() if w is not None else None
        if lay is not None and self.isVisible():
            self._reveal(lay)
            lay.activate()
            width = self.viewport().width()
            need = lay.totalHeightForWidth(width) if lay.hasHeightForWidth() else lay.totalMinimumSize().height()
            if w.height() != max(need, self.viewport().height()):
                w.resize(width, max(need, self.viewport().height()))

    def eventFilter(self, o, e) -> bool:
        # QScrollArea resizes its content only some event rounds after new rows were added. Until then they would be painted squashed
        # on top of each other for a frame or two.
        if e.type() == QEvent.Type.LayoutRequest and o is self.widget():
            self.fit()
        return super().eventFilter(o, e)


# ---------------------------------------------------------------- tabs
class LiquidGlassTab(Interactive, QAbstractButton):
    def __init__(self, text: str, icon: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setText(text); self.setCheckable(True)
        self._icon = icon
        self.setFont(font(Type.LABEL, True))
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def sizeHint(self) -> QSize:
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self.text()) + (23 if self._icon else 0) + 28, 32)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        c = mix(theme.color("text2"), theme.color("text"), 1.0 if self.isChecked() else self._h)
        tw = QFontMetrics(self.font()).horizontalAdvance(self.text())
        x = (self.width() - tw - (23 if self._icon else 0)) / 2
        if self._icon:
            draw_icon(p, self._icon, QRectF(x, self.height() / 2 - 8, 16, 16), c); x += 23
        p.setFont(self.font()); p.setPen(c)
        p.drawText(QRectF(x, 0, tw + 4, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self._key_focus:
            p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(theme.color("accent2", .95))
            p.drawPath(shape(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), Radius.SMALL))


class LiquidGlassTabBar(QWidget):
    """Segmented control: a sunken strip with one glass pill that glides to the chosen tab. Arrow keys work."""
    currentChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.tabs: list[LiquidGlassTab] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(HALO + 3, HALO + 3, HALO + 3, HALO + 3); self._lay.setSpacing(2)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._x, self._w = 0.0, 0.0
        self._from, self._to = (0.0, 0.0), (0.0, 0.0)
        self._slide = Tween(self, self._set_slide, Timing.SELECT, initial=1.0)

    def addTab(self, text: str, icon: str | None = None) -> int:
        i, t = len(self.tabs), LiquidGlassTab(text, icon, self)
        self.tabs.append(t); self._group.addButton(t, i); self._lay.addWidget(t)
        if i == 0:
            t.setChecked(True)
        t.toggled.connect(lambda on, idx=i: self._on_toggled(idx, on))
        return i

    def currentIndex(self) -> int:
        return self._group.checkedId()

    def setCurrentIndex(self, i: int) -> None:
        if 0 <= i < len(self.tabs):
            self.tabs[i].setChecked(True)

    def _on_toggled(self, i: int, on: bool) -> None:
        if on:
            self._from, self._to = (self._x, self._w), self._goal(i)
            if self.isVisible():
                self._slide.jump(0.0); self._slide.to(1.0)
            else:
                self._slide.jump(1.0)
            self.currentChanged.emit(i)

    def _goal(self, i: int) -> tuple[float, float]:
        g = self.tabs[i].geometry() if 0 <= i < len(self.tabs) else self.rect()
        return float(g.x()), float(g.width())

    def _set_slide(self, t: float) -> None:
        self._x = self._from[0] + (self._to[0] - self._from[0]) * t
        self._w = self._from[1] + (self._to[1] - self._from[1]) * t
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._lay.activate()
        self._x, self._w = self._goal(self.currentIndex())
        self._to = (self._x, self._w)

    def showEvent(self, e):
        super().showEvent(e)
        self._lay.activate()
        self._x, self._w = self._goal(self.currentIndex())

    def paintEvent(self, _):
        p, d = QPainter(self), self.devicePixelRatioF()
        _blit(p, 0, 0, self.width(), self.height(), d, GlassSpec("inset", Radius.CONTROL + 1, _CTL))
        if self._w > 4:
            y = HALO + 3 - 4
            _blit(p, self._x - 4, y, round(self._w) + 8, self.height() - 2 * y, d, GlassSpec("nav", Radius.SMALL + 1, (4, 4, 4, 4)))
