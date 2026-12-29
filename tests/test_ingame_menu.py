"""The black hole menu inside Minecraft: which instances get it, what the game is told, the files that are shipped, and the Launch button.

What the menu looks like cannot be tested here, it needs the real game: see docs/INGAME_MENU.md."""
import json, re, struct, time, types, unittest, zipfile
from unittest import mock
from gui_helpers import *
from test_main_window import WindowTest
from suffer.app_context import PAGE_HOME, PAGE_SETTINGS
from suffer.cloud.mapping import SETTINGS_KEYS
from suffer.core import ingame
from suffer.core.config import THEME_IDS, Settings
from suffer.core.instances import Instance
from suffer.minecraft.launch import analyze_exit, split_args
from suffer.paths import INGAME_DIR

SOURCES = ROOT / "ingame_menu" / "src"
JARS = {"26.3": 69, "1.21.11": 65}                       # Minecraft version -> class file version (Java 25, Java 21)


def properties(jvm_args: str) -> dict:
    return dict(a[2:].split("=", 1) for a in split_args(jvm_args) if a.startswith("-D"))


class WhichInstancesTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(ingame.versions(), ["26.3", "1.21.11"]); self.assertEqual(ingame.needs(), "Fabric with Minecraft 26.3 or 1.21.11")

    def test_fabric_instances_get_the_file_of_their_version(self):
        for mc, jar in (("26.3", "26.3"), ("26.3.1", "26.3"), ("1.21.11", "1.21.11")):
            self.assertEqual(ingame.menu_for(mc, "Fabric"), INGAME_DIR / f"suffer-menu-{jar}.jar", mc)

    def test_everything_else_keeps_its_own_menu(self):
        for mc in ("1.21.1", "1.21.10", "1.21.110", "1.21.11.1", "1.21.11-rc1", "26.30", "26.2", "26.3-snapshot-1", "1.8.9", ""): self.assertIsNone(ingame.menu_for(mc, "Fabric"), mc)
        for loader in ("Vanilla", "Forge", "NeoForge", "Quilt"): self.assertIsNone(ingame.menu_for("26.3", loader), loader)

    def test_a_launcher_without_the_files_starts_the_game_as_before(self):
        with mock.patch.object(ingame, "INGAME_DIR", ROOT / "does-not-exist"): self.assertEqual(ingame.versions(), []); self.assertIsNone(ingame.menu_for("26.3", "Fabric"))


class StartArgumentsTests(GuiTest):
    def setUp(self):
        super().setUp(); self.mods = self.tmp / "mods"; self.mods.mkdir(); self.files = self.tmp / "Kara Delik ü" / "in game"; self.files.mkdir(parents=True)
        self.jar = self.files / "suffer-menu-26.3.jar"; self.video = self.files / "blackhole.sfv"; self.video.write_bytes(b"x")
        p = mock.patch.object(ingame, "INGAME_DIR", self.files); p.start(); self.addCleanup(p.stop)

    def made(self, own="") -> list: return split_args(ingame.start_arguments(self.jar, "redshift", self.mods, own))

    def test_menu_video_and_colours_also_with_spaces_in_the_path(self):
        self.assertEqual(self.made(), [f"-Dfabric.addMods={self.jar}", f"-Dsuffer.menu.video={self.video}", "-Dsuffer.menu.theme=redshift"])

    def test_the_players_own_arguments_stay(self):
        self.assertEqual(self.made('-Xss2M "-Dmy.path=C:/a b" -XX:+UseZGC')[:3], ["-Xss2M", "-Dmy.path=C:/a b", "-XX:+UseZGC"]); self.assertEqual(len(self.made("-Xss2M")), 4)

    def test_mods_the_player_adds_the_same_way_are_kept(self):
        import os
        args = self.made('-Dfabric.addMods=C:/one.jar -Xss2M "-Dfabric.addMods=C:/my mods/two.jar"'); add = [a for a in args if a.startswith("-Dfabric.addMods=")]
        self.assertEqual(add, ["-Dfabric.addMods=" + os.pathsep.join(["C:/one.jar", "C:/my mods/two.jar", str(self.jar)])]); self.assertIn("-Xss2M", args)

    def test_never_twice_if_the_player_put_it_into_the_mods_folder(self):
        (self.mods / "suffer-menu-26.3.jar").write_bytes(b""); args = self.made(); self.assertFalse([a for a in args if "addMods" in a]); self.assertIn("-Dsuffer.menu.theme=redshift", args)

    def test_without_the_video_the_menu_shows_its_still_image(self): self.video.unlink(); self.assertFalse([a for a in self.made() if "video" in a])

    def test_an_instance_without_a_mods_folder(self): self.mods.rmdir(); self.assertEqual(len(self.made()), 3)

    def test_the_opening_scene_can_be_left_out(self): self.assertEqual(split_args(ingame.start_arguments(self.jar, "redshift", self.mods, "-Xss2M", False)), [*self.made("-Xss2M"), "-Dsuffer.menu.opening=off"])


