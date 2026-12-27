import hashlib, json, os, sqlite3, sys, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_helpers import CloudServer, PW, put_op, del_op


class AuthTests(unittest.TestCase):
    def setUp(self): self.s = CloudServer()
    def tearDown(self): self.s.close()

    def test_health_headers_and_routing_errors(self):
        r = self.s.call("GET", "/v1/health"); self.assertEqual((r.status_code, r.json()["ok"]), (200, True))
        for h, v in (("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store")): self.assertEqual(r.headers[h], v)
        self.assertEqual(self.s.call("GET", "/nope").status_code, 404)
        r = self.s.call("DELETE", "/v1/auth/login"); self.assertEqual((r.status_code, r.headers["Allow"]), (405, "POST"))
        self.assertEqual(self.s.call("GET", "/v1/account").status_code, 401); self.assertEqual(self.s.call("GET", "/v1/account", "bogus").status_code, 401)

    def test_register_login_logout(self):
        tok = self.s.register("Alice@Example.com"); self.assertEqual(self.s.call("GET", "/v1/account", tok).json()["email"], "alice@example.com")
        r = self.s.call("POST", "/v1/auth/login", json_body={"email": "ALICE@example.com", "password": PW}); self.assertEqual(r.status_code, 200)
        tok2 = r.json()["token"]; self.assertNotEqual(tok, tok2)
        self.assertEqual(self.s.call("POST", "/v1/auth/logout", tok2).status_code, 200); self.assertEqual(self.s.call("GET", "/v1/account", tok2).status_code, 401)
        self.assertEqual(self.s.call("GET", "/v1/account", tok).status_code, 200)                     # other sessions unaffected

    def test_validation_and_enumeration_resistance(self):
        self.s.register("a@example.com")
        for body, code in (({"email": "a@example.com", "password": PW}, 409), ({"email": "not-an-email", "password": PW}, 400), ({"email": "b@example.com", "password": "short"}, 400),
                           ({"email": "b@example.com", "password": "aaaaaaaaaaaa"}, 400), ({"email": "b@example.com"}, 400)):
            self.assertEqual(self.s.call("POST", "/v1/auth/register", json_body=body).status_code, code, body)
        bad_pw = self.s.call("POST", "/v1/auth/login", json_body={"email": "a@example.com", "password": "wrong password!!"}); unknown = self.s.call("POST", "/v1/auth/login", json_body={"email": "zzz@example.com", "password": "wrong password!!"})
        self.assertEqual((bad_pw.status_code, bad_pw.json()), (unknown.status_code, unknown.json()))                      # same answer: no e-mail enumeration
        self.assertEqual(self.s.call("POST", "/v1/auth/login", data=b"{bad", headers={"Content-Type": "application/json"}).status_code, 400)

    def test_nothing_sensitive_is_stored_in_the_database_files(self):
        tok = self.s.register("c@example.com", "my-very-secret-passphrase"); self.s.call("POST", "/v1/auth/logout", tok); tok = self.s.register("d@example.com", PW)
        blob = b"".join(p.read_bytes() for p in self.s.data_dir.glob("cloud.sqlite3*"))
        self.assertNotIn(b"my-very-secret-passphrase", blob); self.assertNotIn(tok.encode(), blob); self.assertIn(hashlib.sha256(tok.encode()).hexdigest().encode(), blob)
        row = sqlite3.connect(self.s.data_dir / "cloud.sqlite3").execute("SELECT length(pw_salt), length(pw_hash) FROM users LIMIT 1").fetchone(); self.assertEqual(row, (16, 32))

    def test_account_delete_wipes_everything(self):
        tok = self.s.register(); sha, _ = self.s.put_blob(tok, b"data"); self.s.push(tok, [put_op("settings", "main", {"a": 1})])
        self.assertEqual(self.s.call("DELETE", "/v1/account", tok, {"password": "wrong password!!"}).status_code, 403)
        self.assertEqual(self.s.call("DELETE", "/v1/account", tok, {"password": PW}).status_code, 200)
        self.assertEqual(self.s.call("GET", "/v1/account", tok).status_code, 401); self.assertEqual(self.s.call("POST", "/v1/auth/login", json_body={"email": "a@example.com", "password": PW}).status_code, 401)
        self.assertEqual(list((self.s.data_dir / "blobs").glob("*")), [])
        c = sqlite3.connect(self.s.data_dir / "cloud.sqlite3"); self.assertEqual([c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "docs", "blobs", "tokens")], [0, 0, 0, 0])


