from __future__ import annotations
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog
from .liquid import LiquidGlassDialog, LiquidGlassProgressBar, label
from .liquid.tokens import Type


class BusyDialog(LiquidGlassDialog):
    def __init__(self, title: str, on_cancel, parent=None, cancellable: bool = True):
        super().__init__(title, parent, width=440, closable=False)
        self.text = label("Working…", Type.LABEL, False, "text2", wrap=True); self.body.addWidget(self.text)
        self.bar = LiquidGlassProgressBar(); self.bar.set_value(-1); self.body.addWidget(self.bar)
        if cancellable:
            self.cancel_btn = self.add_button("Cancel"); self.cancel_btn.clicked.connect(on_cancel)

    def update_progress(self, pct: int, text: str):
        self.bar.set_value(pct)
        if text:
            self.text.setText(text)

    def reject(self):          # Esc must not silently orphan a running task
        pass


def run_with_progress(parent, ctx, title: str, fn, on_done, cancellable: bool = True):
    """Modal progress for a worker-thread job. on_done(result, error) runs in the GUI thread after the dialog closes."""
    state = {"token": 0}
    dlg = BusyDialog(title, lambda: ctx.tasks.cancel(state["token"]), parent, cancellable)

    def done(result, error):
        dlg.done(QDialog.DialogCode.Accepted)
        QTimer.singleShot(0, lambda: on_done(result, error))      # let this modal loop unwind before opening anything else

    state["token"] = ctx.tasks.submit(fn, done, dlg.update_progress)
    dlg.exec()