class LaunchConfigTests(GuiTest):
    def ctx(self, **settings):
        c = make_context(self.tmp, 0, **settings); self.fabric, self.vanilla = Instance("Space", "26.3", "Fabric"), Instance("Plain", "26.3", "Vanilla"); c.add_instance(self.fabric); c.add_instance(self.vanilla); return c

    def test_only_fabric_is_changed(self):
        c = self.ctx(jvm_args="-Xss2M", theme="blueshift"); p = properties(c.launch_config(self.fabric).jvm_args)
        self.assertEqual(p, {"fabric.addMods": str(INGAME_DIR / "suffer-menu-26.3.jar"), "suffer.menu.video": str(INGAME_DIR / "blackhole.sfv"), "suffer.menu.theme": "blueshift"})
        self.assertEqual(c.launch_config(self.vanilla).jvm_args, "-Xss2M")

    def test_nothing_is_written_into_settings_or_instance(self):
        c = self.ctx(jvm_args="-Xss2M"); self.fabric.jvm_args = "-Xss4M"; self.assertEqual(split_args(c.launch_config(self.fabric).jvm_args)[0], "-Xss4M"); self.assertEqual((self.fabric.jvm_args, c.settings.jvm_args), ("-Xss4M", "-Xss2M"))
        self.assertEqual([p.name for p in c.instance_dir(self.fabric).rglob("*.jar")], [])

    def test_switched_off(self): self.assertEqual(self.ctx(ingame_menu=False).launch_config(self.fabric).jvm_args, "")

    def test_opening_scene_follows_its_setting(self):
        c = self.ctx(); self.assertNotIn("suffer.menu.opening", properties(c.launch_config(self.fabric).jvm_args)); c.settings.ingame_opening = False; self.assertEqual(properties(c.launch_config(self.fabric).jvm_args)["suffer.menu.opening"], "off")
        c.settings.ingame_menu = False; self.assertEqual(c.launch_config(self.fabric).jvm_args, "")

    def test_colours_follow_the_theme(self):
        c = self.ctx()
        for t in THEME_IDS: c.settings.theme = t; self.assertEqual(properties(c.launch_config(self.fabric).jvm_args)["suffer.menu.theme"], t)

    def test_the_log_says_why_there_is_no_menu(self):
        c = self.ctx()
        with mock.patch.object(c.launcher, "launch"):
            c.select(self.vanilla.id); c.launch_selected(); self.assertIn("The black hole menu needs Fabric with Minecraft 26.3 or 1.21.11.", c.logs[-1])
            c.select(self.fabric.id); c.launch_selected(); self.assertEqual(list(c.logs), [])
            c.settings.ingame_menu = False; c.select(self.vanilla.id); c.launch_selected(); self.assertEqual(list(c.logs), [])


