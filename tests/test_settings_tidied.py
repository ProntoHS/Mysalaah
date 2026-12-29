"""The Settings page tidied, and the grown-ups' PIN in front of four things. Put in tests/, beside the others."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.environ.get('APP', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from salaah.qt import QtCore, QtWidgets
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.settings import Settings
from salaah.ui import BRICK, MINT, MainWindow, Picker
from salaah import challenge_ui as C, theme
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
CONTENT, PACKS = load(ASSETS), available_packs(ASSETS)


def settle(n=15):
    for _ in range(n):
        APP.processEvents()


def shut(w):
    """The window and its 7", which has no Qt parent, both let go of and deleted now: left to the
    collector they took the whole run down."""
    w.shutdown()
    side = getattr(w, "side", None)
    if side is not None:
        side.close()
        side.deleteLater()
    w.close()
    w.deleteLater()
    for _ in range(3):
        APP.processEvents()
        APP.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


class SettingsTidiedTest(unittest.TestCase):
    def window(self, size=(1920, 1080), side=False, **settings):
        w = MainWindow(CONTENT, PACKS, Settings(**{"theme": "dark", **settings}), scale=size[1] / 1080, save_settings=False, aspect=None, side=side)
        w.resize(*size); w.show(); w.open_settings(); settle()
        self.addCleanup(lambda: shut(w))
        return w

    def knob(self, w, name): return w.settings_screen.findChild(QtWidgets.QAbstractButton, name)
    def box(self, w): b = getattr(w, "online_box", None); return b if b is not None and b.isVisible() else None

    # -- the page --
    def test_the_switches_stand_in_one_line_at_the_end_of_their_rows(self):
        w = self.window(); knobs = [self.knob(w, n) for n in ("azaanSwitch", "onTheMapSwitch", "gameSoundsSwitch")]
        self.assertEqual(1, len({k.mapTo(w, QtCore.QPoint(0, 0)).x() for k in knobs}))
        for k, key in zip(knobs, ("azaan", "on_the_map", "game_sounds")):
            head = next(l for l in w.settings_screen.findChildren(QtWidgets.QLabel, "settingHead") if w.t("settings." + key).partition(" — ")[0] in l.text())
            self.assertLess(abs(head.mapTo(w, head.rect().center()).y() - k.mapTo(w, k.rect().center()).y()), 4)
            self.assertLess(head.mapTo(w, QtCore.QPoint(0, 0)).x(), k.mapTo(w, QtCore.QPoint(0, 0)).x())

    def test_location_is_green_when_the_mat_knows_where_it_is(self):
        for place, on, want in (("Bury", False, MINT), ("Bury", True, MINT), ("", False, BRICK)):
            self.assertEqual(want.lower(), self.window(place=place, on_the_map=on).place_dot.color.name(), (place, on))

    def test_the_pickers_have_an_arrow(self):
        """Wider at the top than at the bottom, which the little block was not."""
        for lang in ("en", "ur"):
            w = self.window(lang=lang); b = w.language_picker; self.assertIsInstance(b, Picker); im = b.grab().toImage(); h = im.height(); ink = im.pixelColor(2 * h, 1).lightness(); lit = []
            xs = range(int(h * .25), int(h * .75)) if lang == "ur" else range(im.width() - int(h * .75), im.width() - int(h * .25))
            for y in range(int(h * .3), int(h * .7)):
                n = sum(im.pixelColor(x, y).lightness() > 128 for x in xs); n and lit.append(n)
            self.assertGreater(len(lit), 5); self.assertGreater(lit[0], 3 * lit[-1])

    def test_sleep_after(self):
        w = self.window(); self.assertEqual(3, w.sleep_picker.currentData()); w.set_sleep_after(10); self.assertEqual(10, w.settings.sleep_after); self.assertEqual(600000, w.idle.interval()); w.set_sleep_after(0); self.assertEqual(900000, w.idle.interval())
        w = self.window(sleep_after=7); self.assertEqual(7, w.sleep_picker.currentData()); self.assertIn("7", w.sleep_picker.currentText())

    # -- the PIN --
    def test_nothing_is_asked_without_a_pin(self):
        w = self.window(); w.open_wifi(); self.assertIsNone(self.box(w)); self.assertIs(w.stack.currentWidget(), w.wifi_page); w.open_place(); self.assertIs(w.stack.currentWidget(), w.place_page)

    def test_wifi_and_location_wait_for_the_pin(self):
        w = self.window(parent_pin=C.seal("1234")); page = w.stack.currentWidget(); w.open_wifi(); settle(); b = self.box(w); self.assertIsNotNone(b); self.assertIs(w.stack.currentWidget(), page)
        b.pin("9999"); self.assertIs(w.stack.currentWidget(), page); b.pin("1234"); settle(); self.assertIsNone(self.box(w)); self.assertIs(w.stack.currentWidget(), w.wifi_page)
        w.open_settings(); w.open_place(); self.assertIsNone(self.box(w)); self.assertIs(w.stack.currentWidget(), w.place_page)      # not twice in a row
        w.go_home(); settle(); w.open_settings(); w.open_place(); self.assertIsNotNone(self.box(w)); self.box(w).reject()

    def test_the_map_switch(self):
        w = self.window(parent_pin=C.seal("1234")); asked = []; w.set_on_the_map = lambda yes: asked.append(yes)
        w.settings_screen = w.build_settings(); w.stack.addWidget(w.settings_screen); w.open_settings(); settle(); k = self.knob(w, "onTheMapSwitch")
        k.click(); settle(); self.assertFalse(k.isChecked()); self.assertEqual([], asked); self.box(w).reject(); self.assertFalse(k.isChecked())
        k.click(); self.box(w).pin("1234"); settle(); self.assertTrue(k.isChecked()); self.assertEqual([True], asked)
        w.grown_up_until = 0.0; k.click(); settle(); self.assertIsNone(self.box(w)); self.assertEqual([True, False], asked)      # off is always allowed

    def test_an_update_waits_for_the_pin(self):
        w = self.window(parent_pin=C.seal("1234")); w.check_for_update(); settle(); self.assertIsNotNone(self.box(w)); self.assertIsNone(w.notice); self.box(w).reject()

    def test_online_play_still_shows_its_switches(self):
        w = self.window(parent_pin=C.seal("1234")); w.open_online_play(); b = self.box(w); b.pin("1234"); self.assertEqual("switches", b.page); self.assertIsNotNone(self.box(w)); b.reject()

    def test_closing_the_box_does_not_give_more_tries(self):
        w = self.window(parent_pin=C.seal("1234"))
        for _ in range(C.PIN_TRIES): w.open_wifi(); self.box(w).pin("0000"); self.box(w).reject()
        w.open_wifi(); b = self.box(w); b.pin("1234"); self.assertIsNotNone(self.box(w)); w.pin_locked_until = 0.0; b.pin("1234"); self.assertIsNone(self.box(w))

    def test_forgetting_the_pin_from_the_card(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "salaah-forget-pin.txt"); s = Settings(parent_pin="x", online_play=True); s.save = lambda *_: None; self.assertEqual("", C.forget_from_the_card(s, p)); self.assertEqual("x", s.parent_pin)
            open(p, "w").close(); self.assertTrue(C.forget_from_the_card(s, p)); self.assertEqual(("", False), (s.parent_pin, s.online_play)); self.assertFalse(os.path.exists(p))
            open(p, "w").close(); rm, C.os.remove = C.os.remove, lambda *_: (_ for _ in ()).throw(PermissionError())      # a card the app may not write to
            try: C.forget_from_the_card(s, p); s.parent_pin = "new"; self.assertEqual("", C.forget_from_the_card(s, p)); self.assertEqual("new", s.parent_pin)
            finally: C.os.remove = rm

    # -- the juz --
    def test_the_juz_is_asked_in_the_quran_room(self):
        from salaah.quran_room import Panel
        w = self.window(side=True); self.assertIsNone(w.juz_button); p = w.rooms.panel; self.assertIsInstance(p, Panel); p.resize(600, 1024); p.show_choosing(); p.grab()
        self.assertNotIn("divide", [h[0] for _, h in p.spots])   # since 3.42 only with Juz chosen
        p.show_shelf("juz", 0); p.grab()
        spot = {h[1]: r for r, h in p.spots if h[0] == "divide"}; self.assertEqual({"madinah", "indopak"}, set(spot)); p.divided.emit("indopak"); self.assertEqual(("indopak",) * 3, (w.settings.juz_division, p.division, w.rooms.room.division))
        for n in range(1, 6): w.rooms.places.ribbon(n, 1)
        w.rooms.places.place = (2, 100); p.grab(); rows = [r for r, h in p.spots if h[0] == "open"]; top = min(r.top() for r, h in p.spots if h[0] == "divide")
        self.assertLessEqual(max(r.bottom() for r in rows), top - 32)      # five ribbons still leave room for the line above it
        self.assertIsNotNone(self.window().juz_button)                     # one screen: still in Settings


if __name__ == "__main__":
    unittest.main()
