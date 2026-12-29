"""The walking games: which way a sliding finger turns you (3.55).     xvfb-run -a python3 -m unittest tests.test_looking"""
import json, os, sys, time, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from salaah.qt import QtCore, QtGui, QtWidgets
from salaah.content import available_packs, load
from salaah.explorer import BY_TILE
from salaah.looking import LOOK
from salaah.main import ASSETS
from salaah.settings import Settings
from salaah.ui import MainWindow
from test_settings_tidied import shut

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
C, K = load(ASSETS), available_packs(ASSETS)
FIVE = [k for k, v in BY_TILE.items() if v.PACKAGE in ('mosque_explorer', 'umrah_explorer', 'hajj_explorer', 'mosque_walk', 'pillars_five')]
B, N = QtCore.Qt.MouseButton, QtCore.Qt.KeyboardModifier.NoModifier


def mouse(kind, x, y, held=True):
    at = QtCore.QPointF(x, y)
    return QtGui.QMouseEvent(getattr(QtCore.QEvent.Type, kind), at, at, B.LeftButton, B.LeftButton if held else B.NoButton, N)


class Looking(unittest.TestCase):
    def setUp(self):
        LOOK.swapped = False

    def mat(self, **s):
        w = MainWindow(C, K, Settings(**{'theme': 'colour', 'place': 'Bury', **s}), scale=1200/1080, save_settings=False, aspect=None, side=True)
        w.resize(1920, 1200); w.side.resize(600, 1024); w.show(); w.side.show(); self.addCleanup(lambda: shut(w))
        w.saved = 0
        def persist(): w.saved += 1
        w.persist = persist
        return w

    def open(self, w, name):
        w.open_a_walk(name); e = w.walks[name]; self.addCleanup(e.close); g = e.game; end = time.monotonic()+6
        while not g.view.ready and time.monotonic() < end: APP.processEvents(); time.sleep(.01)
        if hasattr(g, 'play'): g.play('easy' if name == 'pillars' else 'walk')
        g.view.fade = 0; g.view.jump = None; APP.processEvents(); return e, g

    def slide(self, v, dx, dy):
        """How far you turn, and look up, for a finger that slides [dx], [dy]."""
        v.halt() if hasattr(v, 'halt') else None; v.yaw, v.pit, v.turn = 0., 0., None; x, y = v.width()*.5, v.height()*.4
        v.mousePressEvent(mouse('MouseButtonPress', x, y)); v.mouseMoveEvent(mouse('MouseMove', x+dx, y+dy)); out = v.yaw, v.pit
        v.mouseReleaseEvent(mouse('MouseButtonRelease', x+dx, y+dy, False)); return out

    def press(self, side, x, y=50):
        k, ox, oy = side._scale(); x, y = ox+x*k, oy+y*k
        side.mousePressEvent(mouse('MouseButtonPress', x, y)); side.mouseReleaseEvent(mouse('MouseButtonRelease', x, y, False))

    def test_there_are_five_of_them(self): self.assertEqual(5, len(FIVE))

    def test_as_it_was_until_the_button_and_then_the_other_way_in_every_game(self):
        for name in FIVE:
            with self.subTest(name):
                w = self.mat(); LOOK.swapped = False; e, g = self.open(w, name); yaw, pit = self.slide(g.view, 200, 100)
                self.assertGreater(yaw, .1); self.assertGreater(pit, .05)             # the picture is pulled right and down
                self.press(g.side, 444); self.assertTrue(LOOK.swapped); self.assertTrue(w.settings.swap_look); self.assertGreater(w.saved, 0)
                self.assertEqual('Your finger points where to look.', g.view.toast[0]); back = self.slide(g.view, 200, 100)
                self.assertAlmostEqual(-yaw, back[0], 5); self.assertAlmostEqual(-pit, back[1], 5)
                self.press(g.side, 444); self.assertFalse(w.settings.swap_look); self.assertAlmostEqual(yaw, self.slide(g.view, 200, 100)[0], 5); e.close()

    def test_one_choice_for_all_of_them_and_kept(self):
        w = self.mat(swap_look=True); LOOK.swapped = False
        for name in FIVE: e, g = self.open(w, name); self.assertLess(self.slide(g.view, 200, 0)[0], -.1, name); e.close()
        self.assertIs(False, Settings().swap_look)

    def test_the_loudspeaker_beside_it_still_works_and_neither_is_the_other(self):
        for lang, look, loud in (('en', 444, 536), ('ur', 156, 64)):
            w = self.mat(lang=lang); LOOK.swapped = False
            for name in FIVE:
                e, g = self.open(w, name); on, way = g.side.sound, LOOK.swapped
                self.press(g.side, loud); self.assertEqual((not on, way), (g.side.sound, LOOK.swapped), (lang, name)); self.press(g.side, loud)
                self.press(g.side, look); self.assertEqual((on, not way), (g.side.sound, LOOK.swapped), (lang, name)); self.press(g.side, look); e.close()

    def test_a_finger_already_down_does_not_make_the_view_jump(self):
        w = self.mat()
        for name in FIVE:
            with self.subTest(name):
                e, g = self.open(w, name); v = g.view
                v.halt() if hasattr(v, 'halt') else None; v.yaw = 0.
                v.mousePressEvent(mouse('MouseButtonPress', 900, 400)); v.mouseMoveEvent(mouse('MouseMove', 1100, 400)); was = v.yaw
                self.assertNotEqual(0., was); self.press(g.side, 444); v.mouseMoveEvent(mouse('MouseMove', 1110, 400)); self.assertEqual(was, v.yaw); e.close()

    def test_the_button_is_two_curved_arrows_going_round(self):
        for swapped in (False, True):
            LOOK.swapped = swapped
            pic = QtGui.QImage(600, 100, QtGui.QImage.Format.Format_RGB32); pic.fill(QtGui.QColor('#000000'))
            q = QtGui.QPainter(pic); LOOK.draw(q, False, 50, '#ffffff', '#000000'); q.end()
            x = int(LOOK.middle(False)); white = lambda dx, dy: pic.pixelColor(x+dx, 50+dy).value() > 128
            self.assertEqual(swapped, white(0, 0))                          # nothing in the middle: the eye had a pupil there
            for dy in (-15, 15): self.assertEqual(not swapped, any(white(0, dy+d) for d in (-1, 0, 1)), dy)   # an arc over, an arc under
            for dx in (-15, 15): self.assertEqual(swapped, all(white(dx+d, 0) for d in (-1, 0, 1)), dx)      # open at the sides: two, not a ring

    def test_something_being_dragged_is_put_back_when_the_button_is_touched(self):
        w = self.mat(); e, g = self.open(w, 'pillars'); v = g.view; v.carry = v.game.basket[0] = 'scroll'; v.press = (1, 1, 0., 0.)
        self.press(g.side, 444); self.assertIsNone(v.carry); self.assertIsNone(v.press); self.assertEqual('scroll', v.game.basket[0])

    def test_every_language_has_the_words_and_an_arabic_mat_reads_english(self):
        for lang in 'en fr es pt ru ur hi bn zh'.split():
            ui = json.loads((ASSETS/'content'/'packs'/lang/'pack.json').read_text(encoding='utf-8'))['ui']; self.assertTrue(ui['look.picture'] and ui['look.point']); self.assertNotEqual(ui['look.picture'], ui['look.point'])
        w = self.mat(lang='ar'); e, g = self.open(w, 'explorer'); self.assertEqual('Your finger moves the picture.', LOOK.say())


if __name__ == '__main__':
    unittest.main()
