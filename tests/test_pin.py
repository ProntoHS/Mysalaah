"""Manage PIN, and a forgotten one.     python3 -m unittest tests.test_pin"""
import json, os, sys, tempfile, time, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_settings_tidied import APP, CONTENT, PACKS, settle, shut
from salaah.qt import QtCore, QtWidgets
from salaah.main import ASSETS
from salaah.settings import Settings
from salaah.ui import MainWindow
from salaah import challenge_ui as C, pin as P
DAY, NOON = P.DAY, time.mktime((2026, 12, 27, 12, 0, 0, 0, 0, -1))
SCORES = {'mosque_walk': {'game': {'best': {'walk-town': [[4, 0, 'ALI']]}}}}
KEYS = ['settings.pin'] + ['challenge.pin_'+k for k in 'change off off_sure off_what saved what forgot forgot_what clear tomorrow today stop kept was_reset is_off'.split()]

class Time:
    """A clock on the wall and one that only ever goes forward, both moved by hand."""
    def __init__(self, s, right=False): self.s, self.now, self.up, self.right = s, NOON, 100., right; self.start()
    def start(self): self.clock = P.Clock(self.s, lambda: self.now, lambda: self.up, lambda: self.right)
    def go(self, seconds, step=1800.):
        while seconds > 0: d = min(step, seconds); self.now += d; self.up += d; seconds -= d; self.clock.look()

class TheDay(unittest.TestCase):
    def counting(self, right=False): s = Settings(parent_pin=C.seal('1234'), online_play=True, online_find=True); t = Time(s, right); P.ask(s, t.now, right); return s, t
    def test_it_goes_a_day_later_and_online_play_with_it(self):
        s, t = self.counting(); t.go(DAY-60); self.assertTrue(s.parent_pin and s.online_play); t.go(60)
        self.assertEqual(('', False, False, 0.), (s.parent_pin, s.online_play, s.online_find, s.pin_clears_at)); self.assertEqual(t.now, s.pin_reset_at)
    def test_the_7_says_so_for_three_days_after_even_with_a_new_pin(self):
        s, t = self.counting(); t.go(DAY); s.parent_pin = C.seal('9999'); t.go(3*DAY-60); self.assertTrue(s.pin_reset_at); t.go(120); self.assertFalse(s.pin_reset_at); self.assertTrue(s.parent_pin)
    def test_asking_twice_does_not_start_again_or_hurry(self):
        s, t = self.counting(); due = s.pin_clears_at; t.go(3600); P.ask(s, t.now); self.assertEqual(due, s.pin_clears_at)
    def test_nothing_to_forget_without_a_pin(self): s = Settings(); P.ask(s, NOON); self.assertEqual(0., s.pin_clears_at)
    def test_a_clock_that_is_put_right_is_not_a_day_gone_by(self):
        """The mat was off the internet and days behind; then the time comes in and jumps."""
        for jump in (9*DAY, -9*DAY):
            s, t = self.counting(); t.go(3600); t.now += jump; t.clock.look(); self.assertTrue(s.parent_pin, jump); t.go(22.9*3600); self.assertTrue(s.parent_pin, jump); t.go(.2*3600); self.assertFalse(s.parent_pin, jump)
    def test_never_more_than_a_day_whatever_the_clock_did_while_it_was_off(self):
        s, t = self.counting(); u = Time(s); u.now = NOON-40*DAY; u.clock.look(); self.assertEqual(u.now+DAY, s.pin_clears_at); u.go(DAY); self.assertFalse(s.parent_pin)
    def test_time_with_the_mat_off_counts(self): s, t = self.counting(); t.now += DAY; t.up = 5.; t.start(); self.assertTrue(t.clock.look()); self.assertFalse(s.parent_pin)
    def test_a_mat_switched_off_every_night_still_clears_it_when_it_said(self):
        """It comes back on with the time it went off at, and a minute later the internet puts it right."""
        s, t = self.counting(right=True); due = s.pin_clears_at; t.go(8*3600); t.right = False; t.up = 5.; t.start(); t.go(90, 30); self.assertEqual(due, s.pin_clears_at)
        t.now += 14*3600; t.right = True; t.clock.look(); self.assertEqual(due, s.pin_clears_at); self.assertTrue(s.parent_pin); t.go(due-t.now-30, 30); self.assertTrue(s.parent_pin); t.go(60, 30); self.assertFalse(s.parent_pin)
    def test_off_for_a_week_and_it_goes_when_the_time_is_known_and_is_told_for_three_days(self):
        s, t = self.counting(right=True); t.right = False; t.up = 5.; t.start(); t.go(60, 30); self.assertTrue(s.parent_pin); t.now += 7*DAY; t.right = True; self.assertTrue(t.clock.look()); self.assertFalse(s.parent_pin); t.go(3*DAY-60); self.assertTrue(s.pin_reset_at)
    def test_begun_on_a_wrong_clock_and_put_right_before_the_app_is_up(self):
        s, t = self.counting(); t.now += 30*DAY; t.right = True; t.start(); t.clock.look(); self.assertTrue(s.parent_pin); self.assertEqual(t.now+DAY, s.pin_clears_at); t.start(); t.go(DAY); self.assertFalse(s.parent_pin)
    def test_a_clock_far_behind_then_right_does_not_clear_it_in_a_moment(self):
        s, t = self.counting(right=True); t.now -= 40*DAY; t.right = False; t.start(); t.clock.look(); self.assertFalse(s.pin_time_right); t.now += 40*DAY; t.right = True; t.clock.look(); self.assertTrue(s.parent_pin)
    def test_today_or_tomorrow(self):
        s, t = self.counting(); self.assertEqual(('challenge.pin_tomorrow', '12:00'), t.clock.when()); t.go(13*3600); self.assertEqual(('challenge.pin_today', '12:00'), t.clock.when()); t.go(DAY); self.assertIsNone(t.clock.when())
    def test_it_is_remembered_over_a_restart(self):
        s, t = self.counting()
        from dataclasses import asdict
        self.assertEqual(s.pin_clears_at, Settings(**json.loads(json.dumps(asdict(s)))).pin_clears_at)
    def test_the_card_still_works_and_stops_the_count(self):
        s, t = self.counting(); s.save = lambda *_: None
        with tempfile.TemporaryDirectory() as d: p = os.path.join(d, 'salaah-forget-pin.txt'); open(p, 'w').close(); self.assertTrue(C.forget_from_the_card(s, p))
        self.assertEqual(('', 0., 0.), (s.parent_pin, s.pin_clears_at, s.pin_reset_at))

