from __future__ import annotations
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from ..core import instance_ops as ops
from ..core.packs import human_size
from .busy import run_with_progress
from .liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCheckbox, LiquidGlassDialog, LiquidGlassInput, LiquidGlassPanel, LiquidGlassSlider, LiquidScrollArea, ask, label,
                     panel_layout, tell, warn)
from .liquid.tokens import Radius, Type
from .widgets import clear_layout, memory_text


def _caption(text: str = ""):
    l = label(text, Type.CAPTION, True, "text2"); l.setContentsMargins(5, 4, 0, 0)
    return l


class InstanceSettingsDialog(LiquidGlassDialog):
    """Per-instance Java / RAM / JVM arguments. 'Use launcher defaults' clears them (they then follow Settings)."""

    def __init__(self, inst, default_ram: int, parent=None):
        super().__init__(f"Settings for “{inst.name}”", parent, width=520, subtitle="Without custom settings this instance follows the launcher settings.")
        self.default_ram = default_ram
        self.body.setSpacing(3)
        custom = bool(inst.java_path or inst.jvm_args or inst.ram_mb or inst.ram_min_mb)
        self.use_custom = LiquidGlassCheckbox("Use custom settings for this instance", custom); self.body.addWidget(self.use_custom)
        self.java = LiquidGlassInput(inst.java_path, "Java executable (empty = automatic)"); self.java.setAccessibleName("Java executable")
        self.browse = LiquidGlassButton("Browse", "folder"); self.browse.clicked.connect(self._browse)
        row = QHBoxLayout(); row.setSpacing(2); row.addWidget(self.java, 1); row.addWidget(self.browse)
        self.body.addWidget(_caption("Java")); self.body.addLayout(row)
        self.max_lbl = _caption(); self.body.addWidget(self.max_lbl)
        self.max = LiquidGlassSlider(1024, 32768, inst.ram_mb or default_ram, 512, "Maximum memory"); self.max.valueChanged.connect(self._lbl); self.body.addWidget(self.max)
        self.min_lbl = _caption(); self.body.addWidget(self.min_lbl)
        self.min = LiquidGlassSlider(0, 16384, inst.ram_min_mb, 512, "Minimum memory"); self.min.valueChanged.connect(self._lbl); self.body.addWidget(self.min)
        self.body.addWidget(_caption("JVM arguments"))
        self.jvm = LiquidGlassInput(inst.jvm_args, "e.g. -XX:+UseG1GC"); self.jvm.setAccessibleName("JVM arguments"); self.body.addWidget(self.jvm)
        self._lbl()
        self.use_custom.toggled.connect(self._enable); self._enable(custom)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.add_button("Save", "primary", "check").clicked.connect(self.accept)

    def _enable(self, on: bool):
        for w in (self.java, self.browse, self.max, self.min, self.jvm):
            w.setEnabled(on)

    def _lbl(self, *_):
        self.max_lbl.setText(f"Maximum memory: {memory_text(self.max.value())}")
        self.min_lbl.setText("Minimum memory: automatic" if self.min.value() == 0 else f"Minimum memory: {memory_text(self.min.value())}")

    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Java executable")
        if f:
            self.java.setText(f)

    def values(self) -> dict:
        if not self.use_custom.isChecked():
            return {"java_path": "", "jvm_args": "", "ram_mb": 0, "ram_min_mb": 0}
        mx = self.max.value()
        return {"java_path": self.java.text().strip(), "jvm_args": self.jvm.text().strip(),
                "ram_mb": 0 if mx == self.default_ram else mx, "ram_min_mb": min(self.min.value(), mx)}


class BackupRow(LiquidGlassPanel):
    """One backup file with Restore and Delete; also used for worlds."""

    def __init__(self, title: str, detail: str, on_restore, on_delete):
        super().__init__("nested", Radius.ROW, (3, 3, 3, 3))
        self.setFixedHeight(66)
        h = panel_layout(self, vertical=False, margins=(15, 4, 8, 4), spacing=8)
        col = QVBoxLayout(); col.setSpacing(1); col.addStretch(1)
        col.addWidget(ElidedLabel(title, Type.BODY, True)); col.addWidget(ElidedLabel(detail, Type.CAPTION, False, "text2")); col.addStretch(1); h.addLayout(col, 1)
        box = QHBoxLayout(); box.setSpacing(0); h.addLayout(box)
        r = LiquidGlassButton("Restore", "history", "primary", "sm"); r.clicked.connect(on_restore); box.addWidget(r)
        d = LiquidGlassButton("Delete", "trash", "destructive", "sm"); d.clicked.connect(on_delete); box.addWidget(d)


