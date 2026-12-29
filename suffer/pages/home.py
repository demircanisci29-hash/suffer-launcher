from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from ..app_context import PAGE_ACCOUNTS, PAGE_DOWNLOADS, PAGE_INSTANCES, PAGE_STORE
from ..core import ingame
from ..core.packs import human_size, list_mods, list_resourcepacks
from ..minecraft.progress import fmt_eta, fmt_speed
from ..ui.anim import later
from ..ui.liquid import (ElidedLabel, LaunchButton, LiquidGlassButton, LiquidGlassCard, LiquidGlassIconButton, LiquidGlassMessageBox, LiquidGlassPanel,
                         LiquidGlassProgressBar, LiquidScrollArea, label, panel_layout, set_tooltip)
from ..ui.liquid.tokens import Type
from ..ui.logview import LogDialog
from ..ui.shell import LAUNCH_BUTTON, account_line
from ..ui.widgets import Avatar, CardGrid, Chip, IconTile, InstanceCombo, InstanceIcon, ask_new_instance, memory_text

RECENT = 4
SIDE_W = 282


class Stat(QWidget):
    def __init__(self, icon: str, caption: str):
        super().__init__()
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
        h.addWidget(IconTile(icon, 36))
        col = QVBoxLayout(); col.setSpacing(0)
        self.value = label("0", 17, True); col.addWidget(self.value); col.addWidget(label(caption, Type.MICRO, False, "text2"))
        h.addLayout(col, 1)

    def set(self, v) -> None:
        self.value.setText(str(v))


class RecentCard(LiquidGlassCard):
    """Click selects the instance, the small button starts it."""

    def __init__(self, ctx, inst, selected: bool):
        super().__init__(selected=selected)
        self.setFixedHeight(82)
        self.setAccessibleName(f"{inst.name}, {inst.meta}")
        h = panel_layout(self, vertical=False, margins=(13, 6, 8, 6), spacing=11)
        icon = InstanceIcon(40); icon.set_instance(ctx, inst); h.addWidget(icon)
        col = QVBoxLayout(); col.setSpacing(1); col.addStretch(1)
        col.addWidget(ElidedLabel(inst.name, Type.LABEL, True)); col.addWidget(ElidedLabel(f"{inst.meta}  ·  {inst.last_played_text()}", Type.MICRO, False, "text2")); col.addStretch(1)
        h.addLayout(col, 1)
        go = LiquidGlassIconButton("play", f"Launch {inst.name}", "secondary", "sm"); go.setEnabled(not ctx.launcher.busy)
        go.clicked.connect(lambda: (ctx.select(inst.id), ctx.launch_selected())); h.addWidget(go)
        self.clicked.connect(lambda: ctx.select(inst.id))


