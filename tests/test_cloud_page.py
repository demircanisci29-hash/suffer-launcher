"""The Cloud page against the real Suffer Cloud server (running locally inside the test): sign-in, sync, conflict, backups."""
import unittest
from unittest import mock
from gui_helpers import *
from cloud_helpers import CloudServer, PW, put_op
from PySide6.QtWidgets import QAbstractButton, QDialog, QLabel
from suffer.app_context import PAGE_CLOUD
from test_main_window import WindowTest


class CloudPageTests(WindowTest):
    def setUp(self): super().setUp(); self.srv = CloudServer(); self.addCleanup(self.srv.close)

    def page(self):
        w = self.window(cloud_url=self.srv.url); w.go(PAGE_CLOUD); self.w = w; return w.pages[PAGE_CLOUD]

    def press(self, page, text):
        """The page rebuilds itself whenever an answer of the server arrives: wait until the button is (back) on screen."""
        found = lambda: [b for b in page.findChildren(QAbstractButton) if b.text() == text and b.isVisibleTo(page) and b.isEnabled()]
        until(found, 8, f"button {text!r}"); found()[0].click()

    def texts(self, page): pump(); return " | ".join(x.text() for x in page.findChildren(QLabel) if x.isVisibleTo(page))

    def signed_in(self):
        p = self.page(); pump(); p.email.setText("a@example.com"); p.pw.setText(PW); self.press(p, "Create account"); until(lambda: p.mgr.signed_in and p.account_info and not p.svc.busy and p.svc.last, 15, "sign-in and first sync"); return p

    def test_test_button_and_wrong_password(self):
        p = self.page(); pump(); self.press(p, "Test"); until(lambda: "Connected" in p.server_msg.text(), 8); p.email.setText("a@example.com"); p.pw.setText("wrong password 1"); self.press(p, "Sign in"); until(lambda: p.auth_msg.text() not in ("", "Please wait…"), 8); self.assertFalse(p.mgr.signed_in); self.assertEqual(p.pw.text(), "", "the password field is cleared")

    def test_account_sync_and_sign_out(self):
        p = self.signed_in(); t = self.texts(p); self.assertIn("a@example.com", t); self.assertIn("used", t); self.assertIn("0 change(s) waiting", t); self.assertIn("0 conflict(s)", t); self.assertTrue(p.svc.last.ok); self.ctx.rename_instance(self.ctx.store.items[0].id, "Changed"); p.rebuild(); self.assertIn("1 change(s) waiting", self.texts(p)); self.press(p, "Sync now"); self.assertTrue(p.svc.busy); until(lambda: not p.svc.busy, 10); self.assertIn("0 change(s) waiting", self.texts(p))
        self.press(p, "Profiles (names only – no sign-in data)"); self.assertFalse(self.saved()["cloud_sync_profiles"]); self.press(p, "Sign out"); self.assertFalse(p.mgr.signed_in); pump(); self.assertTrue(p.email.isVisibleTo(p))

    def test_conflict_is_shown_and_resolved(self):
        p = self.signed_in(); i = self.ctx.store.items[0]; tok = self.ctx.secret_store.get("cloud_token"); from suffer.cloud.mapping import instance_doc
        self.srv.push(tok, [put_op("instances", i.id, {**instance_doc(i), "name": "From the cloud"}, 1)], device="other"); self.ctx.rename_instance(i.id, "From here"); self.press(p, "Sync now"); until(lambda: not p.svc.busy and p.mgr.conflicts(), 10); t = self.texts(p); self.assertIn("Conflicts (1)", t); self.assertIn("From the cloud", t); self.assertIn("From here", t); self.press(p, "Use cloud version"); until(lambda: not p.mgr.conflicts(), 10); self.assertEqual(self.ctx.store.get(i.id).name, "From the cloud")

    def test_backup_restore_and_delete(self):
        import suffer.pages.cloud_sync as CS
        p = self.signed_in(); i = self.ctx.store.items[0]; f = self.ctx.instance_dir(i) / "config" / "a.toml"; f.parent.mkdir(parents=True); f.write_text("old", encoding="utf-8"); ok = QDialog.DialogCode.Accepted
        with mock.patch.object(CS, "BackupCreateDialog") as d: d.return_value.exec.return_value = ok; d.return_value.values.return_value = (i, "config", [], "My backup"); p._backup()
        until(lambda: p.backups, 15); self.assertIn("My backup", self.texts(p)); f.write_text("new", encoding="utf-8")
        with mock.patch.object(CS, "RestoreDialog") as d, mock.patch.object(CS, "tell") as tell: d.return_value.exec.return_value = ok; d.return_value.instance_id.return_value = i.id; p._restore(p.backups[0]); until(lambda: tell.called, 15)
        self.assertEqual(f.read_text(encoding="utf-8"), "old")
        with mock.patch.object(CS, "ask", return_value=True): p._delete(p.backups[0]); until(lambda: not p.backups, 10)
        self.assertIn("No cloud backups yet", self.texts(p))


if __name__ == "__main__":
    unittest.main()
