"""The tests the salaah_bridge pack came with (3.36), pointed at salaah/salaah_bridge. tests/test_ui.py runs them."""
import json, math, os, random, sys, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QApplication, QWidget = QtWidgets.QApplication, QtWidgets.QWidget
from salaah.salaah_bridge import view as V, sound as S, side as P, game as G, load_words, SalaahBridge
APP = QApplication.instance() or QApplication([])
B = V.ASSETS

def read(f):
    with open(os.path.join(B, 'strings', f), encoding='utf-8') as h: return json.load(h)
def view(mode='build', n=2, seed=1):
    v = V.BridgeView(load_words('en')); v.heard = []; v.over = []; v.told = []; v.chimed.connect(v.heard.append); v.ended.connect(lambda: v.over.append(1)); v.found.connect(lambda *a: v.told.append(a)); v.play(mode, n, random.Random(seed)); v.step(.01); return v
def run(v, secs=None, until=None, most=9000):
    n = 0
    while (n*.05 < secs) if secs else not until():
        v.step(.05); n += 1
        if n > most: raise AssertionError('never happened')
def names(n): return [a for a, _ in G.steps(n)]

class Prayer(unittest.TestCase):
    ONE = ['qiyam', 'ruku', 'itidal', 'sujood', 'jalsa', 'sujood']
    def test_the_order_of_every_prayer(self):
        o = self.ONE; self.assertEqual(names(2), ['takbir']+o+o+['tashahhud', 'salam']); self.assertEqual(names(3), ['takbir']+o+o+['tashahhud']+o+['tashahhud', 'salam']); self.assertEqual(names(4), ['takbir']+o+o+['tashahhud']+o+o+['tashahhud', 'salam']); self.assertEqual([len(names(n)) for n in G.COUNTS], [15, 22, 28])
    def test_what_is_laid_adds_up_to_the_prayer(self):
        for n in G.COUNTS:
            for whole in (True, False):
                out = []
                for name, k in G.pieces(n, whole): out += self.ONE if name == 'rakat' else [name]; self.assertEqual(k, 6 if name == 'rakat' else 1)
                self.assertEqual(out, names(n))
        self.assertEqual([p[0] for p in G.pieces(4, True)][13:], ['tashahhud', 'rakat', 'rakat', 'tashahhud', 'salam'])

class Rules(unittest.TestCase):
    def test_the_cards_always_hold_the_answer_once(self):
        for mode in ('build', 'memory'):
            for n in G.COUNTS:
                for seed in range(25):
                    g = G.Game(); g.new(mode, n, random.Random(seed))
                    while not g.done:
                        l = g.options(); self.assertEqual(l, g.options()); self.assertEqual(l.count(g.target), 1); self.assertEqual(len(set(l)), len(l)); self.assertEqual(len(l), 3 if 'rakat' in l else 4)
                        if mode == 'build': self.assertFalse({'jalsa', 'tashahhud'} <= set(l) and g.target in ('jalsa', 'tashahhud'))
                        g.lay(g.target)
                    self.assertEqual((g.stars, g.options()), (g.total, []))
    def test_the_answer_is_not_always_in_the_same_place(self):
        g = G.Game(); g.new('memory', 4, random.Random(3)); at = set()
        while not g.done: at.add(g.options().index(g.target)); g.lay(g.target)
        self.assertEqual(at, {0, 1, 2, 3})
    def test_a_wrong_card_costs_only_the_star(self):
        g = G.Game(); g.new('build', 2, random.Random(1)); bad = next(a for a in g.options() if a != g.target); self.assertEqual(g.lay(bad), (False, False)); self.assertEqual((g.at, g.clue, g.gone), (0, 1, [bad])); g.lay(bad); self.assertEqual(g.slips, 1); self.assertEqual(g.lay('takbir'), (True, False)); self.assertEqual((g.stars, g.gone, g.clue), (0, [], 0))
    def test_no_hints_from_memory(self): g = G.Game(); g.new('memory', 2); g.hint(); g.lay('salam'); self.assertEqual(g.clue, 0)
    def test_every_mistake_can_be_found_and_is_really_a_mistake(self):
        for n in G.COUNTS:
            for kind in G.KINDS:
                for seed in range(300):
                    l, ok, what = G.spoil(n, kind, random.Random(seed)); good = G.steps(n); a, b = [q[0] for q in l], names(n); self.assertNotEqual(a, b); self.assertEqual(len(l)-len(good), dict(missing=-1, extra=1, swap=0)[kind]); self.assertTrue(set(ok) <= set(range(len(l)))); first = next(i for i in range(len(l)) if i >= len(b) or a[i] != b[i]); self.assertIn(first, ok); self.assertEqual(a[:min(ok)], b[:min(ok)]); self.assertTrue(set(what) <= set(G.ACTIONS))
    def test_every_game_of_mistakes_has_all_three_kinds(self):
        for n in G.COUNTS:
            for seed in range(40): g = G.Game(); g.new('find', n, random.Random(seed)); self.assertEqual({b[0] for b in g.bad}, set(G.KINDS)); self.assertEqual(g.total, G.ROUNDS[n])
    def test_saved_games(self):
        for mode in G.MODES:
            for n in G.COUNTS:
                a = G.Game(); a.new(mode, n, random.Random(9)); [a.point(a.fault[2][0]) if mode == 'find' else a.lay(a.target) for _ in range(2)]; d = json.loads(json.dumps(a.dump())); b = G.Game(); self.assertTrue(b.load(d)); self.assertEqual((b.dump(), b.options(), b.bridge), (a.dump(), a.options(), a.bridge))
                for bad in ({}, None, 5, {'mode': 'x'}, dict(d, n=5), dict(d, n='2'), dict(d, at=99), dict(d, stars=9), dict(d, seed=None), dict(d, gone=['x']), dict(d, clue=7), dict(d, slips=-1)): self.assertFalse(b.load(bad)); self.assertEqual(b.mode, '')

