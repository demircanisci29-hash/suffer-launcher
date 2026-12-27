from __future__ import annotations
import re
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout
from ..accounts.session import valid_offline_name
from .liquid import LiquidGlassButton, LiquidGlassDialog, LiquidGlassInput, LiquidGlassProgressBar, label
from .liquid.tokens import Type

APPROVAL_URL = "https://aka.ms/mce-reviewappid"
AZURE_URL = "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"


class OfflineAccountDialog(LiquidGlassDialog):
    def __init__(self, parent=None):
        super().__init__("Add an offline account", parent, width=470,
                         subtitle="Offline accounts are NOT verified by Microsoft or Mojang. They cannot join online-mode servers and your "
                                  "skin and cape will not appear. Use them for singleplayer or servers that allow offline mode.")
        self.name = LiquidGlassInput("", "Username (3–16 letters, digits, _)", "user"); self.name.setMaxLength(16); self.name.setAccessibleName("Username"); self.body.addWidget(self.name)
        self.err = label("", Type.CAPTION, True, "error", wrap=True); self.body.addWidget(self.err)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.ok = self.add_button("Add", "primary", "plus"); self.ok.clicked.connect(self._accept)
        self.name.returnPressed.connect(self._accept)
        self.name.setFocus()

    def _accept(self):
        if valid_offline_name(self.name.text().strip()):
            self.accept()
        else:
            self.name.setError(True)
            self.err.setText("Use 3–16 characters: letters, digits and underscore only.")

    def username(self) -> str:
        return self.name.text().strip()


class ClientIdDialog(LiquidGlassDialog):
    """Microsoft sign-in needs the launcher's own Azure application (client) ID, approved by Mojang. It is public, not a secret."""

    def __init__(self, current: str = "", parent=None):
        super().__init__("Microsoft sign-in setup", parent, width=560, subtitle="Microsoft requires every launcher to use its own app registration (a public client – there is no secret to store):")
        for t in ("1.  Create an app registration in Azure (personal accounts, no redirect URI, “Allow public client flows” = Yes).",
                  "2.  Ask Mojang to approve its Application (client) ID – until then Minecraft Services answers “Invalid app registration”.",
                  "3.  Paste the ID below. Details: docs/ACCOUNTS.md"):
            self.add_note(t)
        row = QHBoxLayout(); row.setSpacing(2)
        for text, url in (("Azure portal", AZURE_URL), ("Mojang approval form", APPROVAL_URL)):
            b = LiquidGlassButton(text, "external"); b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u))); row.addWidget(b)
        row.addStretch(1); self.body.addLayout(row)
        self.cid = LiquidGlassInput(current, "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"); self.cid.setAccessibleName("Application (client) ID"); self.body.addWidget(self.cid)
        self.err = label("", Type.CAPTION, True, "error", wrap=True); self.body.addWidget(self.err)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.add_button("Save", "primary", "check").clicked.connect(self._accept)
        self.cid.returnPressed.connect(self._accept)

    def _accept(self):
        if re.fullmatch(r"[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", self.cid.text().strip()):
            self.accept()
        else:
            self.cid.setError(True)
            self.err.setText("That does not look like an Azure Application (client) ID (a GUID).")

    def client_id(self) -> str:
        return self.cid.text().strip()


class MicrosoftLoginDialog(LiquidGlassDialog):
    """Device-code sign-in. The code is shown here, the user confirms in any browser; polling runs on a worker thread."""

    def __init__(self, ctx, parent=None):
        super().__init__("Sign in with Microsoft", parent, width=480)
        self.ctx, self.svc = ctx, ctx.account_service
        self._uri = ""
        self.info = label("Contacting Microsoft…", Type.LABEL, False, "text2", wrap=True); self.body.addWidget(self.info)
        self.code = label("", 34, True); self.code.setAlignment(Qt.AlignmentFlag.AlignCenter); self.code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); self.body.addWidget(self.code)
        self.wait = LiquidGlassProgressBar(); self.wait.set_value(-1); self.body.addWidget(self.wait)
        self.b_cancel = self.add_button("Cancel"); self.b_cancel.clicked.connect(self._cancel)
        self.b_copy = self.add_button("Copy code", icon_name="copy"); self.b_copy.clicked.connect(self._copy); self.b_copy.hide()
        self.b_open = self.add_button("Open page", "primary", "external"); self.b_open.clicked.connect(self._open); self.b_open.hide()
        self.svc.deviceCode.connect(self._on_code)
        self.svc.finished.connect(self._on_done)
        self.svc.login_microsoft()

    def _on_code(self, code: str, uri: str, expires: float):
        self._uri = uri
        self.code.setText(code)
        self.info.setText(f"1. Open {uri}\n2. Enter this code and sign in with your Microsoft account.\nWaiting for you… (valid {int(expires // 60)} min)")
        self.b_open.show(); self.b_copy.show()

    def _on_done(self, ok: bool, msg: str):
        self._disconnect()
        if ok:
            self.accept()
            return
        self.wait.hide(); self.b_open.hide(); self.b_copy.hide(); self.code.setText("")
        self.info.setText(msg)
        self.b_cancel.setText("Close")

    def _open(self):
        if self._uri.startswith("https://"):
            QDesktopServices.openUrl(QUrl(self._uri))

    def _copy(self):
        QGuiApplication.clipboard().setText(self.code.text())

    def _cancel(self):
        self.svc.cancel()
        self._disconnect()
        self.reject()

    def _disconnect(self):
        for sig, slot in ((self.svc.deviceCode, self._on_code), (self.svc.finished, self._on_done)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def reject(self):
        self.svc.cancel(); self._disconnect(); super().reject()
