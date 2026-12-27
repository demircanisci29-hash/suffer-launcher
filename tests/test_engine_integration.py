"""End-to-end: fake Mojang server -> install -> command -> REAL java runs the game. No mocks of the engine itself."""
import json, os, shutil, stat, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import FixtureServer, build_world, endpoints_for, sha1, make_zip, VID
from suffer.accounts.session import AuthSession
from suffer.core.instances import Instance
from suffer.downloads.engine import Downloader, DownloadCancelled, verify_file
from suffer.minecraft.launch import LaunchError
from suffer.minecraft.loaders import (install_loader, list_versions, neoforge_prefix, LoaderError, find_installed)
from suffer.minecraft.paths import GamePaths
from suffer.services.engine import LaunchConfig, prepare_launch, run_game, JavaError

REAL_JAVA = "/usr/bin/java"
TOKEN = "SECRETACCESSTOKEN-123456"
AUTH = AuthSession("Steve", "11111111-2222-3333-4444-555555555555", TOKEN, "msa")


class EngineBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.root = self.tmp / "mc"
        self.srv = FixtureServer().__enter__(); self.ep = endpoints_for(self.srv)
        self.paths = GamePaths(self.root)

    def tearDown(self): self.srv.__exit__()

    def cfg(self, **kw): return LaunchConfig(self.root, java_path=kw.pop("java_path", REAL_JAVA), workers=4, **kw)

    def prep(self, inst=None, cfg=None, events=None, cancel=None, auth=AUTH):
        inst = inst or Instance("Test", VID)
        return prepare_launch(inst, cfg or self.cfg(ram_max_mb=2048), auth, self.paths.instance_dir(inst.id),
                              events.append if events is not None else None, cancel, self.ep)


class VanillaFlowTests(EngineBase):
    def test_install_launch_and_log_capture(self):
        world = build_world(self.srv); events = []
        prep = self.prep(events=events, cfg=self.cfg(ram_max_mb=2048, ram_min_mb=512, jvm_args='-Dcustom.flag=1 "-Dp=a b"', width=800, height=600))
        p = self.paths
        # --- files installed and verified
        self.assertTrue(verify_file(p.version_jar(VID), sha1=sha1(world["client"])))
        self.assertTrue((p.libraries / "org/example/foo/1.0/foo-1.0.jar").is_file())
        for h in [sha1(v) for v in world["assets"].values()]:
            self.assertTrue((p.assets / "objects" / h[:2] / h).is_file())
        self.assertTrue((p.assets / "indexes" / "idx.json").is_file()); self.assertTrue((p.assets / "log_configs" / "client-1.xml").is_file())
        nat = p.natives_dir(VID)
        self.assertTrue((nat / "libfoo.so").is_file()); self.assertFalse((nat / "META-INF").exists())      # exclude rule honoured
        self.assertNotIn("/libs/NOPE", self.srv.hits)                                                       # macOS-only lib skipped on Linux
        # --- progress is sane
        pcts = [e.percent for e in events if e.percent >= 0]
        self.assertTrue(pcts and all(0 <= x <= 100 for x in pcts)); self.assertTrue(any(e.stage == "download" for e in events))
        # --- command
        c = prep.command
        self.assertEqual(c[0], REAL_JAVA); self.assertIn("-Xmx2048M", c); self.assertIn("-Xms512M", c)
        self.assertIn("-Dcustom.flag=1", c); self.assertIn("-Dp=a b", c)
        self.assertIn("--width", c); self.assertEqual(c[c.index("--width") + 1], "800"); self.assertNotIn("--demo", c)
        self.assertEqual(c[c.index("--accessToken") + 1], TOKEN)
        self.assertTrue(any(a.startswith("-Dlog4j.configurationFile=") for a in c))
        self.assertLess(c.index("-Xmx2048M"), c.index("Main"))
        # --- REAL java runs it
        lines = []
        code, crash = run_game(prep, lines.append)
        self.assertEqual(code, 0); self.assertIsNone(crash)
        self.assertIn("Steve", lines); self.assertIn(VID, lines); self.assertIn(AUTH.uuid, lines)
        self.assertIn(str(nat), lines)                                                                       # java.library.path
        self.assertNotIn(TOKEN, "\n".join(lines)); self.assertIn("***", lines)                               # token redacted in game output

    def test_second_run_downloads_nothing_and_corruption_is_repaired(self):
        build_world(self.srv); self.prep()
        hits = dict(self.srv.hits); lib = self.paths.libraries / "org/example/foo/1.0/foo-1.0.jar"
        self.prep(); self.assertEqual(self.srv.hits.get("/mc/client.jar"), hits["/mc/client.jar"]); self.assertEqual(self.srv.hits.get("/libs/org/example/foo/1.0/foo-1.0.jar"), 1)
        lib.write_bytes(b"corrupted!")
        self.prep(); self.assertEqual(self.srv.hits["/libs/org/example/foo/1.0/foo-1.0.jar"], 2)            # re-downloaded
        self.assertNotEqual(lib.read_bytes(), b"corrupted!")

    def test_works_offline_after_first_install(self):
        build_world(self.srv); self.prep()
        self.srv.__exit__(); self.srv = FixtureServer().__enter__()           # server gone / different port; endpoints now dead
        prep = prepare_launch(Instance("Test", VID), self.cfg(), AUTH, self.paths.instance_dir("x"), None, None, self.ep)
        code, _ = run_game(prep, lambda l: None); self.assertEqual(code, 0)

    def test_crash_is_explained(self):
        build_world(self.srv, main="Crash"); lines = []
        code, crash = run_game(self.prep(), lines.append)
        self.assertEqual(code, 1); self.assertIsNotNone(crash)
        self.assertTrue(any("memory" in h.lower() for h in crash.hints)); self.assertIn("exited with code 1", crash.text())

    def test_unknown_version_gives_clear_error(self):
        build_world(self.srv)
        with self.assertRaises(LaunchError) as cm: self.prep(Instance("x", "9.9.9"))
        self.assertIn("9.9.9", str(cm.exception))

    def test_hash_tampered_download_is_rejected(self):
        w = build_world(self.srv); self.srv.add("/libs/org/example/foo/1.0/foo-1.0.jar", b"evil replacement")
        with self.assertRaises(LaunchError): self.prep()
        self.assertFalse((self.paths.libraries / "org/example/foo/1.0/foo-1.0.jar").exists())

    def test_cancel(self):
        build_world(self.srv); ev = threading.Event(); ev.set()
        with self.assertRaises(DownloadCancelled): self.prep(cancel=ev)

    def test_min_ram_greater_than_max_rejected(self):
        build_world(self.srv)
        with self.assertRaises(LaunchError): self.prep(cfg=self.cfg(ram_max_mb=1024, ram_min_mb=4096))


