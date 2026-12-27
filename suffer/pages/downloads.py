from __future__ import annotations
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from .listpage import EmptyState
from ..core.packs import human_size
from ..minecraft.progress import fmt_eta, fmt_speed
from ..ui.download_dialogs import InstallVersionDialog
from ..ui.liquid import ElidedLabel, LiquidGlassButton, LiquidGlassPanel, LiquidGlassProgressBar, LiquidScrollArea, label, panel_layout
from ..ui.liquid.tokens import Type
from ..ui.widgets import Chip, IconTile, clear_layout

STATUS_TEXT = {"queued": "Waiting", "running": "Downloading", "paused": "Paused", "done": "Finished", "failed": "Failed", "cancelled": "Cancelled"}
STATUS_ROLE = {"queued": "text2", "running": "accent2", "paused": "warning", "done": "success", "failed": "error", "cancelled": "text2"}
STATUS_ICON = {"queued": "clock", "running": "download", "paused": "pause", "done": "success", "failed": "error", "cancelled": "close"}


class JobCard(LiquidGlassPanel):
    def __init__(self, center, info):
        super().__init__("card", 18)
        self.center, self.jid = center, info.id
        v = panel_layout(self, margins=(18, 12, 12, 14), spacing=4)
        top = QHBoxLayout(); top.setSpacing(12)
        self.icon = IconTile("download", 36, "accent2"); top.addWidget(self.icon)
        self.title = ElidedLabel(info.title, 15, True); top.addWidget(self.title, 1)
        self.chip = Chip("", "text2"); top.addWidget(self.chip)
        btns = QHBoxLayout(); btns.setSpacing(0); top.addLayout(btns)
        self.b_pause = LiquidGlassButton("Pause", "pause", "secondary", "sm"); self.b_pause.clicked.connect(self._pause_resume)
        self.b_cancel = LiquidGlassButton("Cancel", "close", "destructive", "sm"); self.b_cancel.clicked.connect(lambda: center.cancel(self.jid))
        self.b_retry = LiquidGlassButton("Retry", "refresh", "primary", "sm"); self.b_retry.clicked.connect(lambda: center.retry(self.jid))
        self.b_remove = LiquidGlassButton("Remove", "close", "secondary", "sm"); self.b_remove.clicked.connect(lambda: center.remove(self.jid))
        for b in (self.b_pause, self.b_cancel, self.b_retry, self.b_remove):
            btns.addWidget(b)
        v.addLayout(top)
        self.bar = LiquidGlassProgressBar(height=8); v.addWidget(self.bar)
        self.detail = label("", Type.CAPTION, False, "text2", wrap=True); self.detail.setContentsMargins(4, 0, 0, 0); v.addWidget(self.detail)
        self.status = ""
        self.update_info(info)

    def _pause_resume(self):
        (self.center.resume if self.status == "paused" else self.center.pause)(self.jid)

    def update_info(self, i):
        if i.status != self.status:
            self.icon.set_icon(STATUS_ICON.get(i.status, "download"), STATUS_ROLE.get(i.status, "text2"))
            self.chip.set(STATUS_TEXT.get(i.status, i.status), STATUS_ROLE.get(i.status, "text2"))
        self.status = i.status
        self.title.setFullText(i.title)
        self.b_pause.setText("Resume" if i.status == "paused" else "Pause"); self.b_pause.setIconName("play" if i.status == "paused" else "pause")
        self.b_pause.setVisible(i.status in ("running", "paused", "queued"))
        self.b_cancel.setVisible(i.active)
        self.b_retry.setVisible(i.status in ("failed", "cancelled") and not i.tracked)
        self.b_remove.setVisible(not i.active)
        self.bar.setVisible(i.status != "cancelled")
        if i.status == "running" and i.bytes_total == 0:
            self.bar.set_value(-1)
        else:
            self.bar.set_value(100 if i.status == "done" else i.percent)
        parts = []
        if i.bytes_total:
            parts.append(f"{human_size(i.bytes_done)} / {human_size(i.bytes_total)}")
        if i.status == "running" and i.speed_bps > 0:
            parts.append(fmt_speed(i.speed_bps))
        if i.status == "running" and i.eta_s is not None:
            parts.append(f"{fmt_eta(i.eta_s)} left")
        if i.files_total:
            parts.append(f"{i.files_done}/{i.files_total} files")
        text = "  ·  ".join(parts)
        if i.status == "running" and (i.message or i.current):
            text += ("\n" if text else "") + (i.message if i.message and not i.current else i.current)
        if i.status == "paused":
            text += "\n" + ("Paused – resumes where it stopped." if i.resumable else "Paused – this server cannot resume mid-file, so the current file restarts.")
        if i.status == "failed":
            text = i.error or "Failed."
            if i.tracked:
                text += "\nStart the action again (launch / install) to retry."
        self.detail.setText(text)
        self.detail.setRole("error" if i.status == "failed" else "text2")


