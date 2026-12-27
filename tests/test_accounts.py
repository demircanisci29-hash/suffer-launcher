import base64, json, os, sys, tempfile, threading, unittest, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.accounts.microsoft import MicrosoftAuth, MsEndpoints, AuthError, DeviceCode
from suffer.accounts.secrets import MemorySecretStore, EncryptedFileSecretStore, default_secret_store
from suffer.accounts.session import offline_uuid
from suffer.accounts.store import AccountStore, AccountManager
from suffer.utils.logging_setup import redact

MS_TOKEN, MS_REFRESH, MS_REFRESH2 = "MSACCESSTOKEN-aaaaaaaa", "MSREFRESHTOKEN-bbbbbbbb", "MSREFRESHTOKEN-rotated-cccc"
XBL, XSTS, UHS, MC_TOKEN, MC_TOKEN2 = "XBLTOKEN-dddddddd", "XSTSTOKEN-eeeeeeee", "1234567890", "MCACCESSTOKEN-ffffffff", "MCACCESSTOKEN-second-gggg"
PROFILE = {"id": "069a79f444e94726a5befca90e38aaf5", "name": "Notch", "skins": [{"state": "ACTIVE", "url": "http://example.invalid/skin.png"}]}
DASHED = "069a79f4-44e9-4726-a5be-fca90e38aaf5"


class MsServer:
    """Scripted Microsoft/Xbox/Minecraft endpoints. routes[path] = list of (status, json); the last entry repeats."""
    def __init__(self):
        self.routes, self.requests, outer = {}, [], self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _go(self):
                n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n).decode() if n else ""
                outer.requests.append((self.command, self.path, body, dict(self.headers)))
                seq = outer.routes.get(self.path)
                if not seq: self.send_response(404); self.end_headers(); return
                status, data = seq.pop(0) if len(seq) > 1 else seq[0]
                out = json.dumps(data).encode()
                self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
            do_GET = do_POST = _go
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H); self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.ep = MsEndpoints(self.base + "/devicecode", self.base + "/token", self.base + "/xbl", self.base + "/xsts", self.base + "/mclogin", self.base + "/profile")

    def happy(self, token_seq=None, mc_token=MC_TOKEN, refresh=MS_REFRESH):
        self.routes["/devicecode"] = [(200, {"device_code": "DEVCODE", "user_code": "AB12CD34", "verification_uri": "https://www.microsoft.com/link", "interval": 1, "expires_in": 900})]
        self.routes["/token"] = token_seq or [(200, {"access_token": MS_TOKEN, "refresh_token": refresh, "expires_in": 3600})]
        self.routes["/xbl"] = [(200, {"Token": XBL, "DisplayClaims": {"xui": [{"uhs": UHS}]}})]
        self.routes["/xsts"] = [(200, {"Token": XSTS, "DisplayClaims": {"xui": [{"uhs": UHS}]}})]
        self.routes["/mclogin"] = [(200, {"access_token": mc_token, "expires_in": 86400})]
        self.routes["/profile"] = [(200, PROFILE)]
        return self

    def close(self): self.httpd.shutdown(); self.httpd.server_close()
    def sent(self, path): return [r for r in self.requests if r[1] == path]


class Clock:
    def __init__(self, t=1_000_000.0): self.t = t
    def __call__(self): return self.t


class RecEvent:
    """Stands in for threading.Event: records wait() timeouts, never blocks."""
    def __init__(self, cancel_after=None): self.waits, self.cancel_after = [], cancel_after
    def wait(self, t): self.waits.append(t); return self.cancel_after is not None and len(self.waits) >= self.cancel_after
    def is_set(self): return False


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = MsServer().happy(); self.clock = Clock(); self.tmp = Path(tempfile.mkdtemp())
        self.secrets = MemorySecretStore(); self.store = AccountStore(self.tmp / "accounts.json")
        self.mgr = AccountManager(self.store, self.secrets, lambda: MicrosoftAuth("client-id-123", self.srv.ep, now=self.clock), self.clock)

    def tearDown(self): self.srv.close()

    def login(self, **kw): return self.mgr.login_microsoft(lambda dc: setattr(self, "dc", dc), interval_scale=0.001, **kw)


