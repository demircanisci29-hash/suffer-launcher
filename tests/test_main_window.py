"""The whole launcher window on an invisible screen: start-up, navigation, launch controls, settings, dialogs, sizes, keyboard."""
import json, logging, types, unittest
from unittest import mock
from gui_helpers import *
from helpers import make_zip
from PySide6.QtWidgets import QAbstractButton
from suffer.app_context import (PAGE_ACCOUNTS, PAGE_CLOUD, PAGE_DOWNLOADS, PAGE_HOME, PAGE_INSTANCES, PAGE_MODS, PAGE_PACKS, PAGE_SCREENSHOTS, PAGE_SETTINGS, PAGE_STORE, PAGE_WORLDS)
from suffer.core.config import Settings
from suffer.ui.liquid import LiquidScrollArea
from suffer.window import MainWindow

PAGES = (PAGE_HOME, PAGE_INSTANCES, PAGE_MODS, PAGE_STORE, PAGE_WORLDS, PAGE_SCREENSHOTS, PAGE_DOWNLOADS, PAGE_CLOUD, PAGE_PACKS, PAGE_ACCOUNTS, PAGE_SETTINGS)


class WindowTest(GuiTest):
    def window(self, instances=2, size=(1240, 760), **settings) -> MainWindow:
        self.ctx = make_context(self.tmp, instances, **settings); p = types.SimpleNamespace(search=lambda *a: types.SimpleNamespace(projects=[], total=0)); self.ctx._providers = {"modrinth": p}             # no network in tests
        w = self.shown(MainWindow(self.ctx), size); pump(30); return w

    def setUp(self):
        super().setUp(); self._handlers = logging.getLogger().handlers[:]
        for target in ("suffer.pages.settings.LOG_DIR", "suffer.paths.LOG_DIR"): p = mock.patch(target, self.tmp / "logs"); p.start(); self.addCleanup(p.stop)          # changing the log level opens the log file
        self.addCleanup(self._close_logs)

    def _close_logs(self):
        for h in logging.getLogger().handlers[:]:
            if h not in self._handlers: logging.getLogger().removeHandler(h); h.close()

    def saved(self) -> dict: return json.loads((self.tmp / "user" / "settings.json").read_text(encoding="utf-8"))


class StartAndNavigationTests(WindowTest):
    def test_starts_with_the_black_hole_and_not_with_the_sky(self):
        s = Settings(); self.assertEqual((s.theme, s.background), ("liquid_blackhole", "video")); w = self.window(); self.assertEqual(type(w.bg).__name__, "BlackHoleBackground"); self.assertEqual(theme.palette.name, "Liquid Black Hole"); self.assertEqual(w.windowTitle(), "Suffer Launcher")

    def test_navigation_across_every_page(self):
        w = self.window(); self.assertEqual([t for _, t in w.NAV], ["Home", "Instances", "Mods", "Store", "Worlds", "Screenshots", "Downloads", "Cloud", "Resource Packs", "Accounts", "Settings"]); self.assertEqual(len(w.pages), 11)
        for i in PAGES: QTest.mouseClick(w.nav[i], Qt.MouseButton.LeftButton); pump(25); self.assertIs(w.stack.currentWidget(), w.pages[i]); self.assertTrue(w.pages[i].isVisible()); self.assertTrue(w.nav[i].isChecked()); self.assertFalse(picture(w.pages[i]).isNull())
        for i in reversed(PAGES): self.ctx.navigate.emit(i); self.assertIs(w.stack.currentWidget(), w.pages[i])
        w.go(99); w.go(-1); self.assertIs(w.stack.currentWidget(), w.pages[PAGE_HOME])

    def test_animated_transitions_can_be_interrupted(self):
        w = self.window(animations=True); Motion.enabled = True
        for i in (1, 4, 2, 9, 10, 0, 3): w.go(i); pump(20)
        until(lambda: not w.stack.animating, 4); self.assertIs(w.stack.currentWidget(), w.pages[3]); self.assertTrue(w.pages[3].isVisible()); self.assertEqual(w.rail._y, w.nav[3].y())

    def test_transition_pictures_are_see_through(self):
        from suffer.ui.stack import snapshot
        w = self.window(); self.assertEqual(snapshot(w.pages[PAGE_HOME]).toImage().pixelColor(2, 2).alpha(), 0, "an opaque snapshot would hide the background during every page change")

    def test_keyboard(self):
        w = self.window(); w.activateWindow(); w.nav[0].setFocus(); QTest.keyClick(w.nav[0], Qt.Key.Key_Down); self.assertIs(w.stack.currentWidget(), w.pages[1]); QTest.keyClick(w.nav[1], Qt.Key.Key_Down); QTest.keyClick(w.nav[2], Qt.Key.Key_Up); self.assertIs(w.stack.currentWidget(), w.pages[1])
        w.go(PAGE_HOME); seen, f = [], w.pages[PAGE_HOME].combo; f.setFocus()
        for _ in range(60):
            QTest.keyClick(app().focusWidget(), Qt.Key.Key_Tab); x = app().focusWidget()
            if x in seen: break
            seen.append(x)
        self.assertIn(w.pages[PAGE_HOME].play, seen); self.assertIn(w.bar.launch, seen); self.assertIn(w.top.b_close, seen); self.assertTrue(any(x in w.nav for x in seen))

    def test_every_button_has_a_name(self):
        w = self.window()
        for i in PAGES: w.go(i); pump(10)
        for b in w.findChildren(QAbstractButton): self.assertTrue(b.text() or b.accessibleName() or b.toolTip(), type(b).__name__)

    def test_no_attribute_hides_a_method(self):
        w = self.window(); [w.go(i) for i in PAGES]; pump(40)
        for x in w.findChildren(QWidget):
            if not type(x).__module__.startswith("suffer."): continue
            for k in vars(x):
                for c in type(x).__mro__: self.assertFalse(c.__module__.startswith("suffer.") and isinstance(vars(c).get(k), types.FunctionType), f"{type(x).__name__}.{k} hides {c.__name__}.{k}()")


