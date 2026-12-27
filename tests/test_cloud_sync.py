import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_helpers import CloudServer, PW, put_op
from suffer.accounts.secrets import MemorySecretStore
from suffer.accounts.store import Account, AccountManager, AccountStore
from suffer.cloud.client import CloudClient, CloudError, CloudOffline, normalize_url
from suffer.cloud.manager import CloudManager, TOKEN_KEY
from suffer.cloud.state import SyncState
from suffer.cloud.sync import LocalData
from suffer.core.config import Settings
from suffer.core.instances import Instance, InstanceStore

MS_REFRESH = "MS-REFRESH-TOKEN-must-never-leave-this-machine-123"
MC_TOKEN = "MC-ACCESS-TOKEN-must-never-leave-this-machine-456"
DEAD = "http://127.0.0.1:9"


class Device:
    def __init__(self, url, email="a@example.com"):
        self.tmp = Path(tempfile.mkdtemp()); self.url, self.email = url, email
        self.settings = Settings(game_dir=str(self.tmp / "mc"), cloud_url=url, java_path="/secret/path/java", ms_client_id="azure-client-id")
        self.store = InstanceStore(self.tmp / "mc"); self.secrets = MemorySecretStore()
        self.accounts = AccountManager(AccountStore(self.tmp / "accounts.json"), self.secrets)
        self.saved = []; self.local = LocalData(self.settings, self.store, self.accounts, lambda: self.saved.append(1))
        self.mgr = self._make()

    def _make(self): return CloudManager(self.settings, self.secrets, self.tmp / "cloud-state.json", self.local, env={})
    def restart(self): self.mgr = self._make(); return self.mgr
    def sign_in(self, register=False): (self.mgr.register if register else self.mgr.login)(self.email, PW)
    def sync(self): return self.mgr.sync()
    def add(self, name="World", version="1.20.1", loader="Fabric", **kw): return self.store.add(Instance(name, version, loader, **kw))


def server_dump(s: CloudServer) -> bytes:
    return b"".join(p.read_bytes() for p in s.data_dir.rglob("*") if p.is_file())


class ClientTests(unittest.TestCase):
    def test_url_policy(self):
        self.assertEqual(normalize_url("https://cloud.example.com/"), "https://cloud.example.com"); self.assertEqual(normalize_url("http://localhost:8787"), "http://localhost:8787")
        self.assertEqual(normalize_url("http://127.0.0.1:1/x/"), "http://127.0.0.1:1/x")
        for bad in ("http://cloud.example.com", "ftp://x", "https://user:pw@cloud.example.com", "", "not a url", "http://192.168.1.5"):
            with self.assertRaises(CloudError): normalize_url(bad)
        self.assertEqual(normalize_url("http://192.168.1.5", allow_insecure=True), "http://192.168.1.5")

    def test_offline_is_distinguished_from_rejection(self):
        with self.assertRaises(CloudOffline): CloudClient(DEAD).health()
        with CloudServer() as s:
            with self.assertRaises(CloudError) as cm: CloudClient(s.url).login("x@example.com", "wrong password!!")
            self.assertNotIsInstance(cm.exception, CloudOffline); self.assertEqual(cm.exception.code, "invalid_credentials")

    def test_token_lives_only_in_the_secret_store(self):
        with CloudServer() as s:
            d = Device(s.url); d.sign_in(register=True); tok = d.secrets.get(TOKEN_KEY); self.assertTrue(tok and d.mgr.signed_in)
            d.sync(); files = "".join(p.read_text(errors="ignore") for p in d.tmp.rglob("*") if p.is_file()); self.assertNotIn(tok, files)       # not in settings/state/accounts files
            self.assertNotIn(PW, files); self.assertEqual(d.settings.cloud_email, "a@example.com")

    def test_not_configured_and_not_signed_in_are_explicit(self):
        d = Device(""); self.assertFalse(d.mgr.configured)
        with self.assertRaises(CloudError): d.mgr.client()
        with CloudServer() as s:
            d2 = Device(s.url); r = d2.sync(); self.assertTrue(r.needs_login and r.errors)