class LoginFlowTests(Base):
    def test_full_flow_creates_account_and_sends_correct_requests(self):
        self.srv.happy([(400, {"error": "authorization_pending"}), (400, {"error": "authorization_pending"}), (200, {"access_token": MS_TOKEN, "refresh_token": MS_REFRESH, "expires_in": 3600})])
        acc = self.login()
        self.assertEqual((acc.type, acc.username, acc.uuid, acc.id), ("microsoft", "Notch", DASHED, DASHED)); self.assertEqual(self.store.active_id, DASHED)
        self.assertEqual(self.dc.user_code, "AB12CD34")
        dev = urllib.parse.parse_qs(self.srv.sent("/devicecode")[0][2]); self.assertEqual(dev["client_id"], ["client-id-123"]); self.assertEqual(dev["scope"], ["XboxLive.signin offline_access"])
        self.assertNotIn("client_secret", self.srv.sent("/devicecode")[0][2])                       # public client: no secret anywhere
        self.assertEqual(len(self.srv.sent("/token")), 3)
        self.assertEqual(urllib.parse.parse_qs(self.srv.sent("/token")[0][2])["grant_type"], ["urn:ietf:params:oauth:grant-type:device_code"])
        self.assertEqual(json.loads(self.srv.sent("/xbl")[0][2])["Properties"]["RpsTicket"], "d=" + MS_TOKEN)
        xsts = json.loads(self.srv.sent("/xsts")[0][2]); self.assertEqual(xsts["RelyingParty"], "rp://api.minecraftservices.com/"); self.assertEqual(xsts["Properties"]["UserTokens"], [XBL])
        self.assertEqual(json.loads(self.srv.sent("/mclogin")[0][2])["identityToken"], f"XBL3.0 x={UHS};{XSTS}")
        self.assertEqual(self.srv.sent("/profile")[0][3]["Authorization"], f"Bearer {MC_TOKEN}")

    def test_tokens_go_to_secret_store_never_to_accounts_json(self):
        self.login()
        blob = json.loads(self.secrets.get(f"account:{DASHED}")); self.assertEqual((blob["refresh_token"], blob["mc_token"]), (MS_REFRESH, MC_TOKEN))
        text = (self.tmp / "accounts.json").read_text()
        for secret in (MS_TOKEN, MS_REFRESH, XBL, XSTS, MC_TOKEN): self.assertNotIn(secret, text)

    def test_tokens_are_redacted_from_logs(self):
        self.login()
        for secret in (MS_TOKEN, MS_REFRESH, XBL, XSTS, MC_TOKEN): self.assertNotIn(secret, redact(f"something {secret} something"))

    def test_slow_down_increases_polling_interval(self):
        self.srv.happy([(400, {"error": "slow_down"}), (200, {"access_token": MS_TOKEN, "refresh_token": MS_REFRESH, "expires_in": 3600})])
        ev = RecEvent(); auth = MicrosoftAuth("c", self.srv.ep, now=self.clock)
        auth.poll_for_token(DeviceCode("c", "u", "d", 1.0, 900), ev, 1.0)
        self.assertEqual(ev.waits, [1.0, 6.0])

    def test_terminal_errors_have_readable_messages(self):
        for err, text in (("expired_token", "expired"), ("authorization_declined", "declined")):
            self.srv.happy([(400, {"error": err})])
            with self.assertRaises(AuthError) as cm: self.login()
            self.assertIn(text, str(cm.exception).lower())

    def test_cancel(self):
        self.srv.happy([(400, {"error": "authorization_pending"})])
        with self.assertRaises(AuthError) as cm: self.mgr.login_microsoft(lambda dc: None, cancel=RecEvent(cancel_after=2), interval_scale=0.001)
        self.assertIn("cancel", str(cm.exception).lower()); self.assertEqual(self.store.accounts, [])

    def test_code_expiry_by_clock(self):
        class T(Clock):
            def __call__(s): s.t += 400; return s.t
        auth = MicrosoftAuth("c", self.srv.ep, now=T()); self.srv.happy([(400, {"error": "authorization_pending"})])
        with self.assertRaises(AuthError): auth.poll_for_token(DeviceCode("c", "u", "d", 1.0, 900), RecEvent(), 0.001)

    def test_xsts_error_codes(self):
        for code, text in ((2148916233, "no xbox profile"), (2148916238, "child account"), (2148916235, "country")):
            self.srv.happy(); self.srv.routes["/xsts"] = [(401, {"XErr": code})]
            with self.assertRaises(AuthError) as cm: self.login()
            self.assertIn(text, str(cm.exception).lower())
        self.assertEqual(self.store.accounts, [])

    def test_unapproved_app_registration_is_explained(self):
        self.srv.routes["/mclogin"] = [(403, {"errorMessage": "Invalid app registration, see https://aka.ms/AppRegInfo"})]
        with self.assertRaises(AuthError) as cm: self.login()
        self.assertIn("aka.ms/mce-reviewappid", str(cm.exception))

    def test_account_without_minecraft(self):
        self.srv.routes["/profile"] = [(404, {"error": "NOT_FOUND"})]
        with self.assertRaises(AuthError) as cm: self.login()
        self.assertIn("does not own minecraft", str(cm.exception).lower()); self.assertEqual(self.store.accounts, [])

    def test_public_client_not_enabled_message(self):
        self.srv.routes["/devicecode"] = [(400, {"error": "invalid_request", "error_description": "AADSTS70002: The provided client is not supported"})]
        with self.assertRaises(AuthError) as cm: self.login()
        self.assertIn("public client", str(cm.exception))

    def test_network_failure_is_readable_and_leaks_no_url(self):
        ep = MsEndpoints(device_code="http://127.0.0.1:1/dc")
        with self.assertRaises(AuthError) as cm: MicrosoftAuth("c", ep).request_device_code()
        self.assertIn("internet", str(cm.exception).lower()); self.assertNotIn("127.0.0.1", str(cm.exception))

    def test_not_configured(self):
        with self.assertRaises(AuthError): MicrosoftAuth("")
        with self.assertRaises(AuthError): AccountManager(self.store, self.secrets, None).login_microsoft(lambda d: None)