class SizeTests(WindowTest):
    def test_minimum_size_is_unchanged_and_nothing_overflows(self):
        w = self.window(6, (1040, 660)); self.assertEqual((w.minimumWidth(), w.minimumHeight()), (1040, 660)); self.assertEqual((w.width(), w.height()), (1040, 660))
        for i in PAGES:
            w.go(i)
            for s in range(6) if i == PAGE_SETTINGS else (0,):
                if i == PAGE_SETTINGS: w.pages[i].tabs.setCurrentIndex(s)
                pump(10)
                for a in w.pages[i].findChildren(LiquidScrollArea):
                    if a.isVisible(): self.assertLessEqual(a.widget().width(), a.viewport().width(), (type(w.pages[i]).__name__, s))
        self.assertLessEqual(w.nav[-1].geometry().bottom(), w.rail.height() - 12, "all entries fit without scrolling")

    def test_resize_and_maximize(self):
        w = self.window()
        for size in ((1040, 660), (1900, 1000), (1240, 760)): w.resize(*size); pump(10); self.assertEqual(w.bg.size(), w.size()); self.assertEqual(w.bg.surface.size(), w.size()); self.assertEqual(w.bar.geometry().bottom(), w.height() - 5)
        until(lambda: not __import__("suffer.ui.liquid.effects", fromlist=["x"]).LiveResize.active, 3); QTest.mouseClick(w.top.b_max, Qt.MouseButton.LeftButton); pump(30); self.assertTrue(w.isMaximized()); self.assertEqual(w.top.b_max.iconName(), "restore"); self.assertFalse(w.edges[0].isVisible()); w.toggle_max(); pump(30); self.assertFalse(w.isMaximized()); self.assertEqual(w.top.b_max.iconName(), "maximize"); self.assertTrue(w.edges[0].isVisible())

    def test_frameless_dragging_and_resizing_use_the_system(self):
        w = self.window(); self.assertTrue(w.windowFlags() & Qt.WindowType.FramelessWindowHint); calls = []; h = types.SimpleNamespace(startSystemMove=lambda: calls.append("move"), startSystemResize=lambda e: calls.append(e))
        with mock.patch.object(MainWindow, "windowHandle", return_value=h):
            QTest.mousePress(w.top, Qt.MouseButton.LeftButton, pos=QPoint(500, 20))
            for x, y in ((2, 300), (w.width() - 2, 300), (400, 1), (400, w.height() - 2), (1, 1), (w.width() - 1, w.height() - 1)): QTest.mousePress(w.childAt(x, y), Qt.MouseButton.LeftButton)
        E = Qt.Edge; self.assertEqual(calls, ["move", E.LeftEdge, E.RightEdge, E.TopEdge, E.BottomEdge, E.LeftEdge | E.TopEdge, E.RightEdge | E.BottomEdge])
        self.assertTrue(w.bg.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents), "the background never takes clicks")

    def test_background_is_behind_everything(self): w = self.window(); kids = [c for c in w.children() if isinstance(c, QWidget)]; self.assertIs(kids[0], w.bg)


