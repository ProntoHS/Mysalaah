"""Harry's paintings of the Qur'an room (3.50).     xvfb-run -a -s "-screen 0 2600x1300x24" python3 -m unittest tests.test_painted_quran"""
import os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_quran as T
from pack_quran import APP, GL, SURAHS, Glide, QuranRoom, Stage, apart, gl, grid, room, tap, until
from salaah.quran_room import painted as P, stage as S, juz as J
from salaah.quran_room.painted import Painted, Move, slot
from salaah.qt import QtCore, QtGui
QPointF, QRectF, QColor = QtCore.QPointF, QtCore.QRectF, QtGui.QColor
FULL = (1920, 1080)

class OnThePaintings:
    """The same tests as of the 3D room, on the painted one."""
    @classmethod
    def setUpClass(c): T.PAINTED = True; Painted.one, Painted.failed = None, False
    @classmethod
    def tearDownClass(c): T.PAINTED = False; Painted.one, Painted.failed = None, False
class PaintedTaps(OnThePaintings, T.Taps):
    def test_the_stand(self):
        for size in (FULL, (1280, 720)):
            r = room(size, place=(36, 12)); k = size[0]/1920
            for x, y in ((960, 850), (760, 780), (1160, 780), (960, 1000), (700, 1040), (1220, 1040)): self.assertEqual(r.hit(QPointF(x*k, y*k)), ('carry',), (x, y))
            for i in range(38): self.assertFalse(any(r.on_stand(QPointF(r.book_box(i).center().x(), y)) for y in (r.book_box(i).top()+4, r.book_box(i).bottom()-14*k)))
