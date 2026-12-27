from __future__ import annotations
import datetime as dt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget, QLineEdit, QDialog
from .base import Page
from ..cloud.client import CloudError, normalize_url
from ..core.packs import human_size
from ..ui.busy import run_with_progress
from ..ui.cloud_dialogs import BackupCreateDialog, RestoreDialog
from ..ui.liquid import (ElidedLabel, LiquidGlassButton, LiquidGlassCheckbox, LiquidGlassInput, LiquidGlassPanel, LiquidGlassProgressBar, LiquidGlassSlider,
                         LiquidGlassToggle, LiquidScrollArea, ask, ask_text, label, panel_layout, tell, warn)
from ..ui.liquid.tokens import Radius, Type
from ..ui.widgets import clear_layout

KIND_TEXT = {"both_changed": "Changed on this device and in the cloud", "remote_deleted": "Removed in the cloud, changed here", "local_deleted": "Removed here, changed in the cloud"}


def diff_text(local, remote) -> str:
    local, remote = local or {}, remote or {}
    lines = [f"{k}:  {local.get(k, '—')}   →   cloud: {remote.get(k, '—')}" for k in sorted(set(local) | set(remote)) if local.get(k) != remote.get(k)]
    return "\n".join(lines[:12]) or "(identical content)"


class CloudSyncPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Cloud Sync", "Sync settings, instances and profiles, and keep backups in Suffer Cloud.")
        self.mgr, self.svc = ctx.cloud, ctx.cloud_service
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 6); self.lay.setSpacing(0)
        self.scroll = LiquidScrollArea(self.box); self.body.addWidget(self.scroll, 1)
        self.account_info: dict | None = None
        self.backups: list = []
        self.svc.changed.connect(self.rebuild)
        self.rebuild()

    def on_show(self):
        if self.mgr.configured and self.mgr.signed_in:
            self._load_remote()
        self.rebuild()

    # ------------------------------------------------------------ data
    def _load_remote(self):
        def work(c):
            return self.mgr.account(), self.mgr.list_backups()

        def done(res, err):
            if err:
                self.account_info = None; self.remote_error = err
            else:
                self.account_info, self.backups = res; self.remote_error = ""
            self.rebuild()
        self.remote_error = ""
        self.ctx.tasks.submit(work, done)

    remote_error = ""

    # ------------------------------------------------------------ layout
    def _panel(self, title: str) -> tuple[LiquidGlassPanel, QVBoxLayout]:
        p = LiquidGlassPanel(); v = panel_layout(p, margins=(24, 16, 22, 18), spacing=8)
        v.addWidget(label(title, Type.HEADING, True))
        self.lay.addWidget(p)
        return p, v

    def rebuild(self, *_):
        if self.closed:
            return
        clear_layout(self.lay)
        self._server_panel()
        if not self.mgr.configured:
            pass
        elif not self.mgr.signed_in:
            self._login_panel()
        else:
            self._account_panel(); self._sync_panel(); self._conflicts_panel(); self._backups_panel()
        self.lay.addStretch(1)
        self.scroll.fit()

    def _server_panel(self):
        p, v = self._panel("Server")
        v.addWidget(label("Suffer Cloud is a service you run yourself (see docs/CLOUD_DEPLOY.md). Nothing is sent anywhere until you enter its address and sign in. "
                          "The address must use https:// (http only for localhost).", 12, False, "text2", wrap=True))
        row = QHBoxLayout(); row.setSpacing(2)
        self.url = LiquidGlassInput(self.mgr.url(), "https://cloud.example.com"); self.url.setAccessibleName("Server address"); row.addWidget(self.url, 1)
        b = LiquidGlassButton("Save", "check", "primary"); b.clicked.connect(self._save_url); row.addWidget(b)
        t = LiquidGlassButton("Test", "network", "secondary"); t.clicked.connect(self._test); row.addWidget(t)
        v.addLayout(row)
        self.server_msg = label("" if self.mgr.configured else "Not configured – cloud features are off.", 12, True, "warning", wrap=True); v.addWidget(self.server_msg)

    def _save_url(self):
        try:
            url = normalize_url(self.url.text())
        except CloudError as e:
            self.server_msg.setText(str(e)); return
        self.ctx.settings.cloud_url = url
        self.ctx.apply_settings(); self.rebuild()

    def _test(self):
        try:
            url = normalize_url(self.url.text())
        except CloudError as e:
            self.server_msg.setText(str(e)); return
        from ..cloud.client import CloudClient
        self.server_msg.setText("Testing…")
        self.ctx.tasks.submit(lambda c: CloudClient(url).health(), lambda r, e: self.server_msg.setText(
            e or f"Connected · Suffer Cloud {r.get('version', '?')} · {'HTTPS' if r.get('https') else 'HTTP'} · registration {'open' if r.get('registration') else 'closed'}"))

    def _login_panel(self):
        p, v = self._panel("Account")
        v.addWidget(label("Sign in or create a cloud account. This is separate from your Microsoft account; the cloud never receives your Microsoft sign-in data.", 12, False, "text2", wrap=True))
        self.email = LiquidGlassInput(self.ctx.settings.cloud_email, "E-mail"); self.email.setAccessibleName("E-mail")
        self.pw = LiquidGlassInput("", "Password (at least 10 characters)"); self.pw.setEchoMode(QLineEdit.EchoMode.Password); self.pw.setAccessibleName("Password")
        self.pw.returnPressed.connect(lambda: self._auth(False))
        v.addWidget(self.email); v.addWidget(self.pw)
        row = QHBoxLayout(); row.setSpacing(2)
        a = LiquidGlassButton("Sign in", "login", "primary"); a.clicked.connect(lambda: self._auth(False)); b = LiquidGlassButton("Create account", "plus", "secondary"); b.clicked.connect(lambda: self._auth(True))
        row.addWidget(a); row.addWidget(b); row.addStretch(1); v.addLayout(row)
        self.auth_msg = label(self.mgr.state.last_error if self.mgr.state.last_error and not self.mgr.signed_in else "", 12, True, "error", wrap=True); v.addWidget(self.auth_msg)

    def _auth(self, register: bool):
        email, pw = self.email.text().strip(), self.pw.text()
        self.pw.clear(); self.auth_msg.setText("Please wait…")
        fn = self.mgr.register if register else self.mgr.login

        def done(res, err):
            if err:
                self.auth_msg.setText(err); return
            self.ctx.apply_settings(); self.svc.reschedule(); self.account_info = res; self._load_remote(); self.svc.sync_now()
        self.ctx.tasks.submit(lambda c: fn(email, pw), done)

    def _account_panel(self):
        p, v = self._panel("Account")
        a = self.account_info
        if self.remote_error:
            v.addWidget(label(self.remote_error, 12, True, "error", wrap=True))
        v.addWidget(label(self.ctx.settings.cloud_email or (a or {}).get("email", ""), 15, True))
        if a:
            bar = LiquidGlassProgressBar(); bar.set_value(100 * a["used_bytes"] / max(1, a["quota_bytes"])); v.addWidget(bar)
            v.addWidget(label(f"{human_size(a['used_bytes'])} of {human_size(a['quota_bytes'])} used  ·  {a['documents']} synced items  ·  {a['backups']} backups", 12, False, "text2"))
        row = QHBoxLayout(); row.setSpacing(2)
        o = LiquidGlassButton("Sign out", "logout", "secondary"); o.clicked.connect(self._logout); d = LiquidGlassButton("Delete account…", "trash", "destructive"); d.clicked.connect(self._delete_account)
        row.addWidget(o); row.addWidget(d); row.addStretch(1); v.addLayout(row)

    def _logout(self):
        self.mgr.logout(); self.account_info = None; self.ctx.apply_settings(); self.svc.reschedule(); self.rebuild()

    def _delete_account(self):
        pw, ok = ask_text(self, "Delete cloud account", "This permanently deletes your cloud account, synced data and backups.\nEnter your password to confirm.", ok="Delete account", password=True, danger=True)
        if not ok or not pw:
            return

        def done(res, err):
            if err:
                warn(self, "Delete account", err); return
            self.ctx.apply_settings(); self.svc.reschedule(); self.account_info = None; self.rebuild()
        self.ctx.tasks.submit(lambda c: self.mgr.delete_account(pw), done)

    def _sync_panel(self):
        p, v = self._panel("Synchronisation")
        r, st = self.svc.last, self.mgr.state
        pending = self.mgr.pending()
        last = dt.datetime.fromtimestamp(st.last_sync).strftime("%Y-%m-%d %H:%M") if st.last_sync else "never"
        txt = f"Last successful sync: {last}  ·  {pending} change(s) waiting  ·  {len(st.conflicts)} conflict(s)"
        v.addWidget(label(txt, 13, True))
        if self.svc.busy:
            v.addWidget(label("Syncing…", 13, True, "text2"))
        if r is not None:
            if r.offline:
                v.addWidget(label("The cloud server is not reachable. Your changes are kept and will be sent when it is back.", 12, True, "warning", wrap=True))
            for e in r.errors:
                v.addWidget(label(e, 12, True, "error", wrap=True))
            for n in r.notices[:6]:
                v.addWidget(label("•  " + n, 12, False, "text2", wrap=True))
        row = QHBoxLayout(); row.setSpacing(2)
        b = LiquidGlassButton("Sync now", "refresh", "primary"); b.setLoading(self.svc.busy); b.clicked.connect(self.svc.sync_now); row.addWidget(b); row.addStretch(1); v.addLayout(row)
        s = self.ctx.settings
        for text, attr in (("Launcher settings", "cloud_sync_settings"), ("Instances (names, versions, memory – not files)", "cloud_sync_instances"), ("Profiles (names only – no sign-in data)", "cloud_sync_profiles")):
            c = LiquidGlassCheckbox(text, getattr(s, attr)); c.toggled.connect(lambda on, a=attr: self._set(a, on)); v.addWidget(c)
        row = QHBoxLayout(); row.setSpacing(12); row.addWidget(label("Automatic sync", 14, True)); t = LiquidGlassToggle(s.cloud_auto_sync, "Automatic sync"); t.toggled.connect(self._auto); row.addWidget(t)
        sl = LiquidGlassSlider(5, 60, s.cloud_sync_minutes, 5, "Minutes between syncs"); sl.valueChanged.connect(self._minutes); row.addWidget(sl, 1); self.min_lbl = label(f"every {s.cloud_sync_minutes} min", 12, True, "text2"); row.addWidget(self.min_lbl); v.addLayout(row)

    def _set(self, attr, on):
        setattr(self.ctx.settings, attr, on); self.ctx.apply_settings()

    def _auto(self, on):
        self.ctx.settings.cloud_auto_sync = on; self.ctx.apply_settings(); self.svc.reschedule()

    def _minutes(self, v):
        self.ctx.settings.cloud_sync_minutes = v; self.min_lbl.setText(f"every {v} min"); self.ctx.apply_settings(); self.svc.reschedule()

    def _conflicts_panel(self):
        conflicts = self.mgr.conflicts()
        if not conflicts:
            return
        p, v = self._panel(f"Conflicts ({len(conflicts)})")
        v.addWidget(label("Nothing was overwritten. Choose which version to keep for each item.", 12, False, "text2", wrap=True))
        for c in conflicts:
            row = LiquidGlassPanel("nested", Radius.ROW); rv = panel_layout(row, margins=(18, 12, 14, 12), spacing=6)
            rv.addWidget(label(f"{c['title']}  –  {KIND_TEXT.get(c['kind'], c['kind'])}", 14, True))
            rv.addWidget(label(diff_text(c.get("local"), c.get("remote")), 12, False, "text2", wrap=True))
            br = QHBoxLayout(); br.setSpacing(2)
            k = LiquidGlassButton("Keep this device", None, "primary", "sm"); k.clicked.connect(lambda _=False, key=c["key"]: self._resolve(key, "local"))
            u = LiquidGlassButton("Remove here" if c["remote_deleted"] else "Use cloud version", None, "secondary", "sm"); u.clicked.connect(lambda _=False, key=c["key"], rd=c["remote_deleted"]: self._resolve(key, "remote", rd))
            br.addWidget(k); br.addWidget(u); br.addStretch(1); rv.addLayout(br); v.addWidget(row)

    def _resolve(self, key: str, choice: str, removal: bool = False):
        if removal and not ask(self, "Remove locally", "Remove this item from this launcher to match the cloud?", yes="Remove", danger=True, info="Files stay on disk."):
            return

        def done(res, err):
            if err:
                warn(self, "Conflict", err)
            self.ctx.apply_settings(); self.ctx.instancesChanged.emit(); self.ctx.accountsChanged.emit(); self.rebuild()
        self.ctx.tasks.submit(lambda c: self.mgr.resolve(key, choice), done)

    def _backups_panel(self):
        p, v = self._panel("Cloud backups")
        row = QHBoxLayout(); b = LiquidGlassButton("Back up…", "backup", "primary"); b.clicked.connect(self._backup); row.addWidget(b); row.addStretch(1); v.addLayout(row)
        if not self.backups:
            v.addWidget(label("No cloud backups yet.", 13, False, "text2"))
        for bk in self.backups:
            r = LiquidGlassPanel("nested", Radius.ROW); rl = panel_layout(r, vertical=False, margins=(16, 8, 10, 8), spacing=8)
            col = QVBoxLayout(); col.setSpacing(0)
            col.addWidget(ElidedLabel(bk["name"], 14, True)); col.addWidget(ElidedLabel(f"{dt.datetime.fromtimestamp(bk['created']).strftime('%Y-%m-%d %H:%M')}  ·  {bk['kind']}  ·  {human_size(bk['size'])}  ·  {bk['meta'].get('instance_name', '')}", 11, False, "text2"))
            rl.addLayout(col, 1)
            a = LiquidGlassButton("Restore", "history", "primary", "sm"); a.clicked.connect(lambda _=False, x=bk: self._restore(x)); rl.addWidget(a)
            d = LiquidGlassButton("Delete", "trash", "destructive", "sm"); d.clicked.connect(lambda _=False, x=bk: self._delete(x)); rl.addWidget(d)
            v.addWidget(r)

    def _backup(self):
        dlg = BackupCreateDialog(self.ctx, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        inst, kind, worlds, name = dlg.values()
        d = self.ctx.instance_dir(inst)
        run_with_progress(self, self.ctx, "Backing up to the cloud", lambda c: self.mgr.create_backup(inst, d, kind, worlds, name, progress=lambda p, t: c.progress(p, t), cancel=c.cancel),
                          lambda r, e: (warn(self, "Backup failed", e) if e and e != "Cancelled" else None if e else self.notify("Backup uploaded", "", "success"), self._load_remote()))

    def _restore(self, bk: dict):
        dlg = RestoreDialog(self.ctx, bk, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        inst = self.ctx.store.get(dlg.instance_id())
        if inst is None or (self.ctx.launcher.busy and self.ctx.launcher.running_id == inst.id):
            warn(self, "Restore", "Choose an instance that is not running."); return
        d = self.ctx.instance_dir(inst)

        def done(res, err):
            if err and err != "Cancelled":
                warn(self, "Restore failed", err)
            elif not err:
                tell(self, "Restore", "The backup was restored.", "success", f"Replaced files were kept in:\n{res}")
            self.ctx.modsChanged.emit()
        run_with_progress(self, self.ctx, "Restoring from the cloud", lambda c: self.mgr.restore_backup(bk, d, lambda p, f: c.progress(p, f), c.cancel), done)

    def _delete(self, bk: dict):
        if not ask(self, "Delete cloud backup", f"Delete “{bk['name']}” from the cloud?", yes="Delete", danger=True, info="This cannot be undone."):
            return
        self.ctx.tasks.submit(lambda c: self.mgr.delete_backup(bk["id"]), lambda r, e: (warn(self, "Delete", e) if e else None, self._load_remote()))
