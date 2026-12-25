"""The tests the living_jigsaws pack came with (3.37), pointed at salaah/living_jigsaws. tests/test_ui.py runs them."""
import json, math, os, random, sys, tempfile, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QImage, QColor = QtGui.QImage, QtGui.QColor
QApplication, QWidget = QtWidgets.QApplication, QtWidgets.QWidget
from salaah.living_jigsaws import view as V, sound as S, side as P, game as G, pattern, load_words, LivingJigsaws
APP = QApplication.instance() or QApplication([])
B = V.ASSETS

def read(f):
    with open(os.path.join(B, 'strings', f), encoding='utf-8') as h: return json.load(h)
def game(size=24, turned=False, seed=1, mode='living', picture='harbour'): g = G.Game(); g.new(mode, picture, size, turned, random.Random(seed)); return g
def view(mode='living', picture='harbour', size=12, turned=False, seed=1):
    v = V.JigsawView(load_words('en')); v.heard = []; v.over_ = []; v.q = []; v.chimed.connect(v.heard.append); v.ended.connect(lambda: v.over_.append(1)); v.quarterDone.connect(v.q.append); v.play(mode, picture, size, turned, random.Random(seed)); v.step(.01); return v
def at(v, i): x, y, h = v._board(); a, b = v.game.home(i); return x+a*h, y+b*h
def run(v, secs):
    for _ in range(int(secs/.05)): v.step(.05)

