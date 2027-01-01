"""Normal and Saver (salaah/saver.py), and the mat that is too hot (salaah/heat.py)."""
import unittest
from types import SimpleNamespace
from unittest import mock

import test_battery as tb
from test_battery import APP, MainWindow, QtTest, QtWidgets, Qt, charging, going
from salaah import heat, saver


class Mat(tb.OnTheMat):
    def setUp(self):
        super().setUp()
        self.addCleanup(saver.keep_still, False)

    def mat(self, **s):
        w = super().mat(**s)
        self.lit = []
        w.backlight = SimpleNamespace(available=True, set=lambda n, floor=10: self.lit.append(n), settle=lambda *_: None)
        return w

    def key(self, w, saving):
        w.open_battery(); self.wait()
        keys = w.battery_page.drawn.modes.findChildren(QtWidgets.QPushButton)
        QtTest.QTest.mouseClick(keys[saving], Qt.MouseButton.LeftButton); self.wait()
        return keys


class SaverTest(Mat):
    def test_the_key_dims_and_puts_back(self):
        w = self.mat(brightness=80, sleep_after=5); w.battery.hear(going(60)); keys = self.key(w, 1)
        self.assertTrue(keys[1].isChecked()); self.assertFalse(keys[0].isChecked()); self.assertEqual((40, 80, True), (self.lit[-1], w.settings.brightness, w.settings.saver))
        self.key(w, 0); self.assertEqual((80, False, 5), (self.lit[-1], w.settings.saver, w.saver.minutes()))

    def test_a_screen_already_dimmer_is_not_made_brighter(self):
        w = self.mat(brightness=25); w.battery.hear(going(60)); w.saver.choose(True); self.assertEqual(25, w.saver.brightness())

    def test_it_comes_on_at_twenty_with_the_box_and_goes_with_the_charger(self):
        w = self.mat(brightness=80); self.low(w, 21); self.assertFalse(w.saver.on); self.low(w, 20); self.assertTrue(w.saver.on)
        self.assertIn('Saver is on', self.says(w)); self.assertEqual(40, self.lit[-1]); self.assertFalse(w.settings.saver)
        w.battery.judged = None; w.battery.hear(charging(20)); self.assertFalse(w.saver.on); self.assertEqual(80, self.lit[-1])

    def test_never_under_a_prayer_and_never_against_a_hand(self):
        w = self.mat(brightness=80)
        with mock.patch.object(MainWindow, 'playing', True, create=True): self.low(w, 18); self.assertFalse(w.saver.on)
        self.low(w, 18); self.assertTrue(w.saver.on); w.saver.choose(False); self.low(w, 9); self.assertFalse(w.saver.on)

    def test_one_that_was_chosen_outlives_the_charger(self):
        w = self.mat(); w.battery.hear(going(60)); w.saver.choose(True); w.battery.hear(charging(60)); self.assertTrue(w.saver.on)

    def test_a_chosen_one_is_no_trap_on_a_mat_whose_battery_cannot_be_read(self):
        w = self.mat(saver=True, brightness=80); self.assertFalse(w.saver.on); w.battery.hear(going(60)); self.assertTrue(w.saver.on); w.battery.hear(None); self.assertFalse(w.saver.on)

    def test_the_slider_wins(self):
        w = self.mat(brightness=80); w.battery.hear(going(60)); w.saver.choose(True); self.assertEqual(40, w.brightness_bar.value()); self.assertEqual('40%', w.brightness_read.text()); self.assertEqual(80, w.settings.brightness)
        w.brightness_bar.setValue(70); self.assertEqual((70, 70), (self.lit[-1], w.settings.brightness)); w.saver.choose(False); self.assertEqual(70, self.lit[-1])
        w.saver.choose(True); self.assertEqual(40, self.lit[-1])

    def test_sleep(self):
        w = self.mat(sleep_after=3); w.battery.hear(going(60)); w.saver.choose(True); w.battery.put_away(); w.go_home(); self.wait(); w.stir()
        self.assertEqual((1, 60_000), (w.quiet_minutes(), w.idle.interval()))
        with mock.patch.object(w, 'warn_before_sleep') as warn:
            w.maybe_sleep(); warn.assert_not_called()
            w.stirred -= 61; w.maybe_sleep(); warn.assert_called_once()
        w.open_settings(); self.wait(); w.stir(); self.assertEqual((3, 60_000), (w.quiet_minutes(), w.idle.interval())); w.stirred -= 61
        with mock.patch.object(w, 'warn_before_sleep') as warn: w.maybe_sleep(); warn.assert_not_called(); self.assertTrue(w.idle.isActive()); w.stirred -= 120; w.maybe_sleep(); warn.assert_called_once()
        w.set_sleep_after(10); self.assertEqual(10, w.quiet_minutes()); w.go_home(); self.wait()
        with mock.patch.object(MainWindow, 'playing', True, create=True): w.saver.aside.clear(); self.assertGreaterEqual(w.quiet_minutes(), 3)

    def test_never_asleep_is_not_never_in_saver_but_is_again_after(self):
        w = self.mat(sleep_after=0); w.battery.hear(going(60)); self.assertEqual(0, w.quiet_minutes()); w.saver.choose(True); self.assertEqual(1, w.quiet_minutes()); w.saver.choose(False); self.assertEqual(0, w.quiet_minutes())

    def test_the_pictures_keep_still(self):
        from salaah.qt import QtGui
        going_on = QtGui.QMovie.MovieState.Running
        w = self.mat(); w.battery.hear(going(60)); self.wait(); front = w.welcome
        self.assertEqual(going_on, front.film.state()); self.assertTrue(front.living.isActive())
        w.saver.choose(True); self.wait(); self.assertNotEqual(going_on, front.film.state()); self.assertEqual(0, front.film.currentFrameNumber()); self.assertFalse(front.living.isActive()); front.grab()
        w.open_topic('angels'); self.wait(); panel = w.topic_screen.film_panel; self.assertTrue(panel.isVisible()); self.assertFalse(panel.running()); self.assertFalse(panel.film.currentPixmap().isNull())
        w.saver.choose(False); self.assertTrue(panel.running()); w.saver.choose(True); self.assertFalse(panel.running())
        w.open_topic('wudu'); self.wait(); panel = w.topic_screen.film_panel
        if panel.isVisible(): self.assertTrue(panel.running(), 'a film that teaches goes on')
        w.go_home(); self.wait(); w.saver.choose(False); self.assertEqual(going_on, front.film.state()); self.assertTrue(front.living.isActive())

    def test_asleep_the_screens_stay_dark_and_waking_is_right(self):
        w = self.mat(brightness=80); self.low(w, 18); w.battery.put_away(); w.sleep(); self.assertEqual(0, self.lit[-1]); w.battery.judged = None; w.battery.hear(charging(20)); self.assertFalse(w.saver.on); self.assertEqual(0, self.lit[-1])
        w.wake(); self.wait(); self.assertEqual(80, self.lit[-1]); self.assertFalse(saver.still)

    def test_the_sound_is_left_alone(self):
        w = self.mat(volume=80); w.battery.hear(going(60)); w.saver.choose(True); self.assertEqual(80, w.settings.volume)


