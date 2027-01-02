"""3.66, Harry: the ring sign, not a green or red circle, on the salaah steps; the time in digital-clock figures beside
the ring; and the kalima turning red on the shahada slide as it is recited."""
import json
import unittest
from datetime import datetime

from tests.test_banner_364 import APP, Case, MORNING, NIGHT, settle
from tests import test_story
from tests.test_ui import full_packs
from salaah import banner_icons, story, theme
from salaah.battery import Reading
from salaah.content import available_packs
from salaah.main import ASSETS
from salaah.qt import QtCore, QtGui, QtWidgets


def where_in(w, widget, bar) -> QtCore.QRect:
    return QtCore.QRect(widget.mapTo(bar, QtCore.QPoint(0, 0)), widget.size())


def pixels(widget, colour, near=45) -> int:
    image = widget.grab().toImage()
    want = QtGui.QColor(colour).getRgb()[:3]
    return sum(1 for x in range(0, image.width(), 2) for y in range(0, image.height(), 2)
               if sum(abs(a - b) for a, b in zip(image.pixelColor(x, y).getRgb()[:3], want)) < near)


class TheRingOnTheSalaahSteps(Case):
    def praying(self, **s):
        w = self.window(**s)
        w.start("dhuhr", w.school.prayers["dhuhr"][0])
        settle()
        return w

    def test_it_is_the_ring_sign_of_the_main_strip(self):
        w = self.praying()
        self.assertIsInstance(w.dot, banner_icons.Icon)
        self.assertEqual("ring", w.dot.kind)
        self.assertTrue(w.dot.isVisible())
        front = self.window()
        self.assertEqual(self.icons(front)["ring"].size(), w.dot.size(), "one sign, one size, everywhere")

    def test_green_with_the_ring_and_faint_without_and_never_red(self):
        w = self.praying()
        w.on_devices(["D01 Pro"])
        settle()
        self.assertEqual(banner_icons.ON, w.dot.state)
        self.assertGreater(pixels(w.dot, theme.palette().green), 20)
        w.on_devices([])
        settle()
        self.assertEqual(banner_icons.OFF, w.dot.state)
        self.assertEqual(0, pixels(w.dot, "#B4443A"))
        self.assertLess(w.dot.ink().alphaF(), .5)

    def test_it_stays_dead_centre(self):
        w = self.praying()
        self.assertLess(abs(w.dot.mapTo(w, w.dot.rect().center()).x() - w.width() // 2), 4)


class TheDigitalClock(Case):
    def mat(self, battery=True, **s):
        w = self.window(**s)
        if battery:
            w.battery.now = Reading(62, True, 900, 0, (3700,) * 4)
            w.battery.redraw()
        w.write_the_times(NIGHT)
        settle()
        return w

    def test_the_time_has_left_the_town_for_a_clock_of_its_own(self):
        w = self.mat()
        b = self.banner(w)
        self.assertNotIn("22:44", b.place_label.text())
        self.assertIsInstance(b.clock, banner_icons.DigitalClock)
        self.assertTrue(b.clock.isVisible())
        self.assertEqual("22:44", b.clock.text())

    def test_it_stands_next_to_the_ring_and_the_other_way_round_in_urdu_and_arabic(self):
        for lang, mirrored in (("en", False), ("ur", True), ("ar", True)):
            with self.subTest(lang):
                w = self.mat(lang=lang)
                b = self.banner(w)
                ring = where_in(w, self.icons(w)["ring"], b)
                clock = where_in(w, b.clock, b)
                gap = clock.left() - ring.right() if mirrored else ring.left() - clock.right()
                self.assertGreaterEqual(gap, 0)
                self.assertLess(gap, w.px(40))

    def test_it_moves_on_with_the_minute(self):
        w = self.mat()
        before = self.banner(w).clock.grab().toImage()
        w.write_the_times(datetime(2027, 1, 1, 22, 45))
        settle()
        self.assertEqual("22:45", self.banner(w).clock.text())
        self.assertNotEqual(before, self.banner(w).clock.grab().toImage())

    def test_each_figure_is_made_of_the_seven_bars_of_a_digital_clock(self):
        lit = {d: banner_icons.SEGMENTS[str(d)] for d in range(10)}
        self.assertEqual("abcdefg", lit[8])
        self.assertEqual("bc", lit[1])
        self.assertEqual(10, len(set(lit.values())))
        for d, bars in enumerate(("abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc", "abcdefg", "abcdfg")):
            self.assertEqual(bars, lit[d], d)

    def test_it_is_drawn_left_to_right_even_on_a_mirrored_strip_and_in_the_strips_ink(self):
        en, ur = self.mat(), self.mat(lang="ur")
        a, b = (self.banner(x).clock for x in (en, ur))
        self.assertEqual(a.grab().toImage(), b.grab().toImage())
        band = theme.palette()
        self.assertGreater(pixels(a, "white" if band.dark else band.ink), 100)

    def test_it_is_large_and_fits_the_strip(self):
        w = self.mat()
        b = self.banner(w)
        self.assertGreaterEqual(b.clock.height(), w.px(50))
        self.assertLessEqual(b.clock.height(), b.height())

    def test_nothing_touches_anything_in_any_language_with_a_long_town(self):
        for lang in sorted(full_packs(available_packs(ASSETS))):
            for size in ((1920, 1200), (1920, 1080)):
                with self.subTest(lang=lang, size=size):
                    w = self.mat(lang=lang, place="Newton-le-Willows and Earlestown")
                    w.resize(*size)
                    settle()
                    w.write_the_times(NIGHT)
                    settle()
                    b = self.banner(w)
                    clock = where_in(w, b.clock, b)
                    self.assertGreaterEqual(b.clock.width(), b.clock.sizeHint().width())
                    self.assertFalse(clock.intersects(b.now_label.geometry()), "over the middle box")
                    for sign in b.icons:
                        self.assertFalse(clock.intersects(where_in(w, sign, b)))
                    self.assertTrue(b.rect().contains(clock))

    def test_the_town_is_given_the_room_the_time_had(self):
        w = self.mat(place="Newton-le-Willows and Earlestown")
        said = self.banner(w).place_label.text()
        self.assertNotIn("22:44", said)
        self.assertIn("Newton-le-Willows", said)


class TheShahadaTurnsRed(unittest.TestCase):
    setUp = test_story.Told.setUp
    mat = test_story.Told.mat
    wait = test_story.Told.wait
    go = test_story.Told.go

    def page(self):
        return json.loads((ASSETS / "content/topics/pillars/story/en.json").read_text(encoding="utf-8"))["pages"][1]

    def test_every_word_of_it_has_its_moment_while_it_is_being_recited(self):
        p = self.page()
        item = json.loads((ASSETS / "content/topics/pillars.json").read_text(encoding="utf-8"))["items"][1]
        self.assertEqual(len(item["arabic"].split()), len(p["arabic"]))
        at = p["body"][-1][1]               # the English has finished before the Arabic begins
        for a, b in p["arabic"]:
            self.assertLessEqual(at - .02, a)
            self.assertLess(a, b)
            at = b
        self.assertLess(at, p["to"])

    def test_the_words_are_timed_to_where_the_recitation_really_is_in_the_story(self):
        """The story's own recording is listened to: silent just before the first word, and a voice in every word."""
        import subprocess
        p = self.page()
        def loud(a, b):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ASSETS / "content/topics/pillars/story/en.mp3"),
                                  "-ss", str(a), "-to", str(b), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                                 capture_output=True, check=True).stdout
            samples = memoryview(raw).cast("h")
            return (sum(v * v for v in samples) / max(1, len(samples))) ** .5
        first, last = p["arabic"][0][0], p["arabic"][-1][1]
        voice = loud(first, last)
        self.assertLess(loud(first - .6, first - .1), voice / 5)
        for a, b in p["arabic"]:
            self.assertGreater(loud(a, b), voice / 3, (a, b))

    def check(self, side):
        w, s, st = self.mat("pillars", side=side)
        box = (lambda: s.companion.arabic) if side else (lambda: s.arabic)
        st.press()
        p = st.data["pages"][1]
        words = p["arabic"]
        self.go(w, st, p["from"] + .1)
        self.assertEqual(1, s.at)
        self.assertIsNone(box().progress)
        self.go(w, st, p["body"][-1][0])
        self.assertIsNone(box().progress, "the Arabic waits for the reciter")
        for n, (a, _) in enumerate(words):
            self.go(w, st, a + .02)
            self.assertEqual((0, n), box().progress)
        self.assertIsNone(box().highlight_color, "the theme's red, as the English is")
        self.assertGreater(pixels(box(), theme.palette().highlight), 50)
        st.stop()
        self.wait()
        self.assertIsNone(box().progress, "black again once nobody is reciting")

    def test_on_the_small_screen(self):
        self.check(True)

    def test_on_a_mat_without_one(self):
        self.check(False)

    def test_a_page_with_no_recitation_in_it_leaves_its_arabic_alone(self):
        w, s, st = self.mat("pillars")
        st.press()
        p = st.data["pages"][2]
        self.go(w, st, p["body"][-1][0])
        self.assertIsNone(s.companion.arabic.progress)

    def test_a_rebuild_of_the_story_keeps_them(self):
        import importlib.util
        root = ASSETS.parent
        spec = importlib.util.spec_from_file_location("build_story", root / "tools/story/build_story.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        got = build.recited("assets/audio/kalima/1.mp3", 10.)
        times = json.loads((ASSETS / "content/duas/kalima.json").read_text(encoding="utf-8"))["items"][0]["times"]
        self.assertEqual([[round(10 + a / 1000, 2), round(10 + b / 1000, 2)] for a, b in times], got)
        self.assertIsNone(build.recited("assets/audio/nothing.mp3", 10.))

    def test_the_rebuild_writes_them_into_the_story_it_makes(self):
        """A one-page story is really built, from two tones, with the first kalima after it."""
        import importlib.util
        import subprocess
        import tempfile
        root = ASSETS.parent
        spec = importlib.util.spec_from_file_location("build_story", root / "tools/story/build_story.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        with tempfile.TemporaryDirectory() as d:
            d = test_story.Path(d)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=1.5", str(d / "1.mp3")], check=True)
            (d / "timed.json").write_text(json.dumps([{"n": 1, "head": "One", "say": "two three", "heads": 1,
                                                       "words": [[0, .3], [.4, .8], [.9, 1.3]]}]))
            (d / "plan.json").write_text(json.dumps({"sounds": {}, "pages": [[]], "start": "a", "pause": "b", "go_on": "c",
                                                     "after": {"1": "assets/audio/kalima/1.mp3"}}))
            build.main(d / "timed.json", d, d / "plan.json", d / "en")
            page = json.loads((d / "en.json").read_text(encoding="utf-8"))["pages"][0]
        self.assertEqual(7, len(page.get("arabic", [])))
        self.assertGreater(page["arabic"][0][0], page["body"][-1][1] + 1.0)      # after the English and its breath
        self.assertLess(page["arabic"][-1][1], page["to"])

if __name__ == "__main__":
    unittest.main()
