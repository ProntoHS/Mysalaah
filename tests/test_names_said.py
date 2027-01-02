"""The 99 names said aloud (salaah/topics.py: say_the_name), and their Story mode (salaah/story_names.py)."""
import array
import json
import shutil
import subprocess
import time
import unittest
from unittest import mock

import test_story as ts
from test_story import ASSETS, Player
from salaah import audio, saver, story_names, topics
from salaah.buttons import NEXT
from salaah.qt import QtGui
from salaah.ui import MainWindow

FOLDER = ASSETS / "content" / "topics" / "names"
LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh", "ar")


class Listened(Player):
    def __init__(self): super().__init__(); self.said = []
    def play(self, file, span, times=1): self.said.append((file.name, span.start)); return super().play(file, span, times)


class TheRecording(unittest.TestCase):
    def test_every_name_has_its_place_or_is_left_out_on_purpose(self):
        file, places, turns = topics.names_said(ASSETS); self.assertEqual(99, len(places)); self.assertGreater(file.stat().st_size, 1_000_000); last = 0.
        for n, where in enumerate(places, 1):
            if where is None: self.assertIn(str(n), (FOLDER / "README.txt").read_text(encoding="utf-8").split("NAMES THAT ARE NOT SAID")[1].split("said.json")[0]); continue
            a, b = where; self.assertGreaterEqual(a, last, n); self.assertTrue(1.2 < b - a < 3, n); last = b; self.assertTrue(a < turns[n - 1] < b, n)
        self.assertEqual(sorted(turns), turns)

    def heard(self):
        file, places, turns = topics.names_said(ASSETS); raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"], capture_output=True, check=True).stdout
        x = array.array("h", raw); loud = [max(map(abs, x[i:i + 80])) > 500 for i in range(0, len(x) - 79, 80)]; out = []      # every hundredth of a second
        for where, turn in zip(places, turns):
            if where is not None: k = [i for i in range(round(turn * 100) + 20, round(where[1] * 100) + 1) if loud[i]]; out.append((where, turn, k[0] / 100, (k[-1] + 1) / 100))
        return out

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_a_second_between_one_name_and_the_next_and_time_for_the_loudspeakers_to_wake(self):
        names = self.heard()
        for n, (now, then) in enumerate(zip(names, names[1:]), 1): self.assertAlmostEqual(1.03, then[2] - now[3], delta=.16, msg=n)
        for n, (where, turn, start, end) in enumerate(names, 1): self.assertGreater(start - where[0], .75, n); self.assertTrue(.3 < start - turn < .45, n); self.assertGreater(where[1] - end, .04, n)

    def test_a_mat_without_the_recording_is_as_it_was(self):
        with mock.patch.dict(topics._names_said, {FOLDER: None}): self.assertIsNone(topics.names_said(ASSETS))


