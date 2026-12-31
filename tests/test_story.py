"""Story mode (3.59): a Knowledge topic told aloud. salaah/story.py"""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from salaah import audio, story, theme                                     # noqa: E402
from salaah.content import available_packs, load                         # noqa: E402
from salaah.main import ASSETS                                           # noqa: E402
from salaah.qt import QtWidgets                                          # noqa: E402
from salaah.settings import Settings                                     # noqa: E402
from salaah.ui import MainWindow                                         # noqa: E402
from test_settings_tidied import shut                                    # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
TOPICS = ASSETS / "content" / "topics"


class Player:
    """win.recitation, with a clock that is moved by hand."""
    available, volume = True, 80

    def __init__(self): self.at = self.span = None; self.held = False; self.asked = []
    def play(self, file, span, times=1): self.asked.append(span.start); self.at, self.held, self.span = span.start, False, span; return True
    def position(self): return self.at
    def stop(self): self.at, self.held = None, False
    def hold(self): self.held = self.playing; return self.held
    def carry_on(self): self.held = False; return True
    def set_volume(self, v): pass
    @property
    def playing(self): return self.at is not None
    busy = playing


class TheFiles(unittest.TestCase):
    def stories(self):
        return [(p.parents[1].name, p.stem, json.loads(p.read_text(encoding="utf-8"))) for p in TOPICS.glob("*/story/*.json")]

    def test_every_word_on_the_screen_has_its_moment_and_they_run_in_order(self):
        self.assertTrue(self.stories())
        for topic, lang, d in self.stories():
            items = json.loads((TOPICS / f"{topic}.json").read_text(encoding="utf-8"))["items"]; self.assertEqual(len(items), len(d["pages"])); end = 0
            for item, p in zip(items, d["pages"]):
                with self.subTest(topic=topic, head=item["head"][lang]):
                    self.assertEqual(len(item["head"][lang].split()), len(p["head"])); self.assertEqual(len(item["body"][lang].split()), len(p["body"]))
                    self.assertEqual(end, p["from"]); end = p["to"]; at = p["from"]
                    for a, b in p["head"] + p["body"]: self.assertLessEqual(at - .02, a); self.assertLess(a, b); at = b
                    self.assertLess(at, p["to"] - 1)
            self.assertGreater((TOPICS / topic / "story" / d["audio"]).stat().st_size, 100_000)

    def test_which_topics_have_one(self):
        self.assertEqual({("angels", "en"), ("fasting", "en")}, {(t, l) for t, l, _ in self.stories()}); self.assertIsNotNone(story.load(ASSETS, "angels", "en", 10))

    def test_a_story_for_other_pages_or_with_no_recording_is_not_offered(self):
        self.assertIsNotNone(story.load(ASSETS, "fasting", "en", 11)); self.assertIsNone(story.load(ASSETS, "fasting", "en", 10)); self.assertIsNone(story.load(ASSETS, "fasting", "ur", 11)); self.assertIsNone(story.load(ASSETS, "hajj", "en", 13))
        with mock.patch.object(Path, "is_file", return_value=False): self.assertIsNone(story.load(ASSETS, "fasting", "en", 11))

    def test_the_lettering_is_safe_and_whole(self):
        t = story.lit("a <b> & c", 2, "#123456"); self.assertIn("&lt;b&gt;</span>", t); self.assertIn("&amp; c", t); self.assertIn("#123456", story.lit("a b", 0, "#123456"))