class LaunchTests(WindowTest):
    def test_launch_buttons_start_the_real_launch(self):
        w = self.window(); home = w.pages[PAGE_HOME]; calls = []
        with mock.patch.object(self.ctx.launcher, "launch", side_effect=lambda inst, cfg, auth, d: calls.append((inst.id, d))):
            QTest.mouseClick(home.play, Qt.MouseButton.LeftButton); QTest.mouseClick(w.bar.launch, Qt.MouseButton.LeftButton); w.go(PAGE_INSTANCES); card = w.pages[PAGE_INSTANCES].cards()[1]; next(b for b in card.findChildren(QAbstractButton) if b.text() == "Launch").click()
        a, b = self.ctx.store.items; self.assertEqual([c[0] for c in calls], [a.id, a.id, b.id]); self.assertEqual(self.ctx.selected_id, b.id); self.assertEqual(calls[0][1], self.ctx.instance_dir(a))

    def test_phases_progress_and_cancel(self):
        w = self.window(); home, i, L = w.pages[PAGE_HOME], self.ctx.selected(), self.ctx.launcher; self.assertEqual((home.play.text(), w.bar.launch.text(), w.bar.status.fullText()), ("Launch", "Launch", "Ready to launch"))
        L.running_id = i.id; L._set_phase("preparing"); self.ctx.launchProgress.emit(i.id, 42, "Downloading"); self.assertEqual((home.play.text(), home.play.isDanger(), w.bar.launch.text(), w.bar.launch.variant()), ("Cancel", True, "Cancel", "destructive")); self.assertEqual((home.progress.percent(), home.status.text(), w.bar.progress.percent(), w.bar.status.fullText()), (42, "Downloading", 42, "Downloading"))
        with mock.patch.object(L, "cancel") as c: home.play.click(); w.bar.launch.click(); self.assertEqual(c.call_count, 2)
        L._set_phase("running"); self.assertEqual((home.play.text(), w.bar.launch.text(), w.bar.status.fullText()), ("Stop game", "Stop game", "World 1 is running")); self.ctx._on_finished(i.id, True, ""); self.assertEqual((home.play.text(), home.play.isDanger(), home.status.text()), ("Launch", False, "Game closed."))

    def test_launch_errors_are_shown(self):
        w = self.window(); home = w.pages[PAGE_HOME]; self.ctx.logs.append("last line")
        with mock.patch("suffer.pages.home.LiquidGlassMessageBox") as box: self.ctx.launchDone.emit("x", False, "Java is missing"); self.assertIn("Java is missing", box.call_args.args); self.assertIn("last line", box.call_args.kwargs["details"]); self.ctx.gameCrashed.emit("x", "Out of memory", "C:/report.txt"); self.assertIn("Out of memory", box.call_args.args); box.reset_mock(); self.ctx.launchDone.emit("x", False, "Cancelled"); box.assert_not_called()
        self.assertEqual(w.bar.launch.text(), "Launch")

    def test_home_without_instances(self):
        w = self.window(0); home = w.pages[PAGE_HOME]; self.assertTrue(home.empty.isVisible()); self.assertFalse(home.content.isVisible()); self.assertFalse(w.bar.launch.isEnabled()); self.assertEqual(home.title_lbl.text(), "Welcome"); self.assertEqual(w.bar.status.fullText(), "No instance yet")
        for i in PAGES: w.go(i); pump(15)

    def test_home_shows_account_recent_instances_and_downloads(self):
        w = self.window(6); home = w.pages[PAGE_HOME]; self.assertEqual(home.acc_name.fullText(), "Player"); self.assertEqual(len(home.recent._items), 4); self.assertEqual(home.dl_title.fullText(), "No active downloads"); QTest.mouseClick(home.recent._items[2], Qt.MouseButton.LeftButton, pos=QPoint(60, 12)); self.assertEqual(self.ctx.selected_id, self.ctx.store.items[2].id); self.assertEqual(home.name.fullText(), "World 3")
        QTest.mouseClick(home.account, Qt.MouseButton.LeftButton, pos=QPoint(100, 12)); self.assertIs(w.stack.currentWidget(), w.pages[PAGE_ACCOUNTS])