class ModSetLaunchTests(EngineBase):
    def test_launch_activates_the_instance_mod_set(self):
        build_world(self.srv); inst = Instance("T", VID, "Vanilla"); d = self.paths.instance_dir(inst.id)
        (d / "mods").mkdir(parents=True); (d / "mods" / "other-version.jar").write_bytes(b"x")
        (d / ".suffer_modsets.json").write_text(json.dumps({"active": "1.98-fabric", "dependencies": []}))      # live files belong to another version
        (d / "mod-sets" / f"{VID}-vanilla" / "mods").mkdir(parents=True); (d / "mod-sets" / f"{VID}-vanilla" / "mods" / "mine.jar").write_bytes(b"m")
        self.prep(inst)
        self.assertEqual(os.listdir(d / "mods"), ["mine.jar"])
        self.assertTrue((d / "mod-sets/1.98-fabric/mods/other-version.jar").is_file())
        self.prep(inst); self.assertEqual(os.listdir(d / "mods"), ["mine.jar"])                              # idempotent

    def test_locked_mods_abort_launch_with_clear_message(self):
        build_world(self.srv); inst = Instance("T", VID); d = self.paths.instance_dir(inst.id)
        (d / "mods").mkdir(parents=True); (d / "mods" / "a.jar").write_bytes(b"x"); (d / ".suffer_modsets.json").write_text(json.dumps({"active": "other", "dependencies": []}))
        with mock.patch("os.replace", side_effect=PermissionError("in use")), self.assertRaises(LaunchError) as cm:
            self.prep(inst)
        self.assertIn("no files were deleted", str(cm.exception))


