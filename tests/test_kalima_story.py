"""The six kalima on two screens, and told one after another (salaah/kalima_story.py)."""
import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from test_story import APP, ASSETS, MainWindow, Player, Settings, available_packs, load, shut
from salaah import kalima_story as K
from salaah.qt import QtCore, QtGui, Qt

ITEMS = json.loads((ASSETS / "content" / "duas" / "kalima.json").read_text(encoding="utf-8"))["items"]


class Base(unittest.TestCase):
    def mat(self, side=True, **s):
        w = MainWindow(load(ASSETS), available_packs(ASSETS), Settings(**{"theme": "colour", "place": "Bury", **s}), scale=1.0, save_settings=False, aspect=None, side=side)
        self.addCleanup(shut, w)
        w.recitation = Player()
        w.resize(1920, 1200)
        w.show()
        if side:
            w.side.resize(600, 1024)
            w.side.show()
        w.open_section("kalima")
        self.wait()
        return w, w.section_readers["kalima"], w.section_readers["kalima"].story

    def wait(self, n=6):
        for _ in range(n):
            APP.processEvents()

    def told(self, n=1, **s):
        w, page, st = self.mat(**s)
        w.chose_a_kalima(n)
        self.wait()
        st.press()
        self.grown(st)
        return w, page, st

    def grown(self, st):
        st.wide.open, st.wide.going, st.wide.under = 1., 0, None

    def go(self, st, seconds):
        """To [seconds] after this kalima's first sound is heard."""
        st.began = time.monotonic() - st.lead - K.LATE - seconds
        st.tick()
        if st.wide is not None:
            st.wide.step()


class TwoScreens(Base):
    def test_the_arabic_has_the_big_screen_and_the_meaning_the_small_one(self):
        w, page, _ = self.mat()
        for n, item in enumerate(ITEMS, 1):
            w.chose_a_kalima(n)
            self.wait()
            words = page.beside.words
            self.assertIs(words, w.side.stack.currentWidget())
            self.assertEqual([item["arabic"]], page.arabic.lines)
            self.assertTrue(page.said.isHidden() and page.meaning.isHidden())
            self.assertEqual((item["title"].split(" · ")[1], item["said"], item["text"]["en"], item["fact"]["en"]),
                             tuple(x.text() for x in (words.head, words.how, words.words, words.ref)))
            self.assertNotIn(words.head.text(), page.title.text(), "its name is on both screens")
            words.grab()
            foot = words.ref.geometry().bottom()
            self.assertLessEqual(foot, words.height(), f"kalima {n} runs off the small screen")
            self.assertGreaterEqual(words.body_px, 30)

    def test_the_small_screen_is_given_back(self):
        w, page, _ = self.mat()
        self.assertIs(w.kalima_picture.beside.words, w.side.stack.currentWidget())
        self.assertIn("not found as a set in any one hadith", w.kalima_picture.beside.words.words.text())
        w.chose_a_kalima(2)
        self.wait()
        self.assertIs(page.beside.words, w.side.stack.currentWidget())
        w.open_section("kalima")
        self.wait()
        self.assertIs(w.kalima_picture.beside.words, w.side.stack.currentWidget())
        w.go_home()
        self.wait()
        self.assertTrue(w.side.showing_idle)

    def test_a_mat_with_one_screen_keeps_the_page_it_had(self):
        w, page, st = self.mat(side=False)
        w.chose_a_kalima(3)
        self.wait()
        self.assertFalse(page.aside or page.frame.alone or st.button.isVisible() or w.kalima_picture.key.isVisible())
        self.assertFalse(page.said.isHidden() or page.meaning.isHidden())
        self.assertIn("Tamjeed", page.title.text())

    def test_the_arabic_is_larger_than_it_was(self):
        w, page, _ = self.mat()
        w.chose_a_kalima(5)
        self.wait()
        self.assertGreater(page.arabic.height(), 1.25 * 362 * page.frame.width() / 1280)

    def test_the_names_on_the_picture_are_those_on_the_pages(self):
        self.assertEqual(["Tayyibah", "Shahadah", "Tamjeed", "Tawheed", "Istighfar", "Radd-e-Kufr"], [i["title"].split(" · ")[1] for i in ITEMS])


