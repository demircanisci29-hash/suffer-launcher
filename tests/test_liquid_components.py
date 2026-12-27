"""Behaviour of the liquid components: states, mouse, keyboard, accessibility, animations."""
import unittest
from unittest import mock
from gui_helpers import *
from PySide6.QtCore import QObject, QVariantAnimation
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QDialog, QLineEdit, QMenu, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QScrollBar, QSlider, QVBoxLayout)
import suffer.ui.liquid as L
from suffer.ui.anim import Tween
from suffer.ui.liquid import dialogs as D
from suffer.ui.liquid.effects import AMBIENT, OVER_GLASS, PointerLight


def wheel(w, dy=120):
    e = QWheelEvent(QPointF(20, 10), QPointF(w.mapToGlobal(QPoint(20, 10))), QPoint(), QPoint(0, dy), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False); app().sendEvent(w, e); return e.isAccepted()


class LibraryTests(GuiTest):
    def test_all_required_components_exist_and_build_on_native_classes(self):
        want = {"LiquidGlassButton": QPushButton, "LiquidGlassIconButton": QPushButton, "LiquidGlassPanel": QWidget, "LiquidGlassCard": QWidget, "LiquidGlassNavButton": QAbstractButton, "LiquidGlassInput": QLineEdit,
                "LiquidGlassTextArea": QPlainTextEdit, "LiquidGlassDropdown": QComboBox, "LiquidGlassSlider": QSlider, "LiquidGlassToggle": QCheckBox, "LiquidGlassCheckbox": QCheckBox, "LiquidGlassRadioButton": QRadioButton,
                "LiquidGlassProgressBar": QProgressBar, "LiquidGlassDialog": QDialog, "LiquidGlassTooltip": QWidget, "LiquidGlassNotification": QWidget, "LiquidGlassScrollbar": QScrollBar, "LiquidGlassTab": QAbstractButton}
        for n, base in want.items(): self.assertTrue(issubclass(getattr(L, n), base), n)


class ButtonTests(GuiTest):
    def test_variants_and_states_look_different(self):
        seen = {}
        for v in ("primary", "secondary", "destructive", "ghost", "launch"):
            b = self.shown(L.LiquidGlassButton("Text", "folder", v)); b._set_h(0); pics = {"rest": picture(b)}
            b._set_h(1); pics["hover"] = picture(b); b._set_h(0); b._set_p(1); pics["pressed"] = picture(b); b._set_p(0); b._key_focus = True; pics["focus"] = picture(b); b._key_focus = False
            b.setEnabled(False); pics["disabled"] = picture(b); b.setEnabled(True); b.setLoading(True); pics["loading"] = picture(b)
            self.assertEqual(len({bytes(i.constBits()) for i in pics.values()}), 6, v); seen[v] = bytes(pics["rest"].constBits())
        self.assertEqual(len(set(seen.values())), 5)

    def test_click_keyboard_and_loading(self):
        b = self.shown(L.LiquidGlassButton("Go")); hits = []; b.clicked.connect(lambda: hits.append(1))
        QTest.mouseClick(b, Qt.MouseButton.LeftButton); QTest.keyClick(b, Qt.Key.Key_Space); QTest.keyClick(b, Qt.Key.Key_Return); self.assertEqual(len(hits), 3)
        b.setLoading(True); QTest.mouseClick(b, Qt.MouseButton.LeftButton); QTest.keyClick(b, Qt.Key.Key_Space); QTest.keyClick(b, Qt.Key.Key_Return); self.assertEqual(len(hits), 3, "loading ignores input")
        b.setLoading(False); b.setEnabled(False); QTest.mouseClick(b, Qt.MouseButton.LeftButton); self.assertEqual(len(hits), 3); self.assertFalse(b.autoDefault())

    def test_spinner_only_runs_while_visible(self):
        Motion.enabled = True; b = self.shown(L.LiquidGlassButton("Go", "play")); b.setLoading(True); self.assertIsNotNone(b._spin_anim); b.hide(); self.assertIsNone(b._spin_anim); b.show(); self.assertIsNotNone(b._spin_anim); b.setLoading(False); self.assertIsNone(b._spin_anim)

    def test_icon_only_button_is_accessible(self):
        b = self.keep(L.LiquidGlassIconButton("trash", "Delete")); self.assertEqual((b.accessibleName(), b.toolTip(), b.width()), ("Delete", "Delete", b.height()))

    def test_focus_ring_only_for_the_keyboard(self):
        host = QWidget(); v = QVBoxLayout(host); a, b = L.LiquidGlassButton("A"), L.LiquidGlassButton("B"); v.addWidget(a); v.addWidget(b); self.shown(host); host.activateWindow(); a.setFocus(Qt.FocusReason.MouseFocusReason); pump(); self.assertFalse(a._key_focus)
        QTest.keyClick(a, Qt.Key.Key_Tab); pump(); self.assertTrue(b.hasFocus()); self.assertTrue(b._key_focus)

    def test_long_text_is_elided_not_overflowing(self):
        b = self.shown(L.LiquidGlassButton("A very long label that cannot fit", "folder")); b.setFixedWidth(90); self.assertFalse(picture(b).isNull())