class Told(unittest.TestCase):
    def setUp(self): self.addCleanup(theme.set_mode, theme.mode())

    def mat(self, topic="fasting", side=True, **s):
        w = MainWindow(load(ASSETS), available_packs(ASSETS), Settings(**{"theme": "colour", "place": "Bury", **s}), scale=1.0, save_settings=False, aspect=None, side=side)
        self.addCleanup(shut, w); w.recitation = Player(); w.resize(1920, 1200); w.show()
        if side: w.side.resize(600, 1024); w.side.show()
        w.open_topic(topic); self.wait(); return w, w.topic_screen, w.topic_screen.story

    def wait(self, n=6): [APP.processEvents() for _ in range(n)]
    def go(self, w, st, t): w.recitation.at = t + audio.LATE; st.tick(); self.wait(2)

    def test_it_tells_turns_lights_and_offers_itself_again(self):
        w, s, st = self.mat(); self.assertTrue(st.button.isVisible()); self.assertEqual("Story mode", st.button.words)
        st.press(); self.assertEqual([0], w.recitation.asked); self.assertEqual("Pause", st.button.words); self.assertTrue(w.saying_a_passage())
        p = st.data["pages"]; self.go(w, st, p[0]["body"][3][0] + .4); self.assertEqual((4, 4), st.shown); self.assertIn("Ramadan is the ninth</span>", s.companion.words.text())
        self.go(w, st, p[1]["from"] + .1); self.assertEqual(1, s.at); self.assertEqual((0, 0), st.shown); self.assertTrue(st.drift.melts); self.assertEqual([0], w.recitation.asked); s.film_panel.grab()
        self.go(w, st, p[10]["to"] - 1); self.assertEqual(10, s.at); w.recitation.at = None; st.tick(); self.assertFalse(st.telling); self.assertEqual("Story mode", st.button.words); self.assertFalse(w.saying_a_passage())
        st.press(); self.assertEqual(0, s.at); self.assertEqual([0, 0], w.recitation.asked)

    def test_the_arrows_carry_it_with_them_and_do_not_begin_it(self):
        w, s, st = self.mat(); s.turn(True); self.assertFalse(st.telling); st.press(); self.assertEqual([st.data["pages"][1]["from"]], w.recitation.asked)
        s.turn(True); self.assertTrue(st.telling); self.assertEqual(st.data["pages"][2]["from"], w.recitation.asked[-1]); s.turn(False); self.assertEqual(1, s.at); self.assertEqual(st.data["pages"][1]["from"], w.recitation.asked[-1])

    def test_the_button_and_the_ring_hold_it(self):
        w, s, st = self.mat(); st.press(); self.go(w, st, 5.); st.press(); self.assertTrue(w.recitation.held); self.assertEqual("Carry on", st.button.words); st.press(); self.assertFalse(w.recitation.held)
        self.assertIs(w.recitation, w.sound_to_hold()); w.recitation.hold(); st.tick(); self.assertEqual("Carry on", st.button.words); self.assertTrue(st.telling)

    def test_everything_that_should_stop_it_does(self):
        for name, act in (("back", lambda w: w.topic_screen.pressed_back()), ("home", lambda w: w.go_home()), ("the call", lambda w: w.put_it_all_down()), ("something else", lambda w: (w.recitation.stop(), w.topic_screen.story.tick()))):
            with self.subTest(name): w, s, st = self.mat(); st.press(); self.go(w, st, 5.); act(w); self.wait(); self.assertFalse(st.telling); self.assertFalse(w.recitation.playing); self.assertNotIn("color:", s.companion.words.text().split("</span>")[1])

    def test_a_paused_story_does_not_keep_the_mat_awake_with_the_sound_on_or_off(self):
        for sound in (True, False):
            with self.subTest(sound=sound):
                w, s, st = self.mat(recitation=sound, sleep_after=3); st.press(); self.go(w, st, 5.)
                with mock.patch.object(w, "warn_before_sleep") as warn:
                    w.maybe_sleep(); warn.assert_not_called()          # being told: stays awake
                    st.press(); self.assertTrue(st.held); w.maybe_sleep(); warn.assert_called_once()
                w.sleep(); self.wait(); self.assertFalse(st.telling)

    def test_with_the_sound_off_it_is_told_in_silence(self):
        w, s, st = self.mat(recitation=False); st.press(); self.assertTrue(st.silent and st.telling); self.assertEqual([], w.recitation.asked)
        st.began -= 20; st.tick(); self.assertEqual(1, s.at); st.press(); self.assertEqual("Carry on", st.button.words); at = st.where(); time.sleep(.05); self.assertEqual(at, st.where()); st.press(); self.assertFalse(st.held)

    def test_turning_the_sound_off_part_way_goes_on_in_silence_and_on_again_at_the_next_page(self):
        w, s, st = self.mat(); st.press(); self.go(w, st, 5.); w.set_volume(0); st.tick(); self.assertTrue(st.telling and st.silent); self.assertAlmostEqual(5., st.where(), delta=.7)
        w.set_volume(60); st.began -= 12; st.tick(); self.assertEqual(1, s.at); self.assertFalse(st.silent); self.assertAlmostEqual(st.data["pages"][1]["from"], w.recitation.asked[-1], delta=2)

    def test_the_picture_turns_when_the_voice_is_heard_and_a_later_page_does_not_open_on_the_one_before(self):
        w, s, st = self.mat(); s.turn(True); s.turn(True); st.press(); w.recitation.at += .1; st.tick(); self.assertEqual(2, s.at); self.assertEqual((0, 0), st.shown)
        w.recitation.at = st.data['pages'][2]['to'] + audio.LATE * .5; st.tick(); self.assertEqual(2, s.at); self.go(w, st, st.data['pages'][3]['from'] + .05); self.assertEqual(3, s.at)

    def test_only_where_there_is_a_recording(self):
        for topic, lang in (("fasting", "ur"), ("fasting", "ar"), ("hajj", "en"), ("names", "en"), ("pillars", "en")):
            with self.subTest(topic=topic, lang=lang): w, s, st = self.mat(topic, lang=lang); self.assertFalse(st.button.isVisible()); self.assertNotIn("<span", s.words.text())

    def test_a_topic_without_one_after_a_topic_with_one(self):
        w, s, st = self.mat(); w.open_topic("names"); self.wait(); self.assertFalse(st.button.isVisible()); w.open_topic("fasting"); self.wait(); self.assertTrue(st.button.isVisible())

    def test_the_button_stands_inside_the_picture_and_the_words_fit_the_small_screen(self):
        for look in ("colour", "dark", "light"):
            w, s, st = self.mat(theme=look)
            for at in range(11):
                with self.subTest(look=look, at=at):
                    s.at = at; s.show_page(); self.wait(); st.press(); self.wait(); l, t, k = s.film_panel.placement(); o = s.film_panel.mapTo(s, s.film_panel.rect().topLeft()); g = st.button.geometry()
                    self.assertGreater(g.left(), o.x() + l + 640 * k); self.assertLess(g.right(), o.x() + l + 1280 * k); self.assertLess(g.bottom(), o.y() + t + 580 * k)
                    c = s.companion; self.assertLessEqual(c.ref.geometry().bottom(), c.height()); self.assertGreaterEqual(c.words.height(), c.words.heightForWidth(c.words.width())); st.stop()

    def test_a_mat_with_one_screen_lights_the_words_beside_the_picture(self):
        w, s, st = self.mat(side=False); self.assertTrue(st.button.isVisible()); st.press(); self.go(w, st, 5.); self.assertIn("color:", s.words.text()); self.assertTrue(s.words.isVisible())

    def test_the_picture_never_shows_its_edge_and_comes_to_rest(self):
        from salaah.qt import QtCore
        f = QtCore.QRectF(0, 0, 1280, 580); d = story.Drift()
        for d.way in range(4):
            for d.share in (0., .5, 1.):
                for d.along in (0., .3, 1.): r = d.part_of(f); self.assertTrue(f.adjusted(-.01, -.01, .01, .01).contains(r)); self.assertAlmostEqual(1280 / 580, r.width() / r.height(), 3); self.assertTrue(d.share or r == f)
        w, s, st = self.mat(); st.press(); [st.tick() for _ in range(30)]; self.assertEqual(1., st.drift.share); st.stop(); [st.tick() for _ in range(30)]; self.assertIsNone(s.film_panel.drift); self.assertFalse(st.timer.isActive())


if __name__ == '__main__':
    unittest.main()
