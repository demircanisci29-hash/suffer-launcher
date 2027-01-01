"""The resource pack with the black hole behind the inventory (suffer/core/gamepack.py) and its button on the Resource Packs page."""
import io, json, struct, types, unittest, zipfile, zlib
from unittest import mock
from gui_helpers import *
from suffer.app_context import PAGE_PACKS
from suffer.core import gamepack
from suffer.core.instances import Instance
from suffer.core.packs import get_active_packs, list_resourcepacks
from suffer.ui.liquid.tokens import THEMES
from suffer.window import MainWindow

T = "assets/minecraft/textures/"


def chunks(png: bytes):
    """The parts of a PNG file; a wrong checksum is an error."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"; at = 8
    while at < len(png):
        n, kind = struct.unpack(">I", png[at:at + 4])[0], png[at + 4:at + 8]; data = png[at + 8:at + 8 + n]
        assert struct.unpack(">I", png[at + 8 + n:at + 12 + n])[0] == zlib.crc32(kind + data), kind
        yield kind, data; at += 12 + n


class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app(); cls.packs = {t: zipfile.ZipFile(io.BytesIO(gamepack.build(t))) for t in gamepack.GAS}

    def picture(self, theme: str, name: str) -> QImage:
        i = QImage.fromData(self.packs[theme].read(T + name + ".png")); self.assertFalse(i.isNull(), name); return i.convertToFormat(QImage.Format.Format_ARGB32)

    def test_every_theme_of_the_launcher_has_its_pack(self):
        self.assertEqual(set(gamepack.GAS), set(THEMES))
        for t, z in self.packs.items():
            names = z.namelist(); self.assertEqual(len(names), len(set(names))); self.assertIsNone(z.testzip()); self.assertTrue(all(n in ("pack.mcmeta", "pack.png") or n.startswith(("assets/minecraft/", "mc_")) for n in names))
            self.assertEqual(sorted(names), sorted(self.packs["redshift"].namelist()), "the same pictures in every colour")

    def test_minecraft_accepts_it(self):
        for t, z in self.packs.items():
            m = json.loads(z.read("pack.mcmeta")); self.assertEqual(m["pack"]["min_format"], 75); self.assertEqual(m["pack"]["max_format"][0], 97); self.assertEqual(m["suffer"], {"theme": t, "drawn": gamepack.DRAWN}); self.assertIn(gamepack.TITLES[t], m["pack"]["description"][1]["text"])
            self.assertEqual({e["directory"]: e["min_format"][0] for e in m["overlays"]["entries"]}, {"mc_1_21_11": 75, "mc_26_3": 97})
            for n in z.namelist():
                if n.endswith(".mcmeta"): json.loads(z.read(n)); self.assertTrue(n == "pack.mcmeta" or n[:-7] in z.namelist(), n)
                if n.endswith(".png"): self.assertEqual([k for k, _ in chunks(z.read(n))][-1], b"IEND")

    def test_titles_are_light(self):
        """The game writes the names of its windows in dark grey, which nobody could read on a black hole."""
        for n in ("mc_1_21_11/assets/minecraft/shaders/core/rendertype_text.vsh", "mc_26_3/assets/minecraft/shaders/core/text.vsh"):
            s = self.packs["redshift"].read(n).decode(); self.assertIn("#version", s); self.assertEqual(s.count("{"), s.count("}")); self.assertIn("0.90, 0.88, 0.98", s)

    def test_windows_show_the_hole_in_the_colours_of_the_theme(self):
        for n in ("gui/container/inventory", "gui/container/generic_54", "gui/container/crafting_table", "gui/container/furnace", "gui/container/creative_inventory/tab_items", "gui/recipe_book"):
            for t in self.packs:
                i = self.picture(t, n); self.assertEqual((i.width(), i.height()), (1024, 1024), n); self.assertEqual(i.pixelColor(1020, 1020).alpha(), 0, "nothing outside of the window")
                px = [i.pixelColor(x, y) for x in range(0, 704, 8) for y in range(0, 530, 8)]; ramp = {gamepack.gas(t, v / 239) for v in range(240)}
                self.assertEqual({(c.red(), c.green(), c.blue()) for c in px if c.alpha() == 255} - ramp, set(), (n, t)); self.assertGreater(max(c.lightness() for c in px), 150, "the gas shines"); self.assertGreater(sum(c.lightness() < 40 for c in px), len(px) * .4, "mostly dark, things in it must be seen")

    def test_slots_are_where_the_game_puts_things(self):
        """The middle of a slot is darker than the glass around it; one picture has four pixels for every pixel of the window."""
        i = self.picture("redshift", "gui/container/inventory")
        for x in range(9):
            for y in (84, 102, 120, 142): edge = i.pixelColor((8 + 18 * x + 8) * 4, (y - 1) * 4 + 2); inside = i.pixelColor((8 + 18 * x + 8) * 4, (y + 8) * 4); self.assertGreaterEqual(edge.lightness() + 60, inside.lightness(), (x, y))

    def test_recolouring_keeps_the_picture(self):
        with zipfile.ZipFile(gamepack.SOURCE) as z: png = z.read("window/" + T + "gui/container/inventory.png")
        new = gamepack.recolour(png, gamepack.palette("blueshift")); a, b = dict(chunks(png)), dict(chunks(new)); self.assertEqual(a[b"IDAT"], b[b"IDAT"]); self.assertEqual(a[b"tRNS"], b[b"tRNS"]); self.assertEqual(b[b"PLTE"], gamepack.palette("blueshift")); self.assertEqual(len(b[b"PLTE"]), 768)

    def test_gas(self):
        self.assertEqual(gamepack.gas("redshift", 0), (5, 2, 4)); self.assertEqual(gamepack.gas("redshift", 1), (255, 252, 242)); self.assertEqual(gamepack.gas("blueshift", .32), (0x14, 0x4E, 0xB0)); self.assertEqual(gamepack.gas("blueshift", 7), (255, 255, 255))

    def test_an_unknown_theme_gets_the_first_one(self): self.assertEqual(json.loads(zipfile.ZipFile(io.BytesIO(gamepack.build("nothing"))).read("pack.mcmeta"))["suffer"]["theme"], "liquid_blackhole")

    def test_which_versions(self): self.assertEqual([gamepack.fits(v) for v in ("26.3", "1.21.11", "1.21.4", "26.4.1", "1.8.9")], [True, True, False, False, False])


class InstallTests(GuiTest):
    def test_install_switches_it_on_and_leaves_the_rest(self):
        d = self.tmp / "game"; d.mkdir(); (d / "options.txt").write_text('version:4671\nresourcePacks:["vanilla","fabric","file/Faithful.zip"]\nguiScale:3\n', encoding="utf-8"); self.assertEqual(gamepack.state(d, "redshift"), "add")
        p = gamepack.install(d, "redshift"); self.assertEqual(p, d / "resourcepacks" / "Suffer Black Hole.zip"); self.assertEqual(get_active_packs(d), ["vanilla", "fabric", "file/Faithful.zip", "file/Suffer Black Hole.zip"]); self.assertEqual((d / "options.txt").read_text(encoding="utf-8").splitlines()[::2], ["version:4671", "guiScale:3"])
        self.assertEqual([(e.name, e.enabled) for e in list_resourcepacks(d)], [("Suffer Black Hole", True)]); self.assertEqual((gamepack.state(d, "redshift"), gamepack.state(d, "blueshift")), ("", "recolour")); self.assertEqual([x.name for x in p.parent.iterdir()], [p.name], "no half-written file stays")
        gamepack.install(d, "blueshift"); self.assertEqual((gamepack.state(d, "redshift"), gamepack.state(d, "blueshift")), ("recolour", "")); self.assertEqual(get_active_packs(d).count("file/Suffer Black Hole.zip"), 1)

    def test_a_damaged_or_older_pack_is_replaced(self):
        d = self.tmp / "game"; (d / "resourcepacks").mkdir(parents=True); p = d / "resourcepacks" / gamepack.NAME; p.write_bytes(b"no zip"); self.assertEqual(gamepack.state(d, "redshift"), "update"); gamepack.install(d, "redshift"); self.assertEqual(gamepack.state(d, "redshift"), "")
        with mock.patch.object(gamepack, "DRAWN", 2): self.assertEqual(gamepack.state(d, "redshift"), "update")

    def test_a_failed_write_leaves_the_old_pack(self):
        d = self.tmp / "game"; d.mkdir(); p = gamepack.install(d, "redshift"); old = p.read_bytes()
        with mock.patch.object(gamepack.os, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError): gamepack.install(d, "blueshift")
        self.assertEqual(p.read_bytes(), old); self.assertEqual([x.name for x in p.parent.iterdir()], [p.name])


class PageTests(GuiTest):
    def page(self, version="1.21.11", **settings):
        self.ctx = make_context(self.tmp, 0, **settings); self.ctx.add_instance(Instance("World", version, "Fabric")); self.ctx._providers = {"modrinth": types.SimpleNamespace(search=lambda *a: types.SimpleNamespace(projects=[], total=0))}
        w = self.shown(MainWindow(self.ctx), (1240, 760)); w.go(PAGE_PACKS); pump(30); self.w = w; return w.pages[PAGE_PACKS]

    def test_one_click(self):
        page = self.page(theme="redshift"); b = page.b_hole; self.assertTrue(b.isVisible()); self.assertEqual(b.text(), "Add black hole pack"); b.click(); self.assertFalse(b.isEnabled(), "not twice at once"); until(lambda: b.isEnabled(), 10)
        d = self.ctx.instance_dir(self.ctx.selected()); self.assertFalse(b.isVisible(), "nothing left to do"); self.assertEqual([(r.title, r.toggle.isChecked()) for r in page.item_rows()], [("Suffer Black Hole", True)]); self.assertIn("1 of 1", page.summary.fullText()); self.assertEqual(gamepack.state(d, "redshift"), ""); self.assertEqual(self.w.toasts.items[-1].tone, "success")
        self.ctx.settings.theme = "blueshift"; page.on_show(); self.assertTrue(b.isVisible()); self.assertEqual(b.text(), "Recolour black hole pack"); b.click(); until(lambda: b.isEnabled(), 10); self.assertEqual(gamepack.state(d, "blueshift"), "")
        with mock.patch("suffer.pages.listpage.ask", return_value=True): page._confirm_delete(page._entries[0])
        self.assertEqual(page.item_rows(), []); self.assertEqual(b.text(), "Add black hole pack"); self.assertTrue(b.isVisible())

    def test_not_for_other_versions(self): self.assertFalse(self.page("1.21.4").b_hole.isVisible())

    def test_not_while_the_game_is_running(self):
        page = self.page(); i = self.ctx.selected()
        with mock.patch.object(self.ctx.launcher, "running_id", i.id), mock.patch("suffer.pages.packs.warn") as warn: page.add_hole()
        warn.assert_called_once(); self.assertEqual(list_resourcepacks(self.ctx.instance_dir(i)), [])

    def test_an_error_is_shown(self):
        page = self.page()
        with mock.patch.object(gamepack, "install", side_effect=OSError("disk full")), mock.patch("suffer.pages.packs.warn") as warn: page.b_hole.click(); until(lambda: page.b_hole.isEnabled(), 10)
        self.assertIn("disk full", warn.call_args.args[-1]); self.assertTrue(page.b_hole.isVisible())


if __name__ == "__main__": unittest.main()
