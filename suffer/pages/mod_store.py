from __future__ import annotations
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget, QDialog
from .base import Page
from ..mods.registry import ModRegistry
from ..ui.anim import later
from ..ui.busy import run_with_progress
from ..ui.imglabel import ImageLabel
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassDropdown, LiquidGlassInput, LiquidGlassMessageBox, LiquidGlassTabBar,
                         LiquidScrollArea, label, panel_layout, tell, warn)
from ..ui.liquid.tokens import Radius, Type
from ..ui.mod_dialogs import InstallPlanDialog, ModDetailDialog
from ..ui.widgets import InstanceCombo, clear_layout

PAGE_SIZE = 20
SOURCES = ("modrinth", "curseforge")


class ModCard(LiquidGlassCard):
    def __init__(self, ctx, project, installed: bool, page):
        super().__init__("row", Radius.CARD)
        self.setFixedHeight(104)
        self.setAccessibleName(f"{project.title}. {project.description}")
        h = panel_layout(self, vertical=False, margins=(16, 6, 12, 6), spacing=14)
        icon = ImageLabel(ctx, 60, "mods"); icon.set_url(project.icon_url); h.addWidget(icon)
        col = QVBoxLayout(); col.setSpacing(2); col.addStretch(1)
        col.addWidget(ElidedLabel(project.title, 16, True))
        col.addWidget(ElidedLabel(f"{project.author}  ·  {project.downloads:,} downloads  ·  {', '.join(project.categories[:3])}", Type.CAPTION, False, "text2"))
        col.addWidget(ElidedLabel(project.description, Type.LABEL)); col.addStretch(1)
        h.addLayout(col, 1)
        btns = QHBoxLayout(); btns.setSpacing(0)
        more = LiquidGlassButton("Details", None, "secondary"); more.clicked.connect(lambda: page.show_details(project)); btns.addWidget(more)
        b = LiquidGlassButton("Installed" if installed else "Install", "check" if installed else "download", "secondary" if installed else "primary")
        b.setEnabled(not installed)
        b.clicked.connect(lambda: page.install(project)); btns.addWidget(b)
        h.addLayout(btns)
        self.clicked.connect(lambda: page.show_details(project))


