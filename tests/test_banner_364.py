"""3.64, Harry: the place and the clock by the speaker, only the prayer whose time it is in the middle of the
strip, all five left of the Kaaba on the home page, and Wi-Fi, Bluetooth and ring icons by the battery."""
import time
import unittest
from datetime import datetime
from unittest import mock

from tests.test_ui import APP, ASSETS, MainWindow, Settings, available_packs, load, shut
from salaah import homeday
from salaah.qt import QtCore, QtGui, QtWidgets, Qt

NIGHT = datetime(2027, 1, 1, 22, 44)       # Isha
MORNING = datetime(2027, 1, 1, 10, 0)      # after sunrise, before Dhuhr: no prayer's time


def settle(n=12):
    for _ in range(n):
        APP.processEvents()


class Case(unittest.TestCase):
    def window(self, **settings):
        w = MainWindow(load(ASSETS), available_packs(ASSETS),
                       Settings(**{"theme": "colour", "recitation": False, "place": "Bury",
                                   "latitude": 53.6, "longitude": -2.3, **settings}),
                       scale=1.0, save_settings=False, aspect=None, side=False)
        self.addCleanup(shut, w)
        w.resize(1920, 1200)
        w.show()
        settle()
        w.clock.stop()
        w.write_the_times(NIGHT)
        settle()
        return w

    def banner(self, w):
        return next(b for b in w.banners if b.isVisible() and getattr(b, "now_label", None) is not None)

    def icons(self, w):
        return {i.kind: i for i in self.banner(w).icons}


