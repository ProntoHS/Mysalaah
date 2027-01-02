"""Harry's edit of 28 December 2026 (3.51): "make the date & time text slightly bigger & change just the time colour to
same red as the button red."     python3 -m unittest tests.test_edits_351"""
import os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_edits_349 import APP, OnTheMat, on, settle
from salaah import homeday, ui
from salaah.qt import QtGui


def reds(a, b):
    """Where the second picture has put the button's red that the first had not."""
    want, found = QtGui.QColor(ui.BRICK), []
    for y in range(b.height() // 4):                      # the line is in the top of the screen
        for x in range(0, b.width(), 2):
            c = b.pixelColor(x, y)
            if a.pixel(x, y) != b.pixel(x, y) and max(abs(c.red() - want.red()), abs(c.green() - want.green()),
                                                      abs(c.blue() - want.blue())) < 24:
                found.append(x)
    return found


class TheDateLineAfterTheTimeLeftIt(OnTheMat):
    """The red was for the time alone. The time moved to the top strip at 3.64, so no red is left on the line."""
    def test_it_is_the_buttons_red(self):
        self.assertEqual(ui.BRICK, homeday.TIME_RED)

    def test_the_text_is_a_fifth_bigger(self):
        self.assertAlmostEqual(0.031 * 1.2, homeday.DATE_SIZE, delta=0.001)

    def test_nothing_on_the_home_pages_line_is_red(self):
        for theme, lang in (("colour", "en"), ("night", "en"), ("colour", "ur"), ("colour", "bn")):
            with self.subTest(theme=theme, lang=lang):
                w = self.mat(on(2026, 12, 28, 13, 5), theme=theme, lang=lang)
                door = w.welcome
                said = door.date_said
                door.date_said = ""
                bare = door.grab().toImage()
                door.date_said = said
                x = reds(bare, door.grab().toImage())
                self.assertEqual([], x)

    def test_nothing_on_a_special_days_line_is_red(self):
        for when in (on(2027, 2, 19, 11, 0), on(2027, 5, 9, 10, 0)):
            with self.subTest(when=when):
                w = self.mat(when)
                page = w.welcome.day
                page._key = None
                after = w.welcome.grab().toImage()
                real, homeday.TIME_RED = homeday.TIME_RED, "#0000FF"
                page._key = None
                before = w.welcome.grab().toImage()
                homeday.TIME_RED = real
                x = reds(before, after)
                self.assertEqual([], x)


if __name__ == "__main__":
    unittest.main()