class EveryLanguage(Base):
    """Drafts, but whole ones: nothing in English on a mat that is not."""
    LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")

    def test_every_kalima_has_its_words_in_every_language(self):
        whole = json.loads((ASSETS / "content" / "duas" / "kalima.json").read_text(encoding="utf-8"))
        self.assertEqual({*self.LANGS, "ar"}, set(whole["set"]))
        for item in ITEMS:
            with self.subTest(item["key"]):
                self.assertEqual(set(self.LANGS), set(item["text"]), "Arabic would only say the kalima again")
                self.assertEqual({*self.LANGS, "ar"}, set(item["fact"]))
                for part in ("titles", "refs"):
                    self.assertEqual({*self.LANGS, "ar"} - {"en"}, set(item[part]))
                for part in ("text", "fact"):
                    self.assertEqual(len(item[part]), len(set(item[part].values())), "two languages say the same")
                for lang in self.LANGS[:-1]:
                    self.assertEqual(item["text"]["en"].count("Allah"), sum(len(re.findall(x, item["text"][lang]))
                                     for x in ("Allah", "Алла[хе]", "اللہ", "अल्लाह", "আল্লাহ")), (lang, "Allah is named a different number of times"))

    def test_it_all_fits_on_both_screens(self):
        for lang in (*self.LANGS[1:], "ar"):
            w, page, _ = self.mat(lang=lang)
            words = w.kalima_picture.beside.words
            self.assertNotIn("These six", words.words.text())
            self.assertNotIn("The six kalima", words.head.text())
            for n, item in enumerate(ITEMS, 1):
                with self.subTest((lang, n)):
                    w.chose_a_kalima(n)
                    self.wait()
                    words = page.beside.words
                    shown = (words.head.text(), words.words.text())
                    self.assertEqual((item["titles"][lang][1], item["text"].get(lang) or item["fact"][lang]), shown)
                    self.assertEqual(f"{item['titles'][lang][0]} · {item['refs'][lang]}", page.title.text())
                    self.assertLessEqual(page.title.fontMetrics().horizontalAdvance(page.title.text()), page.title.width())
                    there = [x for x in (words.head, words.how, words.words, words.ref) if x.isVisible()]
                    self.assertEqual(2 if lang == "ar" else 4, len(there))
                    self.assertLessEqual(there[-1].geometry().bottom(), words.height())
                    for a, b in zip(there, there[1:]):
                        self.assertLess(a.geometry().bottom(), b.geometry().top())
                    self.assertGreaterEqual(words.body_px, 30)
                    self.assertTrue(page.story.button.isVisible())

    def test_it_changes_with_the_mat(self):
        w, page, _ = self.mat()
        w.chose_a_kalima(2)
        self.wait()
        w.set_lang("fr")
        self.wait()
        w.chose_a_kalima(2)
        self.wait()
        page = w.section_readers["kalima"]
        self.assertEqual(ITEMS[1]["text"]["fr"], page.beside.words.words.text())


class Recordings(unittest.TestCase):
    def test_every_word_has_its_moment_in_order_and_inside_the_recording(self):
        for item in ITEMS:
            with self.subTest(item["key"]):
                self.assertEqual(len(item["arabic"].split()), len(item["times"]))
                flat = [t for pair in item["times"] for t in pair]
                self.assertEqual(sorted(flat), flat)
                self.assertLessEqual(flat[-1], item["seconds"] * 1000)
                self.assertFalse(item["estimated"])

    def test_the_fourth_is_long_enough_to_have_all_its_words(self):
        """The recording of 2026 left out eleven of its thirty words, and was 11 seconds long."""
        self.assertGreater(ITEMS[3]["seconds"], 18)