class SwitchTests(GuiTest):
    def test_toggle_checkbox_radio(self):
        for cls, args in ((L.LiquidGlassToggle, (False,)), (L.LiquidGlassCheckbox, ("Text", False))):
            w = self.shown(cls(*args)); got = []; w.toggled.connect(got.append); off = picture(w)
            w.set_state(True); self.assertTrue(w.isChecked()); self.assertEqual(got, [], "set_state is silent"); self.assertNotEqual(picture(w), off); w.set_state(False)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.rect().center()); self.assertEqual(got, [True]); w.set_state(False); QTest.keyClick(w, Qt.Key.Key_Space); self.assertEqual(got, [True, True])


    def test_radio_buttons_exclude_each_other(self):
        host = QWidget(); v = QVBoxLayout(host); a, b = L.LiquidGlassRadioButton("A", True), L.LiquidGlassRadioButton("B"); v.addWidget(a); v.addWidget(b); self.shown(host); off = picture(b); QTest.mouseClick(b, Qt.MouseButton.LeftButton, pos=b.rect().center()); self.assertEqual((a.isChecked(), b.isChecked(), a._on, b._on), (False, True, 0, 1)); self.assertNotEqual(picture(b), off)
        a.set_state(True); self.assertEqual((a._on, b._on), (1, 0)); a.set_state(False); self.assertEqual((a.isChecked(), a._on), (True, 1), "what is drawn always matches the real state")


class SliderTests(GuiTest):
    def test_mouse_snaps_keyboard_steps_wheel_needs_focus(self):
        s = self.shown(L.LiquidGlassSlider(1024, 32768, 4096, 512), (400, 32)); got = []; s.valueChanged.connect(got.append)
        for x in range(5, 396, 13): QTest.mouseClick(s, Qt.MouseButton.LeftButton, pos=QPoint(x, 16)); self.assertEqual((s.value() - 1024) % 512, 0)
        QTest.mouseClick(s, Qt.MouseButton.LeftButton, pos=QPoint(1, 16)); self.assertEqual(s.value(), 1024); QTest.mouseClick(s, Qt.MouseButton.LeftButton, pos=QPoint(399, 16)); self.assertEqual(s.value(), 32768)
        s.setValue(4096); QTest.keyClick(s, Qt.Key.Key_Right); self.assertEqual(s.value(), 4608); QTest.keyClick(s, Qt.Key.Key_PageDown); self.assertEqual(s.value(), 2560)
        s.clearFocus(); v = s.value(); self.assertFalse(wheel(s)); self.assertEqual(s.value(), v, "scrolling a page must not change a setting"); s.setFocus(); s.window().activateWindow(); pump(); self.assertTrue(wheel(s)); self.assertEqual(s.value(), v + 512)

    def test_a_loaded_value_is_kept_even_if_it_is_not_on_a_step(self): self.assertEqual(self.keep(L.LiquidGlassSlider(0, 100, 33, 10)).value(), 33)


