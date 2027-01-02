"""Harry's three edits of 28 December 2026 (3.49).     python3 -m unittest tests.test_edits_349

The time and the western date beside the Islamic date; About and Manage PIN above "Where the words come from"; and the
home page's animation following a change between the night look and the coloured one."""
import os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import test_ramadan as R
from test_ramadan import APP, U, on, settle, theme


class OnTheMat(unittest.TestCase):
    """The stand-in clock and the mat of test_ramadan, without running its tests again."""
    setUp = R.OnTheMat.setUp
    mat = R.OnTheMat.mat


class TheDateLine(OnTheMat):
    def test_the_islamic_date_then_the_western_date(self):        # the time went to the top strip at 3.64
        w = self.mat(on(2026, 12, 27, 14, 5))
        self.assertEqual("18 Rajab 1448 - 27/12/2026", w.welcome.date_said)

    def test_the_date_moves_on(self):
        w = self.mat(on(2026, 12, 27, 23, 59))
        R.Clock.at = on(2026, 12, 28, 0, 0)
        w.tick()
        self.assertTrue(w.welcome.date_said.endswith("28/12/2026"), w.welcome.date_said)

    def drawn_on_the_page(self, w):
        said = []
        page = w.welcome.day
        real = page._line
        page._line = lambda p, box, text, *a, **k: (said.append(text), real(p, box, text, *a, **k))[1]
        page._key = None
        w.welcome.grab()
        page._line = real
        return said

    def test_a_special_days_page_has_the_same_line(self):
        w = self.mat(on(2027, 2, 19, 11, 7))
        self.assertTrue(w.welcome.special)
        line = self.drawn_on_the_page(w)[0]
        self.assertTrue(line.endswith("1448 - 19/02/2027"), line)
        self.assertIn("Ramadan 1448", line)

    def test_a_special_days_page_is_drawn_again_each_minute(self):
        w = self.mat(on(2027, 5, 9, 10, 0))     # Dhul Hijjah: nothing on the page counts down
        w.welcome.grab()
        key = w.welcome.day._key
        R.Clock.at = on(2027, 5, 9, 10, 1)
        w.tick()
        settle()
        w.welcome.grab()
        self.assertNotEqual(key, w.welcome.day._key, "the page kept the old time")

    def test_the_minute_alone_is_something_new_to_draw(self):
        w = self.mat(on(2027, 5, 9, 10, 0))
        page, here = w.welcome.day, w.special.now(on(2027, 5, 9, 10, 0))
        page.set(here, on(2027, 5, 9, 10, 0), w.prayer_times(on(2027, 5, 9)), False)
        self.assertFalse(page.set(here, on(2027, 5, 9, 10, 0, ), w.prayer_times(on(2027, 5, 9)), False))
        self.assertTrue(page.set(here, on(2027, 5, 9, 10, 1), w.prayer_times(on(2027, 5, 9)), False))


class TheSettingsButtons(OnTheMat):
    def test_about_and_the_pin_are_above_where_the_words_come_from(self):
        for lang in ("en", "ur"):
            with self.subTest(lang):
                w = self.mat(on(2026, 12, 27, 14), lang=lang)
                w.open_settings()
                settle()
                self.assertEqual(w.about_button.y(), w.pin_button.y())
                self.assertLess(w.reset_scores_button.y(), w.about_button.y())
                self.assertLess(w.about_button.y(), w.sources_button.y())
                self.assertGreater(w.sources_button.width(), w.about_button.width() * 1.8)


class TheHomeAnimation(OnTheMat):
    def film(self, w):
        return os.path.basename(w.welcome.film.fileName())

    def test_night_to_colour_brings_the_coloured_home_page(self):
        w = self.mat(on(2026, 12, 27, 14), theme="night")
        self.assertEqual("front-colour.gif", self.film(w))
        w.set_theme("colour")
        settle()
        self.assertEqual("front-parchment.webp", self.film(w))
        self.assertEqual(U.KEEP, w.welcome.turns)

    def test_colour_to_night_brings_the_night_one(self):
        w = self.mat(on(2026, 12, 27, 14), theme="colour")
        self.assertEqual("front-parchment.webp", self.film(w))
        w.set_theme("night")
        settle()
        self.assertEqual("front-colour.gif", self.film(w))

    def test_auto_at_sunrise(self):
        w = self.mat(on(2026, 12, 27, 6), theme="auto")
        self.assertEqual("front-colour.gif", self.film(w))
        R.Clock.at = on(2026, 12, 27, 9)
        w.apply_theme()
        settle()
        self.assertEqual("front-parchment.webp", self.film(w))

    def test_the_film_is_not_opened_again_for_nothing(self):
        w = self.mat(on(2026, 12, 27, 14), theme="colour")
        was = w.welcome.film
        w.welcome.follow_theme()
        self.assertIs(was, w.welcome.film)


class ThePictureStopsAtOnce(OnTheMat):
    def test_leaving_the_home_page_stops_the_movement_there_and_then(self):
        w = self.mat(on(2027, 3, 9, 10))
        w.welcome.see_to_the_living()
        self.assertTrue(w.welcome.living.isActive())
        w.stack.setCurrentWidget(w.home)
        self.assertFalse(w.welcome.living.isActive())      # no events handled in between


if __name__ == "__main__":
    unittest.main()
