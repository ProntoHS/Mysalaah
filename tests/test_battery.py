"""The battery: what the board says, when the mat speaks up, and when it turns itself off (3.57).
    xvfb-run -a python3 -m unittest tests.test_battery"""
import json, struct, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from salaah import battery
from salaah.battery import AT_THE_FLOOR, FINE, IS_EMPTY, IS_LOW, IS_VERY_LOW, Judge, Reading, SharedButton, understand
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.power import SleepSwitch
from salaah.qt import QtCore, QtWidgets
from salaah.settings import Settings
from salaah.ui import MainWindow
from test_settings_tidied import shut

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
C, K = load(ASSETS), available_packs(ASSETS)


def going(percent, cell=3500, minutes=90): return Reading(percent, False, -1700, minutes, (cell+20, cell, cell+10, cell+15))
def charging(percent): return Reading(percent, True, 900, 0, (3700,)*4)


class WhatTheBoardSays(unittest.TestCase):
    CELLS = struct.pack('<4H', 3712, 3705, 3710, 3709)

    def pack(self, percent=64, current=-1700, left=130): return struct.pack('<HhHHHH', 14836, current, percent, 3200, left, 0)

    def test_the_registers_as_the_manual_lays_them_out(self):
        r = understand(b'\x00', self.pack(), self.CELLS)
        self.assertEqual((64, False, -1700, 130, 3705, True), (r.percent, r.plugged, r.current, r.minutes, r.weakest, r.draining))
        r = understand(b'\xa2', self.pack(current=1500, left=65535), self.CELLS); self.assertEqual((True, 0, False), (r.plugged, r.minutes, r.draining))

    def test_a_charger_too_weak_to_keep_up_is_still_going_down(self):
        self.assertTrue(understand(b'\x20', self.pack(current=-900), self.CELLS).draining)

    def test_numbers_no_battery_could_have_are_not_an_answer(self):
        self.assertIsNone(understand(b'\x00', self.pack(percent=65535), self.CELLS)); self.assertIsNone(understand(b'\x00', self.pack(), bytes(8)))

    def test_no_board_and_no_bus(self):
        self.assertIsNone(battery.find(battery.Board('/nowhere/i2c-1')))

    def test_the_pins_are_given_back_once_when_nothing_answers(self):
        asked = []
        class Shy:
            path = '/dev/null'
            def look(self): return going(50) if asked else None
        self.assertIsInstance(battery.find(Shy(), give_back=lambda: asked.append(1) or True), Shy); self.assertEqual([1], asked)
        asked.clear(); self.assertIsNone(battery.find(Shy(), may_touch_the_pins=False, give_back=lambda: asked.append(1) or True)); self.assertEqual([], asked)

    def test_only_a_pi_3_or_4_has_its_pins_touched(self):
        for name, want in (('Raspberry Pi 4 Model B Rev 1.5\0', True), ('Raspberry Pi 5 Model B\0', False)):
            with tempfile.NamedTemporaryFile('w') as f:
                f.write(name); f.flush(); ran = []
                self.assertEqual(want, battery._give_the_pins_back(run=lambda a, **k: ran.append(a) or SimpleNamespace(returncode=0), model=f.name)); self.assertEqual(want, bool(ran))


class TheJudge(unittest.TestCase):
    def after(self, *readings):
        j = Judge(); return [j.hear(r) for r in readings]

    def test_the_levels(self):
        self.assertEqual([FINE, IS_LOW, IS_LOW, IS_VERY_LOW], self.after(going(21), going(20), going(11), going(10)))

    def test_one_bad_reading_turns_nothing_off(self):
        self.assertNotIn(IS_EMPTY, self.after(going(60), going(1), going(60), going(1), going(1), going(60)))
        self.assertEqual(IS_EMPTY, self.after(*[going(5)]*3)[-1]); self.assertEqual(AT_THE_FLOOR, self.after(*[going(2)]*3)[-1])

    def test_a_board_that_says_empty_over_well_cells_is_not_believed(self):
        self.assertNotIn(IS_EMPTY, self.after(*[going(0, cell=3900)]*20)); self.assertNotIn(AT_THE_FLOOR, self.after(*[going(0, cell=3900)]*20))

    def test_a_board_that_says_full_over_empty_cells_is_not_believed_either(self):
        self.assertEqual(IS_EMPTY, self.after(*[going(60, cell=3340)]*3)[-1]); self.assertEqual(AT_THE_FLOOR, self.after(*[going(60, cell=3260)]*3)[-1])

    def test_the_charger_clears_it(self):
        self.assertEqual([FINE, IS_VERY_LOW], self.after(*[going(5)]*3, charging(5), going(5))[-2:])


