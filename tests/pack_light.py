"""The tests the kaaba_light pack came with (3.37), pointed at salaah/kaaba_light. tests/test_ui.py runs them."""
import json, math, os, random, sys, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QApplication, QWidget = QtWidgets.QApplication, QtWidgets.QWidget
from salaah.kaaba_light import view as V, sound as S, side as P, game as G, load_words, KaabaLight
APP = QApplication.instance() or QApplication([])
B = V.ASSETS; BURY = (53.5933, -2.2966)

def read(f):
    with open(os.path.join(B, 'strings', f), encoding='utf-8') as h: return json.load(h)
def view(mode='light', seed=1, home=True):
    v = V.LightView(load_words('en')); v.heard = []; v.cards = []; v.over = []; v.chimed.connect(v.heard.append); v.landed.connect(v.cards.append); v.ended.connect(lambda: v.over.append(1)); home and v.game.set_home(*BURY); v.play(mode, random.Random(seed)); v.step(.01); return v
def run(v, secs=None, until=None, most=9000):
    n = 0
    while (n*.05 < secs) if secs else not until():
        v.step(.05); n += 1
        if n > most: raise AssertionError('never happened')

class Directions(unittest.TestCase):
    def test_known_qiblas(self):
        for place, want in ((BURY, 118), ((40.7128, -74.006), 58), ((51.5074, -.1278), 119), ((-6.2088, 106.8456), 295), ((31.5497, 74.3436), 260), ((-33.8688, 151.2093), 277), ((30.0444, 31.2357), 136), ((35.6762, 139.6503), 293), ((41.0082, 28.9784), 152)): self.assertLess(abs(G.off(G.bearing(place), want)), 1.2, place)
    def test_every_light_really_arrives(self):
        for c, p in G.CITIES.items(): end = G.along(p, G.bearing(p), G.arc(p)); self.assertLess(G.km(end), 1, c)
    def test_the_globe_and_the_map_agree(self):
        """The line on the globe sets off in the direction the mihrab faces, measured on the ball itself."""
        for c, p in G.CITIES.items():
            a = V.on_ball(*p[:2]); b = V.on_ball(*G.along(p, G.bearing(p), .001)); t = V.unit([y-x for x, y in zip(a, b)]); east = V.unit(V.cross((0, 1, 0), a)); north = V.cross(a, east); self.assertLess(abs(G.off(math.degrees(math.atan2(V.dot(t, east), V.dot(t, north))), G.bearing(p))), .2, c)
    def test_north_is_left_of_east_on_the_roof(self):
        v = view(); v.way = 45.; v.tilt = 0; v.matrix(); at = lambda d: V.dot(V.towards(0, d), v.right); self.assertLess(at(0), 0); self.assertGreater(at(90), 0); self.assertAlmostEqual(at(45), 0, 5)
    def test_the_sky_tells_the_truth(self):
        for lat in (28, 35, 45): up, way = V.sun_at(lat, 0); self.assertAlmostEqual(up, 90-lat); self.assertAlmostEqual(way, 180); up, way = V.sun_at(lat, -5.72); self.assertTrue(0 < up < 6 and 88 < way < 95, (up, way)); up, way = V.sun_at(lat, 5.72); self.assertTrue(0 < up < 6 and 265 < way < 272)
    def test_points(self): self.assertEqual([G.point(d) for d in (0, 22, 23, 90, 337, 338, 359.9, 180)], ['n', 'n', 'ne', 'e', 'nw', 'n', 'n', 's']); self.assertEqual((G.off(10, 350), G.off(350, 10)), (20, -20))