class SaidAloud(ts.Told):
    def mat(self, **s):
        w, page, _ = super().mat("names", **s); w.recitation = Listened(); return w, page

    def test_the_tour_that_starts_by_itself_is_quiet(self):
        w, s = self.mat()
        for _ in range(99): s.tour_tick()
        self.assertEqual(99, s.viewing); self.assertEqual([], w.recitation.said)

    def test_a_tap_and_the_arrows_say_just_that_one(self):
        w, s = self.mat(); places = topics.names_said(ASSETS)[1]; s.chose_a_name(68); self.assertEqual([("said.mp3", places[67][0])], w.recitation.said)
        s.chose_a_name(68); s.turn(True); self.assertEqual([places[67][0]] * 2 + [places[68][0]], [at for _, at in w.recitation.said])

    def test_it_is_the_same_in_every_language_and_with_one_screen(self):
        for lang in ("en", "ur", "ar", "zh"): w, s = self.mat(lang=lang); s.chose_a_name(2); self.assertEqual(1, len(w.recitation.said), lang)
        w, s = self.mat(side=False); self.assertFalse(s.tour.isActive()); s.chose_a_name(2); self.assertEqual(1, len(w.recitation.said))

    def test_when_it_keeps_quiet(self):
        w, s = self.mat(recitation=False); s.chose_a_name(1); self.assertEqual([], w.recitation.said); self.assertEqual(1, s.viewing)
        w, s = self.mat(volume=0); s.chose_a_name(1); self.assertEqual([], w.recitation.said)
        w, s = self.mat(); w.radio_screen = mock.Mock(saying=True); s.chose_a_name(1); self.assertEqual([], w.recitation.said); w.radio_screen = None
        w, s = self.mat()
        with mock.patch.object(MainWindow, "calling", True): s.chose_a_name(1); self.assertEqual([], w.recitation.said)

    def test_the_page_going_away_by_any_route_cuts_the_name_off(self):
        w, s = self.mat(); s.chose_a_name(5); self.assertTrue(w.recitation.playing); s.hide(); self.wait(); self.assertFalse(w.recitation.playing)

    def test_leaving_cuts_the_name_off_and_nobody_elses_voice(self):
        for leave in (lambda w, s: w.go_home(), lambda w, s: s.leave_the_tile(), lambda w, s: w.put_it_all_down()):
            w, s = self.mat(); s.chose_a_name(5); self.assertTrue(w.recitation.playing); leave(w, s); self.wait(); self.assertFalse(w.recitation.playing)
        w, s = self.mat(); s.chose_a_name(5); s.name_until = time.monotonic() - 1; w.recitation.at = 9.; s.hush_the_name(); self.assertTrue(w.recitation.playing)


