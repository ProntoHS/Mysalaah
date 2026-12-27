"""The tests the mosque_walk pack came with (3.45; first 3.37), pointed at salaah/mosque_walk. tests/test_ui.py runs them."""
import json, math, os, random, sys, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QApplication, QWidget = QtWidgets.QApplication, QtWidgets.QWidget
from salaah.mosque_walk import view as V, sound as S, side as P, game as G, town as T, build as B, load_words, MosqueWalk
APP = QApplication.instance() or QApplication([]); A = V.ASSETS
PLACES = B.places(); TOWNS = [(z, n) for z in PLACES for n in range(1, 41)]

def read(f):
    with open(os.path.join(A, 'strings', f), encoding='utf-8') as h: return json.load(h)
def game(mode='walk', place='east', seed=1, size=T.SIZE): g = G.Game(); g.new(mode, place, random.Random(seed), size); return g
def go(g, x, z, shut=False):
    """Walk there in small steps, checking the ground all the way."""
    t = g.town; a = (g.x, g.z)
    for q in t.route(a, (x, z), shut):
        n = max(1, int(math.dist(a, q)/.05))
        for i in range(1, n+1):
            p = a[0]+(q[0]-a[0])*i/n, a[1]+(q[1]-a[1])*i/n
            if not t.free(*p, shut): raise AssertionError(('walked into something', t.place, t.seed, p))
            g.move(*p, 0.)
        a = q
    return math.dist((g.x, g.z), (x, z))
def before(q, d=1.05): return q[0]+math.sin(q[2])*d, q[1]+math.cos(q[2])*d
def view(mode='walk', place='east', seed=1):
    v = V.WalkView(load_words('en')); v.heard = []; v.cards = []; v.calls = []; v.over_ = []; v.chimed.connect(v.heard.append); v.cardOpened.connect(v.cards.append); v.called.connect(v.calls.append); v.ended.connect(lambda: v.over_.append(1)); v._prints = lambda big=False: None
    v.play(mode, place, random.Random(seed)); v.fade = 0.; v.town.think = lambda t: None; return v      # the tests do not need the view worked out ahead
def run(v, secs, stop=lambda: False):
    for _ in range(int(secs/.05)):
        v.step(.05)
        if stop(): return True
    return False
def out(v):
    for k in G.READY: v._act(k)
    run(v, 2); t = v.town; v.walk_to(*t.at((t.start, t.N-2))); run(v, 30, lambda: not v.path)