class HeatTest(Mat):
    def hot(self, w, degrees, n=heat.SURE):
        w.fan = SimpleNamespace(degrees=lambda: degrees, check=lambda: True, set=lambda *_: True)
        for _ in range(n): w.watch_the_temperature()

    def test_a_minute_at_eighty_says_so_once_and_saves(self):
        w = self.mat(brightness=80); self.hot(w, 81, heat.SURE - 1); self.assertIsNone(w.notice); self.hot(w, 81, 1)
        self.assertIn('too warm', self.says(w)); self.assertTrue(w.saver.on); self.assertEqual(40, self.lit[-1]); w.notice.reject(); self.wait(); self.hot(w, 81); self.assertIsNone(w.notice)
        self.hot(w, 74, 1); self.assertTrue(w.saver.on); self.hot(w, 69, 1); self.assertFalse(w.saver.on); self.hot(w, 81); self.assertIsNotNone(w.notice)

    def test_a_moment_of_it_is_nothing_and_no_thermometer_is_nothing(self):
        w = self.mat()
        for _ in range(4): self.hot(w, 86, 2); self.hot(w, 72, 1); self.hot(w, None, 9)
        self.assertIsNone(w.notice); self.assertEqual([], self.did)

    def test_eighty_five_counts_down_and_turns_off(self):
        w = self.mat(); w.battery.hear(going(60)); self.hot(w, 85.4, 1); self.hot(w, 83.5, 4); self.assertIn('60 seconds', self.says(w))
        w.notice.reject(); self.wait()
        for _ in range(51): w.heat.count()
        self.assertIn('9 seconds', self.says(w))
        for _ in range(9): w.heat.count()
        self.assertEqual(['halt', 'cut'], self.did); self.hot(w, 86, 9); self.assertEqual(['halt', 'cut'], self.did)

    def test_on_the_mains_the_board_is_left_alone(self):
        w = self.mat(); w.battery.hear(charging(60)); self.hot(w, 86); [w.heat.count() for _ in range(60)]; self.assertEqual(['halt'], self.did)

    def test_cooling_stops_it(self):
        w = self.mat(); self.hot(w, 86); self.assertIn('seconds', self.says(w)); self.hot(w, 77, 0); w.heat.count(); self.assertIsNone(w.notice); self.assertFalse(w.heat.tick.isActive()); self.assertEqual([], self.did)

    def test_a_prayer_is_let_finish_unless_it_is_ninety(self):
        w = self.mat()
        with mock.patch.object(MainWindow, 'playing', True, create=True):
            self.hot(w, 86); self.assertIsNone(w.notice); self.hot(w, 90, 1); self.assertIn('seconds', self.says(w))

    def test_an_update_is_never_cut_short(self):
        w = self.mat(); w.updating = True; self.hot(w, 91, 9); self.assertIsNone(w.notice); w.updating = False; self.hot(w, 91, 1); w.updating = True; w.heat.count(); self.assertFalse(w.heat.tick.isActive()); w.updating = False

    def test_asleep_it_turns_off_without_a_word(self):
        w = self.mat(); w.sleep(); self.hot(w, 82); self.assertEqual([], self.did); self.hot(w, 86); self.assertEqual(['halt'], self.did)

    def test_a_broken_fan_costs_nothing(self):
        w = self.mat(); w.fan = SimpleNamespace(degrees=mock.Mock(side_effect=OSError), check=mock.Mock(side_effect=OSError), set=lambda *_: True); w.watch_the_temperature()

    def test_the_words_in_every_language(self):
        import json, re
        packs = {f.parent.name: json.loads(f.read_text(encoding='utf-8'))['ui'] for f in (tb.ASSETS / 'content' / 'packs').glob('*/pack.json')}
        for lang, ui in packs.items():
            for k in ('heat.title', 'heat.warm', 'heat.off'):
                self.assertTrue(ui[k]); self.assertEqual(re.findall(r'{\w+}', packs['en'][k]), re.findall(r'{\w+}', ui[k]), (lang, k))
                if lang != 'en': self.assertNotEqual(packs['en'][k], ui[k], (lang, k))


def load_tests(loader, _tests, _pattern):
    """The mat is borrowed from test_battery, whose own tests are not run again here."""
    return unittest.TestSuite(case(n) for case in (SaverTest, HeatTest) for n in loader.getTestCaseNames(case) if n in case.__dict__)


if __name__ == "__main__":
    unittest.main()