class ShippedFilesTests(unittest.TestCase):
    def test_mod_files(self):
        for mc, java in JARS.items():
            with self.subTest(mc), zipfile.ZipFile(INGAME_DIR / f"suffer-menu-{mc}.jar") as z:
                self.assertIsNone(z.testzip()); names = z.namelist(); mod = json.loads(z.read("fabric.mod.json")); self.assertEqual((mod["id"], mod["environment"]), ("suffer_menu", "client")); self.assertRegex(mod["version"], r"^\d+\.\d+\.\d+$")
                self.assertEqual(mod["depends"]["minecraft"].lstrip("~"), mc); self.assertNotIn("fabric-api", mod["depends"], "the menu needs no other mod")
                mixins = json.loads(z.read(mod["mixins"][0])); self.assertEqual((mixins["required"], mixins["injectors"]["defaultRequire"]), (False, 0), "a problem must never stop the game")
                for c in [*mod["entrypoints"]["client"], *(f'{mixins["package"]}.{m}' for m in mixins["client"])]: self.assertIn(c.replace(".", "/") + ".class", names)
                self.assertEqual({struct.unpack(">H", z.read(n)[6:8])[0] for n in names if n.endswith(".class")}, {java}); self.assertIn("LICENSE-Roboto.txt", names); self.assertFalse([n for n in names if "probe" in n], "the test tool is not shipped")

    def test_built_from_the_sources_in_this_folder(self):
        common = SOURCES / "common" / "resources"
        for mc in JARS:
            with zipfile.ZipFile(INGAME_DIR / f"suffer-menu-{mc}.jar") as z:
                for f in (p for p in common.rglob("*") if p.is_file()): self.assertEqual(z.read(f.relative_to(common).as_posix()), f.read_bytes(), f"{mc}: {f.name} has changed, build the menu again")
                for folder in ("common", f"mc{mc}"):
                    for f in (SOURCES / folder / "java").rglob("*.java"): self.assertIn(f.relative_to(SOURCES / folder / "java").with_suffix(".class").as_posix(), z.namelist())

    def test_steve_and_the_mojang_logo_are_not_shipped(self):
        """The opening scene reads them from the game that is running; the only picture in the mod is the menu's own."""
        for mc in JARS:
            with zipfile.ZipFile(INGAME_DIR / f"suffer-menu-{mc}.jar") as z: self.assertEqual([n for n in z.namelist() if n.lower().endswith((".png", ".jpg", ".ogg"))], ["assets/suffer_menu/ui.png"])

    def test_steve_and_the_logo_fall_in_the_same_way(self):
        """The movement is calculated twice: in Java for Steve and his island, in a shader for the logo."""
        java, shader = (SOURCES / "common/java/suffer/menu/Pull.java").read_text(encoding="utf-8"), (SOURCES / "common/resources/assets/suffer_menu/shaders/logo.fsh").read_text(encoding="utf-8")
        numbers = [[float(n) for n in re.search(r"TURN = ([\d.]+)f?, FLAT = ([\d.]+)f?;", t).groups()] for t in (java, shader)]; self.assertEqual(numbers[0], numbers[1])

    def test_every_launcher_theme_exists_in_the_menu(self):
        java = (SOURCES / "common/java/suffer/menu/Theme.java").read_text(encoding="utf-8"); self.assertEqual(set(re.findall(r'new Theme\("(\w+)"', java)), set(THEME_IDS))

    def film(self, data: bytes):
        self.assertEqual(data[:4], b"SFV1"); n = struct.unpack("<I", data[4:8])[0]; head = json.loads(data[8:8 + n]); at, images = 8 + n, []
        for s in head["sizes"]: images.append(data[at:at + s]); at += s
        self.assertEqual(at, len(data)); return head, images

    def test_video(self):
        head, images = self.film((INGAME_DIR / "blackhole.sfv").read_bytes()); self.assertEqual((head["width"], head["height"], head["fps"], len(images)), (1600, 900, 20, 240)); self.assertEqual(len(head["hole"]), 240)
        for i in images: self.assertEqual((i[:2], i[-2:]), (b"\xff\xd8", b"\xff\xd9"))
        for x, y, r in head["hole"]: self.assertTrue(.5 < x < .8 and .3 < y < .7 and .1 < r < .4, (x, y, r))

    def test_video_loops_without_a_jump(self):
        _, images = self.film((INGAME_DIR / "blackhole.sfv").read_bytes())
        def small(i): p = QImage.fromData(images[i]); self.assertEqual((p.width(), p.height()), (1600, 900)); s = p.convertToFormat(QImage.Format.Format_Grayscale8).scaled(160, 90, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); return b"".join(bytes(s.constScanLine(y))[:160] for y in range(90))
        def far(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)
        last, first, second = small(239), small(0), small(1); self.assertGreater(far(first, b"\0" * len(first)), 5, "the video is not black"); self.assertLess(far(last, first), 1.6 * far(first, second) + .2)

    def test_still_image_inside_the_mod(self): head, images = self.film((SOURCES / "common/resources/assets/suffer_menu/still.sfv").read_bytes()); self.assertEqual((len(images), len(head["hole"])), (1, 1))


