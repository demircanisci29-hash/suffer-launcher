import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import FixtureServer, sha1
from suffer.core.modsets import ModSetManager
from suffer.downloads.engine import Downloader, DownloadError
from suffer.mods.manager import ModManager, UrlPolicy, sanitize_filename
from suffer.mods.models import Dependency, ModFile, ProviderError
from suffer.mods.registry import ModRegistry


class FakeProvider:
    def __init__(self, source="modrinth"):
        self.source, self.projects, self.versions, self.hash_latest, self.hash_ident = source, {}, {}, {}, {}
    def get_files(self, pid, mc="", loader="", **kw):
        if pid not in self.projects: raise ProviderError("not found")
        return list(self.projects[pid])
    def get_version(self, vid): return self.versions.get(vid)
    def latest_for_hashes(self, hashes, mc, loader): return {h: self.hash_latest[h] for h in hashes if h in self.hash_latest}
    def identify(self, hashes): return {h: self.hash_ident[h] for h in hashes if h in self.hash_ident}


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = FixtureServer().__enter__(); self.tmp = Path(tempfile.mkdtemp()); self.inst = self.tmp / "inst"; (self.inst / "mods").mkdir(parents=True)
        self.prov = FakeProvider(); self.policy = UrlPolicy({"modrinth": ("127.0.0.1",), "curseforge": ("127.0.0.1",)}, require_https=False)
        self.mgr = self._mgr({"modrinth": self.prov})

    def _mgr(self, providers): return ModManager(providers, Downloader(backoff=0.01), self.inst, "1.20.1", "Fabric", "1.20.1-fabric", self.policy)
    def tearDown(self): self.srv.__exit__()

    def mf(self, pid, num="1.0", content=None, date="2025-01-01T00:00:00Z", deps=(), channel="release", downloadable=True, fname=None, source="modrinth", vid=None):
        content = content or f"{pid}-{num}".encode(); name = fname or f"{pid}-{num}.jar"
        url = self.srv.add(f"/dl/{name}", content) if downloadable else None
        f = ModFile(source, pid, vid or f"{pid}-v{num}", num, name, url, sha1(content), "", len(content), ["1.20.1"], ["fabric"],
                    [Dependency(*d) if isinstance(d, tuple) else d for d in deps], channel, date, "https://site/" + pid, name=pid.upper())
        self.prov.projects.setdefault(pid, []).insert(0, f); self.prov.versions[f.version_id] = f; return f

    def live(self): return sorted(p.name for p in (self.inst / "mods").iterdir() if p.is_file())