class BackupListDialog(LiquidGlassDialog):
    """Label + "Back up now" + a list of backups."""

    def __init__(self, title: str, text: str, placeholder: str, empty: str, parent=None):
        super().__init__(title, parent, width=620, height=440, subtitle=text)
        self._empty = empty
        row = QHBoxLayout(); row.setSpacing(2)
        self.name = LiquidGlassInput(placeholder=placeholder); self.name.setAccessibleName("Label of the new backup"); row.addWidget(self.name, 1)
        b = LiquidGlassButton("Back up now", "backup", "primary"); b.clicked.connect(self._create); row.addWidget(b); self.body.addLayout(row)
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 0); self.lay.setSpacing(0); self.lay.addStretch(1)
        self.body.addWidget(LiquidScrollArea(self.box), 1)

    def items(self) -> list: raise NotImplementedError
    def describe(self, b) -> str: raise NotImplementedError
    def _create(self): raise NotImplementedError
    def _restore(self, b): raise NotImplementedError
    def remove(self, b): raise NotImplementedError

    def _fill(self):
        clear_layout(self.lay, keep=1)
        items = self.items()
        if not items:
            l = label(self._empty, Type.LABEL, False, "text2"); l.setContentsMargins(8, 10, 0, 0); self.lay.insertWidget(0, l)
        for b in items:
            self.lay.insertWidget(self.lay.count() - 1, BackupRow(f"{b.created.replace('T', ' ')}   {b.label}".strip(), self.describe(b), lambda _=False, bb=b: self._restore(bb), lambda _=False, bb=b: self._delete(bb)))

    def _delete(self, b):
        if ask(self, "Delete backup", "Delete this backup file permanently?", yes="Delete", danger=True):
            self.remove(b); self._fill()


class BackupsDialog(BackupListDialog):
    def __init__(self, ctx, inst, parent=None):
        super().__init__(f"Backups of “{inst.name}”", "A backup contains the whole instance (mods, config, worlds, options). Restoring replaces the current files "
                         "and returns the instance to the backed-up Minecraft version and loader.", "Optional label, e.g. before update", "No backups yet.", parent)
        self.ctx, self.inst = ctx, inst
        self._fill()

    def items(self):
        return ops.list_backups(self.ctx.store, self.inst.id)

    def describe(self, b) -> str:
        return f"{b.mc_version} · {b.loader}   ·   {human_size(b.size)}"

    def remove(self, b):
        ops.delete_backup(b.path)

    def _running(self) -> bool:
        if self.ctx.launcher.busy and self.ctx.launcher.running_id == self.inst.id:
            warn(self, "Backups", "Close Minecraft first.")
            return True
        return False

    def _create(self):
        if self._running():
            return
        label_text = self.name.text().strip()
        store, iid = self.ctx.store, self.inst.id
        run_with_progress(self, self.ctx, "Creating backup",
                          lambda c: ops.backup_instance(store, iid, label_text, lambda d, t, f: c.progress(100 * d / max(1, t), f), c.cancel),
                          lambda res, e: (warn(self, "Backup failed", e) if e and e != "Cancelled" else None, self.name.clear(), self._fill()))

    def _restore(self, b):
        if self._running():
            return
        if not ask(self, "Restore backup", f"Replace the current files of “{self.inst.name}” with this backup?", yes="Restore", danger=True, info="Changes made after it will be lost."):
            return
        store, iid, path = self.ctx.store, self.inst.id, b.path

        def done(res, e):
            if e and e != "Cancelled":
                warn(self, "Restore failed", e)
            self.ctx.instancesChanged.emit(); self.ctx.modsChanged.emit()
            if not e:
                tell(self, "Restore", "Backup restored.", "success")
        run_with_progress(self, self.ctx, "Restoring backup", lambda c: ops.restore_backup(store, iid, path, lambda d, t, f: c.progress(100 * d / max(1, t), f), c.cancel), done)