class Rules(unittest.TestCase):
    def test_every_new_game_is_fair(self):
        for home in (None, BURY, G.CITIES['tokyo'][:2]):
            for n in range(80):
                g = G.Game(); home and g.set_home(*home); g.new('light', random.Random(n)); self.assertEqual((len(g.list), len(set(g.list))), (10, 10)); self.assertIn(g.list[-1], G.ROUND_EARTH); self.assertEqual(g.list[0] == 'home', bool(home)); d = [G.km(g.place(c)) for c in g.list if c != 'home'][:-1]; self.assertEqual(d, sorted(d)); 'tokyo' in g.list and self.assertNotEqual(home, G.CITIES['tokyo'][:2])
                while not g.done: self.assertGreater(abs(G.off(g.start, g.way(g.target))), 60); g.send(g.way(g.target))
                self.assertEqual(g.stars, 10)
    def test_near_enough(self):
        for d, ok in ((0, True), (14, True), (-14, True), (16, False), (-16, False), (180, False)): g = G.Game(); g.new('light', random.Random(1)); r, star, o = g.send((g.way(g.target)+d) % 360); self.assertEqual((r, star), (ok, ok)); self.assertAlmostEqual(abs(o), abs(d))
    def test_where_am_i_has_one_clear_answer(self):
        for n in range(80):
            g = G.Game(); g.new('where', random.Random(n))
            while not g.done:
                l = g.options(); self.assertEqual((len(l), l.count(g.target), l), (4, 1, g.options())); self.assertTrue(all(abs(G.off(g.way(a), g.way(b))) > 19 for a in l for b in l if a != b)); self.assertEqual(g.start, g.way(g.target)); g.choose(g.target)
    def test_lost_compass_uses_every_sign(self):
        for n in range(40):
            g = G.Game(); g.new('sky', random.Random(n)); seen = set()
            while not g.done: seen.add(g.sign); self.assertTrue(25 < g.place(g.target)[0] < 45); g.send(g.way(g.target))
            self.assertEqual(seen, set(G.SIGNS))
    def test_saved_games(self):
        for mode in G.MODES:
            a = G.Game(); a.set_home(*BURY); a.new(mode, random.Random(9)); a.hint(); d = json.loads(json.dumps(a.dump())); b = G.Game(); b.set_home(*BURY); self.assertTrue(b.load(d)); self.assertEqual((b.dump(), b.options(), b.start, b.sign), (a.dump(), a.options(), a.start, a.sign))
            for bad in ({}, None, 5, {'mode': 'x'}, dict(d, list=['cairo']), dict(d, list=['x']*len(d['list'])), dict(d, at=99), dict(d, stars=4), dict(d, seed='1'), dict(d, gone=['x']), dict(d, clue=7)): self.assertFalse(b.load(bad)); self.assertEqual(b.mode, '')
        a = G.Game(); a.set_home(*BURY); a.new('light'); self.assertFalse(G.Game().load(a.dump()))           # the home it was played from has gone
    def test_a_home_in_makkah_is_no_puzzle(self): g = G.Game(); g.set_home(21.42, 39.83); self.assertIsNone(g.home); g.set_home(None, None); self.assertIsNone(g.home)

