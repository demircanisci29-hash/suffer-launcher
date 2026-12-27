"""Dialogs, message boxes, menus and notifications.

    dlg = LiquidGlassDialog("Title", parent); dlg.body.addWidget(...); dlg.add_button("Save", "primary").clicked.connect(dlg.accept)
    if ask(self, "Delete world", "Permanently delete it?", yes="Delete", danger=True): ...
    name, ok = ask_text(self, "Rename", "Name", "Old name")"""
from __future__ import annotations
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QFontMetrics, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QMenu, QSizeGrip, QVBoxLayout, QWidget

from ..anim import later
from .buttons import LiquidGlassButton, LiquidGlassIconButton
from .controls import LiquidGlassCheckbox
from .effects import Tween
from .icons import draw_icon, icon
from .inputs import LiquidGlassInput, LiquidGlassTextArea
from .painter import GlassSpec, body_rect, glass, shape
from .text import label
from .theme import font, theme
from .tokens import Radius, Timing, Type

_PAD = (16, 12, 16, 22)
TONES = {"info": ("info", "accent2"), "success": ("success", "success"), "warning": ("warning", "warning"), "error": ("error", "error"), "question": ("question", "accent")}


class ToneIcon(QWidget):
    """A status icon in a softly glowing circle."""

    def __init__(self, tone: str = "info", size: int = 40, parent: QWidget | None = None):
        super().__init__(parent)
        self._tone = tone
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        name, role = TONES.get(self._tone, TONES["info"])
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(theme.color(role, .5)); p.setBrush(theme.color(role, .15)); p.drawEllipse(r)
        s = self.width() * .55
        draw_icon(p, name, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), theme.color(role))