class Rules(unittest.TestCase):
    def test_neighbours_always_fit(self):
        for size in G.SIZES:
            g = game(size)
            for i, p in enumerate(g.pieces):
                t = g.tabs(i); self.assertEqual([k == 0 for k in t], [p.r == 0, p.c == g.cols-1, p.r == g.rows-1, p.c == 0])
                for a, b, n in ((1, 3, i+1), (2, 0, i+g.cols)):
                    if t[a]: o = g.tabs(n)[b]; self.assertEqual(o[0], -t[a][0]); self.assertAlmostEqual(o[1], 1-t[a][1]); self.assertEqual(o[2], t[a][2])
            self.assertEqual(sorted(g.shelf), list(range(size)))
    def test_the_outlines_really_meet(self):
        v = view(size=24); g = v.game; k = 900
        for i, p in enumerate(g.pieces):
            if p.c+1 < g.cols:
                a = v.outline(i, (p.c+.5)*g.cw*k, (p.r+.5)*g.ch*k, k); b = v.outline(i+1, (p.c+1.5)*g.cw*k, (p.r+.5)*g.ch*k, k); both = a.intersected(b).boundingRect(); area = sum(1 for x in range(int((p.c+.7)*g.cw*k), int((p.c+1.3)*g.cw*k), 5) for y in range(int(p.r*g.ch*k)+3, int((p.r+1)*g.ch*k)-3, 5) if a.contains(V.QtCore.QPointF(x, y)) == b.contains(V.QtCore.QPointF(x, y))); self.assertLess(area, 12, i)
    def test_a_piece_snaps_only_near_its_place(self):
        g = game(); hx, hy = g.home(7); near = G.NEAR*min(g.cw, g.ch)
        for d, ok in ((near*.9, 'fixed'), (near*1.2, '')): g = game(); g.lift(7); g.move(7, hx+d, hy); self.assertEqual(g.drop(7), ok); self.assertEqual(g.pieces[7].at == 'f', bool(ok))
        g.lift(8); self.assertFalse(game().put_back(3))
    def test_a_turned_piece_has_to_be_turned_first(self):
        g = game(turned=True); i = next(k for k, p in enumerate(g.pieces) if p.rot == 1); g.lift(i); g.move(i, *g.home(i)); self.assertEqual(g.drop(i), ''); [g.turn(i) for _ in range(3)]; self.assertEqual(g.pieces[i].rot, 0); self.assertEqual(g.drop(i), 'fixed'); self.assertFalse(game().turn(0))
    def test_loose_pieces_join_and_move_together(self):
        for rot in range(4):
            g = game(48, turned=True); a, b, c = 10, 11, 10+g.cols
            for k in (a, b, c): g.lift(k); g.pieces[k].rot = rot
            g.move(a, .7, .5); dx, dy = g._spin(g.cw, 0, rot); g.move(b, .7+dx+.01, .5+dy-.01); self.assertEqual(g.drop(b), 'joined'); dx, dy = g._spin(0, g.ch, rot); g.move(c, .7+dx, .5+dy+.012); self.assertEqual(g.drop(c), 'joined'); self.assertEqual(sorted(g.group(a)), [a, b, c]); x = g.pieces[c].x; g.move(a, g.pieces[a].x+.1, g.pieces[a].y); self.assertAlmostEqual(g.pieces[c].x, x+.1)
            for _ in range((4-rot) % 4): g.turn(a)
            g.move(a, *g.home(a)); self.assertAlmostEqual(g.pieces[c].y, g.home(c)[1], 2); self.assertEqual(g.drop(a), 'fixed'); self.assertEqual(g.fixed, 3); self.assertFalse(g.put_back(a))
    def test_pieces_stay_on_the_table(self):
        g = game()
        for x, y in ((9, 9), (-9, -9), (.8, 50)): g.lift(3) if g.pieces[3].at == 's' else 0; g.move(3, x, y); g.drop(3); p = g.pieces[3]; self.assertTrue(G.EDGE[0]-1e-9 <= p.x <= G.EDGE[1]+1e-9 and G.EDGE[2]-1e-9 <= p.y <= G.EDGE[3]+1e-9); self.assertTrue(G.Game().load(json.loads(json.dumps(g.dump())), 0))
    def test_tapping_the_right_space_is_near_enough(self): g = game(12); hx, hy = g.home(5); self.assertEqual(g.place(5, hx+g.cw*.45, hy-g.ch*.45), 'fixed'); self.assertEqual(g.place(6, *g.home(1)), ''); self.assertEqual(g.pieces[6].at, 'l')
    def test_look_alike_pieces_have_different_shapes(self):
        self.assertEqual(set(G.ALIKE), set(G.SCENES)); self.assertGreater(len(G.ALIKE['arafah']['96']), 100)
        for n in G.SCENES:
            for size in G.SIZES:
                for turned in (False, True):
                    for seed in range(3): self.assertLessEqual(game(size, turned, seed, 'living', n).twins(), 0, (n, size, turned, seed))
    def test_edges_first(self):
        g = game(48); g.only_edges = True; self.assertEqual(len(g.on_shelf), 24)
        for i in list(g.on_shelf): g.lift(i); g._fix([i])
        self.assertEqual(len(g.on_shelf), 24); self.assertTrue(all(not g.is_edge(i) for i in g.on_shelf))
    def test_quarters(self):
        for size in G.SIZES: g = game(size); n = [sum(g.quarter(i) == q for i in range(size)) for q in range(4)]; self.assertEqual(sum(n), size); self.assertTrue(min(n) >= 2, n); [g._fix([i]) for i in range(size) if g.quarter(i) == 2]; self.assertEqual(g.quarters, [2])
    def test_saved_puzzles(self):
        for mode, pic in (('living', 'haram'), ('pattern', ''), ('day', 'earth'), ('living', 'painting:1')):
            a = game(24, True, 9, mode, pic); a.place(3, *a.home(3)); a.place(4, .3, .8); a.help(5); d = json.loads(json.dumps(a.dump())); b = G.Game(); self.assertTrue(b.load(d, 2)); self.assertEqual(b.dump(), a.dump()); self.assertEqual([b.tabs(i) for i in range(24)], [a.tabs(i) for i in range(24)])
            for bad in ({}, None, 5, {'mode': 'x'}, dict(d, size=25), dict(d, picture='x'), dict(d, pieces=[]), dict(d, pieces=[['q', 0, 0, 0, 0]]*24), dict(d, pieces=[['l', 99, 0, 0, 0]]*24), dict(d, shelf=[]), dict(d, seed='1'), dict(d, helps=-1)): self.assertFalse(b.load(bad, 2)); self.assertEqual(b.mode, '')
        self.assertFalse(G.Game().load(game(12, picture='painting:1').dump(), 1))

