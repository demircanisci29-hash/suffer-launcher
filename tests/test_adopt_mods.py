"""A profile that was Vanilla gets a loader: its mods come along, clashing ones are switched off, and the launcher never silently starts without them.
Also the list of all Minecraft versions in the dialogs."""
import io, json, unittest, zipfile
from pathlib import Path
from unittest import mock
from gui_helpers import *
from test_main_window import WindowTest
from suffer.app_context import PAGE_MODS
from suffer.core.instances import DEFAULT_VERSIONS, Instance
from suffer.core.modsets import ModSetManager
from suffer.minecraft.loaders import neoforge_prefix
from suffer.minecraft.versions import parse_manifest
from suffer.mods import adopt as A
from suffer.mods.jarmeta import analyze, read_mod_meta, scan_folder
from suffer.ui import version_picker as P
from suffer.ui.liquid import LiquidGlassMessageBox
from suffer.ui.widgets import ChangeVersionDialog, NewInstanceDialog

MC = "1.21.11"


def zipped(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items(): z.writestr(n, d if isinstance(d, (bytes, str)) else json.dumps(d))
    return b.getvalue()


def fabric(mid, ver="1.0.0", inside=(), **more) -> bytes:
    nested = {f"META-INF/jars/{i}.jar": fabric(i) for i in inside}
    return zipped({"fabric.mod.json": {"schemaVersion": 1, "id": mid, "version": ver, "name": mid.title(), "jars": [{"file": n} for n in nested], **more}, **nested})


def neoforge(mid, extra=None) -> bytes: return zipped({"META-INF/neoforge.mods.toml": f'modLoader="javafml"\n[[mods]]\nmodId="{mid}"\nversion="1.0"\n', **(extra or {})})


class Folder:
    """A profile whose mods were added while it was Vanilla."""
    def __init__(self, where: Path, mods: dict, deps: dict | None = None):
        self.dir = where; (where / "mods").mkdir(parents=True, exist_ok=True); m = ModSetManager(where); m.activate(f"{MC}-vanilla")
        for n, b in {**mods, **(deps or {})}.items(): (where / "mods" / n).write_bytes(b)
        for n in deps or {}: m.set_dependency(n, True)

    def on(self): return sorted(p.name for p in (self.dir / "mods").glob("*.jar"))
    def off(self): return sorted(p.name for p in (self.dir / "mods").glob("*.disabled"))
    def left(self): return sorted(p.name for p in (self.dir / "mod-sets" / f"{MC}-vanilla").rglob("*.jar*"))


class AdoptTests(GuiTest):
    def folder(self, mods, deps=None): return Folder(self.tmp / "i", mods, deps)

    def test_mods_for_the_loader_come_along_and_nothing_is_lost(self):
        f = self.folder({"a.jar": fabric("a"), "b.jar.disabled": fabric("b"), "n.jar": neoforge("n"), "server.jar": zipped({"x": "y"})}, {"lib.jar": fabric("lib")}); self.assertEqual(A.waiting(f.dir, MC, "Vanilla"), 0)
        self.assertEqual(A.waiting(f.dir, MC, "Fabric"), 0, "they are still in the live folder of the Vanilla set"); ModSetManager(f.dir).activate(f"{MC}-fabric"); self.assertEqual((A.waiting(f.dir, MC, "Fabric"), f.on()), (3, []))
        r = A.adopt(f.dir, MC, "Fabric"); self.assertEqual((f.on(), f.off(), f.left()), (["a.jar", "lib.jar"], ["b.jar.disabled"], ["n.jar", "server.jar"])); self.assertEqual((r.used, r.left, r.off, r.needs_api), (2, 2, [], False))
        self.assertEqual(ModSetManager(f.dir).dependencies(), {"lib.jar"}); self.assertEqual(A.waiting(f.dir, MC, "Fabric"), 0)

    def test_neoforge_takes_its_own(self): f = self.folder({"a.jar": fabric("a"), "n.jar": neoforge("n")}); A.adopt(f.dir, MC, "NeoForge"); self.assertEqual((f.on(), f.left()), (["n.jar"], ["a.jar"]))

    def test_quilt_reads_fabric_mods(self): f = self.folder({"a.jar": fabric("a")}); A.adopt(f.dir, MC, "Quilt"); self.assertEqual(f.on(), ["a.jar"])

    def test_another_minecraft_version_gets_nothing(self): f = self.folder({"a.jar": fabric("a")}); ModSetManager(f.dir).activate("1.20.1-fabric"); self.assertEqual(A.waiting(f.dir, "1.20.1", "Fabric"), 0)

    def test_own_mods_come_first(self):
        f = self.folder({"a.jar": fabric("a")}); ModSetManager(f.dir).activate(f"{MC}-fabric"); (f.dir / "mods" / "own.jar").write_bytes(fabric("own")); self.assertEqual(A.waiting(f.dir, MC, "Fabric"), 0)
        ModSetManager(f.dir).activate("1.20.1-fabric"); self.assertEqual(A.waiting(f.dir, MC, "Fabric"), 0, "stored own mods count as well")

    def test_only_the_newest_of_several_versions_stays_on(self):
        f = self.folder({"e1.jar": fabric("e", "1.10.2"), "e2.jar": fabric("e", "1.12.3"), "e3.jar": fabric("e", "1.9")}); r = A.adopt(f.dir, MC, "Fabric"); self.assertEqual((f.on(), f.off()), (["e2.jar"], ["e1.jar.disabled", "e3.jar.disabled"])); self.assertIn("1.12.3", r.off[0][1])

    def test_a_mod_that_another_one_rules_out_is_switched_off(self):
        f = self.folder({"new.jar": fabric("new", breaks={"old": "<2.1.0"}), "old.jar": fabric("old", "2.0.0"), "fine.jar": fabric("fine", "2.1.0", breaks={"old": "<1.0"})}); A.adopt(f.dir, MC, "Fabric"); self.assertEqual((f.on(), f.off()), (["fine.jar", "new.jar"], ["old.jar.disabled"]))

    def test_a_library_that_others_need_is_kept(self):
        f = self.folder({"lib.jar": fabric("lib", "1.0"), "a.jar": fabric("a", depends={"lib": "*"}), "b.jar": fabric("b", depends={"lib": "*"}), "picky.jar": fabric("picky", breaks={"lib": "<2"})}); A.adopt(f.dir, MC, "Fabric"); self.assertEqual(f.off(), ["picky.jar.disabled"])

    def test_what_lacks_something_is_switched_off_and_what_needs_it_too(self):
        f = self.folder({"a.jar": fabric("a", depends={"gone": "*"}), "b.jar": fabric("b", depends={"a": "*"}), "c.jar": fabric("c", depends={"d": ">=2"}), "d.jar": fabric("d", "1.0"), "e.jar": fabric("e")}); r = A.adopt(f.dir, MC, "Fabric")
        self.assertEqual((f.on(), f.off()), (["d.jar", "e.jar"], ["a.jar.disabled", "b.jar.disabled", "c.jar.disabled"])); self.assertIn("gone", dict(r.off)["A 1.0.0"])

    def test_missing_fabric_api_is_said_and_switches_nothing_off(self): f = self.folder({"a.jar": fabric("a", depends={"fabric-api": "*"})}); r = A.adopt(f.dir, MC, "Fabric"); self.assertTrue(r.needs_api); self.assertEqual(f.on(), ["a.jar"])

    def test_after_it_the_checks_of_the_mods_page_find_no_error(self):
        f = self.folder({"e1.jar": fabric("e", "1.0"), "e2.jar": fabric("e", "2.0", breaks={"x": "*"}), "x.jar": fabric("x"), "w.jar": fabric("w", inside=["proto"], depends={"proto": "*", "mixinextras": "*"})}); A.adopt(f.dir, MC, "Fabric"); m, bad = scan_folder(f.dir / "mods"); self.assertEqual(analyze(m, MC, "Fabric", bad), []); self.assertIn("w.jar", f.on())


class MetaTests(GuiTest):
    def write(self, b): p = self.tmp / "m.jar"; p.write_bytes(b); return p

    def test_a_build_for_neoforge_with_an_empty_fabric_part(self):
        """Iris ships its NeoForge file with a fabric.mod.json whose version is still the placeholder of the build."""
        self.assertEqual(read_mod_meta(self.write(neoforge("iris", {"fabric.mod.json": '{"schemaVersion": 1, "id": "iris", "version": "${version}"}'}))).loader, "neoforge")
        self.assertEqual(read_mod_meta(self.write(zipped({"fabric.mod.json": '{"schemaVersion": 1, "id": "dev", "version": "${version}"}'}))).loader, "fabric")

    def test_mods_inside_a_mod_are_not_missing(self):
        m = [read_mod_meta(self.write(fabric("we", inside=["cui"], depends={"cui": "*", "other": "*"})))]; self.assertEqual([i.message.split("“")[1].split("”")[0] for i in analyze(m, MC, "Fabric")], ["other"])


class LaunchTests(WindowTest):
    def profile(self, loader="Fabric"):
        w = self.window(0); self.inst = Instance("Space", MC, "Vanilla"); self.ctx.add_instance(self.inst); self.ctx.select(self.inst.id); self.f = Folder(self.ctx.instance_dir(self.inst), {"a.jar": fabric("a"), "b.jar": fabric("b")})
        if loader != "Vanilla": self.ctx.change_version(self.inst.id, MC, loader)
        p = mock.patch.object(self.ctx.launcher, "launch", side_effect=lambda inst, *_: self.started.append(self.f.on())); self.started = []; p.start(); self.addCleanup(p.stop); return w

    def answer(self, key):
        def run(box): self.texts.append(box.text_lbl.text()); return key
        self.texts = []; p = mock.patch.object(LiquidGlassMessageBox, "run", run); p.start(); self.addCleanup(p.stop)

    def test_it_asks_before_it_starts_without_the_mods(self):
        self.profile(); said = []; self.ctx.notice.connect(lambda *a: said.append(a)); self.answer("use"); self.ctx.launch_selected(); until(lambda: self.started, 8, "the launch"); self.assertEqual(self.started, [["a.jar", "b.jar"]]); self.assertIn("2 mods were added while this profile was Vanilla", self.texts[0])
        self.assertIn(("2 mods for Fabric", "", "success"), said); self.ctx.launcher.reset(); self.ctx.launch_selected(); self.assertEqual((len(self.started), len(self.texts)), (2, 1), "asked once")

    def test_start_without_them(self): self.profile(); self.answer("without"); self.ctx.launch_selected(); self.ctx.launch_selected(); self.assertEqual((self.started, len(self.texts)), ([[], []], 1)); self.assertEqual(len(self.f.left()), 2)

    def test_cancel_starts_nothing(self): self.profile(); self.answer(""); self.ctx.launch_selected(); self.assertEqual(self.started, []); self.ctx.launch_selected(); self.assertEqual(len(self.texts), 2)

    def test_vanilla_is_not_asked(self): self.profile("Vanilla"); self.answer("use"); self.ctx.launch_selected(); self.assertEqual((len(self.started), self.texts), (1, []))

    def test_without_a_window_nobody_is_asked(self): self.profile(); self.ctx.ask_mods = None; self.ctx.launch_selected(); self.assertEqual(self.started, [[]])

    def test_changing_the_loader_brings_the_mods_along(self):
        from suffer.pages import instances as I
        w = self.profile("Vanilla"); p = mock.patch.object(ChangeVersionDialog, "exec", lambda d: (d.loader.setCurrentText("Fabric"), self.hints.append(d.set_label.text()), 1)[-1]); self.hints = []; p.start(); self.addCleanup(p.stop)
        I.change_version(w, self.ctx, self.inst); until(lambda: self.f.on(), 8, "the mods"); self.assertEqual((self.inst.loader, self.f.on()), ("Fabric", ["a.jar", "b.jar"])); self.assertIn("come along", self.hints[0])

    def test_mods_page_offers_them(self):
        w = self.profile(); w.go(PAGE_MODS); p = w.pages[PAGE_MODS]; until(lambda: p.b_use.isVisible(), 8, "the button"); self.assertEqual(p.b_use.text(), "Use 2 stored mods"); self.assertFalse(p.b_loader.isVisible()); p.b_use.click(); until(lambda: self.f.on(), 8, "the mods"); until(lambda: not p.b_use.isVisible(), 8, "the button to go")

    def test_mods_page_says_that_vanilla_ignores_mods(self): w = self.profile("Vanilla"); w.go(PAGE_MODS); p = w.pages[PAGE_MODS]; pump(50); self.assertTrue(p.b_loader.isVisible()); self.assertIn("Vanilla does not load mods", p.summary.fullText() if hasattr(p.summary, "fullText") else p.summary.text())


LIST = {"latest": {"release": "26.4.1", "snapshot": "26.5-snapshot-1"}, "versions": [{"id": i, "type": t, "url": "x"} for i, t in (("26.5-snapshot-1", "snapshot"), ("26.4.1", "release"), ("26.3", "release"), ("1.21.11", "release"), ("1.0", "release"), ("b1.7.3", "old_beta"), ("a1.2.6", "old_alpha"))]}


class VersionListTests(WindowTest):
    def setUp(self):
        super().setUp(); self.known = {("Fabric", "26.3"): "0.20.1", ("Fabric", "1.0"): "", ("Fabric", "26.4.1"): None}
        for t, f in (("load_manifest", lambda *a, **k: parse_manifest(LIST)), ("available", lambda l, mc: self.known.get((l, mc), "9"))): p = mock.patch.object(P, t, f); p.start(); self.addCleanup(p.stop)

    def dialog(self, kind=NewInstanceDialog): w = self.window(1); d = self.keep(NewInstanceDialog(2048, w, self.ctx) if kind is NewInstanceDialog else ChangeVersionDialog(self.ctx.store.items[0], w, self.ctx)); d.show(); until(lambda: d.pick.more.isEnabled(), 8, "the list"); return d

    def items(self, d): return [d.version.itemText(i) for i in range(d.version.count())]

    def test_every_version_can_be_chosen(self):
        d = self.dialog(); self.assertEqual(self.items(d), ["26.4.1", "26.3", "1.21.11", "1.0"]); self.assertEqual(d.pick.mc(), DEFAULT_VERSIONS[0], "the choice does not jump when the list arrives"); d.pick.more.click(); self.assertEqual(self.items(d), [v["id"] for v in LIST["versions"]]); d.version.setCurrentText("b1.7.3"); d.name.setText("Old"); self.assertEqual(d.instance().mc_version, "b1.7.3")

    def test_the_version_of_the_profile_is_always_in_the_list(self): d = self.dialog(ChangeVersionDialog); self.assertIn(self.ctx.store.items[0].mc_version, self.items(d))

    def test_a_loader_that_does_not_exist_for_a_version_cannot_be_chosen(self):
        d = self.dialog(); d.loader.setCurrentText("Fabric"); d.version.setCurrentText("1.0"); until(lambda: not d.ok.isEnabled(), 8, "the answer"); self.assertEqual(d.pick.note.text(), "There is no Fabric for Minecraft 1.0."); d.version.setCurrentText("26.3"); self.assertTrue(d.ok.isEnabled()); until(lambda: "Fabric 0.20.1" in d.pick.note.text(), 8, "the version"); self.assertIn("looks like Vanilla", d.pick.note.text())
        ed = d.version.lineEdit(); self.assertGreater(ed.x(), 10, "the text does not stick to the edge after the list has changed")
        d.version.setCurrentText("26.4.1"); pump(600); self.assertTrue(d.ok.isEnabled(), "without a connection nothing is forbidden")

    def test_a_version_that_does_not_exist(self): d = self.dialog(); d.version.setEditText("26.99"); self.assertEqual((d.ok.isEnabled(), d.pick.note.text()), (False, "There is no Minecraft “26.99”."))

    def test_without_a_connection_the_usual_versions_stay(self):
        with mock.patch.object(P, "load_manifest", side_effect=P.DownloadError("offline")): w = self.window(0); d = self.keep(NewInstanceDialog(2048, w, self.ctx)); d.show(); pump(200)
        self.assertEqual(self.items(d), list(DEFAULT_VERSIONS)); self.assertFalse(d.pick.more.isEnabled()); d.version.setEditText("1.7.10"); self.assertTrue(d.ok.isEnabled())


class LoaderAnswerTests(unittest.TestCase):
    def test_what_the_official_lists_answer(self):
        """"" means that the loader certainly does not exist for this version, None that nobody could be asked."""
        for what, want in ((["2", "1"], "2"), ([], ""), (P.DownloadError("HTTP 400 for https://meta"), ""), (P.DownloadError("HTTP 404 for https://meta"), ""), (P.DownloadError("Could not fetch https://meta: HTTP 400 for https://meta"), ""), (P.DownloadError("HTTP 503 for https://meta"), None), (P.DownloadError("Could not fetch"), None), (P.LoaderError("no"), ""), (RuntimeError("?"), None)):
            with self.subTest(what), mock.patch.object(P, "list_versions", side_effect=[what]): self.assertEqual(P.available("Fabric", "1"), want)


class NeoForgeTests(unittest.TestCase):
    def test_versions_of_2026(self):
        for mc, want in (("1.21.1", "21.1."), ("1.21", "21.0."), ("1.20.4", "20.4."), ("26.3", "26.3.0."), ("26.4.1", "26.4.1.")): self.assertEqual(neoforge_prefix(mc), want)
        for bad in ("b1.7.3", "25w14craftmine", "26.3-snapshot-1"): self.assertRaises(Exception, neoforge_prefix, bad)


if __name__ == "__main__":
    unittest.main()