class LiquidGlassDialog(QDialog):
    """Frameless glass dialog with its own title bar. Content goes into `body`, buttons into the footer (`add_button`)."""

    def __init__(self, title: str = "", parent: QWidget | None = None, width: int = 480, height: int = 0, subtitle: str = "", closable: bool = True, resizable: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.closable = closable
        l, t, r, b = _PAD
        root = QVBoxLayout(self); root.setContentsMargins(l + 24, t + 18, r + 24, b + 20); root.setSpacing(12)
        head = QHBoxLayout(); head.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(3)
        self.title_lbl = label(title, 19, True, wrap=True); col.addWidget(self.title_lbl)
        self.sub_lbl = label(subtitle, Type.CAPTION, False, "text2", wrap=True); self.sub_lbl.setVisible(bool(subtitle)); col.addWidget(self.sub_lbl)
        head.addLayout(col, 1)
        self._x = LiquidGlassIconButton("close", "Close", size="sm"); self._x.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._x.clicked.connect(self.reject); self._x.setVisible(closable)
        head.addWidget(self._x, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)
        self.body = QVBoxLayout(); self.body.setSpacing(10); root.addLayout(self.body, 1)
        self._foot = QHBoxLayout(); self._foot.setSpacing(4); self._foot.addStretch(1)
        self._has_foot = False
        self._root = root
        self.setMinimumWidth(width + l + r)
        if height:
            self.setMinimumHeight(min(height, 420) + t + b); self.resize(width + l + r, height + t + b)
        self._grip = QSizeGrip(self) if resizable else None
        if self._grip:
            self._grip.setFixedSize(18, 18); self._grip.setStyleSheet("background:transparent;image:none;")
        self._opening = Tween(self, self._set_opening, Timing.DIALOG)
        self._at: QPoint | None = None
        self._dimmed: QWidget | None = None

    # ---- content helpers
    def _footer(self) -> QHBoxLayout:
        if not self._has_foot:
            self._has_foot = True
            self._root.addSpacing(4); self._root.addLayout(self._foot)
        return self._foot

    def add_button(self, text: str, variant: str = "secondary", icon_name: str | None = None, left: bool = False) -> LiquidGlassButton:
        b = LiquidGlassButton(text, icon_name, variant, "md")
        foot = self._footer()
        foot.insertWidget(0, b) if left else foot.addWidget(b)
        return b

    def add_note(self, text: str, role: str = "text2") -> QWidget:
        l = label(text, Type.CAPTION, False, role, wrap=True)
        self.body.addWidget(l)
        return l

    # ---- window behaviour
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < _PAD[1] + 62 and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._grip:
            self._grip.move(self.width() - _PAD[2] - 20, self.height() - _PAD[3] - 20)

    def showEvent(self, e):
        super().showEvent(e)
        top = self.parentWidget().window() if self.parentWidget() else None
        if self._at is None:
            area = (top.screen() if top else self.screen()).availableGeometry()
            c = top.frameGeometry().center() if top and top.isVisible() and not top.isMinimized() else area.center()
            x = max(area.left(), min(c.x() - self.width() // 2, area.right() - self.width()))
            y = max(area.top(), min(c.y() - self.height() // 2, area.bottom() - self.height()))
            self._at = QPoint(x, y)
            self._opening.jump(0.0); self._opening.to(1.0)
        if top is not None and hasattr(top, "set_dimmed") and self._dimmed is None and self.isModal():
            self._dimmed = top; top.set_dimmed(True)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self._dimmed is not None:
            self._dimmed.set_dimmed(False); self._dimmed = None

    def exec(self) -> int:
        """Like QDialog.exec. Afterwards the dialog is deleted, but only when the calling code returns to the event loop: results
        can still be read."""
        self.setModal(True)                               # before showing, so that the window behind is dimmed
        r = super().exec()
        self.deleteLater()
        return r

    def _set_opening(self, v: float) -> None:
        self.setWindowOpacity(v)
        if self._at is not None and v < 1.0:
            self.move(self._at + QPoint(0, round(14 * (1 - v))))
        elif self._at is not None and self._opening.target == 1.0:
            self.move(self._at)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape and not self.closable:
            e.accept(); return                            # a running task must not be orphaned silently
        super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), GlassSpec("popup", 22, _PAD)))


# ---------------------------------------------------------------- message boxes
class LiquidGlassMessageBox(LiquidGlassDialog):
    def __init__(self, parent: QWidget | None, title: str, text: str, tone: str = "info", info: str = "", details: str = "", checkbox: str = "", checked: bool = False, width: int = 440):
        super().__init__(title, parent, width=max(width, 560) if details else width)
        self.result_key = ""
        self.setAccessibleDescription(f"{text}\n{info}".strip())
        row = QHBoxLayout(); row.setSpacing(16)
        row.addWidget(ToneIcon(tone), 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(6)
        self.text_lbl = label(text, Type.BODY, bool(info), wrap=True); col.addWidget(self.text_lbl)
        if info:
            self.info_lbl = label(info, Type.LABEL, False, "text2", wrap=True); col.addWidget(self.info_lbl)
        for l in (self.text_lbl, getattr(self, "info_lbl", None)):
            if l is not None:
                l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addLayout(col, 1); self.body.addLayout(row)
        self.check = LiquidGlassCheckbox(checkbox, checked) if checkbox else None
        if self.check:
            self.body.addWidget(self.check)
        if details:
            self.details = LiquidGlassTextArea(details, read_only=True, mono=True); self.details.setMinimumHeight(190); self.details.hide()
            self.body.addWidget(self.details, 1)
            b = self.add_button("Show details", "ghost", "logs", left=True)

            def flip():
                on = not self.details.isVisible()
                self.details.setVisible(on); b.setText("Hide details" if on else "Show details"); self.adjustSize()
            b.clicked.connect(flip)

    def add_choice(self, key: str, text: str, variant: str = "secondary", default: bool = False, icon_name: str | None = None) -> LiquidGlassButton:
        b = self.add_button(text, variant, icon_name)
        b.clicked.connect(lambda: self._choose(key))
        if default:
            b.setAutoDefault(True); b.setDefault(True); later(0, b, b.setFocus)
        return b

    def _choose(self, key: str) -> None:
        self.result_key = key
        self.accept()

    def run(self) -> str:
        """Show the box; returns the key of the chosen button ("" if it was closed)."""
        self.exec()
        return self.result_key


def ask(parent: QWidget | None, title: str, text: str, yes: str = "Yes", no: str = "Cancel", danger: bool = False, info: str = "") -> bool:
    """A question. The safe answer has the focus, so Enter never confirms something destructive."""
    box = LiquidGlassMessageBox(parent, title, text, "warning" if danger else "question", info)
    box.add_choice("no", no, "secondary", default=danger)
    box.add_choice("yes", yes, "destructive" if danger else "primary", default=not danger)
    return box.run() == "yes"


def tell(parent: QWidget | None, title: str, text: str, tone: str = "info", info: str = "", details: str = "") -> None:
    box = LiquidGlassMessageBox(parent, title, text, tone, info, details)
    box.add_choice("ok", "Close", "primary", default=True)
    box.run()


def warn(parent: QWidget | None, title: str, text: str, info: str = "", details: str = "") -> None:
    tell(parent, title, text, "warning", info, details)


def ask_text(parent: QWidget | None, title: str, prompt: str, text: str = "", ok: str = "OK", password: bool = False, danger: bool = False) -> tuple[str, bool]:
    dlg = LiquidGlassDialog(title, parent, width=420)
    dlg.body.addWidget(label(prompt, Type.LABEL, False, "text2", wrap=True))
    edit = LiquidGlassInput(text); edit.setAccessibleName(prompt)
    if password:
        edit.setEchoMode(QLineEdit.EchoMode.Password)
    dlg.body.addWidget(edit)
    dlg.add_button("Cancel").clicked.connect(dlg.reject)
    dlg.add_button(ok, "destructive" if danger else "primary").clicked.connect(dlg.accept)
    edit.returnPressed.connect(dlg.accept)
    edit.selectAll(); later(0, edit, edit.setFocus)
    done = dlg.exec() == QDialog.DialogCode.Accepted
    return edit.text(), done


# ---------------------------------------------------------------- menu
class LiquidGlassMenu(QMenu):
    PAD = (14, 14, 14, 14)                                # equal on all sides: QMenu cannot handle uneven padding

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(f"QMenu{{background:transparent;border:none;padding:{self.PAD[0] + 6}px;}}")
        self.setFont(font(Type.LABEL))
        self._fade = Tween(self, self.setWindowOpacity, 120)

    def add(self, text: str, icon_name: str | None = None, run: Callable[[], None] | None = None, danger: bool = False) -> QAction:
        a = self.addAction(icon(icon_name, "error" if danger else "text2"), text) if icon_name else self.addAction(text)
        if run is not None:
            a.triggered.connect(lambda *_: run())
        return a

    def open_at(self, anchor: QWidget):
        """Open below `anchor`, right edges aligned; returns the chosen action."""
        w = self.sizeHint().width()
        return self.exec(anchor.mapToGlobal(QPoint(anchor.width() - w + self.PAD[2] - 4, anchor.height() - self.PAD[1])))

    def showEvent(self, e):
        self._fade.jump(0.0); super().showEvent(e); self._fade.to(1.0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), GlassSpec("popup", Radius.CONTROL + 2, self.PAD)))
        p.end()
        super().paintEvent(e)


# ---------------------------------------------------------------- notifications
class LiquidGlassNotification(QWidget):
    """A small message that disappears by itself (not while the pointer is on it). Click to dismiss or run its action."""
    WIDTH = 348
    PAD = (12, 8, 12, 16)

    def __init__(self, title: str, text: str = "", tone: str = "info", on_click: Callable[[], None] | None = None, seconds: float = 5.0, parent: QWidget | None = None):
        super().__init__(parent)
        self.title, self.text, self.tone, self._click = title, text, tone, on_click
        self._t = 0.0
        self.setAccessibleName(f"{title}. {text}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        fm = QFontMetrics(font(Type.CAPTION))
        self._text_h = fm.boundingRect(0, 0, self.WIDTH - 94, 400, int(Qt.TextFlag.TextWordWrap), text).height() if text else 0
        self._text_h = min(self._text_h, fm.lineSpacing() * 4)
        l, t, r, b = self.PAD
        self.setFixedSize(self.WIDTH + l + r, max(56, 38 + self._text_h + (4 if text else 0) + 8) + t + b)
        self._life = QTimer(self); self._life.setSingleShot(True); self._life.setInterval(int(seconds * 1000)); self._life.timeout.connect(self.dismiss)
        self._tw = Tween(self, self._set_t, Timing.TOAST, on_done=self._settled)
        self.closed: Callable[["LiquidGlassNotification"], None] | None = None
        self._closing = False

    def _set_t(self, v: float) -> None:
        self._t = v; self.update()

    def appear(self) -> None:
        self.show(); self.raise_()
        self._tw.to(1.0); self._life.start()

    def dismiss(self) -> None:
        if not self._closing:
            self._closing = True; self._life.stop(); self._tw.to(0.0)

    def _settled(self) -> None:
        if self._closing:
            self.hide()
            if self.closed:
                self.closed(self)
            self.deleteLater()

    def enterEvent(self, e):
        self._life.stop(); super().enterEvent(e)

    def leaveEvent(self, e):
        if not self._closing:
            self._life.start()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()) and not self._closing:
            if self._click:
                self._click()
            self.dismiss()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(self._t); p.translate(26 * (1 - self._t), 0)
        spec = GlassSpec("popup", Radius.ROW, self.PAD)
        p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), spec))
        r = body_rect(self.width(), self.height(), spec)
        name, role = TONES.get(self.tone, TONES["info"])
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(shape(QRectF(r.left() + 9, r.top() + 12, 3, r.height() - 24), 1.5), theme.color(role))
        draw_icon(p, name, QRectF(r.left() + 23, r.top() + 17, 22, 22), theme.color(role))
        x = r.left() + 58
        p.setFont(font(Type.LABEL, True)); p.setPen(theme.color("text"))
        tr = QRectF(x, r.top() + 11, r.right() - x - 14, 20) if self.text else QRectF(x, r.top(), r.right() - x - 14, r.height())
        p.drawText(tr, Qt.AlignmentFlag.AlignVCenter, QFontMetrics(p.font()).elidedText(self.title, Qt.TextElideMode.ElideRight, int(tr.width())))
        if self.text:
            p.setFont(font(Type.CAPTION)); p.setPen(theme.color("text2"))
            p.drawText(QRectF(x, r.top() + 33, r.right() - x - 14, self._text_h + 2), int(Qt.TextFlag.TextWordWrap), self.text)


