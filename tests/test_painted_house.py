"""Harry's paintings of the street of du'as (3.51).     xvfb-run -a -s "-screen 0 2600x1300x24" python3 -m unittest tests.test_painted_house"""
import os, sys, unittest
from unittest import mock
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_house as T
from pack_house import APP, GL, Glide, KINDS, Stage, STOP, STOPS, apart, gl, grid, load_words, room, tap, until
from salaah.dua_house import painted as P
from salaah.dua_house.painted import Painted, Move
from salaah.qt import QtCore, QtGui
QPointF, QRectF = QtCore.QPointF, QtCore.QRectF
FULL = (1920, 1080)

class OnThePaintings:
    """The same tests as of the 3D street, on the painted one."""
    @classmethod
    def setUpClass(c): T.PAINTED = True; Painted.one, Painted.failed = None, False
    @classmethod
    def tearDownClass(c): T.PAINTED = False; Painted.one, Painted.failed = None, False
class PaintedSound(OnThePaintings, T.Sound): pass
class PaintedTaps(OnThePaintings, T.Taps):
    def test_the_names_have_room_in_every_language(self):
        for lang in ('en', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh'):
            for side in (True, False):
                r = room(lang=lang, side=side, names=load_words(lang)['names']); self.assertIsNotNone(r.painted)
                for i, part in enumerate(STOPS):
                    r.stop = i; l = [(k, r.label_box(k)) for k in part]+[('close', r.close_box())]+list(r.arrows().items())+([(f'dot{n}', b.adjusted(-3, -3, 3, 3)) for n, b in enumerate(r.dots())] if side else [('now', r.now_box())])
                    for j, (k, a) in enumerate(l): self.assertTrue(QRectF(0, 0, *FULL).contains(a), (lang, k)); [self.assertFalse(a.intersects(b), (lang, side, k, n)) for n, b in l[:j]]
    def test_what_you_touch_is_what_you_see(self):
        """The middle of what each place shows is that place, wherever you stand to see it."""
        r = room()
        for k in KINDS:
            r.stop = STOP[k]; x, y, _ = P.AT[k]; b = P.across(P.home(r.stop), (x-9, y-9, x+9, y+9)); self.assertEqual(r.hit(b.center()), ('place', k))
@gl
class PaintedMoving(OnThePaintings, T.Moving):
    def setUp(self): Painted.one, Painted.failed = None, False; super().setUp(); self.assertIsNotNone(self.r.painted)
    def test_a_mistake_does_not_close_the_app(self):
        with mock.patch.object(Move, '_in', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.r.go_in('food'); self.end(); self.assertEqual(self.r.kind, 'food')
        Stage.one, Stage.failed = None, False; Glide.direct = True; self.assertIsNotNone(Stage.get())
    def test_nothing_is_kept_when_it_ends(self):
        st = Stage.get(); up, down = [], []; real, drop = st.upload, st.drop; r = self.r
        with mock.patch.object(st, 'upload', lambda *a: (up.append(real(*a)), up[-1])[1]), mock.patch.object(st, 'drop', lambda t: (down.append(t), drop(t))):
            for act in (lambda: r.go_in('sleep'), lambda: r.open('sleep1'), r.next, r.go_back, lambda: r.go_in('mosque'), r.go_back, r.before): act(); self.end()
            r.go_in('food'); r.glide.stop()
        self.assertGreater(len(up), 50); self.assertEqual(sorted(up), sorted(down)); self.assertLessEqual(len(Painted.get().lit), 6)
    def test_if_it_cannot_be_painted_the_right_page_is_there_and_the_3d_street_comes_back(self):
        r = self.r; r.kind = 'sleep'
        with mock.patch.object(Move, 'layers', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): r.open('sleep1', True)
        self.assertFalse(r.glide.running); self.assertEqual(r.key, 'sleep1'); self.assertTrue(r.voice.busy, 'what was asked for is still said'); self.assertEqual(sum(l[0] == 'play' for l in self.f.log), 1); self.assertIsNone(r.painted); self.assertFalse(r.grab().toImage().isNull())

class WhenTheyAreNotThere(OnThePaintings, unittest.TestCase):
    def setUp(self): Painted.one, Painted.failed = None, False
    def test_a_missing_picture(self):
        with mock.patch.object(P, 'FOLDER', '/nowhere'), mock.patch('sys.stderr'): r = room(); self.assertIsNone(r.painted); self.assertFalse(r.grab().toImage().isNull()); self.assertEqual(r.hit(r.tap_box('food').center()), ('place', 'food'))
    @gl
    def test_one_that_cannot_be_read(self):
        r = room((960, 540))
        with mock.patch.object(Painted, 'scene', side_effect=RuntimeError('broken')), mock.patch('sys.stderr'): self.assertFalse(r.grab().toImage().isNull())
        self.assertIsNone(r.painted)
    def test_the_line_themes_keep_the_3d_street(self):
        for t, on in (('colour', True), ('night', True), ('light', False), ('dark', False)): self.assertEqual(room(theme=t).painted is not None, on, t)

@gl
class ThePictures(OnThePaintings, unittest.TestCase):
    def test_drawn_again_only_when_something_changes(self):
        r = room((960, 545)); r.grab(); r.grab(); self.assertEqual(r.made, 1); r.kind = 'food'; r.grab(); self.assertEqual(r.made, 2); r.key = 'food0'; r.grab(); r.now_kind = 'sleep'; r.grab(); self.assertEqual(r.made, 2); r.set_sky(False, .5); r.grab(); self.assertEqual(r.made, 3)
    def test_a_word_is_painted_as_the_whole_page_would_be(self): T.Pictures.test_a_word_is_painted_as_the_whole_page_would_be(self)
    def test_it_grows_dark_behind_a_du_a(self):
        r = room(); r.kind = 'food'; a = r.grab().toImage().copy(0, 300, 30, 300); r.key = 'food0'; b = r.grab().toImage().copy(0, 300, 30, 300); light = lambda im: sum(sum(c) for c in grid(im)); self.assertAlmostEqual(light(b)/light(a), .5, delta=.03)
    def test_the_evening(self):
        """Dark outside, and the lamps lit in the rooms."""
        def of(up, t): r = room(); r.stop = 0; r.set_sky(up, t); return r.grab().toImage()
        light = lambda im, b: sum(sum(c) for c in grid(im.copy(*b), 12)); noon, night = of(True, .5), of(False, .5); garden, bedroom = (420, 190, 90, 90), (660, 470, 90, 40); self.assertLess(light(night, garden), light(noon, garden)*.5); self.assertGreater(light(night, bedroom), light(noon, bedroom)*.5)
    def test_the_sky_is_seen_through_the_windows(self):
        for kind, u in (('waking', (1120, 760, 1150, 840)), ('food', (3600, 760, 3680, 860))):
            r = room(); r.kind = kind; box = P.across(P.view_of(kind), u).toRect(); seen = []
            for up, t in ((True, .5), (False, .5)): r.set_sky(up, t); sky = Painted.get().sky(r.look, *FULL); seen.append(grid(r.grab().toImage().copy(box), 8)); self.assertLess(apart(seen[-1], grid(sky.copy(box), 8)), 6, kind)
            self.assertGreater(apart(*seen), 60)
    def test_each_place_is_whole_and_clear_of_the_boards(self):
        """The street has been painted as far as any view reaches; and what you came to see is not behind a card."""
        for rtl in (False, True):
            r = room(lang='ur' if rtl else 'en')
            for k in KINDS:
                x, y, w = P.view_of(k, rtl); self.assertGreaterEqual(x, P.LEFT, k); self.assertLessEqual(x+w, P.RIGHT, k); self.assertGreaterEqual(y, 0); self.assertLessEqual(y+w*9/16, P.HIGH+.01, k); r.kind = k; m = P.across((x, y, w), (P.AT[k][0]-1, P.AT[k][1]-1, P.AT[k][0]+1, P.AT[k][1]+1)).center(); self.assertFalse(any(b.contains(m) for b in (*r.cards(), *r.boards().values())), k)
    def test_the_finer_picture_lies_exactly_on_the_other(self):
        r = room(); r.set_sky(True, .5); r.dress(); p = Painted.get()
        for k in KINDS:
            with mock.patch.object(Painted, 'faded', staticmethod(lambda im: P.Painted.blank(8, 8))): rough = p.scene(r.look, 960, 540, k)
            self.assertLess(apart(grid(rough, 60), grid(p.scene(r.look, 960, 540, k), 60)), 2.2, k)

@gl
class TheWay(OnThePaintings, unittest.TestCase):
    def plans(self, r): l = []; r._go = lambda kind, secs, where, melt, still, area, painted=None: l.append((kind, secs, where, painted)); r._before = lambda: (r.grab(), QtCore.QRect(0, 0, r.width(), r.height())); return l
    def at(self, p, t): e, l = p[2](t); im = Stage.get().picture(e, l, 960, 540); self.assertIsNotNone(im); return im
    def test_every_place_begins_and_ends_on_the_still_pictures(self):
        for lang in ('en', 'ur'):
            r = room((960, 540), lang=lang, close=False); pl = self.plans(r); r.arrows = lambda: {}; r.dots = lambda: []; r.board = lambda *a: None; name = r.name; far = lambda t: apart(grid(self.at(pl[-1], t)), grid(r.grab().toImage())); boards = lambda im: [grid(im.copy(b.toRect())) for b in r.cards()]+[grid(im.copy(300, 130, 100, 300))]
            for c in KINDS:
                r.stop = STOP[c]; home = grid(r.grab().toImage()); r.go_in(c); self.assertLess(apart(grid(self.at(pl[-1], 0.)), home), 2.5, c); page = r.grab().toImage(); [self.assertLess(apart(a, b), 7, (c, i)) for i, (a, b) in enumerate(zip(boards(self.at(pl[-1], 1.)), boards(page)))]; pl[-1][3].drop()
                k = r.duas.under(c)[1]; r.open(k); [self.assertLess(apart(a, b), 7, c) for a, b in zip(boards(self.at(pl[-1], 0.)), boards(page))]; self.assertLess(far(1.), 5, c); pl[-1][3].drop(); r.lay_down(); [self.assertLess(apart(a, b), 7, c) for a, b in zip(boards(self.at(pl[-1], 1.)), boards(page))]; pl[-1][3].drop(); r.go_out(); self.assertLess(apart(grid(self.at(pl[-1], 1.)), home), 2.5, c); pl[-1][3].drop()
            r.stop = 0; r.walk(1); self.assertLess(far(1.), 2.5); pl[-1][3].drop()
    def test_nothing_jumps_and_no_gap_shows(self):
        r = room(); pl = self.plans(r); ways = [('food', None), ('mosque', 'protection'), ('protection', 'mosque'), ('health', 'evening'), ('knowledge', 'travel')]
        for a, b in ways:
            r.to_the_street(); r.stop = STOP[a]; r.go_in(a); b and r.go_in(b); m = pl[-1][3]; m.hold(Stage.get()); last = None
            for t in range(0, 401):
                l = m.at(t/400).places(); s = [q for n, q, _ in l if n.startswith('street')]; self.assertLessEqual(s[0].left(), .01); self.assertGreaterEqual(s[-1].right(), 1919.9); self.assertTrue(all(q.top() <= .01 and q.bottom() >= 1079.9 for q in s)); self.assertTrue(all(p.right() >= q.left() for p, q in zip(s, s[1:])))
                cx, k = s[0].left(), s[0].width(); i = next(n for n, *_ in l if n.startswith('street')); now = i, cx, k
                if last and last[0] == i: self.assertLess(abs(last[1]-cx), 60, (a, b, t)); self.assertLess(abs(last[2]/k-1), .02)
                last = now
            for p in pl: p[3].drop()
    def test_the_sheet_beside_this_one_comes_from_its_own_side(self):
        for lang, way in (('en', 1), ('ur', -1)):
            r = room(lang=lang); r.kind = 'food'; r.key = 'food0'; pl = self.plans(r); self.assertTrue(r.next()); m = pl[-1][3]; m.hold(Stage.get()); a = {n: q for n, q, _ in m.at(0.).places()}; self.assertGreater(way*(a['leaf1'].x()-a['leaf0'].x()), 1500); m.drop()
if __name__ == '__main__': unittest.main()
