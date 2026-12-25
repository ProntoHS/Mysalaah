"""The tests the times_keeper pack came with (3.36), pointed at salaah/times_keeper. tests/test_ui.py runs them."""
import json, math, os, random, sys, time, unittest
from datetime import date, datetime, time as T, timedelta, timezone
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QEvent, QPointF = QtCore.QEvent, QtCore.QPointF
QMouseEvent = QtGui.QMouseEvent
QApplication = QtWidgets.QApplication
from salaah.times_keeper import view as V, sound as S, side as P, game as G, sky as K, load_words, TimesKeeper
APP = QApplication.instance() or QApplication([])
B = V.ASSETS; UK = timezone.utc

def read(f):
    with open(os.path.join(B, 'strings', f), encoding='utf-8') as h: return json.load(h)
def view(mode='set', seed=1, asr=2):
    v = V.KeeperView(load_words('en'), None, asr); v.heard = []; v.cards = []; v.over = []; v.chimed.connect(v.heard.append); v.cardOpened.connect(lambda *a: v.cards.append(a)); v.dayDone.connect(lambda: v.over.append(1)); v.game.today = K.Day.at(53.5933, -2.2966, date(2026, 12, 25), 0, None, asr); v.play(mode, random.Random(seed)); v.step(.001); return v
def run(v, secs=None, until=None, most=6000):
    n = 0
    while (n*.05 < secs) if secs else not until():
        v.step(.05); n += 1
        if n > most: raise AssertionError('never happened')
def days():
    for lat in (0, 21.4, 45, 53.6, 60, -34):
        for dec in (-23.4, -11, 0, 7, 23.4): yield K.Day(lat, dec)

class Sky(unittest.TestCase):
    def test_prayers_are_always_in_order(self):
        for d in days(): l = [d.first, d.start['fajr'], d.sunrise, d.start['dhuhr'], d.start['asr'], d.sunset, d.start['isha'], d.last]; self.assertEqual(l, sorted(l)); self.assertEqual(d.start['maghrib'], d.sunset)
    def test_each_sign_is_true_at_its_time(self):
        for d in days():
            s = d.start; self.assertAlmostEqual(d.sun(s['maghrib'])[0], K.HORIZON, 2); self.assertLess(abs(d.sun(s['dhuhr'])[0]-d.high), .6); self.assertAlmostEqual(d.shadow(s['asr']), d.noon_shadow+2*K.STICK, 2)
            for p in ('fajr', 'isha'): self.assertAlmostEqual(d.light(s[p]), -17, 1)
            self.assertLess(d.sun(d.sunrise)[1], 180); self.assertGreater(d.sun(d.sunset)[1], 180)      # up in the east, down in the west
    def test_the_other_asr_rule(self):
        for d in (K.Day(45, 0, asr=1), K.Day(53.6, -20, asr=1)): self.assertAlmostEqual(d.shadow(d.start['asr']), d.noon_shadow+K.STICK, 2)
    def test_known_times(self):
        for (lat, lon, day, off), want in (((21.4225, 39.8262, date(2026, 9, 13), 3), dict(dhuhr='12:18', maghrib='18:26')), ((53.5933, -2.2966, date(2026, 12, 25), 0), dict(dhuhr='12:11', maghrib='15:53'))):
            d = K.Day.at(lat, lon, day, off)
            for p, t in want.items(): h, m = t.split(':'); self.assertLess(abs(d.start[p]-int(h)-int(m)/60), 3/60, p)
    def test_the_apps_own_times_win(self):
        g = TimesKeeper(); t = dict(fajr=T(6, 20), dhuhr=T(12, 15), asr=T(14, 10), maghrib=T(15, 55), isha=T(18, 2)); g.set_place(53.5933, -2.2966, t, datetime(2026, 12, 25, 9, tzinfo=UK)); self.assertEqual([K.clock(v) for v in g.view.game.today.start.values()], ['06:20', '12:15', '14:10', '15:55', '18:02'])
        summer = dict(fajr='02:48', dhuhr='13:14', asr='18:50', maghrib='21:43', isha='00:10'); g.set_place(53.5933, -2.2966, summer, datetime(2026, 6, 21, 9, tzinfo=timezone(timedelta(hours=1)))); d = g.view.game.today; self.assertEqual(K.clock(d.start['isha']), '00:10'); self.assertGreater(d.start['isha'], 24)
        for odd in ({'asr': 'soon'}, {'dhuhr': T(3, 0)}, {'maghrib': None}, 'nonsense', {}): g.set_place(53.5933, -2.2966, odd, datetime(2026, 12, 25, 9, tzinfo=UK)); self.assertEqual(K.clock(g.view.game.today.start['maghrib']), '15:53')
    def test_a_day_with_no_dark_still_works(self):
        d = K.Day.at(65, 0, date(2026, 6, 21), 0); self.assertLess(d.start['fajr'], d.sunrise); self.assertGreater(d.start['isha'], d.sunset)
        for i in range(200): d.light(d.first+i*(d.last-d.first)/200); d.window(d.first+i*(d.last-d.first)/200)

