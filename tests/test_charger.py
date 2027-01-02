"""3.64, Harry: "if the right charger is not put in, this causes a voltage drop. can we have a pop up saying something
like incorrect charger input detected. connect correct charger, and then dismiss, popup will ALWAYS appear until
correct / adequate voltage." His two chargers read 15.2 V (right) and 4.6 V (wrong)."""
import json
import unittest
from unittest import mock

from tests.test_battery import APP, ASSETS, MainWindow, OnTheMat, going
from salaah import battery, charger


def on(mv, plugged=True, percent=35):
    return battery.Reading(percent, plugged, 870, 0, (3710,) * 4, 14640, 0, 0, 0, (mv, 900, mv * 900 // 1000))


class TheReading(unittest.TestCase):
    def test_his_two_chargers(self):
        self.assertTrue(on(4600).weak_charger)
        self.assertFalse(on(15200).weak_charger)

    def test_a_charger_that_negotiated_nine_volts_is_let_be(self):
        self.assertFalse(on(9000).weak_charger)

    def test_no_charger_and_no_answer_are_not_a_wrong_charger(self):
        self.assertFalse(on(0, plugged=False).weak_charger)
        self.assertFalse(on(4600, plugged=False).weak_charger)
        self.assertFalse(on(0).weak_charger)       # plugged, but the charger's bytes did not come


class TheBox(unittest.TestCase):
    mat, says, low, wait = OnTheMat.mat, OnTheMat.says, OnTheMat.low, OnTheMat.wait   # not its tests as well

    def setUp(self):
        OnTheMat.setUp(self)
        self.clock = 1000.0
        patcher = mock.patch.object(charger.time, "monotonic", lambda: self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def feed(self, w, mv, n=3, **k):
        for _ in range(n):
            w.battery.hear(on(mv, **k))
        self.wait()

    def box(self, w):
        return w.battery.charger.box

    def up(self, w):
        return self.box(w) is not None and self.box(w).isVisible()

    def dismiss(self, w):
        next(b for b in self.box(w).findChildren(__import__("salaah.qt", fromlist=["QtWidgets"]).QtWidgets.QPushButton)
             if b.isVisibleTo(self.box(w))).click()
        self.wait()

    def test_it_comes_up_after_a_few_readings_and_says_what_to_do(self):
        w = self.mat()
        self.feed(w, 4600, n=2)
        self.assertFalse(self.up(w), "a charger starts at 5 V while it agrees what to give")
        self.feed(w, 4600, n=1)
        self.assertTrue(self.up(w))
        self.assertIn("Incorrect charger", self.box(w).text.text())
        self.assertIn("correct charger", self.box(w).text.text().lower())

    def test_the_right_charger_never_shows_it(self):
        w = self.mat()
        self.feed(w, 15200, n=8)
        self.assertFalse(self.up(w))

    def test_dismissed_it_comes_back_after_a_minute_for_as_long_as_it_is_wrong(self):
        w = self.mat()
        self.feed(w, 4600)
        for turn in range(3):
            with self.subTest(turn=turn):
                self.dismiss(w)
                self.assertFalse(self.up(w))
                self.clock += 40
                self.feed(w, 4600)
                self.assertFalse(self.up(w))
                self.clock += 25
                self.feed(w, 4600, n=1)
                self.assertTrue(self.up(w))

    def test_the_right_charger_takes_it_away_at_once(self):
        w = self.mat()
        self.feed(w, 4600)
        self.feed(w, 15200, n=1)
        self.assertFalse(self.up(w))

    def test_pulling_it_out_takes_it_away(self):
        w = self.mat()
        self.feed(w, 4600)
        w.battery.hear(going(35, cell=3710))
        self.wait()
        self.assertFalse(self.up(w))

    def test_a_missed_reading_of_the_charger_changes_nothing(self):
        w = self.mat()
        self.feed(w, 4600)
        self.feed(w, 0, n=1)
        self.assertTrue(self.up(w))

    def test_readings_with_no_figure_never_add_up_to_a_wrong_charger(self):
        w = self.mat()
        self.feed(w, 0, n=8)
        self.assertFalse(self.up(w))

    def test_never_during_a_prayer_or_the_call_or_asleep_or_updating(self):
        for busy in ("playing", "calling", "asleep", "updating"):
            with self.subTest(busy):
                w = self.mat()
                with mock.patch.object(w if busy == "asleep" else MainWindow, busy, True, create=True):
                    self.feed(w, 4600, n=6)
                    self.assertFalse(self.up(w))
                self.feed(w, 4600, n=1)
                self.assertTrue(self.up(w), "and it says it afterwards")

    def test_one_already_up_gets_out_of_the_way_of_a_prayer_and_of_sleep(self):
        w = self.mat()
        self.feed(w, 4600)
        w.start("fajr", w.school.prayers["fajr"][0])
        self.assertFalse(self.up(w))
        w.go_home()
        self.feed(w, 4600, n=1)
        self.assertTrue(self.up(w), "put aside is not dismissed: no minute to wait")
        w.sleep()
        self.assertFalse(self.up(w))
        w.wake()

    def test_the_call_to_prayer_is_not_held_up_by_it(self):
        w = self.mat()
        self.feed(w, 4600)
        self.assertIsNone(w.notice, "a box of its own: the call, sleep and the ring's questions all wait for `notice`")
        w.call_to_prayer("fajr")
        self.assertTrue(w.calling)
        self.assertFalse(self.up(w))
        w.end_the_call()

    def test_a_low_battery_still_speaks(self):
        w = self.mat()
        self.feed(w, 4600)
        self.assertTrue(w.battery.may_say(battery.IS_VERY_LOW))
        self.assertFalse(self.up(w), "the charger's box gets off the screen before the battery's warning goes on it")
        self.low(w, 9, cell=3500)
        self.assertIsNotNone(w.notice)

    def test_it_is_in_all_ten_languages(self):
        english = None
        for lang in ("en", "ar", "ur", "ru", "zh", "bn", "hi", "es", "fr", "pt"):
            with self.subTest(lang):
                said = json.loads((ASSETS / "content" / "packs" / lang / "pack.json").read_text(encoding="utf-8"))
                flat = json.dumps(said, ensure_ascii=False)
                for key in ("battery.charger_title", "battery.charger_wrong", "battery.charger_dismiss"):
                    self.assertIn(f'"{key}"', flat)
                w = self.mat(lang=lang)
                self.feed(w, 4600)
                self.assertTrue(self.up(w))
                english = english or self.box(w).text.text()
                self.assertEqual(lang == "en", self.box(w).text.text() == english)
                self.assertLess(self.box(w).width(), w.width())
                self.assertLess(self.box(w).height(), w.height())


class TheWatch(unittest.TestCase):
    def test_while_the_charger_is_wrong_every_look_is_a_whole_one(self):
        """Or three readings of a wrong charger would take half a minute, and the right one as long to be believed."""
        looks = []
        board = mock.Mock()
        board.status.return_value = 0x20
        board.look.side_effect = lambda: looks.append(1) or on(4600)
        watch = battery.Watch(board, lambda r: None)
        for tick in range(4):
            watch.ask(100.0 + 3 * tick)
        self.assertEqual(4, len(looks))