class JavaSelectionTests(EngineBase):
    def test_manual_java_too_old_is_refused(self):
        build_world(self.srv, java_major=21); d = Path(tempfile.mkdtemp()); j = d / "java"
        j.write_text("#!/bin/sh\necho 'openjdk version \"1.8.0_1\"' >&2\n"); j.chmod(0o755)
        with self.assertRaises(JavaError) as cm: self.prep(cfg=self.cfg(java_path=str(j)))
        self.assertIn("21", str(cm.exception))

    def test_invalid_manual_java(self):
        build_world(self.srv)
        with self.assertRaises(JavaError): self.prep(cfg=self.cfg(java_path="/nonexistent/java"))

    def test_instance_java_overrides_global(self):
        build_world(self.srv); inst = Instance("T", VID); inst.java_path = REAL_JAVA
        prep = self.prep(inst, self.cfg(java_path="/nonexistent/java")); self.assertEqual(prep.command[0], REAL_JAVA)

    def test_auto_detect_picks_installed_java(self):
        build_world(self.srv, java_major=17)
        prep = self.prep(cfg=self.cfg(java_path=""))
        self.assertEqual(prep.java.major, 21); self.assertTrue(any("17" in w for w in prep.warnings))     # newer Java used, warned

    @unittest.skipIf(os.name == "nt", "POSIX shell wrapper runtime")
    def test_missing_java_triggers_official_runtime_download_and_game_runs(self):
        build_world(self.srv, java_major=21)
        with mock.patch("suffer.services.engine.detect_all", return_value=[]):
            prep = self.prep(cfg=self.cfg(java_path=""))
        self.assertIn("runtime", str(prep.command[0])); self.assertEqual(self.srv.hits.get("/runtime/java"), 1)
        code, _ = run_game(prep, lambda l: None); self.assertEqual(code, 0)