class SessionTests(Base):
    def test_valid_token_is_reused_without_network(self):
        self.login(); n = len(self.srv.requests); s = self.mgr.session_for(DASHED)
        self.assertEqual((s.username, s.uuid, s.access_token, s.user_type, s.is_offline), ("Notch", DASHED, MC_TOKEN, "msa", False)); self.assertEqual(len(self.srv.requests), n)

    def test_expired_token_is_refreshed_and_refresh_token_rotates(self):
        self.login(); self.clock.t += 86400                              # Minecraft token expired
        self.srv.happy([(200, {"access_token": MS_TOKEN, "refresh_token": MS_REFRESH2, "expires_in": 3600})], mc_token=MC_TOKEN2)
        s = self.mgr.session_for(DASHED); self.assertEqual(s.access_token, MC_TOKEN2)
        grant = urllib.parse.parse_qs(self.srv.sent("/token")[-1][2]); self.assertEqual(grant["grant_type"], ["refresh_token"]); self.assertEqual(grant["refresh_token"], [MS_REFRESH])
        self.assertEqual(json.loads(self.secrets.get(f"account:{DASHED}"))["refresh_token"], MS_REFRESH2)       # rotated value stored
        n = len(self.srv.requests); self.mgr.session_for(DASHED); self.assertEqual(len(self.srv.requests), n)  # fresh again -> no network

    def test_refreshes_shortly_before_expiry(self):
        self.login(); self.clock.t += 86400 - 60
        self.srv.happy(mc_token=MC_TOKEN2); self.assertEqual(self.mgr.session_for(DASHED).access_token, MC_TOKEN2)

    def test_revoked_refresh_token_requires_login_again(self):
        self.login(); self.clock.t += 86400; self.srv.routes["/token"] = [(400, {"error": "invalid_grant"})]
        with self.assertRaises(AuthError) as cm: self.mgr.session_for(DASHED)
        self.assertTrue(cm.exception.needs_login); self.assertTrue(self.store.get(DASHED).needs_login)
        self.srv.happy(); self.login(); self.assertFalse(self.store.get(DASHED).needs_login)                    # signing in again clears it

    def test_missing_secrets_after_restart_without_secure_storage(self):
        self.login(); self.mgr.secrets = MemorySecretStore()            # e.g. memory-only store after a restart
        with self.assertRaises(AuthError) as cm: self.mgr.session_for(DASHED)
        self.assertTrue(cm.exception.needs_login)

    def test_unknown_account(self):
        with self.assertRaises(AuthError): self.mgr.session_for("nope")


