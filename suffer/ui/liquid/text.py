"""Text on glass."""
from __future__ import annotations
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPalette, QTextOption
from PySide6.QtWidgets import QLabel, QSizePolicy

from .theme import black, font, theme
from .tokens import Type


class LiquidLabel(QLabel):
    """A label whose colour is a theme role ("text", "text2", "error" ...). `shadow` is for text directly on the video."""

    def __init__(self, text: str = "", size: int = Type.BODY, bold: bool = False, role: str = "text", wrap: bool = False,
                 shadow: bool = False, parent=None):
        super().__init__(text, parent)
        self._role, self._shadow = role, shadow
        self.setFont(font(size, bold))
        self.setWordWrap(wrap)
        self.setTextFormat(Qt.TextFormat.PlainText)      # names of mods, worlds and files are data, never markup
        self.retint()

    def retint(self) -> None:
        pal = QPalette(self.palette())
        c: QColor = theme.color(self._role)
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
            pal.setColor(group, QPalette.ColorRole.WindowText, c)
        self.setPalette(pal)

    def role(self) -> str:
        return self._role

    def setRole(self, role: str) -> None:
        if role != self._role:
            self._role = role
            self.retint()

    def paintEvent(self, e):
        if self._shadow and self.text():
            p = QPainter(self)
            p.setFont(self.font())
            opt = QTextOption(self.alignment())
            opt.setWrapMode(QTextOption.WrapMode.WordWrap if self.wordWrap() else QTextOption.WrapMode.NoWrap)
            r = QRectF(self.contentsRect())
            for dx, dy, a in ((0, 1, .55), (0, 2, .30), (-1, 1, .16), (1, 1, .16)):
                p.setPen(black(a))
                p.drawText(r.translated(dx, dy), self.text(), opt)
            p.end()
        super().paintEvent(e)


def label(text: str = "", size: int = Type.BODY, bold: bool = False, role: str = "text", wrap: bool = False, shadow: bool = False) -> LiquidLabel:
    return LiquidLabel(text, size, bold, role, wrap, shadow)


class ElidedLabel(LiquidLabel):
    """Shortens its text with an ellipsis; the full text is the tooltip and the accessible name."""

    def __init__(self, text: str = "", size: int = Type.BODY, bold: bool = False, role: str = "text", shadow: bool = False, parent=None):
        super().__init__("", size, bold, role, False, shadow, parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)
        self._elide()

    def fullText(self) -> str:
        return self._full

    def setFullText(self, text: str) -> None:
        if text != self._full:
            self._full = text
            self._elide()

    def resizeEvent(self, e):
        self._elide()
        super().resizeEvent(e)

    def _elide(self) -> None:
        short = QFontMetrics(self.font()).elidedText(self._full.replace("\n", " "), Qt.TextElideMode.ElideRight, max(10, self.width()))
        if short != self.text():
            self.setText(short)
        self.setAccessibleName(self._full)
        cut = short != self._full
        if cut != bool(self.toolTip()) or (cut and self.toolTip() != self._full):
            from .tooltip import set_tooltip
            set_tooltip(self, self._full if cut else "")