class PageTests(WindowTest):
    def test_instance_menu_actions_reach_the_page(self):
        """In phase 8 the card had no reference to its page: Settings, Duplicate, Export and Change icon raised AttributeError."""
        w = self.window(); page = w.pages[PAGE_INSTANCES]; w.go(PAGE_INSTANCES)
        with mock.patch.object(page, "edit_settings") as a, mock.patch.object(page, "duplicate") as b, mock.patch.object(page, "export") as c, mock.patch.object(page, "choose_icon") as d:
            m = page.cards()[0].build_menu(); acts = {x.text(): x for x in m.actions() if x.text()}; self.assertEqual(list(acts), ["Open folder", "Rename…", "Change version…", "Settings…", "Duplicate…", "Export…", "Backups…", "Change icon…", "Delete…"])
            for t in ("Settings…", "Duplicate…", "Export…", "Change icon…"): acts[t].trigger()
            for f in (a, b, c, d): f.assert_called_once_with(self.ctx.store.items[0])

    def test_rename_and_delete_instance(self):
        w = self.window(); page = w.pages[PAGE_INSTANCES]; card = page.cards()[0]
        with mock.patch("suffer.pages.instances.ask_text", return_value=("Renamed", True)): card._rename()
        self.assertEqual(self.ctx.store.items[0].name, "Renamed"); self.assertIn("Renamed", [c.inst.name for c in page.cards()])
        with mock.patch("suffer.pages.instances.ask", return_value=False): page.cards()[0]._delete(); self.assertEqual(len(self.ctx.store.items), 2)
        with mock.patch("suffer.pages.instances.ask", return_value=True): page.cards()[0]._delete(); self.assertEqual([i.name for i in self.ctx.store.items], ["World 2"])

    def test_mods_toggle_search_and_rows_are_only_rebuilt_on_changes(self):
        w = self.window(); d = self.ctx.instance_dir(self.ctx.selected()) / "mods"; [(d / f"{n}.jar").write_bytes(b"x" * 2048) for n in ("sodium", "lithium", "iris")]; page = w.pages[PAGE_MODS]; w.go(PAGE_MODS); rows = page.item_rows(); self.assertEqual([r.title for r in rows], ["iris", "lithium", "sodium"])
        page.on_show(); self.assertEqual(page.item_rows(), rows, "same files: same widgets"); rows[0].toggle.click(); self.assertTrue((d / "iris.jar.disabled").exists()); self.assertIn("2 of 3", page.summary.fullText()); page.on_show(); self.assertEqual(page.item_rows(), rows); page.search.setText("lith"); self.assertEqual([r.title for r in rows if r.isVisible()], ["lithium"]); page.search.clear()
        (d / "new.jar").write_bytes(b"y"); page.on_show(); self.assertEqual(len(page.item_rows()), 4)
        with mock.patch("suffer.pages.listpage.ask", return_value=True): page._confirm_delete(page._entries[-1])
        self.assertFalse((d / "sodium.jar").exists())

    def test_files_that_are_open_for_a_moment(self):
        """Windows locks a jar while the metadata scan reads it."""
        import threading
        w = self.window(); d = self.ctx.instance_dir(self.ctx.selected()) / "mods"; [(d / f"{n}.jar").write_bytes(b"x") for n in "ab"]; page = w.pages[PAGE_MODS]; w.go(PAGE_MODS); pump(100); f = open(d / "a.jar", "rb"); threading.Timer(.12, f.close).start()
        with mock.patch("suffer.pages.listpage.ask", return_value=True), mock.patch("suffer.pages.listpage.warn") as bad: page._confirm_delete(page._entries[0]); self.assertFalse((d / "a.jar").exists()); bad.assert_not_called()
        with mock.patch("suffer.pages.listpage.ask", return_value=True), mock.patch("suffer.pages.listpage.warn") as bad, mock.patch.object(page, "delete_entry", side_effect=PermissionError("in use")): page._confirm_delete(page._entries[0]); bad.assert_called_once(); self.assertEqual(len(page.item_rows()), 1, "the list shows what is really there")

    def test_resource_packs_write_options_txt(self):
        w = self.window(); base = self.ctx.instance_dir(self.ctx.selected()); (base / "resourcepacks" / "Faithful.zip").write_bytes(b"z"); page = w.pages[PAGE_PACKS]; w.go(PAGE_PACKS); page.item_rows()[0].toggle.click(); self.assertIn("file/Faithful.zip", (base / "options.txt").read_text(encoding="utf-8")); self.assertIn("1 of 1", page.summary.fullText())

    def test_adding_files_by_drop(self):
        w = self.window(); page = w.pages[PAGE_MODS]; j = self.tmp / "x.jar"; j.write_bytes(b"j"); t = self.tmp / "x.txt"; t.write_text("t"); page._copy_in([str(j), str(t)]); self.assertEqual([r.title for r in page.item_rows()], ["x"]); page._copy_in([str(t)]); self.assertEqual(w.toasts.items[-1].tone, "warning")

    def test_worlds_and_screenshots(self):
        import test_worlds_screens as T
        w = self.window(); base = self.ctx.instance_dir(self.ctx.selected()); T.make_world(base, "w1", name="Home World"); (base / "screenshots").mkdir(); im = QImage(320, 180, QImage.Format.Format_RGB32); im.fill(0x336699); im.save(str(base / "screenshots" / "a.png"))
        w.go(PAGE_WORLDS); page = w.pages[PAGE_WORLDS]; until(lambda: page.lay.count() > 1, 5); row = page.lay.itemAt(0).widget(); self.assertEqual(row.w.name, "Home World"); until(lambda: "B" in row.size_lbl.text(), 5)
        w.go(PAGE_SCREENSHOTS); page = w.pages[PAGE_SCREENSHOTS]; until(lambda: page.tiles, 5); until(lambda: page.tiles[0].img.pixmap() is not None, 5); page.select_all(); self.assertEqual(len(page.selected()), 1); self.assertTrue(page.tiles[0].isSelected())
        with mock.patch("suffer.pages.screenshots.ask", return_value=True): page.delete_selected()
        self.assertFalse((base / "screenshots" / "a.png").exists())

    def test_downloads_page_badge_and_bottom_bar(self):
        import threading
        w = self.window(); go = threading.Event(); self.ctx.downloads.submit("Minecraft 1.21.4", lambda job: go.wait(10), "game"); until(lambda: w.nav[PAGE_DOWNLOADS].badge() == 1, 5); self.assertIn("1 download", w.bar.downloads.text()); page = w.pages[PAGE_DOWNLOADS]; self.assertEqual(len(page.cards), 1); self.assertFalse(page.empty.isVisibleTo(page)); self.assertEqual(w.pages[PAGE_HOME].dl_title.fullText(), "Minecraft 1.21.4")
        card = next(iter(page.cards.values())); self.assertTrue(card.b_pause.isVisibleTo(card)); go.set(); until(lambda: w.nav[PAGE_DOWNLOADS].badge() == 0, 5); self.assertEqual(card.chip.text(), "Finished"); page.center.clear_finished(); until(lambda: not page.cards, 5); self.assertTrue(page.history_panel.isVisibleTo(page))

    def test_accounts(self):
        w = self.window(); self.ctx.account_manager.add_offline("Second", make_active=True); self.ctx.accountsChanged.emit(); self.assertIn("Second", w.top.account.accessibleName()); self.assertEqual(w.pages[PAGE_HOME].acc_name.fullText(), "Second"); from suffer.pages.accounts import AccountCard
        cards = w.pages[PAGE_ACCOUNTS].findChildren(AccountCard); self.assertEqual({c.acc.username: c.isSelected() for c in cards if c.parent()}, {"Player": False, "Second": True}); next(b for c in cards if c.acc.username == "Player" for b in c.findChildren(QAbstractButton) if b.text() == "Use").click(); self.assertEqual(self.ctx.account_store.active().username, "Player")

    def test_cloud_page_states(self):
        w = self.window(); page = w.pages[PAGE_CLOUD]; w.go(PAGE_CLOUD); page.url.setText("http://example.com"); page._save_url(); self.assertTrue(page.server_msg.text()); self.assertEqual(self.ctx.settings.cloud_url, ""); page.url.setText("https://cloud.example.com"); page._save_url(); self.assertEqual(self.ctx.settings.cloud_url, "https://cloud.example.com"); pump(); self.assertTrue(page.email.isVisibleTo(page), "now the sign-in form appears")

    def test_mod_store_source_switch_needs_a_key(self):
        w = self.window(); page = w.pages[PAGE_STORE]; w.go(PAGE_STORE)
        with mock.patch("suffer.pages.mod_store.tell") as t: page.tabs.setCurrentIndex(1); t.assert_called_once()
        self.assertEqual((page.source, page.tabs.currentIndex()), ("modrinth", 0)); until(lambda: "No mods found" in page.status.text(), 5)

    def test_mod_store_does_not_use_the_network_before_it_is_opened(self):
        w = self.window(); calls = []; self.ctx._providers["modrinth"].search = lambda *a: calls.append(a) or types.SimpleNamespace(projects=[], total=0); self.ctx.select(self.ctx.store.items[1].id); self.ctx.modsChanged.emit(); pump(80); self.assertEqual(calls, []); w.go(PAGE_STORE); until(lambda: calls, 5)

    def test_mod_store_loads_only_what_is_needed(self):
        """Phase 8 kept requesting page after page (all 14,000 mods) when the Store was left before the first answer arrived."""
        from suffer.mods.models import ModProject
        w = self.window(); calls = []; self.ctx._providers["modrinth"].search = lambda q, mc, l, off, n, s: calls.append(off) or types.SimpleNamespace(projects=[ModProject("modrinth", str(off + i), title=f"Mod {off + i}") for i in range(n)], total=5000)
        page = w.pages[PAGE_STORE]; w.go(PAGE_STORE); w.go(PAGE_HOME); until(lambda: page._offset, 5); pump(400); self.assertEqual(calls, [0], "nothing is loaded for a hidden page"); w.go(PAGE_STORE); pump(300); self.assertEqual(calls, [0], "the visible part is already filled")
        bar = page.scroll.verticalScrollBar(); bar.setValue(bar.maximum()); until(lambda: page._offset == 40, 5); pump(200); self.assertEqual(calls, [0, 20])

    def test_lists_are_never_painted_squashed(self):
        """Rows that arrive while the page is on screen must not be drawn on top of each other, not even for one frame."""
        import suffer.pages.listpage as LP, suffer.pages.mod_store as MS; from suffer.mods.models import ModProject
        bad, seen = [], [0]
        def watch(cls):
            real = cls.paintEvent
            def paint(s, e):
                lay = s.parentWidget().layout(); g = [w.geometry() for i in range(lay.count()) if (w := lay.itemAt(i).widget())]; seen[0] += 1; bad.extend(cls.__name__ for a, b in zip(g, g[1:]) if b.top() < a.bottom()); real(s, e)
            return mock.patch.object(cls, "paintEvent", paint)
        w = self.window(); found = types.SimpleNamespace(projects=[ModProject("modrinth", str(i), title=f"Mod {i}") for i in range(20)], total=20); self.ctx._providers["modrinth"].search = lambda *a: found; d = self.ctx.instance_dir(self.ctx.selected()) / "mods"
        with watch(MS.ModCard), watch(LP.ItemRow):
            w.go(PAGE_STORE); page = w.pages[PAGE_STORE]; until(lambda: page._offset == 20, 5); pump(80); n = seen[0]; self.assertGreater(n, 0); w.go(PAGE_MODS); pump(30); [(d / f"m{i}.jar").write_bytes(b"x") for i in range(20)]; w.pages[PAGE_MODS].reload(); pump(80); self.assertGreater(seen[0], n)
        self.assertEqual(bad, [])

    def test_version_list_names_the_loader_in_a_vanilla_instance(self):
        from suffer.mods.models import ModFile, ModProject; from suffer.ui.mod_dialogs import ModDetailDialog
        files = [ModFile("modrinth", "p", l, "2.0", f"m-{l}.jar", "https://x/m.jar", loaders=[l]) for l in ("neoforge", "fabric")]; w = self.window(); inst = self.ctx.selected()
        self.ctx._providers["modrinth"].get_project = lambda *_: ModProject("modrinth", "p", title="Mod"); self.ctx._providers["modrinth"].get_files = lambda *_: files
        mods = self.ctx.instance_dir(inst) / "mods"; mods.mkdir(parents=True, exist_ok=True); (mods / "a.jar").write_bytes(make_zip({"fabric.mod.json": b'{"schemaVersion": 1, "id": "a", "version": "1"}'}))
        for loader, texts, chosen in (("Vanilla", ["2.0  ·  NeoForge", "2.0  ·  Fabric"], files[1]), ("NeoForge", ["2.0", "2.0"], files[0])):
            with self.subTest(loader):
                inst.loader = loader; d = ModDetailDialog(self.ctx, inst, ModProject("modrinth", "p", title="Mod"), w); until(lambda: d.ok.isEnabled(), 5)
                self.assertEqual([d.versions.itemText(n) for n in range(d.versions.count())], texts); d._install(); self.assertIs(d.chosen, chosen)

    def test_all_dialogs_open(self):
        from suffer.mods.models import ModFile, ModProject; from suffer.ui import account_dialogs as AD, cloud_dialogs as CD, download_dialogs as DD, instance_dialogs as ID, logview as LV, mod_dialogs as MD, widgets as W, world_dialogs as WD, busy as BD; from suffer.worlds.manager import WorldInfo
        w = self.window(); c, i = self.ctx, self.ctx.selected(); f = ModFile("modrinth", "p", "v", "1.0", "a.jar", "https://x/a.jar"); pr = ModProject("modrinth", "p", title="Mod", description="Text", url="https://modrinth.com/mod/x"); self.ctx._providers["modrinth"].get_project = lambda *_: pr; self.ctx._providers["modrinth"].get_files = lambda *_: [f]
        plan = types.SimpleNamespace(items=[types.SimpleNamespace(title="A", file=f, role=r) for r in ("mod", "dependency", "update")], optional=[1], warnings=["careful"]); issue = types.SimpleNamespace(severity="error", message="bad", file="a.jar"); up = types.SimpleNamespace(title="A", current_version="1", new_file=f)
        with mock.patch.object(DD, "load_manifest", side_effect=OSError("offline")), mock.patch.object(c.account_service, "login_microsoft"):
            made = [W.NewInstanceDialog(4096, w), W.ChangeVersionDialog(i, w), ID.InstanceSettingsDialog(i, 4096, w), ID.BackupsDialog(c, i, w), WD.WorldBackupsDialog(c, i, WorldInfo("f", self.tmp, "World"), w), DD.InstallVersionDialog(c, w), MD.InstallPlanDialog(plan, w), MD.ProblemsDialog([issue], w), MD.HistoryDialog([], w), MD.UpdatesDialog([up], w),
                    MD.ModDetailDialog(c, i, pr, w), AD.OfflineAccountDialog(w), AD.ClientIdDialog("", w), AD.MicrosoftLoginDialog(c, w), CD.BackupCreateDialog(c, w), CD.RestoreDialog(c, {"name": "B"}, w), LV.LogDialog(c, w), BD.BusyDialog("Busy", lambda: None, w)]
            for d in made: self.shown(d); self.assertGreater(d.width(), 300); self.assertFalse(picture(d).isNull()); d.adjustSize(); self.assertLessEqual(d.minimumSizeHint().height(), 760, type(d).__name__)
        detail = made[10]; until(lambda: detail.ok.isEnabled(), 5); detail._install(); self.assertIs(detail.chosen, f); self.assertEqual(made[9].selected(), [up]); made[11].name.setText("a b"); made[11]._accept(); self.assertTrue(made[11].name.hasError())
        for d in made: d.done(0)

    def test_dialogs_dim_the_window(self):
        w = self.window(); from suffer.ui.liquid import LiquidGlassDialog; d = self.keep(LiquidGlassDialog("T", w)); d.setModal(True); d.show(); pump(); self.assertTrue(w.scrim.isVisible()); d.done(0); pump(); self.assertFalse(w.scrim.isVisible()); self.assertEqual(w._dimmed, 0)

    def test_live_log(self):
        from suffer.ui.logview import LogDialog
        w = self.window(); self.ctx.logs.append("old"); d = self.shown(LogDialog(self.ctx, w)); self.ctx._on_log("x", "new line"); until(lambda: "new line" in d.view.toPlainText(), 3); self.assertIn("old", d.view.toPlainText()); d.done(0); self.assertFalse(d._timer.isActive()); self.ctx._on_log("x", "after"); self.assertEqual(d._pending, [])


