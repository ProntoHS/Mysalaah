"""3.48: the four edits of 27 December 2026 -- the update button's corner, the mat's own speaker,
the radio's stop button and the box that says a new version is out."""
import time
import unittest

from salaah import update as updater
from salaah.bluetooth import Speaker
from salaah.qt import QtCore
from salaah.content import available_packs, load
from salaah.ui import ARABIC_ONLY, MainWindow, Notice

import test_ui as T

ASSETS = T.ASSETS
BUILT_IN = "Built-in Audio Digital Stereo (HDMI)"


def release(version="99.0", size=915_000_000):
    return updater.Release(version=version, url="https://example.invalid/x.zip", sha256="0" * 64, bytes=size)


class Base(unittest.TestCase):
    def window(self, lang="en", **more):
        more.setdefault("theme", "light")
        w = MainWindow(load(ASSETS), available_packs(ASSETS), T.Settings(lang=lang, place="Bury", **more),
                       scale=1.0, save_settings=False, aspect=None, side=False)
        w.resize(1920, 1080)
        w.show()
        w.begin()
        T.settle()
        self.addCleanup(lambda: T.shut(w))
        return w


class TheUpdateButtonsCorner(Base):
    def place(self, lang):
        w = self.window(lang)
        w.open_settings()
        T.settle(10)
        b = w.update_button
        at = b.mapTo(w, QtCore.QPoint(0, 0))
        return w, at.x(), w.width() - at.x() - b.width(), w.height() - at.y() - b.height()

    def test_left_to_right_it_is_in_the_bottom_right_corner(self):
        _w, _left, right, bottom = self.place("en")
        self.assertEqual((0, 0), (right, bottom))

    def test_right_to_left_it_is_in_the_bottom_left_corner(self):
        for lang in ("ur", ARABIC_ONLY):
            with self.subTest(lang):
                _w, left, _right, bottom = self.place(lang)
                self.assertEqual((0, 0), (left, bottom))

    def test_the_columns_keep_the_same_room_each_side(self):
        for lang in ("en", "ur"):
            with self.subTest(lang):
                w = self.place(lang)[0]
                area = w.settings_scroll
                x = area.mapTo(w, QtCore.QPoint(0, 0)).x()
                self.assertEqual(x, w.width() - x - area.width())


class TheMatsOwnSpeaker(Base):
    def shown(self, speaker, sink, lang="en"):
        w = self.window(lang)
        w.open_settings()
        w.show_bt_state((speaker, sink))
        return w, w.bt_value.text()

    def test_with_nothing_connected_it_is_the_internal_speaker_and_green(self):
        w, said = self.shown(None, BUILT_IN)
        self.assertEqual("Internal speaker", said)
        self.assertEqual(T_MINT.lower(), w.bt_dot.color.name())

    def test_with_only_the_ring_offering_itself(self):
        _w, said = self.shown(Speaker(mac="AA:BB:CC:DD:EE:FF", name="D01 Pro"), BUILT_IN)
        self.assertEqual("Internal speaker", said)

    def test_a_real_speaker_is_still_named(self):
        _w, said = self.shown(Speaker(mac="AA:BB:CC:DD:EE:FF", name="XinYi"), "XinYi")
        self.assertEqual("XinYi", said)

    def test_nothing_known_is_still_off(self):
        w, said = self.shown(None, "")
        self.assertEqual(w.t("bt.off"), said)

    def test_the_bluetooth_screen_says_it_too(self):
        w = self.window()
        self.assertEqual("Internal speaker", w.sink_name(BUILT_IN))
        self.assertEqual("XinYi", w.sink_name("XinYi"))


