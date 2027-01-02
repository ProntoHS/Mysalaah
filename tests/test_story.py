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
from salaah.render import Banner, Fonts                                   # noqa: E402
from salaah.story import key_size, lettering                              # noqa: E402
from salaah.main import ASSETS                                           # noqa: E402
from salaah.qt import Qt, QtCore, QtGui, QtWidgets                                   # noqa: E402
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
        self.assertEqual({("angels", "en"), ("eidfitr", "en"), ("fasting", "en"), ("friday", "en"), ("hajj", "en"), ("iman", "en"), ("pillars", "en"), ("umrah", "en")}, {(t, l) for t, l, _ in self.stories()}); self.assertIsNotNone(story.load(ASSETS, "angels", "en", 10))

    def test_a_story_for_other_pages_or_with_no_recording_is_not_offered(self):
        self.assertIsNotNone(story.load(ASSETS, "fasting", "en", 11)); self.assertIsNone(story.load(ASSETS, "fasting", "en", 10)); self.assertIsNone(story.load(ASSETS, "fasting", "ur", 11)); self.assertIsNone(story.load(ASSETS, "seerah", "en", 13))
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
    def go(self, w, st, t): w.recitation.at = t + story.LATE; st.tick(); self.wait(2)

    def test_it_tells_turns_lights_and_offers_itself_again(self):
        w, s, st = self.mat(); self.assertTrue(st.button.isVisible()); self.assertEqual("Story mode", st.button.words)
        st.press(); self.assertEqual([0], w.recitation.asked); self.assertEqual("Pause", st.button.words); self.assertTrue(w.saying_a_passage())
        p = st.data["pages"]; self.go(w, st, p[0]["body"][3][0] + .4); self.assertEqual((4, 4), st.shown); self.assertIn("Ramadan is the ninth</span>", s.companion.words.text())
        self.go(w, st, p[1]["from"] + .1); self.assertEqual(1, s.at); self.assertEqual((0, 0), st.shown); self.assertTrue(st.drift.melts); self.assertEqual([0], w.recitation.asked); s.film_panel.grab()
        self.go(w, st, p[10]["to"] - story.LATE - .5); self.assertEqual(10, s.at); w.recitation.at = None; st.tick(); self.assertFalse(st.telling); self.assertEqual("Story mode", st.button.words); self.assertFalse(w.saying_a_passage())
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
        w.set_volume(60); st.began -= 13; st.tick(); self.assertEqual(1, s.at); self.assertFalse(st.silent); self.assertAlmostEqual(st.data["pages"][1]["from"], w.recitation.asked[-1], delta=2)

    def test_the_picture_turns_when_the_voice_is_heard_and_a_later_page_does_not_open_on_the_one_before(self):
        w, s, st = self.mat(); s.turn(True); s.turn(True); st.press(); w.recitation.at += .1; st.tick(); self.assertEqual(2, s.at); self.assertEqual((0, 0), st.shown)
        w.recitation.at = st.data['pages'][2]['to'] + story.LATE * .5; st.tick(); self.assertEqual(2, s.at); self.go(w, st, st.data['pages'][3]['from'] + .05); self.assertEqual(3, s.at)

    def test_only_where_there_is_a_recording(self):
        for topic, lang in (("fasting", "ur"), ("fasting", "ar"), ("seerah", "en"), ("pillars", "fr"), ("hajj", "ur"), ("umrah", "fr"), ("friday", "ur")):
            with self.subTest(topic=topic, lang=lang): w, s, st = self.mat(topic, lang=lang); self.assertFalse(st.button.isVisible()); self.assertNotIn("<span", s.words.text())

    def test_a_topic_without_one_after_a_topic_with_one(self):
        w, s, st = self.mat(); w.open_topic("seerah"); self.wait(); self.assertFalse(st.button.isVisible()); w.open_topic("fasting"); self.wait(); self.assertTrue(st.button.isVisible())

    def test_the_button_stands_inside_the_picture_and_the_words_fit_the_small_screen(self):
        for look in ("colour", "dark", "light"):
            w, s, st = self.mat(theme=look)
            for at in range(11):
                with self.subTest(look=look, at=at):
                    s.at = at; s.show_page(); self.wait(); st.press(); self.wait(); l, t, k = s.film_panel.placement(); o = s.film_panel.mapTo(s, s.film_panel.rect().topLeft()); g = st.button.geometry()
                    self.assertGreater(g.left(), o.x() + l + 640 * k); self.assertLess(g.right(), o.x() + l + 1280 * k); self.assertLess(g.bottom(), o.y() + t + 580 * k)
                    c = s.companion; self.assertLessEqual(c.ref.geometry().bottom(), c.height()); self.assertGreaterEqual(c.words.height(), c.words.heightForWidth(c.words.width())); st.stop()

    def test_a_topic_that_opens_on_a_picture_to_be_touched(self):
        for side in (True, False):
            with self.subTest(side=side), mock.patch.object(story.Wide, "direct", False):
                w, s, st = self.mat("iman", side=side); self.assertTrue(st.menu and st.button.isVisible()); l, t, k = s.film_panel.placement(); o = s.film_panel.mapTo(s, s.film_panel.rect().topLeft()); g = st.button.geometry()
                for x, y, a, b in s.film_panel.taps: self.assertFalse(g.intersects(QtCore.QRect(round(o.x() + l + x * k), round(o.y() + t + y * k), round(a * k), round(b * k))), "the button lies on a name")
                self.go(w, st, 1.) if st.telling else st.press(); self.go(w, st, 1.); [st.tick() for _ in range(30)]; self.assertEqual(0., st.drift.share); self.assertEqual(0, s.film_panel.film.currentFrameNumber())
                self.go(w, st, st.data["pages"][1]["from"] + .1); self.assertEqual(1, s.at); self.assertFalse(st.menu); self.assertTrue(s.film_panel.running()); st.stop()

    def test_a_name_touched_while_it_is_told_goes_on_from_there(self):
        w, s, st = self.mat("iman", side=False); st.press(); self.go(w, st, 5.); s.chose_a_page(3); self.assertTrue(st.telling); self.assertEqual(st.data["pages"][3]["from"], w.recitation.asked[-1])

    def test_each_scroll_glows_as_it_is_named(self):
        from salaah.qt import QtGui
        w, s, st = self.mat("iman"); st.press(); p = st.data["pages"][0]; items = json.loads((TOPICS / "iman.json").read_text(encoding="utf-8"))["items"]; words = items[0]["body"]["en"].split(); film = s.film_panel.film
        def warm(i):
            x, y, a, b = s.film_panel.taps[i]; im = film.currentImage(); edge = [QtGui.QColor(im.pixel(round(x + a * q / 40), y + d)) for q in range(6, 36, 3) for d in (0, 3, 6, 9)]; return sum(c.red() - c.blue() for c in edge) / len(edge)
        self.go(w, st, 1.); quiet = [warm(i) for i in range(6)]
        for i, name in enumerate(("Allah,", "angels,", "books,", "messengers,", "Last", "divine")):
            for t in (-.3, -.1, .1, .25): self.go(w, st, p["body"][words.index(name)][0] + t); [st.tick() for _ in range(3)]
            glow = [warm(j) - quiet[j] for j in range(6)]; self.assertEqual(i, glow.index(max(glow)), (name, glow)); self.assertGreater(max(glow), 12, (name, glow))
        self.go(w, st, p["to"] - .3); self.assertEqual(71, film.currentFrameNumber()); st.stop(); self.assertTrue(s.film_panel.running())

    def test_each_pillar_glows_as_it_is_named_for_a_boy_and_for_a_girl(self):
        """Hajj before fasting, as the page has it, though the cards stand the other way round."""
        from salaah.qt import QtGui
        for figure in ("boy", "girl"):
            w, s, st = self.mat("pillars", figure=figure); st.press(); p = st.data["pages"][0]; words = json.loads((TOPICS / "pillars.json").read_text(encoding="utf-8"))["items"][0]["body"]["en"].split(); film = s.film_panel.film
            self.assertTrue(st.menu)
            def warm(i):
                x, y, a, b = s.film_panel.taps[i]; im = film.currentImage(); edge = [QtGui.QColor(im.pixel(round(x + a * q / 40), y + b - 1 - d)) for q in range(6, 36, 3) for d in (0, 2, 4)]; return sum(c.red() - c.blue() for c in edge) / len(edge)
            self.go(w, st, 1.); quiet = [warm(i) for i in range(5)]
            for i, name in ((0, "declaration"), (1, "prayer,"), (2, "zakat,"), (4, "Hajj,"), (3, "fasting")):
                for t in (-.3, -.1, .1, .25): self.go(w, st, p["body"][words.index(name)][0] + t); [st.tick() for _ in range(3)]
                glow = [warm(j) - quiet[j] for j in range(5)]; self.assertEqual(i, glow.index(max(glow)), (figure, name, glow)); self.assertGreater(max(glow), 8, (figure, name, glow))
            st.stop()

    def test_each_badge_of_friday_lights_as_it_is_named_and_is_in_view(self):
        from salaah.qt import QtGui
        with mock.patch.object(story.Wide, "direct", False):
            w, s, st = self.mat("friday"); s.at = 9; s.show_page(); self.wait(); st.press(); self.wait(); p = st.data["pages"][9]; words = json.loads((TOPICS / "friday.json").read_text(encoding="utf-8"))["items"][9]["body"]["en"].split(); wide = st.wide; wide.open, wide.going, wide.under = 1., 0, None; [st.tick() for _ in range(30)]
            def lit(x): im = s.film_panel.film.currentImage(); c = QtGui.QColor(im.pixel(x, 420)); return c.red() + c.green() + c.blue()     # the top of its gold rim
            where = (199, 375, 551, 727, 903, 1079); self.go(w, st, p["from"] + 1.); [st.tick() for _ in range(3)]; dark = [lit(x) for x in where]
            for n, name in enumerate(("Wash.", "Wear", "Go", "Read", "Listen", "Pray.")):
                at = p["body"][words.index(name)][0]
                for t in (-.35, -.1, .25, .3): self.go(w, st, at + t); [st.tick() for _ in range(3)]
                on = [lit(x) - d > 40 for x, d in zip(where, dark)]; self.assertEqual([True] * (n + 1) + [False] * (5 - n), on, name)
                k = wide.cover()[0] / 1280; left = wide.spot()[0]; self.assertGreaterEqual((where[n] - 52) * k, left, name); self.assertLessEqual((where[n] + 52) * k, left + w.width(), name)
            st.stop()

    def lights(self, topic, page, where, height, names, least):
        """Each place in the picture lights as it is named, the ones after it are still dark, and it is in view."""
        from salaah.qt import QtGui
        with mock.patch.object(story.Wide, "direct", False):
            w, s, st = self.mat(topic); s.at = page; s.show_page(); self.wait(); st.press(); self.wait(); p = st.data["pages"][page]; words = json.loads((TOPICS / f"{topic}.json").read_text(encoding="utf-8"))["items"][page]["body"]["en"].split(); wide = st.wide; wide.open, wide.going, wide.under = 1., 0, None; [st.tick() for _ in range(30)]
            def lit(x): im = s.film_panel.film.currentImage(); c = QtGui.QColor(im.pixel(x, height)); return c.red() + c.green() + c.blue()
            self.go(w, st, p["from"] + 1.); [st.tick() for _ in range(3)]; dark = [lit(x) for x in where]
            for n, name in enumerate(names):
                at = p["body"][words.index(name)][0]
                for t in (-.35, -.1, .25, .3): self.go(w, st, at + t); [st.tick() for _ in range(3)]
                on = [lit(x) - d > least for x, d in zip(where, dark)]; self.assertEqual([True] * (n + 1) + [False] * (len(where) - n - 1), on, (name, [lit(x) - d for x, d in zip(where, dark)]))
                k = wide.cover()[0] / 1280; left = wide.spot()[0]; self.assertGreaterEqual((where[n] - 52) * k, left, name); self.assertLessEqual((where[n] + 52) * k, left + w.width(), name)
            st.stop()

    def test_each_of_the_three_ways_lights_its_road_as_it_is_named(self): self.lights("hajj", 2, (273, 638, 1003), 230, ("Tamattu'", "Qiran", "Ifrad"), 60)

    def test_each_step_of_umrah_lights_as_it_is_named(self): self.lights("umrah", 9, (199, 375, 551, 727, 903, 1079), 401, ("ihram,", "Talbiyah,", "tawaf,", "two", "sa'i,", "shaving"), 40)

    def test_the_two_roads_of_eid_light_as_they_are_named(self): self.lights("eidfitr", 6, (300, 915), 401, ("one", "different"), 40)

    def test_a_word_goes_red_a_second_after_the_player_says_it_and_half_a_second_everywhere_else(self):
        self.assertEqual((.5, 1.), (audio.LATE, story.LATE)); w, s, st = self.mat(); st.press(); at = st.data["pages"][0]["head"][0][0]
        w.recitation.at = at + .95; st.tick(); self.assertEqual((0, 0), st.shown); w.recitation.at = at + 1.05; st.tick(); self.assertEqual(1, st.shown[0]); st.stop()

    def test_the_talbiyah_is_heard_after_the_page_about_it_is_read(self):
        p = story.load(ASSETS, "umrah", "en", 10)["pages"][2]; self.assertGreater(p["to"] - p["body"][-1][1], 10.)

    def test_in_saver_the_scroll_being_named_still_glows_and_nothing_else_moves(self):
        from salaah import saver
        self.addCleanup(saver.keep_still, False); saver.keep_still(True)
        w, s, st = self.mat("iman"); p = st.data["pages"][0]; film = s.film_panel.film; s.film_panel.start(); self.assertFalse(s.film_panel.running())
        st.press(); seen = []
        words = json.loads((TOPICS / "iman.json").read_text(encoding="utf-8"))["items"][0]["body"]["en"].split()
        for t in [p["body"][words.index(n)][0] + .25 for n in ("angels,", "books,", "messengers,")]: self.go(w, st, t); [st.tick() for _ in range(3)]; seen.append(film.currentFrameNumber())
        self.assertEqual(sorted(set(seen)), seen, "the glow does not follow the voice"); self.assertFalse(s.film_panel.running()); self.assertEqual(0., st.drift.share)
        st.stop(); self.assertFalse(s.film_panel.running()); self.assertEqual(0, film.currentFrameNumber(), "left glowing after it stopped")

    def test_which_frame_belongs_to_a_moment(self):
        f = [[2., 0], [3., 5], [4., 8]]; self.assertEqual([0, 0, 2, 5, 6, 8, 8], [story.at_frame(f, t) for t in (0., 2., 2.5, 3., 3.4, 4., 99.)])

    def test_a_mat_with_one_screen_lights_the_words_beside_the_picture(self):
        w, s, st = self.mat(side=False); self.assertTrue(st.button.isVisible()); st.press(); self.go(w, st, 5.); self.assertIn("color:", s.words.text()); self.assertTrue(s.words.isVisible())

    def test_the_picture_never_shows_its_edge_and_comes_to_rest(self):
        from salaah.qt import QtCore
        f = QtCore.QRectF(0, 0, 1280, 580); d = story.Drift()
        for d.way in range(4):
            for d.share in (0., .5, 1.):
                for d.along in (0., .3, 1.): r = d.part_of(f); self.assertTrue(f.adjusted(-.01, -.01, .01, .01).contains(r)); self.assertAlmostEqual(1280 / 580, r.width() / r.height(), 3); self.assertTrue(d.share or r == f)
        w, s, st = self.mat(); st.press(); [st.tick() for _ in range(30)]; self.assertEqual(1., st.drift.share); st.stop(); [st.tick() for _ in range(30)]; self.assertIsNone(s.film_panel.drift); self.assertFalse(st.timer.isActive())