class Playing(unittest.TestCase):
    def finish(self, v): run(v, until=lambda: v.over); self.assertTrue(v.finished and v.at_globe); self.assertEqual(v.heard[-1], 'done'); self.assertEqual(sorted(v.lit), sorted(v.game.list)); run(v, 8)
    def test_light_and_lost_compass(self):
        for mode in ('light', 'sky'):
            v = view(mode)
            while not v.game.done:
                c = v.game.target; v.way = (v.game.way(c)+3) % 360; v.send(); v.send(); run(v, until=lambda: v.waiting); self.assertEqual(v.cards[-1], c); self.assertAlmostEqual(G.off(v.way, G.bearing(v.game.place(c))), 0, 1); run(v, 2); v.carry_on()
                if not v.game.done: run(v, until=lambda: not v.busy); self.assertFalse(v.at_globe)
            self.assertEqual(v.game.stars, v.game.total); self.finish(v)
    def test_where(self):
        v = view('where')
        while not v.game.done:
            c = v.game.target; bad = next(a for a in v.game.options() if a != c); v.choose(bad); self.assertEqual((v.heard[-1], v.game.target, v.sent), ('nope', c, None)); v.choose(c); run(v, until=lambda: v.waiting); v.carry_on()
            if not v.game.done: run(v, until=lambda: not v.busy)
        self.assertEqual(v.game.stars, 0); self.finish(v)
    def test_a_miss_comes_back_to_the_same_roof(self):
        for d, words in ((40, 'a little to the left'), (-40, 'a little to the right'), (120, 'a long way to the left'), (-120, 'a long way to the right')):
            v = view(); c = v.game.target; w = (v.game.way(c)+d) % 360; v.way = w; v.send(); run(v, until=lambda: v.beam and v.beam.get('done')); self.assertIn(words, v.toast[0]); self.assertIn('km', v.toast[0]); run(v, until=lambda: not v.busy); self.assertEqual((v.game.target, v.game.at, v.cards, v.at_globe), (c, 0, [], False)); self.assertAlmostEqual(v.way, w, 3); self.assertEqual(v.game.clue, 1)
    def test_carry_on(self): v = view('light', 4); v.way = v.game.way('home'); v.send(); run(v, until=lambda: v.waiting); w = view(); self.assertTrue(w.restore(json.loads(json.dumps(v.progress())))); w.play('on'); self.assertEqual((w.game.at, w.game.target, w.waiting, w.lit), (1, v.game.target, False, ['home'])); run(w, 1)
    def test_nothing_happens_before_a_game_is_chosen(self): v = view(); v.menu(); v.send(); v.choose('cairo'); self.assertEqual(v.heard, []); run(v, 20); self.assertTrue(v.at_globe)
    def test_the_whole_path_can_be_seen(self):
        for c in list(G.CITIES)+['home']:
            v = view(); v.game.list = [c]+[q for q in G.CITIES if q != c][:9]; v._stand(); v.way = v.game.way(c); v.send(); run(v, until=lambda: v.waiting); run(v, 3); v.matrix()
            for a in (v.game.place(c), G.KAABA):
                o = V.on_ball(a[0], a[1]); e = [v.eye[i]-o[i] for i in range(3)]; self.assertGreater(V.dot(o, e), 0, c); f = -V.dot(e, v.fwd); self.assertLess(abs(-V.dot(e, v.right)/f*v.foc/v.asp), .95, c); self.assertLess(abs(-V.dot(e, v.up)/f*v.foc), .95, c)
    def test_the_two_screens_together(self):
        g = KaabaLight(home=(*BURY, 'Bury')); saved = []; g.progressChanged.connect(saved.append); g.play('light'); v = g.view; self.assertEqual(v.city('home'), 'Bury'); v.way = v.game.way('home'); v.send(); run(v, until=lambda: v.waiting); self.assertEqual((g.side.page, g.side.what), ('card', 'home')); g.side.nextTapped.emit(); self.assertEqual(g.side.page, 'game')
        h = KaabaLight(home=(*BURY, 'Bury'), progress=json.loads(json.dumps(saved[-1]))); self.assertTrue(h._can_go_on()); h.play('on'); self.assertEqual(h.view.game.at, 1); self.assertFalse(KaabaLight(progress={'game': {'mode': 'broken'}})._can_go_on()); h.set_look(lang='en', theme='dark'); self.assertEqual(h.view.city('home'), 'Bury')
    def test_every_page_of_the_small_screen(self):
        for lang in ('en', 'ar'):
            for theme in P.THEMES:
                g = KaabaLight(lang, theme, home=(*BURY, 'Bury')); s = g.side; s.resize(600, 1024); s.show_menu(False); s.grab(); self.assertEqual(len(s.buttons), 3)
                for mode in G.MODES:
                    g.play(mode); G_ = g.view.game
                    while not G_.done:
                        self.assertEqual(len(s.hints()), 3); s.grab(); self.assertEqual(len(s.buttons), 2); self.assertEqual(s.compass.isHidden(), mode == 'sky'); s.buttons[0][1](); s.buttons[0][1](); s.grab(); self.assertEqual(len(s.buttons), 1); s.show_card(G_.target); s.grab(); s.show_game(); G_._right()
                    s.show_end(); s.grab()
    def test_a_lent_panel_is_not_hidden(self): g = KaabaLight(); home = QWidget(); g.side.setParent(home); g.side.show(); g.close(); self.assertFalse(g.side.isHidden())

