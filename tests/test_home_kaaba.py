"""Harry's painted Kaaba on the home page, and the light behind it (3.52).     xvfb-run -a python3 -m unittest tests.test_home_kaaba"""
import os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import test_homelife as T
from test_homelife import on, settle
from salaah.qt import QtCore, QtGui
from salaah.ui import FrontDoor
DAY = on(2026, 12, 27, 14)
def dots(im, box): return [im.pixel(x, y) for x in range(box.left(), box.right(), 7) for y in range(box.top(), box.bottom(), 7)]
class TheKaaba(T.OnTheHomePage):
    for _n in [n for n in dir(T.OnTheHomePage) if n.startswith('test_')]: locals()[_n] = None
    del _n
    def two(self, **s):
        """The page with the light at its least, and at its most."""
        d = self.mat(DAY, **s).welcome; d.film.setPaused(True); out = []
        for k in (FrontDoor.HALO_LEAST, 1.):
            with mock.patch.object(FrontDoor, 'breath', lambda me: k): out.append(d.grab().toImage())
        return d, out
    def test_the_light_comes_and_goes_and_the_kaaba_does_not(self):
        for theme in ('colour', 'night'):
            d, (a, b) = self.two(theme=theme); f = d.film_box(); k = f.width()/1920; at = lambda x, y, w, h: QtCore.QRect(int(f.left()+x*k), int(f.top()+y*k), int(w*k), int(h*k)); self.assertEqual(dots(a, at(760, 380, 400, 270)), dots(b, at(760, 380, 400, 270)), theme); self.assertNotEqual(dots(a, at(690, 350, 28, 200)), dots(b, at(690, 350, 28, 200)), theme)
    def test_it_does_not_reach_the_name_or_the_date(self):
        d, (a, b) = self.two(); f = d.field(); box = d.halo_box(); top = QtCore.QRect(0, f.top(), d.width(), int(f.height()*.095)); self.assertEqual(dots(a, top), dots(b, top)); self.assertTrue(f.contains(box)); foot = QtCore.QRect(0, box.bottom()+1, d.width(), d.height()-box.bottom()-2); self.assertEqual(dots(a, foot), dots(b, foot))
    def test_slow_and_never_out(self):
        d = self.mat(DAY).welcome; seen = []
        for ms in range(0, 16000, 90):
            with mock.patch.object(d, 'lived') as c: c.elapsed.return_value = ms; seen.append(d.breath())
        self.assertGreaterEqual(min(seen), FrontDoor.HALO_LEAST-1e-9); self.assertLessEqual(max(seen), 1); self.assertGreater(max(seen), .99); self.assertLess(max(abs(p-q) for p, q in zip(seen, seen[1:])), .03)
    def test_only_the_light_is_painted_again(self):
        d = self.mat(DAY).welcome; d.grab()
        with mock.patch.object(d, 'update') as up: d.live()
        self.assertEqual(d.halo_box(), up.call_args[0][0]); kept = d.halo_ready; d.grab(); self.assertIs(kept, d.halo_ready)
    def test_it_rests_when_the_mat_does(self): w = self.mat(DAY); d = w.welcome; d.grab(); self.assertTrue(d.living.isActive()); w.sleep(); settle(); d.live(); self.assertFalse(d.living.isActive()); w.wake(); settle(); w.grab(); self.assertTrue(d.living.isActive()); w.stack.setCurrentWidget(w.home); settle(); self.assertFalse(d.living.isActive())
    def test_the_line_themes_have_none(self):
        for theme in ('light', 'dark'): d = self.mat(DAY, theme=theme).welcome; d.grab(); self.assertFalse(d.glowing); self.assertFalse(d.living.isActive())
    def test_without_its_picture_the_page_is_as_it_was(self): d = self.mat(DAY).welcome; d.halo = QtGui.QPixmap(); d.living.stop(); d.grab(); self.assertFalse(d.living.isActive())
if __name__ == '__main__': unittest.main()