class TheButtonOnTheSamePin(unittest.TestCase):
    def made(self):
        b = SharedButton(3, start=False, levels=lambda: 8); self.said = []
        b.when_held, b.when_released = lambda: self.said.append('held'), lambda: self.said.append('up'); return b

    def look(self, b, pattern, step=.025):
        for i, c in enumerate(pattern): b.step(c == '_', i*step)

    def test_the_bus_is_not_a_finger(self):
        b = self.made(); self.look(b, '--_--__--_-__-_--'*10); self.assertEqual([], self.said)

    def test_a_press_and_a_hold(self):
        b = self.made(); self.look(b, '--'+'_'*8+'---'); self.assertEqual(['up'], self.said)
        b = self.made(); self.look(b, '--'+'_'*100+'---'); self.assertEqual(['held', 'up'], self.said)

    def test_the_sleep_switch_cannot_tell(self):
        said, made = [], []
        def make(pin, **how):
            made.append(SharedButton(pin, start=False, levels=lambda: 8, **how)); return made[-1]
        s = SleepSwitch(lambda: said.append('press'), lambda: said.append('hold'), pins=3, button=make); self.assertTrue(s.start())
        self.look(made[0], '-'+'_'*8+'--'); self.look(made[0], '-'+'_'*100+'--'); self.assertEqual(['press', 'hold'], said); s.stop()


class WhichPiCanShareThePin(unittest.TestCase):
    def model(self, name):
        f = tempfile.NamedTemporaryFile('w', delete=False); f.write(name + '\0'); f.close(); self.addCleanup(Path(f.name).unlink)
        return f.name

    def test_pi_3_and_4_and_their_modules_only(self):
        for name in ('Raspberry Pi 3 Model B Plus Rev 1.3', 'Raspberry Pi 4 Model B Rev 1.5', 'Raspberry Pi 400 Rev 1.0',
                     'Raspberry Pi Compute Module 4 Rev 1.1'):
            self.assertTrue(battery.can_share_the_pin(self.model(name)), name)
        for name in ('Raspberry Pi 5 Model B Rev 1.0', 'Raspberry Pi Compute Module 5 Rev 1.0', 'Something else'):
            self.assertFalse(battery.can_share_the_pin(self.model(name)), name)
        self.assertFalse(battery.can_share_the_pin('/nowhere/model'))

    def watched(self, name):
        made = []
        def button(pin, **how):
            made.append(('gpiozero', pin)); return SimpleNamespace(is_pressed=False)
        def shared(pin, **how):
            made.append(('looked at', pin)); return SimpleNamespace(is_pressed=False)
        with mock.patch.dict(sys.modules, {'gpiozero': SimpleNamespace(Button=button)}), mock.patch.object(battery, 'SharedButton', shared):
            s = SleepSwitch(lambda: None, lambda: None, button=battery.buttons_beside(3, model=self.model(name))); s.start()
        return made, s

    def test_a_pi_4_looks_at_the_shared_pin_and_claims_the_other(self):
        self.assertEqual([('looked at', 3), ('gpiozero', 17)], self.watched('Raspberry Pi 4 Model B')[0])

    def test_a_pi_5_leaves_the_shared_pin_alone_and_says_why(self):
        made, s = self.watched('Raspberry Pi 5 Model B')
        self.assertEqual([('gpiozero', 17)], made); self.assertEqual((17,), s.watching); self.assertIn('battery', s.why)