class AccountListTests(Base):
    def test_multiple_accounts_switching_and_removal(self):
        self.login()
        self.srv.happy(); self.srv.routes["/profile"] = [(200, {"id": "11111111111111111111111111111111", "name": "Alex", "skins": []})]; self.login()
        self.mgr.add_offline("Steve")
        self.assertEqual(sorted(a.username for a in self.store.accounts), ["Alex", "Notch", "Steve"]); self.assertEqual(self.store.active().username, "Alex")
        self.store.set_active(DASHED); self.assertEqual(self.store.active().username, "Notch")
        self.assertEqual(self.mgr.session_for("offline:steve").username, "Steve")
        self.mgr.remove(DASHED); self.assertIsNone(self.secrets.get(f"account:{DASHED}")); self.assertIsNone(self.store.get(DASHED)); self.assertNotEqual(self.store.active_id, DASHED)
        again = AccountStore(self.tmp / "accounts.json"); self.assertEqual(len(again.accounts), 2)              # persisted

    def test_offline_accounts_are_clearly_offline_and_validated(self):
        a = self.mgr.add_offline("Steve_01"); self.assertTrue(a.is_offline); self.assertEqual(a.kind_label, "Offline"); self.assertEqual(a.uuid, offline_uuid("Steve_01"))
        s = self.mgr.session_for(a.id); self.assertTrue(s.is_offline); self.assertEqual(s.user_type, "legacy")
        for bad in ("", "ab", "x" * 17, "bad name", "ünï"):
            with self.assertRaises(AuthError): self.mgr.add_offline(bad)
        self.mgr.add_offline("STEVE_01"); self.assertEqual(len([x for x in self.store.accounts if x.is_offline]), 1)   # same id, case-insensitive

    def test_corrupt_accounts_file_tolerated(self):
        (self.tmp / "accounts.json").write_text("{nope"); self.assertEqual(AccountStore(self.tmp / "accounts.json").accounts, [])
        (self.tmp / "accounts.json").write_text(json.dumps({"active": "ghost", "accounts": [{"id": "a", "type": "offline", "username": "Bob", "uuid": "u", "unknown": 1}, {"bad": 1}]}))
        st = AccountStore(self.tmp / "accounts.json"); self.assertEqual([a.username for a in st.accounts], ["Bob"]); self.assertEqual(st.active_id, "")


class FakeCipher:                                           # reversible, NOT secure - only to test the store logic
    def encrypt(self, b): return b"ENC1" + bytes(x ^ 0x5A for x in b)
    def decrypt(self, b):
        assert b.startswith(b"ENC1"); return bytes(x ^ 0x5A for x in b[4:])


