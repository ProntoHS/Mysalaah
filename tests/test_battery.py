"""The battery: what the board says, when the mat speaks up, and when it turns itself off (3.57).
    xvfb-run -a python3 -m unittest tests.test_battery"""
import json, re, struct, sys, tempfile, time, unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from salaah import saver, theme
from salaah import battery, battery_page
from salaah.battery import AT_THE_FLOOR, FINE, IS_EMPTY, IS_LOW, IS_VERY_LOW, Judge, Reading, SharedButton, understand
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.power import SleepSwitch
from salaah.qt import QtCore, QtWidgets, Qt
from PyQt6 import QtTest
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
    def setUp(self):
        # A mat left on "auto" goes dark after sunset, and the look is shared by every test that follows.
        self.addCleanup(theme.set_mode, theme.mode())
        self.addCleanup(saver.keep_still, False)          # a low battery switches Saver on, for the whole program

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

    def test_the_bolt_is_there_on_the_mains_and_only_then_and_nothing_moves(self):
        w = self.mat(); weak = Reading(30, True, -420, 300, (3700,) * 4); where = []
        for r, bolt in ((going(45), False), (charging(45), True), (charging(100), True), (weak, True), (going(45), False)):
            w.battery.hear(r); self.wait(); m = next(m for m in w.battery.marks if m.isVisible()); where.append(m.geometry().getRect()); self.assertEqual(bolt, m.bolted)
            self.assertTrue(m.beside); i = m.grab().toImage(); k = i.width() / m.width(); x, y = round(m.width() * k * .15), i.height() // 2; far = i.pixelColor(1, 2)
            self.assertEqual(bolt, abs(i.pixelColor(x, y).lightness() - far.lightness()) > 40)
        self.assertEqual(1, len(set(where)))

    def test_where_a_long_town_leaves_no_room_the_bolt_goes_inside(self):
        w = self.mat(); w.battery.hear(charging(100)); self.wait(); m = next(m for m in w.battery.marks if m.isVisible())
        g = m.label.geometry(); m.label.setGeometry(g.x(), g.y(), m.x() + m.width() - w.px(m.WIDE) - 4 - g.x(), g.height()); m.place()
        self.assertFalse(m.beside); self.assertEqual(w.px(m.WIDE), m.width()); self.assertFalse(m.geometry().intersects(m.label.geometry())); m.grab()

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
        w = self.mat()
        with mock.patch.object(MainWindow, 'playing', True, create=True):
            w.battery.hear(going(64, cell=3800, minutes=130)); w.battery.tell(); self.assertIn('2 h 10 min', self.says(w)); w.notice.reject(); self.wait()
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


