import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.minecraft.metadata import *
from suffer.minecraft.versions import parse_manifest, load_manifest
from suffer.downloads.engine import Downloader, DownloadError
import tempfile


class RulesTests(unittest.TestCase):
    def test_no_rules_allowed(self): self.assertTrue(rules_allow(None)); self.assertTrue(rules_allow([]))

    def test_os_rule(self):
        r = [{"action": "allow", "os": {"name": "osx"}}]
        self.assertTrue(rules_allow(r, os_name="osx", os_arch="x86_64")); self.assertFalse(rules_allow(r, os_name="linux", os_arch="x86_64"))

    def test_disallow_after_allow(self):
        r = [{"action": "allow"}, {"action": "disallow", "os": {"name": "osx"}}]
        self.assertTrue(rules_allow(r, os_name="linux", os_arch="x86_64")); self.assertFalse(rules_allow(r, os_name="osx", os_arch="x86_64"))

    def test_arch_rule(self):
        r = [{"action": "allow", "os": {"arch": "x86"}}]
        self.assertTrue(rules_allow(r, os_name="windows", os_arch="x86")); self.assertFalse(rules_allow(r, os_name="windows", os_arch="x86_64"))

    def test_feature_rule(self):
        r = [{"action": "allow", "features": {"has_custom_resolution": True}}]
        self.assertTrue(rules_allow(r, {"has_custom_resolution": True}, "linux", "x86_64")); self.assertFalse(rules_allow(r, {}, "linux", "x86_64"))


class LibraryTests(unittest.TestCase):
    def test_maven_path(self):
        self.assertEqual(maven_path("net.fabricmc:fabric-loader:0.16.9"), "net/fabricmc/fabric-loader/0.16.9/fabric-loader-0.16.9.jar")
        self.assertEqual(maven_path("org.lwjgl:lwjgl:3.3.3:natives-windows"), "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3-natives-windows.jar")
        self.assertEqual(maven_path("a.b:c:1@zip"), "a/b/c/1/c-1.zip")

    def test_maven_style_library_without_downloads(self):
        libs = resolve_libraries([{"name": "net.fabricmc:intermediary:1.21", "url": "https://maven.fabricmc.net/"}], "linux", "x86_64")
        self.assertEqual(libs[0].artifact.url, "https://maven.fabricmc.net/net/fabricmc/intermediary/1.21/intermediary-1.21.jar")

    def test_native_classifier_and_arch_placeholder(self):
        lib = {"name": "x:y:1", "natives": {"windows": "natives-windows-${arch}"},
               "downloads": {"classifiers": {"natives-windows-64": {"path": "p/y.jar", "url": "u", "sha1": "s", "size": 1}}}}
        r = resolve_libraries([lib], "windows", "x86_64")[0]
        self.assertIsNone(r.artifact); self.assertEqual(r.native.path, "p/y.jar")
        self.assertEqual(resolve_libraries([lib], "linux", "x86_64")[0].native, None)

    def test_rules_filter_libraries(self):
        lib = {"name": "x:mac:1", "rules": [{"action": "allow", "os": {"name": "osx"}}], "downloads": {"artifact": {"path": "p", "url": "u"}}}
        self.assertEqual(resolve_libraries([lib], "linux", "x86_64"), []); self.assertEqual(len(resolve_libraries([lib], "osx", "x86_64")), 1)


class InheritanceTests(unittest.TestCase):
    parent = {"id": "1.21", "mainClass": "net.minecraft.client.main.Main", "assets": "17", "downloads": {"client": {"url": "u"}},
              "libraries": [{"name": "org.ow2.asm:asm:9.3"}, {"name": "com.mojang:logging:1.0"}],
              "arguments": {"jvm": ["-Xa"], "game": ["--username", "${auth_player_name}"]}, "javaVersion": {"majorVersion": 21}}
    child = {"id": "fabric-loader-0.16-1.21", "inheritsFrom": "1.21", "mainClass": "net.fabricmc.loader.impl.launch.knot.KnotClient",
             "libraries": [{"name": "org.ow2.asm:asm:9.7"}, {"name": "net.fabricmc:fabric-loader:0.16"}],
             "arguments": {"jvm": ["-DFabricMcEmu=x"], "game": []}}

    def test_merge(self):
        m = merge_inherited(self.child, self.parent)
        self.assertEqual(m["id"], self.child["id"]); self.assertEqual(m["mainClass"], self.child["mainClass"])
        names = [l["name"] for l in m["libraries"]]
        self.assertIn("org.ow2.asm:asm:9.7", names); self.assertNotIn("org.ow2.asm:asm:9.3", names)   # child wins, no duplicate
        self.assertEqual(len(names), 3)
        self.assertEqual(m["arguments"]["jvm"], ["-Xa", "-DFabricMcEmu=x"]); self.assertEqual(m["_jar_id"], "1.21")
        self.assertEqual(m["assets"], "17"); self.assertNotIn("inheritsFrom", m)
        meta = VersionMeta(m); self.assertEqual(meta.java_major, 21); self.assertEqual(meta.jar_id, "1.21")