class SecretStoreTests(unittest.TestCase):
    def test_encrypted_file_store_never_writes_plaintext(self):
        p = Path(tempfile.mkdtemp()) / "secrets.dat"; st = EncryptedFileSecretStore(p, FakeCipher())
        st.set("account:a", '{"refresh_token": "REFRESH-PLAINTEXT-123"}'); st.set("account:b", "other")
        raw = p.read_text(); self.assertNotIn("REFRESH-PLAINTEXT-123", raw); self.assertNotIn("refresh_token", raw)
        self.assertEqual(st.get("account:a"), '{"refresh_token": "REFRESH-PLAINTEXT-123"}'); self.assertIsNone(st.get("missing"))
        self.assertEqual(EncryptedFileSecretStore(p, FakeCipher()).get("account:b"), "other")                     # persisted
        st.delete("account:a"); self.assertIsNone(st.get("account:a")); self.assertEqual(st.get("account:b"), "other")
        if os.name != "nt": self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")

    def test_corrupt_or_foreign_entry_behaves_as_missing(self):
        p = Path(tempfile.mkdtemp()) / "s.dat"; p.write_text(json.dumps({"k": base64.b64encode(b"garbage").decode()}))
        self.assertIsNone(EncryptedFileSecretStore(p, FakeCipher()).get("k"))
        p.write_text("not json"); self.assertIsNone(EncryptedFileSecretStore(p, FakeCipher()).get("k"))

    def test_default_store_never_falls_back_to_plaintext_file(self):
        st = default_secret_store(Path(tempfile.mkdtemp()))
        if sys.platform != "win32": self.assertFalse(st.persistent) if not hasattr(st, "kr") else None
        st.set("k", "v"); self.assertEqual(st.get("k"), "v")


if __name__ == "__main__":
    unittest.main(verbosity=2)


from suffer.accounts.store import ensure_default_account
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


class FakeResp:
    def __init__(self, status, data): self.status_code, self.raw = status, type("R", (), {"read": lambda s, n, decode_content=True: data[:n]})()


class SkinAndMigrationTests(Base):
    def _mgr(self, resp, calls):
        def get(url, **kw): calls.append(url); return resp
        self.mgr = AccountManager(self.store, self.secrets, lambda: MicrosoftAuth("c", self.srv.ep, now=self.clock), self.clock,
                                  skin_dir=self.tmp / "skins", http_get=get)

    def test_http_texture_url_is_upgraded_to_https_and_cached(self):
        calls = []; self._mgr(FakeResp(200, PNG), calls)
        self.srv.routes["/profile"] = [(200, {"id": PROFILE["id"], "name": "Notch", "skins": [{"state": "ACTIVE", "url": "http://textures.minecraft.net/texture/abc123"}]})]
        acc = self.login(); self.assertEqual(calls, ["https://textures.minecraft.net/texture/abc123"])
        self.assertTrue(Path(acc.skin_file).is_file()); self.assertEqual(Path(acc.skin_file).read_bytes(), PNG)

    def test_skin_from_other_hosts_or_non_png_or_oversized_is_rejected(self):
        for url, resp in (("https://evil.example/skin.png", FakeResp(200, PNG)), ("https://textures.minecraft.net/texture/x", FakeResp(200, b"<html>not a png</html>")),
                          ("https://textures.minecraft.net/texture/x", FakeResp(200, PNG + b"\x00" * 2_000_000)), ("https://textures.minecraft.net/texture/x", FakeResp(404, b""))):
            calls = []; self._mgr(resp, calls)
            self.srv.routes["/profile"] = [(200, {"id": PROFILE["id"], "name": "Notch", "skins": [{"state": "ACTIVE", "url": url}]})]
            self.assertEqual(self.login().skin_file, "", url)
        self.assertFalse((self.tmp / "skins").exists())

    def test_remove_deletes_cached_skin(self):
        calls = []; self._mgr(FakeResp(200, PNG), calls)
        self.srv.routes["/profile"] = [(200, {"id": PROFILE["id"], "name": "Notch", "skins": [{"state": "ACTIVE", "url": "https://textures.minecraft.net/texture/q"}]})]
        acc = self.login(); f = Path(acc.skin_file); self.assertTrue(f.exists()); self.mgr.remove(acc.id); self.assertFalse(f.exists())

    def test_first_start_creates_offline_account_from_legacy_name(self):
        acc = ensure_default_account(self.mgr, "Herobrine"); self.assertEqual((acc.username, acc.type, self.store.active_id), ("Herobrine", "offline", "offline:herobrine"))
        self.assertIsNone(ensure_default_account(self.mgr, "Other")); self.assertEqual(len(self.store.accounts), 1)       # only when empty

    def test_invalid_legacy_name_falls_back_to_player(self):
        self.assertEqual(ensure_default_account(self.mgr, "bad name!").username, "Player")
