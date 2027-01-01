"""Text input, text area, rich-text view and dropdown."""
from __future__ import annotations
from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QAction, QFontMetrics, QGuiApplication, QPainter, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QLineEdit, QListView, QPlainTextEdit, QStyle, QStyledItemDelegate, QTextBrowser, QWidget)

from .controls import LiquidGlassScrollbar
from .effects import Tween
from .icons import draw_icon, icon
from .painter import GlassSpec, body_rect, glass, shape
from .theme import font, mix, rgba, theme
from .tokens import CONTROL_HEIGHT, HALO, Radius, Timing, Type

_PAD = (HALO,) * 4
_POP_PAD = (12, 6, 12, 18)
ROW_H = 34


def _field_palette(w: QWidget) -> None:
    pal = QPalette(w.palette())
    clear = theme.color("bg0", 0)
    for g in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
        pal.setColor(g, QPalette.ColorRole.Base, clear); pal.setColor(g, QPalette.ColorRole.Window, clear)
        pal.setColor(g, QPalette.ColorRole.Text, theme.color("text", .5 if g == QPalette.ColorGroup.Disabled else 1))
        pal.setColor(g, QPalette.ColorRole.PlaceholderText, mix(theme.color("muted"), theme.color("text2"), .55))
        pal.setColor(g, QPalette.ColorRole.Highlight, theme.color("deep")); pal.setColor(g, QPalette.ColorRole.HighlightedText, theme.color("text"))
    w.setPalette(pal)


class _Field:
    """Mixin: sunken glass with hover and focus states."""

    def _init_field(self) -> None:
        self._h = self._f = 0.0
        self._error = False
        self._hover = Tween(self, self._set_h, Timing.HOVER)
        self._focus = Tween(self, self._set_f, Timing.HOVER)
        self.setFont(font(Type.LABEL))
        _field_palette(self)

    def retint(self) -> None:
        _field_palette(self)

    def _set_h(self, v: float):
        self._h = v; self.update()

    def _set_f(self, v: float):
        self._f = v; self.update()

    def enterEvent(self, e):
        self._hover.to(1.0); super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover.to(0.0); super().leaveEvent(e)

    def focusInEvent(self, e):
        self._focus.to(1.0); super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._focus.to(0.0); super().focusOutEvent(e)

    def setError(self, on: bool) -> None:
        """Red edge for a value that cannot be used."""
        if on != self._error:
            self._error = on; self.update()

    def hasError(self) -> bool:
        return self._error

    def paint_field(self, p: QPainter) -> None:
        w, h, d, r = self.width(), self.height(), self.devicePixelRatioF(), Radius.CONTROL
        p.setOpacity(1.0 if self.isEnabled() else .45)
        p.drawPixmap(0, 0, glass(w, h, d, GlassSpec("inset", r, _PAD)))
        for state, v in (("hover", self._h * .7), ("focus", self._f)):
            if v > .004 and self.isEnabled():
                p.setOpacity(v); p.drawPixmap(0, 0, glass(w, h, d, GlassSpec("inset", r, _PAD, state)))
        p.setOpacity(1.0)
        if self._error:
            p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(theme.color("error"))
            p.drawPath(shape(QRectF(self.rect()).adjusted(HALO - .5, HALO - .5, .5 - HALO, .5 - HALO), r))


