import json, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.mods.jarmeta import *


def jar(d: Path, name: str, files: dict) -> Path:
    p = d / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c if isinstance(c, (str, bytes)) else json.dumps(c))
    return p


def fabric(mid, ver="1.0.0", depends=None, breaks=None, provides=None, name=None):
    return {"fabric.mod.json": {"schemaVersion": 1, "id": mid, "version": ver, "name": name or mid.title(), "depends": depends or {}, "breaks": breaks or {}, "provides": provides or []}}


def forge(mid, ver="1.0", deps=(), toml_name="mods.toml"):
    t = f'modLoader="javafml"\nloaderVersion="[47,)"\n[[mods]]\nmodId="{mid}"\nversion="{ver}"\ndisplayName="{mid.title()}"\n'
    for dm, rng, kind in deps: t += f'[[dependencies.{mid}]]\nmodId="{dm}"\ntype="{kind}"\nversionRange="{rng}"\n'
    return {f"META-INF/{toml_name}": t}


class VersionTests(unittest.TestCase):
    def test_fabric_predicates(self):
        T = [(">=1.20", "1.20.1", True), (">=1.20", "1.19.4", False), ("~1.20.1", "1.20.4", True), ("~1.20.1", "1.21.0", False), ("~1.20.1", "1.20.0", False), ("~1.20", "1.20.6", True), ("^1.2", "1.9", True), ("^1.2", "2.0", False),
             ("1.20.x", "1.20.4", True), ("1.20.x", "1.21", False), ("*", "anything", True), (">=1.20 <1.21", "1.20.6", True), (">=1.20 <1.21", "1.21", False),
             ([">=1.19 <1.20", "1.21.x"], "1.21.4", True), ([">=1.19 <1.20", "1.21.x"], "1.20.1", False), ("1.20.1", "1.20.1", True), ("1.20.1", "1.20.2", False), (">=1.20", "24w14a", True)]
        for pred, ver, exp in T: self.assertEqual(fabric_matches(pred, ver), exp, (pred, ver))

    def test_maven_ranges(self):
        T = [("[1.20,1.21)", "1.20.4", True), ("[1.20,1.21)", "1.21", False), ("[47,)", "47.3.0", True), ("[47,)", "46.9", False), ("(,2.0]", "2.0", True), ("(,2.0)", "2.0", False),
             ("[1.0]", "1.0", True), ("[1.0]", "1.1", False), ("[1,2),[3,4)", "3.5", True), ("[1,2),[3,4)", "2.5", False), ("", "1.20", True), ("1.0", "0.1", True)]
        for rng, ver, exp in T: self.assertEqual(maven_matches(rng, ver), exp, (rng, ver))


class ReadTests(unittest.TestCase):
    def setUp(self): self.d = Path(tempfile.mkdtemp())

    def test_fabric_quilt_forge_neoforge_legacy(self):
        f = read_mod_meta(jar(self.d, "a.jar", fabric("sodium", "0.5.8", {"minecraft": "~1.20.1", "fabric-api": "*"}, provides=["indium"])))
        self.assertEqual((f.mod_id, f.version, f.loader, f.provides), ("sodium", "0.5.8", "fabric", ["indium"])); self.assertEqual({x.id for x in f.depends}, {"minecraft", "fabric-api"})
        q = read_mod_meta(jar(self.d, "q.jar", {"quilt.mod.json": {"quilt_loader": {"id": "qmod", "version": "2.0", "depends": ["other", {"id": "dep", "versions": ">=1", "optional": True}]}, "metadata": {"name": "Q Mod"}}}))
        self.assertEqual((q.mod_id, q.loader, q.name), ("qmod", "quilt", "Q Mod")); self.assertEqual([(d.id, d.mandatory) for d in q.depends], [("other", True), ("dep", False)])
        fg = read_mod_meta(jar(self.d, "f.jar", forge("jei", "15.2", [("minecraft", "[1.20.1,1.21)", "required"), ("optlib", "*", "optional"), ("bad", "*", "incompatible")])))
        self.assertEqual((fg.mod_id, fg.loader, fg.version), ("jei", "forge", "15.2")); self.assertEqual([(d.id, d.mandatory) for d in fg.depends], [("minecraft", True), ("optlib", False)]); self.assertEqual([b.id for b in fg.breaks], ["bad"])
        nf = read_mod_meta(jar(self.d, "n.jar", forge("nmod", "1", toml_name="neoforge.mods.toml"))); self.assertEqual(nf.loader, "neoforge")
        old = read_mod_meta(jar(self.d, "o.jar", {"mcmod.info": json.dumps([{"modid": "oldmod", "name": "Old", "version": "1.2"}])})); self.assertEqual((old.mod_id, old.loader), ("oldmod", "forge"))

    def test_build_placeholder_version_uses_manifest(self):
        m = read_mod_meta(jar(self.d, "p.jar", {**forge("pm", "${file.jarVersion}"), "META-INF/MANIFEST.MF": "Implementation-Version: 3.4.5\n"})); self.assertEqual(m.version, "3.4.5")

    def test_disabled_and_garbage(self):
        p = jar(self.d, "d.jar.disabled", fabric("x")); self.assertFalse(read_mod_meta(p).enabled)
        (self.d / "bad.jar").write_bytes(b"not a zip"); self.assertIsNone(read_mod_meta(self.d / "bad.jar")); self.assertIsNone(read_mod_meta(jar(self.d, "n.jar", {"readme.txt": "hi"})))
        self.assertIsNone(read_mod_meta(jar(self.d, "j.jar", {"fabric.mod.json": "{broken"})))
        self.assertIsNone(read_mod_meta(jar(self.d, "huge.jar", {"fabric.mod.json": b"0" * (2 * 1024 * 1024)})))               # oversize metadata entry ignored

    def test_scan_folder(self):
        jar(self.d, "a.jar", fabric("a")); (self.d / "junk.jar").write_bytes(b"x"); (self.d / "notes.txt").write_text("n")
        metas, bad = scan_folder(self.d); self.assertEqual(([m.mod_id for m in metas], bad), (["a"], ["junk.jar"]))


