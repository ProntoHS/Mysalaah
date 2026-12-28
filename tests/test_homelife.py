"""Harry's pictures on the special days' home pages, and what moves in them (3.49).     python3 -m unittest tests.test_homelife"""
import json, os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import test_ramadan as R
from test_ramadan import ASSETS, Clock, HD, on, settle
from salaah import homelife as L
from salaah.qt import QtCore, QtGui
LIFE = ASSETS/'special-days'/'life'
PICTURES = ('ramadan-suhoor', 'ramadan-dawn', 'ramadan-day', 'ramadan-dusk', 'ramadan-dusk-night', 'ramadan-night', 'eid', 'eid-night', 'hijjah', 'hijjah-night')

def picture(life, t, region=None, under=None):
    im = under.copy() if under else QtGui.QImage(1920, 1080, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    if not under: im.fill(0)
    p = QtGui.QPainter(im); 
    if region is not None: p.setClipRegion(region); p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Source); p.fillRect(im.rect(), QtGui.QColor(0, 0, 0, 0)); p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceOver)
    life.paint(p, t); p.end(); return im

class ThePictures(unittest.TestCase):
    def setUp(self): self.life = L.Life(LIFE)
    def test_every_one_has_something_that_moves_and_every_part_is_there(self):
        self.assertEqual(set(PICTURES), set(self.life.scenes))
        for n in PICTURES: self.life.show(n); self.assertEqual(len(self.life.scenes[n]), len(self.life.things), n); self.assertTrue(self.life.things)
    def test_nothing_is_ever_drawn_outside_the_places_it_owns_up_to(self):
        """Or it would leave a trail behind it: only [places] is painted again."""
        for n in PICTURES:
            self.life.show(n); had = None
            for k in range(0, 24):
                t = 9 + k*L.EVERY/1000; r = QtGui.QRegion()
                for b in self.life.places(t): r += b.toAlignedRect()
                fresh = picture(self.life, t); had = picture(self.life, t, r, had) if had else fresh
            self.assertEqual(had, fresh, n)
    def test_it_does_move(self):
        for n in PICTURES: self.life.show(n); self.assertNotEqual(picture(self.life, 9.), picture(self.life, 10.5), n)
    def test_without_the_folder_the_pictures_are_still(self): x = L.Life(ASSETS/'nowhere'); x.show('eid'); self.assertEqual([], x.things); self.assertEqual([], x.places(1.))
    def test_a_part_that_is_missing_is_left_out(self): x = L.Life(LIFE); x.scenes = {'eid': [{'kind': 'flame', 'sprite': 'nothing', 'at': [1, 1], 'size': 1}]}; x.show('eid'); self.assertEqual([], x.things)
    def test_birds_come_and_go(self): q = next(q for q in self.life.scenes['ramadan-day'] if q['kind'] == 'birds'); n = [len(L.Life._birds(q, t)) for t in range(0, 180)]; self.assertEqual({0, 5}, set(n))