class TheRadiosStopButton(Base):
    def test_it_is_between_the_two_rows_on_every_page(self):
        w = self.window()
        w.stack.setCurrentWidget(w.corner_page)
        w.corner_screen.setCurrentWidget(w.radio_screen)
        T.settle(10)
        r = w.radio_screen
        r.online = lambda: True
        seen = set()
        for page in range(r.pages):
            r.page = page
            r.fill()
            r.playing = r.rows_for[0]
            T.settle(10)
            r.size_the_boxes()
            r.show_the_stop()
            T.settle(10)
            cards = r.boxes + r.empties
            top, low = cards[0], cards[-1]
            foot = top.mapTo(r, QtCore.QPoint(0, top.height())).y()
            head = low.mapTo(r, QtCore.QPoint(0, 0)).y()
            stop = r.stop_after.geometry()
            self.assertGreaterEqual(stop.top(), foot, f"page {page}: over the top row")
            self.assertLessEqual(stop.bottom(), head, f"page {page}: over the bottom row")
            self.assertLessEqual(abs(stop.center().x() - r.width() // 2), 1)
            seen.add(stop.y())
        self.assertGreater(r.pages, 1)
        self.assertEqual(1, len(seen), "it moved between pages")


class TheNewVersionBox(Base):
    def told(self, w, what=None):
        w.update_answered(what if what is not None else release())
        T.settle()
        return w.notice

    def buttons(self, box):
        return [b.text() for b in box.choices]

    def test_it_looks_shortly_after_starting_and_then_daily(self):
        w = self.window()
        self.assertTrue(w.newer_timer.isActive())
        self.assertEqual(w.UPDATE_LOOK_AFTER, w.newer_timer.interval())
        w.update_answered(release(MainWindow_version()))
        self.assertEqual(24 * 60 * 60 * 1000, w.newer_timer.interval())
        self.assertIsNone(w.notice)

    def test_no_internet_says_nothing_and_tries_in_an_hour(self):
        w = self.window()
        w.update_answered(updater.Refused("no network"))
        self.assertIsNone(w.notice)
        self.assertEqual(60 * 60 * 1000, w.newer_timer.interval())

    def test_the_asking_is_off_the_screens_thread(self):
        w = self.window()
        was = updater.check
        self.addCleanup(setattr, updater, "check", was)

        def slow(*_a, **_k):
            time.sleep(0.3)
            return release()
        updater.check = slow
        began = time.monotonic()
        w.look_for_a_newer_version()
        self.assertLess(time.monotonic() - began, 0.2)
        for _ in range(100):
            time.sleep(0.05)
            T.settle()
            if w.notice is not None:
                break
        self.assertIsNotNone(w.notice)

    def test_the_box_says_the_version_and_size_with_yes_and_dismiss(self):
        w = self.window()
        box = self.told(w)
        self.assertIsInstance(box, Notice)
        said = box.text.text()
        self.assertIn("99.0", said)
        self.assertIn("915 MB", said)
        self.assertEqual(["DISMISS", "YES"], self.buttons(box))

    def test_dismiss_is_remembered_for_that_version_only(self):
        w = self.window()
        self.told(w).choices[0].click()
        T.settle()
        self.assertEqual("99.0", w.settings.update_skipped)
        self.assertIsNone(self.told(w))
        self.assertIsNotNone(self.told(w, release("99.1")))

    def test_yes_installs(self):
        w = self.window()
        got = []
        w.apply_update = got.append
        self.told(w).choices[1].click()
        T.settle(10)
        self.assertEqual(["99.0"], [r.version for r in got])
        self.assertEqual("", w.settings.update_skipped)

    def test_yes_asks_for_the_pin_first(self):
        w = self.window(parent_pin="set")
        got, then = [], []
        w.apply_update = got.append
        w.ask_a_grown_up = lambda go: False if then else (then.append(go) or True)
        self.told(w).choices[1].click()
        T.settle(10)
        self.assertEqual([], got)
        then[0]()
        self.assertEqual(1, len(got))

    def test_unanswered_it_goes_away_and_asks_again(self):
        w = self.window()
        w.UPDATE_ASK_FOR = 50
        self.told(w)
        for _ in range(20):
            time.sleep(0.02)
            T.settle()
        self.assertIsNone(w.notice)
        self.assertEqual(60 * 60 * 1000, w.newer_timer.interval())
        self.assertEqual("", w.settings.update_skipped)

    def test_it_waits_while_the_mat_is_busy(self):
        def settings(w):
            w.open_settings()

        def mosque_prayer(w):
            w.start("fajr", w.school.prayers["fajr"][0])

        def asleep(w):
            w.asleep = True

        def calling(w):
            w.call_box = w.a_box = Notice(w, w.px, "call")
            w.call_box.show()

        def sounding(w):
            w.something_is_sounding = lambda: True

        for busy in (settings, mosque_prayer, asleep, calling, sounding):
            with self.subTest(busy.__name__):
                w = self.window()
                busy(w)
                T.settle()
                self.assertIsNone(self.told(w))
                self.assertEqual(w.UPDATE_BUSY_RETRY, w.newer_timer.interval())
                w.asleep = False

    def test_it_comes_when_the_mat_is_free_again(self):
        w = self.window()
        w.open_settings()
        self.assertIsNone(self.told(w))
        w.go_home()
        w.newer_timer.timeout.emit()
        T.settle()
        self.assertIsNotNone(w.notice)

    def test_the_call_to_prayer_takes_it_away(self):
        w = self.window()
        box = self.told(w)
        w.call_to_prayer("dhuhr")
        T.settle()
        self.assertFalse(box.isVisible())
        self.assertIsNone(w.notice)
        self.assertEqual("", w.settings.update_skipped)

    def test_the_ring_answers_it_and_dismiss_comes_first(self):
        from salaah.buttons import LOUDER, NEXT
        w = self.window()
        got = []
        w.apply_update = got.append
        box = self.told(w)
        front = w.stack.currentWidget()
        w.on_button(NEXT)                       # nothing chosen: nothing happens, here or behind
        T.settle()
        self.assertTrue(box.isVisible())
        self.assertIs(front, w.stack.currentWidget())
        w.on_button(LOUDER)
        w.on_button(NEXT)
        T.settle(10)
        self.assertEqual("99.0", w.settings.update_skipped)
        self.assertEqual([], got)

    def test_so_does_the_power_button(self):
        w = self.window()
        box = self.told(w)
        w.sleep()
        T.settle()
        self.assertFalse(box.isVisible())
        w.wake()

    def test_every_pack_but_arabic_has_the_words(self):
        for lang, pack in available_packs(ASSETS).items():
            if lang == ARABIC_ONLY:
                continue
            for key in ("update.offer", "update.yes", "update.dismiss", "settings.internal_speaker"):
                with self.subTest(lang=lang, key=key):
                    self.assertIn(key, pack.ui)


def MainWindow_version():
    from salaah import __version__
    return __version__


from salaah.ui import MINT as T_MINT          # noqa: E402

if __name__ == "__main__":
    unittest.main()