class OverTheWholeScreen(Told):
    """salaah/story_wide.py. It borrows Told's mat, and load_tests keeps Told's own tests from running twice."""

    chip = False

    def setUp(self):
        super().setUp(); self.addCleanup(setattr, story.Wide, "direct", story.Wide.direct); story.Wide.direct = self.chip

    def steps(self, wide, seconds):
        for _ in range(round(seconds / .05)): wide.at -= .05; wide.woken -= .05; wide.step()
        self.wait(2)

    def told(self, topic="angels", **s):
        w, s_, st = self.mat(topic, **s); st.press(); self.wait(); wide = st.wide; self.steps(wide, 1.3); [st.tick() for _ in range(30)]; return w, s_, st, wide

    def touch(self, wide, name=None):
        from salaah.qt import QtCore
        from PyQt6 import QtTest
        QtTest.QTest.mouseClick(wide, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, wide.places()[name].center() if name else QtCore.QPoint(300, 300)); self.wait()

    def test_it_grows_out_of_its_frame_and_covers_everything(self):
        w, s, st = self.mat("angels"); self.assertIsNone(st.wide); st.press(); self.wait(); wide = st.wide; self.assertTrue(wide.isVisible()); self.assertLess(wide.open, .5); wide.grab(); self.steps(wide, 1.3)
        self.assertEqual((1., 0, w.rect()), (wide.open, wide.going, wide.geometry())); self.assertIs(wide, w.childAt(5, 5)); self.assertIs(wide, w.childAt(960, 600)); self.assertIn("color:", s.companion.words.text())

    def test_the_glide_shows_all_of_every_picture_and_never_past_its_edge(self):
        for size in ((1920, 1200), (1920, 1080), (1280, 1024)):
            w, s, st, wide = self.told(); w.resize(*size); self.wait(); wide.step(); wide.grab()
            for page in range(3):
                p = st.data["pages"][page]; seen = []
                for part in (0., .5, 1.):
                    self.go(w, st, p["from"] + (p["to"] - p["from"]) * part * .999); wide.grab(); (x, y), (over, down) = wide.spot(), wide.cover(); seen.append(x); self.assertGreaterEqual(x, 0); self.assertLessEqual(x + w.width(), over + .01); self.assertGreaterEqual(y, 0); self.assertLessEqual(y + w.height(), down + .01)
                self.assertEqual(page, s.at); room = wide.big.width() - w.width(); self.assertGreater(room, 300)
                for a, b in zip(seen, (0, room / 2, room) if page % 2 == 0 else (room, room / 2, 0)): self.assertAlmostEqual(a, b, delta=4, msg=(size, page))

    def test_a_page_melts_into_the_next(self):
        w, s, st, wide = self.told(); self.go(w, st, st.data["pages"][1]["from"] + .05); self.assertAlmostEqual(1280 / 580, wide.was.width() / wide.was.height(), delta=.01); self.assertAlmostEqual(1200, wide.was.height(), delta=1); self.assertAlmostEqual(1920, wide.was.right(), delta=2); self.assertTrue(st.drift.melts); wide.grab()

    def test_a_touch_brings_the_keys_and_only_the_next_one_presses_them(self):
        w, s, st, wide = self.told(); self.assertTrue(wide.strength); self.steps(wide, 5); self.assertEqual(0, wide.strength); self.touch(wide, "close"); self.assertTrue(st.telling); self.assertEqual(1, wide.strength)
        self.touch(wide, "pause"); self.assertTrue(st.held); self.steps(wide, 9); self.assertEqual(1, wide.strength, "they stay while it is paused"); self.touch(wide, "pause"); self.assertFalse(st.held); self.touch(wide); self.assertTrue(st.telling and not st.held)

    def test_close_goes_back_into_the_frame_on_the_page_it_had_reached(self):
        w, s, st, wide = self.told(); self.go(w, st, st.data["pages"][2]["from"] + 1); self.touch(wide, "close"); self.assertFalse(st.telling); self.assertFalse(w.recitation.playing); self.assertTrue(wide.isVisible()); wide.step(); wide.grab()
        self.steps(wide, 1.3); self.assertIsNone(st.wide); self.assertEqual(2, s.at); self.assertIsNone(s.film_panel.wide); self.assertTrue(st.button.isVisible()); self.assertIsNot(wide, w.childAt(960, 600))
        st.press(); self.assertEqual(st.data["pages"][2]["from"], w.recitation.asked[-1]); self.assertIsNotNone(st.wide)

    def test_the_end_goes_back_and_only_then_offers_the_game(self):
        w, s, st, wide = self.told()
        with mock.patch.object(s, "arrived") as offered:
            self.go(w, st, st.data["pages"][-1]["to"] - .2); w.recitation.at = st.data["pages"][-1]["to"] + 1; st.tick(); self.assertFalse(st.telling); offered.assert_not_called(); self.steps(wide, 1.3); offered.assert_called_once()
        self.assertIsNone(st.wide)

    def test_everything_that_stops_a_story_takes_it_away_at_once(self):
        for name, act in (("back", lambda w: w.topic_screen.pressed_back()), ("home", lambda w: w.go_home()), ("the call", lambda w: w.put_it_all_down()), ("sleep", lambda w: w.sleep()), ("the voice", lambda w: (w.recitation.stop(), w.topic_screen.story.tick()))):
            for going in (False, True):
                with self.subTest(name, going_back=going):
                    w, s, st, wide = self.told()
                    if going: self.touch(wide, "close"); wide.step()
                    if going and name == "the voice": continue
                    act(w); self.wait(); self.assertIsNone(st.wide); self.assertFalse(st.telling); w.asleep and w.wake()

    def test_another_page_from_the_small_screen_or_the_ring_does_not_close_it(self):
        w, s, st, wide = self.told(); s.turn(True); self.wait(); self.assertIs(wide, st.wide); self.assertTrue(st.telling and wide.isVisible()); self.assertEqual(1., wide.open)

    def test_a_mat_with_one_screen_keeps_its_words_beside_the_picture(self):
        w, s, st = self.mat("angels", side=False); st.press(); self.wait(); self.assertIsNone(st.wide); self.assertTrue(s.words.isVisible())

    def test_a_picture_to_be_touched_is_shown_whole_in_the_middle_with_its_names(self):
        w, s, st, wide = self.told("iman"); self.go(w, st, 12.); wide.grab(); here = wide.part_way(); self.assertTrue(QtCore.QRectF(wide.rect()).contains(here)); self.assertAlmostEqual(960, here.center().x(), delta=1); self.assertAlmostEqual(600, here.center().y(), delta=1)
        names, where = wide.names(here); self.assertEqual(6, len(s.film_panel.labels)); self.assertLess(abs(where.center().x() - 960), 2)
        for name, spot in wide.places().items(): self.assertFalse(here.intersects(QtCore.QRectF(spot)), name)
        self.go(w, st, st.data["pages"][1]["from"] + .02); self.assertEqual(QtCore.QRectF(wide.rect()), wide.was); self.assertEqual(wide.size(), st.drift.before.size()); self.assertEqual(1., st.drift.share); self.assertAlmostEqual(wide.cover()[0] - 1920, wide.spot()[0], delta=2); wide.grab()
        for look in ("dark", "light", "night"): w, s, st, wide = self.told("iman", theme=look); wide.grab(); st.close(); wide.step(); wide.grab(); self.steps(wide, 1.3); self.assertIsNone(st.wide)

    def test_in_saver_it_stands_still_in_the_middle(self):
        from salaah import saver
        self.addCleanup(saver.keep_still, False); saver.keep_still(True); w, s, st, wide = self.told(); self.go(w, st, st.data["pages"][0]["to"] - 1); wide.grab(); self.assertAlmostEqual((wide.cover()[0] - w.width()) / 2, wide.spot()[0], delta=1)

    def test_nothing_is_drawn_when_nothing_has_changed_and_a_slow_machine_is_asked_for_less(self):
        w, s, st, wide = self.told(); st.press(); s.film_panel.film.setPaused(True); self.wait(8)
        with mock.patch.object(wide, "update") as drawn: [wide.step() for _ in range(5)]; drawn.assert_not_called()
        from salaah import story_wide as sw
        wide.effort = 30.; wide.step(); self.assertEqual(sw.SLOW, wide.timer.interval()); wide.effort = 15.; wide.step(); self.assertEqual(sw.SLOW, wide.timer.interval()); wide.effort = 5.; wide.step(); self.assertEqual(sw.STEP, wide.timer.interval())