class OnTheHomePage(R.OnTheMat):
    for _n in [n for n in vars(R.OnTheMat) if n.startswith('test_')]: locals()[_n] = None
    del _n
    def test_which_picture_when(self):
        for at, s, scene in ((on(2027, 2, 19, 0, 30), {}, 'ramadan-night'), (on(2027, 2, 19, 4), {}, 'ramadan-suhoor'), (on(2027, 2, 19, 4), {'theme': 'night'}, 'ramadan-suhoor'), (on(2027, 2, 19, 6), {}, 'ramadan-dawn'),
                             (on(2027, 2, 19, 12), {}, 'ramadan-day'), (on(2027, 2, 19, 17), {}, 'ramadan-dusk'), (on(2027, 2, 19, 17, 40), {}, 'ramadan-dusk'), (on(2027, 2, 19, 17, 40), {'theme': 'night'}, 'ramadan-dusk-night'),
                             (on(2027, 2, 19, 21), {}, 'ramadan-night'), (on(2027, 3, 9, 4), {}, 'eid-night'), (on(2027, 3, 9, 10), {}, 'eid'), (on(2027, 5, 9, 10), {}, 'hijjah'), (on(2027, 5, 15, 10), {}, 'hijjah'), (on(2027, 5, 9, 10), {'theme': 'night'}, 'hijjah-night')):
            self.assertEqual(scene, self.mat(at, **s).welcome.day.scene, (at, s))
    def test_only_the_moving_places_are_painted_again(self):
        w = self.mat(on(2027, 2, 19, 17, 40)); d = w.welcome; kept = d.day._kept; self.assertTrue(d.living.isActive())
        with mock.patch.object(d, 'update') as up: d.live()
        r = up.call_args[0][0]; self.assertFalse(r.isEmpty()); self.assertTrue(QtGui.QRegion(d.field()).contains(r.boundingRect())); self.assertLess(r.boundingRect().height(), 500); d.grab(); self.assertIs(kept, d.day._kept)
    def test_its_clock_runs_only_while_there_is_something_to_see(self):
        w = self.mat(on(2027, 2, 19, 11)); d = w.welcome; self.assertTrue(d.living.isActive()); w.chosen = None
        w.stack.setCurrentWidget(w.home); settle(); self.assertFalse(d.living.isActive()); w.go_home(); settle(); w.grab(); self.assertTrue(d.living.isActive())
        w.sleep(); settle(); w.grab(); self.assertFalse(d.living.isActive()); w.wake(); settle(); w.grab(); self.assertTrue(d.living.isActive())
        Clock.at = on(2027, 3, 20, 11); w.tick(); settle(); w.grab(); d.live(); self.assertFalse(d.special); self.assertEqual(d.glowing, d.living.isActive())      # from 3.52 an ordinary day has the light behind the Kaaba
    def test_on_an_ordinary_day_only_the_light_behind_the_kaaba(self): d = self.mat(on(2026, 12, 27, 14)).welcome; d.grab(); self.assertFalse(d.special); self.assertTrue(d.glowing); self.assertTrue(d.living.isActive())
    def test_a_slow_machine_is_asked_half_as_often(self):
        d = self.mat(on(2027, 3, 9, 10)).welcome; d.effort = 0.
        for _ in range(40): d.not_too_much(60_000_000)
        self.assertEqual(2*L.EVERY, d.living.interval())
        for _ in range(60): d.not_too_much(2_000_000)
        self.assertEqual(L.EVERY, d.living.interval())
    def test_nothing_moves_across_the_words(self):
        for at, s in ((on(2027, 2, 19, 4), {}), (on(2027, 2, 19, 12), {}), (on(2027, 2, 19, 17), {}), (on(2027, 2, 19, 21), {}), (on(2027, 3, 9, 4), {}), (on(2027, 3, 9, 10), {}), (on(2027, 5, 9, 10), {}), (on(2027, 5, 9, 10), {'theme': 'night'})):
            for lang in ('en', 'es', 'ru', 'ur'):
                seen = []; real = HD.HomeDay._line
                def spy(me, p, box, text, size, *a, **k): seen.append((box, text, size)); return real(me, p, box, text, size, *a, **k)
                with mock.patch.object(HD.HomeDay, '_line', spy): w = self.mat(at, lang=lang, **s); d = w.welcome; d.day._key = None; w.grab()
                box, text, size = next(q for q in seen if 90 < q[2] < 100); f = QtGui.QFont(HD.Fonts.for_text(text)); f.setBold(True); f.setPixelSize(int(size)); wide = min(box.width(), QtGui.QFontMetricsF(f).horizontalAdvance(text)); words = QtCore.QRectF(box.center().x()-wide/2, box.top()+18, wide, box.height()-36)
                for t in range(0, 200, 5):
                    for b in d.day.life.places(t): self.assertFalse(b.intersects(words), (at, lang, text, b))
    def test_the_moon_is_not_behind_the_balloons(self):
        for lang in ('en', 'ur'):
            seen = []
            with mock.patch.object(HD, 'moon', lambda p, c, r, *a: seen.append((c.x(), r))): self.mat(on(2027, 3, 9, 4), lang=lang).grab()
            x, r = seen[-1]; self.assertTrue(430 < x-r and x+r < 1600, (lang, x))
    def test_other_screens(self):
        for size in ((1920, 1080), (1280, 800), (1024, 600)):
            w = self.mat(on(2027, 3, 9, 10), size=size); k, x, y = w.welcome.day.laid(w.welcome.field()); f = w.welcome.field(); self.assertLessEqual(x, 0.01); self.assertLessEqual(y, f.top()+.01); self.assertAlmostEqual(f.bottom()+1, y+1080*k, delta=1.1)

if __name__ == '__main__': unittest.main()
