from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from .base import Page
from .listpage import EmptyState
from ..core.packs import human_size
from ..screens import manager as sm
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassCheckbox, LiquidGlassDialog, LiquidGlassIconButton, LiquidScrollArea, ask, label, panel_layout, warn)
from ..ui.liquid.icons import draw_icon
from ..ui.liquid.painter import GlassSpec, glass
from ..ui.liquid.theme import theme
from ..ui.liquid.tokens import Type
from ..ui.widgets import CardGrid, InstanceCombo, draw_picture

BATCH = 30
TILE_W, TILE_H, THUMB_H = 210, 186, 116
THUMB = 260                                               # longest edge of the decoded thumbnails


class Thumb(QWidget):
    def __init__(self):
        super().__init__()
        self._pm: QPixmap | None = None
        self.setFixedHeight(THUMB_H)

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._pm = pm
        self.update()

    def pixmap(self) -> QPixmap | None:
        return self._pm

    def paintEvent(self, _):
        p, r = QPainter(self), QRectF(self.rect())
        if self._pm is not None:
            draw_picture(p, self._pm, r, 11)
        else:
            p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), GlassSpec("inset", 11, (0, 0, 0, 0))))
            draw_icon(p, "screenshots", QRectF(r.center().x() - 13, r.center().y() - 13, 26, 26), theme.color("muted"))


class ScreenTile(LiquidGlassCard):
    def __init__(self, ctx, shot: sm.Shot, page):
        super().__init__()
        self.ctx, self.shot = ctx, shot
        self.setFixedHeight(TILE_H); self.setMinimumWidth(TILE_W)
        self.setAccessibleName(f"Screenshot {shot.name}")
        v = panel_layout(self, margins=(8, 8, 8, 4), spacing=3)
        self.img = Thumb(); v.addWidget(self.img)
        row = QHBoxLayout(); row.setSpacing(2)
        self.check = LiquidGlassCheckbox("", False); self.check.setAccessibleName(f"Select {shot.name}"); row.addWidget(self.check)
        col = QVBoxLayout(); col.setSpacing(0)
        col.addWidget(ElidedLabel(shot.name, Type.MICRO, True)); col.addWidget(ElidedLabel(f"{shot.modified:%Y-%m-%d %H:%M}  ·  {human_size(shot.size)}", Type.MICRO, False, "text2"))
        row.addLayout(col, 1); v.addLayout(row)
        self.check.toggled.connect(self.setSelected)
        self.clicked.connect(lambda: page.preview(shot))
        ctx.thumbs.loaded.connect(self._loaded)
        self.img.set_pixmap(ctx.thumbs.get(shot.path, THUMB))

    def set_checked(self, on: bool) -> None:
        self.check.set_state(on); self.setSelected(on)

    def _loaded(self, path: str):
        if path == str(self.shot.path):
            self.img.set_pixmap(self.ctx.thumbs.get(self.shot.path, THUMB))


class PreviewDialog(LiquidGlassDialog):
    def __init__(self, ctx, page, shots: list, index: int):
        super().__init__("Screenshot", page, width=560, subtitle=" ")
        self.ctx, self.page, self.shots, self.i = ctx, page, shots, index
        geo = page.screen().availableGeometry()
        self.box = (int(geo.width() * 0.72), int(geo.height() * 0.62))
        self.view = QLabel(); self.view.setAlignment(Qt.AlignmentFlag.AlignCenter); self.view.setMinimumSize(480, 300); self.body.addWidget(self.view, 1)
        for icon, tip, d in (("chevron-left", "Previous (←)", -1), ("chevron-right", "Next (→)", 1)):
            b = LiquidGlassIconButton(icon, tip, "secondary"); b.clicked.connect(lambda _=False, d=d: self.step(d)); self._footer().insertWidget(0 if d < 0 else 1, b)
        self.add_button("Open location", icon_name="folder").clicked.connect(self._open)
        self.add_button("Export…", icon_name="upload").clicked.connect(self._export)
        self.add_button("Delete…", "destructive", "trash").clicked.connect(self._delete)
        self.show_current()

    def show_current(self):
        if not self.shots:
            self.accept(); return
        self.i %= len(self.shots)
        s = self.shots[self.i]
        self.title_lbl.setText(s.name)
        self.sub_lbl.setText(f"{self.i + 1} of {len(self.shots)}  ·  {s.modified:%Y-%m-%d %H:%M}  ·  {human_size(s.size)}")
        d = self.devicePixelRatioF()
        r = QImageReader(str(s.path)); r.setAutoTransform(True)
        size = r.size()
        if size.isValid():
            r.setScaledSize(size.scaled(int(self.box[0] * d), int(self.box[1] * d), Qt.AspectRatioMode.KeepAspectRatio))
        img = r.read()
        if img.isNull():
            self.view.setText("This image cannot be displayed.")
        else:
            pm = QPixmap.fromImage(img); pm.setDevicePixelRatio(d); self.view.setPixmap(pm)

    def step(self, d: int):
        self.i += d; self.show_current()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Left: self.step(-1)
        elif e.key() == Qt.Key.Key_Right: self.step(1)
        else: super().keyPressEvent(e)

    def _open(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.shots[self.i].path.parent)))

    def _export(self):
        self.page.export([self.shots[self.i]])

    def _delete(self):
        s = self.shots[self.i]
        if self.page.delete([s], self):
            self.shots.pop(self.i); self.show_current()


class ScreenshotsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Screenshots", "Browse, export and clean up your in-game screenshots.")
        self.shots: list = []
        self.tiles: list[ScreenTile] = []
        self.built = 0
        self._token = 0
        bar = QHBoxLayout(); bar.setSpacing(0); bar.setContentsMargins(3, 0, 3, 0)
        self.combo = InstanceCombo(ctx); self.combo.setMaximumWidth(380); bar.addWidget(self.combo, 2); bar.addStretch(1)
        for text, icon, fn, var in (("Open folder", "folder", self.open_folder, "secondary"), ("Select all", "check", self.select_all, "secondary"), ("Export", "upload", self.export_selected, "secondary"), ("Delete", "trash", self.delete_selected, "destructive")):
            b = LiquidGlassButton(text, icon, var); b.clicked.connect(fn); bar.addWidget(b)
        self.body.addLayout(bar)
        self.grid = CardGrid(TILE_W + 14, 0)
        holder = QWidget(); hv = QVBoxLayout(holder); hv.setContentsMargins(0, 0, 2, 6); hv.addWidget(self.grid); hv.addStretch(1)
        self.scroll = LiquidScrollArea(holder)
        self.scroll.verticalScrollBar().valueChanged.connect(self._maybe_more)
        self.body.addWidget(self.scroll, 1)
        self.empty = EmptyState("screenshots", "No screenshots yet", "Press F2 in the game to take one."); self.empty.hide(); self.body.addWidget(self.empty, 1)
        self.status = label("", Type.CAPTION, True, wrap=True, shadow=True); self.status.setContentsMargins(12, 0, 0, 4); self.body.addWidget(self.status)
        ctx.selectedChanged.connect(lambda *_: self.reload())

    def on_show(self):
        self.reload()

    def _inst(self):
        return self.ctx.selected()

    def _dir(self) -> Path | None:
        i = self._inst()
        return self.ctx.instance_dir(i) if i else None

    def _show_empty(self, on: bool, title: str = "No screenshots yet", text: str = "Press F2 in the game to take one."):
        self.empty.set(title, text); self.empty.setVisible(on); self.scroll.setVisible(not on)

    def reload(self, *_):
        self._token += 1
        self.grid.set_items([]); self.tiles, self.built = [], 0
        d = self._dir()
        if d is None:
            self.status.setText(""); self._show_empty(True, "No instance selected", "Create an instance first."); return
        token = self._token

        def done(shots, err):
            if token != self._token or self.closed:
                return
            if err:
                self.status.setText(err); return
            self.shots = shots
            self._show_empty(not shots)
            self.status.setText(f"{len(shots)} screenshot(s)" if shots else "")
            self._more()
        self.ctx.tasks.submit(lambda c: sm.list_screenshots(d), done)

    def _more(self):
        batch = self.shots[self.built:self.built + BATCH]
        if not batch:
            return
        new = [ScreenTile(self.ctx, s, self) for s in batch]
        self.built += len(batch); self.tiles += new; self.grid.add_items(new); self.scroll.fit()

    def _maybe_more(self, *_):
        bar = self.scroll.verticalScrollBar()
        if self.built < len(self.shots) and bar.value() >= bar.maximum() - 300:
            self._more()

    # ------------------------------------------------------------ actions
    def preview(self, shot):
        idx = next((i for i, s in enumerate(self.shots) if s.path == shot.path), 0)
        before = len(self.shots)
        PreviewDialog(self.ctx, self, self.shots, idx).exec()
        if len(self.shots) != before:
            self.reload()

    def selected(self) -> list:
        return [t.shot for t in self.tiles if t.check.isChecked()]

    def select_all(self):
        on = not all(t.check.isChecked() for t in self.tiles)
        for t in self.tiles:
            t.set_checked(on)

    def open_folder(self):
        d = self._dir()
        if d:
            f = sm.shots_dir(d); f.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))

    def export_selected(self):
        sel = self.selected()
        if not sel:
            self.notify("Nothing selected", "Tick the screenshots you want to export first."); return
        self.export(sel)

    def export(self, shots: list):
        d = self._dir()
        dest = QFileDialog.getExistingDirectory(self, "Export screenshots to…")
        if not dest or d is None:
            return
        try:
            done = sm.export_screenshots(d, [s.path for s in shots], Path(dest))
        except (sm.ScreenshotError, OSError) as e:
            warn(self, "Export failed", str(e)); return
        self.notify(f"Exported {len(done)} file(s)", dest, "success")

    def delete_selected(self):
        sel = self.selected()
        if not sel:
            self.notify("Nothing selected", "Tick the screenshots you want to delete first."); return
        if self.delete(sel):
            self.reload()

    def delete(self, shots: list, parent=None) -> bool:
        d = self._dir()
        if d is None or not ask(parent or self, "Delete screenshots", f"Permanently delete {len(shots)} screenshot(s)?", yes="Delete", danger=True, info="This cannot be undone."):
            return False
        try:
            n = sm.delete_screenshots(d, [s.path for s in shots])
        except (sm.ScreenshotError, OSError) as e:
            warn(parent or self, "Delete failed", str(e)); return False
        self.notify(f"Deleted {n} screenshot(s)", "", "success")
        return True