class Playing(unittest.TestCase):
    def finish(self, v, n):
        run(v, until=lambda: v.review is not None); run(v, until=lambda: v.over); self.assertTrue(v.finished); self.assertEqual(len(v.seq), len(G.steps(n))); self.assertEqual(v.heard[-1], 'done'); self.assertEqual(v.game.stars, v.game.total); run(v, 3)
    def test_build_and_memory(self):
        for mode in ('build', 'memory'):
            for n in G.COUNTS:
                v = view(mode, n)
                while not v.game.done: v.lay(v.game.target); run(v, .3)
                self.finish(v, n); self.assertEqual(v.heard.count('lamp'), n)
    def test_find(self):
        for n in G.COUNTS:
            v = view('find', n, n)
            for k in range(G.ROUNDS[n]):
                kind, bad, ok, what = v.game.fault; self.assertEqual(v.seq, bad); wrong = next(i for i in range(len(bad)) if i not in ok); v.point(wrong); self.assertEqual((v.game.at, v.waiting), (k, False)); v.point(ok[-1]); self.assertEqual(v.told[-1][0], kind); self.assertTrue(v.waiting); self.assertEqual(v.seq, G.steps(n)); v.point(3); run(v, 1.5); self.assertEqual([v._place(i) for i in range(len(v.seq))], list(range(len(v.seq)))); v.carry_on()
            v.game.stars = v.game.total; self.finish(v, n)
    def test_a_wrong_card_leaves_the_bridge_alone(self): v = view(); v.lay('qiyam'); self.assertEqual((v.count, v.heard, v.game.at), (0, ['nope'], 0)); run(v, 2); self.assertIsNone(v.wrong)
    def test_nothing_happens_before_a_game_is_chosen(self): v = view(); v.menu(); v.lay('takbir'); v.point(1); self.assertEqual(v.heard, []); run(v, 30)
    def test_the_place_to_build_is_never_under_the_cards(self):
        for n in G.COUNTS:
            v = view('memory', n)
            while not v.game.done: run(v, 3); v.matrix(); x, y, _ = v.screen((0, .2, -v.count*V.STONE)); self.assertLess(abs(x), .8); self.assertGreater(y, -1+(18+v.ph*.27)*2/v.ph); self.assertLess(y, .7); v.lay(v.game.target)
    def test_every_stone_can_be_tapped_in_find(self):
        v = view('find', 4, 2)
        for i in range(len(v.seq)): v.walk = float(i); run(v, 4); v.matrix(); w, h = V.SIZES[v.who][v.seq[i][0]]; x, y, _ = v.screen((0, h*V.TALL/2, -i*V.STONE)); self.assertLess(max(abs(x), abs(y)), .9, i); self.assertEqual(v.under(x, y), i)
    def test_the_two_screens_together(self):
        g = SalaahBridge(); saved = []; g.progressChanged.connect(saved.append); g.side.whoTapped.emit('girl'); g.play('build', 4); g.view.lay('takbir'); h = SalaahBridge(progress=json.loads(json.dumps(saved[-1]))); self.assertTrue(h._can_go_on()); self.assertEqual(h.view.who, 'girl'); h.play('on'); self.assertEqual((h.view.game.at, h.view.game.n, h.view.count), (1, 4, 1)); self.assertFalse(SalaahBridge(progress={'game': {'mode': 'broken'}})._can_go_on())
        g.play('find', 2); g.view.point(g.view.game.fault[2][0]); self.assertEqual(g.side.page, 'found'); g.side._next(); self.assertEqual((g.side.page, g.view.waiting), ('game', False))
    def test_every_page_of_the_small_screen(self):
        for lang in ('en', 'ar'):
            for theme in P.THEMES:
                g = SalaahBridge(lang, theme); s = g.side; s.resize(600, 1024); s.show_menu(False); s.grab(); self.assertEqual(len(s.buttons), 8)
                for n in G.COUNTS:
                    g.play('build', n); v = g.view
                    while not v.game.done: self.assertEqual(len(s.hints()), 2); s.grab(); self.assertEqual(len(s.buttons), 2); v.hint(); s.grab(); v.lay(v.game.target)
                    for i in range(len(v.game.good)): self.assertTrue(s.said(i))
                    v._show(); s.grab(); s.show_end(); s.grab(); g.play('find', n); s.grab(); v.point(v.game.fault[2][0]); s.grab(); g.play('memory', n); s.grab(); self.assertEqual(len(s.buttons), 1)
    def test_a_lent_panel_is_not_hidden(self): g = SalaahBridge(); home = QWidget(); g.side.setParent(home); g.side.show(); g.close(); self.assertFalse(g.side.isHidden())