class PlanTests(Base):
    def test_transitive_required_dependencies_optional_and_incompatible(self):
        self.mf("c"); self.mf("b", deps=[("c",)]); self.mf("opt"); self.mf("bad")
        self.mgr.registry.record("bad-1.0.jar", source="modrinth", project_id="bad", explicit=True)
        self.mf("a", deps=[("b",), ("opt", "", "optional"), ("bad", "", "incompatible")])
        plan = self.mgr.plan_install("modrinth", "a")
        self.assertEqual([(i.file.project_id, i.role) for i in plan.items], [("a", "mod"), ("b", "dependency"), ("c", "dependency")])
        self.assertEqual([d.project_id for d in plan.optional], ["opt"]); self.assertTrue(any("incompatible" in w for w in plan.warnings)); self.assertTrue(plan.can_install)

    def test_dependency_cycle_terminates(self):
        self.mf("a", deps=[("b",)]); self.mf("b", deps=[("a",)])
        self.assertEqual(sorted(i.file.project_id for i in self.mgr.plan_install("modrinth", "a").items), ["a", "b"])

    def test_already_installed_dependency_is_skipped(self):
        self.mf("b"); self.mf("a", deps=[("b",)]); self.mgr.registry.record("b-1.0.jar", source="modrinth", project_id="b", explicit=True)
        self.assertEqual([i.file.project_id for i in self.mgr.plan_install("modrinth", "a").items], ["a"])

    def test_pinned_dependency_version_is_used_when_compatible(self):
        self.mf("b", "1.0", date="2025-01-01T00:00:00Z"); old = self.mf("b", "0.9", date="2024-01-01T00:00:00Z", vid="b-pinned")
        self.mf("a", deps=[("b", "b-pinned")]); plan = self.mgr.plan_install("modrinth", "a")
        self.assertEqual([i.file.version_number for i in plan.items if i.file.project_id == "b"], ["0.9"])

    def test_blocked_when_dependency_restricted_or_missing_for_version(self):
        self.mf("r", downloadable=False); self.mf("a", deps=[("r",)]); p = self.mgr.plan_install("modrinth", "a")
        self.assertFalse(p.can_install); self.assertIn("does not allow downloads", p.blocked[0][1]); self.assertEqual(p.blocked[0][2], "https://site/r")
        self.mf("a2", deps=[("ghost",)]); self.prov.projects["ghost"] = []
        p = self.mgr.plan_install("modrinth", "a2"); self.assertFalse(p.can_install); self.assertIn("No version", p.blocked[0][1])

    def test_restricted_main_file_is_blocked_never_downloaded(self):
        self.mf("r", downloadable=False); p = self.mgr.plan_install("modrinth", "r"); self.assertEqual((p.items, len(p.blocked)), ([], 1))
        with self.assertRaises(ProviderError): self.mgr.execute(p)

    def test_prerelease_only_warns(self):
        self.mf("a", channel="beta"); p = self.mgr.plan_install("modrinth", "a", allow_prerelease=True); self.assertTrue(any("beta" in w for w in p.warnings)); self.assertTrue(p.can_install)

    def test_already_installed_and_name_collision(self):
        self.mf("a"); self.mgr.execute(self.mgr.plan_install("modrinth", "a")); p = self.mgr.plan_install("modrinth", "a"); self.assertEqual(p.items, []); self.assertTrue(any("Already installed" in w for w in p.warnings))
        (self.inst / "mods" / "z-1.0.jar").write_bytes(b"mine"); self.mf("z"); p = self.mgr.plan_install("modrinth", "z"); self.assertFalse(p.can_install); self.assertIn("already exists", p.blocked[0][1])