class TheStrip(Case):
    def test_the_left_says_where_and_when_and_no_prayers(self):
        b = self.banner(self.window())
        said = b.place_label.text()
        self.assertIn("Bury", said)
        self.assertEqual("22:44", b.clock.text())      # in figures of its own since 3.66
        for name in ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"):
            self.assertNotIn(name, said)

    def test_it_stands_by_the_speaker_in_light_blue_and_bigger(self):
        w = self.window()
        b = self.banner(w)
        self.assertLess(b.place_label.x(), b.width() * .15)
        self.assertLess(b.place_label.geometry().right(), b.now_label.geometry().left())
        self.assertIn("#4FC3F7" if theme_is_dark() else "#0277BD", b.place_label.text())
        self.assertGreater(b.place_label.fontMetrics().height(), b.now_label.fontMetrics().height() * .99)

    def test_the_prayer_whose_time_it_is_stands_dead_centre_in_a_green_box(self):
        b = self.banner(self.window())
        said = b.now_label.text()
        self.assertIn("Isha", said)
        self.assertIn("border", said)
        self.assertNotIn("Maghrib", said)
        self.assertLessEqual(abs(b.now_label.geometry().center().x() - b.width() / 2), 2)

    def test_when_it_is_no_prayers_time_the_next_one_stands_there_unboxed(self):
        w = self.window()
        w.write_the_times(MORNING)
        said = self.banner(w).now_label.text()
        self.assertIn("Dhuhr", said)
        self.assertNotIn("border", said)

    def test_a_long_town_never_runs_into_the_middle(self):
        for lang in ("en", "ur", "ru"):
            with self.subTest(lang=lang):
                b = self.banner(self.window(place="Llanfairpwllgwyngyllgogerychwyrndrobwll", lang=lang))
                self.assertFalse(b.place_label.geometry().intersects(b.now_label.geometry()))

    def test_the_icons_stand_before_the_battery_and_the_keys(self):
        w = self.window()
        b = self.banner(w)
        icons = self.icons(w)
        self.assertEqual({"wifi", "bluetooth", "ring"}, set(icons))
        xs = [icons[k].x() for k in ("ring", "bluetooth", "wifi")]      # 3.65
        self.assertEqual(sorted(xs), xs)
        self.assertGreater(xs[0], b.now_label.geometry().right())
        self.assertTrue(all(i.isVisible() for i in icons.values()))

    def test_the_battery_stands_level_with_them_and_just_after_them(self):
        from salaah.battery import Reading
        w = self.window()
        w.battery.now = Reading(35, True, 870, 0, (3710,) * 4)
        b = self.banner(w)
        mark = next(m for m in w.battery.marks if m.parentWidget() is b)
        mark.place()
        sign = self.icons(w)["wifi"]
        self.assertTrue(mark.isVisible())
        self.assertLessEqual(abs(mark.geometry().center().y() - sign.geometry().center().y()), 3)
        self.assertGreater(mark.x(), sign.geometry().right())
        self.assertGreater(mark.x(), b.now_label.geometry().right())

    def test_the_icons_light_with_what_is_connected(self):
        w = self.window()
        icons = self.icons(w)
        w.show_wifi_state("", False)
        self.assertEqual("off", icons["wifi"].state)
        w.show_wifi_state("Home", False)
        self.assertEqual("half", icons["wifi"].state)
        w.show_wifi_state("Home", True)
        self.assertEqual("on", icons["wifi"].state)
        w.settings.ring = "aa:bb"
        w.device_names = []
        w.update_status()
        self.assertEqual("off", icons["ring"].state)
        w.device_names = ["D01 Pro"]
        w.update_status()
        self.assertEqual("on", icons["ring"].state)
        self.assertEqual("on", icons["bluetooth"].state)
        w.device_names = []
        w.show_bt_state(None)
        w.update_status()
        self.assertEqual("off", icons["bluetooth"].state)

    def test_a_strip_made_later_knows_already(self):
        w = self.window()
        w.show_wifi_state("Home", True)
        later = w.make_banner(gear=False, home=True)      # made after the news
        self.assertEqual("on", {s.kind: s.state for s in later.icons}["wifi"])

    def press(self, widget):
        pos = QtCore.QPointF(widget.rect().center())
        for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
            APP.sendEvent(widget, QtGui.QMouseEvent(kind, pos, widget.mapToGlobal(pos), Qt.MouseButton.LeftButton,
                                                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        settle()

    def test_a_press_opens_the_menu_and_back_returns_to_where_you_were(self):
        for kind, page in (("wifi", "wifi_page"), ("bluetooth", "bt_page")):
            with self.subTest(kind=kind):
                w = self.window()
                w.open_the_knowledge_menu()
                settle()
                came_from = w.stack.currentWidget()
                self.press(self.icons(w)[kind])
                self.assertIs(getattr(w, page), w.stack.currentWidget())
                screen = w.wifi_screen if kind == "wifi" else w.bt_screen
                screen.leave.click()
                settle()
                self.assertIs(came_from, w.stack.currentWidget())


class TheHomePage(Case):
    def test_all_five_stand_left_of_the_kaaba_with_the_one_due_marked(self):
        w = self.window()
        door = w.welcome
        self.assertEqual(["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"], [r[0] for r in door.times_rows])
        self.assertEqual([False] * 4 + [True], [r[2] for r in door.times_rows])
        box = door.times_box()
        self.assertLess(box.right(), door.width() * .36)
        self.assertGreater(box.top(), door.field().top())
        self.assertLess(box.bottom(), door.height())

    def test_they_are_drawn(self):
        w = self.window()
        door = w.welcome
        box = door.times_box().toAlignedRect()
        with_them = door.grab(box).toImage()
        door.show_times([])
        self.assertNotEqual(with_them, door.grab(box).toImage())

    def test_on_a_ramadan_day_they_are_still_there_in_a_row_under_the_big_words(self):
        w = self.window()
        when = datetime(2027, 2, 10, 14, 0)
        w.look_at_the_day(when)
        w.write_the_times(when)
        settle()
        door = w.welcome
        self.assertTrue(door.special)
        box = door.times_box()
        self.assertGreater(box.top(), door.height() * .35)       # under the big words
        self.assertLess(box.bottom(), door.height() * .52)       # and above the town
        self.assertLessEqual(abs(box.center().x() - door.width() / 2), 2)
        area = box.toAlignedRect()
        door.resting = True
        with_them = door.grab(area).toImage()
        door.show_times([])
        self.assertNotEqual(with_them, door.grab(area).toImage())

    def test_the_date_line_has_no_clock_now(self):
        words = homeday.load_words(ASSETS, "en") if hasattr(homeday, "load_words") else self.window().day_words
        said = homeday.say_day(words, (1448, 7, 24), NIGHT)
        self.assertNotIn("22:44", said)
        self.assertIn("01/01/2027", said)


def theme_is_dark():
    from salaah import theme
    return bool(theme.palette().dark)