class Told(Base):
    def test_all_six_one_after_another(self):
        w, page, st = self.told()
        for n, item in enumerate(ITEMS):
            self.assertEqual(n, page.at)
            self.go(st, 0.)
            self.assertEqual(n, st.speaking)
            self.assertTrue(st.telling and w.saying_a_passage())
            self.assertEqual(item["said"], page.beside.words.how.text())
            last = item["times"][-1][1] / 1000
            self.go(st, last)
            self.assertEqual((n, len(item["times"])), st.shown)
            self.go(st, last + K.BREATH + .05)
        self.assertFalse(st.telling)
        self.assertTrue(st.finished)
        self.assertEqual(-1, st.wide.going, "the last card stays up")
        st.press()
        self.assertEqual(0, page.at, "told to the end, it begins again from the first")

    def test_a_word_goes_red_as_it_is_heard_and_stays_so(self):
        w, page, st = self.told(4)
        times = ITEMS[3]["times"]
        for word in (0, 7, 15, 29):
            self.go(st, times[word][0] / 1000 - .05)
            self.assertEqual(word, st.shown[1])
            self.go(st, times[word][0] / 1000 + .05)
            self.assertEqual(word + 1, st.shown[1])
            self.assertEqual((0, word), st.wide.arabic.progress)

        def red(image):
            return sum(1 for x in range(200, 1720, 4) for y in range(120, 1080, 4)
                       if (c := image.pixelColor(x, y)).red() > 160 and c.green() < 90 and c.blue() < 90)
        self.assertGreater(red(st.wide.face.toImage()), 1500)
        st.close()

    def test_the_first_breaks_between_its_two_halves(self):
        w, page, st = self.told(1)
        self.go(st, -5.)
        self.assertEqual([4, 3], [len(x.split()) for x in st.wide.arabic.lines])
        self.assertEqual(ITEMS[0]["arabic"], " ".join(st.wide.arabic.lines))
        for word, at in ((3, (0, 3)), (4, (1, 0)), (6, (1, 2))):
            self.go(st, ITEMS[0]["times"][word][0] / 1000 + .03)
            self.assertEqual(at, st.wide.arabic.progress)
        st.close()

    def test_from_the_picture_it_begins_with_the_first_and_from_a_page_with_that_one(self):
        w, page, st = self.mat()
        page.at = 3
        key = w.kalima_picture.key
        self.assertTrue(key.isVisible())
        self.assertEqual("Story mode", key.words)
        st.from_the_first()
        self.assertEqual((True, 0), (st.telling, page.at))
        st.stop()
        w.chose_a_kalima(3)
        self.wait()
        self.assertEqual("Story mode", st.button.words)
        st.press()
        self.assertEqual((True, 2), (st.telling, page.at))

    def test_the_key_on_the_picture_is_on_no_name_and_inside_the_page(self):
        w, _, _ = self.mat()
        home = w.kalima_picture
        self.wait()
        left, top, k = home.film.placement()
        spot = home.film.mapTo(home, QtCore.QPoint(0, 0))
        self.assertTrue(home.rect().contains(home.key.geometry()))
        for x, y, a, b in home.film.taps:
            box = QtCore.QRectF(spot.x() + left + x * k, spot.y() + top + y * k, a * k, b * k).toRect()
            self.assertFalse(box.intersects(home.key.geometry()))

    def test_the_ring_holds_it_even_between_two(self):
        w, page, st = self.told(2)
        self.go(st, ITEMS[1]["times"][-1][1] / 1000 + 1.)
        at = st.where()
        w.ring_on_the_kalima()
        self.assertTrue(st.held and w.recitation_is_held())
        time.sleep(.05)
        st.tick()
        self.assertAlmostEqual(at, st.where(), delta=.04)
        st.press()
        self.assertFalse(st.held)

    def test_whatever_matters_more_takes_it_away_at_once(self):
        for name, act in (("home", lambda w: w.go_home()), ("the call", lambda w: w.put_it_all_down()), ("sleep", lambda w: w.sleep()),
                          ("back", lambda w: w.open_section("kalima"))):
            with self.subTest(name):
                w, page, st = self.told(2)
                self.go(st, 1.)
                act(w)
                self.wait()
                self.assertFalse(st.telling or w.recitation.playing)
                self.assertIsNone(st.wide)

    def test_close_goes_back_to_the_kalima_it_had_reached(self):
        w, page, st = self.told(1)
        self.go(st, 60.)
        self.assertEqual(1, page.at)
        st.close()
        self.assertFalse(st.telling)
        st.wide.open = .0001
        st.wide.at -= 1
        st.wide.step()
        self.assertIsNone(st.wide)
        self.assertTrue(page.isVisible())
        self.assertEqual(1, page.at)

    def test_with_the_sound_off_it_is_told_in_silence(self):
        w, page, st = self.told(1, recitation=False)
        self.go(st, 2.)
        self.assertEqual([], w.recitation.asked)
        self.assertGreater(st.shown[1], 2)

    def test_the_play_key_still_says_the_one_on_the_page(self):
        w, page, st = self.mat()
        w.chose_a_kalima(6)
        self.wait()
        page.toggle_saying()
        self.assertTrue(page.saying)
        st.press()
        self.assertTrue(st.telling)
        self.assertFalse(page.saying, "two voices at once")

    def test_at_night_and_in_saver(self):
        from salaah import saver
        w, page, st = self.told(1, theme="white")
        self.go(st, 1.)
        st.wide.grab()
        self.addCleanup(saver.keep_still, False)
        saver.keep_still(True)
        self.go(st, 60.)
        self.assertEqual(1, page.at)
        self.assertIsNone(st.wide.before, "nothing melts in Saver")


if __name__ == "__main__":
    unittest.main()