class ModStorePage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Mod Store", "Search Modrinth and CurseForge and install mods with their dependencies.")
        self.source, self._token, self._offset, self._total, self._loading = "modrinth", 0, 0, 0, False
        self.tabs = LiquidGlassTabBar(); self.tabs.addTab("Modrinth"); self.tabs.addTab("CurseForge")
        self.tabs.currentChanged.connect(lambda i: self._set_source(SOURCES[i]))
        self.head_right.addWidget(self.tabs)
        bar = QHBoxLayout(); bar.setSpacing(0); bar.setContentsMargins(3, 0, 3, 0)
        self.combo = InstanceCombo(ctx)
        self.search = LiquidGlassInput(placeholder="Search mods…", icon_name="search", clearable=True); self.search.setAccessibleName("Search mods")
        self.sort = LiquidGlassDropdown(name="Sort by"); self.sort.setFixedWidth(180)
        for text, key in (("Relevance", "relevance"), ("Downloads", "downloads"), ("Recently updated", "updated"), ("Newest", "newest")):
            self.sort.addItem(text, key)
        bar.addWidget(self.combo, 2); bar.addWidget(self.search, 3); bar.addWidget(self.sort)
        self.body.addLayout(bar)
        self.filter_lbl = label("", Type.CAPTION, True, shadow=True); self.filter_lbl.setContentsMargins(12, 0, 0, 0); self.body.addWidget(self.filter_lbl)
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 6); self.lay.setSpacing(0); self.lay.addStretch(1)
        self.scroll = LiquidScrollArea(self.box)
        self.scroll.verticalScrollBar().valueChanged.connect(self._maybe_more)       # lazy loading
        self.body.addWidget(self.scroll, 1)
        self.status = label("", Type.LABEL, True, wrap=True, shadow=True); self.status.setContentsMargins(12, 0, 0, 4); self.body.addWidget(self.status)
        self.debounce = QTimer(self); self.debounce.setSingleShot(True); self.debounce.setInterval(350); self.debounce.timeout.connect(lambda: self.refresh(True))
        self.search.textChanged.connect(lambda *_: self.debounce.start())
        self.sort.currentIndexChanged.connect(lambda *_: self.refresh(True))
        ctx.selectedChanged.connect(lambda *_: self._context_changed())
        ctx.modsChanged.connect(lambda *_: self._context_changed())
        self._shown_once = False

    def on_show(self):
        if not self._shown_once:
            self._shown_once = True
            self.refresh(True)
        else:
            later(0, self, self._maybe_more)        # the first page may have arrived while another page was open
        self._update_filter_label()

    def _context_changed(self):
        """Another instance or other installed mods: search again, but only if the page was ever opened (it needs the network)."""
        self._update_filter_label()
        if self._shown_once:
            self.refresh(True)

    def _update_filter_label(self):
        inst = self.ctx.selected()
        self.filter_lbl.setText(f"Showing mods for Minecraft {inst.mc_version} · {inst.loader}" if inst else "")

    def _set_source(self, src: str):
        if src == self.source:
            return
        if src == "curseforge" and "curseforge" not in self.ctx.providers():
            self.tabs.setCurrentIndex(SOURCES.index(self.source))
            tell(self, "CurseForge", "CurseForge needs your own (free) API key.", "info", "Create one at console.curseforge.com and paste it in Settings → Mods.\nUntil then Modrinth is used.")
            return
        self.source = src
        self.refresh(True)

    # ------------------------------------------------------------ searching
    def refresh(self, reset: bool = True):
        self._update_filter_label()
        inst = self.ctx.selected()
        if reset:
            self._token += 1; self._offset = 0; self._total = 0; clear_layout(self.lay, keep=1)
        if not inst:
            self.status.setText("Create an instance first (Instances page)."); return
        prov = self.ctx.providers().get(self.source)
        if prov is None:
            self.status.setText("This source is not available."); return
        if self._loading and not reset:
            return
        self._loading = True
        self.status.setText("Searching…")
        token, off, q, sort = self._token, self._offset, self.search.text().strip(), self.sort.currentData()
        self.ctx.tasks.submit(lambda c: prov.search(q, inst.mc_version, inst.loader, off, PAGE_SIZE, sort), lambda res, err: self._got(token, res, err))

    def _got(self, token: int, res, err: str):
        if token != self._token or self.closed:
            return                                              # outdated answer (user typed something else)
        self._loading = False
        if err:
            self.status.setText(err); return
        inst = self.ctx.selected()
        have = ModRegistry(self.ctx.instance_dir(inst)).project_ids(self.source) if inst else {}
        for p in res.projects:
            self.lay.insertWidget(self.lay.count() - 1, ModCard(self.ctx, p, p.id in have, self))
        self.scroll.fit()
        self._offset += len(res.projects); self._total = res.total
        self.status.setText("" if res.projects or self._offset else "No mods found for this search / version / loader.")
        later(0, self, self._maybe_more)

    def _maybe_more(self, *_):
        """Load the next results when the end of the list comes near. Never while the page is hidden: it has no scroll range then,
        so every answer would trigger the next request until all (more than 10,000) mods are loaded."""
        if not self.isVisible():
            return
        shown_to = self.scroll.verticalScrollBar().value() + self.scroll.viewport().height()
        if not self._loading and self._offset < self._total and shown_to >= self.lay.sizeHint().height() - 240:      # the layout knows its height before the scroll bar does
            self.refresh(False)

    # ------------------------------------------------------------ installing
    def show_details(self, project):
        inst = self.ctx.selected()
        if not inst:
            return
        dlg = ModDetailDialog(self.ctx, inst, project, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.chosen is not None:
            self.install(project, dlg.chosen)

    def install(self, project, file=None):
        inst = self.ctx.selected()
        if not inst:
            return
        mgr = self.ctx.mod_manager(inst)

        def planned(plan, err):
            if err:
                warn(self, "Mod Store", err); return
            if plan.blocked:
                url = next((u for _, _, u in plan.blocked if u), "")
                box = LiquidGlassMessageBox(self, "Cannot install automatically", "\n\n".join(f"{t}: {why}" for t, why, _ in plan.blocked), "warning")
                if url.startswith("https://"):
                    box.add_choice("web", "Open website", icon_name="external")
                box.add_choice("close", "Close", "primary", default=True)
                if box.run() == "web":
                    QDesktopServices.openUrl(QUrl(url))
                return
            if not plan.items:
                tell(self, "Mod Store", "\n".join(plan.warnings) or "Nothing to install."); return
            if InstallPlanDialog(plan, self).exec() != QDialog.DialogCode.Accepted:
                return

            def work(c):
                return mgr.execute(plan, lambda pr: c.progress(pr.percent, f"Downloading {pr.current} ({pr.files_done}/{pr.files_total})"), c.cancel)

            def done(res, e):
                if e:
                    warn(self, "Install failed", e); return
                self.ctx.modsChanged.emit()
                self.notify(f"{project.title} installed", ", ".join(res), "success")
            run_with_progress(self, self.ctx, f"Installing {project.title}", work, done)

        run_with_progress(self, self.ctx, "Checking dependencies", lambda c: mgr.plan_install(project.source, project.id, file, project.title), planned, cancellable=False)