class Playing(unittest.TestCase):
    def finish(self, v): self.assertTrue(v.game.done); self.assertEqual(v.heard[-1], 'done'); run(v, 3.3); self.assertEqual(v.over_, [1]); run(v, 40); self.assertTrue(v.alive)
    def test_every_puzzle_can_be_finished_by_tapping(self):
        for mode, pic in [('living', p) for p in G.SCENES]+[('pattern', ''), ('day', 'bridge')]:
            v = view(mode, pic, 12); self.assertEqual(v.scene, pic)
            while not v.game.done: i = v.game.on_shelf[0]; v._show(i); v.tap(*v._on_row(0)[:2] if False else v._seen(i)[:2]); self.assertEqual(v.chosen, i); v.tap(*at(v, i)); self.assertEqual(v.game.pieces[i].at, 'f'); run(v, .4)
            self.assertEqual(sorted(v.q), [0, 1, 2, 3]); self.finish(v); self.assertEqual(v.scene, pic or 'dome')
    def test_with_turned_pieces(self):
        v = view('living', 'haram', 24, True, 3)
        while not v.game.done:
            i = v.game.on_shelf[0]; v.tap(*v._seen(i)[:2])
            while v.game.pieces[i].rot: v.tap(*v._seen(i)[:2])
            v.tap(*at(v, i)); self.assertEqual(v.game.pieces[i].at, 'f'); run(v, .3)
        self.finish(v)
    def test_every_piece_on_the_shelf_can_be_reached(self):
        for size in G.SIZES:
            v = view(size=size); a, b = v._row()[2:]
            for i in v.game.on_shelf: v._show(i); x, y, z = v._seen(i); self.assertTrue(a < x < b and y > v._shelf()); self.assertEqual(v._find(x, y), i); self.assertEqual(v._button(x, y), '')
    def test_a_slanting_drag_off_the_shelf_lifts_the_piece(self):
        QPointF, QEvent = QtCore.QPointF, QtCore.QEvent
        QMouseEvent = QtGui.QMouseEvent
        v = view(size=24); v.resize(int(v.pw), int(v.ph)); r = v.pw/v.width(); L = Qt.MouseButton.LeftButton; T = QEvent.Type
        def m(kind, x, y):
            p = QPointF(x/r, y/r); e = QMouseEvent(kind, p, p, L, L, Qt.KeyboardModifier.NoModifier); {T.MouseButtonPress: v.mousePressEvent, T.MouseMove: v.mouseMoveEvent, T.MouseButtonRelease: v.mouseReleaseEvent}[kind](e)
        for i in v.game.on_shelf[:4]:
            v._show(i); x, y = v._seen(i)[:2]; X, Y = at(v, i); m(T.MouseButtonPress, x, y)
            for k in range(1, 6): m(T.MouseMove, x+(1 if X > x else -1)*30*k, y-2*k)
            self.assertIsNone(v.held); m(T.MouseMove, X, Y); self.assertEqual(v.held, i); m(T.MouseButtonRelease, X, Y); self.assertEqual(v.game.pieces[i].at, 'f')
    def test_help(self): v = view(size=24); v.help(); i = v.chosen; self.assertEqual((v.where[0], v.game.helps), (i, 1)); v.tap(*at(v, i)); self.assertEqual(v.game.pieces[i].at, 'f'); self.assertIsNone(v.where)
    def test_a_loose_piece_stays_under_the_finger(self):
        v = view(size=24); g = v.game; g.lift(9); g.move(9, .3, .3); x, y, h = v._board(); X, Y = x+.32*h, y+.29*h; v.press = [X, Y, 0, 9, '', 0, 0]; v._grab(9, X+60, Y+30); self.assertAlmostEqual(g.pieces[9].x, .3+60/h, 6); self.assertAlmostEqual(g.pieces[9].y, .3+30/h, 6)
    def test_a_space_covered_by_a_loose_piece_can_still_be_tapped(self):
        v = view(size=24); g = v.game; a, b = 9, 14; hx, hy = g.home(a); g.lift(a); g.move(a, hx-g.cw*.4, hy); v.chosen = a; v.tap(*at(v, a)); self.assertEqual(g.pieces[a].at, 'f')
        a = 10; g.lift(b); g.move(b, *g.home(a)); v.chosen = a; v.tap(*at(v, a)); self.assertEqual((v.chosen, g.pieces[a].at), (b, 's')); v.chosen = a; v.help(); v.tap(*at(v, a)); self.assertEqual(g.pieces[a].at, 'f')
    def test_the_day_goes_by(self):
        v = view('day', 'harbour', 12); ups = [v.sunlight('harbour')[0]]
        for i in range(12): v._note(); v.game.lift(i); v.game._fix([i]); v._result(i, 'fixed'); run(v, 12 if i < 11 else 2.5); ups.append(v.sunlight('harbour')[0])
        self.assertLess(ups[0], 0); self.assertGreater(max(ups), 45); self.assertLess(ups[-1], -8); k = ups.index(max(ups)); self.assertEqual(ups[:k+1], sorted(ups[:k+1])); self.assertEqual(ups[k:], sorted(ups[k:], reverse=True))
    def test_the_same_picture_when_it_comes_alive(self):
        for n in G.SCENES: v = view('living', n); v.camera(n, 1.6); a = (v.eye, v.fwd); v.alive = True; v.camera(n, 1.6); [self.assertLess(math.dist(p, q), .02, n) for p, q in zip(a, (v.eye, v.fwd))]
    def test_nothing_happens_before_a_puzzle_is_chosen(self): v = view(); v.menu(); v.tap(400, 300); v.help(); self.assertEqual(v.heard, []); run(v, 100); self.assertIn(v.scene, G.SCENES)
    def test_the_two_screens_together(self):
        g = LivingJigsaws(); saved = []; g.progressChanged.connect(saved.append); g.side._pick('day'); g.side._set(picture='mosque', size=48, turned=True); g.side.resize(600, 1024); g.side.grab(); g.side.buttons[-1][1](); q = g.view.game; self.assertEqual((q.mode, q.picture, q.size, q.turned, g.side.page), ('day', 'mosque', 48, True, 'game')); q.pieces[4].rot = 0; g.view._note(); q.place(4, *q.home(4)); g.view._result(4, 'fixed'); g._save()
        h = LivingJigsaws(progress=json.loads(json.dumps(saved[-1]))); self.assertTrue(h._can_go_on()); h.play('on'); self.assertEqual((h.view.game.fixed, h.view.game.picture), (1, 'mosque')); self.assertFalse(LivingJigsaws(progress={'game': {'mode': 'broken'}})._can_go_on())
    def test_paintings(self):
        with tempfile.TemporaryDirectory() as t:
            f = []
            for i in range(8): im = QImage(1600, 900, QImage.Format.Format_RGB32); im.fill(QColor(20*i, 90, 120)); f.append((os.path.join(t, '%d.png' % i), 'Picture %d' % i)); im.save(f[-1][0])
            g = LivingJigsaws(paintings=f+[('/nowhere.png', 'x')]); self.assertEqual(len(g.view.paintings), 8); s = g.side; s.resize(600, 1024); s._pick('living'); s.grab(); s.buttons[1][1](); self.assertEqual(s.picture, 'painting:0'); s.grab(); s._set(sheet=1); s.grab(); g.play('living', 'painting:7', 12); self.assertEqual(g.view.scene, ''); im = g.view.still_picture(); self.assertEqual((im.width(), im.height()), (1600, 1000)); s.grab(); self.assertEqual(s.name('painting:7'), 'Picture 7'); s._pick('day'); self.assertIn(s.picture, G.SCENES)
    def test_every_page_of_the_small_screen(self):
        for lang in ('en', 'ar'):
            for theme in P.THEMES:
                g = LivingJigsaws(lang, theme); s = g.side; s.resize(600, 1024); s.show_menu(False); s.grab(); self.assertEqual(len(s.buttons), 3)
                for mode in G.MODES:
                    s._pick(mode); s.grab(); self.assertEqual(len(s.buttons), 7 if mode == 'pattern' else 13); g.play(mode, 'earth', 12); q = g.view.game
                    for i in range(12): s.grab(); self.assertEqual(len(s.buttons), 2); g.view._note(); q.lift(i); q._fix([i]); g.view._result(i, 'fixed')
                    self.assertEqual(s.fact, 3); s.show_end(); s.grab()
    def test_a_lent_panel_is_not_hidden(self): g = LivingJigsaws(); home = QWidget(); g.side.setParent(home); g.side.show(); g.close(); self.assertFalse(g.side.isHidden())