class ProgressTests(GuiTest):
    def test_values_and_busy_animation(self):
        Motion.enabled = True; b = self.shown(L.LiquidGlassProgressBar(), (300, 18)); b.set_value(140); self.assertEqual(b.percent(), 100); b.set_value(42.5); self.assertEqual(b.percent(), 42.5); self.assertFalse(b.isBusy())
        b.set_value(-1); self.assertTrue(b.isBusy()); self.assertIsNotNone(b._loop); b.hide(); self.assertIsNone(b._loop, "no hidden animation"); b.show(); self.assertIsNotNone(b._loop); b.set_value(10); self.assertIsNone(b._loop); self.assertEqual(b.percent(), 10)


class InputTests(GuiTest):
    def test_input(self):
        i = self.shown(L.LiquidGlassInput("", "Search", "search", clearable=True), (240, 44)); i.setError(True); a = picture(i); QTest.keyClicks(i, "sod"); self.assertFalse(i.hasError(), "typing clears the error mark"); self.assertEqual(i.text(), "sod"); self.assertNotEqual(a, picture(i))
        self.assertTrue(i._clear.isVisible()); i._clear.trigger(); self.assertEqual(i.text(), ""); self.assertFalse(i._clear.isVisible())

    def test_input_background_is_transparent(self):
        i = self.shown(L.LiquidGlassInput("x"), (200, 44)); self.assertLess(picture(i).pixelColor(120, 22).alpha(), 200, "Qt must not paint its own opaque field")

    def test_dropdown(self):
        d = self.shown(L.LiquidGlassDropdown(("One", "Two", "Three")), (200, 44)); got = []; d.currentIndexChanged.connect(got.append); d.setFocus(); QTest.keyClick(d, Qt.Key.Key_Down); self.assertEqual((d.currentText(), got), ("Two", [1]))
        d.clearFocus(); self.assertFalse(wheel(d, -120)); self.assertEqual(d.currentIndex(), 1); d.showPopup(); pump(); self.assertTrue(d._box.isVisible()); QTest.keyClick(d.view(), Qt.Key.Key_Down); QTest.keyClick(d.view(), Qt.Key.Key_Return); pump(); self.assertEqual(d.currentText(), "Three"); self.assertFalse(d._box.isVisible())

    def test_editable_dropdown_accepts_other_values(self):
        d = self.shown(L.LiquidGlassDropdown(("1.21", "1.20"), editable=True), (200, 44)); d.lineEdit().selectAll(); QTest.keyClicks(d.lineEdit(), "1.8.9"); self.assertEqual(d.currentText(), "1.8.9"); self.assertEqual(d.count(), 2, "typed values are not added to the list")
        QTest.mouseClick(d, Qt.MouseButton.LeftButton, pos=QPoint(d.width() - 20, 22)); pump(); self.assertTrue(d._box.isVisible(), "the whole arrow area opens the list"); d.hidePopup()

    def test_text_area(self): t = self.shown(L.LiquidGlassTextArea("a\nb", read_only=True, mono=True), (300, 120)); self.assertTrue(t.isReadOnly()); self.assertEqual(t.toPlainText(), "a\nb"); self.assertIsInstance(t.verticalScrollBar(), L.LiquidGlassScrollbar)

    def test_new_rows_are_never_painted_squashed(self):
        rows, bad, good = [], [], []
        class Row(QWidget):
            def paintEvent(self, _): (bad if any(b.y() < a.y() + a.height() for a, b in zip(rows, rows[1:])) else good).append(1)
        box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); v.addStretch(1); a = self.shown(L.LiquidScrollArea(box), (300, 200)); pump(30)
        for _ in range(20): r = Row(); r.setFixedHeight(60); rows.append(r); v.insertWidget(v.count() - 1, r)
        pump(60); self.assertTrue(good); self.assertEqual(bad, []); self.assertEqual(a.verticalScrollBar().maximum(), 1000); [r.setParent(None) for r in rows]; pump(30); self.assertEqual((a.verticalScrollBar().maximum(), box.height()), (0, 200))

    def test_scrollbar_handle_follows_the_value(self):
        w = QWidget(); w.setFixedSize(100, 2000); a = self.shown(L.LiquidScrollArea(w), (140, 200)); bar = a.verticalScrollBar(); y = bar.handle_rect().y(); bar.setValue(bar.maximum()); self.assertGreater(bar.handle_rect().y(), y); self.assertFalse(w.autoFillBackground(), "the content must stay transparent")