class LoaderTests(EngineBase):
    def _fabric(self):
        self.srv.add("/fabric/v2/versions/loader/" + VID, [{"loader": {"version": "0.17.0-beta", "stable": False}}, {"loader": {"version": "0.16.9", "stable": True}}])
        lib = make_zip({"fab.txt": b"x"}); self.srv.add("/maven/org/example/fabricfoo/1.0/fabricfoo-1.0.jar", lib)
        self.srv.add(f"/fabric/v2/versions/loader/{VID}/0.16.9/profile/json", {
            "id": f"fabric-loader-0.16.9-{VID}", "inheritsFrom": VID, "type": "release", "mainClass": "Main",
            "arguments": {"jvm": ["-Dfabric.test=1"], "game": []},
            "libraries": [{"name": "org.example:fabricfoo:1.0", "url": self.srv.base + "/maven/"}]})

    def test_fabric_end_to_end_with_real_java(self):
        build_world(self.srv); self._fabric()
        inst = Instance("F", VID, "Fabric")
        prep = self.prep(inst)
        self.assertEqual(prep.version_id, f"fabric-loader-0.16.9-{VID}"); self.assertEqual(prep.loader_version, "0.16.9")   # stable preferred over beta
        self.assertIn("-Dfabric.test=1", prep.command)
        cp = prep.command[prep.command.index("-cp") + 1]
        self.assertIn("fabricfoo-1.0.jar", cp); self.assertIn("foo-1.0.jar", cp); self.assertIn(f"{VID}.jar", cp)       # loader libs + vanilla libs + vanilla jar
        self.assertTrue((self.paths.natives_dir(f"fabric-loader-0.16.9-{VID}") / "libfoo.so").is_file())
        lines = []; code, _ = run_game(prep, lines.append); self.assertEqual(code, 0); self.assertIn(f"fabric-loader-0.16.9-{VID}", lines)

    def test_fabric_pinned_version_and_reuse(self):
        build_world(self.srv); self._fabric()
        inst = Instance("F", VID, "Fabric"); inst.loader_version = "0.16.9"; self.prep(inst)
        n = self.srv.hits[f"/fabric/v2/versions/loader/{VID}/0.16.9/profile/json"]; self.prep(inst)
        self.assertEqual(self.srv.hits[f"/fabric/v2/versions/loader/{VID}/0.16.9/profile/json"], n)                   # already installed

    def test_list_versions_all_loaders(self):
        self._fabric(); dl = Downloader(backoff=0.01)
        self.assertEqual(list_versions("Fabric", VID, dl, self.ep), ["0.16.9", "0.17.0-beta"])
        self.srv.add("/forge/promotions.json", {"promos": {f"{VID}-recommended": "47.3.0", f"{VID}-latest": "47.3.5", "1.0-latest": "1"}})
        self.assertEqual(list_versions("Forge", VID, dl, self.ep), ["47.3.0", "47.3.5"])
        xml = b"<metadata><versioning><versions>" + b"".join(f"<version>{v}</version>".encode() for v in ["20.4.1", "21.1.9", "21.1.50", "21.1.100", "21.1.101-beta", "21.0.5"]) + b"</versions></versioning></metadata>"
        self.srv.add("/neo/net/neoforged/neoforge/maven-metadata.xml", xml)
        self.assertEqual(list_versions("NeoForge", "1.21.1", dl, self.ep), ["21.1.100", "21.1.50", "21.1.9", "21.1.101-beta"])
        self.assertEqual(neoforge_prefix("1.21"), "21.0."); self.assertEqual(neoforge_prefix("1.20.4"), "20.4.")
        with self.assertRaises(LoaderError): neoforge_prefix("snapshot")

    @unittest.skipIf(os.name == "nt", "POSIX shell script stands in for java")
    def test_forge_and_neoforge_installer_mechanism(self):
        # the installer step runs "<java> -jar <installer> --installClient <root>"; this script plays the installer
        d = Path(tempfile.mkdtemp()); script = d / "fakejava"
        script.write_text('#!/bin/sh\n[ "$1" = "-jar" ] && [ "$3" = "--installClient" ] || exit 9\n'
                          'ID=$(basename "$2" -installer.jar | sed "s/^forge-//;s/^neoforge-/neoforge-/")\n'
                          'case "$2" in *neoforge*) ID="neoforge-$(echo "$ID" | sed "s/^neoforge-//")";; *) ID="${ID%%-*}-forge-${ID#*-}";; esac\n'
                          'mkdir -p "$4/versions/$ID" && echo \'{"id":"\'$ID\'","inheritsFrom":"1.99","mainClass":"Main","libraries":[]}\' > "$4/versions/$ID/$ID.json"\n'
                          'echo "installer ok token=hunter2hunter2"\n')
        script.chmod(0o755)
        self.srv.add("/forge/net/minecraftforge/forge/1.99-47.3.0/forge-1.99-47.3.0-installer.jar", b"jar")
        self.srv.add("/neo/net/neoforged/neoforge/21.1.50/neoforge-21.1.50-installer.jar", b"jar")
        dl = Downloader(backoff=0.01)
        r = install_loader("Forge", "1.99", "47.3.0", self.paths, dl, script, self.ep)
        self.assertEqual(r.version_id, "1.99-forge-47.3.0"); self.assertTrue((self.root / "launcher_profiles.json").is_file())
        self.assertEqual(find_installed("Forge", "1.99", "47.3.0", self.paths), "1.99-forge-47.3.0")
        r2 = install_loader("NeoForge", "1.21.1", "21.1.50", self.paths, dl, script, self.ep); self.assertEqual(r2.version_id, "neoforge-21.1.50")
        n = self.srv.hits["/forge/net/minecraftforge/forge/1.99-47.3.0/forge-1.99-47.3.0-installer.jar"]
        install_loader("Forge", "1.99", "47.3.0", self.paths, dl, script, self.ep)
        self.assertEqual(self.srv.hits["/forge/net/minecraftforge/forge/1.99-47.3.0/forge-1.99-47.3.0-installer.jar"], n)  # reuse, no reinstall

    @unittest.skipIf(os.name == "nt", "POSIX shell script stands in for java")
    def test_failing_installer_reports_output(self):
        d = Path(tempfile.mkdtemp()); script = d / "bad"; script.write_text("#!/bin/sh\necho 'boom: cannot reach maven'\nexit 3\n"); script.chmod(0o755)
        self.srv.add("/forge/net/minecraftforge/forge/1.99-1.0/forge-1.99-1.0-installer.jar", b"jar")
        with self.assertRaises(LoaderError) as cm: install_loader("Forge", "1.99", "1.0", self.paths, Downloader(backoff=0.01), script, self.ep)
        self.assertIn("boom", str(cm.exception))

    def test_missing_forge_installer_is_a_clear_error(self):
        with self.assertRaises(LoaderError): install_loader("Forge", "1.99", "9.9.9", self.paths, Downloader(retries=0, backoff=0.01), Path("/usr/bin/java"), self.ep)


if __name__ == "__main__":
    unittest.main(verbosity=2)
