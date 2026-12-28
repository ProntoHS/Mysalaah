"""Harry's paintings on the salaah pages (3.50).     xvfb-run -a -s "-screen 0 2600x1300x24" python3 -m unittest tests.test_painted"""
import itertools, os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_doors as D
from pack_doors import APP, GL, HALLS, apart, gl, grid, hall, home, until
from salaah.salaah_doors import Arches, Stage, Walk
from salaah.salaah_doors import painted as P
from salaah.salaah_doors.painted import Glide, Painted
from salaah.qt import QtCore, QtGui, QtWidgets
FULL = (1920, 1080); KINDS = ('sunnah', 'farz', 'nafl', 'witr')
def shown(a): a.show(); APP.processEvents(); a.prepare(); return a.still.toImage()
def spot(im, r): return grid(im.copy(r.toAlignedRect()), 8)

class TheFiles(unittest.TestCase):
    def tearDown(self): Painted.one, Painted.failed = None, False
    def test_all_there(self): self.assertIsNotNone(Painted.get()); [self.assertFalse(Painted.get().image(n).isNull(), n) for n in P.NAMES]
    @gl
    def test_one_missing_and_the_3d_pages_come_back(self):
        Painted.one, Painted.failed = None, False
        with mock.patch.object(P, 'FOLDER', '/nowhere'), mock.patch('sys.stderr'): a = home(FULL); self.assertIsNone(a.painted); self.assertFalse(shown(a).isNull()); self.assertEqual('dhuhr', a.arch_at(a.arch_centre('dhuhr')))
    @gl
    def test_one_that_cannot_be_read(self):
        Painted.one, Painted.failed = None, False; a = home(FULL)
        with mock.patch.object(Painted, 'front', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.assertFalse(shown(a).isNull())
        self.assertIsNone(a.painted)

class Where(unittest.TestCase):
    """Every arch can be told from the next, and touched, whatever a school's prayer is made of."""
    def test_the_five(self):
        a = home(FULL); b = [a.box(n) for n in a.arches]
        for p, q in zip(b, b[1:]): self.assertLess(p.right(), q.left())
        for n in a.arches: self.assertEqual(n, a.arch_at(a.arch_centre(n)))
    def test_the_halls(self):
        for many in range(1, 9):
            for kinds in (KINDS*2, ('farz',)*8, ('witr', 'farz')*4, tuple(k for k, _ in HALLS['isha'])+('nafl', 'nafl')):
                kinds = kinds[:many]; bays = P.bays(kinds); last = 0
                for v, k in zip(bays, kinds):
                    arch, sign = P.arch_rect(v), P.sign_rect(v); b = arch.united(sign)
                    self.assertGreater(b.left(), last); last = b.right(); self.assertLess(last, 1920); self.assertGreaterEqual(sign.top(), P.UNDER); self.assertLess(sign.bottom(), arch.top()+arch.width()*.035); self.assertGreater(sign.height(), 60); self.assertAlmostEqual(arch.bottom(), P.FLOOR)
                    self.assertLess(sign.width(), v[2])
    def test_the_fardh_and_the_witr_are_the_tall_ones(self):
        b = P.bays(('sunnah', 'farz', 'witr')); self.assertGreater(P.arch_rect(b[1]).height(), P.arch_rect(b[0]).height()*1.1); self.assertAlmostEqual(P.arch_rect(b[1]).height(), P.arch_rect(b[2]).height())
    def test_a_finger_on_another_size_of_screen(self):
        for size in ((1280, 720), (1024, 560), (1920, 960)):
            for a in (home(size), hall('isha', size)): [self.assertEqual(n, a.arch_at(a.arch_centre(n)), (size, n)) for n in a.arches]

@gl
class Looks(unittest.TestCase):
    def test_which_themes_are_painted(self):
        for t, yes in (('colour', True), ('night', True), ('light', False), ('dark', False)): self.assertEqual(yes, home(FULL, theme=t).painted is not None, t)
    def test_a_new_theme_is_a_new_picture(self):
        t = ['colour']; a = home(FULL, theme=lambda: t[0]); one = grid(shown(a)); box = a.box('fajr'); t[0] = 'light'; a.follow_theme(); two = grid(shown(a)); self.assertGreater(apart(one, two), 12); self.assertNotEqual(box, a.box('fajr')); t[0] = 'colour'; self.assertLess(apart(one, grid(shown(a))), 1)
    def test_the_sky_follows_the_sun(self):
        def top(up, morning=0., body=('sun', .5), y=60): a = home(FULL); a.look.up, a.look.morning, a.look.body = up, morning, body; c = QtGui.QColor(shown(a).pixel(620, y)); return c.red(), c.green(), c.blue()
        noon, night = top(45), top(-30, body=('moon', .5)); self.assertGreater(sum(noon), sum(night)*3); self.assertGreater(noon[2], noon[0]); self.assertNotEqual(top(-4, y=560), top(-4, 1., y=560))
        for h in range(-60, 61): a, b = P.sky_at(h*1., 0.), P.sky_at(h+.5, 0.); self.assertLess(max(abs(p-q) for u, v in zip(a[:3], b[:3]) for p, q in zip(u.getRgb(), v.getRgb())), 16, h)      # it never jumps
    def test_the_lamp_of_the_prayer_that_is_due(self):
        a = home(FULL); a.set_sky(True, .5); a.set_labels({}); a.set_lit('asr'); one = shown(a); a.set_lit('isha'); two = shown(a)
        for n, moved in (('fajr', False), ('dhuhr', False), ('asr', True), ('maghrib', False), ('isha', True)): self.assertEqual(moved, apart(spot(one, a.box(n)), spot(two, a.box(n))) > 4, n)
        a.set_lit(None); three = shown(a); r = QtCore.QRectF(150, 140, 110, 90); self.assertGreater(apart(spot(two, r), spot(three, r)), 4)      # and with none due, the minarets
    def test_the_time_is_on_its_sign_and_the_dome_is_left_alone(self):
        a = home(FULL); a.set_dome('12:47'); shown(a); n = a.made; one = a.grab().toImage(); a.set_dome('03:58'); two = a.grab().toImage(); self.assertEqual(n, a.made); sign = QtCore.QRectF(*P.CLOCK); self.assertGreater(apart(spot(one, sign), spot(two, sign)), 3); self.assertEqual(0, apart(grid(one.copy(700, 230, 520, 390)), grid(two.copy(700, 230, 520, 390))))
        for i, b in enumerate(a.arches): self.assertFalse(sign.intersects(a.box(b)), b)
        self.assertLess(sign.bottom(), P.STRIP[0]); self.assertIsNone(hall('asr', FULL).sign()); self.assertIsNone(home(FULL, theme='light').sign()); a.set_dome(''); self.assertIsNone(a.sign())
    def test_a_lamp_for_each_part_prayed(self):
        a = hall('isha', FULL); one = shown(a); a.set_done({0, 4}); two = shown(a)
        for i, n in enumerate(a.arches): r = P.arch_rect(P.bays(a.kinds)[i]); d = apart(spot(one, r), spot(two, r)); self.assertEqual(i in (0, 4), d > 6, (n, d))
    def test_painted_again_only_when_something_has_changed(self):
        a = hall('asr', FULL); shown(a); n = a.made; [a.grab() for _ in range(5)]; self.assertEqual(n, a.made); a.set_done({0}); a.grab(); self.assertEqual(n+1, a.made)
    def test_it_does_not_hold_on_to_the_big_ones(self): shown(hall('isha', FULL)); self.assertFalse({'room', 'room-lit', 'frame-farz', 'front-day'} & set(Painted.get().art))
    def test_every_number_and_kind(self):
        for kinds in list(itertools.combinations_with_replacement(KINDS, 2))+[('nafl',)*8]: a = Arches(kinds); a.resize(960, 540); self.assertFalse(shown(a).isNull())

@gl
class TheWayIn(unittest.TestCase):
    def setUp(self): self.par = QtWidgets.QWidget(); self.par.resize(*FULL); self.stack = QtWidgets.QStackedLayout(self.par); self.home, self.hall = home(FULL), hall('dhuhr', FULL); [self.stack.addWidget(a) for a in (self.home, self.hall)]; self.home.set_dome(''); self.hall.set_dome(''); self.home.set_labels({}); self.par.show(); APP.processEvents()
    def tearDown(self): self.par.close()
    def glide(self, a, name, to=None):
        self.stack.setCurrentWidget(a); APP.processEvents(); g = Glide(a.walk(name, self.par), to); g.hold(Stage.get()); self.addCleanup(g.drop); return g
    def at(self, g, t): return Stage.get().picture(g.at(t), g.look, *FULL)
    def test_it_sets_off_from_the_page_and_comes_to_the_next(self):
        self.home.set_lit('asr'); g = self.glide(self.home, 'asr', self.hall); self.assertLess(apart(grid(self.home.still.toImage(), 48), grid(self.at(g, 0.), 48)), 2.5); self.assertLess(apart(grid(self.hall.still.toImage(), 48), grid(self.at(g, 1.), 48)), 1.5)
    def test_it_sets_off_from_the_hall(self): self.hall.set_labels({}); g = self.glide(self.hall, '2'); self.assertLess(apart(grid(self.hall.still.toImage(), 48), grid(self.at(g, 0.), 48)), 2.5)
    def test_the_edge_of_a_painting_is_never_seen(self):
        screen = QtCore.QRectF(0, 0, 1920, 1080)
        for a, names, wall in ((self.home, self.home.arches, 'base'), (self.hall, self.hall.arches, 'wall')):
            for n in names:
                g = self.glide(a, n, self.hall if a is self.home else None)
                for t in range(0, 101): r = {k: b for k, b, _ in g.at(t/100).places()}; self.assertTrue(r[wall].adjusted(-.5, -.5, .5, .5).contains(screen), (n, t))
    def test_the_hall_is_behind_the_whole_arch(self):
        """Wherever the arch is, what is seen through it is the hall and not the sky."""
        for i, n in enumerate(self.home.arches):
            g = self.glide(self.home, n, self.hall); hole = P.opening(i).boundingRect()
            for t in range(20, 101):
                r = {k: b for k, b, _ in g.at(t/100).places()}; b = r['base']; k = b.width()/1920; seen = QtCore.QRectF(b.left()+hole.left()*k, b.top()+hole.top()*k, hole.width()*k, hole.height()*k).intersected(QtCore.QRectF(0, 0, 1920, 1080)); self.assertTrue(r['hall'].adjusted(-1, -1, 1, 1).contains(seen), (n, t, seen, r['hall']))
    def test_it_only_ever_goes_forward(self):
        for g in (self.glide(self.home, 'isha', self.hall), self.glide(self.hall, '1')):
            w = [[b.width() for _, b, _ in g.at(t/60).places()] for t in range(61)]; [self.assertGreaterEqual(q[-1]+1e-6, p[-1]) for p, q in zip(w, w[1:])]
    def test_a_whole_walk_and_nothing_left_behind(self):
        w = Walk(self.par); done = []; w.finished.connect(lambda: done.append(1))
        for a, n, to in ((self.home, 'fajr', self.hall), (self.hall, '4', None)):
            self.stack.setCurrentWidget(a); APP.processEvents(); plan = a.walk(n, self.par); w.start(plan, to); self.assertIsNotNone(w.glide); g = w.glide; self.assertTrue(until(lambda: w.t > .3)); self.assertTrue(g.held); self.assertTrue(until(lambda: not w.running)); self.assertIsNone(g.held); self.assertIsNone(w.glide)
        self.assertEqual([1, 1], done)
    def test_cut_short(self): w = Walk(self.par); w.start(self.home.walk('isha', self.par), self.hall); until(lambda: w.t > .1); g = w.glide; w.stop(); self.assertIsNone(g.held); self.assertFalse(w.running)
    def test_the_line_themes_still_walk_in_3d(self):
        a = home(FULL, theme='light'); self.stack.addWidget(a); self.stack.setCurrentWidget(a); APP.processEvents(); w = Walk(self.par); w.start(a.walk('asr', self.par)); self.assertIsNone(w.glide); self.assertTrue(until(lambda: w.t > .2)); w.stop()
    def test_the_3d_pages_can_be_had_back(self):
        with mock.patch.object(Arches, 'paintings', False): a = home(FULL); self.assertIsNone(a.painted); self.assertFalse(shown(a).isNull())

if __name__ == '__main__': unittest.main()