class InstallTests(Base):
    def test_install_records_registry_history_and_marks_dependencies(self):
        self.mf("lib"); self.mf("a", deps=[("lib",)]); events = []
        done = self.mgr.execute(self.mgr.plan_install("modrinth", "a"), events.append)
        self.assertEqual(self.live(), ["a-1.0.jar", "lib-1.0.jar"]); self.assertEqual(sorted(done), self.live())
        reg = self.mgr.registry.all(); self.assertTrue(reg["a-1.0.jar"]["explicit"]); self.assertFalse(reg["lib-1.0.jar"]["explicit"]); self.assertEqual(reg["lib-1.0.jar"]["required_by"], ["a-1.0.jar"])
        self.assertEqual(ModSetManager(self.inst).dependencies(), {"lib-1.0.jar"})
        h = self.mgr.registry.history(); self.assertEqual({(e["event"], e["name"]) for e in h}, {("install", "A"), ("install", "LIB")}); self.assertTrue(events and events[-1].files_done == 2)

    def test_installs_into_the_instances_own_mod_set(self):
        (self.inst / "mods" / "other.jar").write_bytes(b"o"); ModSetManager(self.inst).activate("1.19.4-fabric")          # live folder currently belongs to another version
        self.mf("a"); self.mgr.execute(self.mgr.plan_install("modrinth", "a"))
        self.assertEqual(self.live(), ["a-1.0.jar"]); self.assertTrue((self.inst / "mod-sets/1.19.4-fabric/mods/other.jar").is_file()); self.assertEqual(ModSetManager(self.inst).active_key(), "1.20.1-fabric")

    def test_tampered_download_installs_nothing(self):
        self.mf("lib"); f = self.mf("a", deps=[("lib",)]); self.srv.add("/dl/a-1.0.jar", b"EVIL different bytes")
        with self.assertRaises(DownloadError): self.mgr.execute(self.mgr.plan_install("modrinth", "a"))
        self.assertEqual(self.live(), []); self.assertEqual(self.mgr.registry.all(), {}); self.assertEqual(self.mgr.registry.history(), [])        # even the good dependency was rolled back
        self.assertEqual([p.name for p in (self.inst / "mods").glob("*.part")], [])

    def test_unsafe_names_hosts_and_schemes_are_refused(self):
        for bad in ("../evil.jar", "a/b.jar", "C:\\x.jar", ".hidden.jar", "x.exe", "a" * 200 + ".jar", ""):
            with self.assertRaises(ProviderError): sanitize_filename(bad)
        self.assertEqual(sanitize_filename("Cool-Mod_1.2+mc1.20 (fabric).jar"), "Cool-Mod_1.2+mc1.20 (fabric).jar")
        f = self.mf("a"); f.url = "http://evil.example/a.jar"
        with self.assertRaises(ProviderError): self.mgr.execute(self.mgr.plan_install("modrinth", "a", f))
        strict = UrlPolicy(require_https=True)
        with self.assertRaises(ProviderError): strict.check("modrinth", "http://cdn.modrinth.com/x.jar")
        with self.assertRaises(ProviderError): strict.check("modrinth", "https://cdn.modrinth.com.evil.io/x.jar")
        strict.check("modrinth", "https://cdn.modrinth.com/data/x.jar"); strict.check("curseforge", "https://edge.forgecdn.net/files/1/x.jar")
        g = self.mf("n", fname="x.jar"); g.filename = "../../escape.jar"
        with self.assertRaises(ProviderError): self.mgr.execute(self.mgr.plan_install("modrinth", "n", g))
        self.assertFalse((self.tmp / "escape.jar").exists())

    def test_uninstall_reports_orphaned_dependencies(self):
        self.mf("lib"); self.mf("shared"); self.mf("a", deps=[("lib",), ("shared",)]); self.mf("b", deps=[("shared",)])
        self.mgr.execute(self.mgr.plan_install("modrinth", "a")); self.mgr.execute(self.mgr.plan_install("modrinth", "b"))
        self.assertEqual(self.mgr.uninstall("a-1.0.jar"), ["lib-1.0.jar"])                  # shared is still needed by b
        self.assertEqual(self.mgr.remove_orphans(), ["lib-1.0.jar"]); self.assertEqual(self.live(), ["b-1.0.jar", "shared-1.0.jar"])
        self.assertEqual(self.mgr.uninstall("b-1.0.jar"), ["shared-1.0.jar"]); self.assertEqual(ModSetManager(self.inst).dependencies() - {"shared-1.0.jar"}, set())
        self.assertIn("remove", {e["event"] for e in self.mgr.registry.history()})

    def test_manually_deleted_files_are_pruned_from_registry(self):
        self.mf("a"); self.mgr.execute(self.mgr.plan_install("modrinth", "a")); (self.inst / "mods" / "a-1.0.jar").unlink(); self.mgr.check_updates(); self.assertEqual(self.mgr.registry.all(), {})