class TabAndNavTests(GuiTest):
    def test_tabs(self):
        t = self.shown(L.LiquidGlassTabBar()); [t.addTab(x) for x in ("A", "B", "C")]; pump(); got = []; t.currentChanged.connect(got.append); QTest.mouseClick(t.tabs[2], Qt.MouseButton.LeftButton); self.assertEqual((t.currentIndex(), got), (2, [2]))
        t.tabs[2].setFocus(); QTest.keyClick(t.tabs[2], Qt.Key.Key_Left); self.assertEqual(t.currentIndex(), 1); self.assertAlmostEqual(t._x, t.tabs[1].x(), delta=1)

    def test_nav_rail(self):
        r = self.shown(L.LiquidGlassNavRail()); [r.add("home", x) for x in ("A", "B", "C")]; r.resize(190, 300); pump(); got = []; r.chosen.connect(got.append); r.select(1); self.assertEqual(got, [], "select() is silent"); self.assertTrue(r.buttons[1].isChecked())
        QTest.mouseClick(r.buttons[2], Qt.MouseButton.LeftButton); self.assertEqual(got, [2]); r.buttons[2].setFocus(); QTest.keyClick(r.buttons[2], Qt.Key.Key_Up); self.assertEqual(got, [2, 1]); self.assertEqual(r._y, r.buttons[1].y())
        r.buttons[0].setBadge(3); self.assertEqual(r.buttons[0].accessibleDescription(), "3 active")


class CardTests(GuiTest):
    def test_click_keyboard_and_selection(self):
        c = self.shown(L.LiquidGlassCard(), (200, 100)); got = []; c.clicked.connect(lambda: got.append(1)); QTest.mouseClick(c, Qt.MouseButton.LeftButton); c.setFocus(); QTest.keyClick(c, Qt.Key.Key_Return); QTest.keyClick(c, Qt.Key.Key_Space); self.assertEqual(len(got), 3)
        a = picture(c); c.setSelected(True); self.assertNotEqual(a, picture(c)); n = self.shown(L.LiquidGlassCard(clickable=False), (200, 100)); n.clicked.connect(lambda: got.append(1)); QTest.mouseClick(n, Qt.MouseButton.LeftButton); self.assertEqual(len(got), 3)


