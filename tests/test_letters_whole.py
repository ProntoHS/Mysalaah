"""No letter on the prayer page is cut off at the edge of its word's box (3.54)."""
import unittest

from salaah.qt import QtCore, QtGui, QtWidgets
from salaah import render


class LettersAreWhole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def edges(self, arabic, meaning, wide=1840, tall=1026):
        """Ink that touches the page's own edges: a word cut off there."""
        w = render.ParallelText("Scheherazade New", "Inter"); w.scale = 1200 / 1080; w.centred = True
        w.resize(wide, tall); w.set_lines(arabic, meaning)
        im = QtGui.QImage(wide, tall, QtGui.QImage.Format.Format_RGB32); im.fill(QtGui.QColor("white"))
        w.render(im)
        return sum(QtGui.QColor(im.pixel(x, y)).lightness() < 128 for x in (0, wide - 1) for y in range(tall))

    def test_nothing_reaches_the_edge_of_the_page(self):
        self.assertEqual(0, self.edges(["\u0671\u0644\u0644\u0651\u064e\u0647\u064f \u0623\u064e\u0643\u06e1\u0628\u064e\u0631\u064f"], ["Allah is the greatest."]))

    def test_room_is_kept_at_each_side_of_the_arabic(self):
        """For the tails and marks that reach outside their word: no word's box comes nearer the edge of its column."""
        boxes = []
        real = QtGui.QPainter.drawText

        class Watch(QtGui.QPainter):
            def drawText(self, *a):
                if len(a) == 3 and any("\u0600" <= c <= "\u06ff" for c in a[2]):
                    boxes.append(QtCore.QRect(a[0]))
                return real(self, *a)
        was = render.QtGui.QPainter
        render.QtGui.QPainter = Watch
        try:
            self.edges(["\u0671\u0644\u0644\u0651\u064e\u0647\u064f \u0623\u064e\u0643\u06e1\u0628\u064e\u0631\u064f " * 6], ["greatest"])
        finally:
            render.QtGui.QPainter = was
        w = render.ParallelText("Scheherazade New", "Inter"); w.scale = 1200 / 1080; w.resize(1840, 1026)
        column, room = 1840 - w.columns()[0], int(20 * w.scale)
        self.assertGreater(len(boxes), 4)
        self.assertLessEqual(max(b.x() + b.width() for b in boxes), 1840 - room + 3)
        self.assertGreaterEqual(min(b.x() for b in boxes), column + room - 3)

    def test_a_word_is_never_clipped_to_its_box(self):
        self.assertEqual(int(QtCore.Qt.TextFlag.TextDontClip), render.NO_CLIP)
        said = []
        real = QtGui.QPainter.drawText

        class Watch(QtGui.QPainter):
            def drawText(self, *a):
                if len(a) == 3 and isinstance(a[1], int):
                    said.append(a[1])
                return real(self, *a)
        was = render.QtGui.QPainter
        render.QtGui.QPainter = Watch
        try:
            self.edges(["\u0671\u0644\u0644\u0651\u064e\u0647\u064f"], ["greatest"])
        finally:
            render.QtGui.QPainter = was
        self.assertTrue(said)
        self.assertTrue(all(f & render.NO_CLIP for f in said))


if __name__ == "__main__":
    unittest.main()
