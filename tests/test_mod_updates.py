"""Updating or installing mods must never lose a mod, mix loaders or add a second copy of a mod.

The store in these tests answers like Modrinth: it knows which loader every version is for and returns the newest one that fits."""
import json, os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mod_manager as base
from helpers import make_zip, sha1
from suffer.core.modsets import ModSetManager
from suffer.downloads.engine import Downloader, DownloadError
from suffer.mods.manager import ModManager
from suffer.mods.models import ProviderError, loader_filter

JAN, JUN, DEC = (f"2025-{m}-01T00:00:00Z" for m in ("01", "06", "12"))
META = {"fabric": lambda i: {"fabric.mod.json": json.dumps({"schemaVersion": 1, "id": i, "version": "1", "name": i}).encode()},
        "neoforge": lambda i: {"META-INF/neoforge.mods.toml": f'[[mods]]\nmodId="{i}"\nversion="1"\n'.encode()}, "": lambda i: {},
        "forge": lambda i: {"META-INF/mods.toml": f'[[mods]]\nmodId="{i}"\nversion="1"\n'.encode()}}


class Store(base.FakeProvider):
    def __init__(self, source="modrinth"):
        super().__init__(source); self.asked = []

    def get_files(self, pid, mc="", loader="", **kw):
        want = set(loader_filter(loader)) if loader else set()
        return sorted((f for f in super().get_files(pid) if not want or want & set(f.loaders)), key=lambda f: f.published, reverse=True)

    def latest_for_hashes(self, hashes, mc, loader):
        self.asked.append(loader); found = {h: self.get_files(self.hash_ident[h].project_id, mc, loader) for h in hashes if h in self.hash_ident}
        return {h: fs[0] for h, fs in found.items() if fs}


class StoreTest(base.Base):
    LOADER = "Fabric"

    def setUp(self):
        super().setUp(); self.prov = Store(); self.mgr = self.manager()

    def manager(self, loader="", **providers):
        loader = loader or self.LOADER
        return ModManager(providers or {"modrinth": self.prov}, Downloader(backoff=.001, retries=1), self.inst, "1.20.1", loader, f"1.20.1-{loader.lower()}", self.policy)

    def version(self, pid, num, loader="fabric", date=JAN, fname=None, deps=(), meta=None, **kw):
        """A version in the store: a real jar with the metadata of its loader."""
        content = make_zip({**META[loader if meta is None else meta](pid), "build.txt": f"{pid} {num} {loader}".encode()})
        f = self.mf(pid, num, content, date, deps, fname=fname or f"{pid}-{loader}-{num}.jar", vid=f"{pid}-{loader}-{num}", **kw); f.loaders = [loader]
        self.prov.hash_ident[f.sha1] = f; f.content = content
        return f

    def add(self, f, name=""):
        """The user copies the file into the folder, the launcher knows nothing about it."""
        (self.inst / "mods" / (name or f.filename)).write_bytes(f.content); return f

    def update_all(self, mgr=None):
        mgr = mgr or self.mgr
        for u in mgr.check_updates(): mgr.execute(mgr.plan_update(u))

    def holds(self, name, f): self.assertEqual(sha1((self.inst / "mods" / name).read_bytes()), f.sha1, name)


