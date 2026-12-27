from __future__ import annotations
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from ..ui.liquid import label
from ..ui.liquid.tokens import PANEL_PAD, Type


class Page(QWidget):
    """Title, subtitle, actions on the right (`head_right`) and the content (`body`)."""

    def __init__(self, ctx, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.ctx = ctx
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(8)
        head = QHBoxLayout(); head.setContentsMargins(PANEL_PAD[0] + 5, 4, PANEL_PAD[2], 0); head.setSpacing(12)
        col = QVBoxLayout(); col.setSpacing(1)
        self.title_lbl = label(title, Type.TITLE, True, shadow=True)
        self.sub_lbl = label(subtitle, Type.LABEL, False, "text2", shadow=True)
        self.sub_lbl.setVisible(bool(subtitle))
        col.addWidget(self.title_lbl); col.addWidget(self.sub_lbl)
        head.addLayout(col, 1)
        self.head_right = QHBoxLayout(); self.head_right.setSpacing(2)
        head.addLayout(self.head_right)
        root.addLayout(head)
        self.body = QVBoxLayout(); self.body.setSpacing(4)
        root.addLayout(self.body, 1)

    def notify(self, title: str, text: str = "", tone: str = "info"):
        """A short message in the corner of the window. For anything that needs a decision use a dialog."""
        self.ctx.notice.emit(title, text, tone)

    def on_show(self):
        """Called every time the page becomes visible."""

    closed = False

    def on_close(self):
        """Called when the launcher closes. Results of worker threads that arrive later must be ignored (`closed`)."""
        self.closed = True