class OnTheMat(unittest.TestCase):
    def mat(self, side=True, **s):
        w = MainWindow(CONTENT, PACKS, Settings(**{'theme': 'dark', 'place': 'Bury', **s}), scale=1., save_settings=False, aspect=None, side=side); w.resize(1920, 1080); w.show(); self.addCleanup(lambda: shut(w))
        if side: w.side.resize(600, 1024); w.side.show()
        w.open_settings(); settle(); return w
    def manage(self, w): w.pin_button.click(); settle(); return w.online_box
    def test_choosing_one(self):
        w = self.mat(); b = self.manage(w); self.assertEqual('new', b.page); self.assertEqual(w.t('challenge.pin_what'), b.said.text()); b.pin('1234'); b.pin('1235'); self.assertEqual(('new', ''), (b.page, w.settings.parent_pin)); b.pin('1234'); b.pin('1234')
        self.assertEqual('manage', b.page); self.assertTrue(C.opens('1234', w.settings.parent_pin)); self.assertFalse(w.settings.online_play)
    def test_changing_it(self):
        w = self.mat(parent_pin=C.seal('1234'), online_play=True); b = self.manage(w); b.chose(0); self.assertEqual('enter', b.page); b.pin('0000'); self.assertEqual('enter', b.page); b.pin('1234'); b.choices[0].click(); b.pin('5678'); self.assertTrue(C.opens('1234', w.settings.parent_pin)); b.pin('5678')
        self.assertTrue(C.opens('5678', w.settings.parent_pin)); self.assertTrue(w.settings.online_play); self.assertEqual(w.t('challenge.pin_saved'), b.said.text())
    def test_turning_it_off_asks_and_takes_online_play_with_it(self):
        w = self.mat(parent_pin=C.seal('1234'), online_play=True, online_find=True); b = self.manage(w); b.pin('1234'); b.choices[1].click(); self.assertEqual('off', b.page); b.done_button.click(); self.assertEqual('manage', b.page); self.assertTrue(w.settings.parent_pin and w.settings.online_play)
        b.choices[1].click(); b.choices[0].click(); self.assertEqual('gone', b.page); self.assertEqual(('', False, False), (w.settings.parent_pin, w.settings.online_play, w.settings.online_find)); b.done_button.click(); w.open_wifi(); settle(); self.assertIs(w.stack.currentWidget(), w.wifi_page)
    def test_manage_always_asks_even_a_moment_after_the_pin_was_given(self):
        w = self.mat(parent_pin=C.seal('1234')); w.open_wifi(); w.online_box.pin('1234'); w.open_settings(); self.assertEqual('enter', self.manage(w).page)
    def test_forgotten_from_every_box_that_asks(self):
        for opener in ('open_the_pin', 'open_online_play', 'open_wifi', 'open_place'):
            w = self.mat(parent_pin=C.seal('1234')); getattr(w, opener)(); settle(); b = w.online_box; self.assertTrue(b.forgot_button.isVisible(), opener); b.forgot_button.click(); self.assertEqual('forgot', b.page); self.assertFalse(b.pad.isVisible()); b.done_button.click(); self.assertEqual(('enter', 0.), (b.page, w.settings.pin_clears_at))
            b.forgot_button.click(); b.choices[0].click(); settle(); self.assertEqual('enter', b.page); self.assertTrue(w.settings.pin_clears_at and w.settings.parent_pin); self.assertFalse(b.forgot_button.isVisible()); self.assertIn(w.t('challenge.pin_stop'), b.said.text()); self.assertTrue(w.side.strip.isVisible())
    def test_the_right_pin_stops_it_wherever_it_is_given(self):
        for opener in ('open_the_pin', 'open_online_play', 'open_wifi'):
            w = self.mat(parent_pin=C.seal('1234'), online_play=True); w.forget_the_pin(); settle(); self.assertTrue(w.side.strip.isVisible()); getattr(w, opener)(); b = w.online_box; b.pin('1111'); self.assertTrue(w.settings.pin_clears_at); b.pin('1234'); settle(); self.assertEqual(0., w.settings.pin_clears_at); self.assertFalse(w.side.strip.isVisible()); self.assertTrue(w.settings.online_play)
    def test_when_the_day_is_up(self):
        w = self.mat(parent_pin=C.seal('1234'), online_play=True); w.forget_the_pin(); w.open_wifi(); b = w.online_box; w.settings.pin_clears_at = time.time()-1; w.look_at_the_pin(); settle()
        self.assertFalse(b.isVisible()); self.assertEqual(('', False), (w.settings.parent_pin, w.settings.online_play)); self.assertEqual((w.t('challenge.pin_was_reset'), ''), w.side.strip.lines); self.assertTrue(w.side.strip.isVisible())
        b = self.manage(w); b.pin('7777'); b.pin('7777'); settle(); self.assertTrue(w.side.strip.isVisible())          # a new PIN does not hide it
        w.settings.pin_reset_at = time.time()-P.TOLD_FOR-1; w.look_at_the_pin(); settle(); self.assertFalse(w.side.strip.isVisible())
    def test_the_strip_is_only_there_between_prayers(self):
        w = self.mat(parent_pin=C.seal('1234')); w.forget_the_pin(); s = w.side; settle(); self.assertTrue(s.strip.isVisible()); self.assertLess(s.strip.height(), s.height()*.12); s.show_prayer(); settle(); self.assertFalse(s.strip.isVisible()); s.show_idle(); settle(); self.assertTrue(s.strip.isVisible())
        s.show_game(QtWidgets.QWidget()); settle(); self.assertFalse(s.strip.isVisible()); s.show_idle(); settle(); self.assertTrue(s.strip.isVisible()); self.assertEqual((600, 1024), (s.width(), s.height()))
    def test_a_tap_on_the_strip_opens_the_box_once(self):
        w = self.mat(parent_pin=C.seal('1234')); w.forget_the_pin(); w.side.strip.tapped.emit(); settle(); b = w.online_box; self.assertTrue(b.isVisible() and b.manage); w.side.strip.tapped.emit(); self.assertIs(b, w.online_box)
    def test_nothing_is_said_on_a_mat_with_no_trouble(self): self.assertFalse(self.mat(parent_pin=C.seal('1234')).side.strip.isVisible())
    def test_a_mat_with_one_screen_is_not_offered_it(self):
        w = self.mat(side=False, parent_pin=C.seal('1234')); b = self.manage(w); self.assertEqual('enter', b.page); self.assertFalse(b.forgot_button.isVisible()); w.look_at_the_pin()
    def test_a_prayer_puts_the_box_away(self): w = self.mat(parent_pin=C.seal('1234')); b = self.manage(w); w.call_to_prayer('asr'); settle(); self.assertFalse(b.isVisible()); w.call_box.accept()
    def test_every_language(self):
        for lang in ('en', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh'):
            w = self.mat(lang=lang, parent_pin=C.seal('1234'), online_play=True, **SCORES); d = json.loads((ASSETS/'content'/'packs'/lang/'pack.json').read_text(encoding='utf-8')); words = json.dumps(d, ensure_ascii=False)
            for k in KEYS: self.assertIn(json.dumps(k), words, (lang, k)); self.assertEqual(k in ('challenge.pin_tomorrow', 'challenge.pin_today'), '{time}' in w.t(k), (lang, k))
            for a in w.findChildren(QtWidgets.QScrollArea):
                if a.isVisible(): self.assertEqual(0, a.verticalScrollBar().maximum(), lang)
            for x in (w.about_button, w.pin_button): self.assertGreaterEqual(x.width(), x.sizeHint().width(), lang)
            b = self.manage(w)
            def fits(): settle(); self.assertLessEqual(b.height(), w.height(), (lang, b.page)); self.assertGreaterEqual(b.said.height(), b.said.heightForWidth(b.said.width()) if b.said.text() else 0, (lang, b.page)); self.assertGreaterEqual(b.height(), b.sizeHint().height()); b.pad.isVisible() and self.assertGreaterEqual(b.pad.height(), b.pad.sizeHint().height(), (lang, b.page))
            fits(); b.forgot_button.click(); fits(); b.choices[0].click(); fits(); w.side.grab(); b.pin('1234'); fits(); b.choices[0].click(); fits(); b.pin('1111'); fits(); b.pin('1111'); fits(); b.choices[1].click(); fits(); b.choices[0].click(); fits(); b.accept()

if __name__ == '__main__': unittest.main()