class SameNameTests(StoreTest):
    """Many authors never change the file name. The launcher took the file it had just downloaded for the old version and deleted it."""

    def pair(self, **kw): return self.add(self.version("zoom", "1", fname="zoom.jar"), kw.pop("name", "")), self.version("zoom", "2", date=JUN, fname="zoom.jar", **kw)

    def test_mod_is_kept_and_new(self):
        _, new = self.pair(); self.update_all(); self.assertEqual(self.live(), ["zoom.jar"]); self.holds("zoom.jar", new)
        self.assertEqual(self.mgr.registry.get("zoom.jar")["version_number"], "2"); self.assertEqual([h["event"] for h in self.mgr.registry.history()], ["update"])
        self.assertEqual(self.mgr.check_updates(), [])

    def test_disabled_mod_is_kept_and_stays_disabled(self):
        _, new = self.pair(name="zoom.jar.disabled"); self.update_all(); self.assertEqual(self.live(), ["zoom.jar.disabled"]); self.holds("zoom.jar.disabled", new)

    def test_name_that_differs_only_in_upper_and_lower_case(self):                     # the same file on Windows, another one on Linux
        for old_name, new_name in (("Zoom.jar", "zoom.jar"), ("Zoom.jar.disabled", "zoom.jar.disabled")):
            with self.subTest(old_name):
                for p in (self.inst / "mods").iterdir(): p.unlink()
                _, new = self.pair(name=old_name); self.update_all(); self.assertEqual(self.live(), [new_name]); self.holds(new_name, new)

    def test_failed_download_changes_nothing(self):
        for name in ("zoom.jar", "zoom.jar.disabled"):
            with self.subTest(name):
                for p in (self.inst / "mods").iterdir(): p.unlink()
                old, new = self.pair(name=name); self.srv.add("/dl/zoom.jar", b"x" * len(new.content))
                with self.assertRaises(DownloadError): self.update_all()
                self.assertEqual(self.live(), [name]); self.holds(name, old); self.assertIsNone(self.mgr.registry.get("zoom.jar"))

    def test_failed_dependency_changes_nothing(self):
        old, _ = self.pair(deps=[("lib",)]); lib = self.version("lib", "1"); self.srv.add(f"/dl/{lib.filename}", b"x" * len(lib.content))
        with self.assertRaises(DownloadError): self.update_all()
        self.assertEqual(self.live(), ["zoom.jar"]); self.holds("zoom.jar", old)

    def test_updating_a_disabled_copy_leaves_the_enabled_one_alone(self):
        _, new = self.pair(name="zoom.jar.disabled"); self.add(new); self.update_all(); self.assertEqual(self.live(), ["zoom.jar"]); self.holds("zoom.jar", new)

    def test_disabled_copy_is_kept_when_the_enabled_one_is_updated(self):
        mine = self.add(self.version("zoom", "0", fname="zoom.jar", date="2024-01-01T00:00:00Z"), "zoom.jar.disabled"); _, new = self.pair()
        u = next(u for u in self.mgr.check_updates() if u.filename == "zoom.jar"); self.mgr.execute(self.mgr.plan_update(u))
        self.assertEqual(self.live(), ["zoom.jar", "zoom.jar.disabled"]); self.holds("zoom.jar", new); self.holds("zoom.jar.disabled", mine)

    def test_dependency_stays_a_dependency(self):
        self.version("lib", "1", fname="lib.jar"); self.version("a", "1", deps=[("lib",)]); self.mgr.execute(self.mgr.plan_install("modrinth", "a"))
        new = self.version("lib", "2", date=JUN, fname="lib.jar"); self.update_all(); self.holds("lib.jar", new)
        self.assertEqual(self.mgr.registry.get("lib.jar")["required_by"], ["a-fabric-1.jar"]); self.assertEqual(ModSetManager(self.inst).dependencies(), {"lib.jar"}); self.assertEqual(self.mgr.registry.orphans(), [])

    def locked(self, times, name="zoom.jar"):
        real, left = os.replace, [times]
        def replace(src, dst):
            if Path(dst).name == name and ".part" not in str(src) and left[0]: left[0] -= 1; raise PermissionError(13, "in use")
            return real(src, dst)
        return mock.patch("os.replace", replace)

    def test_file_that_is_open_for_a_moment(self):
        _, new = self.pair()
        with self.locked(3): self.update_all()
        self.assertEqual(self.live(), ["zoom.jar"]); self.holds("zoom.jar", new)

    def test_file_that_stays_open_is_reported_and_kept(self):
        old, _ = self.pair()
        with self.locked(10 ** 6), self.assertRaisesRegex(ProviderError, "zoom.jar.*in use"): self.update_all()
        self.assertEqual(self.live(), ["zoom.jar"]); self.holds("zoom.jar", old); self.assertIsNone(self.mgr.registry.get("zoom.jar"))


    def test_old_version_is_removed_only_when_everything_else_worked(self):
        old = self.add(self.version("a", "1")); self.version("a", "2", date=JUN, deps=[("lib",)]); self.version("lib", "1", fname="lib.jar"); (self.inst / "mods" / "lib.jar").write_bytes(b"my own build")
        with self.locked(10 ** 6, "lib.jar"), self.assertRaisesRegex(ProviderError, "lib.jar is in use"): self.update_all()
        self.assertEqual(self.live(), ["a-fabric-1.jar", "lib.jar"]); self.holds("a-fabric-1.jar", old); self.assertEqual((self.inst / "mods" / "lib.jar").read_bytes(), b"my own build")