class Towns(unittest.TestCase):
    def test_every_town_can_be_walked_and_every_deed_reached(self):
        for place, n in TOWNS:
            g = game(place=place, seed=n); t = g.town; self.assertEqual(len(t.deeds), T.SIZES[T.SIZE][1])
            for k in G.READY: self.assertLess(go(g, *before(t.home[k]), True), .8, (place, n, k)); self.assertFalse(g.out); g.take(k)
            self.assertLess(go(g, *t.at(t.door)), .5, (place, n)); self.assertTrue(g.out); self.assertEqual(g.wrong, 0, 'the shortest way has no wrong turnings')
            for k, q in t.deeds.items(): self.assertLess(go(g, *before(q)), .4, (place, n, k)); self.assertTrue(g.do(k))
    def test_the_door_keeps_you_in_until_you_are_ready(self): g = game(); t = g.town; x, z = t.at(t.gate); self.assertFalse(t.clear((x, z), (x, z-T.S), True)); self.assertTrue(t.clear((x, z), (x, z-T.S), False)); self.assertEqual(t.route((x, z), t.at(t.door), True), [])
    def test_new_every_time_and_the_same_again(self):
        l = [frozenset(T.Town(T.SIZE, n).way) for n in range(1, 40)]; self.assertGreater(len(set(l)), 37)
        for z in PLACES: a, b = (T.Town(T.SIZE, 9, z) for _ in 'ab'); self.assertEqual((a.way, a.deeds, a.home, a.house, a.things, a.bays), (b.way, b.deeds, b.home, b.house, b.things, b.bays))
    def test_some_deeds_are_on_the_way_and_some_are_not(self):
        for place, n in TOWNS:
            t = T.Town(T.SIZE, n, place); home = t._from((t.start, t.N-1)); extra = [home[q]+t.dist[q]-t.long for q in (t.tile(x, z) for x, z, _ in t.deeds.values())]; self.assertGreaterEqual(extra.count(0), 2); self.assertTrue(any(extra), (place, n))
    def test_nothing_stands_in_the_middle_of_a_street(self):
        for place, n in TOWNS:
            t = T.Town(T.SIZE, n, place)
            for q, k in t.way.items(): k == 'fountain' or self.assertTrue(t.free(*t.at(q)), (place, n, q))
    def test_what_is_seen_is_drawn(self):
        """Whatever can be seen from anywhere in a tile is in its list of views."""
        r = random.Random(4)
        for place in PLACES:
            t = T.Town(T.SIZE, 7, place); l = list(t.way)
            some = r.sample(l, 12)
            for _ in range(400):
                a, b = r.choice(some), r.choice(l); p, q = ([v+r.uniform(-.3, .3)*T.S for v in t.at(k)] for k in (a, b))
                if abs(a[0]-b[0])+abs(a[1]-b[1]) < 15 and t.seen(p, q): self.assertIn(b, t.views(a)[0], (place, a, b))
    def test_the_work_is_done_before_you_get_there(self):
        v = view('walk', PLACES[-1], 3); out(v); t = v.town; del t.think; t._views = {}; t._job = None; v.walk_to(*t.at(t.door)); run(v, .1); late = []; last = t.tile(v.x, v.z); t.views(last)
        while v.path:
            v.step(1/30); q = t.tile(v.x, v.z)
            if q != last and q not in t._views: late.append(q)
            last = q
        self.assertLessEqual(len(late), 2)
    def test_the_shapes(self):
        """In every town: everything it is made of is there, and all of it is used up in the drawing."""
        for place in PLACES:
            have = B.place(place).parts
            for k in T.DEEDS: self.assertIn(k+'0', have, place); self.assertIn(k+'1', have, place)
            for n in range(1, 13):
                t = T.Town(T.SIZE, n, place); s = B.Shapes(t, (.5, .64, .59)); self.assertEqual(len(s.raw) % 21, 0); m = sum(p[4] for _, _, l in s.chunks.values() for p in l); self.assertEqual(m, len(s.raw)//7)
                for q in t.way: t.way[q] != 'bridge' and self.assertTrue(('t', q) in s.chunks or ('b', q[0]//4, q[1]//4) in s.chunks)
    def test_a_parked_car_leaves_room_to_pass(self):
        """And nothing is parked where a good deed is done, or in front of a shop with a counter in the street."""
        for place in PLACES:
            look = T.LOOKS[place]; seen = 0
            if not any(k.startswith('car') for k in look['things']): continue
            for n in range(1, 41):
                t = T.Town(T.SIZE, n, place)
                for k, x, z, a in t.things:
                    q = t.tile(x, z); d = (-round(math.sin(a)), -round(math.cos(a))); h = t.house[q[0]+d[0], q[1]+d[1]]; self.assertNotIn('%s%d' % (h[0], (h[1]+T.FACE[-d[0], -d[1]]) % 4), look.get('shops', ()), (place, n))
                    if not k.startswith('car'): continue
                    seen += 1; self.assertNotIn(q, [t.tile(x, z) for x, z, _ in t.deeds.values()], n); self.assertTrue(t.free(*t.at(q)), (place, n)); self.assertFalse(t.free(x, z), n)
            self.assertGreater(seen, 20)
    def test_the_towns_are_not_alike(self):
        looks = [B.place(z) for z in PLACES]; self.assertEqual(len({hash(bytes(p.raw)) for p in looks}), len(PLACES))
        a, b = T.Town(T.SIZE, 5, 'east'), T.Town(T.SIZE, 5); self.assertEqual((a.way, a.house, a.things), (b.way, b.house, b.things))

class Rules(unittest.TestCase):
    def side_street(self):
        for n in range(1, 60):
            g = game(seed=n); g.taken = list(G.READY); t = g.town; home = t._from((t.start, t.N-1))
            for k, (x, z, a) in t.deeds.items():
                q = t.tile(x, z)
                if home[q]+t.dist[q]-t.long >= 4 and len(t.near(q)) == 1: return g, k, q
        raise AssertionError('none')
    def test_a_good_deed_is_never_a_wrong_turning(self):
        g, k, q = self.side_street(); go(g, *before(g.town.deeds[k])); self.assertEqual(g.wrong, 1); g.do(k); self.assertEqual(g.wrong, 0); go(g, *g.town.at(g.town.door)); self.assertEqual(g.wrong, 0)
        g, k, q = self.side_street(); go(g, *before(g.town.deeds[k])); go(g, *g.town.at(g.town.door)); self.assertEqual(g.wrong, 1); self.assertIsNone(g.lost)
    def test_nothing_out_of_turn(self): g = game(); self.assertFalse(g.do(list(g.town.deeds)[0])); self.assertFalse(g.take('hat')); self.assertFalse(g.take('wudu')); g.take('wudu'); self.assertEqual(g.taken, ['wudu']); g.take('cap'); self.assertTrue(g.take('mat'))
    def test_footprints(self): g = game(); g.taken = list(G.READY); t = g.town; go(g, *t.at((t.start, t.N-1))); a = g.steps; go(g, *t.at((t.start, t.N-2))); self.assertAlmostEqual(g.steps-a, T.S/G.STRIDE, delta=1.5)
    def test_the_board(self):
        g = G.Game()
        for deeds, wrong, place in ((1, 0, 0), (3, 2, 0), (3, 1, 0), (0, 0, None), (3, 1, 1), (2, 0, None)): g.new('walk', 'east'); g.done = ['x']*deeds; g.wrong = wrong; self.assertEqual(g.arrive(), place); g.sign('ab1é cde'); self.assertIsNone(g.arrive())
        self.assertEqual(g.board(), [[3, 1, 'ABC'], [3, 1, 'ABC'], [3, 2, 'ABC']]); self.assertEqual(g.board('fajr', 'england'), []); self.assertEqual(g.board('walk', 'england'), [])
    def test_saving(self):
        g = game('azaan', PLACES[-1], 5); t = g.town; [g.take(k) for k in G.READY]; go(g, *t.at(t.tiles((t.start, t.N-1), t.door)[9])); g.do(list(t.deeds)[2]); g.best = {'walk-east': [[4, 0, 'ALI']]}; d = json.loads(json.dumps(g.dump())); h = G.Game(); self.assertTrue(h.load(d)); self.assertEqual(h.dump(), g.dump()); w = d['walk']
        for bad in ({'mode': 'x'}, {'size': 'x'}, {'place': 'x'}, {'place': 7}, {'place': None}, {'seed': 0}, {'seed': '5'}, {'at': [999, 0, 0]}, {'at': [float('nan'), 0, 0]}, {'taken': ['x']}, {'taken': ['cap']}, {'done': ['moon']}, {'trail': [1]}, {'trail': ['a', 'b']}, {'walked': [[99, 99]]}, {'wrong': -1}, {'arrived': True}, {'out': False}): h = G.Game(); self.assertFalse(h.load(dict(d, walk=dict(w, **bad))), bad); self.assertIsNone(h.town); self.assertEqual(h.best, g.best)
        for bad in (None, 5, [], {'best': 5}, {'best': {'walk-east': [[1]]}}, {'best': {'x': []}}): h = G.Game(); self.assertFalse(h.load(bad)); self.assertEqual(h.best, {})
    def test_what_was_saved_before_there_were_towns(self):
        """The boards of the old middle size become the boards of the first town, and a walk of any size can still be finished."""
        for size in T.SIZES:
            g = game('fajr', 'east', 5, size); [g.take(k) for k in G.READY]; d = json.loads(json.dumps(g.dump())); del d['place'], d['walk']['place']; d['best'] = {'walk-small': [[4, 0, 'ALI']], 'walk-town': [[6, 1, 'SAM']], 'fajr-big': [[8, 0, 'ZED']]}
            h = G.Game(); self.assertTrue(h.load(d), size); self.assertEqual((h.place, h.size, h.town.way, h.best), ('east', size, g.town.way, {'walk-east': [[6, 1, 'SAM']]}))

class Playing(unittest.TestCase):
    def test_a_whole_walk_in_every_game(self):
        for mode in G.MODES:
            for place in PLACES:
                v = view(mode, place, 4); g = v.game; t = g.town; out(v); self.assertEqual(v.calls, {'walk': [False], 'azaan': [True], 'fajr': []}[mode]); self.assertEqual(v.cards, list(G.READY))
                for k, (x, z, a) in t.deeds.items(): v._go(k, x, z, a); self.assertTrue(run(v, 200, lambda: k in g.done), (mode, place, k))
                v._go('door', *(lambda p: (p[0], p[1]-.9))(t.at(t.door)), 0.); self.assertTrue(run(v, 200, lambda: v.asking)); v.foot(False); self.assertTrue(v.asking); self.assertEqual(v.heard[-1], 'nope'); v.foot(True); run(v, 14); self.assertEqual((v.over_, g.arrived, v.asking, v.heard[-1]), ([1], True, False, 'end')); self.assertEqual(len(g.done), g.many)
    def test_walking_up_to_the_door_is_enough(self): v = view(); out(v); t = v.town; x, z = t.at(t.door); v.walk_to(x+.5, z-.5); self.assertTrue(run(v, 120, lambda: v.asking))
    def test_the_azaan_is_louder_the_right_way(self):
        for n in range(1, 8):
            v = view('azaan', PLACES[n % len(PLACES)], n); g = v.game; t = g.town; g.taken = list(G.READY); g.out = True; l = t.tiles((t.start, t.N-1), t.door); last = 0
            for q in l[:-3]:
                v.x, v.z = t.at(q); g.last = q; x, z = v._look() and v.next_tile[1]; best = math.atan2(v.x-x, v.z-z); loud = []
                for k in range(12): v.yaw = best+k*math.pi/6; loud.append(v._look())
                self.assertEqual(max(loud), loud[0]); self.assertLess(loud[6], loud[0]/5); self.assertGreaterEqual(loud[0], last); last = loud[0]
    def test_the_mist_lifts(self):
        v = view('azaan', 'east', 2); out(v); self.assertEqual(v.mist, 1.); run(v, 3); v.azaan_over(); run(v, 8); self.assertEqual((v.mist, v.misty), (0., False)); v = view('azaan', 'east', 2); out(v); run(v, V.CALL+8); self.assertEqual(v.mist, 0.); v = view('azaan', 'east', 2); v.azaan_over(); self.assertTrue(v.misty)
    def test_help(self):
        v = view(); v.help(); self.assertIsNotNone(v.turn); self.assertEqual(v.game.helps, 1); out(v); v.help(); self.assertEqual(v.game.helps, 2); l = v.lead[0]; self.assertLess(v.town.dist[v.town.tile(*l[-1])], v.game.left); run(v, 10); self.assertIsNone(v.lead)
    def test_help_works_everywhere(self):
        v = view('walk', PLACES[-1], 3); g = v.game; t = g.town; g.taken = list(G.READY); g.out = True
        for q in t.way: q != t.square and (setattr(g, 'last', q), v.__setattr__('x', t.at(q)[0]), v.__setattr__('z', t.at(q)[1]), v.help())
    def test_a_tap_never_leads_through_a_wall(self):
        for place in PLACES:
            r = random.Random(3); v = view('walk', place, 6); out(v); t = v.town
            for _ in range(160):
                v.yaw = r.uniform(-3, 3); v.pit = r.uniform(-.5, .3); v.tap(r.uniform(-.8, .8), r.uniform(-.6, .7)); v.asking = False
                for _ in range(200):
                    if not v.path or v.going_in is not None: break
                    v.step(.05); self.assertTrue(any(t.free(v.x+a*.05, v.z+b*.05) for a in (0, 1, -1) for b in (0, 1, -1)), (place, v.x, v.z))      # to within five centimetres: a corner may be brushed
    def test_nothing_happens_behind_the_menu(self): v = view(); v.menu(); v.tap(0, -.3); v.help(); v.foot(True); run(v, 5); self.assertEqual((v.cards, v.calls), ([], []))
    def test_the_sky_brightens_before_dawn(self): g = game('fajr'); a = g.share; g.last = g.town.door; self.assertEqual((a, g.share), (0., 1.))
    def test_the_two_screens_together(self):
        g = MosqueWalk(can_enter=True); saved = []; g.progressChanged.connect(saved.append); g.side._pick('fajr'); g.side._town(PLACES[-1]); g.side.resize(600, 1024); g.side.grab(); g.side.buttons[-1][1](); v = g.view; self.assertEqual((v.game.mode, v.game.place, g.side.page), ('fajr', PLACES[-1], 'game')); v._act('cap'); self.assertEqual(g.side.page, 'card'); g._save(); h = MosqueWalk(progress=json.loads(json.dumps(saved[-1]))); self.assertTrue(h._can_go_on()); h.play('on'); self.assertEqual((h.view.game.taken, h.view.game.town.seed), (['cap'], v.game.town.seed))
        went = []; g.enterMosque.connect(lambda: went.append(1)); g.closed.connect(lambda: went.append(0)); g._enter(); self.assertEqual(went, [0, 1]); self.assertFalse(MosqueWalk(progress={'game': {'walk': 7}})._can_go_on())
    def test_every_page_of_the_small_screen(self):
        for lang in ('en', 'ar'):
            for theme in P.THEMES:
                for enter in (False, True):
                    g = MosqueWalk(lang, theme, can_enter=enter); s = g.side; s.resize(600, 1024); s.show_menu(False); s.grab(); self.assertEqual(len(s.buttons), 3); s._pick('walk'); s.grab(); self.assertEqual(len(s.buttons), 2+(len(PLACES) if len(PLACES) > 1 else len(s.buttons)-2)); g.play('walk', PLACES[-1]); s.grab(); s.map.grab(); q = g.view.game; self.assertEqual(len(s.buttons), 3)
                    for k in list(G.READY)+list(T.DEEDS): s.show_card(k); s.grab(); self.assertFalse(s.pictures[s._of(k, PLACES[-1])].isNull(), k)
                    q.taken = list(G.READY); q.out = True; go(q, *q.town.at(q.town.door)); q.done = list(q.town.deeds); s.show_game(); s.grab(); s.map.grab(); self.assertEqual(s.hint(), s.words['hints']['plaza']); q.arrive(); s.show_end(); s.grab(); self.assertEqual(len(s.buttons), 7); s._turn(0, -1); s._sign(); s.grab(); self.assertEqual(q.board()[0][2], 'ZAA'); self.assertEqual(len(s.buttons), 1+enter)
    def test_a_lent_panel_is_not_hidden(self): g = MosqueWalk(); home = QWidget(); g.side.setParent(home); g.side.show(); g.close(); self.assertFalse(g.side.isHidden())

class Words(unittest.TestCase):
    def test_every_language_is_complete(self):
        en = read('en.json'); self.assertEqual((set(en['modes']), set(en['towns']), set(en['items']), set(en['deeds'])), (set(G.MODES), {'east', 'england', 'pakistan'}, set(G.READY), set(T.DEEDS)))
        def same(a, b, at):
            self.assertEqual(type(a), type(b), at)
            if isinstance(a, dict): self.assertEqual(set(a), set(b), at); [same(a[k], b[k], at+'/'+k) for k in a]
            else: self.assertTrue(b.strip(), at); [self.assertEqual(k in a, k in b, at) for k in ('{n}', '{total}', '{deeds}', '{wrong}')]
        for f in os.listdir(os.path.join(A, 'strings')): same(en, read(f), f)
    def test_the_three_towns_are_all_here(self): self.assertEqual(PLACES, ['east', 'england', 'pakistan'])
    def test_every_file_is_there(self):
        for z in PLACES:
            p = B.place(z); self.assertEqual(len(p.raw), (p.sky[0]+p.sky[1])*28, z)
            for k in list(p.tex)+[p.look[n] for n in ('ground', 'pave', 'plaza', 'home')]: self.assertTrue(os.path.exists(p.picture(k)), (z, k))
            for k in ('town', 'street')+G.MODES+G.READY+tuple(T.DEEDS): self.assertTrue(os.path.exists(os.path.join(A, 'cards', *((z,) if z != 'east' else ()), k+'.jpg')), (z, k))
        for k in S.BACKGROUND+('pick', 'water', 'done', 'gate', 'nope', 'end'): self.assertTrue(os.path.exists(os.path.join(S.SOUNDS, k+'.mp3')), k)
        self.assertFalse([f for d, _, l in os.walk(A) for f in l if 'azaan' in f and f.endswith('.mp3')])
    def test_it_takes_qt_only_from_the_mats_own_door(self):
        for d, _, fs in os.walk(os.path.dirname(V.__file__)):
            for f in fs:
                if f.endswith('.py') and f != 'qt.py':
                    with open(os.path.join(d, f), encoding='utf-8') as h:
                        text = h.read()
                    self.assertNotIn('from PyQt', text, f)
                    self.assertNotIn('from PySide', text, f)

if __name__ == '__main__': unittest.main()
