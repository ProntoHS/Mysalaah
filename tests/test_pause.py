"""Pausing a surah, and going back to one that was left (3.48).     python3 -m unittest tests.test_pause"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_settings_tidied import APP, CONTENT, PACKS, settle, shut
from salaah.main import ASSETS
from salaah.quran_room.places import Places, Repeat
from salaah.recite import Store
from salaah.settings import Settings
from salaah.ui import MainWindow
from salaah import buttons as B
LATE = .5

class Player:
    """What audio.Recitation is to the reader: played says which file, and from how many seconds in."""
    available = True
    def __init__(self): self.on = self.held = False; self.at = 0.; self.played = []; self.can_hold = True
    @property
    def playing(self): return self.on
    @property
    def busy(self): return self.on
    def play(self, path, span, times=1): self.on, self.held, self.at = True, False, span.start; self.played.append((Path(path).stem, round(span.start, 2))); return True
    def hold(self): self.held = self.on and self.can_hold; return self.held
    def carry_on(self): was, self.held = self.held, False; return was
    def stop(self): self.on = self.held = False
    def position(self): return self.at if self.on else None
    def set_volume(self, v): pass

class Reading(unittest.TestCase):
    def mat(self, **s):
        w = MainWindow(CONTENT, PACKS, Settings(**{'theme': 'colour', 'place': 'Bury', 'lang': 'en', **s}), scale=1., save_settings=False, aspect=None, side=True); w.resize(1920, 1080); w.show(); w.side.resize(600, 1024); w.side.show(); self.addCleanup(lambda: shut(w))
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); w.verses = Store(room=Path(d.name)); w.verses.want = lambda *_: None; w.verses.have = lambda s, v: True; w.recitation = Player(); settle(); return w
    def word(self, w, surah, verse, n): return w.word_times.words(surah, verse)[n]
    def say_to(self, w, n):
        """The voice comes to word n of the verse it is on."""
        r = w.reader; v = r.spread.verses[r.at_verse].number; a = self.word(w, r.number, v, n); w.recitation.at = (a[2]+a[3])/2000+LATE; r.tick(); settle(); return a
    def lit(self, w): p = w.reader.spread; return p.parallel.highlight or p.left.highlight or p.right.highlight
    def begin(self, w, surah, verse=1): w.open_surah(surah, verse); settle(); w.reader.recite_button.click(); settle(); return w.reader

class ThePauseButton(Reading):
    def test_it_holds_the_voice_and_lets_it_go_from_the_same_place(self):
        w = self.mat(); r = self.begin(w, 36); self.say_to(w, 0); at, lit, played = w.recitation.at, self.lit(w), list(w.recitation.played)
        r.recite_button.click(); settle(); self.assertTrue(w.recitation.held and r.reciting and w.recitation.on); self.assertFalse(r.reciting_now); self.assertEqual(lit, self.lit(w))
        for _ in range(20): r.tick()
        r.recite_button.click(); settle(); self.assertFalse(w.recitation.held); self.assertTrue(r.reciting_now); self.assertEqual((at, played), (w.recitation.at, w.recitation.played))
    def test_the_ring_does_the_same_and_the_mark_on_the_button_follows_it(self):
        w = self.mat(); r = self.begin(w, 36); self.say_to(w, 0); w.on_button(B.NEXT); self.assertTrue(w.recitation.held); self.assertFalse(r.reciting_now); r.recite_button.click(); self.assertFalse(w.recitation.held); self.assertTrue(r.reciting_now); w.on_button(B.NEXT); self.assertFalse(r.reciting_now); self.assertEqual(1, len(w.recitation.played))
    def test_the_pages_can_be_looked_at_while_it_is_paused(self):
        w = self.mat(); r = self.begin(w, 36, 2); self.say_to(w, 1); lit = self.lit(w); r.recite_button.click(); r.turn(True); settle(); r.tick(); self.assertEqual(1, r.spread.at); self.assertIsNone(self.lit(w)); r.turn(False); settle(); self.assertEqual(lit, self.lit(w)); r.recite_button.click(); self.assertEqual(1, len(w.recitation.played)); self.assertFalse(w.recitation.held)
    def test_another_page_turned_to_is_the_page_that_is_said(self):
        w = self.mat(); r = self.begin(w, 36); self.say_to(w, 0); r.recite_button.click(); r.turn(True); first = r.spread.pages[1][0]; r.recite_button.click(); settle(); self.assertEqual((f'036{r.spread.verses[first].number:03d}', 0.), w.recitation.played[-1]); self.assertEqual(1, r.spread.at)
    def test_a_player_that_cannot_be_held_goes_on_from_the_word(self):
        w = self.mat(); w.recitation.can_hold = False; r = self.begin(w, 36, 2); a = self.say_to(w, 1); r.recite_button.click(); self.assertFalse(r.reciting or w.recitation.on); r.recite_button.click(); self.assertEqual(('036002', round(a[2]/1000, 2)), w.recitation.played[-1])
    def test_in_the_gap_of_listen_and_repeat(self):
        w = self.mat(); w.open_surah(112); settle(); r = w.reader; r.listen(Repeat(1, 2, each=2, wait=True)); w.recitation.on = False; r.tick(); self.assertGreater(r.resting, 0); left = r.resting; r.recite_button.click(); [r.tick() for _ in range(50)]; self.assertEqual(left, r.resting); self.assertFalse(r.reciting_now); r.recite_button.click(); r.tick(); self.assertLess(r.resting, left); self.assertIsNotNone(r.repeat)
    def test_paused_the_mat_may_sleep_and_playing_it_may_not(self): w = self.mat(); r = self.begin(w, 36); self.assertFalse(w.recitation_is_held()); r.recite_button.click(); self.assertTrue(w.recitation_is_held())

class ComingBack(Reading):
    def test_it_goes_on_from_the_word_it_was_left_at(self):
        for leave in ('go_home', 'open_corner_list', 'open_settings'):
            with self.subTest(leave):
                w = self.mat(); r = self.begin(w, 36, 12); a = self.say_to(w, 3); getattr(w, leave)(); settle(); self.assertFalse(r.reciting); self.assertEqual((12, round(a[2]/1000, 2)), w.rooms.places.stops[36])
                w.rooms.open_from_the_list(36); settle(); self.assertEqual(r.spread.page_of(11), r.spread.at); self.assertIsNotNone(self.lit(w)); r.recite_button.click(); self.assertEqual(('036012', round(a[2]/1000, 2)), w.recitation.played[-1]); self.say_to(w, 4)
                w.recitation.on = False; r.tick(); self.assertEqual(('036013', 0.), w.recitation.played[-1])
    def test_nothing_keeps_it_from_stopping_for_the_call(self):
        w = self.mat(); r = self.begin(w, 36, 5); self.say_to(w, 1)
        with mock.patch.object(w.rooms, 'stopped_at', side_effect=OSError('the card is full')): w.call_to_prayer('asr'); settle()
        self.assertFalse(r.reciting or w.recitation.on); w.end_the_call()
    def test_every_surah_keeps_its_own(self):
        w = self.mat()
        for s, v in ((36, 20), (67, 9), (18, 50)): self.begin(w, s, v); self.say_to(w, 2); w.go_home(); settle()
        self.assertEqual({36: 20, 67: 9, 18: 50}, {s: v for s, (v, _t) in w.rooms.places.stops.items()}); self.assertEqual((18, 50), w.rooms.places.place)
        w.rooms.open_from_the_list(67); settle(); w.reader.recite_button.click(); self.assertEqual('067009', w.recitation.played[-1][0])
    def test_paused_and_then_left(self): w = self.mat(); r = self.begin(w, 36, 5); a = self.say_to(w, 1); r.recite_button.click(); w.go_home(); settle(); self.assertEqual((5, round(a[2]/1000, 2)), w.rooms.places.stops[36])
    def test_left_after_the_last_word_it_begins_the_next_verse(self): w = self.mat(); self.begin(w, 36, 5); w.recitation.at = self.word(w, 36, 5, -1)[3]/1000+LATE+.2; w.go_home(); self.assertEqual((6, 0.), w.rooms.places.stops[36])
    def test_said_to_the_end_it_begins_again(self):
        w = self.mat(); r = self.begin(w, 112)
        for _ in range(4): w.recitation.on = False; r.tick()
        self.assertFalse(r.reciting); self.assertNotIn(112, w.rooms.places.stops); [w.rooms.look_at() for _ in range(3)]; self.assertNotIn(112, w.rooms.places.stops); w.go_home(); w.rooms.open_from_the_list(112); settle(); r.recite_button.click(); self.assertEqual(('112001', 0.), w.recitation.played[-1])
    def test_one_left_part_way_and_later_heard_to_the_end_has_no_place_left(self):
        w = self.mat(); r = self.begin(w, 112, 2); self.say_to(w, 1); w.go_home(); settle(); self.assertIn(112, w.rooms.places.stops)
        w.rooms.open_from_the_list(112); settle(); r.recite_button.click()
        for _ in range(4): w.recitation.on = False; r.tick()
        self.assertFalse(r.reciting); self.assertNotIn(112, w.rooms.places.stops)
    def test_a_ribbon_goes_to_its_verse(self): w = self.mat(); self.begin(w, 36, 40); self.say_to(w, 1); w.go_home(); w.rooms.open_from_the_panel(36, 3); settle(); w.reader.recite_button.click(); self.assertEqual(('036003', 0.), w.recitation.played[-1])
    def test_it_is_kept_when_the_mat_is_switched_off(self):
        w = self.mat(); self.begin(w, 36, 12); a = self.say_to(w, 3); w.go_home(); again = self.mat(quran_places=json.loads(json.dumps(w.settings.quran_places))); again.rooms.open_from_the_list(36); settle(); again.reader.recite_button.click(); self.assertEqual(('036012', round(a[2]/1000, 2)), again.recitation.played[-1])
    def test_reading_without_the_voice_is_remembered_too(self):
        w = self.mat(); w.open_surah(36); settle(); r = w.reader; r.turn(True); r.turn(True); settle(); v = r.spread.verses[r.spread.pages[2][0]].number; w.go_home(); w.rooms.open_from_the_list(36); settle(); self.assertEqual(2, r.spread.at); self.assertEqual(v, w.rooms.places.stops[36][0]); self.assertIsNone(self.lit(w))
    def test_saying_some_verses_over_and_over_does_not_leave_it_part_way_through_a_word(self): w = self.mat(); w.open_surah(112); settle(); w.reader.listen(Repeat(2, 3, each=3)); self.say_to(w, 0); w.go_home(); self.assertEqual(0., w.rooms.places.stops.get(112, (0, 0.))[1])
    def test_larger_letters_keep_the_word_lit(self): w = self.mat(); r = self.begin(w, 36, 12); self.say_to(w, 3); r.recite_button.click(); r.resize_text(2); settle(); self.assertIsNotNone(self.lit(w)); self.assertEqual(r.spread.page_of(11), r.spread.at)
    def test_start_again(self):
        w = self.mat(); r = self.begin(w, 36, 40); self.say_to(w, 2); w.rooms.panel.again.emit(); settle(); self.assertFalse(r.reciting); self.assertEqual(0, r.spread.at); self.assertIsNone(self.lit(w)); self.assertNotIn(36, w.rooms.places.stops); r.recite_button.click(); self.assertEqual(('036001', 0.), w.recitation.played[-1])

class ThePlaces(unittest.TestCase):
    def test_kept_and_read_back_and_rubbish_is_not(self):
        p = Places(); p.heard_to(36, 12, 3.456); p.at(67, 9); q = Places(json.loads(json.dumps(p.dump()))); self.assertEqual({36: (12, 3.46), 67: (9, 0.)}, q.stops); self.assertEqual({}, Places(dict(stops={'36': [900, 1], 'x': [1, 1], '2': 'a', '3': [1, -4], '4': [1], '5': [True, 1], '6': [1, None]})).stops); self.assertEqual({}, Places(dict(place=[36, 2])).stops)
    def test_where_a_surah_opens(self): p = Places(); p.heard_to(2, 200, 0); self.assertEqual((200, 1, 200, 253), (p.back_to(2), p.back_to(3), p.back_to(2, 142, 252), p.back_to(2, 253, 286)))
    def test_a_glance_into_a_surah_does_not_move_where_it_was_left(self): p = Places(); p.heard_to(36, 40, 2.); p.heard_to(67, 9, 1.); p.look(36, 40, 0.); p.closed(); self.assertEqual(((67, 9), (40, 2.)), (p.place, p.stops[36])); p.look(36, 40, 0.); p.look(36, 40, 30.); self.assertEqual(((36, 40), (40, 2.)), (p.place, p.stops[36]))
    def test_the_words(self):
        for l in ('en', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh'): self.assertTrue(json.loads((ASSETS/'quran-room'/'strings'/f'{l}.json').read_text(encoding='utf-8'))['again'])

if __name__ == '__main__': unittest.main()