class LoaderTests(StoreTest):
    """A Vanilla instance has no loader. The newest file of any loader was taken: a Fabric mod was "updated" to its NeoForge build."""
    LOADER = "Vanilla"

    def test_update_stays_with_the_loader_of_the_mod(self):
        self.add(self.version("iris", "1")); self.version("iris", "2", date=JUN); self.version("iris", "2", "neoforge", DEC)
        self.add(self.version("jade", "1", "neoforge")); self.version("jade", "2", "neoforge", JUN); self.version("jade", "2", "fabric", DEC)
        self.update_all(); self.assertEqual(self.live(), ["iris-fabric-2.jar", "jade-neoforge-2.jar"])

    def test_no_update_if_only_another_loader_has_one(self):
        self.add(self.version("fps", "1")); self.version("fps", "1", "neoforge", DEC); self.assertEqual(self.mgr.check_updates(), [])

    def test_dependencies_of_an_update_are_for_the_same_loader(self):
        self.add(self.version("iris", "1")); self.version("iris", "2", date=JUN, deps=[("sodium",)]); self.version("sodium", "1"); self.version("sodium", "1", "neoforge", DEC)
        self.update_all(); self.assertEqual(self.live(), ["iris-fabric-2.jar", "sodium-fabric-1.jar"])

    def test_jar_without_metadata_uses_the_loader_the_store_knows(self):
        self.add(self.version("odd", "1", meta="")); self.version("odd", "2", date=JUN); self.version("odd", "2", "neoforge", DEC)
        self.update_all(); self.assertEqual(self.live(), ["odd-fabric-2.jar"])

    def test_store_is_right_if_the_jar_disagrees(self):                                    # NeoForge for 1.20.1 still used the metadata file of Forge
        self.add(self.version("old", "1", "neoforge", meta="forge")); self.version("old", "2", "neoforge", JUN); self.version("old", "2", "forge", DEC)
        self.update_all(); self.assertEqual(self.live(), ["old-neoforge-2.jar"])

    def test_curseforge(self):
        cf = Store("curseforge"); mgr = self.manager(curseforge=cf); kw = {"source": "curseforge"}
        old = self.version("10", "1", **kw); self.version("10", "2", date=JUN, **kw); self.version("10", "2", "neoforge", DEC, **kw); cf.projects = self.prov.projects
        mgr.execute(mgr.plan_install("curseforge", "10", old)); self.update_all(mgr); self.assertEqual(self.live(), ["10-fabric-2.jar"])

    def test_other_instances_ask_once_for_their_own_loader(self):
        self.mgr = self.manager("Fabric"); self.add(self.version("a", "1")); self.add(self.version("b", "1", "neoforge")); self.mgr.check_updates(); self.assertEqual(self.prov.asked, ["Fabric"])

    def test_store_follows_the_mods_that_are_there(self):
        self.add(self.version("a", "1")); self.version("iris", "2", deps=[("sodium",)]); self.version("iris", "2", "neoforge", DEC); self.version("sodium", "1"); self.version("sodium", "1", "neoforge", DEC)
        plan = self.mgr.plan_install("modrinth", "iris"); self.assertEqual([i.file.filename for i in plan.items], ["iris-fabric-2.jar", "sodium-fabric-1.jar"])
        self.assertTrue(any("Vanilla" in w and "Fabric" in w for w in plan.warnings), plan.warnings); self.assertTrue(plan.can_install)

    def test_store_in_an_empty_instance_takes_dependencies_for_the_chosen_file(self):
        mine = self.version("iris", "2", deps=[("sodium",)]); self.version("iris", "2", "neoforge", DEC, deps=[("sodium",)]); self.version("sodium", "1"); self.version("sodium", "1", "neoforge", DEC)
        self.assertEqual([i.file.filename for i in self.mgr.plan_install("modrinth", "iris", mine).items], ["iris-fabric-2.jar", "sodium-fabric-1.jar"])
        plan = self.mgr.plan_install("modrinth", "iris"); self.assertEqual([i.file.filename for i in plan.items], ["iris-neoforge-2.jar", "sodium-neoforge-1.jar"]); self.assertIn("NeoForge", plan.warnings[0])

    def test_mod_that_exists_only_for_another_loader(self):
        self.add(self.version("a", "1")); self.version("jei", "1", "neoforge"); plan = self.mgr.plan_install("modrinth", "jei")
        self.assertEqual([i.file.filename for i in plan.items], ["jei-neoforge-1.jar"]); self.assertIn("NeoForge", plan.warnings[0])

    def test_pinned_dependency_for_another_loader_is_replaced_by_the_right_one(self):
        self.version("lib", "1"); wrong = self.version("lib", "1", "neoforge"); mgr = self.manager("Fabric")
        for n, dep in enumerate((("lib", wrong.version_id), ("", wrong.version_id))):
            with self.subTest(dep):
                self.version(f"a{n}", "1", deps=[dep]); self.assertEqual([i.file.filename for i in mgr.plan_install("modrinth", f"a{n}").items], [f"a{n}-fabric-1.jar", "lib-fabric-1.jar"])

    def test_no_warning_in_an_instance_with_a_loader(self):
        self.version("a", "1"); self.assertEqual(self.manager("Fabric").plan_install("modrinth", "a").warnings, [])


