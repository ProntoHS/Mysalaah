"""Harry's paintings of the study (3.50).     xvfb-run -a -s "-screen 0 2600x1300x24" python3 -m unittest tests.test_painted_study"""
import os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_study as T
from pack_study import APP, GL, Glide, HEADINGS, Stage, apart, gl, grid, room, tap, until
from salaah.hadith_study import painted as P
from salaah.hadith_study.painted import Painted, Move
from salaah.qt import QtCore, QtGui
QPointF, QRectF = QtCore.QPointF, QtCore.QRectF
FULL = (1920, 1080)
def alone(im): return [(QtGui.qRed(c), QtGui.qGreen(c), QtGui.qBlue(c), QtGui.qAlpha(c)) for x in range(0, im.width(), 7) for y in range(0, im.height(), 7) for c in [im.pixel(x, y)]]

class OnThePaintings:
    """The same tests as of the 3D study, on the painted one."""
    @classmethod
    def setUpClass(c): T.PAINTED = True; Painted.one, Painted.failed = None, False
    @classmethod
    def tearDownClass(c): T.PAINTED = False; Painted.one, Painted.failed = None, False
class PaintedTaps(OnThePaintings, T.Taps):
    def test_every_label_can_be_read(self):
        r = room(); self.assertIsNotNone(r.painted); desk = P.desk_rect(0.)
        for i in range(18): b = r.niche_box(i); self.assertTrue(QRectF(0, 0, *FULL).contains(b), i); self.assertFalse(b.intersects(desk), i); self.assertGreater(b.width(), 290); self.assertGreater(b.height(), 260)
        for a in range(18): self.assertFalse(any(r.niche_box(a).adjusted(1, 1, -1, -1).intersects(r.niche_box(b)) for b in range(a)))
