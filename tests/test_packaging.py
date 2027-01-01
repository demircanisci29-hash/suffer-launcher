"""The Windows program: is everything the launcher reads at run time packed, and does the self-test of a finished program work? And the desktop shortcut."""
import json, re, struct, subprocess, sys, unittest
from unittest import mock
from gui_helpers import *
from suffer import __version__, selftest
from suffer.window import MainWindow

SPEC = (ROOT / "packaging" / "suffer-launcher.spec").read_text(encoding="utf-8")


class RecipeTests(unittest.TestCase):
    def test_every_file_the_program_reads_is_packed(self):
        """New data files next to the code or in the asset folders must be added to the recipe."""
        for f in (p for p in (ROOT / "suffer").rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc", ".frag")): self.assertIn(f'"{f.name}"', SPEC, f"{f.relative_to(ROOT)} is missing in the program")
        for folder in ('"backgrounds" / "blackhole"', '"ingame"', '"packs"'): self.assertIn(f'(str(ROOT / "assets" / {folder}), ', SPEC)

    def test_recipe_and_requirements(self):
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+(-\w+)?$"); pinned = (ROOT / "packaging" / "requirements-build.txt").read_text(encoding="utf-8"); names = {re.split(r"[<>=]", x)[0].strip().lower() for x in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")}
        for n in names: self.assertRegex(pinned.lower(), rf"(?m)^{n}==", "the build uses exact versions")
        for lic in ("LGPL-3.0", "GPL-3.0", "LGPL-2.1"): self.assertGreater((ROOT / "packaging" / "licenses" / f"{lic}.txt").stat().st_size, 7000)


class SelfTestTests(GuiTest):
    def run_it(self, *more, launch=None) -> tuple[int, dict]:
        w = self.keep(MainWindow(make_context(self.tmp, 1, background="video"))); w.ctx._providers = {}; report = self.tmp / "report.json"
        with mock.patch.object(w.ctx, "launch_selected", side_effect=lambda: launch(w.ctx)): code = selftest.run(app(), w, [str(report), *more])
        return code, json.loads(report.read_text(encoding="utf-8"))

    def test_passes_and_leaves_a_report_with_a_picture(self):
        code, out = self.run_it(); self.assertEqual((code, out["problems"], out["version"], out["ingame"]), (0, [], __version__, ["26.3", "1.21.11"])); self.assertGreater(QImage(str(self.tmp / "report.png")).width(), 900)

    def test_a_missing_part_is_reported(self):
        with mock.patch.object(selftest.ingame, "versions", return_value=[]): code, out = self.run_it(); self.assertEqual((code, out["problems"]), (1, ["the menu for Minecraft is missing"]))

    def test_a_failed_launch_does_not_wait_for_somebody_to_close_the_dialog(self):
        code, out = self.run_it("launch", launch=lambda ctx: ctx.launchDone.emit("x", False, "Java is missing")); self.assertEqual((code, out["problems"], out["launch"], len(out["dialogs"])), (1, ["the game was not started"], [[False, "Java is missing"]], 1))

    def test_a_finished_game_is_a_success(self): code, out = self.run_it("launch", launch=lambda ctx: ctx.launchDone.emit("x", True, "")); self.assertEqual((code, out["problems"], out["dialogs"]), (0, [], []))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class ShortcutTests(GuiTest):
    def test_shortcut_starts_this_folder_without_a_console(self):
        sys.path.insert(0, str(ROOT / "tools")); self.addCleanup(sys.path.remove, str(ROOT / "tools")); import make_shortcut
        folder = self.tmp / "Masa üstü"; folder.mkdir(); made = make_shortcut.make_shortcut(str(folder)); self.assertEqual(made, folder / "Suffer Launcher.lnk"); self.assertTrue(made.is_file())
        read = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $s = (New-Object -ComObject WScript.Shell).CreateShortcut($args[0]); $s.TargetPath; $s.Arguments; $s.WorkingDirectory; $s.IconLocation"; script = self.tmp / "read.ps1"; script.write_text(read, encoding="utf-8-sig")
        target, arguments, start_in, icon = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(made)], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()[:4]
        self.assertEqual(Path(target).name.lower(), "pythonw.exe"); self.assertTrue(Path(target).is_file()); self.assertEqual(arguments, f'"{ROOT / "main.py"}"'); self.assertEqual(Path(start_in), ROOT); self.assertEqual(Path(icon.rsplit(",", 1)[0]), ROOT / "assets" / "launcher.ico")

    def test_icon_has_every_size(self):
        b = (ROOT / "assets" / "launcher.ico").read_bytes(); _, kind, n = struct.unpack("<HHH", b[:6]); self.assertEqual((kind, n), (1, 7)); self.assertEqual([b[6 + 16 * i] or 256 for i in range(n)], [16, 24, 32, 48, 64, 128, 256])


if __name__ == "__main__":
    unittest.main()