class AppearanceSettingsTests(WindowTest):
    def test_every_control_is_saved_and_restored(self):
        w = self.window(background="video", background_dir=str(self.tmp / "v")); (self.tmp / "v").mkdir(); p = w.pages[PAGE_SETTINGS]; w.go(PAGE_SETTINGS); p.show_section("Appearance"); pump()
        p.theme.setCurrentIndex(1); p.intensity.setValue(130); p.glow.click(); p.anim.click(); p.performance.setCurrentIndex(2); p.interval.setValue(45); p.crossfade.click(); p.fb_gradient.click(); p.video.click(); p._use_folder(str(self.tmp)); p._flush()
        want = {"theme": "blueshift", "glass_intensity": 130, "mouse_glow": False, "animations": True, "performance_mode": "low", "background_interval_s": 45, "background_crossfade": False, "background_fallback": "procedural", "background": "procedural", "background_dir": str(self.tmp)}
        self.assertEqual({k: self.saved()[k] for k in want}, want); s = Settings.load(self.tmp / "user" / "settings.json"); self.assertEqual({k: getattr(s, k) for k in want}, want)
        self.assertEqual((theme.palette.id, theme.intensity, w.light.enabled, w.bg.status().state), ("blueshift", 1.3, False, "gradient")); w.close(); self._keep.clear(); from suffer.app_context import AppContext; w2 = self.shown(MainWindow(AppContext(self.tmp / "user"))); q = w2.pages[PAGE_SETTINGS]
        self.assertEqual((q.theme.currentData(), q.intensity.value(), q.glow.isChecked(), q.performance.currentData(), q.interval.value(), q.crossfade.isChecked(), q.fb_gradient.isChecked(), q.video.isChecked(), q.video_dir.text()), ("blueshift", 130, False, "low", 45, False, True, False, str(self.tmp)))

    def test_video_switch_and_fallback(self):
        w = self.window(); p = w.pages[PAGE_SETTINGS]; self.assertFalse(p.video.isChecked()); self.assertTrue(p.fb_image.isChecked()); p.fb_gradient.click(); self.assertEqual((self.ctx.settings.background, w.bg.status().state), ("procedural", "gradient")); p._use_folder(str(self.tmp)); p.video.click(); self.assertEqual((self.ctx.settings.background, self.ctx.settings.background_fallback), ("video", "procedural")); until(lambda: w.bg.status().reason, 5); self.assertIn("no videos", p.status.text()); p.video.click(); self.assertEqual(self.ctx.settings.background, "procedural")

    def test_playlist_refresh_button(self):
        import shutil
        w = self.window(background="video", background_dir=str(self.tmp / "v")); (self.tmp / "v").mkdir(); until(lambda: w.bg.status().state == "image", 5); p = w.pages[PAGE_SETTINGS]; shutil.copy(VIDEOS / "clip-1.mp4", self.tmp / "v"); p.refresh_btn.click(); until(lambda: "clip-1.mp4" in p.status.text() or not w.bg.slots, 10)

    def test_folder_that_does_not_exist_is_refused(self): w = self.window(); p = w.pages[PAGE_SETTINGS]; p.video_dir.setText(str(self.tmp / "nope")); p._video_dir_changed(); self.assertTrue(p.video_dir.hasError()); self.assertEqual(self.ctx.settings.background_dir, "")

    def test_slider_changes_are_stored_after_a_moment_and_on_close(self):
        w = self.window(); p = w.pages[PAGE_SETTINGS]; w.go(PAGE_SETTINGS); p.ram.setValue(8192); self.assertNotEqual(self.saved()["ram_mb"], 8192); until(lambda: self.saved()["ram_mb"] == 8192, 3); p.ram.setValue(2048); w.close(); self.assertEqual(self.saved()["ram_mb"], 2048)

    def test_controls_follow_changes_from_elsewhere(self): w = self.window(); p = w.pages[PAGE_SETTINGS]; self.ctx.settings.background = "video"; self.ctx.settings.animations = True; self.ctx.settings.background_dir = str(self.tmp); self.ctx.apply_settings(); self.assertEqual((p.video.isChecked(), p.anim.isChecked(), p.video_dir.text()), (True, True, str(self.tmp)))

    def test_too_slow_protection_lasts_for_the_session_only(self):
        w = self.window(background="video", background_dir=str(self.tmp)); w._on_slow(); self.assertEqual(w.bg.config.mode, "static"); self.ctx.apply_settings(); self.assertEqual(w.bg.config.mode, "static"); self.assertEqual(self.saved()["background"], "video", "the saved setting is not touched"); self.ctx.settings.background = "static"; self.ctx.apply_settings(); self.ctx.settings.background = "video"; self.ctx.apply_settings(); self.assertEqual(w.bg.config.mode, "video", "the user may try again")

    def test_old_settings_file(self):
        w = self.window(background="procedural"); self.assertEqual(w.bg.status().state, "gradient"); self.assertTrue(w.pages[PAGE_SETTINGS].fb_gradient.isChecked()); self.assertEqual(self.ctx.settings.theme, "liquid_blackhole")

    def test_general_settings_still_work(self):
        w = self.window(); p = w.pages[PAGE_SETTINGS]; p.jvm.setText("-Xss2M"); p._jvm_changed(); p.java.setText("C:/java.exe"); p._java_changed(); p.jobs.setValue(4); p.limit.setValue(1024); p.ram_min.setValue(1024); p.loglevel.setCurrentIndex(3); p._flush(); d = self.saved(); self.assertEqual((d["jvm_args"], d["java_path"], d["download_max_jobs"], d["download_limit_kbps"], d["ram_min_mb"], d["log_level"]), ("-Xss2M", "C:/java.exe", 4, 1024, 1024, "DEBUG")); self.assertTrue((self.tmp / "logs" / "launcher.log").exists(), "the log goes to the test folder"); self.assertEqual(self.ctx.downloads.max_jobs, 4); n = self.tmp / "other"; p.game_dir.setText(str(n)); p._game_dir_changed(); self.assertEqual(self.ctx.store.game_dir, n)