class HistoryRow(QWidget):
    def __init__(self, h: dict):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(2, 4, 2, 4); lay.setSpacing(12)
        st = h["status"]
        lay.addWidget(IconTile(STATUS_ICON.get(st, "info"), 30, STATUS_ROLE.get(st, "text2")))
        col = QVBoxLayout(); col.setSpacing(0)
        col.addWidget(ElidedLabel(h["title"], Type.LABEL, True))
        size = f"  ·  {human_size(h['bytes'])}" if h.get("bytes") else ""
        err = f"  ·  {h['error']}" if h.get("error") else ""
        col.addWidget(ElidedLabel(f"{STATUS_TEXT.get(st, st)}{size}{err}", Type.CAPTION, False, "error" if st == "failed" else "text2"))
        lay.addLayout(col, 1)
        lay.addWidget(label(h["finished"], Type.CAPTION, False, "text2"))


class DownloadsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Downloads", "Everything the launcher downloads: queue, speed, history.")
        self.center = ctx.downloads
        b_ver = LiquidGlassButton("Download version", "download", "primary"); b_ver.clicked.connect(lambda: InstallVersionDialog(ctx, self).exec())
        b_clear = LiquidGlassButton("Clear finished", "check", "secondary"); b_clear.clicked.connect(self.center.clear_finished)
        self.head_right.addWidget(b_clear); self.head_right.addWidget(b_ver)
        self.summary = label("", Type.CAPTION, True, shadow=True); self.summary.setContentsMargins(12, 0, 0, 0); self.body.addWidget(self.summary)
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 6); self.lay.setSpacing(0)
        self.empty = EmptyState("download", "No downloads right now", "Game files, Java runtimes and mods appear here while they download.")
        self.lay.addWidget(self.empty)
        self.cards: dict[int, JobCard] = {}
        self.history_panel = LiquidGlassPanel("card", 18)
        hv = panel_layout(self.history_panel, margins=(18, 12, 14, 12), spacing=2)
        hh = QHBoxLayout(); hh.addWidget(label("History", Type.SUBHEAD, True)); hh.addStretch(1)
        bh = LiquidGlassButton("Clear history", "trash", "ghost", "sm"); bh.clicked.connect(self.center.clear_history); hh.addWidget(bh); hv.addLayout(hh)
        self.history_box = QVBoxLayout(); self.history_box.setSpacing(0); hv.addLayout(self.history_box)
        self.lay.addWidget(self.history_panel); self.lay.addStretch(1)
        self.scroll = LiquidScrollArea(self.box); self.body.addWidget(self.scroll, 1)
        ctx.download_service.changed.connect(self.refresh)
        self._hist_key = None
        self.refresh()

    def on_show(self):
        self._hist_key = None
        self.refresh()

    def refresh(self):
        infos = self.center.jobs()
        ids = {i.id for i in infos}
        for jid in [j for j in self.cards if j not in ids]:
            c = self.cards.pop(jid); c.hide(); c.deleteLater()
        for pos, i in enumerate(infos):
            card = self.cards.get(i.id)
            if card is None:
                card = self.cards[i.id] = JobCard(self.center, i)
                self.lay.insertWidget(pos, card)
            else:
                card.update_info(i)
        self.empty.setVisible(not infos)
        active = [i for i in infos if i.active]
        lim = self.ctx.settings.download_limit_kbps
        self.summary.setText(f"{len(active)} active  ·  {fmt_speed(self.center.total_speed())}  ·  limit: "
                             f"{'none' if lim <= 0 else (f'{lim / 1024:.1f} MB/s' if lim >= 1024 else f'{lim} KB/s')}  ·  up to {self.center.max_jobs} queued jobs at once")
        self._refresh_history(len([i for i in infos if not i.active]))

    def _refresh_history(self, finished_count: int):
        latest = self.center.history(1)
        key = (finished_count, len(latest) and latest[0].get("finished"))
        if key == self._hist_key:
            return
        self._hist_key = key
        clear_layout(self.history_box)
        items = self.center.history(40)
        self.history_panel.setVisible(bool(items))
        for h in items:
            self.history_box.addWidget(HistoryRow(h))
        self.scroll.fit()
