from __future__ import annotations
from PySide6.QtWidgets import QVBoxLayout, QWidget
from ..cloud.backups import list_worlds
from .liquid import LiquidGlassCheckbox, LiquidGlassDialog, LiquidGlassDropdown, LiquidGlassInput, label
from .liquid.tokens import Type
from .widgets import clear_layout


class BackupCreateDialog(LiquidGlassDialog):
    KINDS = (("Config and options (small)", "config"), ("Worlds", "world"), ("Config and worlds", "full"))

    def __init__(self, ctx, parent=None):
        super().__init__("Back up to Suffer Cloud", parent, width=500, subtitle="Backs up config files, options and the worlds you choose. Mods and your sign-in data are never included.")
        self.ctx = ctx
        self.inst = LiquidGlassDropdown(name="Instance")
        for i in ctx.store.items:
            self.inst.addItem(f"{i.name}  ·  {i.meta}", i.id)
        self.kind = LiquidGlassDropdown(name="What to back up")
        for t, k in self.KINDS:
            self.kind.addItem(t, k)
        self.body.addWidget(self.inst); self.body.addWidget(self.kind)
        self.box = QWidget(); self.bl = QVBoxLayout(self.box); self.bl.setContentsMargins(0, 0, 0, 0); self.bl.setSpacing(0); self.body.addWidget(self.box)
        self.name = LiquidGlassInput(placeholder="Label (optional)"); self.name.setAccessibleName("Label"); self.body.addWidget(self.name)
        self.err = label("", Type.CAPTION, True, "error", wrap=True); self.body.addWidget(self.err)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.ok = self.add_button("Back up", "primary", "backup"); self.ok.clicked.connect(self._go)
        self.checks: list[LiquidGlassCheckbox] = []
        self.inst.currentIndexChanged.connect(self._worlds); self.kind.currentIndexChanged.connect(self._worlds); self._worlds()

    def _worlds(self, *_):
        clear_layout(self.bl)
        self.checks = []
        iid, kind = self.inst.currentData(), self.kind.currentData()
        inst = self.ctx.store.get(iid) if iid else None
        if inst and kind in ("world", "full"):
            for w in list_worlds(self.ctx.store.path_for(inst)):
                c = LiquidGlassCheckbox(w, False); self.checks.append(c); self.bl.addWidget(c)
            if not self.checks:
                self.bl.addWidget(label("This instance has no worlds yet.", Type.CAPTION, False, "text2"))

    def _go(self):
        if self.inst.currentData() is None:
            self.err.setText("Create an instance first."); return
        if self.kind.currentData() in ("world",) and not self.worlds():
            self.err.setText("Choose at least one world."); return
        self.accept()

    def worlds(self) -> list[str]:
        return [c.text() for c in self.checks if c.isChecked()]

    def values(self):
        return self.ctx.store.get(self.inst.currentData()), self.kind.currentData(), self.worlds(), self.name.text().strip()


class RestoreDialog(LiquidGlassDialog):
    def __init__(self, ctx, backup: dict, parent=None):
        super().__init__(f"Restore “{backup['name']}”", parent, width=500,
                         subtitle="Config files and the backed-up worlds replace the current ones in the chosen instance. Replaced files are kept in a "
                                  "“cloud-restore-undo-…” folder inside the instance. Mods are not touched. Close Minecraft first.")
        self.inst = LiquidGlassDropdown(name="Instance")
        for i in ctx.store.items:
            self.inst.addItem(f"{i.name}  ·  {i.meta}", i.id)
        k = self.inst.findData(backup.get("instance_id"))
        if k >= 0:
            self.inst.setCurrentIndex(k)
        self.body.addWidget(self.inst)
        self.add_button("Cancel").clicked.connect(self.reject)
        ok = self.add_button("Restore", "primary", "history"); ok.clicked.connect(self.accept); ok.setEnabled(self.inst.count() > 0)

    def instance_id(self) -> str:
        return self.inst.currentData()
