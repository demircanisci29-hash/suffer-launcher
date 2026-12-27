import hashlib, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from apiserver import ApiServer
from suffer.mods.modrinth import Modrinth, USER_AGENT
from suffer.mods.curseforge import CurseForge
from suffer.mods.models import ModFile, ProviderError, pick_best
from suffer.utils.logging_setup import redact


def mr_version(vid, pid, num, date, files=None, deps=(), vtype="release", gv=("1.20.1",), loaders=("fabric",)):
    return {"id": vid, "project_id": pid, "version_number": num, "name": f"v{num}", "date_published": date, "version_type": vtype, "game_versions": list(gv), "loaders": list(loaders),
            "files": files if files is not None else [{"filename": f"{pid}-{num}.jar", "url": f"https://cdn.modrinth.com/{pid}-{num}.jar", "primary": True, "size": 10, "hashes": {"sha1": "a" * 40, "sha512": "b" * 128}}],
            "dependencies": [{"project_id": d[0], "version_id": d[1] if len(d) > 1 else None, "dependency_type": d[2] if len(d) > 2 else "required"} for d in deps]}


class ModrinthTests(unittest.TestCase):
    def setUp(self):
        self.versions = [mr_version("v1", "P", "1.0", "2025-01-01T00:00:00Z"), mr_version("v2", "P", "2.0", "2025-06-01T00:00:00Z", deps=[("DEP", None), ("OPT", None, "optional"), ("BAD", None, "incompatible")]),
                         mr_version("v3", "P", "3.0-beta", "2025-09-01T00:00:00Z", vtype="beta")]
        def h(method, path, q, body, hdrs):
            if path == "/v2/search":
                return 200, {"hits": [{"project_id": "P", "slug": "cool-mod", "title": "Cool Mod", "description": "does things", "author": "alice", "icon_url": "https://cdn.modrinth.com/i.png", "downloads": 1234, "display_categories": ["utility"]}], "total_hits": 57}
            if path == "/v2/project/P/version": return 200, self.versions
            if path == "/v2/project/P": return 200, {"id": "P", "slug": "cool-mod", "title": "Cool Mod", "description": "d", "body": "# long text", "downloads": 5, "categories": ["x"], "icon_url": None}
            if path == "/v2/project/MISSING/version": return 404, {"error": "not_found"}
            if path == "/v2/version_files/update":
                req = json.loads(body); return 200, {h_: mr_version("v2", "P", "2.0", "2025-06-01T00:00:00Z") for h_ in req["hashes"]}
            if path == "/v2/version_files": return 200, {h_: mr_version("v1", "P", "1.0", "2025-01-01T00:00:00Z") for h_ in json.loads(body)["hashes"]}
            return 404, {}
        self.srv = ApiServer(h); self.mr = Modrinth(base=self.srv.base + "/v2")

    def tearDown(self): self.srv.close()

    def test_search_builds_correct_facets_and_user_agent(self):
        r = self.mr.search("cool", "1.20.1", "Fabric", offset=20, limit=500, sort="downloads")
        q = self.srv.sent("/v2/search")[0]; self.assertEqual(json.loads(q[2]["facets"]), [["project_type:mod"], ["versions:1.20.1"], ["categories:fabric"]])
        self.assertEqual((q[2]["query"], q[2]["index"], q[2]["offset"], q[2]["limit"]), ("cool", "downloads", "20", "100"))
        self.assertTrue(q[4]["User-Agent"].startswith("SufferLauncher/")); self.assertNotIn("python-requests", q[4]["User-Agent"])
        p = r.projects[0]; self.assertEqual((p.id, p.title, p.author, p.downloads, r.total, p.url), ("P", "Cool Mod", "alice", 1234, 57, "https://modrinth.com/mod/cool-mod"))

    def test_quilt_searches_fabric_too_and_vanilla_has_no_loader_facet(self):
        self.mr.search("x", "1.20.1", "Quilt"); self.assertEqual(json.loads(self.srv.sent("/v2/search")[-1][2]["facets"])[2], ["categories:quilt", "categories:fabric"])
        self.mr.search("x", "1.20.1", "Vanilla"); self.assertEqual(len(json.loads(self.srv.sent("/v2/search")[-1][2]["facets"])), 2)

    def test_files_and_dependencies_parsed_and_sorted_newest_first(self):
        fs = self.mr.get_files("P", "1.20.1", "fabric"); self.assertEqual([f.version_number for f in fs], ["3.0-beta", "2.0", "1.0"])
        q = self.srv.sent("/v2/project/P/version")[0][2]; self.assertEqual((json.loads(q["game_versions"]), json.loads(q["loaders"])), (["1.20.1"], ["fabric"]))
        v2 = fs[1]; self.assertEqual([(d.project_id, d.kind) for d in v2.dependencies], [("DEP", "required"), ("OPT", "optional"), ("BAD", "incompatible")])
        self.assertTrue(v2.downloadable); self.assertEqual((v2.sha1, v2.filename), ("a" * 40, "P-2.0.jar"))

    def test_best_version_prefers_release_over_newer_beta(self):
        fs = self.mr.get_files("P", "1.20.1", "fabric"); self.assertEqual(pick_best(fs).version_number, "2.0"); self.assertEqual(pick_best([fs[0]]).version_number, "3.0-beta"); self.assertIsNone(pick_best([]))

    def test_non_jar_and_missing_files_ignored(self):
        self.versions[:] = [mr_version("v9", "P", "9", "2025-01-01T00:00:00Z", files=[{"filename": "pack.mrpack", "url": "u", "primary": True, "hashes": {}}])]
        self.assertEqual(self.mr.get_files("P", "1.20.1", "fabric"), [])

    def test_hash_update_lookup_and_identify(self):
        up = self.mr.latest_for_hashes(["h1", "h2"], "1.20.1", "Fabric"); self.assertEqual(set(up), {"h1", "h2"}); self.assertEqual(up["h1"].version_number, "2.0")
        body = json.loads(self.srv.sent("/v2/version_files/update")[0][3]); self.assertEqual((body["algorithm"], body["loaders"], body["game_versions"]), ("sha1", ["fabric"], ["1.20.1"]))
        self.assertEqual(self.mr.identify(["h1"])["h1"].version_number, "1.0"); self.assertEqual(self.mr.latest_for_hashes([], "1.20.1", "Fabric"), {})

    def test_errors_are_readable(self):
        with self.assertRaises(ProviderError) as cm: self.mr.get_files("MISSING")
        self.assertIn("not found", str(cm.exception).lower())
        with self.assertRaises(ProviderError) as cm: Modrinth(base="http://127.0.0.1:1/v2").search("x")
        self.assertIn("connection", str(cm.exception).lower())

    def test_retries_once_on_429_with_retry_after(self):
        calls = {"n": 0}
        def h(m, p, q, b, hd):
            calls["n"] += 1
            return (429, {}, {"Retry-After": "0"}) if calls["n"] == 1 else (200, {"hits": [], "total_hits": 0})
        s = ApiServer(h)
        try: Modrinth(base=s.base).search("x"); self.assertEqual(calls["n"], 2)
        finally: s.close()