class OnTheMat(unittest.TestCase):
    def mat(self, **s):
        w = MainWindow(C, K, Settings(**{'theme': 'colour', 'place': 'Bury', **s}), scale=1200/1080, save_settings=False, aspect=None, side=True)
        w.resize(1920, 1200); w.side.resize(600, 1024); w.show(); w.side.show(); self.addCleanup(lambda: shut(w)); self.addCleanup(w.battery.stop)
        self.did = []; w.halt = SimpleNamespace(why='', now=lambda: self.did.append('halt') or self.agrees); self.agrees = True
        self.charger_in = False
        w.battery.board = SimpleNamespace(cut_the_power_soon=lambda: self.did.append('cut'),
                                          look=lambda: charging(5) if self.charger_in else w.battery.now); APP.processEvents(); return w

    def says(self, w): return w.notice.text.text() if w.notice is not None else None
    def low(self, w, *a, n=3, **k):
        for _ in range(n): w.battery.hear(going(*a, **k))
    def wait(self): [APP.processEvents() for _ in range(5)]

    def test_a_mat_without_the_board_shows_nothing(self):
        w = self.mat(); self.assertTrue(w.battery.marks); self.wait(); self.assertFalse([m for m in w.battery.marks if m.isVisible()]); self.assertFalse(w.battery.too_low_to_update())

    def test_the_mark_is_clear_of_the_times_and_the_key(self):
        for lang in ('en', 'ur', 'ar', 'ru'):
            for place in ('Bury', 'Islamabad'):
                with self.subTest(lang=lang, place=place):
                    w = self.mat(lang=lang, place=place); w.battery.hear(going(100)); self.wait(); m = [m for m in w.battery.marks if m.isVisible()]; self.assertEqual(1, len(m)); m = m[0]
                    self.assertFalse(m.geometry().intersects(m.label.geometry())); self.assertFalse(any(m.geometry().intersects(k.geometry()) for k in w.banner_powers if k.parentWidget() is m.banner)); m.grab()

    def test_twenty_and_ten_once_each_and_again_after_charging(self):
        w = self.mat(); self.low(w, 20); self.assertIn('20%', self.says(w)); w.notice.reject(); self.wait(); self.low(w, 19); self.assertIsNone(w.notice)
        self.low(w, 10); self.assertIn('10%', self.says(w)); w.notice.reject(); self.wait(); self.low(w, 9); self.assertIsNone(w.notice)
        w.battery.hear(charging(30)); self.low(w, 20); self.assertIsNotNone(w.notice); self.assertEqual([], self.did)

    def test_the_charger_takes_the_box_away(self):
        w = self.mat(); self.low(w, 5, cell=3400); self.assertTrue(w.battery.tick.isActive()); self.assertIn('60', self.says(w))
        w.battery.hear(charging(5)); self.wait(); self.assertIsNone(w.notice); self.assertFalse(w.battery.tick.isActive())

    def test_a_minute_and_then_off_and_the_board_only_after_the_pi_agrees(self):
        w = self.mat(); self.low(w, 5, cell=3400)
        for _ in range(59): w.battery.count()
        self.assertEqual([], self.did); self.assertIn(' 1 ', self.says(w)); w.battery.count(); self.assertEqual(['halt', 'cut'], self.did)

    def test_closing_the_box_does_not_stop_it_and_it_comes_back(self):
        w = self.mat(); self.low(w, 5, cell=3400); w.notice.reject(); self.wait()
        for _ in range(49): w.battery.count()
        self.assertIsNone(w.notice); w.battery.count(); self.assertIn('10', self.says(w)); [w.battery.count() for _ in range(10)]; self.assertEqual(['halt', 'cut'], self.did)

    def test_a_pi_that_will_not_halt_keeps_its_power_and_is_asked_once(self):
        w = self.mat(); self.agrees = False; self.low(w, 5, cell=3400); [w.battery.count() for _ in range(60)]; self.low(w, 4, cell=3380, n=9)
        self.assertEqual(['halt'], self.did); self.assertFalse(w.battery.tick.isActive())

    def test_a_prayer_is_let_finish_unless_the_battery_cannot_last_it(self):
        w = self.mat()
        with mock.patch.object(MainWindow, 'playing', True, create=True):
            self.low(w, 10); self.assertIsNone(w.notice); self.low(w, 5, cell=3400); self.assertIsNone(w.notice); self.assertFalse(w.battery.tick.isActive())
            self.low(w, 2, cell=3300); self.assertTrue(w.battery.tick.isActive())

    def test_after_the_prayer_it_speaks_up(self):
        w = self.mat()
        with mock.patch.object(MainWindow, 'playing', True, create=True): self.low(w, 9)
        self.low(w, 9); self.assertIsNotNone(w.notice)

    def test_an_update_going_in_is_never_cut_short(self):
        w = self.mat(); w.updating = True; self.low(w, 1, cell=3280, n=9); self.assertFalse(w.battery.tick.isActive()); self.assertEqual([], self.did); w.updating = False

    def test_no_update_is_offered_or_begun_on_a_low_battery(self):
        w = self.mat(); w.battery.hear(going(29)); self.assertFalse(w.free_to_be_asked()); w.battery.hear(charging(29)); self.assertFalse(w.battery.too_low_to_update())
        w.battery.hear(going(29))
        with mock.patch('salaah.update.check', side_effect=AssertionError('it looked')): w.check_for_update()
        self.assertIn('29%', self.says(w))

    def test_asleep_it_says_nothing_and_turns_off(self):
        w = self.mat(); w.asleep = True; self.low(w, 15); self.assertIsNone(w.notice); self.low(w, 5, cell=3400); self.assertEqual(['halt', 'cut'], self.did); w.asleep = False

    def test_twenty_waits_for_a_game_and_ten_does_not(self):
        w = self.mat(); shut_it = []; w.walks['x'] = SimpleNamespace(is_open=True, close=lambda: shut_it.append(1)); self.addCleanup(w.walks.pop, 'x', None)
        self.low(w, 18); self.assertIsNone(w.notice); self.assertEqual([], shut_it); self.low(w, 10); self.assertIsNotNone(w.notice); self.assertTrue(shut_it)

    def test_a_finger_on_it_says_how_long(self):
        w = self.mat(); w.battery.hear(going(64, cell=3800, minutes=130)); w.battery.tell(); self.assertIn('2 h 10 min', self.says(w)); w.notice.reject(); self.wait()
        w.battery.hear(going(64, cell=3800, minutes=0)); w.battery.tell(); self.assertNotIn(' h ', self.says(w))

    def test_a_charger_put_in_late_in_the_minute_stops_it_at_once(self):
        w = self.mat(); self.low(w, 5, cell=3400)
        for _ in range(55): w.battery.count()
        self.charger_in = True; w.battery.count(); self.wait()     # before the next ten-second reading
        self.assertIsNone(w.notice); self.assertFalse(w.battery.tick.isActive())
        for _ in range(10): w.battery.count()
        self.assertEqual([], self.did)

    def test_the_charger_is_looked_for_once_more_right_before_turning_off(self):
        w = self.mat(); self.charger_in = True; w.battery.now = going(5, cell=3400)
        w.battery.turn_off(); self.assertEqual([], self.did)

    def test_a_charger_put_in_while_the_pi_is_agreeing_keeps_the_boards_power_on(self):
        w = self.mat(); self.low(w, 5, cell=3400)
        def halt():
            self.charger_in = True; self.did.append('halt'); return True
        w.halt.now = halt
        for _ in range(60): w.battery.count()
        self.assertEqual(['halt'], self.did)

    def test_a_board_that_stops_answering_does_not_keep_the_mat_on(self):
        w = self.mat(); self.low(w, 5, cell=3400); w.battery.board.look = lambda: None
        for _ in range(60): w.battery.count()
        self.assertEqual(['halt', 'cut'], self.did)

    def test_twenty_waits_for_every_game_and_page(self):
        w = self.mat(); w.open_a_game('lightletters'); self.wait(); self.assertTrue(w.game_open)
        self.low(w, 18); self.assertIsNone(w.notice)
        w.stack.setCurrentWidget(w.home); self.wait(); self.low(w, 18); self.assertIn('18%', self.says(w))

    def test_ten_does_not_wait_for_a_game_on_a_page(self):
        w = self.mat(); w.open_a_game('lightletters'); self.wait(); self.low(w, 10); self.assertIn('10%', self.says(w))

    def test_the_words_are_in_every_language_with_the_same_blanks(self):
        import re
        packs = {p.parent.name: json.loads(p.read_text(encoding='utf-8'))['ui'] for p in (ASSETS/'content'/'packs').glob('*/pack.json') if p.parent.name != 'ar'}
        for lang, ui in packs.items():
            for k in ('title', 'left', 'time', 'charging', 'low', 'very_low', 'off'):
                self.assertEqual(set(re.findall(r'\{\w+\}', packs['en'][f'battery.{k}'])), set(re.findall(r'\{\w+\}', ui[f'battery.{k}'])), (lang, k))


if __name__ == '__main__':
    unittest.main()