class HomePage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Welcome back", "Pick up where you left off.")
        page = QWidget(); page.setObjectName("scrollContent")
        pv = QVBoxLayout(page); pv.setContentsMargins(0, 0, 2, 0); pv.setSpacing(4)
        row = QHBoxLayout(); row.setSpacing(4); pv.addLayout(row, 1)
        row.addWidget(self._hero(), 1)
        row.addLayout(self._side())
        self.recent_box = QWidget(); rv = QVBoxLayout(self.recent_box); rv.setContentsMargins(0, 2, 0, 0); rv.setSpacing(0)
        head = QHBoxLayout(); head.setContentsMargins(12, 0, 3, 0)
        self.recent_title = label("Recent instances", Type.SUBHEAD, True, shadow=True); head.addWidget(self.recent_title); head.addStretch(1)
        more = LiquidGlassButton("All instances", "instances", "ghost", "sm"); more.clicked.connect(lambda: ctx.navigate.emit(PAGE_INSTANCES)); head.addWidget(more)
        rv.addLayout(head)
        self.recent = CardGrid(196, 2, max_cols=RECENT); rv.addWidget(self.recent)
        pv.addWidget(self.recent_box)
        self.scroll = LiquidScrollArea(page); self.body.addWidget(self.scroll, 1)

        ctx.instancesChanged.connect(self.refresh)
        ctx.selectedChanged.connect(self.refresh)
        ctx.accountsChanged.connect(self.refresh)
        ctx.launchProgress.connect(self._on_progress)
        ctx.launchDone.connect(self._on_done)
        ctx.launcher.phaseChanged.connect(self._on_phase)      # bound method of a QWidget -> runs in the GUI thread
        ctx.gameCrashed.connect(self._on_crash)
        ctx.download_service.changed.connect(self._refresh_downloads)
        self._log_dlg = None
        self.refresh()

    # ---------------------------------------------------------------- layout
    def _hero(self) -> LiquidGlassPanel:
        ctx = self.ctx
        self.hero = LiquidGlassPanel()
        self.hero.setMinimumHeight(330)
        hv = panel_layout(self.hero, margins=(24, 22, 18, 14), spacing=0)
        self.content = QWidget(); cv = QVBoxLayout(self.content); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(12)
        top = QHBoxLayout(); top.setSpacing(20)
        self.icon = InstanceIcon(92); top.addWidget(self.icon)
        col = QVBoxLayout(); col.setSpacing(5)
        col.addWidget(label("SELECTED INSTANCE", Type.MICRO, True, "accent"))
        self.name = ElidedLabel("", Type.DISPLAY, True); col.addWidget(self.name)
        chips = QHBoxLayout(); chips.setSpacing(6)
        self.c_version, self.c_loader, self.c_played = Chip("", "text"), Chip("", "accent2"), Chip("", "text2", "clock")
        for c in (self.c_version, self.c_loader, self.c_played):
            chips.addWidget(c)
        chips.addStretch(1); col.addLayout(chips)
        top.addLayout(col, 1); cv.addLayout(top)
        self.combo = InstanceCombo(ctx); self.combo.setToolTip("Switch to another instance"); self.combo.setMaximumWidth(430)
        self.c_menu = Chip("")                               # which menu Minecraft opens with
        choice = QHBoxLayout(); choice.setSpacing(8); choice.addWidget(self.combo, 1); choice.addWidget(self.c_menu); choice.addStretch(0); cv.addLayout(choice)
        stats = QHBoxLayout(); stats.setSpacing(14)
        self.s_mods, self.s_packs, self.s_ram = Stat("mods", "active mods"), Stat("packs", "active resource packs"), Stat("memory", "memory")
        for s in (self.s_mods, self.s_packs, self.s_ram):
            stats.addWidget(s)
        stats.addStretch(1); cv.addLayout(stats)
        cv.addStretch(1)
        self.status = label("", Type.LABEL, True, "text2", wrap=True); self.status.hide()
        self.progress = LiquidGlassProgressBar(); self.progress.hide()
        cv.addWidget(self.status); cv.addWidget(self.progress)
        btns = QHBoxLayout(); btns.setSpacing(4); btns.setContentsMargins(-14, 0, 0, 0)          # the halo of the big button may stand out
        self.play = LaunchButton("Launch"); self.play.setMinimumWidth(214); self.play.clicked.connect(self._play_clicked)
        self.folder = LiquidGlassButton("Folder", "folder", "secondary", "lg"); self.folder.clicked.connect(self._open_instance_folder)
        self.logs_btn = LiquidGlassButton("Logs", "logs", "secondary", "lg"); self.logs_btn.clicked.connect(self._show_logs)
        btns.addWidget(self.play); btns.addWidget(self.folder); btns.addWidget(self.logs_btn); btns.addStretch(1)
        cv.addLayout(btns)
        hv.addWidget(self.content)

        self.empty = QWidget(); ev = QVBoxLayout(self.empty); ev.setAlignment(Qt.AlignmentFlag.AlignCenter); ev.setSpacing(8)
        ev.addWidget(IconTile("instances", 84), 0, Qt.AlignmentFlag.AlignHCenter); ev.addSpacing(4)
        ev.addWidget(label("No instances yet", 22, True), 0, Qt.AlignmentFlag.AlignHCenter)
        ev.addWidget(label("Create your first instance to start playing.", Type.BODY, False, "text2"), 0, Qt.AlignmentFlag.AlignHCenter)
        make = LiquidGlassButton("Create instance", "plus", "primary", "lg"); make.clicked.connect(lambda: ask_new_instance(self, ctx))
        ev.addSpacing(8); ev.addWidget(make, 0, Qt.AlignmentFlag.AlignHCenter)
        hv.addWidget(self.empty)
        return self.hero

    def _side(self) -> QVBoxLayout:
        ctx = self.ctx
        side = QVBoxLayout(); side.setSpacing(2)
        self.account = LiquidGlassCard(); self.account.setFixedWidth(SIDE_W); self.account.setFixedHeight(88)
        h = panel_layout(self.account, vertical=False, margins=(16, 8, 12, 8), spacing=12)
        self.avatar = Avatar(42); h.addWidget(self.avatar)
        col = QVBoxLayout(); col.setSpacing(1); col.addStretch(1)
        self.acc_name = ElidedLabel("", 15, True); self.acc_status = ElidedLabel("", Type.CAPTION, False, "text2")
        col.addWidget(self.acc_name); col.addWidget(self.acc_status); col.addStretch(1); h.addLayout(col, 1)
        self.account.clicked.connect(lambda: ctx.navigate.emit(PAGE_ACCOUNTS))
        side.addWidget(self.account)

        self.dl = LiquidGlassCard(); self.dl.setFixedWidth(SIDE_W); self.dl.setAccessibleName("Downloads")
        dv = panel_layout(self.dl, margins=(16, 13, 16, 12), spacing=5)
        dh = QHBoxLayout(); dh.setSpacing(12); dh.addWidget(IconTile("download", 42, "accent2"))
        dc = QVBoxLayout(); dc.setSpacing(1)
        self.dl_title = ElidedLabel("", 15, True); self.dl_text = ElidedLabel("", Type.CAPTION, False, "text2")
        dc.addWidget(self.dl_title); dc.addWidget(self.dl_text); dh.addLayout(dc, 1); dv.addLayout(dh)
        self.dl_bar = LiquidGlassProgressBar(height=6); self.dl_bar.hide(); dv.addWidget(self.dl_bar)
        self.dl.clicked.connect(lambda: ctx.navigate.emit(PAGE_DOWNLOADS))
        side.addWidget(self.dl)

        quick = LiquidGlassPanel("card", 18); quick.setFixedWidth(SIDE_W)
        qv = panel_layout(quick, margins=(12, 13, 12, 10), spacing=4)
        t = label("Quick actions", 15, True); t.setContentsMargins(4, 0, 0, 2); qv.addWidget(t)
        grid = QGridLayout(); grid.setSpacing(0); qv.addLayout(grid)
        for i, (text, icon, fn) in enumerate((("New", "plus", self._new), ("Mod Store", "store", lambda: ctx.navigate.emit(PAGE_STORE)), ("Instances", "instances", lambda: ctx.navigate.emit(PAGE_INSTANCES)),
                                              ("Game folder", "folder", self._open_root))):
            b = LiquidGlassButton(text, icon, "secondary"); b.clicked.connect(fn); grid.addWidget(b, i // 2, i % 2)
        grid.setColumnStretch(0, 1); grid.setColumnStretch(1, 1)
        side.addWidget(quick)
        side.addStretch(1)
        return side

    # ---------------------------------------------------------------- logic
    def on_show(self):
        self.refresh()

    def refresh(self, *_):
        inst = self.ctx.selected()
        has = inst is not None
        self.content.setVisible(has); self.empty.setVisible(not has)
        self.title_lbl.setText("Welcome back" if has else "Welcome")
        self.sub_lbl.setText("Pick up where you left off." if has else "Create an instance to get started.")
        if has:
            self.icon.set_instance(self.ctx, inst)
            self.name.setFullText(inst.name)
            self.c_version.set(f"Minecraft {inst.mc_version}"); self.c_loader.set(inst.loader); self.c_played.set(inst.last_played_text())
            menu = ingame.menu_for(inst.mc_version, inst.loader)
            self.c_menu.set(("Black hole menu" if menu else "Original menu") if self.ctx.settings.ingame_menu else "", "accent" if menu else "text2")
            set_tooltip(self.c_menu, "Minecraft opens with the black hole menu." if menu else f"Minecraft opens with its own menu here. The black hole menu needs {ingame.needs()}.")
            d = self.ctx.instance_dir(inst)
            self.s_mods.set(sum(1 for m in list_mods(d) if m.enabled))
            self.s_packs.set(sum(1 for p in list_resourcepacks(d) if p.enabled))
            self.s_ram.set(memory_text(inst.ram_mb or self.ctx.settings.ram_mb))
        acc = self.ctx.account_store.active()
        text, role = account_line(acc)
        self.avatar.set_skin(acc.skin_file if acc else "")
        self.acc_name.setFullText(acc.username if acc else "No account")
        self.acc_status.setFullText({"Offline": "Playing offline", "Microsoft": "Signed in with Microsoft"}.get(text, text) if acc else "Add one to start playing"); self.acc_status.setRole(role)
        self.account.setAccessibleName(f"Account: {self.acc_name.fullText()}, {self.acc_status.fullText()}")
        name, icon, stops = LAUNCH_BUTTON.get(self.ctx.launcher.phase, LAUNCH_BUTTON["idle"])
        self.play.setText(name); self.play.setIconName(icon); self.play.setDanger(stops); self.play.setEnabled(has)
        self._refresh_recent()
        self._refresh_downloads()

    def _refresh_recent(self):
        items = sorted(self.ctx.store.items, key=lambda i: i.last_played or "", reverse=True)[:RECENT]
        self.recent_box.setVisible(bool(items))
        n = len(self.ctx.store.items)
        self.recent_title.setText(f"Recent instances  ·  {n} in total" if n > RECENT else "Recent instances")
        key = [(i.id, i.name, i.meta, i.last_played_text(), i.custom_icon, i.id == self.ctx.selected_id) for i in items] + [self.ctx.launcher.busy]
        if key != getattr(self, "_recent_key", None):          # rebuilt only if something on the cards changed
            self._recent_key = key
            self.recent.set_items([RecentCard(self.ctx, i, i.id == self.ctx.selected_id) for i in items])

    def _refresh_downloads(self, *_):
        jobs = [j for j in self.ctx.downloads.jobs() if j.active]
        self.dl_bar.setVisible(bool(jobs))
        if jobs:
            j = jobs[0]
            self.dl_title.setFullText(j.title if len(jobs) == 1 else f"{len(jobs)} downloads")
            speed, eta = self.ctx.downloads.total_speed(), j.eta_s
            self.dl_text.setFullText("  ·  ".join(x for x in (fmt_speed(speed) if speed > 0 else {"paused": "Paused", "queued": "Waiting"}.get(j.status, "Starting…"), f"{fmt_eta(eta)} left" if eta is not None and len(jobs) == 1 else "") if x))
            total = sum(x.bytes_total for x in jobs)
            self.dl_bar.set_value(100 * sum(x.bytes_done for x in jobs) / total if total else -1)
        else:
            last = next(iter(self.ctx.downloads.history(1)), None)
            self.dl_title.setFullText("No active downloads")
            self.dl_text.setFullText(f"Last: {last['title']}" + (f"  ·  {human_size(last['bytes'])}" if last.get("bytes") else "") if last else "Nothing downloaded yet")

    def _play_clicked(self):
        self.ctx.toggle_launch()

    def _show_logs(self):
        if self._log_dlg is None:
            self._log_dlg = LogDialog(self.ctx, self)
            self._log_dlg.finished.connect(self._log_closed)
        self._log_dlg.show(); self._log_dlg.raise_()

    def _log_closed(self, *_):
        dlg, self._log_dlg = self._log_dlg, None
        if dlg is not None:
            dlg.deleteLater()

    def _on_crash(self, iid: str, text: str, report: str):
        box = LiquidGlassMessageBox(self, "Minecraft crashed", "Minecraft stopped unexpectedly.", "warning", text, details="\n".join(list(self.ctx.logs)[-80:]))
        if report:
            box.add_choice("report", "Open crash report", "secondary", icon_name="external")
        box.add_choice("close", "Close", "primary", default=True)
        if box.run() == "report":
            QDesktopServices.openUrl(QUrl.fromLocalFile(report))

    def _on_phase(self, _phase: str):
        self.refresh()

    def _on_progress(self, iid: str, pct: int, text: str):
        # called ~10x/s while downloading: update two widgets only (no file-system scans here!)
        self.status.show(); self.progress.show()
        self.status.setText(text); self.progress.set_value(pct)

    def _on_done(self, iid: str, ok: bool, msg: str):
        self.status.show(); self.progress.show()
        self.status.setText("Game closed." if ok else (msg or "The game closed unexpectedly."))
        self.progress.set_value(100 if ok else 0)
        later(2200 if ok else 9000, self, self._hide_progress)
        self.refresh()
        if not ok and msg and msg != "Cancelled":
            self._show_launch_error(msg)

    def _show_launch_error(self, msg: str):
        from ..paths import LOG_DIR
        box = LiquidGlassMessageBox(self, "Could not start Minecraft", "Minecraft could not be started.", "error", msg,
                                    details="\n".join(list(self.ctx.logs)[-60:]) + f"\n\nLauncher log: {LOG_DIR / 'launcher.log'}")
        box.add_choice("close", "Close", "primary", default=True)
        box.run()

    def _hide_progress(self):
        if not self.ctx.launcher.busy:
            self.status.hide(); self.progress.hide()

    def _new(self):
        ask_new_instance(self, self.ctx)

    def _open_instance_folder(self):
        inst = self.ctx.selected()
        if inst:
            d = self.ctx.instance_dir(inst); d.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _open_root(self):
        d = Path(self.ctx.settings.game_dir); d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))
