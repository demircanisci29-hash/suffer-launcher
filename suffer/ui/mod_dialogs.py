from __future__ import annotations
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget
from .liquid import LiquidGlassCheckbox, LiquidGlassDialog, LiquidGlassDropdown, LiquidGlassTextArea, LiquidGlassTextView, LiquidScrollArea, label
from .liquid.tokens import Type
from ..mods.manager import fits, loader_names


def _scroll_list(dlg: LiquidGlassDialog, spacing: int = 8) -> QVBoxLayout:
    """A scrolling column in the body of a dialog."""
    box = QWidget(); lay = QVBoxLayout(box); lay.setContentsMargins(0, 0, 4, 0); lay.setSpacing(spacing)
    dlg.body.addWidget(LiquidScrollArea(box), 1)
    return lay


def _close_button(dlg: LiquidGlassDialog) -> None:
    dlg.add_button("Close", "primary").clicked.connect(dlg.accept)


class InstallPlanDialog(LiquidGlassDialog):
    def __init__(self, plan, parent=None, title="Install"):
        super().__init__("These files will be installed", parent, width=500)
        self.setWindowTitle(title)
        self.body.setSpacing(5)
        for it in plan.items:
            tag = {"mod": "", "dependency": "  (required dependency)", "update": "  (update)"}[it.role]
            self.body.addWidget(label(f"•  {it.title or it.file.filename}  {it.file.version_number}{tag}", Type.BODY, it.role != "dependency", "text2" if it.role == "dependency" else "text", wrap=True))
        if plan.optional:
            self.add_note(f"{len(plan.optional)} optional dependency(ies) exist; install them separately if you want them.")
        for w in plan.warnings:
            self.add_note("⚠  " + w, "warning")
        self.add_button("Cancel").clicked.connect(self.reject)
        self.add_button("Install", "primary", "download").clicked.connect(self.accept)


class ProblemsDialog(LiquidGlassDialog):
    def __init__(self, issues, parent=None):
        super().__init__("Possible problems with the enabled mods", parent, width=600, height=380,
                         subtitle="These are detected from the mods' own metadata. They may still work, but the game is likely to fail to start or behave wrongly.")
        self.setWindowTitle("Mod problems")
        lay = _scroll_list(self)
        for i in issues:
            bad = i.severity == "error"
            lay.addWidget(label(("✖  " if bad else "⚠  ") + i.message + f"   [{i.file}]", Type.LABEL, bad, "error" if bad else "warning", wrap=True))
        lay.addStretch(1)
        _close_button(self)


class HistoryDialog(LiquidGlassDialog):
    def __init__(self, entries, parent=None):
        super().__init__("Installation history", parent, width=640, height=420)
        self.setWindowTitle("Mod history")
        self.body.addWidget(LiquidGlassTextArea("\n".join(f"{e['time'].replace('T', ' ')}   {e['event']:<8} {e['name']} {e.get('version', '')}  [{e.get('source', '')}]"
                                                          f"{'  (dependency)' if e.get('detail') == 'dependency' else ''}" for e in entries) or "Nothing installed through the launcher yet.",
                                                read_only=True, mono=True), 1)
        _close_button(self)


class UpdatesDialog(LiquidGlassDialog):
    def __init__(self, updates, parent=None):
        super().__init__(f"{len(updates)} update(s) available", parent, width=540, height=380)
        self.setWindowTitle("Mod updates")
        lay = _scroll_list(self, 0)
        self.checks = []
        for u in updates:
            c = LiquidGlassCheckbox(f"{u.title}   {u.current_version} → {u.new_file.version_number}", True)
            self.checks.append((c, u)); lay.addWidget(c)
        lay.addStretch(1)
        self.add_note("A backup of the instance is a good idea before updating many mods (Instances → ⋯ → Backups).")
        self.add_button("Cancel").clicked.connect(self.reject)
        self.add_button("Update selected", "primary", "download").clicked.connect(self.accept)

    def selected(self):
        return [u for c, u in self.checks if c.isChecked()]


class ModDetailDialog(LiquidGlassDialog):
    """Description + version picker. Loads on a worker thread so the window never blocks."""

    def __init__(self, ctx, inst, project, parent=None):
        super().__init__(project.title, parent, width=700, height=560, subtitle=f"{project.author}   ·   {project.downloads:,} downloads   ·   {project.source.capitalize()}", resizable=True)
        self.ctx, self.inst, self.project, self._closed = ctx, inst, project, False
        self.chosen = None
        self.view = LiquidGlassTextView(); self.view.anchorClicked.connect(self._link); self.view.setPlainText(project.description or "Loading…"); self.body.addWidget(self.view, 1)
        cap = label(f"Versions for {inst.mc_version} · {inst.loader}", Type.CAPTION, True, "text2"); cap.setContentsMargins(5, 0, 0, 0); self.body.addWidget(cap)
        self.versions = LiquidGlassDropdown(("Loading…",), name="Version"); self.body.addWidget(self.versions)
        self.note = label("", Type.CAPTION, True, "warning", wrap=True); self.note.hide(); self.body.addWidget(self.note)
        if project.url:
            self.add_button("Website", icon_name="external", left=True).clicked.connect(lambda: self._link(QUrl(project.url)))
        self.add_button("Close").clicked.connect(self.reject)
        self.ok = self.add_button("Install", "primary", "download"); self.ok.setEnabled(False); self.ok.clicked.connect(self._install)
        prov, mods = ctx.providers().get(project.source), ctx.mod_manager(inst)
        ctx.tasks.submit(lambda c_: (prov.get_project(project.id), prov.get_files(project.id, inst.mc_version, inst.loader), mods.folder_loader()), self._loaded)

    def _loaded(self, result, error):
        if self._closed:
            return
        if error:
            self.view.setPlainText(self.project.description); self.versions.clear(); self.versions.addItem("(unavailable)"); self.note.setText(error); self.note.show(); return
        proj, files, loader = result
        if proj.body:
            self.view.setMarkdown(proj.body) if self.project.source == "modrinth" else self.view.setPlainText(proj.body or self.project.description)
        self.files = files
        self.versions.clear()
        for f in files:
            tag = "" if f.channel == "release" else f"  [{f.channel}]"
            lock = "" if f.downloadable else "  (download not allowed by author)"
            its = f"  ·  {', '.join(loader_names(f))}" if self.inst.loader == "Vanilla" and loader_names(f) else ""       # files for any loader are listed there
            self.versions.addItem(f"{f.version_number}{its}{tag}{lock}", f)
        if not files:
            self.versions.addItem("No version for this Minecraft version / loader"); return
        self.versions.setCurrentIndex(next((n for n, f in enumerate(files) if fits(f, loader)), 0))
        self.ok.setEnabled(True)

    def _link(self, url: QUrl):
        if url.scheme() == "https":
            QDesktopServices.openUrl(url)

    def _install(self):
        self.chosen = self.versions.currentData()
        if self.chosen is not None:
            self.accept()

    def done(self, r):
        self._closed = True
        super().done(r)