class LimitsTests(unittest.TestCase):
    def test_login_rate_limit_and_registration_limits(self):
        with CloudServer(login_max_failures=3) as s:
            s.register("a@example.com")
            for _ in range(3): self.assertEqual(s.call("POST", "/v1/auth/login", json_body={"email": "a@example.com", "password": "wrong password!!"}).status_code, 401)
            r = s.call("POST", "/v1/auth/login", json_body={"email": "a@example.com", "password": PW}); self.assertEqual(r.status_code, 429); self.assertGreater(int(r.headers["Retry-After"]), 0)
        with CloudServer(register_max_per_hour=2) as s:
            s.register("a@example.com"); s.register("b@example.com"); self.assertEqual(s.call("POST", "/v1/auth/register", json_body={"email": "c@example.com", "password": PW}).status_code, 429)
        with CloudServer(allow_registration=False) as s:
            self.assertEqual(s.call("POST", "/v1/auth/register", json_body={"email": "c@example.com", "password": PW}).status_code, 403); self.assertFalse(s.call("GET", "/v1/health").json()["registration"])

    def test_tokens_expire(self):
        now = [1_000_000.0]
        with CloudServer(clock=lambda: now[0], token_days=1) as s:
            tok = s.register(); self.assertEqual(s.call("GET", "/v1/account", tok).status_code, 200)
            now[0] += 86400 + 5; self.assertEqual(s.call("GET", "/v1/account", tok).status_code, 401)

    def test_https_enforcement_and_proxy_trust(self):
        with CloudServer(require_https=True) as s:
            r = s.call("GET", "/v1/health"); self.assertEqual((r.status_code, r.json()["error"]), (403, "https_required"))
            self.assertEqual(s.call("GET", "/v1/health", headers={"X-Forwarded-Proto": "https"}).status_code, 403)          # header ignored: proxy not trusted
        with CloudServer(require_https=True, trust_proxy=True) as s:
            self.assertEqual(s.call("GET", "/v1/health", headers={"X-Forwarded-Proto": "https"}).status_code, 200); self.assertEqual(s.call("GET", "/v1/health", headers={"X-Forwarded-Proto": "http"}).status_code, 403)

    def test_request_size_limits(self):
        with CloudServer(max_json_bytes=2000) as s:
            self.assertEqual(s.call("POST", "/v1/auth/register", data=b"{" + b'"x":"' + b"a" * 5000 + b'"}', headers={"Content-Type": "application/json"}).status_code, 413)