class Words(unittest.TestCase):
    def test_every_language_is_complete(self):
        en = read('en.json'); ar = read('arabic.json'); self.assertEqual(set(ar['names']), set(en['steps'])); self.assertEqual(set(en['steps']), set(G.ACTIONS) | {'rakat'}); self.assertEqual(set(en['modes']), set(G.MODES))
        def same(a, b, at):
            self.assertEqual(type(a), type(b), at)
            if isinstance(a, dict): self.assertEqual(set(a), set(b), at); [same(a[k], b[k], at+'/'+k) for k in a]
            elif isinstance(a, list): self.assertEqual(len(a), len(b), at)
            else:
                self.assertEqual(bool(a.strip()), bool(b.strip()), at)
                for k in ('{n}', '{total}', '{step}', '{other}'): self.assertEqual(k in a, k in b, at)
        for f in os.listdir(os.path.join(B, 'strings')):
            if f != 'arabic.json': same(en, read(f), f)
    def test_first_hints_never_name_the_answer(self):
        for a, it in read('en.json')['steps'].items():
            name = it['name'].split(' (')[0].lower()
            if a != 'rakat': [self.assertNotIn(name, it[k].lower(), (a, k)) for k in it if k.startswith('hint')]
    def test_every_file_is_there(self):
        for k in V.WORLD['tex']: self.assertTrue(os.path.exists(os.path.join(B, 'data', k+'.png')), k)
        for who in ('boy', 'girl'):
            for a in G.ACTIONS+('ready', 'rakat'): self.assertTrue(os.path.exists(os.path.join(B, 'figures', who, a+'.png')), (who, a))
        for k in S.BACKGROUND+('stone', 'nope', 'found', 'lamp', 'done'): self.assertTrue(os.path.exists(os.path.join(S.SOUNDS, k+'.mp3')), k)
    def test_sounds_follow_the_sun(self): self.assertEqual((S.levels(10)['night'], S.levels(-4.6)['birds'], S.levels(-4.6)['night']), (0, 0, 1))
    def test_it_takes_qt_only_from_the_mats_own_door(self):
        for f in os.listdir(os.path.dirname(V.__file__)):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(os.path.dirname(V.__file__), f), encoding='utf-8') as h: self.assertNotRegex(h.read(), r'(?m)^\s*(from|import) (PyQt|PySide)', f)