class AddedByHandTests(StoreTest):
    """Files the user copied into the folder are not in the registry, so a dependency was installed next to the copy that was already there."""

    def test_dependency_is_not_installed_twice(self):
        self.add(self.version("api", "1")); self.version("api", "2", date=JUN); self.version("iris", "1", deps=[("api",)])
        self.mgr.execute(self.mgr.plan_install("modrinth", "iris")); self.assertEqual(self.live(), ["api-fabric-1.jar", "iris-fabric-1.jar"])

    def test_update_brings_no_second_copy(self):
        self.add(self.version("api", "1")); self.version("api", "2", date=JUN); self.add(self.version("iris", "1")); self.version("iris", "2", date=JUN, deps=[("api",)])
        u = next(u for u in self.mgr.check_updates() if u.filename.startswith("iris")); self.mgr.execute(self.mgr.plan_update(u)); self.assertEqual(self.live(), ["api-fabric-1.jar", "iris-fabric-2.jar"])

    def test_mod_is_not_installed_twice(self):
        self.add(self.version("iris", "1")); self.version("iris", "2", date=JUN); plan = self.mgr.plan_install("modrinth", "iris")
        self.assertEqual(plan.items, []); self.assertIn("iris-fabric-1.jar", plan.warnings[0])

    def test_disabled_copy_does_not_satisfy_a_dependency(self):
        api = self.version("api", "1"); self.add(api, "old-api.jar.disabled"); self.version("iris", "1", deps=[("api",)])
        self.assertEqual([i.file.filename for i in self.mgr.plan_install("modrinth", "iris").items], ["iris-fabric-1.jar", "api-fabric-1.jar"])

    def test_store_that_cannot_identify_files_is_no_obstacle(self):
        self.add(self.version("other", "1")); self.version("api", "1"); self.version("iris", "1", deps=[("api",)]); self.prov.identify = mock.Mock(side_effect=ProviderError("offline"))
        self.assertEqual(len(self.mgr.plan_install("modrinth", "iris").items), 2)

    def test_files_are_identified_once(self):
        self.add(self.version("other", "1")); deps = [self.version(f"lib{i}", "1").project_id for i in range(4)]; self.version("iris", "1", deps=[(d,) for d in deps])
        with mock.patch.object(self.prov, "identify", wraps=self.prov.identify) as ask: self.mgr.plan_install("modrinth", "iris")
        self.assertEqual(ask.call_count, 1)


if __name__ == "__main__":
    unittest.main()