class ReadOut(SaidAloud):
    """Story mode. Its clock is moved by hand."""
    def begun(self, **s):
        w, page = self.mat(**s); page.story.press(); return w, page, page.story

    def go(self, st, t):
        st.began = time.monotonic() - t; st.tick()
        if st.wide is not None: st.wide.open, st.wide.going, st.wide.under = 1., 0, None; st.wide.leg = (st.wide.goal(),) * 2 + (0.,); st.wide.step(); st.wide.grab()

    def turn(self, n): return topics.names_said(ASSETS)[2][n - 1]

    def test_the_saying_and_then_the_names(self):
        w, s, st = self.begun(); self.assertIsInstance(st, story_names.NamesStory); self.assertTrue(st.telling); self.assertTrue(st.wide.isVisible()); self.assertEqual(st.wide.geometry(), w.rect()); self.assertFalse(s.tour.isActive()); self.assertTrue(s.titled)
        words = st.opening["words"]; places = topics.names_said(ASSETS)[1]; turns = topics.names_said(ASSETS)[2]
        self.go(st, 1.3); self.assertEqual([("opening-en.mp3", 0.)], w.recitation.said); self.assertEqual((0, 0), st.said)
        self.go(st, story_names.LEAD + words[4][4] + story_names.LATE + .01); self.assertEqual((5, 0), st.said); self.assertEqual(st.said, st.wide.red)
        self.go(st, st.first + .02); self.assertEqual(0, s.viewing); self.assertEqual("said.mp3", w.recitation.said[-1][0]); self.assertAlmostEqual(0., w.recitation.said[-1][1], delta=.1); self.assertEqual(places[-1][1], w.recitation.span.end)
        self.go(st, st.first + turns[0] + .1); self.assertEqual((19, 0), st.said); self.assertEqual(1, s.viewing); self.assertIs(s.card_side, w.side.stack.currentWidget())
        self.go(st, st.first + turns[0] + story_names.SOUNDS + .1); self.assertEqual((19, 1), st.said)
        for n in range(2, 100): self.go(st, st.first + turns[n - 1] + .05); self.assertEqual(n, s.viewing); self.assertEqual((19, n - 1), st.said); self.go(st, st.first + turns[n - 1] + story_names.SOUNDS + .05); self.assertEqual((19, n), st.said)
        self.assertEqual(2, len(w.recitation.said), "the names are played straight through"); self.assertEqual((19, 99), st.said); self.assertEqual(st.wide.picture.height() - w.height(), round(st.wide.y))
        st.began = time.monotonic() - st.first - turns[-1] - story_names.SOUNDS - story_names.STAY - .1; st.tick(); self.assertFalse(st.telling); st.wide.open = 0.; st.wide.step(); self.assertIsNone(st.wide); self.assertEqual(99, s.viewing); self.assertEqual(99, s.scroller.lit); self.assertEqual(0, st.resume)

    def test_what_is_said_is_red_and_the_rest_is_not(self):
        for look in ("colour", "white"):
            w, s, st = self.begun(theme=look); self.go(st, st.first + self.turn(2) + story_names.SOUNDS + .1); red = st.wide.colour(); k = st.wide.picture.width() / s.scroller.source.width(); image = st.wide.picture.toImage()
            def reds(box): x, y, a, b = (round(v * k) for v in box); return sum(1 for i in range(x, x + a, 2) for j in range(y, y + b, 2) if all(abs(p - q) < 14 for p, q in zip(image.pixelColor(i, j).getRgb()[:3], red.getRgb()[:3])))
            self.assertGreater(reds(st.opening["words"][0][:4]), 100); self.assertGreater(reds(s.scroller.tile_box(2)), 200); self.assertLess(reds(s.scroller.tile_box(3)), 20); self.assertLess(reds(s.scroller.tile_box(7)), 20)

    def test_another_language_begins_with_the_names(self):
        for lang in ("ur", "zh", "fr", "ar"):
            w, s, st = self.begun(lang=lang); self.assertIsNone(st.opening); self.assertTrue(all(st.names), lang); self.go(st, st.first + .02); self.assertEqual(["said.mp3"], [f for f, _ in w.recitation.said]); self.assertAlmostEqual(0., w.recitation.said[0][1], delta=.1)
        words = json.loads((FOLDER / "story.json").read_text(encoding="utf-8"))
        for part in ("start", "pause", "go_on"): self.assertEqual(set(LANGS), set(words[part]))

    def test_the_words_of_the_saying_are_on_the_picture_in_their_order(self):
        d = json.loads((FOLDER / "story.json").read_text(encoding="utf-8"))["opening"]["en"]; last = 0.; ink = QtGui.QImage(str(FOLDER / "ink.png")); self.assertEqual((2058, 5394), (ink.width(), ink.height())); self.assertEqual(19, len(d["words"]))
        for x, y, a, b, start, end in d["words"]: self.assertGreaterEqual(start, last); self.assertLess(start, end); last = end; self.assertGreater(sum(ink.pixelColor(i, j).red() > 200 for i in range(x, x + a, 3) for j in range(y, y + b, 3)), 20)
        self.assertLessEqual(last, d["to"])

    def test_the_ring_and_the_keys_hold_it_even_between_two_names(self):
        w, s, st = self.begun(); self.go(st, st.first + 3.); w.recitation.stop(); w.on_button(NEXT); self.assertTrue(st.held); self.assertTrue(w.recitation_is_held()); at = st.where(); time.sleep(.05); st.tick(); self.assertEqual(at, st.where()); self.assertEqual("Carry on", st.wide.key_says("pause")[0])
        w.on_button(NEXT); self.assertFalse(st.held); self.assertAlmostEqual(at, st.where(), 1)

    def test_closed_it_goes_back_to_the_page_and_on_from_there(self):
        w, s, st = self.begun(); self.go(st, st.first + self.turn(31) + .1); y = st.wide.y; st.close(); self.assertFalse(st.telling); self.assertFalse(w.recitation.playing); self.assertEqual(-1, st.wide.going); self.assertEqual(round(y + st.wide.band().top()), s.scroller.verticalScrollBar().value())
        st.wide.open = 0.; st.wide.step(); self.assertIsNone(st.wide); self.assertEqual(31, s.scroller.lit); self.assertEqual("Story mode", st.button.words); self.assertTrue(st.button.isVisible())
        st.press(); st.tick(); self.go(st, st.where() + story_names.LEAD); self.assertEqual(30, st.showing); at = w.recitation.said[-1][1]; self.go(st, st.where() + .5); self.assertEqual(31, st.showing); self.assertEqual((19, 30), st.said); self.assertAlmostEqual(topics.names_said(ASSETS)[1][30][0], at, delta=.15); self.assertEqual(at, w.recitation.said[-1][1])

    def test_everything_that_should_stop_it_does(self):
        for name, act in (("back", lambda w: w.topic_screen.pressed_back()), ("home", lambda w: w.go_home()), ("the call", lambda w: w.put_it_all_down()), ("sleep", lambda w: w.sleep())):
            with self.subTest(name): w, s, st = self.begun(); self.go(st, st.first + 1); act(w); self.wait(); self.assertFalse(st.telling); self.assertIsNone(st.wide); self.assertFalse(w.recitation.playing); self.assertFalse(st.timer.isActive())

    def test_it_is_told_in_silence_too_and_the_mat_stays_awake(self):
        w, s, st = self.begun(recitation=False, sleep_after=3); self.go(st, 5.); self.assertGreater(st.said[0], 2); self.go(st, st.first + self.turn(2) + .1); self.assertEqual(2, s.viewing); self.assertEqual([], w.recitation.said)
        with mock.patch.object(w, "warn_before_sleep") as warn: w.maybe_sleep(); warn.assert_not_called(); st.close(); w.maybe_sleep(); warn.assert_called_once()

    def test_one_screen_and_the_saver(self):
        w, s, st = self.begun(side=False); self.go(st, st.first + self.turn(1) + .1); self.assertEqual(1, st.showing); self.assertFalse(s.scroller.isHidden()); st.stop(); s.chose_a_name(4); self.assertFalse(st.button.isVisible()); s.leave_the_tile(); self.assertTrue(st.button.isVisible())
        with mock.patch.object(saver, "still", True): w, s, st = self.begun(); st.began = time.monotonic() - st.first - self.turn(50); st.tick(); st.wide.going = 0; st.wide.step(); self.assertEqual(st.wide.goal(), st.wide.y)

    def test_if_something_else_has_had_the_player_the_voice_is_back_with_the_next_name(self):
        w, s, st = self.begun(); self.go(st, st.first + self.turn(5) + .1); w.recitation.stop(); self.go(st, st.first + self.turn(5) + .5); n = len(w.recitation.said); self.go(st, st.first + self.turn(6) + .05); self.assertEqual(n + 1, len(w.recitation.said)); self.assertAlmostEqual(self.turn(6), w.recitation.said[-1][1], delta=.2)

    def test_the_other_topics_have_their_own_story(self):
        w, s, st = self.begun(); w.open_topic("fasting"); self.wait(); self.assertIsNot(st, s.story); self.assertFalse(st.telling); self.assertFalse(st.button.isVisible()); self.assertTrue(s.story.button.isVisible()); w.open_topic("names"); self.assertIs(st, s.story); self.assertFalse(s.told.button.isVisible()); self.assertTrue(st.button.isVisible())

    def test_the_page_put_up_again_under_it_does_not_stop_it(self):
        w, s, st = self.begun(); self.go(st, st.first + self.turn(13) + .1); s.show_page(); self.assertTrue(st.telling); self.assertFalse(s.tour.isActive()); self.go(st, st.first + self.turn(14) + .1); self.assertEqual(14, st.showing)


def load_tests(loader, _tests, _pattern):
    return unittest.TestSuite(case(n) for case in (TheRecording, SaidAloud, ReadOut) for n in loader.getTestCaseNames(case) if n in case.__dict__)


if __name__ == "__main__":
    unittest.main()
