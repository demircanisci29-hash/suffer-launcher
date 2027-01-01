from __future__ import annotations
from PySide6.QtWidgets import QDialog
from .listpage import ListPage, ItemRow
from ..utils.files import patiently
from ..core.modsets import ModSetManager, ModSetError, norm
from ..core.packs import list_mods, set_mod_enabled, human_size
from ..mods.jarmeta import analyze, scan_folder
from ..mods.models import ProviderError
from ..mods.registry import ModRegistry
from ..ui.busy import adopt_mods, run_with_progress
from ..ui.liquid import LiquidGlassButton, LiquidGlassIconButton, ask, warn
from ..ui.mod_dialogs import UpdatesDialog, HistoryDialog, ProblemsDialog


class ModsPage(ListPage):
    SUBDIR = "mods"
    FILTER = "Mods (*.jar)"
    SUFFIXES = (".jar",)
    EMPTY_TEXT = "No mods installed"
    ADD_TEXT = "Add mod"
    ICON = "mods"

    def __init__(self, ctx):
        self._deps: set = set()
        self._mgr = None
        self._err = ""
        self._key = ""
        self._issues: list = []
        self._scan_token = 0
        super().__init__(ctx, "Mods", "Every Minecraft version + loader has its own mods and dependencies.")
        ctx.modsChanged.connect(lambda *_: self.reload())

    def header_buttons(self):
        self.b_prob = LiquidGlassButton("Problems", "warning", "destructive"); self.b_prob.clicked.connect(self.show_problems); self.b_prob.hide()
        self.b_upd = LiquidGlassButton("Updates", "download", "secondary"); self.b_upd.clicked.connect(self.check_updates)
        self.b_use = LiquidGlassButton("Use stored mods", "mods", "primary"); self.b_use.clicked.connect(self.use_stored); self.b_use.hide()
        self.b_loader = LiquidGlassButton("Choose a loader", "swap", "primary"); self.b_loader.clicked.connect(self.choose_loader); self.b_loader.hide()
        return [self.b_use, self.b_loader, self.b_prob, self.b_upd]

    def toolbar_extras(self):
        self.b_hist = LiquidGlassIconButton("history", "Installation history", "secondary"); self.b_hist.clicked.connect(self.show_history)
        return [self.b_hist]

    # ---------------------------------------------------------------- listing
    def instance_entries(self, d):
        inst = self.ctx.selected()
        self._mgr, self._err = ModSetManager(d), ""
        self._key = inst.modset_key if inst else ""
        if inst:
            try:                                          # keeps the live folder in sync with this instance's version
                self._mgr.activate(inst.modset_key)
            except ModSetError as e:
                self._err = str(e)
        self._deps = self._mgr.dependencies()
        entries = list_mods(d)
        self._scan_async(d, inst)
        return entries

    def _scan_async(self, d, inst):
        """Read mod metadata on a worker thread (jars can be many); the Problems button appears when something is wrong."""
        self.b_loader.setVisible(bool(inst) and inst.loader == "Vanilla")
        if inst is None:
            return
        self._scan_token += 1
        token, mc, loader = self._scan_token, inst.mc_version, inst.loader

        def work(c):
            metas, bad = scan_folder(d / "mods")
            return analyze(metas, mc, loader, bad), self.ctx.mods_waiting(inst)

        def done(res, err):
            if token != self._scan_token or err or self.closed:
                return
            self._issues, n = res
            self.b_use.setText(f"Use {n} stored mod{'s' if n != 1 else ''}"); self.b_use.setVisible(n > 0)
            self.b_prob.setText(f"Problems ({len(self._issues)})")
            self.b_prob.setVisible(bool(self._issues))
        self.ctx.tasks.submit(work, done)

    def _is_dep(self, mod) -> bool:
        return norm(mod.path.name) in self._deps

    def row_state(self, mod) -> tuple:
        return (self._is_dep(mod),)

    def make_row(self, mod, inst, d):
        is_dep = self._is_dep(mod)
        return ItemRow("link" if is_dep else "mods", mod.name, f"{'Dependency  ·  ' if is_dep else ''}{human_size(mod.size)}  ·  {mod.path.name}", mod.enabled,
                       lambda on, m=mod: self._toggle(m, on), lambda pos, m=mod: self._row_menu(m, pos), "accent2" if is_dep else "accent")

    def extra_actions(self, mod):
        is_dep = self._is_dep(mod)
        return [("Mark as mod" if is_dep else "Mark as dependency", "mods" if is_dep else "link", lambda m=mod, v=not is_dep: self._mark(m, v))]

    def _mark(self, mod, is_dep: bool):
        if self._mgr:
            self._mgr.set_dependency(mod.path.name, is_dep)
            self.reload()

    def _toggle(self, mod, on: bool):
        try:
            mod.path = patiently(lambda: set_mod_enabled(mod.path, on)); mod.enabled = on
        except OSError as e:
            warn(self, "Mods", "Could not rename the file.", str(e))
            self.reload(force=True); return                     # show what is really on the disk
        self.summary.setFullText(self.summary_text(self._entries))
        inst = self.ctx.selected()
        if inst:
            self._shown = self._signature(inst, self._entries)
            self._scan_async(self.ctx.instance_dir(inst), inst)            # enabling/disabling changes which problems exist

    def summary_text(self, entries):
        if self._err:
            return self._err
        on = sum(1 for m in entries if m.enabled)
        deps = sum(1 for m in entries if self._is_dep(m))
        text = f"Set {self._key}  ·  {on} of {len(entries)} files enabled  ·  {deps} dependencies"
        inst = self.ctx.selected()
        if inst and inst.loader == "Vanilla" and entries:
            return "Vanilla does not load mods. Choose a loader for this profile, its mods come along."
        others = [s for s in (self._mgr.list_sets() if self._mgr else []) if not s.active and (s.mods or s.deps)]
        if others:
            text += "  ·  stored: " + ", ".join(f"{s.key} ({s.mods}+{s.deps})" for s in others[:4])
        return text

    # ---------------------------------------------------------------- removing
    def delete_entry(self, mod):
        inst = self.ctx.selected()
        mm = self.ctx.mod_manager(inst) if inst else None
        if mm is None:
            mod.path.unlink(missing_ok=True); return
        orphans = mm.uninstall(mod.path.name)
        if orphans and ask(self, "Unused dependencies", "These dependencies are no longer needed by any mod. Remove them too?", yes="Remove", no="Keep", info="\n".join(orphans)):
            mm.remove_orphans()

    # ---------------------------------------------------------------- updates / history / problems
    def check_updates(self):
        inst = self.ctx.selected()
        if not inst:
            return
        mm = self.ctx.mod_manager(inst)

        def found(ups, err):
            if err:
                warn(self, "Updates", err); return
            if not ups:
                self.notify("All mods are up to date", "", "success"); return
            dlg = UpdatesDialog(ups, self)
            if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected():
                return
            chosen = dlg.selected()

            def work(c):
                done = []
                for i, u in enumerate(chosen):
                    plan = mm.plan_update(u)
                    if not plan.can_install:
                        raise ProviderError(f"{u.title}: " + "; ".join(why for _, why, _ in plan.blocked))
                    done += mm.execute(plan, lambda pr, i=i, u=u: c.progress((i + pr.percent / 100) * 100 / len(chosen), f"Updating {u.title}…"), c.cancel)
                return done

            def applied(res, e):
                if e:
                    warn(self, "Update failed", e, "Mods updated before the failure stay updated; the failing one was not changed.")
                self.ctx.modsChanged.emit()
            run_with_progress(self, self.ctx, "Updating mods", work, applied)
        run_with_progress(self, self.ctx, "Checking for updates", lambda c: mm.check_updates(), found, cancellable=False)

    def use_stored(self):
        inst = self.ctx.selected()
        if inst:
            adopt_mods(self, self.ctx, inst)

    def choose_loader(self):
        from .instances import change_version
        inst = self.ctx.selected()
        if inst:
            change_version(self, self.ctx, inst)

    def show_history(self):
        inst = self.ctx.selected()
        if inst:
            HistoryDialog(ModRegistry(self.ctx.instance_dir(inst)).history(200), self).exec()

    def show_problems(self):
        if self._issues:
            ProblemsDialog(self._issues, self).exec()