class ArgumentTests(unittest.TestCase):
    V = {"auth_player_name": "Steve", "classpath": "a:b", "natives_directory": "/n"}

    def test_modern_arguments(self):
        meta = VersionMeta({"id": "x", "mainClass": "M", "arguments": {
            "jvm": ["-Dp=${natives_directory}", "-cp", "${classpath}", {"rules": [{"action": "allow", "os": {"name": "osx"}}], "value": "-XstartOnFirstThread"}],
            "game": ["--username", "${auth_player_name}"]}})
        jvm, game = build_arguments(meta, self.V, {}, "linux", "x86_64")
        self.assertEqual(jvm, ["-Dp=/n", "-cp", "a:b"]); self.assertEqual(game, ["--username", "Steve"])
        self.assertIn("-XstartOnFirstThread", build_arguments(meta, self.V, {}, "osx", "x86_64")[0])

    def test_legacy_arguments(self):
        meta = VersionMeta({"id": "1.8.9", "mainClass": "M", "minecraftArguments": "--username ${auth_player_name} --version ${version_name}"})
        jvm, game = build_arguments(meta, {**self.V, "version_name": "1.8.9", "launcher_name": "L", "launcher_version": "1"}, {}, "linux", "x86_64")
        self.assertIn("-Djava.library.path=/n", jvm); self.assertIn("a:b", jvm); self.assertEqual(game, ["--username", "Steve", "--version", "1.8.9"])

    def test_unknown_placeholder_becomes_empty(self): self.assertEqual(substitute("x${nope}y", {}), "xy")


class ManifestTests(unittest.TestCase):
    DATA = {"latest": {"release": "1.21.4", "snapshot": "25w02a"}, "versions": [
        {"id": "25w02a", "type": "snapshot", "url": "u1", "sha1": "a", "releaseTime": "t"},
        {"id": "1.21.4", "type": "release", "url": "u2", "sha1": "b", "releaseTime": "t"},
        {"id": "b1.7.3", "type": "old_beta", "url": "u3", "sha1": "c"}, {"broken": True}]}

    def test_parse_and_filter(self):
        m = parse_manifest(self.DATA)
        self.assertEqual(m.ids(), ["1.21.4"]); self.assertEqual(m.ids(("release", "snapshot")), ["25w02a", "1.21.4"])
        self.assertEqual(m.get("1.21.4").url, "u2"); self.assertEqual(m.latest["release"], "1.21.4"); self.assertIsNone(m.get("zzz"))

    def test_invalid_manifest(self):
        with self.assertRaises(ValueError): parse_manifest({"nope": 1})

    def test_cache_used_when_offline_and_error_when_no_cache(self):
        sys.path.insert(0, str(Path(__file__).parent))
        from helpers import FixtureServer
        from suffer.minecraft.endpoints import Endpoints
        tmp = Path(tempfile.mkdtemp())
        with FixtureServer() as srv:
            srv.add("/m.json", self.DATA)
            ep = Endpoints(version_manifest=srv.base + "/m.json")
            dl = Downloader(retries=0, backoff=0.01)
            m1 = load_manifest(dl, tmp, ep, force=True); self.assertEqual(len(m1.entries), 3)
        # server is down now -> falls back to cache
        m2 = load_manifest(dl, tmp, ep, force=True); self.assertEqual(m2.ids(), ["1.21.4"])
        with self.assertRaises(DownloadError):
            load_manifest(dl, Path(tempfile.mkdtemp()), ep, force=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