class SyncTests(unittest.TestCase):
    def setUp(self): self.s = CloudServer(); self.t = self.s.register("a@example.com")
    def tearDown(self): self.s.close()

    def test_versions_conflicts_and_idempotent_replay(self):
        r = self.s.push(self.t, [put_op("settings", "main", {"ram": 4096})])[0]; self.assertEqual((r["status"], r["version"]), ("ok", 1))
        r = self.s.push(self.t, [put_op("settings", "main", {"ram": 8192}, 1)])[0]; self.assertEqual((r["status"], r["version"]), ("ok", 2))
        r = self.s.push(self.t, [put_op("settings", "main", {"ram": 2048}, 1)])[0]; self.assertEqual(r["status"], "conflict"); self.assertEqual((r["server"]["version"], r["server"]["data"]), (2, {"ram": 8192}))
        r = self.s.push(self.t, [put_op("settings", "main", {"ram": 8192}, 1)])[0]; self.assertEqual((r["status"], r["version"]), ("ok", 2))        # replay of an op that already succeeded
        self.assertEqual(self.s.push(self.t, [put_op("settings", "new", {"a": 1}, 5)])[0]["status"], "conflict")                                           # claims a version that does not exist

    def test_delete_tombstones_and_changes_feed(self):
        self.s.push(self.t, [put_op("instances", "i1", {"name": "A"}), put_op("instances", "i2", {"name": "B"})])
        self.assertEqual(self.s.push(self.t, [del_op("instances", "i1", 7)])[0]["status"], "conflict")
        self.assertEqual(self.s.push(self.t, [del_op("instances", "i1", 1)])[0]["status"], "ok"); self.assertEqual(self.s.push(self.t, [del_op("instances", "i1", 99)])[0]["status"], "ok")   # already gone
        ch = self.s.call("GET", "/v1/sync/changes?since=0", self.t).json(); docs = {d["id"]: d for d in ch["docs"]}
        self.assertTrue(docs["i1"]["deleted"]); self.assertEqual(docs["i2"]["data"], {"name": "B"}); self.assertEqual(ch["cursor"], max(d["seq"] for d in ch["docs"]))
        self.assertEqual(self.s.call("GET", f"/v1/sync/changes?since={ch['cursor']}", self.t).json()["docs"], [])
        self.s.push(self.t, [put_op("instances", "i2", {"name": "B2"}, 1)]); again = self.s.call("GET", f"/v1/sync/changes?since={ch['cursor']}", self.t).json(); self.assertEqual([d["id"] for d in again["docs"]], ["i2"])

    def test_pagination(self):
        self.s.push(self.t, [put_op("profiles", f"p{i}", {"i": i}) for i in range(7)]); got, cur = [], 0
        while True:
            r = self.s.call("GET", f"/v1/sync/changes?since={cur}&limit=3", self.t).json(); got += [d["id"] for d in r["docs"]]; cur = r["cursor"]
            if not r["more"]: break
        self.assertEqual(got, [f"p{i}" for i in range(7)])

    def test_validation_one_bad_op_does_not_abort_the_batch(self):
        res = self.s.push(self.t, [put_op("settings", "ok", {"a": 1}), put_op("evil", "x", {}), put_op("settings", "../escape", {}), put_op("settings", "big", {"x": "y" * 70_000}),
                                   put_op("settings", "deep", {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": 1}}}}}}}}), {"nonsense": True}, put_op("settings", "good2", {"b": 2})])
        self.assertEqual([r["status"] for r in res], ["ok", "error", "error", "error", "error", "error", "ok"])

    def test_users_are_isolated(self):
        self.s.push(self.t, [put_op("settings", "main", {"secret": "A"})]); sha, _ = self.s.put_blob(self.t, b"private"); b = self.s.register("b@example.com")
        self.assertEqual(self.s.call("GET", "/v1/sync/changes?since=0", b).json()["docs"], [])
        r = self.s.push(b, [put_op("settings", "main", {"x": 1})])[0]; self.assertEqual((r["status"], r["version"]), ("ok", 1))                              # B's own doc, not A's
        self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", b).status_code, 404); self.assertEqual(self.s.call("HEAD", f"/v1/blobs/{sha}", b).status_code, 404)

    def test_concurrent_writers_exactly_one_wins(self):
        self.s.push(self.t, [put_op("settings", "main", {"v": 0})]); out = []
        def writer(i): out.append(self.s.push(self.t, [put_op("settings", "main", {"v": i}, 1)], f"dev{i}")[0]["status"])
        th = [threading.Thread(target=writer, args=(i,)) for i in range(1, 7)]; [x.start() for x in th]; [x.join() for x in th]
        self.assertEqual(sorted(out), ["conflict"] * 5 + ["ok"])

    def test_document_limit(self):
        with CloudServer(max_docs_per_user=3) as s:
            t = s.register(); res = s.push(t, [put_op("profiles", f"p{i}", {}) for i in range(5)]); self.assertEqual([r["status"] for r in res], ["ok"] * 3 + ["error"] * 2)


class BlobAndBackupTests(unittest.TestCase):
    def setUp(self): self.s = CloudServer(quota_bytes=10_000, max_blob_bytes=6_000); self.t = self.s.register("a@example.com")
    def tearDown(self): self.s.close()
    def used(self, t=None): return self.s.call("GET", "/v1/account", t or self.t).json()["used_bytes"]

    def test_upload_download_dedupe_and_usage(self):
        data = os.urandom(3000); sha, r = self.s.put_blob(self.t, data); self.assertEqual((r.status_code, r.json()["existed"]), (201, False))
        self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", self.t).content, data); self.assertEqual(self.s.call("HEAD", f"/v1/blobs/{sha}", self.t).headers["Content-Length"], "3000")
        _, r = self.s.put_blob(self.t, data); self.assertEqual((r.status_code, r.json()["existed"]), (200, True)); self.assertEqual(self.used(), 3000)

    def test_hash_mismatch_and_broken_upload_store_nothing(self):
        r = self.s.call("PUT", "/v1/blobs/" + "0" * 64, self.t, data=b"hello"); self.assertEqual((r.status_code, r.json()["error"]), (400, "hash_mismatch"))
        sha = hashlib.sha256(b"x" * 1000).hexdigest(); self.s.raw("PUT", f"/v1/blobs/{sha}", self.t, b"x" * 400, 1000)
        time.sleep(0.3); self.assertEqual(self.used(), 0); self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", self.t).status_code, 404)
        self.assertEqual(list((self.s.data_dir / "tmp").glob("*")), []); self.assertEqual(self.s.call("PUT", "/v1/blobs/not-a-hash", self.t, data=b"x").status_code, 404)

    def test_quota_and_size_limits(self):
        self.assertEqual(self.s.put_blob(self.t, os.urandom(6000))[1].status_code, 201)
        r = self.s.put_blob(self.t, os.urandom(5000))[1]; self.assertEqual((r.status_code, r.json()["error"]), (413, "quota_exceeded")); self.assertEqual(self.used(), 6000)
        self.assertEqual(self.s.put_blob(self.t, os.urandom(7000))[1].json()["error"], "too_large")
        self.assertEqual(self.s.put_blob(self.t, os.urandom(3000))[1].status_code, 201)

    def _backup(self, sha, name="b", kind="config", t=None): return self.s.call("POST", "/v1/backups", t or self.t, {"name": name, "instance_id": "i1", "kind": kind, "blob_sha256": sha, "meta": {"files": 3}})

    def test_backup_catalogue_and_garbage_collection(self):
        data = os.urandom(2000); sha, _ = self.s.put_blob(self.t, data); b1, b2 = self._backup(sha, "one").json()["id"], self._backup(sha, "two", "world").json()["id"]
        lst = self.s.call("GET", "/v1/backups", self.t).json()["backups"]; self.assertEqual({b["name"] for b in lst}, {"one", "two"}); self.assertEqual(lst[0]["meta"], {"files": 3})
        self.assertEqual(self.s.call("DELETE", f"/v1/backups/{b1}", self.t).status_code, 200); self.assertEqual(self.used(), 2000); self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", self.t).content, data)   # still referenced
        self.assertEqual(self.s.call("DELETE", f"/v1/backups/{b2}", self.t).status_code, 200); self.assertEqual(self.used(), 0); self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", self.t).status_code, 404)

    def test_backup_validation_and_isolation(self):
        sha, _ = self.s.put_blob(self.t, b"abc"); self.assertEqual(self._backup("0" * 64).json()["error"], "unknown_blob"); self.assertEqual(self._backup(sha, kind="hack").status_code, 400)
        self.assertEqual(self._backup(sha, name="\x00\x01").status_code, 400); bid = self._backup(sha).json()["id"]; b = self.s.register("b@example.com")
        self.assertEqual(self._backup(sha, t=b).json()["error"], "unknown_blob"); self.assertEqual(self.s.call("DELETE", f"/v1/backups/{bid}", b).status_code, 404)
        self.assertEqual(self.s.call("GET", "/v1/backups", b).json()["backups"], []); self.assertEqual(self.s.call("GET", f"/v1/blobs/{sha}", self.t).content, b"abc")


if __name__ == "__main__":
    unittest.main(verbosity=2)