class TwoDeviceTests(unittest.TestCase):
    def setUp(self):
        self.srv = CloudServer(); self.A, self.B = Device(self.srv.url), Device(self.srv.url)
        self.A.sign_in(register=True); self.B.sign_in()

    def tearDown(self): self.srv.close()

    def test_first_sync_moves_only_allowed_data_and_never_secrets(self):
        self.A.settings.ram_mb, self.A.settings.jvm_args = 8192, "-XX:+UseG1GC"; inst = self.A.add("My World", ram_mb=6144)
        inst.java_path = "/secret/path/java"; self.A.store.save(); self.A.accounts.add_offline("Steve")
        notch = "069a79f4-44e9-4726-a5be-fca90e38aaf5"; self.A.accounts.store.upsert(Account(notch, "microsoft", "Notch", notch))
        self.A.secrets.set(f"account:{notch}", json.dumps({"refresh_token": MS_REFRESH, "mc_token": MC_TOKEN}))
        r = self.A.sync(); self.assertTrue(r.ok, r.errors); self.assertGreaterEqual(r.pushed, 4)
        dump = server_dump(self.srv)
        for forbidden in (MS_REFRESH, MC_TOKEN, "/secret/path/java", "azure-client-id", str(self.A.tmp), self.A.secrets.get(TOKEN_KEY), PW, "needs_login"): self.assertNotIn(forbidden.encode(), dump, forbidden)
        docs = {(d["collection"], d["id"]): d["data"] for d in self.srv.call("GET", "/v1/sync/changes?since=0", self.A.secrets.get(TOKEN_KEY)).json()["docs"]}
        self.assertEqual(set(docs["settings", "main"]), {"background", "animations", "ram_mb", "ram_min_mb", "jvm_args", "download_limit_kbps", "download_workers", "download_max_jobs", "log_level"})
        self.assertEqual(set(docs["instances", inst.id]), {"name", "mc_version", "loader", "loader_version", "ram_mb", "ram_min_mb", "jvm_args", "created", "last_played"})
        self.assertEqual(set(docs["profiles", notch]), {"type", "username", "uuid"})

    def test_second_device_receives_everything_without_secrets_and_keeps_its_own_paths(self):
        self.A.settings.ram_mb = 8192; inst = self.A.add("My World", "1.21.4", "Fabric", ram_mb=6144); self.A.accounts.add_offline("Steve")
        notch = "069a79f4-44e9-4726-a5be-fca90e38aaf5"; self.A.accounts.store.upsert(Account(notch, "microsoft", "Notch", notch)); self.A.sync()
        r = self.B.sync(); self.assertTrue(r.ok, r.errors)
        self.assertEqual(self.B.settings.ram_mb, 8192); self.assertEqual(self.B.settings.game_dir, str(self.B.tmp / "mc")); self.assertEqual(self.B.settings.java_path, "/secret/path/java")   # B's own value, untouched
        bi = self.B.store.get(inst.id); self.assertEqual((bi.name, bi.mc_version, bi.loader, bi.ram_mb, bi.java_path), ("My World", "1.21.4", "Fabric", 6144, ""))
        self.assertTrue((self.B.store.path_for(bi) / "mods").is_dir()); self.assertTrue(any("restore a cloud backup" in n for n in r.notices))
        accs = {a.id: a for a in self.B.accounts.store.accounts}; self.assertTrue(accs["offline:steve"].is_offline); self.assertTrue(accs[notch].needs_login)
        self.assertIsNone(self.B.secrets.get(f"account:{notch}")); self.assertTrue(any("sign in again" in n for n in r.notices))

    def test_settled_state_does_not_ping_pong(self):
        self.A.add("W"); self.A.accounts.add_offline("Steve"); self.A.sync(); self.B.sync()
        for dev in (self.A, self.B, self.A, self.B):
            r = dev.sync(); self.assertEqual((r.pulled, r.pushed, r.new_conflicts, r.pending), (0, 0, 0, 0), r)

    def test_edits_flow_and_version_change_moves_mod_sets(self):
        inst = self.A.add("W", "1.20.1", "Fabric"); self.A.sync(); self.B.sync()
        bd = self.B.store.path_for(self.B.store.get(inst.id)); (bd / "mods" / "mine.jar").write_bytes(b"jar")
        from suffer.core.modsets import ModSetManager; ModSetManager(bd).activate("1.20.1-fabric")
        self.A.store.rename = None; inst.name = "Renamed"; self.A.store.change_version(inst.id, "1.21.4", "Fabric"); self.A.sync()
        r = self.B.sync(); self.assertEqual(r.applied, 1); bi = self.B.store.get(inst.id); self.assertEqual((bi.name, bi.mc_version), ("Renamed", "1.21.4"))
        self.assertEqual(os.listdir(bd / "mods"), []); self.assertTrue((bd / "mod-sets/1.20.1-fabric/mods/mine.jar").is_file())               # B's mods were stored under the old version, not lost

    def test_conflict_nothing_overwritten_and_resolve_remote(self):
        inst = self.A.add("World"); self.A.sync(); self.B.sync()
        inst.name = "World A"; self.A.store.save(); self.A.sync(); bi = self.B.store.get(inst.id); bi.name = "World B"; self.B.store.save()
        r = self.B.sync(); self.assertEqual(r.new_conflicts, 1); self.assertEqual(self.B.store.get(inst.id).name, "World B")                       # not overwritten
        c = self.B.mgr.engine().conflicts()[0]; self.assertEqual((c["kind"], c["local"]["name"], c["remote"]["name"]), ("both_changed", "World B", "World A"))
        self.assertEqual(self.B.sync().pushed, 0)                                                                                                   # conflicting doc is not force-pushed
        self.B.mgr.resolve(c["key"], "remote"); self.assertEqual(self.B.store.get(inst.id).name, "World A"); self.assertEqual(self.B.mgr.engine().conflicts(), [])
        self.assertEqual(self.B.sync().pushed, 0)

    def test_conflict_resolve_local_wins_in_the_cloud(self):
        inst = self.A.add("World"); self.A.sync(); self.B.sync()
        inst.name = "World A"; self.A.store.save(); self.A.sync(); self.B.store.get(inst.id).name = "World B"; self.B.store.save(); self.B.sync()
        self.B.mgr.resolve(self.B.mgr.engine().conflicts()[0]["key"], "local"); self.assertEqual(self.A.sync().applied, 1); self.assertEqual(self.A.store.get(inst.id).name, "World B")

    def test_offline_queue_survives_restart_and_flushes(self):
        a1, a2 = self.A.add("Keep"), self.A.add("Delete me"); self.A.sync(); self.B.sync()
        self.A.settings.cloud_url = DEAD; a1.name = "Keep (renamed)"; self.A.store.remove(a2.id, delete_files=False); new = self.A.add("Created offline"); self.A.store.save()
        r = self.A.sync(); self.assertTrue(r.offline); self.assertEqual(r.pending, 3); self.assertFalse(r.ok)
        mgr = self.A.restart(); self.assertEqual(mgr.state.last_error != "", True)                                                                      # state file reloaded after a "restart"
        self.A.settings.cloud_url = self.srv.url; r = self.A.sync(); self.assertTrue(r.ok, r.errors); self.assertEqual((r.pushed, r.pending), (3, 0))
        rb = self.B.sync(); self.assertEqual(self.B.store.get(a1.id).name, "Keep (renamed)"); self.assertIsNotNone(self.B.store.get(new.id)); self.assertTrue(any("removed on another device" in n for n in rb.notices))
        self.assertIsNotNone(self.B.store.get(a2.id))                                                                                               # a remote deletion never deletes local data

    def test_remote_deletion_conflict_and_metadata_only_removal(self):
        a = self.A.add("Doomed"); self.A.sync(); self.B.sync(); bd = self.B.store.path_for(self.B.store.get(a.id)); (bd / "saves" / "W").mkdir(parents=True); (bd / "saves" / "W" / "level.dat").write_bytes(b"x")
        self.A.store.remove(a.id, delete_files=False); self.A.sync(); self.B.store.get(a.id).name = "Doomed but edited"; self.B.store.save()
        r = self.B.sync(); self.assertEqual(r.new_conflicts, 1); c = self.B.mgr.engine().conflicts()[0]; self.assertEqual(c["kind"], "remote_deleted")
        self.B.mgr.resolve(c["key"], "remote"); self.assertIsNone(self.B.store.get(a.id)); self.assertTrue((bd / "saves" / "W" / "level.dat").is_file())   # files stay on disk

    def test_hostile_cloud_documents_are_ignored_not_applied(self):
        tok = self.A.secrets.get(TOKEN_KEY)
        self.srv.push(tok, [put_op("instances", "..evil", {"name": "x", "mc_version": "1.20", "loader": "Fabric"}), put_op("instances", "abcd1234", {"name": "x", "mc_version": "1.20", "loader": "Bogus"}),
                            put_op("instances", "abcd1235", {"name": "  ", "mc_version": "1.20", "loader": "Fabric"}), put_op("instances", "abcd1236", {"name": "Fine", "mc_version": "1.20.1", "loader": "Forge", "ram_mb": 10 ** 12, "jvm_args": "x" * 5000}),
                            put_op("instances", "abcd1237", {"name": "v", "mc_version": "../../1", "loader": "Fabric"}), put_op("profiles", "offline:xx", {"type": "offline", "username": "../../x", "uuid": "u"}),
                            put_op("profiles", "ms1", {"type": "microsoft", "username": "N", "uuid": "not-a-uuid"}), put_op("settings", "main", {"background": "evil", "ram_mb": -5, "animations": "yes", "download_workers": 999, "log_level": "TRACE"})])
        before = self.B.settings.ram_mb, self.B.settings.background, self.B.settings.animations, self.B.settings.download_workers, self.B.settings.log_level
        r = self.B.sync(); self.assertTrue(r.ok, r.errors); self.assertEqual([i.id for i in self.B.store.items], ["abcd1236"]); fine = self.B.store.get("abcd1236")
        self.assertEqual((fine.ram_mb, fine.jvm_args), (0, "")); self.assertEqual((self.B.settings.ram_mb, self.B.settings.background, self.B.settings.animations, self.B.settings.download_workers, self.B.settings.log_level), before)
        self.assertEqual([a.username for a in self.B.accounts.store.accounts], []); self.assertEqual([p for p in self.B.tmp.rglob("*") if "evil" in p.name or p.name == "x"], [])
        self.assertTrue(len([n for n in r.notices if "ignored" in n]) >= 4)

    def test_enabling_a_collection_later_pulls_it(self):
        self.A.add("W"); self.A.sync(); self.B.settings.cloud_sync_instances = False; self.B.sync(); self.assertEqual(self.B.store.items, [])
        self.B.settings.cloud_sync_instances = True; self.assertEqual(self.B.sync().applied, 1); self.assertEqual(len(self.B.store.items), 1)

    def test_revoked_session_asks_for_sign_in_and_drops_the_token(self):
        self.srv.call("POST", "/v1/auth/logout", self.A.secrets.get(TOKEN_KEY)); r = self.A.sync()
        self.assertTrue(r.needs_login and not r.ok); self.assertFalse(self.A.mgr.signed_in)

    def test_switching_cloud_account_resets_sync_state(self):
        self.A.add("Mine"); self.A.sync(); self.assertTrue(self.A.mgr.state.docs); self.A.mgr.logout()
        other = self.srv.register("other@example.com"); self.A.email = "other@example.com"; self.A.sign_in(); self.assertEqual((self.A.mgr.state.cursor, self.A.mgr.state.docs), (0, {}))
        self.assertEqual(self.A.mgr.state.device_id, self.A.mgr._client.device_id)

    def test_delete_account_wipes_server_and_local_link(self):
        self.A.add("W"); self.A.sync(); self.A.mgr.delete_account(PW); self.assertFalse(self.A.mgr.signed_in); self.assertEqual(self.A.settings.cloud_email, "")
        self.assertEqual(self.srv.call("POST", "/v1/auth/login", json_body={"email": "a@example.com", "password": PW}).status_code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class ManagerHelpersTests(unittest.TestCase):
    def test_pending_and_conflicts_need_no_network_or_client(self):
        d = Device(DEAD); d.add("W"); self.assertEqual(d.mgr.pending(), 2); self.assertEqual(d.mgr.conflicts(), [])      # launcher settings + the instance
        d.settings.cloud_sync_instances = False; d.settings.cloud_sync_profiles = False; d.settings.cloud_sync_settings = False; self.assertEqual(d.mgr.pending(), 0)


class FirstSyncPolicyTests(unittest.TestCase):
    def test_customised_settings_on_a_new_device_conflict_instead_of_being_overwritten(self):
        with CloudServer() as s:
            a, b = Device(s.url), Device(s.url); a.sign_in(register=True); b.sign_in()
            a.settings.ram_mb = 8192; a.sync(); b.settings.ram_mb = 12288                      # B already customised its settings before ever syncing
            r = b.sync(); self.assertEqual(r.new_conflicts, 1); self.assertEqual(b.settings.ram_mb, 12288)
            b.mgr.resolve("settings/main", "remote"); self.assertEqual(b.settings.ram_mb, 8192)