class Words(unittest.TestCase):
    def test_every_language_is_complete(self):
        en = read('en.json'); self.assertEqual(set(en['cities']), set(G.CITIES) | {'home'}); self.assertEqual(set(en['modes']), set(G.MODES)); self.assertEqual(set(en['points']), set(G.POINTS)); self.assertEqual(set(en['points_in']), set(G.POINTS)); self.assertTrue(set(G.SIGNS) <= set(en['hints']))
        def same(a, b, at):
            self.assertEqual(type(a), type(b), at)
            if isinstance(a, dict): self.assertEqual(set(a), set(b), at); [same(a[k], b[k], at+'/'+k) for k in a]
            elif isinstance(a, list): self.assertEqual(len(a), len(b), at); [same(x, y, at) for x, y in zip(a, b)]
            else:
                self.assertEqual(bool(a.strip()), bool(b.strip()), at)
                for k in ('{n}', '{total}', '{city}', '{point}', '{km}'): self.assertEqual(k in a, k in b, at)
        for f in os.listdir(os.path.join(B, 'strings')):
            if f != 'arabic.json': same(en, read(f), f)
    def test_what_the_cards_say_about_direction_is_true(self):
        c = read('en.json')['cities']
        for city, word in (('jakarta', 'north-west'), ('london', 'south-east'), ('nairobi', 'north'), ('zanzibar', 'north'), ('tokyo', 'north-west'), ('newyork', 'north-east')): self.assertIn(word, c[city]['fact']); self.assertEqual(read('en.json')['points_in'][G.point(G.bearing(G.CITIES[city]))], word)
        self.assertEqual((G.point(G.on_flat_map(G.CITIES['tokyo'])), G.point(G.on_flat_map(G.CITIES['newyork']))), ('w', 'e')); la = G.CITIES['losangeles']; self.assertGreater(max(G.along(la, G.bearing(la), G.arc(la)*i/50)[0] for i in range(51)), 66.6)
    def test_every_file_is_there(self):
        for k in V.WORLD['tex']: self.assertTrue(os.path.exists(os.path.join(B, 'data', k+'.png')), k)
        for k in S.BACKGROUND+('send', 'nope', 'found', 'lamp', 'done'): self.assertTrue(os.path.exists(os.path.join(S.SOUNDS, k+'.mp3')), k)
    def test_sounds_follow_the_place(self): self.assertEqual((S.levels(True, 9)['birds'], S.levels(True, -9)['night'], S.levels(False, -9)['night'], S.levels(False, 40)['night']), (0, 0, 1, 0))
    def test_no_azaan_recording_means_silence(self): s = S.Sound(view()); s.timer.start(); self.assertFalse(s.begin_azaan()); s.azaan = '/nowhere/azaan.mp3'; self.assertFalse(s.begin_azaan()); s.stop()
    def test_it_takes_qt_only_from_the_mats_own_door(self):
        for d, _, fs in os.walk(os.path.dirname(V.__file__)):
            for f in fs:
                if f.endswith('.py') and f != 'qt.py':
                    with open(os.path.join(d, f), encoding='utf-8') as h:
                        text = h.read()
                    self.assertNotIn('from PyQt', text, f)
                    self.assertNotIn('from PySide', text, f)

if __name__ == '__main__': unittest.main()