class ThePageInSettings(OnTheMat):
    """Settings, Battery (3.58). It inherits mat() and nothing else: see load_tests below."""
    R = Reading(45, False, -2090, 95, (3729, 3741, 3733, 3738), 14941, 2250, 0, 0)

    def english(self, key, **a): return K['en'].t(key, **a)

    def said(self, r): from salaah import battery_page as p; return {name: value for name, value, _ in p.lines(self.english, r, 'good')}

    def test_the_new_registers(self):
        r = understand(b'\xe2', struct.pack('<HhHHHH', 15888, 1450, 78, 3900, 65535, 48), struct.pack('<4H', 3990, 3982, 3921, 3995), struct.pack('<3H', 15040, 1950, 29300))
        self.assertEqual((15888, 3900, 48, 2, (15040, 1950, 29300)), (r.volts, r.held, r.to_full, r.stage, r.charger))

    def test_what_it_works_out(self):
        from salaah import battery_page as p
        self.assertEqual({'The mat is using': '31.2 W', 'Battery voltage': '14.94 V', 'Charger': 'Not plugged in', 'Power reaching the mat': 'Good'}, self.said(self.R))
        full = lambda *c, pc=80: p.matched(self.english, Reading(pc, False, -1, 0, c))[1]
        self.assertEqual(['green', 'amber', 'brick', 'green'], [full(3900, 3950, 3920, 3910), full(3900, 3960, 3920, 3910), full(3800, 3960, 3920, 3910), full(3300, 3500, 3400, 3400, pc=9)])
        self.assertIn('Cell 3', p.matched(self.english, Reading(80, False, -1, 0, (3900, 3900, 3700, 3900)))[0])
        for word, want in (('throttled=0x0', 'good'), ('throttled=0x50005', 'low'), ('throttled=0x50000', 'dipped'), ('', 'unknown')):
            self.assertEqual(want, p.supply(lambda *a, **k: SimpleNamespace(stdout=word)))

    def tap(self, w):
        m = next(m for m in w.battery.marks if m.isVisible()); QtTest.QTest.mouseClick(m, Qt.MouseButton.LeftButton); self.wait()

    def on_page(self, w):
        page = getattr(w, 'battery_page', None); return page is not None and w.stack.currentWidget() is page

    def test_a_finger_on_the_strip_opens_the_page_and_back_goes_home(self):
        w = self.mat(); w.battery.hear(self.R); self.wait(); self.tap(w)
        self.assertTrue(self.on_page(w)); self.assertIsNone(w.notice); w.battery_page.leave.click(); self.wait(); self.assertIs(w.welcome, w.stack.currentWidget())
        w.open_settings(); self.wait(); self.tap(w); self.assertTrue(self.on_page(w))

    def test_nobody_is_taken_from_a_prayer_a_game_or_a_story(self):
        w = self.mat(); w.battery.hear(self.R); self.wait()
        def boxed():
            here = w.stack.currentWidget(); self.tap(w); self.assertIs(here, w.stack.currentWidget()); self.assertIn('45%', self.says(w)); w.notice.reject(); self.wait()
        with mock.patch.object(MainWindow, 'playing', True, create=True): boxed()
        w.walks['x'] = SimpleNamespace(is_open=True, close=lambda: None); self.addCleanup(w.walks.pop, 'x', None); boxed(); w.walks.pop('x')
        with mock.patch.object(w, 'telling_a_story', return_value=True): boxed()

    def test_settings_has_no_battery_row(self):
        w = self.mat(); w.battery.hear(self.R); w.open_settings(); self.wait()
        self.assertFalse(hasattr(w, 'battery_button')); self.assertFalse([b for b in w.settings_screen.findChildren(QtWidgets.QPushButton) if b.text() == 'Battery'])

    def test_the_picture_of_it_stands_clear_of_the_key_beside_it(self):
        for lang in ('en', 'ur'):
            w = self.mat(lang=lang); w.battery.hear(self.R); self.wait(); m = next(m for m in w.battery.marks if m.isVisible()); row = m.banner.layout()
            keys = [row.itemAt(i).widget() for i in range(row.count()) if row.itemAt(i).widget() is not None and not row.itemAt(i).widget().isHidden()]
            keys = [k for k in keys[keys.index(m.label) + 1:]]; g = m.geometry()
            gap = min((k.x() - g.right() - 1) if k.x() > g.x() else (g.x() - k.geometry().right() - 1) for k in keys)
            self.assertGreaterEqual(gap, w.px(34), lang)

    def test_every_language_has_every_battery_word_of_its_own(self):
        packs = {f.parent.name: json.loads(f.read_text(encoding='utf-8'))['ui'] for f in (ASSETS / 'content' / 'packs').glob('*/pack.json')}
        wanted = {k: v for k, v in packs['en'].items() if k.startswith('battery.')}; self.assertGreater(len(wanted), 40); self.assertEqual(10, len(packs))
        for lang, ui in packs.items():
            for k, english in wanted.items():
                with self.subTest(lang=lang, key=k):
                    self.assertTrue(ui.get(k)); self.assertEqual(sorted(re.findall(r'{\w+}', english)), sorted(re.findall(r'{\w+}', ui[k])))
                    if lang != 'en' and len(re.sub(r'{\w+}|mAh|mV|[^A-Za-z]', '', english)) > 3 and k not in ('battery.page.hm', 'battery.page.normal'):
                        self.assertNotEqual(english, ui[k])

    def drawn(self, w, r, pi='good'):
        said, real = [], battery_page.Page.text
        def note(page, q, box, words, *a, **k): said.append((box, real(page, q, box, words, *a, **k)))
        with mock.patch('salaah.battery_page.supply', return_value=pi), mock.patch.object(battery_page.Page, 'text', note):
            w.battery.hear(r); w.battery.put_away(); w.open_battery(); self.wait(); said.clear(); w.battery_page.drawn.grab()
        return said

    def test_the_page_is_drawn_in_every_language_readably(self):
        odd = replace(going(45, cell=3700), cells=(3900, 3700, 3900, 3900))
        for lang in ('en', 'ar', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'ur', 'zh'):
            with self.subTest(lang=lang):
                w = self.mat(lang=lang)
                for r, pi in ((self.R, 'good'), (charging(100), 'dipped'), (odd, 'low'), (going(3, cell=3300), 'unknown'), (replace(charging(60), current=-900, status=0x20), 'good')):
                    said = self.drawn(w, r, pi); words = [x for _, x in said]
                    self.assertGreaterEqual(w.battery_page.drawn.lowest_text, 24); self.assertFalse([x for x in words if 'battery.' in x or '{' in x], words)
                    if lang != 'en': self.assertFalse([x for x in words if x.strip('\u2066\u2069') in ('Battery', 'The four cells', 'Battery voltage', 'Charger', 'Good')], words)
                    title = said[0][0]; wide = 1920 * w.battery_page.drawn.u
                    self.assertEqual(lang in ('ar', 'ur'), title.center().x() > wide / 2)
                w.battery.hear(None); w.battery.put_away(); w.open_battery(); self.wait(); w.battery_page.drawn.grab()
                self.assertLess(w.battery_page.drawn.lost_bottom, w.battery_page.drawn.height())

    def test_urdu_is_drawn_in_a_face_that_joins_its_letters_and_percentages_stay_whole(self):
        from salaah.ui import Fonts
        for lang, face in (('ur', True), ('ar', False), ('en', False)):
            w = self.mat(lang=lang); w.battery.hear(self.R); w.battery.hear(going(44, cell=3700)); said = [x for _, x in self.drawn(w, going(44, cell=3700))]
            self.assertEqual(face, w.battery_page.drawn.face() == Fonts.arabic('noto'), lang)
            whole = [x for x in said if '%' in x and lang != 'en']
            for x in whole: self.assertEqual(x.count('%'), x.count('%\u2069'), x)
            self.assertEqual(lang != 'en', bool(whole))

    def test_no_english_is_left_on_the_page_in_another_language(self):
        import json
        english = [v.split('{')[0] for k, v in json.loads(Path('assets/content/packs/en/pack.json').read_text(encoding='utf-8'))['ui'].items()
                   if k.startswith('battery.page.') and len(v.split('{')[0]) >= 7]
        self.assertIn('Running on the battery', english)
        for lang in ('ur', 'fr'):
            for lost in (False, True):
                w = self.mat(lang=lang); w.battery.hear(self.R); w.battery.hear(going(44))
                w.open_battery(); page = w.battery_page.drawn
                said = []
                if lost:
                    w.battery.lost = True
                    class Listening(battery_page.QtGui.QPainter):       # what really reaches the glass
                        def drawText(self, *a):
                            said.append(a[-1]); super().drawText(*a)
                    with patch.object(battery_page.QtGui, 'QPainter', Listening):
                        page.grab()
                    self.assertEqual(3, len(said), lang)
                else:
                    said = [x for _, x in self.drawn(w, going(44))]
                self.assertTrue(said, (lang, lost))
                for word in said:
                    for e in english:
                        self.assertFalse(word.startswith(e), (lang, lost, word))

    def test_a_figure_keeps_its_unit_after_it_in_arabic_and_urdu(self):
        for lang in ('ar', 'ur'):
            w = self.mat(lang=lang); w.battery.hear(self.R); r = replace(going(45, cell=3700), cells=(3900, 3700, 3900, 3900)); w.battery.hear(r)
            said = [x for _, x in self.drawn(w, r)]
            with_unit = [x for x in said if 'mV' in x]
            self.assertTrue(with_unit, lang)
            for x in with_unit: self.assertIn('\u2066200 mV\u2069', x, lang)

    def test_the_back_key_under_the_page_is_in_the_mats_language(self):
        import json
        for f in sorted(Path('assets/content/packs').glob('*/pack.json')):
            word = json.loads(f.read_text(encoding='utf-8'))['ui'].get('corner.back')
            self.assertTrue(word, f.parent.name)
            if f.parent.name != 'en': self.assertNotEqual('Back', word, f.parent.name)

    def test_the_page_opens_draws_and_goes_back(self):
        w = self.mat()
        with mock.patch('salaah.battery_page.supply', return_value='good'):
            for r in (self.R, charging(100), going(3, cell=3300)):
                w.battery.hear(r); w.open_battery(); self.wait(); w.battery_page.grab(); self.assertGreaterEqual(w.battery_page.drawn.lowest_text, 24)
                w.battery.put_away()
            w.battery_page.leave.click(); self.wait()
        self.assertIs(w.welcome, w.stack.currentWidget())

    def test_at_start_up_a_board_that_is_not_answering_still_gets_the_shared_button(self):
        from salaah import main as start
        class Stop(Exception): pass
        switch, asked, board = mock.Mock(side_effect=Stop), mock.Mock(return_value=SimpleNamespace()), mock.Mock(return_value='shared')
        with mock.patch.object(start.QtWidgets, 'QApplication', lambda *a: APP), mock.patch.object(start, 'MainWindow', return_value=mock.Mock(settings=Settings(battery_board=True))), \
                mock.patch.object(start.Settings, 'load', Settings), mock.patch.object(start, 'remember'), \
                mock.patch('salaah.network.join_from_the_card', return_value=''), mock.patch('salaah.challenge_ui.forget_from_the_card', return_value=''), \
                mock.patch.object(start.battery, 'find', return_value=None), mock.patch.object(start.battery, 'still_there', asked), \
                mock.patch.object(start.battery, 'buttons_beside', board), mock.patch.object(start, 'SleepSwitch', switch), mock.patch('sys.stderr'):
            self.assertRaises(Stop, start.main, ['--windowed', '--no-buttons'])
        self.assertIs(True, asked.call_args.args[0]); self.assertEqual('shared', switch.call_args.kwargs['button'])

    def test_what_is_shown_when_it_cannot_be_read(self):
        for look in ('colour', 'dark'):
            w = self.mat(theme=look); w.battery.hear(None); self.wait(); self.assertFalse([m for m in w.battery.marks if m.isVisible()])     # never had one: nothing to say
            w.battery.hear(charging(45)); self.assertTrue(w.settings.battery_board); w.battery.hear(None); self.wait(); m = next(m for m in w.battery.marks if m.isVisible()); self.assertFalse(m.bolted); m.grab()
            w.battery.tell(); self.wait(); self.assertTrue(w.battery_page.drawn.isVisible()); w.battery_page.grab()
            w.battery.hear(self.R); self.wait(); self.assertFalse(w.battery.lost)
        w = self.mat(battery_board=True); w.battery.hear(None); self.wait(); self.assertTrue([m for m in w.battery.marks if m.isVisible()]); w.open_battery(); self.wait(); w.battery_page.grab()


def load_tests(loader, _tests, _pattern):
    """The page's tests borrow the mat from OnTheMat, and must not run all of its tests a second time."""
    all_of_it = unittest.TestSuite()
    for case in (WhatTheBoardSays, TheJudge, TheButtonOnTheSamePin, OnTheMat, ThePageInSettings):
        names = [n for n in loader.getTestCaseNames(case) if case is not ThePageInSettings or n in ThePageInSettings.__dict__]
        all_of_it.addTests(case(n) for n in names)
    return all_of_it


if __name__ == '__main__':
    unittest.main()