class AnalyzeTests(unittest.TestCase):
    def setUp(self): self.d = Path(tempfile.mkdtemp()); self.n = 0

    def m(self, files):
        self.n += 1; return read_mod_meta(jar(self.d, f"m{self.n}.jar" if "off" not in files else f"m{self.n}.jar.disabled", {k: v for k, v in files.items() if k != "off"}))

    def kinds(self, mods, mc="1.20.1", loader="Fabric"): return sorted((i.kind, i.severity) for i in analyze(mods, mc, loader))

    def test_clean_set(self):
        api = self.m(fabric("fabric-api", "0.90")); a = self.m(fabric("a", depends={"minecraft": ">=1.20", "fabric-api": ">=0.80", "fabric-resource-loader-v0": "*", "java": ">=17", "fabricloader": ">=0.14"}))
        self.assertEqual(self.kinds([api, a]), [])                                              # fabric-* modules satisfied by Fabric API

    def test_missing_dependency_and_disabled_dependency(self):
        a = self.m(fabric("a", depends={"lib": "*"})); self.assertEqual(self.kinds([a]), [("missing", "error")])
        lib = self.m({**fabric("lib"), "off": 1}); self.assertEqual(self.kinds([a, lib]), [("missing", "error")])               # disabled lib does not count

    def test_dependency_version_mismatch(self):
        a = self.m(fabric("a", depends={"lib": ">=2.0"})); lib = self.m(fabric("lib", "1.5")); self.assertEqual(self.kinds([a, lib]), [("version", "error")])
        self.assertEqual(self.kinds([a, self.m(fabric("lib", "2.1"))]), [])

    def test_minecraft_version_mismatch(self):
        a = self.m(fabric("a", depends={"minecraft": "~1.20.1"})); self.assertEqual(self.kinds([a], mc="1.21.4"), [("version", "error")]); self.assertEqual(self.kinds([a], mc="1.20.4"), [])
        f = self.m(forge("fm", deps=[("minecraft", "[1.20.1,1.21)", "required")])); self.assertEqual(self.kinds([f], mc="1.21.4", loader="Forge"), [("version", "error")])

    def test_loader_mismatch_and_quilt_runs_fabric(self):
        fab, fg = self.m(fabric("a")), self.m(forge("b"))
        self.assertEqual(self.kinds([fab, fg], loader="Fabric"), [("loader", "error")]); self.assertEqual(self.kinds([fab], loader="Quilt"), [])
        self.assertEqual(self.kinds([fg], loader="NeoForge"), [("loader", "error")]); self.assertEqual(self.kinds([fab, fg], loader="Vanilla"), [])

    def test_duplicates_and_breaks(self):
        a1, a2 = self.m(fabric("a", "1")), self.m(fabric("a", "2")); self.assertEqual(self.kinds([a1, a2]), [("duplicate", "error")])
        x, y = self.m(fabric("x", breaks={"y": "<2"})), self.m(fabric("y", "1.5")); self.assertEqual(self.kinds([x, y]), [("breaks", "error")]); self.assertEqual(self.kinds([x, self.m(fabric("y", "2.5"))]), [])

    def test_unreadable_is_a_warning(self):
        self.assertEqual([(i.kind, i.severity) for i in analyze([], "1.20.1", "Fabric", ["junk.jar"])], [("unreadable", "warning")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