class Rules(unittest.TestCase):
    def test_every_new_game_is_fair(self):
        for n in range(150):
            g = G.Game(); g.new('set', random.Random(n)); self.assertEqual(sorted(g.list), sorted(K.PRAYERS)); self.assertNotEqual(g.list, list(K.PRAYERS))
            g.new('read', random.Random(n)); self.assertEqual((len(g.list), set(g.list)), (G.SKIES, set(K.PRAYERS))); r = random.Random(n)
            while not g.done: self.assertEqual(g.day.window(g.moment), g.target); g.answer(g.target); g.pick_day(r)
            self.assertEqual(g.stars, G.SKIES)
    def test_the_skies_come_in_a_different_order_each_time(self):
        firsts = []
        for n in range(60): g = G.Game(); g.new('read', random.Random(n)); firsts.append(tuple(g.list[:5])); self.assertFalse(any(a == b for a, b in zip(g.list, g.list[1:])))
        self.assertGreater(len(set(firsts)), 30); self.assertEqual({f[0] for f in firsts}, set(K.PRAYERS))
    def test_stars(self):
        g = G.Game(); g.new('set', random.Random(1)); p = g.target; a = g.day.start[p]; self.assertEqual(g.call(a+.01)[:2], (True, True)); p = g.target; self.assertFalse(g.call(g.day.start[p]-.3)[0]); self.assertEqual((g.target, g.clue), (p, 1)); self.assertEqual(g.call(g.day.start[p]+.01)[:2], (True, False)); self.assertEqual((g.stars, g.at, g.clue), (1, 2, 0))
    def test_saved_games(self):
        for mode in G.MODES:
            a = G.Game(); a.new(mode, random.Random(9)); a.hint(); d = json.loads(json.dumps(a.dump())); b = G.Game(); self.assertTrue(b.load(d)); self.assertEqual(b.dump(), a.dump())
            for bad in ({}, None, 5, {'mode': 'x'}, dict(d, list=['fajr']), dict(d, at=99), dict(d, sky=[1]), dict(d, sky=['a', 'b']), dict(d, lit=['x']), dict(d, clue=9), dict(d, stars=4)): self.assertFalse(b.load(bad)); self.assertEqual(b.mode, '')

class Playing(unittest.TestCase):
    def finish(self, v):
        v.carry_on(); self.assertIsNotNone(v.review); run(v, until=lambda: v.over); self.assertTrue(v.finished); self.assertEqual(v.cards[-1], ('end', '')); self.assertEqual(v.rung, list(K.PRAYERS))
    def test_set_the_sky(self):
        v = view('set')
        for i in range(5): p = v.game.target; v.t = v.game.day.start[p]+.05; v.call(); self.assertEqual(v.cards[-1], ('fact', p)); v.call(); self.assertEqual(v.game.at, i+1); i < 4 and v.carry_on()
        self.assertEqual(v.game.stars, 5); self.finish(v)
    def test_read_the_sky(self):
        v = view('read')
        while not v.game.done:
            run(v, until=lambda: not v.slide); p = v.game.target; self.assertAlmostEqual(v.t, v.game.moment); wrong = next(k for k in K.PRAYERS if k != p); v.choose(wrong); self.assertEqual((v.game.target, v.heard[-1]), (p, 'nope')); v.choose(p); self.assertTrue(v.waiting); v.game.done or v.carry_on()
        self.assertEqual(v.game.stars, 0); self.finish(v)
    def test_keep_the_day(self):
        v = view('keep'); d = v.game.day; self.assertIs(d, v.game.today)
        for p in K.PRAYERS: v.call(); self.assertEqual(v.game.target, p); run(v, until=lambda: v.t >= d.start[p]+.01); v.call(); self.assertTrue(v.waiting); t = v.t; run(v, 3); self.assertEqual(v.t, t); p != 'isha' and v.carry_on()
        self.finish(v)
    def test_a_missed_prayer_sends_the_sun_back(self):
        v = view('keep'); d = v.game.day; run(v, until=lambda: v.game.slips); self.assertGreater(v.t, d.start['fajr']); run(v, until=lambda: not v.slide); self.assertLess(v.t, d.start['fajr']); self.assertEqual(v.game.target, 'fajr'); self.assertIn('Fajr', v.toast[0])
    def test_carry_on_mid_game(self):
        for mode in G.MODES:
            v = view(mode, 4); v.t = v.game.day.start[v.game.target]+.03; run(v, until=lambda: not v.slide); v.choose(v.game.target) if mode == 'read' else v.call(); self.assertEqual(v.game.at, 1); w = view(); self.assertTrue(w.restore(json.loads(json.dumps(v.progress())))); w.play('on'); self.assertEqual((w.game.at, w.game.target, w.waiting), (1, v.game.target, False)); run(w, 1)
    def test_nothing_happens_before_a_game_is_chosen(self):
        v = view(); v.menu(); v.call(); v.choose('fajr'); self.assertEqual(v.cards, []); run(v, 40)
    def test_the_view_always_shows_the_sun_or_its_glow(self):
        for d in days():
            for i in range(60):
                v = V.KeeperView(load_words('en')) if i == 0 else v; v.game.day = d; v.t = d.first+(d.last-d.first)*i/59; v.view = None; v._aim(0); v.matrix()
                for q in v.view: self.assertTrue(math.isfinite(q))
                L = V.towards(*d.sun(v.t)); f = sum(L[j]*v.fwd[j] for j in range(3)); up = d.sun(v.t)[0]
                if 0 < up < 60: self.assertGreater(f, 0); self.assertLess(abs(sum(L[j]*v.right[j] for j in range(3))/f*v.foc/v.asp), 1.02, (d.lat, d.dec, v.t))
    def test_the_two_screens_together(self):
        g = TimesKeeper(); saved = []; g.progressChanged.connect(saved.append); g.play('set'); v = g.view; p = v.game.target; v.t = v.game.day.start[p]+.02; v.call(); self.assertEqual(g.side.card, ('fact', p)); g.side._on(); self.assertIsNone(g.side.card); self.assertFalse(v.waiting)
        h = TimesKeeper(progress=json.loads(json.dumps(saved[-1]))); self.assertTrue(h._can_go_on()); h.play('on'); self.assertEqual(h.view.game.at, 1); self.assertFalse(TimesKeeper(progress={'game': {'mode': 'broken'}})._can_go_on())
    def test_every_page_of_the_small_screen(self):
        for lang in ('en', 'ar'):
            for theme in P.THEMES:
                g = TimesKeeper(lang, theme); s = g.side; s.resize(600, 1024); hits = []; s.modeTapped.connect(hits.append); s.grab(); self.assertEqual(len(s.buttons), 3)
                for mode in G.MODES:
                    g.play(mode); s.grab(); self.assertFalse(s.dial.isHidden()); G_ = g.view.game; self.assertEqual(len(s.buttons), 2); s.buttons[0][1](); self.assertEqual(G_.clue, 1); s.grab()
                    for p in K.PRAYERS: s.show_card('fact', p); s.grab(); self.assertTrue(s.dial.isHidden())
                    s.show_card('end'); s.grab()
    def test_a_lent_panel_is_not_hidden(self):
        QWidget = QtWidgets.QWidget
        g = TimesKeeper(); home = QWidget(); g.side.setParent(home); g.side.show(); g.close(); self.assertFalse(g.side.isHidden())