class SettingTests(WindowTest):
    def test_on_by_default_and_never_broken_by_a_damaged_file(self):
        for name in ("ingame_menu", "ingame_opening"):
            self.assertTrue(getattr(Settings(), name)); f = self.tmp / "s.json"
            for raw, want in ((False, False), (True, True), ("yes", True), (None, True), (0, True)): f.write_text(json.dumps({name: raw}), encoding="utf-8"); self.assertIs(getattr(Settings.load(f), name), want, raw)
            self.assertNotIn(name, SETTINGS_KEYS)

    def test_switch_on_the_appearance_page(self):
        w = self.window(); w.go(PAGE_SETTINGS); p = w.pages[PAGE_SETTINGS]; p.show_section("Appearance"); pump(); self.assertTrue(p.ingame.isChecked()); self.assertTrue(p.ingame.isVisible()); p.ingame.click(); self.assertFalse(self.saved()["ingame_menu"])
        self.ctx.settings.ingame_menu = True; self.ctx.apply_settings(); self.assertTrue(p.ingame.isChecked())

    def test_switch_of_the_opening_scene(self):
        w = self.window(); w.go(PAGE_SETTINGS); p = w.pages[PAGE_SETTINGS]; p.show_section("Appearance"); pump(); self.assertTrue(p.opening.isChecked()); self.assertTrue(p.opening.isEnabled()); p.opening.click(); self.assertFalse(self.saved()["ingame_opening"]); self.assertTrue(self.saved()["ingame_menu"])
        p.ingame.click(); self.assertFalse(p.opening.isEnabled(), "without the menu there is no scene"); p.ingame.click(); self.assertTrue(p.opening.isEnabled()); self.assertFalse(p.opening.isChecked())

    def test_home_shows_which_menu_a_profile_opens_with(self):
        w = self.window(0); home = w.pages[PAGE_HOME]; f, v = Instance("Space", "26.3", "Fabric"), Instance("Plain", "26.3", "Vanilla"); self.ctx.add_instance(f); self.ctx.add_instance(v)
        self.ctx.select(f.id); self.assertEqual(home.c_menu.text(), "Black hole menu"); self.ctx.select(v.id); self.assertEqual(home.c_menu.text(), "Original menu"); self.assertIn("needs Fabric with Minecraft 26.3 or 1.21.11", home.c_menu.toolTip())
        self.ctx.settings.ingame_menu = False; w.go(PAGE_SETTINGS); w.go(PAGE_HOME); self.assertFalse(home.c_menu.isVisible())

    def test_starting_a_profile_without_the_menu_says_so_once(self):
        self.window(0); f, v = Instance("Space", "26.3", "Fabric"), Instance("Plain", "26.3", "Vanilla"); self.ctx.add_instance(f); self.ctx.add_instance(v); said = []; self.ctx.notice.connect(lambda title, text, tone: said.append((title, text, tone)))
        with mock.patch.object(self.ctx.launcher, "launch"):
            for i in (f, v, v, f): self.ctx.select(i.id); self.ctx.launch_selected()
            self.assertEqual(said, [("“Plain” opens with Minecraft's own menu", "The black hole menu needs Fabric with Minecraft 26.3 or 1.21.11.", "info")])
            self.ctx.settings.ingame_menu = False; self.ctx._own_menu_said.clear(); self.ctx.select(v.id); self.ctx.launch_selected(); self.assertEqual(len(said), 1)