class DialogTests(GuiTest):
    def _answer(self, act):
        """Press something in the dialog that the next exec() opens."""
        def go():
            d = app().activeModalWidget(); self.assertIsNotNone(d); act(d)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(60, go)

    def test_ask_never_confirms_by_accident(self):
        for danger, key, want in ((True, Qt.Key.Key_Return, False), (False, Qt.Key.Key_Return, True), (True, Qt.Key.Key_Escape, False), (False, Qt.Key.Key_Escape, False)):
            self._answer(lambda d, k=key: QTest.keyClick(d.focusWidget() or d, k)); self.assertEqual(D.ask(None, "T", "Q?", danger=danger), want, (danger, key))
        self._answer(lambda d: next(b for b in d.findChildren(L.LiquidGlassButton) if b.text() == "Delete").click()); self.assertTrue(D.ask(None, "T", "Q?", yes="Delete", danger=True))

    def test_ask_text(self):
        def typed(d): e = d.findChild(L.LiquidGlassInput); e.setText("new"); QTest.keyClick(e, Qt.Key.Key_Return)
        self._answer(typed); self.assertEqual(D.ask_text(None, "T", "Name", "old"), ("new", True)); self._answer(lambda d: d.reject()); self.assertEqual(D.ask_text(None, "T", "Name", "old"), ("old", False))
        self._answer(lambda d: (self.assertEqual(d.findChild(L.LiquidGlassInput).echoMode(), QLineEdit.EchoMode.Password), d.reject())); D.ask_text(None, "T", "P", password=True)

    def test_message_box_choices_checkbox_and_details(self):
        m = self.keep(L.LiquidGlassMessageBox(None, "T", "text", "error", "info", details="log line", checkbox="Backup", checked=True)); m.add_choice("a", "A"); self.assertTrue(m.check.isChecked()); self.assertFalse(m.details.isVisibleTo(m))
        next(b for b in m.findChildren(L.LiquidGlassButton) if b.text() == "Show details").click(); self.assertTrue(m.details.isVisibleTo(m)); next(b for b in m.findChildren(L.LiquidGlassButton) if b.text() == "A").click(); self.assertEqual(m.result_key, "a")

    def test_dialog_that_cannot_be_closed(self):
        d = self.shown(L.LiquidGlassDialog("Busy", closable=False)); QTest.keyClick(d, Qt.Key.Key_Escape); self.assertTrue(d.isVisible())

    def test_texts_are_never_markup(self):
        m = self.keep(L.LiquidGlassMessageBox(None, "<b>T</b>", "<img src=x> name")); self.assertEqual(m.text_lbl.textFormat(), Qt.TextFormat.PlainText); self.assertEqual(m.title_lbl.textFormat(), Qt.TextFormat.PlainText)

    def test_menu(self):
        m = self.keep(L.LiquidGlassMenu()); got = []; a = m.add("Open", "folder", lambda: got.append(1)); m.add("Delete", "trash", danger=True); self.assertIsInstance(m, QMenu); a.trigger(); self.assertEqual(got, [1]); self.assertFalse(a.icon().isNull())

    def test_tooltip(self):
        b = self.shown(L.LiquidGlassIconButton("trash", "Delete")); from PySide6.QtCore import QEvent; from PySide6.QtGui import QHelpEvent
        app().sendEvent(b, QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), b.mapToGlobal(QPoint(5, 5)))); tip = L.LiquidGlassTooltip._shared; self.assertTrue(tip.isVisible()); self.assertEqual(tip.text(), "Delete"); QTest.mousePress(b, Qt.MouseButton.LeftButton); self.assertFalse(tip.isVisible())


class NotificationTests(GuiTest):
    def test_stack_dedupe_and_dismiss(self):
        host = self.shown(QWidget(), (900, 700)); c = L.NotificationCenter(host); got = []; a = c.notify("A", "text", "success", lambda: got.append(1)); self.assertIs(c.notify("A", "text", "success"), a); [c.notify(f"N{i}") for i in range(5)]; pump(); self.assertLessEqual(len(c.items), c.MAX)
        n = c.items[-1]; ys = [x.y() for x in c.items]; self.assertEqual(ys, sorted(ys)); self.assertLessEqual(n.geometry().bottom(), host.height()); b = c.notify("B", on_click=lambda: got.append(2)); QTest.mouseClick(b, Qt.MouseButton.LeftButton); pump(); self.assertEqual(got, [2]); self.assertNotIn(b, c.items)

    def test_disappears_by_itself(self):
        host = self.shown(QWidget(), (600, 400)); c = L.NotificationCenter(host); c.notify("A", seconds=.05); until(lambda: not c.items, 3, "the notification disappears")