class Patterns(unittest.TestCase):
    def test_a_new_one_every_time_and_the_same_one_again(self):
        small = lambda n: pattern.draw(n, 320, 200); a = [small(n) for n in range(1, 9)]; self.assertEqual(a[0], small(1)); self.assertEqual(sum(a[i] == a[j] for i in range(8) for j in range(i)), 0)
    def test_no_two_pieces_of_a_pattern_look_the_same(self):
        for n in range(1, 13):
            im = pattern.draw(n, 480, 300); w, h = 40, 37; cells = [[(im.pixelColor(c*w+x, r*h+y).getRgb()[:3]) for x in range(2, w, 6) for y in range(2, h, 6)] for r in range(8) for c in range(12)]
            for i in range(96):
                for j in range(i): self.assertGreater(sum(abs(p-q) for a, b in zip(cells[i], cells[j]) for p, q in zip(a, b))/len(cells[i])/3, 2, (n, i, j))

class Words(unittest.TestCase):
    def test_every_language_is_complete(self):
        en = read('en.json'); self.assertEqual(set(en['scenes']), set(G.SCENES) | {'pattern', 'painting'}); self.assertEqual(set(en['modes']), set(G.MODES)); self.assertTrue(all(len(q['facts']) == 4 for q in en['scenes'].values()))
        def same(a, b, at):
            self.assertEqual(type(a), type(b), at)
            if isinstance(a, dict): self.assertEqual(set(a), set(b), at); [same(a[k], b[k], at+'/'+k) for k in a]
            elif isinstance(a, list): self.assertEqual(len(a), len(b), at); [same(x, y, at) for x, y in zip(a, b)]
            else: self.assertTrue(b.strip(), at); [self.assertEqual(k in a, k in b, at) for k in ('{n}', '{total}')]
        for f in os.listdir(os.path.join(B, 'strings')): same(en, read(f), f)
    def test_every_file_is_there(self):
        for k in V.TEX: self.assertTrue(os.path.exists(os.path.join(B, 'data', k+'.png')), k)
        for n in V.SCENE: self.assertTrue(os.path.exists(os.path.join(B, 'data', n+'.bin')), n); last = max(q['first']+q['n'] for l in V.WORLDS[n]['parts'].values() for q in l); self.assertEqual(os.path.getsize(os.path.join(B, 'data', n+'.bin')), last*28)
        for n in G.SCENES: self.assertTrue(os.path.exists(os.path.join(B, 'pictures', n+'.jpg')), n)
        for k in S.BACKGROUND+('lift', 'click', 'join', 'turn', 'lamp', 'done'): self.assertTrue(os.path.exists(os.path.join(S.SOUNDS, k+'.mp3')), k)
    def test_sounds_suit_the_picture(self): self.assertEqual((S.levels('haram', 30)['sea'], S.levels('harbour', 30)['night'], S.levels('harbour', -10)['birds'], S.levels('earth', 30)['birds'], S.levels('mosque', 30)['fountain']), (0, 0, 0, 0, .9))
    def test_it_takes_qt_only_from_the_mats_own_door(self):
        for d, _, fs in os.walk(os.path.dirname(V.__file__)):
            for f in fs:
                if f.endswith('.py') and f != 'qt.py':
                    with open(os.path.join(d, f), encoding='utf-8') as h:
                        text = h.read()
                    self.assertNotIn('from PyQt', text, f)
                    self.assertNotIn('from PySide', text, f)

if __name__ == '__main__': unittest.main()