class LaunchButtonTests(WindowTest):
    """The button turns into Cancel at the first click: a double click used to stop the launch it had just started."""
    def setUp(self):
        super().setUp(); self.now = 1000.0; p = mock.patch("suffer.app_context.time", types.SimpleNamespace(monotonic=lambda: self.now)); p.start(); self.addCleanup(p.stop)
        w = self.window(); L = self.ctx.launcher; self.buttons = (w.pages[PAGE_HOME].play, w.bar.launch); self.starts, self.stops = [], []
        def launch(inst, *_): self.starts.append(inst.id); L.running_id = inst.id; L._set_phase("preparing")
        def cancel(): self.stops.append(1); L.reset()
        for name, f in (("launch", launch), ("cancel", cancel)): p = mock.patch.object(L, name, side_effect=f); p.start(); self.addCleanup(p.stop)

    def click(self, b, after=0.0): self.now += after; QTest.mouseClick(b, Qt.MouseButton.LeftButton)

    def test_double_click_starts_once(self):
        for b in self.buttons:
            self.starts.clear(); self.stops.clear(); self.click(b, 5); self.click(b, .15); self.click(b, .2); self.assertEqual((len(self.starts), len(self.stops), b.text()), (1, 0, "Cancel")); self.click(b, 1); self.assertEqual((len(self.starts), len(self.stops), b.text()), (1, 1, "Launch"))

    def test_double_click_on_cancel_does_not_start_again(self):
        b = self.buttons[0]; self.click(b); self.click(b, 3); self.click(b, .15); self.assertEqual((len(self.starts), len(self.stops)), (1, 1)); self.click(b, 1); self.assertEqual(len(self.starts), 2)

    def test_the_events_of_a_real_double_click(self):
        def double(): left = Qt.MouseButton.LeftButton; QTest.mouseClick(self.buttons[0], left); QTest.mouseDClick(self.buttons[0], left); QTest.mouseRelease(self.buttons[0], left)
        double(); self.assertEqual((len(self.starts), len(self.stops)), (1, 0)); self.ctx.launcher.reset(); self.starts.clear()
        with mock.patch("suffer.app_context.DOUBLE_CLICK_S", -1): double(); self.assertEqual((len(self.starts), len(self.stops)), (1, 1), "without the protection the second click cancels")

    def test_a_cancelled_launch_is_said(self):
        seen = []; self.ctx.notice.connect(lambda *a: seen.append(a)); i = self.ctx.selected().id; self.ctx._on_finished(i, False, "Cancelled"); self.assertEqual(seen, [("Launch cancelled", "Minecraft was not started.", "info")])
        with mock.patch("suffer.pages.home.LiquidGlassMessageBox"): self.ctx._on_finished(i, False, "Java is missing")
        self.ctx._on_finished(i, True, ""); self.assertEqual(len(seen), 1)


class CrashHintTests(GuiTest):
    def hints(self, line: str) -> str: return " ".join(analyze_exit(self.tmp, 1, [line], time.time()).hints)

    def test_a_crash_with_the_menu_says_how_to_switch_it_off(self):
        self.assertIn("Settings → Appearance", self.hints("\tat knot//suffer.menu.Backdrop.draw(Backdrop.java:91)")); self.assertIn("Settings → Appearance", self.hints("\tat suffer.menu.Video.show(Video.java:131)"))

    def test_other_crashes_do_not_blame_it(self):
        for line in ("\tat knot//net.minecraft.client.Minecraft.run(Minecraft.java:967)", "\tsuffer_menu: Suffer Menu 1.0.0", "-Dsuffer.menu.theme=redshift", "[Suffer Menu] Liquid Black Hole menu, theme redshift"): self.assertNotIn("black hole", self.hints(line), line)


if __name__ == "__main__":
    unittest.main()