class UpdateTests(Base):
    def test_update_found_for_manually_added_jar_and_applied(self):
        old = b"old-content"; (self.inst / "mods" / "cool-0.9.jar").write_bytes(old)
        cur = self.mf("cool", "0.9", old, "2025-01-01T00:00:00Z"); new = self.mf("cool", "1.0", b"new-content", "2025-06-01T00:00:00Z")
        self.prov.hash_latest[sha1(old)] = new; self.prov.hash_ident[sha1(old)] = cur
        ups = self.mgr.check_updates(); self.assertEqual([(u.filename, u.current_version, u.new_file.version_number) for u in ups], [("cool-0.9.jar", "0.9", "1.0")])
        self.mgr.execute(self.mgr.plan_update(ups[0])); self.assertEqual(self.live(), ["cool-1.0.jar"]); self.assertEqual(self.mgr.registry.get("cool-1.0.jar")["version_number"], "1.0")
        self.assertIsNone(self.mgr.registry.get("cool-0.9.jar")); self.assertEqual(self.mgr.registry.history()[0]["event"], "update")

    def test_no_update_when_latest_or_only_prerelease(self):
        c = b"same"; (self.inst / "mods" / "a.jar").write_bytes(c); cur = self.mf("a", "1.0", c); self.prov.hash_latest[sha1(c)] = cur
        self.assertEqual(self.mgr.check_updates(), [])
        beta = self.mf("a", "2.0-beta", b"beta", "2025-09-01T00:00:00Z", channel="beta"); self.prov.hash_latest[sha1(c)] = beta
        self.assertEqual(self.mgr.check_updates(), []); self.assertEqual(len(self.mgr.check_updates(allow_prerelease=True)), 1)

    def test_failed_update_keeps_the_old_file(self):
        old = b"old"; (self.inst / "mods" / "a-1.jar").write_bytes(old); cur = self.mf("a", "1", old); new = self.mf("a", "2", b"new", "2025-06-01T00:00:00Z")
        self.prov.hash_latest[sha1(old)] = new; self.prov.hash_ident[sha1(old)] = cur; u = self.mgr.check_updates()[0]
        self.srv.add("/dl/a-2.jar", b"corrupt")
        with self.assertRaises(DownloadError): self.mgr.execute(self.mgr.plan_update(u))
        self.assertEqual(self.live(), ["a-1.jar"]); self.assertEqual((self.inst / "mods" / "a-1.jar").read_bytes(), old)

    def test_disabled_mod_stays_disabled_after_update(self):
        old = b"old"; (self.inst / "mods" / "a-1.jar.disabled").write_bytes(old); cur = self.mf("a", "1", old); new = self.mf("a", "2", b"new", "2025-06-01T00:00:00Z")
        self.prov.hash_latest[sha1(old)] = new; self.prov.hash_ident[sha1(old)] = cur
        self.mgr.execute(self.mgr.plan_update(self.mgr.check_updates()[0])); self.assertEqual(self.live(), ["a-2.jar.disabled"])

    def test_update_pulls_new_required_dependency(self):
        old = b"old"; (self.inst / "mods" / "a-1.jar").write_bytes(old); cur = self.mf("a", "1", old); self.mf("newlib")
        new = self.mf("a", "2", b"new", "2025-06-01T00:00:00Z", deps=[("newlib",)]); self.prov.hash_latest[sha1(old)] = new; self.prov.hash_ident[sha1(old)] = cur
        plan = self.mgr.plan_update(self.mgr.check_updates()[0]); self.assertEqual([i.role for i in plan.items], ["update", "dependency"])
        self.mgr.execute(plan); self.assertEqual(self.live(), ["a-2.jar", "newlib-1.0.jar"])

    def test_curseforge_updates_use_the_registry(self):
        cf = FakeProvider("curseforge"); self.mgr = self._mgr({"curseforge": cf})
        a1 = ModFile("curseforge", "10", "1", "1.0", "cfmod-1.jar", self.srv.add("/dl/cfmod-1.jar", b"v1"), sha1(b"v1"), "", 2, ["1.20.1"], ["fabric"], [], "release", "2025-01-01T00:00:00Z")
        a2 = ModFile("curseforge", "10", "2", "2.0", "cfmod-2.jar", self.srv.add("/dl/cfmod-2.jar", b"v2"), sha1(b"v2"), "", 2, ["1.20.1"], ["fabric"], [], "release", "2025-06-01T00:00:00Z")
        cf.projects["10"] = [a2, a1]; self.mgr.execute(self.mgr.plan_install("curseforge", "10", a1)); self.assertEqual(self.live(), ["cfmod-1.jar"])
        u = self.mgr.check_updates(); self.assertEqual([(x.filename, x.new_file.version_number) for x in u], [("cfmod-1.jar", "2.0")])
        self.mgr.execute(self.mgr.plan_update(u[0])); self.assertEqual(self.live(), ["cfmod-2.jar"])
        a3 = ModFile("curseforge", "10", "3", "3.0", "cfmod-3.jar", None, "", "", 2, ["1.20.1"], ["fabric"], [], "release", "2025-09-01T00:00:00Z", "https://cf/page")
        cf.projects["10"] = [a3, a2, a1]; self.assertEqual(self.mgr.check_updates(), [])                                   # restricted new file is not offered as an update


class RegistryTests(unittest.TestCase):
    def test_history_is_capped_and_newest_first_and_survives_corruption(self):
        r = ModRegistry(Path(tempfile.mkdtemp()))
        for i in range(520): r.add_history("install", f"m{i}")
        h = r.history(1000); self.assertEqual((len(h), h[0]["name"]), (500, "m519"))
        r.reg_file.write_text("{garbage"); self.assertEqual(r.all(), {}); r.record("x.jar", source="s", project_id="p"); self.assertIn("x.jar", r.all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