@gl
class PaintedMoving(OnThePaintings, T.Moving):
    def setUp(self): Painted.one, Painted.failed = None, False; super().setUp(); self.assertIsNotNone(self.r.painted)
    def test_a_mistake_does_not_close_the_app(self):
        with mock.patch.object(Move, '_desk', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.r.open_heading('purification'); self.end(); self.assertEqual(self.r.cat, 'purification')
        Stage.one, Stage.failed = None, False; Glide.direct = True; self.assertIsNotNone(Stage.get())
    def test_nothing_is_kept_when_it_ends(self):
        st = Stage.get(); up, down = [], []; real, drop = st.upload, st.drop; r = self.r
        with mock.patch.object(st, 'upload', lambda *a: (up.append(real(*a)), up[-1])[1]), mock.patch.object(st, 'drop', lambda t: (down.append(t), drop(t))):
            for act in (lambda: r.open_heading('fasting'), lambda: r.open('fasting1'), r.next, r.go_back): act(); self.end()
            r.go_back(); r.glide.stop()
        self.assertGreater(len(up), 30); self.assertEqual(sorted(up), sorted(down)); self.assertLessEqual(set(Painted.get().art), {'desk'})
    def test_if_it_cannot_be_painted_the_right_page_is_there_and_the_3d_study_comes_back(self):
        with mock.patch.object(Move, 'layers', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.r.open_heading('faith')
        self.assertFalse(self.r.glide.running); self.assertEqual(self.r.cat, 'faith'); self.assertIsNone(self.r.painted); self.assertFalse(self.r.grab().toImage().isNull())

class TheTitles(unittest.TestCase):
    def test_no_word_is_cut_off(self):
        """A word wider than its card is made smaller. Before 3.50, 43 titles in five languages lost their ends."""
        im = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_ARGB32); q = QtGui.QPainter(im); p = T.R.Pen(q, '', '', False); box = QRectF(0, 0, 271, 170)
        for t in ('Understanding is a gift', 'Выравнивайте ряды', 'Compreender é um dom'): p.text(box, t, 44, '#000000', least=13); m = QtGui.QFontMetricsF(q.font()); self.assertLessEqual(max(m.horizontalAdvance(v) for v in t.split()), 271, t); self.assertGreater(q.font().pixelSize(), 26, t)
        p.text(box, 'Two people to envy', 44, '#000000', least=13); self.assertEqual(q.font().pixelSize(), 44); p.text(box, '信仰有许多分支', 44, '#000000', least=13); self.assertEqual(q.font().pixelSize(), 44); q.end()
class TheFiles(OnThePaintings, unittest.TestCase):
    def setUp(self): Painted.one, Painted.failed = None, False
    def test_all_there(self): p = Painted.get(); self.assertIsNotNone(p); [self.assertFalse(p.image(n).isNull(), n) for n in ('cabinet', 'desk', 'floor', *HEADINGS)]; self.assertEqual(set(P.FIT), set(HEADINGS))
    @gl
    def test_one_missing_and_the_3d_study_comes_back(self):
        with mock.patch.object(P, 'FOLDER', '/nowhere'), mock.patch('sys.stderr'): r = room(); self.assertIsNone(r.painted); self.assertFalse(r.grab().toImage().isNull()); self.assertEqual(r.hit(r.niche_box(4).center()), ('heading', 'charity'))
    @gl
    def test_one_that_cannot_be_read(self):
        r = room((960, 540))
        with mock.patch.object(Painted, 'scene', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.assertFalse(r.grab().toImage().isNull())
        self.assertIsNone(r.painted)
    def test_the_line_themes_keep_the_3d_study(self):
        for t, on in (('colour', True), ('night', True), ('light', False), ('dark', False)): self.assertEqual(room(theme=t).painted is not None, on, t)

@gl
class ThePictures(OnThePaintings, unittest.TestCase):
    def test_drawn_again_only_when_something_changes(self):
        r = room((960, 545)); r.grab(); r.grab(); self.assertEqual(r.made, 1); r.set_sky(True, .4); r.grab(); self.assertEqual(r.made, 1, 'the sun is not seen here'); r.cat = 'faith'; r.grab(); r.key = 'faith0'; r.grab(); self.assertEqual(r.made, 2); r.set_sky(False, .5); r.grab(); self.assertEqual(r.made, 3)
    def test_every_thing_stands_in_its_own_arch(self):
        """Inside the gold, and on the sill."""
        p = Painted.get()
        for i, n in enumerate(HEADINGS): im = p.image(n); w, h = im.width()*P.FIT[n], im.height()*P.FIT[n]; self.assertLess(w, 240, n); self.assertLess(h, 182, n); self.assertGreater(max(w/240, h/182), .8, n)
    def test_each_heading_has_a_different_thing_in_each_language(self):
        for lang in ('en', 'ur'):
            r = room(lang=lang); r.dress(); p = Painted.get(); full = p.cabinet(r.look, *FULL)
            for i in range(18): less = p.cabinet(r.look, *FULL, without=i); far = [apart(grid(full.copy(b), 12), grid(less.copy(b), 12)) for j in range(18) for b in [P.cell(j, r.rtl).toRect()]]; self.assertGreater(far[i], 2.5, (lang, i)); self.assertLess(max(v for j, v in enumerate(far) if j != i), .5)
    def test_what_was_taken_is_on_the_desk_and_covers_no_board(self):
        for size in (FULL, (1280, 720)):
            r = room(size); k = size[0]/1920
            for c in HEADINGS: r.cat = c; r.grab(); im, b = r.down; b = QRectF(b.x()*k, b.y()*k, b.width()*k, (b.height()-26)*k); d = r.desk_boards(); self.assertFalse(b.intersects(d['head']) or b.intersects(d['back']), c); self.assertGreater(b.left(), -12*k, c); self.assertTrue(all(b.right()-20*k <= q.left()+1 for q in r.cards()), c)
    def test_the_evening(self):
        def of(up, t, **k): r = room(**k); r.set_sky(up, t); return r.grab().toImage()
        noon, night = of(True, .5), of(False, .5); light = lambda im: sum(sum(c) for c in grid(im)); self.assertGreater(light(noon), light(night)); self.assertGreater(light(night), light(noon)*.55)
        near, far = (night.copy(*b) for b in ((1180, 860, 200, 40), (20, 860, 200, 40))); self.assertGreater(light(near), light(far)*1.3)
    def test_no_pale_edge_comes_round_the_desk_or_what_stands_on_it(self):
        r = room(); r.set_sky(False, .5); r.dress(); p = Painted.get()
        for im in (p.desk(r.look, 1200, 0.), p.set_down(r.look, 'character', *FULL)[0]): self.assertTrue(all(max(c[:3]) <= 255 if c[3] == 255 else max(c[:3]) <= 255 and (c[3] or max(c[:3]) == 0) for c in alone(im)))
        im = p.desk(r.look, 1200, 0.); day = room(); day.set_sky(True, .5); day.dress(); a = p.desk(day.look, 1200, 0.); self.assertEqual([c[3] for c in alone(im)], [c[3] for c in alone(a)])

@gl
class TheWay(OnThePaintings, unittest.TestCase):
    def plans(self, r): l = []; r._go = lambda kind, secs, where, melt, still, area, painted=None: l.append((kind, secs, where, painted)); r._before = lambda: (r.grab(), QtCore.QRect(0, 0, r.width(), r.height())); return l
    def at(self, p, t): e, l = p[2](t); im = Stage.get().picture(e, l, 960, 540); self.assertIsNotNone(im); return grid(im)
    def test_every_heading_begins_and_ends_on_the_still_pictures(self):
        for lang in ('en', 'ur'):
            r = room((960, 540), lang=lang); pl = self.plans(r); home = grid(r.grab().toImage()); r.desk_boards_ = None
            for c in HEADINGS[::5]:
                r.open_heading(c); boards = r.desk_boards; part = lambda g: [v for i, v in enumerate(g) if i % 24 >= 7]; seen = part(grid(r.grab().toImage())); self.assertLess(apart(self.at(pl[-1], 0.), home), 3, c); self.assertLess(apart(part(self.at(pl[-1], 1.)), seen), 4, c); pl[-1][3].drop()
                k = r.sayings.under(c)[0]; r.open(k); self.assertLess(apart(part(self.at(pl[-1], 0.)), seen), 4, c); self.assertLess(apart(self.at(pl[-1], 1.), grid(r.grab().toImage())), 4, c); pl[-1][3].drop(); r.lay_down(); self.assertLess(apart(part(self.at(pl[-1], 1.)), seen), 4, c); pl[-1][3].drop()
                r.put_away(); self.assertLess(apart(self.at(pl[-1], 1.), home), 3, c); pl[-1][3].drop()
    def test_nothing_jumps_and_no_gap_shows(self):
        r = room(); pl = self.plans(r)
        for c in ('faith', 'health', 'hajj', 'marriage'):
            r.to_the_room(); r.open_heading(c); m = pl[-1][3]; m.hold(Stage.get()); last = {}
            for t in range(0, 401):
                now = {n: q for n, q, solid, *_ in m.at(t/400).places() if solid > .5 and n != 'shade'}; wall, floor, desk = now['wall'], now['floor'], now['desk']; self.assertLessEqual(wall.left(), .01); self.assertGreaterEqual(wall.right(), 1919.99); self.assertLessEqual(wall.top(), .01); self.assertGreaterEqual(max(floor.bottom(), 0), 1079, t); self.assertLessEqual(desk.top(), 1080)
                for n in set(now) & set(last): a, b = now[n].center(), last[n].center(); self.assertLess(max(abs(a.x()-b.x()), abs(a.y()-b.y())), 30, (c, n, t))
                last = now
            m.drop()
    def test_the_sheet_beside_this_one_comes_from_its_own_side(self):
        for lang, way in (('en', 1), ('ur', -1)):
            r = room(lang=lang); r.open_heading('fasting'); r.open('fasting0'); pl = self.plans(r); self.assertTrue(r.next()); m = pl[-1][3]; m.hold(Stage.get()); a = {n: q for n, q, *_ in m.at(0.).places()}; self.assertGreater(way*(a['leaf1'].x()-a['leaf0'].x()), 1500); m.drop()
if __name__ == '__main__': unittest.main()