class LifecycleTests(WindowTest):
    def test_pause_when_minimised_or_hidden(self):
        w = self.window(background="video", background_dir=str(VIDEOS)); until(lambda: w.bg.status().state == "video" or not w.bg.slots, 10); w.bg.resume(); w.showMinimized(); pump(30); self.assertTrue(w.bg.isPaused())
        with mock.patch("suffer.ui.liquid.background.QGuiApplication.applicationState", return_value=Qt.ApplicationState.ApplicationActive): w.showNormal(); pump(60); self.assertFalse(w.bg.isPaused()); w.hide(); self.assertTrue(w.bg.isPaused())

    def test_close_releases_the_background(self): w = self.window(background="video", background_dir=str(VIDEOS)); until(lambda: w.bg.status().state == "video" or not w.bg.slots, 10); w.close(); self.assertEqual(w.bg.decoders(), 0); self.assertFalse(w.light.active); pump(100)

    def test_hint_after_the_update_appears_once(self):
        w = self.window(theme=None); n = w.toasts.items[-1]; self.assertIn("the background video and animations", n.text); self.assertEqual(self.saved()["background"], "static", "saved choices are kept"); QTest.mouseClick(n, Qt.MouseButton.LeftButton); self.assertIs(w.stack.currentWidget(), w.pages[PAGE_SETTINGS]); self.assertEqual(w.pages[PAGE_SETTINGS].tabs.currentIndex(), 4)
        from suffer.app_context import AppContext; self.assertEqual(self.shown(MainWindow(AppContext(self.tmp / "user"))).toasts.items, [])

    def test_no_hint_for_new_users_or_if_everything_is_on(self): self.assertEqual(self.window(theme=None, background="video", background_dir=str(self.tmp), animations=True).toasts.items, [])

    def test_log_window_can_be_opened_again(self):
        w = self.window(); home = w.pages[PAGE_HOME]; home.logs_btn.click(); a = home._log_dlg; self.assertTrue(a.isVisible()); home.logs_btn.click(); self.assertIs(home._log_dlg, a); a.reject(); pump(); self.assertIsNone(home._log_dlg); home.logs_btn.click(); self.assertTrue(home._log_dlg.isVisible()); home._log_dlg.reject()

    def test_dialogs_do_not_pile_up(self):
        from PySide6.QtCore import QTimer; from suffer.ui.liquid import LiquidGlassDialog, ask
        w = self.window()
        for _ in range(3): QTimer.singleShot(30, lambda: app().activeModalWidget().reject()); self.assertFalse(ask(w.pages[0], "T", "Q")); pump(20)
        self.assertEqual(w.pages[0].findChildren(LiquidGlassDialog), [])

    def test_notifications_from_the_context(self): w = self.window(); self.ctx.notice.emit("Saved", "", "success"); self.assertEqual(w.toasts.items[-1].title, "Saved")


if __name__ == "__main__":
    unittest.main()