class NotificationCenter(QObject):
    """Stacks notifications in the lower right corner of a window."""
    MAX = 4

    def __init__(self, host: QWidget, margin: Callable[[], QPointF] | None = None):
        super().__init__(host)
        self._host, self._margin = host, margin or (lambda: QPointF(10, 10))
        self.items: list[LiquidGlassNotification] = []
        host.installEventFilter(self)

    def notify(self, title: str, text: str = "", tone: str = "info", on_click: Callable[[], None] | None = None, seconds: float = 5.0) -> LiquidGlassNotification:
        for old in self.items:                            # the same message again only stays longer
            if (old.title, old.text, old.tone) == (title, text, tone) and not old._closing:
                old._life.start(); return old
        n = LiquidGlassNotification(title, text, tone, on_click, seconds, self._host)
        n.closed = self._gone
        self.items.append(n)
        for extra in self.items[:-self.MAX]:
            extra.dismiss()
        self._place(); n.appear()
        return n

    def _gone(self, n: LiquidGlassNotification) -> None:
        if n in self.items:
            self.items.remove(n)
        self._place()

    def _place(self) -> None:
        m = self._margin()
        y = self._host.height() - m.y()
        for n in reversed(self.items):
            y -= n.height() - 8
            n.move(int(self._host.width() - m.x() - n.width()), int(y))

    def eventFilter(self, _o, e) -> bool:
        if e.type() == QEvent.Type.Resize and self.items:
            self._place()
        return False


__all__ = ["LiquidGlassDialog", "LiquidGlassMenu", "LiquidGlassMessageBox", "LiquidGlassNotification", "NotificationCenter", "ToneIcon", "ask", "ask_text", "tell", "warn"]
