from __future__ import annotations
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPlainTextEdit
from .liquid import LiquidGlassDialog, LiquidGlassTextArea


class LogDialog(LiquidGlassDialog):
    """Live game console. Lines are batched (10 Hz) so a chatty game cannot stall the UI."""

    def __init__(self, ctx, parent=None):
        super().__init__("Minecraft log", parent, width=900, height=560, subtitle="Output of the game and of the launcher while it prepares it.", resizable=True)
        self.ctx = ctx
        self.view = LiquidGlassTextArea(read_only=True, mono=True); self.view.setMaximumBlockCount(5000)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.body.addWidget(self.view, 1)
        self.add_button("Copy", icon_name="copy").clicked.connect(self._copy)
        self.add_button("Clear", icon_name="trash").clicked.connect(self._clear)
        self._pending: list[str] = []
        self._timer = QTimer(self); self._timer.setInterval(100); self._timer.timeout.connect(self._flush)
        self._timer.start()
        self.view.setPlainText("\n".join(ctx.logs))                 # history of the current/last run
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())
        ctx.gameLog.connect(self._on_line)

    def _on_line(self, iid: str, line: str):
        self._pending.append(line)

    def _flush(self):
        if not self._pending:
            return
        bar = self.view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        self.view.appendPlainText("\n".join(self._pending)); self._pending.clear()
        if at_end:
            bar.setValue(bar.maximum())

    def _copy(self):
        QGuiApplication.clipboard().setText(self.view.toPlainText())

    def _clear(self):
        self.view.clear(); self.ctx.logs.clear()

    def _detach(self):
        self._timer.stop()
        try:
            self.ctx.gameLog.disconnect(self._on_line)
        except (RuntimeError, TypeError):
            pass

    def done(self, r):                                              # Esc and the close button end here, not in closeEvent
        self._detach(); super().done(r)

    def closeEvent(self, e):
        self._detach(); super().closeEvent(e)
