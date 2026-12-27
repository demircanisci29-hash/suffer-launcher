"""Shared base for the Mods and Resource Packs pages (instance picker + search + toggle rows)."""
from __future__ import annotations
import shutil
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from ..core.instances import Instance
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassIconButton, LiquidGlassInput, LiquidGlassMenu, LiquidGlassPanel,
                         LiquidGlassToggle, LiquidScrollArea, ask, label, panel_layout, warn)
from ..ui.liquid.tokens import Radius, Type
from ..ui.widgets import IconTile, InstanceCombo, clear_layout
from ..utils.files import patiently


class ItemRow(LiquidGlassCard):
    def __init__(self, icon: str, title: str, subtitle: str, enabled: bool, on_toggle, on_menu, role: str = "accent"):
        super().__init__("row", Radius.ROW, clickable=False)
        self.setFixedHeight(76)
        self.title = title
        h = panel_layout(self, vertical=False, margins=(14, 4, 8, 4), spacing=12)
        h.addWidget(IconTile(icon, 38, role))
        col = QVBoxLayout(); col.setSpacing(1); col.addStretch(1)
        col.addWidget(ElidedLabel(title, 15, True)); col.addWidget(ElidedLabel(subtitle, Type.CAPTION, False, "text2")); col.addStretch(1)
        h.addLayout(col, 1)
        self.toggle = LiquidGlassToggle(enabled, f"{title} enabled")
        self.toggle.toggled.connect(on_toggle)
        h.addWidget(self.toggle)
        more = LiquidGlassIconButton("more", "More"); more.clicked.connect(lambda: on_menu(more.mapToGlobal(more.rect().bottomLeft()))); h.addWidget(more)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: on_menu(self.mapToGlobal(pos)))


class EmptyState(LiquidGlassPanel):
    """Shown instead of a list that has nothing in it."""

    def __init__(self, icon: str, title: str, text: str = ""):
        super().__init__("panel")
        v = panel_layout(self, margins=(30, 26, 30, 30), spacing=6); v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon = IconTile(icon, 72); v.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter); v.addSpacing(6)
        self.title = label(title, Type.HEADING, True); v.addWidget(self.title, 0, Qt.AlignmentFlag.AlignHCenter)
        self.text = label(text, Type.LABEL, False, "text2", wrap=True); self.text.setAlignment(Qt.AlignmentFlag.AlignCenter); v.addWidget(self.text)

    def set(self, title: str, text: str) -> None:
        self.title.setText(title); self.text.setText(text)