KEY = "CF-SECRET-API-KEY-0123456789"


def cf_file(fid, mod, name, date, url="https://edge.forgecdn.net/files/x.jar", rel=1, deps=(), gv=("1.20.1", "Fabric")):
    return {"id": fid, "modId": mod, "displayName": name, "fileName": f"{name}.jar", "downloadUrl": url, "fileLength": 99, "fileDate": date, "releaseType": rel,
            "hashes": [{"value": "c" * 40, "algo": 1}, {"value": "d" * 32, "algo": 2}], "gameVersions": list(gv), "dependencies": [{"modId": d[0], "relationType": d[1]} for d in deps]}


class CurseForgeTests(unittest.TestCase):
    def setUp(self):
        def h(method, path, q, body, hdrs):
            if hdrs.get("x-api-key") != KEY: return 403, {}
            if path == "/v1/mods/search":
                return 200, {"data": [{"id": 10, "name": "CF Mod", "slug": "cf-mod", "summary": "s", "authors": [{"name": "bob"}], "downloadCount": 9, "logo": {"thumbnailUrl": "https://media.forgecdn.net/t.png"}, "links": {"websiteUrl": "https://www.curseforge.com/minecraft/mc-mods/cf-mod"}, "categories": [{"name": "Tech"}]}], "pagination": {"totalCount": 3}}
            if path == "/v1/mods/10": return 200, {"data": {"id": 10, "name": "CF Mod", "links": {"websiteUrl": "https://www.curseforge.com/minecraft/mc-mods/cf-mod"}}}
            if path == "/v1/mods/10/files":
                return 200, {"data": [cf_file(1, 10, "old", "2025-01-01T00:00:00Z"), cf_file(2, 10, "new", "2025-06-01T00:00:00Z", deps=[(7, 3), (8, 2), (9, 5), (6, 1)]),
                                      cf_file(3, 10, "restricted", "2025-07-01T00:00:00Z", url=None), {**cf_file(4, 10, "x", "2025-02-01T00:00:00Z"), "fileName": "pack.zip"}]}
            return 404, {}
        self.srv = ApiServer(h); self.cf = CurseForge(KEY, base=self.srv.base + "/v1")

    def tearDown(self): self.srv.close()

    def test_search_params_and_mapping(self):
        r = self.cf.search("cf", "1.20.1", "Fabric", offset=40, limit=999, sort="downloads"); q = self.srv.sent("/v1/mods/search")[0][2]
        self.assertEqual((q["gameId"], q["classId"], q["gameVersion"], q["modLoaderType"], q["pageSize"], q["index"], q["sortField"]), ("432", "6", "1.20.1", "4", "50", "40", "6"))
        p = r.projects[0]; self.assertEqual((p.id, p.title, p.author, p.categories, r.total), ("10", "CF Mod", "bob", ["Tech"], 3))

    def test_files_mapping_relations_hashes_and_restricted(self):
        fs = self.cf.get_files("10", "1.20.1", "Fabric"); self.assertEqual([f.version_id for f in fs], ["3", "2", "1"])             # pack.zip dropped, newest first
        f = {x.version_id: x for x in fs}
        self.assertEqual((f["2"].sha1, f["2"].channel, f["2"].loaders, f["2"].game_versions), ("c" * 40, "release", ["fabric"], ["1.20.1"]))
        self.assertEqual([(d.project_id, d.kind) for d in f["2"].dependencies], [("7", "required"), ("8", "optional"), ("9", "incompatible"), ("6", "embedded")])
        self.assertFalse(f["3"].downloadable); self.assertEqual(f["3"].website_url, "https://www.curseforge.com/minecraft/mc-mods/cf-mod")  # never worked around

    def test_key_sent_in_header_only_and_never_in_errors_or_logs(self):
        self.cf.search("x"); req = self.srv.requests[-1]; self.assertEqual(req[4]["x-api-key"], KEY); self.assertNotIn(KEY, req[1] + json.dumps(req[2]))
        self.assertNotIn(KEY, redact(f"debug: key is {KEY}"))
        with self.assertRaises(ProviderError) as cm: CurseForge("wrong-key-123456789", base=self.srv.base + "/v1").search("x")
        self.assertNotIn("wrong-key", str(cm.exception)); self.assertIn("rejected", str(cm.exception))

    def test_no_key_sends_nothing(self):
        n = len(self.srv.requests)
        with self.assertRaises(ProviderError) as cm: CurseForge("", base=self.srv.base + "/v1").search("x")
        self.assertIn("API key", str(cm.exception)); self.assertEqual(len(self.srv.requests), n)


if __name__ == "__main__":
    unittest.main(verbosity=2)
