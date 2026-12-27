from __future__ import annotations
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget
from .base import Page
from ..accounts.microsoft import AuthError
from ..ui.account_dialogs import OfflineAccountDialog, ClientIdDialog, MicrosoftLoginDialog
from ..ui.liquid import ElidedLabel, LiquidGlassButton, LiquidGlassCard, LiquidGlassIconButton, LiquidGlassMenu, LiquidScrollArea, ask, label, panel_layout, warn
from ..ui.liquid.tokens import Type
from ..ui.widgets import Avatar, clear_layout


class AccountCard(LiquidGlassCard):
    def __init__(self, ctx, acc, active: bool, page):
        super().__init__("row", 18, clickable=False, selected=active)
        self.ctx, self.acc, self.page = ctx, acc, page
        self.setFixedHeight(94)
        h = panel_layout(self, vertical=False, margins=(18, 6, 12, 6), spacing=16)
        head = Avatar(50); head.set_skin(acc.skin_file); h.addWidget(head)
        col = QVBoxLayout(); col.setSpacing(2); col.addStretch(1)
        if acc.is_offline:
            status, role = "Offline  ·  not verified by Microsoft/Mojang", "warning"
        else:
            status, role = ("Microsoft  ·  sign in again", "warning") if acc.needs_login else ("Microsoft  ·  signed in", "success")
        col.addWidget(ElidedLabel(acc.username, 17, True)); col.addWidget(ElidedLabel(status, Type.CAPTION, True, role)); col.addStretch(1)
        h.addLayout(col, 1)
        btns = QHBoxLayout(); btns.setSpacing(0); h.addLayout(btns)
        if acc.needs_login:
            b = LiquidGlassButton("Sign in", "login", "primary"); b.clicked.connect(page.add_microsoft); btns.addWidget(b)
        use = LiquidGlassButton("Active" if active else "Use", "check" if active else None, "secondary" if active or acc.needs_login else "primary")
        use.setEnabled(not active)
        use.clicked.connect(lambda: ctx.set_active_account(acc.id))
        btns.addWidget(use)
        self.more = LiquidGlassIconButton("more", "More"); self.more.clicked.connect(self._menu); btns.addWidget(self.more)

    def _menu(self):
        m = LiquidGlassMenu(self)
        if not self.acc.is_offline:
            m.add("Sign in again", "login", self.page.add_microsoft)
        m.add("Remove…", "trash", self._remove, danger=True)
        m.open_at(self.more)
        m.deleteLater()

    def _remove(self):
        info = "" if self.acc.is_offline else "Its stored sign-in data will be deleted from this computer."
        if ask(self.page, "Remove account", f"Remove “{self.acc.username}”?", yes="Remove", danger=True, info=info):
            self.ctx.account_manager.remove(self.acc.id)
            self.ctx.accountsChanged.emit()


class AccountsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Accounts", "Sign in with Microsoft to play online, or add an offline profile.")
        b_off = LiquidGlassButton("Offline", "plus", "secondary"); b_off.clicked.connect(self.add_offline)
        b_ms = LiquidGlassButton("Microsoft", "login", "primary"); b_ms.clicked.connect(self.add_microsoft)
        self.head_right.addWidget(b_off); self.head_right.addWidget(b_ms)
        self.note = label("", Type.CAPTION, False, wrap=True, shadow=True); self.note.setContentsMargins(12, 0, 0, 0)
        self.body.addWidget(self.note)
        self.box = QWidget(); self.lay = QVBoxLayout(self.box); self.lay.setContentsMargins(0, 0, 2, 6); self.lay.setSpacing(0); self.lay.addStretch(1)
        self.scroll = LiquidScrollArea(self.box); self.body.addWidget(self.scroll, 1)
        ctx.accountsChanged.connect(self.rebuild)
        self.rebuild()

    def on_show(self):
        self.rebuild()

    def rebuild(self, *_):
        clear_layout(self.lay, keep=1)
        st = self.ctx.account_store
        for acc in st.accounts:
            self.lay.insertWidget(self.lay.count() - 1, AccountCard(self.ctx, acc, acc.id == st.active_id, self))
        self.scroll.fit()
        ss = self.ctx.secret_store
        self.note.setText(f"Sign-in tokens are stored: {ss.description}." + ("" if ss.persistent else "  Microsoft accounts will need a new sign-in after restarting."))

    def add_offline(self):
        dlg = OfflineAccountDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.ctx.account_manager.add_offline(dlg.username(), make_active=True)
            except AuthError as e:
                warn(self, "Offline account", str(e)); return
            self.ctx.accountsChanged.emit()

    def add_microsoft(self):
        if not self.ctx.ms_client_id():
            dlg = ClientIdDialog("", self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            self.ctx.settings.ms_client_id = dlg.client_id()
            self.ctx.apply_settings()
        MicrosoftLoginDialog(self.ctx, self).exec()
        self.ctx.accountsChanged.emit()