@gl
class PaintedMoving(OnThePaintings, T.Moving):
    test_the_words_are_ready_before_it_moves = None
    def setUp(self): Painted.one, Painted.failed = None, False; super().setUp(); self.assertIsNotNone(self.r.painted)
    def test_a_mistake_does_not_close_the_app(self):
        with mock.patch.object(Move, '_volume', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.r.take(9); self.end(); self.assertEqual(self.r.juz, 9)
        Stage.one, Stage.failed = None, False; Glide.direct = True; self.assertIsNotNone(Stage.get())
    def test_nothing_is_kept_when_it_ends(self):
        st = Stage.get(); up, down = [], []; real, drop = st.upload, st.drop
        with mock.patch.object(st, 'upload', lambda *a: (up.append(real(*a)), up[-1])[1]), mock.patch.object(st, 'drop', lambda t: (down.append(t), drop(t))): self.r.take(9); self.end(); self.r.shelve(); self.r.glide.stop(); self.r.open(5, 1); self.end()
        self.assertGreater(len(up), 12); self.assertEqual(sorted(up), sorted(down)); self.assertFalse([n for n in Painted.get().art if n.startswith('spread')])
    def test_it_is_painted_before_it_sets_off(self): self.r.take(9); g = self.r.glide; self.assertTrue(g.running); self.assertIsNone(g.began); m = g.plan['where'](0.)[0]; self.assertIn('words', m.held); self.end(); self.assertIsNone(m.held)
    def test_if_it_cannot_be_painted_the_right_page_is_there_and_the_3d_room_comes_back(self):
        with mock.patch.object(Move, 'layers', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.r.take(9)
        self.assertFalse(self.r.glide.running); self.assertEqual(self.r.juz, 9); self.assertIsNone(self.r.painted); self.assertFalse(self.r.grab().toImage().isNull())

class TheFiles(OnThePaintings, unittest.TestCase):
    def test_all_there(self): p = Painted.get(); self.assertIsNotNone(p); [self.assertFalse(p.image(n).isNull(), n) for n in P.NAMES]
    @gl
    def test_one_missing_and_the_3d_room_comes_back(self):
        Painted.one, Painted.failed = None, False
        with mock.patch.object(P, 'FOLDER', '/nowhere'), mock.patch('sys.stderr'): r = room(); self.assertIsNone(r.painted); self.assertFalse(r.grab().toImage().isNull()); self.assertEqual(r.hit(r.book_box(4).center()), ('surah', 5, 1))
        Painted.one, Painted.failed = None, False
    @gl
    def test_one_that_cannot_be_read(self):
        r = room((960, 540))
        with mock.patch.object(Painted, 'wall', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.assertFalse(r.grab().toImage().isNull())
        self.assertIsNone(r.painted); Painted.one, Painted.failed = None, False
    def test_the_line_themes_keep_the_3d_room(self):
        for t, on in (('colour', True), ('night', True), ('light', False), ('dark', False)): self.assertEqual(room(theme=t).painted is not None, on, t)

@gl
class ThePictures(OnThePaintings, unittest.TestCase):
    def test_every_book_has_its_colour_and_its_words(self):
        for lang in ('en', 'ur'):
            for case in range(3):
                r = room(case=case, lang=lang); im = r.grab().toImage()
                for i in range(38):
                    b = r.book_box(i); c = im.pixelColor(int(b.left()+9), int(b.top()+b.height()*.55)); red = S.kind_of(case, i) == 'b'; self.assertEqual(c.red() > c.green(), red, (case, i, c.name()))
                    pale = sum(im.pixelColor(int(x), int(y)).lightness() > 190 for x in range(int(b.left()+14), int(b.right()-14), 2) for y in range(int(b.top()+b.height()*.44), int(b.top()+b.height()*.86), 2)); self.assertGreater(pale, 25, (lang, case, i))
    def test_the_two_shelves_do_not_overlap(self):
        for case in range(4):
            n = S.row_of(case); l = [slot(case, i) for i in range(S.books(case))]; self.assertTrue(all(abs(a.right()-b.left()) < .01 for a, b in zip(l[:n-1], l[1:n]))); self.assertLess(l[0].bottom(), l[n].top())
    def test_the_ribbon_is_under_the_book_you_are_reading(self):
        def red(r, i): im = r.grab().toImage(); b = slot(r.at, i); return im.pixelColor(int(b.center().x()), int(b.bottom()+9)).red()
        self.assertGreater(red(room(place=(18, 3)), 17), 170); self.assertLess(red(room(place=(18, 3)), 16), 170); self.assertGreater(red(room(place=(18, 3), view='juz'), J.juz_of(18, 3, 'madinah')-1), 170)
    def test_a_book_is_on_the_stand_only_when_there_is_one(self):
        a, b, c = (room(place=p).grab().toImage().pixelColor(800, 850).lightness() for p in (None, (1, 1), (2, 1))); self.assertLess(a, 130); self.assertGreater(b, 190); self.assertGreater(c, 190)
    def test_the_hour(self):
        def of(up, t): r = room(); r.set_sky(up, t); return r.grab().toImage()
        noon, set_, night = of(True, .5), of(True, .999), of(False, .5); sky = lambda im: im.pixelColor(20, 420); self.assertGreater(sky(noon).blue(), 180); self.assertGreater(sky(set_).red(), sky(set_).blue()); self.assertLess(sky(night).lightness(), 90)
        light = lambda im: sum(sum(c) for c in grid(im)); self.assertGreater(light(noon), light(set_)); self.assertGreater(light(set_), light(night)); self.assertGreater(light(night), light(noon)*.5)
    def test_one_bookcase_joins_the_next(self):
        for up, t in ((True, .5), (True, .999)):
            r = room(); r.set_sky(up, t); im = r.wall_picture(0); nx = r.wall_picture(1)
            for y in range(4, 1080, 12): a, b = im.pixelColor(1919, y), nx.pixelColor(0, y); self.assertLess(max(abs(a.red()-b.red()), abs(a.green()-b.green()), abs(a.blue()-b.blue())), 26, y)
    def test_what_is_round_it_stays_clear_of_the_light(self):
        """In the evening no pale edge comes round the stand."""
        r = room(place=(1, 1)); r.set_sky(False, .5); r.dress(); im = Painted.get().stand(r.look, 1920, 1080); self.assertEqual(im.pixelColor(300, 300).alpha(), 0)
        for x in range(480, 1440, 7):
            for y in range(740, 1080, 7):
                c = im.pixel(x, y); v = QtGui.qAlpha(c); self.assertLessEqual(max(QtGui.qRed(c), QtGui.qGreen(c), QtGui.qBlue(c)), 255 if v == 255 else v if v else 0)

@gl
class TheWay(OnThePaintings, unittest.TestCase):
    def plans(self, r): l = []; r._go = lambda kind, secs, where, melt, still, area, painted=None: l.append((kind, secs, where, painted)); r._before = lambda: (r.grab(), QtCore.QRect(0, 0, r.width(), r.height())); return l
    def at(self, p, t): e, l = p[2](t); im = Stage.get().picture(e, l, 960, 540); self.assertIsNotNone(im); return grid(im)
    def test_every_book_leaves_its_own_place_and_ends_with_the_pages_filling_the_screen(self):
        for lang in ('en', 'ur'):
            r = room(lang=lang, place=(1, 5)); pl = self.plans(r)
            for n in (1, 19, 20, 38, 57, 114):
                r.to_the_shelf(); r.open(n, 1); m = pl[-1][3]
                if n == 1 and pl[-1][0] == 'stand': continue
                self.at(pl[-1], .3); case, i = divmod(n-1, 38); self.assertEqual(m.slot, slot(case, i, r.rtl)); self.assertEqual(m.b, case); e = grid(Stage.get().picture(*pl[-1][2](1.), 960, 540)); self.assertGreater(min(sum(c) for c in e), 250, n); m.drop()
    def test_a_far_bookcase_is_walked_to_first(self): r = room(case=0); pl = self.plans(r); r.open(100, 1); m = pl[-1][3]; self.assertEqual((m.a, m.b, list(m.seen)), (0, 2, [0, 1, 2])); self.assertGreater(pl[-1][1], 3.); [self.at(pl[-1], t/12) for t in range(13)]; m.drop()
    def test_the_front_can_be_read_before_it_opens(self):
        r = room(); pl = self.plans(r); r.open(36, 1); m = pl[-1][3]; m.hold(Stage.get()); l = []
        for t in range(101): m.at(t/100); c = [c for n, c, *_ in m.places() if n == 'cover' and _[-1] == (0., 0., 1., 1.)]; c and c[0][1][0]-c[0][0][0] > 440 and l.append(t/100)
        self.assertGreater((l[-1]-l[0])*pl[-1][1], .4); m.drop()
    def test_the_pages_never_jump(self):
        """From one picture to the next no corner goes further than a finger's width."""
        for do in (lambda r: r.open(36, 1), lambda r: r.open(7, 2), lambda r: r.take(12)):
            r = room(place=(7, 2)); pl = self.plans(r); do(r); m = pl[-1][3]; m.hold(Stage.get()); last = {}
            for t in range(0, 401):
                now = {}
                for n, c, solid, _, part in m.at(t/400).places():
                    if n in ('page', 'open', 'spread', 'back') and solid > .5: now[n, part] = c
                for k in set(now) & set(last): far = max(max(abs(a[0]-b[0]), abs(a[1]-b[1])) for a, b in zip(now[k], last[k])); self.assertLess(far, 95 if k[0] == 'spread' else 75, (k, t/400))
                last = now
            m.drop()
    def test_it_begins_and_ends_on_the_still_pictures(self):
        r = room((960, 540), place=(36, 12)); pl = self.plans(r); r.arrows = lambda: {}; seen = lambda: grid(r.grab().toImage())
        for juz in (1, 16, 30): r.view = 'juz'; r.juz = None; shelf = seen(); r.take(juz); self.assertLess(apart(self.at(pl[-1], 0.), shelf), 3); self.assertLess(apart(self.at(pl[-1], 1.), seen()), 4); r.shelve(); self.assertLess(apart(self.at(pl[-1], 1.), shelf), 3)
    def test_the_four_corners(self):
        a = P.PAGES[0]; b = ((0, 0), (300, 20), (280, 400), (-10, 380)); [self.assertAlmostEqual(p, q, 4) for u, v in zip(P.carried(a, a, b), b) for p, q in zip(u, v)]
        for u, v in zip(P.carried(P.corners(P.BOOK), a, a), P.corners(P.BOOK)): [self.assertAlmostEqual(p, q, 3) for p, q in zip(u, v)]
if __name__ == '__main__': unittest.main()
