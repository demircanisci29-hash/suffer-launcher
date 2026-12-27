"""Glass buttons. All of them are real QPushButtons: keyboard, accessibility and button groups work as usual."""
from __future__ import annotations
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from .effects import Motion, Tween
from .icons import draw_icon
from .painter import GlassSpec, body_rect, glass, shape
from .theme import black, font, mix, theme, white
from .tokens import CONTROL_HEIGHT, HALO, Radius, Timing, Type

VARIANTS = ("primary", "secondary", "destructive", "ghost", "launch")
KEYBOARD = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)


class Interactive:
    """Mixin: hover, press and keyboard-focus state for painted controls. The tweens are created when they are first needed, so a
    list with hundreds of controls stays cheap."""
    _h = _p = 0.0
    _hover_tw: Tween | None = None
    _press_tw: Tween | None = None
    _key_focus = False

    def _set_h(self, v: float):
        self._h = v
        self.update()

    def _set_p(self, v: float):
        self._p = v
        self.update()

    def _hover_to(self, v: float):
        if self._hover_tw is None:
            self._hover_tw = Tween(self, self._set_h, Timing.HOVER, initial=self._h)
        self._hover_tw.to(v)

    def _press_to(self, v: float):
        if self._press_tw is None:
            self._press_tw = Tween(self, self._set_p, Timing.PRESS, initial=self._p)
        self._press_tw.to(v)

    def enterEvent(self, e):
        if self.isEnabled():
            self._hover_to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self._h:
            self._hover_to(0.0)
        if self._p:
            self._press_to(0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._press_to(1.0)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self._p or self._press_tw:
            self._press_to(0.0)
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Space and self.isEnabled() and not e.isAutoRepeat():
            self._press_to(1.0)
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Space and self._press_tw:
            self._press_to(0.0)
        super().keyReleaseEvent(e)

    def focusInEvent(self, e):
        self._key_focus = e.reason() in KEYBOARD
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._key_focus = False
        self.update()
        super().focusOutEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.EnabledChange:
            for tw in (self._hover_tw, self._press_tw):
                if tw is not None:
                    tw.jump(0.0)
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
        super().changeEvent(e)

    def setToolTip(self, text: str):
        from .tooltip import set_tooltip
        set_tooltip(self, text)


class LiquidGlassButton(Interactive, QPushButton):
    """variant: primary | secondary | destructive | ghost | launch     size: sm | md | lg | xl"""
    takes_light = False
    _KIND = {"primary": "primary", "secondary": "button", "destructive": "danger", "ghost": "ghost", "launch": "launch"}
    _FONT = {"sm": Type.CAPTION, "md": Type.LABEL, "lg": Type.BODY, "xl": 20}
    _PADX = {"sm": 11, "md": 15, "lg": 20, "xl": 34}

    def __init__(self, text: str = "", icon: str | None = None, variant: str = "secondary", size: str = "md", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._icon, self._variant, self._size = icon, variant if variant in VARIANTS else "secondary", size
        self._pad = (HALO,) * 4
        self._loading = False
        self._spin = 0.0
        self._spin_anim: QVariantAnimation | None = None
        self.setAutoDefault(False)                        # Enter in a text field must not press a random button
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(self._FONT[size], size != "sm" or variant == "primary"))
        self.setFixedHeight(CONTROL_HEIGHT[size] + self._pad[1] + self._pad[3])
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

    # ---- properties
    def variant(self) -> str:
        return self._variant

    def setVariant(self, v: str) -> None:
        if v in VARIANTS and v != self._variant:
            self._variant = v
            self.update()

    def iconName(self) -> str | None:
        return self._icon

    def setIconName(self, name: str | None) -> None:
        if name != self._icon:
            self._icon = name
            self.updateGeometry(); self.update()

    def setText(self, text: str) -> None:
        if text != self.text():
            super().setText(text)
            self.updateGeometry(); self.update()

    def isLoading(self) -> bool:
        return self._loading

    def setLoading(self, on: bool) -> None:
        """Shows a spinner and ignores clicks. The spinner runs only while it can be seen."""
        if on == self._loading:
            return
        self._loading = on
        self.setCursor(Qt.CursorShape.BusyCursor if on else Qt.CursorShape.PointingHandCursor)
        self._run_spinner()
        self.updateGeometry(); self.update()

    def _run_spinner(self) -> None:
        run = self._loading and self.isVisible() and Motion.enabled
        if run and self._spin_anim is None:
            a = self._spin_anim = QVariantAnimation(self)
            a.setDuration(900); a.setStartValue(0.0); a.setEndValue(360.0); a.setLoopCount(-1)
            a.valueChanged.connect(self._set_spin)
            a.start()
        elif not run and self._spin_anim is not None:
            self._spin_anim.stop(); self._spin_anim.deleteLater(); self._spin_anim = None

    def _set_spin(self, v) -> None:
        self._spin = float(v)
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._run_spinner()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._run_spinner()

    def mousePressEvent(self, e):
        if self._loading:
            e.accept(); return
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if self._loading and e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            e.accept(); return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.isEnabled():
            self.click(); return
        super().keyPressEvent(e)

    # ---- geometry
    def _icon_size(self) -> int:
        return {"sm": 15, "md": 17, "lg": 19, "xl": 24}[self._size] if (self._icon or self._loading) else 0

    def _gap(self) -> int:
        return ({"sm": 6, "md": 8, "lg": 9, "xl": 13}[self._size]) if self._icon_size() and self.text() else 0

    def sizeHint(self) -> QSize:
        tw = QFontMetrics(self.font()).horizontalAdvance(self.text()) if self.text() else 0
        pad = self._PADX[self._size] if self.text() else (CONTROL_HEIGHT[self._size] - self._icon_size()) / 2
        return QSize(int(tw + self._icon_size() + self._gap() + pad * 2 + self._pad[0] + self._pad[2] + 1), self.height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # ---- painting
    def _spec(self, state: str = "rest") -> GlassSpec:
        return GlassSpec(self._KIND[self._variant], self._radius(), self._pad, state)

    def _radius(self) -> float:
        return {"sm": Radius.SMALL, "md": Radius.CONTROL, "lg": 14, "xl": 22}[self._size]

    def _ink(self) -> QColor:
        if self._variant == "destructive":
            return mix(theme.color("error"), white(1), .62)
        if self._variant == "ghost":
            return mix(theme.color("text2"), theme.color("text"), self._h)
        return theme.color("text")

    def paintEvent(self, _):
        w, h, dpr = self.width(), self.height(), self.devicePixelRatioF()
        p = QPainter(self)
        base = 1.0 if self.isEnabled() else .42
        p.setOpacity(base)
        if self._p > 0:
            s, c = 1 - .024 * self._p, QPointF(w / 2, h / 2)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(c); p.scale(s, s); p.translate(-c)
        p.drawPixmap(0, 0, glass(w, h, dpr, self._spec()))
        for state, v in (("hover", self._h), ("press", self._p)):
            if v > .004:
                p.setOpacity(base * v)
                p.drawPixmap(0, 0, glass(w, h, dpr, self._spec(state)))
        self.paint_extra(p, base)
        p.setOpacity(base)
        self.paint_content(p, body_rect(w, h, self._spec()))
        if self._key_focus and self.isEnabled():
            p.resetTransform()
            p.drawPixmap(0, 0, glass(w, h, dpr, self._spec("focus")))

    def paint_extra(self, p: QPainter, base: float) -> None:
        """Hook for subclasses: drawn above the glass, below the text."""

    def paint_content(self, p: QPainter, r: QRectF) -> None:
        text, ic, gap, ink = self.text(), self._icon_size(), self._gap(), self._ink()
        fm = QFontMetrics(self.font())
        room = r.width() - 12 - ic - gap
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(room)) if text else ""
        tw = fm.horizontalAdvance(text) if text else 0
        x = r.center().x() - (ic + gap + tw) / 2
        if ic:
            box = QRectF(x, r.center().y() - ic / 2, ic, ic)
            if self._loading:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(QPen(QColor(ink.red(), ink.green(), ink.blue(), 60), 2)); p.drawEllipse(box.adjusted(1.5, 1.5, -1.5, -1.5))
                p.setPen(QPen(ink, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawArc(box.adjusted(1.5, 1.5, -1.5, -1.5), int(-self._spin * 16), 100 * 16)
            else:
                draw_icon(p, self._icon, box, ink, 2.0 if self._size == "xl" else 1.8)
        if text:
            p.setFont(self.font())
            if self._size == "xl":                        # a soft shadow keeps the big label crisp on the bright glass
                p.setPen(black(.38)); p.drawText(QRectF(x + ic + gap, r.top() + 1.2, tw + 4, r.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            p.setPen(ink)
            p.drawText(QRectF(x + ic + gap, r.top(), tw + 4, r.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class LiquidGlassIconButton(LiquidGlassButton):
    """A square button with only an icon. The tooltip is also its accessible name."""

    def __init__(self, icon: str, tooltip: str = "", variant: str = "ghost", size: str = "md", parent: QWidget | None = None):
        super().__init__("", icon, variant, size, parent)
        side = CONTROL_HEIGHT[size] + 2 * HALO
        self.setFixedSize(side, side)
        if tooltip:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)


class LaunchButton(LiquidGlassButton):
    """The Launch button: the strongest glass in the launcher, with a coloured halo and one glint of light when hovered."""

    def __init__(self, text: str = "Launch", parent: QWidget | None = None):
        super().__init__(text, "play", "launch", "xl", parent)
        self._pad = (15, 12, 15, 18)
        self._danger = False
        self.setFixedHeight(CONTROL_HEIGHT["xl"] + self._pad[1] + self._pad[3])
        self.setMinimumWidth(236)
        self._glint = 1.0
        self._glint_tw = Tween(self, self._set_glint, 620, initial=1.0)

    def _set_glint(self, v: float) -> None:
        self._glint = v
        self.update()

    def setDanger(self, on: bool) -> None:
        """Red glass while the button cancels or stops something."""
        if on != self._danger:
            self._danger = on
            self.update()

    def isDanger(self) -> bool:
        return self._danger

    def _spec(self, state: str = "rest") -> GlassSpec:
        return GlassSpec("launch-danger" if self._danger else "launch", self._radius(), self._pad, state)

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.isEnabled() and Motion.enabled:
            self._glint_tw.jump(0.0)
            self._glint_tw.to(1.0)

    def paint_extra(self, p: QPainter, base: float) -> None:
        if not 0 < self._glint < 1:
            return
        r = body_rect(self.width(), self.height(), self._spec())
        x = r.left() - 90 + (r.width() + 180) * self._glint
        g = QLinearGradient(QPointF(x - 46, r.top()), QPointF(x + 46, r.top() + 34))
        g.setColorAt(0, white(0)); g.setColorAt(.5, white(.30 * (1 - self._glint * .5))); g.setColorAt(1, white(0))
        p.setOpacity(base); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(shape(r, self._radius()), g)
