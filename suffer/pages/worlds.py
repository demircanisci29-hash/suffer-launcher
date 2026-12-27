from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from .listpage import EmptyState
from ..core.packs import human_size
from ..ui.busy import run_with_progress
from ..ui.imglabel import ImageLabel
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassIconButton, LiquidGlassMenu, LiquidGlassMessageBox, LiquidScrollArea, ask, label, panel_layout, warn)
from ..ui.liquid.tokens import Radius, Type
from ..ui.widgets import InstanceCombo, clear_layout
from ..ui.world_dialogs import WorldBackupsDialog
from ..worlds import manager as wm


class WorldRow(LiquidGlassCard):
    def __init__(self, ctx, w: wm.WorldInfo, page):
        super().__init__("row", Radius.CARD, clickable=False)
        self.page, self.w = page, w
        self.setFixedHeight(100)
        h = panel_layout(self, vertical=False, margins=(15, 5, 10, 5), spacing=14)
        ic = ImageLabel(ctx, 58, "block:World")
        if w.icon:
            ic.set_path(w.icon)
        h.addWidget(ic)
        col = QVBoxLayout(); col.setSpacing(1); col.addStretch(1)
        bits = [w.folder, w.version or "unknown version", w.game_mode + (" · Hardcore" if w.hardcore else "") if w.game_mode else ""]
        when = (w.last_played or w.modified)
        bits.append(f"played {when:%Y-%m-%d %H:%M}" if when else "")
        self.size_lbl = label("…", Type.CAPTION, False, "text2")
        col.addWidget(ElidedLabel(w.name + ("   (unreadable level.dat)" if not w.readable else ""), 16, True, "text" if w.readable else "warning"))
        col.addWidget(ElidedLabel("  ·  ".join(b for b in bits if b), Type.CAPTION, False, "text2")); col.addWidget(self.size_lbl); col.addStretch(1)
        h.addLayout(col, 1)
        btns = QHBoxLayout(); btns.setSpacing(0); h.addLayout(btns)
        b = LiquidGlassButton("Back up", "backup", "secondary"); b.clicked.connect(lambda: page.backup_now(w)); btns.addWidget(b)
        o = LiquidGlassButton("Open", "folder", "secondary"); o.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(w.path)))); btns.addWidget(o)
        self.more = LiquidGlassIconButton("more", "More"); self.more.clicked.connect(self._menu); btns.addWidget(self.more)

    def set_size(self, n: int):
        self.size_lbl.setText(human_size(n))

    def _menu(self):
        m = LiquidGlassMenu(self)
        m.add("Backups…", "history", lambda: self.page.backups(self.w)); m.add("Export…", "upload", lambda: self.page.export(self.w))
        m.addSeparator(); m.add("Delete…", "trash", lambda: self.page.delete(self.w), danger=True)
        m.open_at(self.more)
        m.deleteLater()


class WorldsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Worlds", "Back up, restore, import and export your Minecraft worlds.")
        bar = QHBoxLayout(); bar.setSpacing(0); bar.setContentsMargins(3, 0, 3, 0)
        self.combo = InstanceCombo(ctx); self.combo.setMaximumWidth(380); bar.addWidget(self.combo, 2); bar.addStretch(1)
        imp = LiquidGlassButton("Import", "download", "primary"); imp.clicked.connect(self.import_world); bar.addWidget(imp)
        sav = LiquidGlassButton("Saves folder", "folder", "secondary"); sav.clicked.connect(self.open_saves); bar.addWidget(sav)
        ref = LiquidGlassIconButton("refresh", "Refresh", "secondary"); ref.clicked.connect(lambda: self.reload()); bar.addWidget(ref)
        self.body.addLayout(bar)
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 6); self.lay.setSpacing(0); self.lay.addStretch(1)
        self.scroll = LiquidScrollArea(self.box); self.body.addWidget(self.scroll, 1)
        self.empty = EmptyState("worlds", "No worlds yet", ""); self.empty.hide(); self.body.addWidget(self.empty, 1)
        self.status = label("", Type.CAPTION, True, wrap=True, shadow=True); self.status.setContentsMargins(12, 0, 0, 4); self.body.addWidget(self.status)
        self._token = 0
        ctx.selectedChanged.connect(lambda *_: self.reload()); ctx.instancesChanged.connect(lambda *_: self.reload())

    def on_show(self):
        self.reload()

    # ------------------------------------------------------------ helpers
    def _inst(self):
        return self.ctx.selected()

    def _dir(self, inst) -> Path:
        return self.ctx.instance_dir(inst)

    def _running(self, inst, modify: bool) -> bool:
        if self.ctx.launcher.busy and self.ctx.launcher.running_id == inst.id:
            if modify:
                warn(self, "Worlds", "Close Minecraft first.", "Worlds cannot be changed while the game is running.")
                return True
            return not ask(self, "Minecraft is running", "The world is in use; a copy made now may be inconsistent.", yes="Continue anyway", danger=True)
        return False

    def _progress(self, c):
        return lambda a, t, f: c.progress(100 * a / max(t, 1), f)

    def _show_empty(self, title: str, text: str):
        self.empty.set(title, text); self.empty.setVisible(bool(title)); self.scroll.setVisible(not title)

    # ------------------------------------------------------------ listing
    def reload(self, *_):
        inst = self._inst()
        clear_layout(self.lay, keep=1)
        self._token += 1
        if not inst:
            self.status.setText(""); self._show_empty("No instance selected", "Create an instance first."); return
        self._show_empty("", "")
        self.status.setText("Reading worlds…")
        token, d = self._token, self._dir(inst)

        def done(worlds, err):
            if token != self._token or self.closed:
                return
            if err:
                self.status.setText(err); return
            rows = []
            for w in worlds:
                r = WorldRow(self.ctx, w, self); rows.append(r); self.lay.insertWidget(self.lay.count() - 1, r)
            self.scroll.fit()
            self.status.setText(f"{len(worlds)} world{'s' if len(worlds) != 1 else ''}" if worlds else "")
            self._show_empty("" if worlds else "No worlds in this instance yet", "Play once, or import a world.")
            self.ctx.tasks.submit(lambda c: [wm.folder_size(w.path) for w in worlds], lambda sizes, e: self._sizes(token, rows, sizes, e))
        self.ctx.tasks.submit(lambda c: wm.list_worlds(d), done)

    def _sizes(self, token, rows, sizes, err):
        if token != self._token or err or not sizes or self.closed:
            return
        for r, n in zip(rows, sizes):
            try:
                r.set_size(n)
            except RuntimeError:
                pass                                                  # row was rebuilt meanwhile

    # ------------------------------------------------------------ actions
    def open_saves(self):
        inst = self._inst()
        if inst:
            d = self._dir(inst) / "saves"; d.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _result(self, title: str, success: str):
        """Error dialog or a short success message."""
        def done(r, e):
            if e and e != "Cancelled":
                warn(self, title, e)
            elif not e:
                self.notify(success, str(r or ""), "success")
        return done

    def backup_now(self, w):
        inst = self._inst()
        if not inst or self._running(inst, False):
            return
        d, root = self._dir(inst), self.ctx.store.backups_dir / inst.id / "worlds"
        done = self._result("Backup failed", f"“{w.name}” backed up")
        run_with_progress(self, self.ctx, f"Backing up “{w.name}”", lambda c: wm.backup_world(d, w.folder, root, "", self._progress(c), c.cancel),
                          lambda r, e: done(Path(r).name if r else "", e))

    def backups(self, w):
        inst = self._inst()
        if inst:
            WorldBackupsDialog(self.ctx, inst, w, self).exec(); self.reload()

    def export(self, w):
        inst = self._inst()
        if not inst or self._running(inst, False):
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export world", f"{w.folder}.zip", "World archive (*.zip)")
        if path:
            d, done = self._dir(inst), self._result("Export failed", f"“{w.name}” exported")
            run_with_progress(self, self.ctx, f"Exporting “{w.name}”", lambda c: wm.export_world(d, w.folder, Path(path), self._progress(c), c.cancel), lambda r, e: done(path, e))

    def import_world(self):
        inst = self._inst()
        if not inst or self._running(inst, True):
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import world", "", "World archive (*.zip)")
        if path:
            d, done = self._dir(inst), self._result("Import failed", "World imported")
            run_with_progress(self, self.ctx, "Importing world", lambda c: wm.import_world(d, Path(path), self._progress(c), c.cancel), lambda r, e: (done(r, e), self.reload()))

    def delete(self, w):
        inst = self._inst()
        if not inst or self._running(inst, True):
            return
        box = LiquidGlassMessageBox(self, "Delete world", f"Permanently delete “{w.name}”?", "warning", "This removes the world folder from the disk and cannot be undone.",
                                    checkbox="Make a backup first (recommended)", checked=True)
        box.add_choice("no", "Cancel", default=True); box.add_choice("yes", "Delete", "destructive", icon_name="trash")
        if box.run() != "yes":
            return
        d, root, backup = self._dir(inst), self.ctx.store.backups_dir / inst.id / "worlds", box.check.isChecked()

        def work(c):
            if backup:
                wm.backup_world(d, w.folder, root, "before delete", self._progress(c), c.cancel)       # if this fails, nothing is deleted
            wm.delete_world(d, w.folder)
        done = self._result("Delete failed", f"“{w.name}” deleted")
        run_with_progress(self, self.ctx, f"Deleting “{w.name}”", work, lambda r, e: (done("A backup was kept." if backup else "", e), self.reload()))