class ByTheChip(OverTheWholeScreen):
    """The same picture, drawn by the graphics chip: salaah/story_glass.py."""
    chip = True

    def setUp(self):
        super().setUp()
        from salaah import story_glass as sg, story_wide as sw
        self.addCleanup(setattr, sw, "TOO_SLOW", sw.TOO_SLOW); sw.TOO_SLOW = 1e9; self.sw = sw       # here it may well be the processor
        self.addCleanup(setattr, sw, "WAIT", sw.WAIT); sw.WAIT = 20.
        self.sg = sg
        with mock.patch("sys.stderr"): light = sg.Light.get()
        if light is None: sg.Light.failed = False; self.skipTest("no OpenGL ES here")
        self.addCleanup(self.away)

    def away(self):
        if self.sg.Light.one is not None: self.sg.Light.one.put_away(); self.sg.Light.one.glass = None
        self.sg.Light.failed = False

    def come(self, w, st, until=lambda wide: wide.open >= 1.):
        st.press(); end = time.monotonic() + 60
        while time.monotonic() < end and not until(st.wide): APP.processEvents(); time.sleep(.004)
        return st.wide

    def alike(self, wide, far=6.):
        """What the chip draws and what the processor draws, a sixteenth of the size and dot for dot."""
        from salaah.qt import QtCore, QtGui
        light = wide.light; one = light.draw(wide.layers(), wide.width(), wide.height(), keep=True); wide.light = None; two = wide.grab().toImage(); wide.light = light
        small = lambda i: i.convertToFormat(QtGui.QImage.Format.Format_RGB32).scaled(120, 75, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        a, b = small(one), small(two); gap = [abs(x - y) for i in range(0, 120, 3) for j in range(0, 75, 3) for x, y in zip(QtGui.QColor(a.pixel(i, j)).getRgb()[:3], QtGui.QColor(b.pixel(i, j)).getRgb()[:3])]
        self.assertLess(sum(gap) / len(gap), far / 3); self.assertLess(sorted(gap)[int(len(gap) * .97)], far * 3); return one

    def test_the_chip_draws_what_the_processor_does(self):
        w, s, st = self.mat("angels"); wide = self.come(w, st, lambda x: x.open > .3); self.assertIsNotNone(wide.light); wide.timer.stop(); self.alike(wide)
        wide.timer.start(); self.come_on(wide); wide.timer.stop(); [st.tick() for _ in range(30)]; w.recitation.at = 6.; s.film_panel.film.setPaused(True); wide.wake(); wide.step(); self.alike(wide)
        st.press(); self.assertTrue(st.held); wide.step(); self.alike(wide); st.press(); self.go(w, st, st.data["pages"][1]["from"] + .05); s.film_panel.film.setPaused(True); st.drift.melting = time.monotonic() + 9; self.alike(wide)

    def test_a_picture_to_be_touched_is_the_same_too(self):
        w, s, st = self.mat("iman"); wide = self.come(w, st, lambda x: x.open > .3); self.assertIsNotNone(wide.light); wide.timer.stop(); self.alike(wide); wide.timer.start(); self.come_on(wide); wide.timer.stop()
        self.go(w, st, 12.); wide.wake(); wide.step(); self.alike(wide); self.go(w, st, st.data["pages"][1]["from"] + .02); s.film_panel.film.setPaused(True); st.drift.melting = time.monotonic() + 9; self.alike(wide)

    def come_on(self, wide):
        end = time.monotonic() + 60
        while time.monotonic() < end and wide.open < 1.: APP.processEvents(); time.sleep(.004)
        self.assertEqual(1., wide.open)

    def test_the_processor_is_left_alone(self):
        w, s, st = self.mat("angels"); wide = self.come(w, st)
        with mock.patch.object(wide, "enlarge") as big: [(wide.step(), APP.processEvents()) for _ in range(10)]; big.assert_not_called()
        self.assertTrue(wide.big.isNull())

    def test_it_goes_when_the_story_does(self):
        for act in (lambda w, st: w.go_home(), lambda w, st: st.close(), lambda w, st: w.sleep()):
            w, s, st = self.mat("angels"); wide = self.come(w, st); glass = self.sg.Light.one.glass; self.assertTrue(glass.isVisible()); act(w, st); end = time.monotonic() + 25
            while glass.isVisible() and time.monotonic() < end: APP.processEvents(); time.sleep(.01)
            self.assertFalse(glass.isVisible()); self.assertIsNone(st.wide); self.assertEqual({}, self.sg.Light.one.held); w.asleep and w.wake()

    def test_a_touch_it_does_not_let_through_is_passed_on(self):
        from salaah.qt import QtCore, QtGui
        w, s, st = self.mat("angels"); wide = self.come(w, st); glass = self.sg.Light.one.glass; wide.wake(); spot = QtCore.QPointF(wide.places()["pause"].center()); E, B = QtCore.QEvent.Type, Qt.MouseButton
        for kind, call, held in ((E.MouseButtonPress, glass.mousePressEvent, B.LeftButton), (E.MouseButtonRelease, glass.mouseReleaseEvent, B.NoButton)): call(QtGui.QMouseEvent(kind, spot, spot, B.LeftButton, held, Qt.KeyboardModifier.NoModifier))
        self.assertTrue(st.held)

    def test_no_window_in_time_and_the_processor_does_it(self):
        w, s, st = self.mat("angels"); self.addCleanup(setattr, story.Wide, "missed", 0); self.sw.WAIT = .1
        with mock.patch.object(self.sg.Light, "ready", return_value=False):
            for n in range(3):
                wide = self.come(w, st); self.assertIsNone(wide.light); self.assertEqual(1., wide.open); self.assertFalse(wide.big.isNull()); self.assertEqual(n < 2, story.Wide.direct); st.stop(); self.wait()

    def test_graphics_that_are_really_the_processor_are_let_go(self):
        w, s, st = self.mat("angels"); wide = self.come(w, st); self.sw.TOO_SLOW = 45.; wide.effort = 80.; wide.drawn = None; wide.step(); self.assertIsNone(wide.light); self.assertFalse(story.Wide.direct); self.assertTrue(st.telling); self.wait(); self.assertFalse(wide.big.isNull())

    def test_a_chip_that_fails_part_way_costs_nothing(self):
        w, s, st = self.mat("angels"); wide = self.come(w, st)
        with mock.patch.object(self.sg.Light, "draw", side_effect=RuntimeError("gone")), mock.patch("sys.stderr"): wide.drawn = None; self.steps(wide, .2)          # something must be due to be drawn
        self.assertIsNone(wide.light); self.assertTrue(st.telling); self.assertTrue(self.sg.Light.failed); self.wait(); wide.grab(); self.assertFalse(wide.big.isNull())


class UrduLetteringTest(unittest.TestCase):
    """3.62. The Latin face has some Urdu letters and not others, so a word drawn in it came apart."""
    setUp, mat, wait = Told.setUp, Told.mat, Told.wait
    URDU = "نہایت باریک بین، مہربان"

    def test_the_meaning_on_a_name_card_is_in_a_face_that_joins_it(self):
        w, page, _ = self.mat("names", lang="ur")
        self.assertEqual(Fonts.arabic("noto"), page.card_side.lettering("نہایت").family())
        self.assertNotEqual(Fonts.arabic("noto"), page.card_side.lettering("The Subtle").family())
        used = []
        with mock.patch.object(type(page.card_side), "fit", lambda card, font: used.append(font.family()) or 40):
            page.chose_a_name(31); self.wait(); w.side.grab()
        self.assertTrue(used); self.assertEqual({Fonts.arabic("noto")}, set(used))

    def test_the_story_keys_are_written_and_measured_in_it(self):
        w, page, st = self.mat("names", lang="ur")
        for words in (st.names[0], st.names[1], st.names[2], w.t("update.close")):
            self.assertEqual(Fonts.arabic("noto"), lettering(st.button, w.px, words).family(), words)
        self.assertNotEqual(Fonts.arabic("noto"), lettering(st.button, w.px, "Story mode").family())
        wide = QtGui.QFontMetrics(lettering(st.button, w.px, self.URDU)).horizontalAdvance(self.URDU)
        self.assertEqual(wide + w.px(118), key_size(st.button, w.px, [self.URDU])[0])

    def test_the_prayer_times_strip_is_written_in_it_and_keeps_its_height(self):
        w, _, _ = self.mat("names", lang="ur")
        label = next(x for x in w.banner_labels if x.isVisible()).parentWidget().now_label
        self.assertIn(f"font-family:'{Fonts.arabic('noto')}'", label.text())
        self.assertLessEqual(label.height(), label.parentWidget().height())

    def test_the_page_title_is_written_in_it(self):
        w, page, _ = self.mat("names", lang="ur")
        self.assertIn(f"font-family:'{Fonts.arabic('noto')}'", page.title.text())
        banner = Banner(w, "اللہ کے نام"); self.addCleanup(banner.deleteLater)
        self.assertIn("font-family", banner.title.text())
        banner.set_title("Wudu"); self.assertEqual("Wudu", banner.title.text())
        banner.set_title("کہانی"); self.assertIn("font-family", banner.title.text())

    def test_the_english_strip_is_as_it_was(self):
        w, _, _ = self.mat("names", lang="en")
        self.assertNotIn("font-family", next(x for x in w.banner_labels if x.isVisible()).text())


def load_tests(loader, _tests, _pattern):
    names = lambda case: [n for n in loader.getTestCaseNames(case) if case not in (OverTheWholeScreen, ByTheChip) or n in case.__dict__]
    return unittest.TestSuite(case(n) for case in (TheFiles, Told, OverTheWholeScreen, ByTheChip, UrduLetteringTest) for n in names(case))


if __name__ == '__main__':
    unittest.main()