class LiquidGlassInput(_Field, QLineEdit):
    def __init__(self, text: str = "", placeholder: str = "", icon_name: str | None = None, clearable: bool = False, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._icon = icon_name
        self._init_field()
        self.setFrame(False)
        self.setPlaceholderText(placeholder)
        self.setFixedHeight(CONTROL_HEIGHT["md"] + 2 * HALO)
        self._clear: QAction | None = None
        if clearable:
            self._clear = self.addAction(icon("close", "text2", 16), QLineEdit.ActionPosition.TrailingPosition)
            self._clear.setToolTip("Clear"); self._clear.triggered.connect(self.clear)
            self._clear.setVisible(bool(text)); self.textChanged.connect(lambda t: self._clear.setVisible(bool(t)))
        self.setTextMargins(HALO + (32 if icon_name else 9), 0, HALO + (2 if clearable else 7), 0)
        self.textEdited.connect(lambda *_: self.setError(False))

    def paintEvent(self, e):
        p = QPainter(self)
        self.paint_field(p)
        if self._icon:
            draw_icon(p, self._icon, QRectF(HALO + 11, self.height() / 2 - 8, 16, 16), mix(theme.color("text2"), theme.color("accent"), self._f))
        p.end()
        super().paintEvent(e)


def _area_sheet(cls: str) -> str:
    return (f"{cls}{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 rgba(0,0,0,118),stop:.08 {rgba('bg0', .46)},stop:1 {rgba('bg2', .40)});"
            f"border:1px solid rgba(255,255,255,46);border-radius:{Radius.CONTROL}px;padding:10px;color:{theme.palette.text};}}"
            f"{cls}:focus{{border:1px solid {rgba('accent2', .8)};}}")


class LiquidGlassTextArea(QPlainTextEdit):
    """Multi-line text. `mono` for logs and other output."""

    def __init__(self, text: str = "", read_only: bool = False, mono: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBar(LiquidGlassScrollbar(Qt.Orientation.Vertical, self)); self.setHorizontalScrollBar(LiquidGlassScrollbar(Qt.Orientation.Horizontal, self))
        self.setFont(font(Type.CAPTION if mono else Type.LABEL, mono=mono))
        self.setReadOnly(read_only)
        self.retint()
        if text:
            self.setPlainText(text)

    def retint(self) -> None:
        self.setStyleSheet(_area_sheet("QPlainTextEdit"))


class LiquidGlassTextView(QTextBrowser):
    """Formatted, read-only text (mod descriptions). Links are reported, never opened by the widget itself."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBar(LiquidGlassScrollbar(Qt.Orientation.Vertical, self))
        self.setFont(font(Type.LABEL))
        self.setOpenLinks(False); self.setOpenExternalLinks(False)
        self.retint()

    def retint(self) -> None:
        self.setStyleSheet(_area_sheet("QTextBrowser"))
        self.document().setDefaultStyleSheet(f"a{{color:{theme.palette.accent2};}} h1,h2,h3{{color:{theme.palette.text};}}")


# ---------------------------------------------------------------- dropdown
class _Rows(QStyledItemDelegate):
    def sizeHint(self, option, index: QModelIndex) -> QSize:
        return QSize(80, ROW_H)

    def paint(self, p: QPainter, opt, index: QModelIndex) -> None:
        combo = self.parent()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(opt.rect).adjusted(2, 1, -2, -1)
        current = index.row() == combo.currentIndex()
        if opt.state & QStyle.StateFlag.State_Selected or opt.state & QStyle.StateFlag.State_MouseOver:
            p.fillPath(shape(r, Radius.SMALL), theme.color("accent", .26))
        p.setFont(font(Type.LABEL, current))
        p.setPen(theme.color("text" if index.flags() & Qt.ItemFlag.ItemIsEnabled else "muted"))
        t = r.adjusted(11, 0, -30 if current else -10, 0)
        p.drawText(t, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, QFontMetrics(p.font()).elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, int(t.width())))
        if current:
            draw_icon(p, "check", QRectF(r.right() - 25, r.center().y() - 7.5, 15, 15), theme.color("accent"), 2.2)
        p.restore()


class _PopupPainter(QObject):
    """Paints the glass of the popup window behind the list."""

    def eventFilter(self, w, e) -> bool:
        if e.type() == QEvent.Type.Paint:
            p = QPainter(w)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.drawPixmap(0, 0, glass(w.width(), w.height(), w.devicePixelRatioF(), GlassSpec("popup", Radius.CONTROL + 2, _POP_PAD)))
            p.end()
            return True
        return False


class LiquidGlassDropdown(_Field, QComboBox):
    """A combo box. Set `editable` to let the user type a value that is not in the list."""

    def __init__(self, items: list[str] | tuple[str, ...] = (), editable: bool = False, name: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._init_field()
        view = QListView(self)
        view.setItemDelegate(_Rows(self))
        view.setUniformItemSizes(True); view.setMouseTracking(True); view.setFrameShape(QFrame.Shape.NoFrame)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel); view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollBar(LiquidGlassScrollbar(Qt.Orientation.Vertical, view))
        view.viewport().setAutoFillBackground(False); view.setAutoFillBackground(False)
        self.setView(view)
        box = view.parentWidget()                         # the popup window Qt creates around the list
        box.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        l, t, r, b = _POP_PAD
        box.layout().setContentsMargins(l + 5, t + 5, r + 5, b + 5)
        self._painter = _PopupPainter(self)
        box.installEventFilter(self._painter)
        self._box = box
        self._fade = Tween(self, box.setWindowOpacity, 130)
        self.setMaxVisibleItems(10)
        self.setFixedHeight(CONTROL_HEIGHT["md"] + 2 * HALO)
        self.setMinimumWidth(120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if name:
            self.setAccessibleName(name)
        if editable:
            self.setEditable(True)
            self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            ed = self.lineEdit()
            ed.setFrame(False); ed.setFont(self.font()); _field_palette(ed); ed.setCursor(Qt.CursorShape.IBeamCursor); ed.installEventFilter(self)
        self.addItems(list(items))

    def retint(self) -> None:
        _field_palette(self)
        if self.lineEdit() is not None:
            _field_palette(self.lineEdit())

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self.font())
        w = max((fm.horizontalAdvance(self.itemText(i)) for i in range(min(self.count(), 60))), default=60)
        return QSize(min(420, max(self.minimumWidth(), w + 58 + 2 * HALO)), self.height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self.minimumWidth(), self.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_edit()

    def _place_edit(self) -> None:
        ed = self.lineEdit()
        if ed is not None and ed.geometry() != (want := QRect(HALO + 9, HALO + 1, self.width() - 2 * HALO - 42, self.height() - 2 * HALO - 2)):
            ed.setGeometry(want)

    def eventFilter(self, o, e):
        if o is self.lineEdit() and e.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self._place_edit()                            # Qt puts it back to the edge whenever the list changes
        return super().eventFilter(o, e)

    def mousePressEvent(self, e):
        if self.isEditable() and e.button() == Qt.MouseButton.LeftButton and e.position().x() > self.width() - 38 - HALO:
            self.showPopup(); e.accept(); return
        super().mousePressEvent(e)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()                                    # scrolling a page must not change a setting

    def showPopup(self) -> None:
        if self.count() == 0:
            return
        l, t, r, b = _POP_PAD
        rows = min(self.count(), self.maxVisibleItems())
        fm = QFontMetrics(font(Type.LABEL, True))
        need = max((fm.horizontalAdvance(self.itemText(i)) for i in range(min(self.count(), 200))), default=0) + 66
        w = max(self.width() - 2 * HALO, min(560, need)) + l + r
        h = rows * ROW_H + 10 + t + b
        self._fade.jump(0.0)
        super().showPopup()
        at = self.mapToGlobal(QPoint(HALO - l, self.height() - HALO - t + 5))
        area = (QGuiApplication.screenAt(at) or self.screen()).availableGeometry()
        if at.y() + h - b > area.bottom():
            at.setY(self.mapToGlobal(QPoint(0, HALO)).y() - h + b - 5)
        at.setX(max(area.left() - l, min(at.x(), area.right() - w + r)))
        self._box.setGeometry(at.x(), at.y(), w, h)
        self.view().scrollTo(self.view().currentIndex(), QAbstractItemView.ScrollHint.PositionAtCenter)
        self._fade.to(1.0)

    def paintEvent(self, _):
        p = QPainter(self)
        self.paint_field(p)
        r = body_rect(self.width(), self.height(), GlassSpec("inset", 0, _PAD))
        ink = theme.color("text", 1.0 if self.isEnabled() else .5)
        draw_icon(p, "chevron-down", QRectF(r.right() - 28, r.center().y() - 8, 16, 16), mix(theme.color("text2"), theme.color("accent"), max(self._f, self._h)), 2.0)
        if not self.isEditable():
            p.setFont(self.font()); p.setPen(ink)
            t = r.adjusted(13, 0, -36, 0)
            p.drawText(t, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, QFontMetrics(self.font()).elidedText(self.currentText(), Qt.TextElideMode.ElideRight, int(t.width())))