class ListPage(Page):
    SUBDIR = "mods"
    FILTER = "Files (*)"
    SUFFIXES: tuple[str, ...] = ()
    EMPTY_TEXT = "Nothing here yet"
    ADD_TEXT = "Add"
    ICON = "mods"

    def __init__(self, ctx, title, subtitle):
        super().__init__(ctx, title, subtitle)
        self.setAcceptDrops(True)
        self.combo = InstanceCombo(ctx)
        self.search = LiquidGlassInput(placeholder="Search…", icon_name="search", clearable=True); self.search.setAccessibleName(f"Search {title}")
        self.search.textChanged.connect(self._filter)
        bar = QHBoxLayout(); bar.setSpacing(0); bar.setContentsMargins(3, 0, 3, 0)
        bar.addWidget(self.combo, 2); bar.addWidget(self.search, 3); bar.addSpacing(4)
        b_add = LiquidGlassButton(self.ADD_TEXT, "plus", "primary"); b_add.clicked.connect(self._add)
        b_dir = LiquidGlassIconButton("folder", "Open folder", "secondary"); b_dir.clicked.connect(self._open_dir)
        b_ref = LiquidGlassIconButton("refresh", "Refresh", "secondary"); b_ref.clicked.connect(lambda: self.reload(force=True))
        for b in (*self.header_buttons(), b_add):
            self.head_right.addWidget(b)
        for b in (*self.toolbar_extras(), b_dir, b_ref):
            bar.addWidget(b)
        self.body.addLayout(bar)

        self.rows_box = QWidget(); self.rows = QVBoxLayout(self.rows_box)
        self.rows.setContentsMargins(0, 0, 2, 6); self.rows.setSpacing(0); self.rows.addStretch(1)
        self.scroll = LiquidScrollArea(self.rows_box)
        self.empty = EmptyState(self.ICON, self.EMPTY_TEXT)
        self.body.addWidget(self.scroll, 1); self.body.addWidget(self.empty, 1)
        self.summary = ElidedLabel("", Type.CAPTION, True, shadow=True); self.summary.setContentsMargins(12, 0, 0, 4)
        self.body.addWidget(self.summary)
        self._entries: list = []
        self._shown = None                                       # what the rows currently show (see _signature)
        ctx.selectedChanged.connect(lambda *_: self.reload())
        ctx.instancesChanged.connect(lambda *_: self.reload())
        self.reload()

    # ---- to be provided by subclasses
    def instance_entries(self, d: Path) -> list: raise NotImplementedError
    def make_row(self, entry, inst: Instance, d: Path) -> ItemRow: raise NotImplementedError
    def summary_text(self, entries: list) -> str: return f"{len(entries)} items"
    def delete_entry(self, entry): raise NotImplementedError
    def extra_actions(self, entry) -> list: return []            # (text, icon, function)
    def header_buttons(self) -> list: return []                  # next to the Add button
    def toolbar_extras(self) -> list: return []                  # icon buttons next to the search field
    def row_state(self, entry) -> tuple: return ()               # anything besides name/size/enabled that changes the look of a row

    # ---- common
    def on_show(self): self.reload()

    def _dir(self) -> Path | None:
        inst = self.ctx.selected()
        if not inst:
            return None
        d = self.ctx.instance_dir(inst) / self.SUBDIR
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _signature(self, inst, entries: list) -> tuple:
        return (inst.id, tuple((str(e.path), e.size, e.enabled, self.row_state(e)) for e in entries))

    def reload(self, *_, force: bool = False):
        inst = self.ctx.selected()
        if not inst:
            self._entries, self._shown = [], None
            clear_layout(self.rows, keep=1)
            self._show_empty("No instance selected", "Create an instance first on the Instances page.")
            self.summary.setFullText(""); return
        d = self.ctx.instance_dir(inst)
        entries = self.instance_entries(d)
        sig = self._signature(inst, entries)
        if force or sig != self._shown:                          # the folder is read every time, the widgets are rebuilt only on changes
            self._shown, self._entries = sig, entries            # rows and list always share the same entry objects
            clear_layout(self.rows, keep=1)
            for e in self._entries:
                self.rows.insertWidget(self.rows.count() - 1, self.make_row(e, inst, d))
            self.scroll.fit()
        if not self._entries:
            self._show_empty(self.EMPTY_TEXT, f"Use “{self.ADD_TEXT}” or drag files here.\n{d / self.SUBDIR}")
        else:
            self.empty.hide(); self.scroll.show()
        self.summary.setFullText(self.summary_text(self._entries))
        self._filter(self.search.text())

    def _show_empty(self, title: str, sub: str):
        self.empty.set(title, sub)
        self.empty.show(); self.scroll.hide()

    def item_rows(self) -> list[ItemRow]:
        return [w for i in range(self.rows.count()) if isinstance(w := self.rows.itemAt(i).widget(), ItemRow)]

    def _filter(self, text: str):
        t = text.strip().lower()
        for w in self.item_rows():
            w.setVisible(t in w.title.lower())

    def _copy_in(self, files: list[str]):
        d = self._dir()
        if d is None:
            return
        n, skipped = 0, 0
        for f in files:
            src = Path(f)
            if src.is_file() and src.suffix.lower() in self.SUFFIXES:
                shutil.copy2(src, d / src.name); n += 1
            else:
                skipped += 1
        if n:
            self.reload()
            self.notify(f"{n} file{'s' if n != 1 else ''} added", "", "success")
        elif skipped:
            self.notify("Nothing was added", f"Only {', '.join(self.SUFFIXES)} files can be added here.", "warning")

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, self.ADD_TEXT, "", self.FILTER)
        if files:
            self._copy_in(files)

    def _open_dir(self):
        d = self._dir()
        if d:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _row_menu(self, entry, pos):
        m = LiquidGlassMenu(self)
        m.add("Show in folder", "folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(entry.path).parent))))
        for text, icon, fn in self.extra_actions(entry):
            m.add(text, icon, fn)
        m.addSeparator(); m.add("Delete…", "trash", lambda: self._confirm_delete(entry), danger=True)
        m.exec(pos)
        m.deleteLater()

    def _confirm_delete(self, entry):
        if ask(self, "Delete", f"Delete “{entry.name}”?", yes="Delete", danger=True, info="The file is removed from this instance."):
            try:
                patiently(lambda: self.delete_entry(entry))
            except OSError as e:
                warn(self, "Delete", f"“{entry.name}” could not be deleted.", str(e))
            self.reload()

    # drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._copy_in([u.toLocalFile() for u in e.mimeData().urls()])