class Words(unittest.TestCase):
    def test_every_language_is_complete(self):
        en = read('en.json'); ar = read('arabic_names.json'); self.assertEqual(set(ar), set(K.PRAYERS)); self.assertEqual(set(en['prayers']), set(K.PRAYERS)); self.assertEqual(set(en['modes']), set(G.MODES))
        def same(a, b, at):
            self.assertEqual(type(a), type(b), at)
            if isinstance(a, dict): self.assertEqual(set(a), set(b), at); [same(a[k], b[k], at+'/'+k) for k in a]
            else:
                self.assertTrue(b.strip(), at)
                for k in ('{n}', '{total}', '{prayer}', '{time}'): self.assertEqual(k in a, k in b, at)
        for f in os.listdir(os.path.join(B, 'strings')):
            if f != 'arabic_names.json': same(en, read(f), f)
    def test_hints_never_give_the_answer(self):
        w = read('en.json')
        for p, it in w['prayers'].items():
            for k in it:
                if k == 'sign' or k.startswith('more'): self.assertFalse(any(w['prayers'][q]['name'].lower() in it[k].lower() for q in K.PRAYERS), (p, k))
    def test_every_file_is_there(self):
        for k in V.WORLD['tex']: self.assertTrue(os.path.exists(os.path.join(B, 'data', k+'.png')), k)
        for k in S.BACKGROUND+('lamp', 'nope', 'found'): self.assertTrue(os.path.exists(os.path.join(S.SOUNDS, k+'.mp3')), k)
    def test_sounds_follow_the_day(self):
        self.assertEqual((S.levels(50, False)['night'], S.levels(-17, False)['birds'], S.levels(-17, False)['night']), (0, 0, 1)); self.assertGreater(S.levels(2, True)['birds'], S.levels(50, True)['birds'])
    def test_no_azaan_recording_means_silence(self):
        s = S.Sound(view()); s.timer.start(); self.assertFalse(s.begin_azaan()); s.azaan = '/nowhere/azaan.mp3'; self.assertFalse(s.begin_azaan()); s.stop()
    def test_it_takes_qt_only_from_the_mats_own_door(self):
        for f in os.listdir(os.path.dirname(V.__file__)):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(os.path.dirname(V.__file__), f), encoding='utf-8') as h: self.assertNotRegex(h.read(), r'(?m)^\s*(from|import) (PyQt|PySide)', f)
