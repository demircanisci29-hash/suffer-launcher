from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from ..core import instance_ops as ops
from ..core.instances import Instance
from ..core.modsets import ModSetError
from ..ui.busy import adopt_mods, run_with_progress
from ..ui.instance_dialogs import BackupsDialog, InstanceSettingsDialog
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassIconButton, LiquidGlassMenu, LiquidScrollArea, ask, ask_text, label, panel_layout, warn)
from ..ui.liquid.tokens import Type
from ..ui.widgets import CardGrid, Chip, IconTile, InstanceIcon, ask_new_instance, ChangeVersionDialog

CARD_W, CARD_H = 228, 204


class InstanceCard(LiquidGlassCard):
    def __init__(self, ctx, inst: Instance, selected: bool, page: "InstancesPage"):
        super().__init__(selected=selected)
        self.ctx, self.inst, self.page = ctx, inst, page
        self.setFixedHeight(CARD_H); self.setMinimumWidth(CARD_W)
        self.setAccessibleName(f"{inst.name}, {inst.meta}" + (", selected" if selected else ""))
        v = panel_layout(self, margins=(14, 12, 10, 9), spacing=2)
        top = QHBoxLayout(); top.setSpacing(6)
        icon = InstanceIcon(54); icon.set_instance(ctx, inst); top.addWidget(icon); top.addStretch(1)
        if selected:
            top.addWidget(Chip("Selected", "accent", "check"), 0, Qt.AlignmentFlag.AlignTop)
        self.more = LiquidGlassIconButton("more", "More", size="sm"); self.more.clicked.connect(self._menu)
        top.addWidget(self.more, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        v.addStretch(1)
        text = QVBoxLayout(); text.setContentsMargins(4, 0, 4, 0); text.setSpacing(1)
        text.addWidget(ElidedLabel(inst.name, 16, True)); text.addWidget(ElidedLabel(f"{inst.meta}  ·  {inst.last_played_text()}", Type.CAPTION, False, "text2"))
        v.addLayout(text); v.addSpacing(5)
        play = LiquidGlassButton("Launch", "play", "primary" if selected else "secondary")
        play.setEnabled(not ctx.launcher.busy)
        play.clicked.connect(self._play)
        v.addWidget(play)
        self.clicked.connect(lambda: ctx.select(inst.id))

    def _play(self):
        self.ctx.select(self.inst.id)
        self.ctx.launch_selected()

    def build_menu(self) -> LiquidGlassMenu:
        m, page, inst = LiquidGlassMenu(self), self.page, self.inst
        m.add("Open folder", "folder", self._open_folder); m.add("Rename…", "edit", self._rename)
        m.add("Change version…", "swap", self._change_version); m.add("Settings…", "settings", lambda: page.edit_settings(inst)); m.addSeparator()
        m.add("Duplicate…", "copy", lambda: page.duplicate(inst)); m.add("Export…", "upload", lambda: page.export(inst))
        m.add("Backups…", "backup", lambda: BackupsDialog(self.ctx, inst, page).exec()); m.addSeparator()
        m.add("Change icon…", "screenshots", lambda: page.choose_icon(inst))
        if inst.custom_icon:
            m.add("Reset icon", "refresh", self._reset_icon)
        m.addSeparator(); m.add("Delete…", "trash", self._delete, danger=True)
        return m

    def _menu(self):
        m = self.build_menu()
        m.open_at(self.more)
        m.deleteLater()

    def _open_folder(self):
        d = self.ctx.instance_dir(self.inst); d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _rename(self):
        text, ok = ask_text(self.page, "Rename instance", "Name", self.inst.name, "Rename")
        if ok:
            self.ctx.rename_instance(self.inst.id, text)

    def _change_version(self):
        change_version(self.page, self.ctx, self.inst)

    def _reset_icon(self):
        ops.clear_custom_icon(self.ctx.store, self.inst.id); self.ctx.instancesChanged.emit()

    def _delete(self):
        if ask(self.page, "Delete instance", f"Delete “{self.inst.name}” and all of its files?", yes="Delete", danger=True, info="Mods, worlds and packs of this instance are deleted too. This cannot be undone."):
            self.ctx.remove_instance(self.inst.id)


def change_version(parent, ctx, inst) -> None:
    """Ask for another version or loader. The mods of a profile that was Vanilla come along, because they were of no use there."""
    dlg = ChangeVersionDialog(inst, parent, ctx)
    if not dlg.exec():
        return
    (mc, loader), before = dlg.values(), (inst.mc_version, inst.loader)
    if not mc or (mc, loader) == before:
        return
    try:
        ctx.change_version(inst.id, mc, loader)
    except ModSetError as e:
        warn(parent, "Change version", str(e))
        return
    if before == (mc, "Vanilla") and ctx.mods_waiting(inst):
        adopt_mods(parent, ctx, inst)


class NewCard(LiquidGlassCard):
    def __init__(self, ctx, page):
        super().__init__("nested")
        self.setFixedHeight(CARD_H); self.setMinimumWidth(CARD_W)
        self.setAccessibleName("New instance")
        v = panel_layout(self, margins=(16, 12, 16, 12), spacing=4)
        v.addStretch(1)
        v.addWidget(IconTile("plus", 52), 0, Qt.AlignmentFlag.AlignHCenter); v.addSpacing(4)
        v.addWidget(label("New instance", 15, True), 0, Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(label("Vanilla, Fabric, Forge…", Type.CAPTION, False, "text2"), 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(1)
        self.clicked.connect(lambda: ask_new_instance(page, ctx))


class InstancesPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Instances", "Every game profile in one place.")
        new = LiquidGlassButton("New instance", "plus", "primary")
        new.clicked.connect(lambda: ask_new_instance(self, ctx))
        imp = LiquidGlassButton("Import", "download", "secondary"); imp.clicked.connect(self.import_instance)
        self.head_right.addWidget(imp)
        self.head_right.addWidget(new)
        self.grid = CardGrid(CARD_W + 14, 0)
        holder = QWidget(); hv = QVBoxLayout(holder); hv.setContentsMargins(0, 0, 2, 6)
        hv.addWidget(self.grid); hv.addStretch(1)
        self.scroll = LiquidScrollArea(holder)
        self.body.addWidget(self.scroll, 1)
        self._shown = None
        ctx.instancesChanged.connect(self.rebuild)
        ctx.selectedChanged.connect(self.rebuild)
        ctx.launcher.phaseChanged.connect(self.rebuild)
        self.rebuild()

    # ------------------------------------------------------------ operations
    def _progress(self, c):
        return lambda d, t, f: c.progress(100 * d / max(1, t), f)

    def _after(self, title: str, success: str):
        def done(res, e):
            if e and e != "Cancelled":
                warn(self, title, e)
            elif not e:
                self.notify(success, "", "success")
            self.ctx.instancesChanged.emit()
        return done

    def duplicate(self, inst):
        name, ok = ask_text(self, "Duplicate instance", "Name of the copy", f"{inst.name} (copy)", "Duplicate")
        if ok and name.strip():
            store = self.ctx.store
            run_with_progress(self, self.ctx, "Copying instance", lambda c: ops.duplicate_instance(store, inst.id, name, self._progress(c), c.cancel), self._after("Duplicate", "Instance duplicated"))

    def export(self, inst):
        path, _ = QFileDialog.getSaveFileName(self, "Export instance", f"{inst.name}.suffer.zip", "Suffer instance (*.zip)")
        if not path:
            return
        with_saves = ask(self, "Export", "Include worlds (saves)?", yes="Include worlds", no="Without worlds", info="This can make the file very large.")
        store = self.ctx.store
        inc = ops.DEFAULT_EXPORT + (("saves",) if with_saves else ())

        def done(r, e):
            if e and e != "Cancelled":
                warn(self, "Export failed", e)
            elif not e:
                self.notify("Instance exported", path, "success")
        run_with_progress(self, self.ctx, "Exporting instance", lambda c: ops.export_instance(store, inst.id, Path(path), inc, self._progress(c), c.cancel), done)

    def import_instance(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import instance", "", "Suffer instance (*.zip)")
        if path:
            store = self.ctx.store
            run_with_progress(self, self.ctx, "Importing instance", lambda c: ops.import_instance(store, Path(path), "", self._progress(c), c.cancel), self._after("Import", "Instance imported"))

    def edit_settings(self, inst):
        dlg = InstanceSettingsDialog(inst, self.ctx.settings.ram_mb, self)
        if dlg.exec():
            for k, v in dlg.values().items():
                setattr(inst, k, v)
            self.ctx.store.save(); self.ctx.instancesChanged.emit()

    def choose_icon(self, inst):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an icon", "", "Images (*.png *.jpg *.jpeg)")
        if not path:
            return
        try:
            ops.set_custom_icon(self.ctx.store, inst.id, Path(path))
        except ops.InstanceOpError as e:
            warn(self, "Icon", str(e)); return
        self.ctx.instancesChanged.emit()

    def on_show(self):
        self.rebuild()

    def cards(self) -> list[InstanceCard]:
        return self.grid.findChildren(InstanceCard)

    def rebuild(self, *_):
        items = self.ctx.store.items
        key = [(i.id, i.name, i.meta, i.last_played_text(), str(self.ctx.store.icon_path(i)), self._icon_time(i), i.id == self.ctx.selected_id) for i in items] + [self.ctx.launcher.busy]
        if key == self._shown:
            return
        self._shown = key
        self.grid.set_items([InstanceCard(self.ctx, i, i.id == self.ctx.selected_id, self) for i in items] + [NewCard(self.ctx, self)])
        self.scroll.fit()

    def _icon_time(self, inst) -> int:
        p = self.ctx.store.icon_path(inst)
        try:
            return p.stat().st_mtime_ns if p else 0
        except OSError:
            return 0