class AnimationTests(GuiTest):
    def test_tween_is_interruptible_and_reuses_one_animation(self):
        Motion.enabled = True; o = QObject(); vals = []; t = Tween(o, vals.append, 120); t.to(1); pump(50); self.assertTrue(t.running); mid = t.value; t.to(0); self.assertLess(abs(t.value - mid), .2, "continues from where it was"); until(lambda: not t.running, 2); self.assertEqual(t.value, 0)
        for i in range(60): t.to(i % 2)
        self.assertEqual(len(o.findChildren(QVariantAnimation)), 1, "animations must not pile up")

    def test_reduced_motion_jumps(self):
        o = QObject(); vals = []; done = []; t = Tween(o, vals.append, 5000, on_done=lambda: done.append(1)); t.to(1); self.assertEqual((vals[-1], done, t.running), (1.0, [1], False))
        with mock.patch("suffer.ui.anim.prefers_reduced_motion", return_value=True): Motion.configure(True); self.assertFalse(Motion.enabled, "the system setting wins")
        with mock.patch("suffer.ui.anim.prefers_reduced_motion", return_value=False): Motion.configure(True, "balanced"); self.assertTrue(Motion.enabled); self.assertFalse(Motion.light_on_glass()); Motion.configure(False); self.assertFalse(Motion.enabled)

    def test_hovering_many_times_does_not_leak_objects(self):
        Motion.enabled = True; b = self.shown(L.LiquidGlassButton("x"))
        for i in range(50): b._hover_to(i % 2); b._press_to(i % 2)
        self.assertLessEqual(len(b.findChildren(QVariantAnimation)), 2)


class PointerLightTests(GuiTest):
    def _light(self):
        win = QWidget(); p = L.LiquidGlassPanel(parent=win); p.setGeometry(100, 100, 300, 200); child = QWidget(p); child.setGeometry(20, 20, 100, 60); self.shown(win, (600, 500)); calls = []; return win, p, PointerLight(win, lambda x, y, s: calls.append((x, y, s))), calls

    def test_follows_the_pointer_and_is_stronger_over_glass(self):
        win, p, l, calls = self._light(); l.move(QPointF(20, 20)); self.assertEqual(calls[-1], (20, 20, AMBIENT)); self.assertIsNone(p._light); l.move(QPointF(150, 150)); self.assertEqual(calls[-1], (150, 150, OVER_GLASS)); self.assertEqual(p._light, QPointF(50, 50))
        l._leave(); self.assertEqual(calls[-1][2], 0); self.assertEqual(p._glow.value, 0)

    def test_sleeps_when_the_pointer_rests(self):
        Motion.enabled = True; win, p, l, calls = self._light(); l.move(QPointF(10, 10)); l.move(QPointF(300, 200)); self.assertTrue(l.active); until(lambda: not l.active, 4, "the light comes to rest"); n = len(calls); pump(120); self.assertEqual(len(calls), n, "no work without movement"); self.assertAlmostEqual(calls[-1][0], 300, delta=1)

    def test_can_be_disabled_and_never_takes_events(self):
        win, p, l, calls = self._light(); from PySide6.QtCore import QEvent; from PySide6.QtGui import QMouseEvent
        e = QMouseEvent(QEvent.Type.MouseMove, QPointF(150, 150), QPointF(150, 150), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier); self.assertFalse(l.eventFilter(win, e)); self.assertEqual(calls[-1][:2], (150, 150)); l.set_enabled(False); n = len(calls); self.assertFalse(l.eventFilter(win, e)); self.assertEqual(len(calls), n)

    def test_balanced_mode_leaves_the_surfaces_alone(self):
        Motion.performance = "balanced"; win, p, l, calls = self._light(); l.move(QPointF(150, 150)); self.assertEqual(calls[-1][2], OVER_GLASS); self.assertIsNone(p._light)


if __name__ == "__main__":
    unittest.main()
