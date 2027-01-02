"""The tests the our_world pack came with (3.41), pointed at salaah/our_world. tests/test_ui.py runs them."""
import datetime, json, math, os, random, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from PyQt6 import QtTest
from salaah.qt import QtCore, QtGui, QtWidgets
from salaah.our_world import Globe, OurWorld, Panel, Towns, sky
from salaah.our_world import globe as B, page as G, towns as W
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); REAL = os.environ.get('APP') or os.path.join(HERE, '..'); UTC = datetime.timezone.utc
ROWS = [['Karachi', 'PK', 24.861, 67.010, 'Asia/Karachi', ['Karatschi']], ['Istanbul', 'TR', 41.014, 28.950, 'Europe/Istanbul', ['Constantinople']], ['Jakarta', 'ID', -6.215, 106.845, 'Asia/Jakarta', []], ['London', 'GB', 51.509, -.126, 'Europe/London', []], ['Cairo', 'EG', 30.063, 31.250, 'Africa/Cairo', []], ['Mecca', 'SA', 21.427, 39.826, 'Asia/Riyadh', []], ['Jerusalem', 'IL', 31.769, 35.216, 'Asia/Jerusalem', []], ['East Jerusalem', 'PS', 31.783, 35.234, 'Asia/Hebron', ['Jerusalem-Est']],
        ['New York City', 'US', 40.714, -74.006, 'America/New_York', []], ['Lagos', 'NG', 6.455, 3.394, 'Africa/Lagos', []], ['Dhaka', 'BD', 23.710, 90.407, 'Asia/Dhaka', []], ['Suva', 'FJ', -18.142, 178.442, 'Pacific/Fiji', []], ['Kabul', 'AF', 34.528, 69.172, 'Asia/Kabul', []], ['Shūrā', 'IR', 32., 52., 'Nowhere/Nothing', []]]
def make(rows=ROWS, **k): f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8'); json.dump(dict(countries=dict(PK='Pakistan', TR='Turkey', ID='Indonesia', GB='United Kingdom', EG='Egypt', SA='Saudi Arabia', IL='Israel', PS='Palestinian Territory', US='United States', NG='Nigeria', BD='Bangladesh', FJ='Fiji', AF='Afghanistan', IR='Iran'), cities=rows), f); f.close(); return Towns(f.name)
NOON = datetime.datetime(2026, 12, 26, 12, 20, tzinfo=UTC)
def spin(s):
    t = time.time()
    while time.time()-t < s: APP.processEvents()
def page(now=NOON, **k): p = OurWorld(make(), **k); p.resize(1920, 1080); p.now = lambda: now; p.set_place(53.5933, -2.2966, 'Bury', 'Europe/London'); return p
def both(**k): p = page(**k); s = Panel(p); s.resize(633, 1080); p.show(); s.show(); spin(.05); return p, s
def tap(w, what):
    """Touch a button where it really is, as a finger would."""
    w.grab(); l = w.spots if isinstance(w, Panel) else w.globe_spots+w.card_spots; r = [r for r, x in l if x[:len(what)] == what][-1]; c = r.center()
    if isinstance(w, Panel): f, x, y = w.fit; pt = QtCore.QPoint(int(c.x()*f+x), int(c.y()*f+y))
    else: f = w.fit[0]; pt = QtCore.QPoint(int(c.x()*f), int(c.y()*f))
    QtTest.QTest.mouseClick(w, QtCore.Qt.MouseButton.LeftButton, pos=pt)
def drag(w, a, b, slow=False):
    M = QtCore.Qt.MouseButton; send = lambda k, p, bt: APP.sendEvent(w, QtGui.QMouseEvent(k, QtCore.QPointF(*p), w.mapToGlobal(QtCore.QPointF(*p)), M.LeftButton if k != QtCore.QEvent.Type.MouseMove else M.NoButton, bt, QtCore.Qt.KeyboardModifier.NoModifier)); T = QtCore.QEvent.Type; send(T.MouseButtonPress, a, M.LeftButton)
    for i in range(1, 9): time.sleep(.01); send(T.MouseMove, (a[0]+(b[0]-a[0])*i/8, a[1]+(b[1]-a[1])*i/8), M.LeftButton)
    time.sleep(.15 if slow else 0); send(T.MouseButtonRelease, b, M.NoButton)

class Sky(unittest.TestCase):
    def test_sun_stands_over(self):
        lat, lon = sky.over(datetime.datetime(2026, 6, 21, 12, 2, tzinfo=UTC)); self.assertAlmostEqual(lat, 23.4, delta=.1); self.assertAlmostEqual(lon, 0, delta=1.); self.assertAlmostEqual(sky.over(datetime.datetime(2026, 12, 21, 0, 0, tzinfo=UTC))[0], -23.4, delta=.1)
    def test_the_line_is_where_the_prayer_begins(self):
        """Whoever stands on the line has the prayer beginning at that very moment."""
        for p in sky.PRAYERS:
            for n in (NOON, NOON.replace(month=6), NOON.replace(hour=23)):
                l = sky.line(p, n); self.assertGreater(len(l), 12)
                for lat, lon in l: h = sky.begins(p, lat, lon, n.date()); d = (h-n.hour-n.minute/60+12) % 24-12; self.assertLess(abs(d), .02, (p, lat, lon))
    def test_sunset_line_is_the_edge_of_night(self):
        s = B.vector(*sky.over(NOON))
        for lat, lon in sky.line('maghrib', NOON): self.assertAlmostEqual(math.degrees(math.asin(sum(a*b for a, b in zip(s, B.vector(lat, lon))))), -.833, delta=.12)
    def test_no_dark_night(self): self.assertIsNone(sky.begins('isha', 60, 0, datetime.date(2026, 6, 20))); self.assertIsNotNone(sky.begins('isha', 60, 0, datetime.date(2026, 6, 20), borrow=True))

class Ball(unittest.TestCase):
    def test_names_ready_bit_by_bit(self): t = make(); self.assertTrue(t.prepare(5)); self.assertEqual(t.find('cai')[0].name, 'Cairo'); self.assertFalse(t.prepare(5)); self.assertEqual(len(t._folded), len(t.rows))
    def test_there_and_back(self):
        r = random.Random(3)
        for _ in range(300):
            v = B.View(r.uniform(-60, 60), r.uniform(-180, 180)); a, b = r.uniform(-80, 80), r.uniform(-179, 179); x, y, z = v.see(B.vector(a, b))
            if z > .05: c, d = v.under(x, y); self.assertAlmostEqual(a, c, delta=1e-6); self.assertAlmostEqual((b-d+180) % 360-180, 0, delta=1e-6)
    def test_beside_the_ball(self): self.assertIsNone(B.View(0, 0).under(.9, .9))
    def test_shortest_way(self): m = B.place(B.along(B.vector(0, 170), B.vector(0, -170), .5)); self.assertAlmostEqual(abs(m[1]), 180, delta=.01)
    def test_other_side_of_the_world(self): v = B.along(B.vector(20, 30), B.vector(-20, -150), .5); self.assertAlmostEqual(sum(q*q for q in v), 1, delta=.01)
    def test_makkah_is_that_way(self): self.assertAlmostEqual(G.towards(53.59, -2.3), 118, delta=2); self.assertAlmostEqual(G.towards(-6.2, 106.8), 295, delta=2)
    def test_the_map_is_in_the_right_place(self):
        """Land is land and sea is sea, where we know which it is: this is what was wrong before."""
        im = QtGui.QImage(os.path.join(os.path.dirname(HERE), 'assets', 'our-world', 'data', 'earth-light.png')); at = lambda a, b: QtGui.QColor(im.pixel(int((b+180)/360*im.width()), int((90-a)/180*im.height()))).red(); own = QtGui.QImage(os.path.join(os.path.dirname(HERE), 'assets', 'our-world', 'data', 'earth.jpg')); hue = lambda a, b: (lambda c: c.red()-c.blue())(QtGui.QColor(own.pixel(int((b+180)/360*own.width()), int((90-a)/180*own.height()))))
        for a, b in ((53.4, -2.0), (21.4, 40.4), (30, 31), (-25, 134), (-20, 47), (52, 0.), (13, 77), (-34, 19.5), (40, -75.5), (36, 138)): self.assertLess(at(a, b), 230, (a, b)); self.assertGreater(hue(a, b), 12, (a, b))
        for a, b in ((53.7, -5.4), (20.5, 38.2), (56, 3), (15, 65), (-35, 25), (39, -68), (0, -25), (-40, 150), (27, 51)): self.assertGreater(at(a, b), 230, (a, b)); self.assertLess(hue(a, b), 12, (a, b))

class Lists(unittest.TestCase):
    def test_find(self): t = make(); self.assertEqual([x.name for x in t.find('ka')], ['Karachi', 'Kabul']); self.assertEqual(t.find('constan')[0].name, 'Istanbul'); self.assertEqual(t.find('shu')[0].name, 'Shūrā'); self.assertEqual(t.find('zz'), []); self.assertEqual(t.find(' '), [])
    def test_names(self): t = make(); self.assertEqual(t.find('mak')[0].name, 'Makkah'); l = t.find('al quds')+t.find('alquds'); self.assertEqual([(x.name, x.country) for x in t.find('alq')], [('Al-Quds', '')]); self.assertEqual(t.find('jerus')[0].name, 'Al-Quds')
    def test_touch(self): t = make(); self.assertEqual(t.at(25.5, 66).name, 'Karachi'); self.assertIsNone(t.at(0, -30)); self.assertEqual(t.at(-18, -179.5).name, 'Suva')
    def test_broken(self): self.assertEqual(Towns('/nowhere').all, []); self.assertEqual(len(make([['x'], 5, ['A', 'B', 'c', 1, 'z'], ROWS[0]]).all), 1)
    def test_unknown_time_zone(self): t = make().find('shu')[0]; self.assertEqual(t.clock(NOON).strftime('%H:%M'), '15:20')

@unittest.skipUnless(Globe.get() is not None, 'this needs a desktop with graphics')
class Pages(unittest.TestCase):
    def test_ready(self): self.assertTrue(page().ready)
    def test_opens_on_you_and_makkah(self):
        p, _ = both()
        for v in (p.me.v, G.K): self.assertGreater(p.spot(v)[1], .5)
    def test_where_it_is_maghrib(self):
        p = page(); l, soon = p.reached('maghrib'); self.assertFalse(soon); self.assertIn('Kabul', [t.name for _, t in l])
        for d, t in l: self.assertLessEqual(d, 75); c, times, _ = p.day_of(t); n = c.hour*60+c.minute; self.assertAlmostEqual((n-dict(times)['maghrib']) % 1440, d, delta=1.1)
    def test_out_at_sea(self):
        p = page(); seen = set()
        for h in range(24): p.now = lambda h=h: NOON.replace(hour=h); l, s = p.reached('dhuhr'); seen.add(s); self.assertLessEqual(len(l), 3); p.repaint() if p.isVisible() else p.grab()
        self.assertEqual(seen, {True, False})
    def test_turn_with_a_finger(self):
        p, _ = both(); a = p.view.lon; drag(p, (500, 500), (700, 500), True); self.assertAlmostEqual((a-p.view.lon) % 360, 200/505*57.3/math.cos(math.radians(p.view.lat)), delta=3); b = p.view.lon; spin(.2); self.assertAlmostEqual(b, p.view.lon); drag(p, (500, 500), (500, -4000), True); self.assertGreaterEqual(p.view.lat, -88)
    def test_a_push_carries_on_and_stops(self): p, _ = both(); p.calm = lambda: True; drag(p, (400, 500), (700, 500)); a = p.view.lon; spin(.3); self.assertNotAlmostEqual(a, p.view.lon, delta=.5); spin(3.2); b = p.view.lon; spin(.2); self.assertAlmostEqual(b, p.view.lon); self.assertFalse(p.beat.isActive())
    def test_touch_a_town_on_the_ground(self):
        p, _ = both(); spin(.1); a, z = p.spot(B.vector(30.06, 31.25)); f = p.fit[0]; QtTest.QTest.mouseClick(p, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(a.x()*f), int(a.y()*f))); self.assertEqual(p.town.name, 'Cairo'); spin(1.4); self.assertGreater(p.spot(p.town.v)[1], .5); self.assertTrue(p.go_back()); self.assertEqual(p.mode, 'main'); self.assertFalse(p.go_back())
    def test_add_a_place(self):
        for big in (True, False):
            p, s = both(); w = p if big else s; got = []; p.changed.connect(lambda: got.append(1)); tap(w, ('add',)); [tap(w, ('key', c)) for c in 'jakx']; self.assertEqual(p.results, []); tap(w, ('key', 'less')); tap(w, ('town',)); self.assertEqual(p.town.name, 'Jakarta'); tap(w, ('keep',)); tap(w, ('who', 'aunt')); self.assertEqual([(a, t.name) for a, t in p.family], [('aunt', 'Jakarta')]); self.assertTrue(got); tap(w, ('home',)); tap(w, ('town', p.family[0][1])); tap(w, ('remove',)); self.assertEqual(p.family, [])
    def test_room_for_four(self):
        p, _ = both()
        for n in ('jakarta', 'cairo', 'kabul', 'lagos', 'london'): p.pick(p.towns.find(n)[0]); p.do(('keep',)); p.do(('who', 'friends')); p.grab()
        self.assertEqual(len(p.family), 4); p.pick(p.towns.find('cairo')[0]); p._keep('aunt'); self.assertEqual(len(p.family), 4)
    def test_grown_up_first(self): asked = []; p = page(ask=asked.append); p.pick(p.towns.find('cairo')[0]); p.do(('keep',)); self.assertEqual(p.mode, 'town'); asked[0](); self.assertEqual(p.mode, 'who')
    def test_kept_and_brought_back(self):
        p = page(); p.pick(p.towns.find('cairo')[0]); p.do(('keep',)); p.do(('who', 'uncle')); q = page(); q.restore(json.loads(json.dumps(p.state()))); self.assertEqual([(w, t.key) for w, t in q.family], [(w, t.key) for w, t in p.family])
        for bad in (None, 4, {}, dict(family=3), dict(family=[4, {}, dict(who='x', town=['a', 'b', 'c', 1, 2, 'z']), dict(who='aunt', town=['a', 'b', 'c', 'q', 2, 'z']), dict(who='aunt', town=['a', 'b', 'c', 999, 2, 'z'])])): q.restore(bad); self.assertEqual(q.family, [])
    def test_watch_it_go_round(self):
        p, s = both(); own = G.ROUND; G.ROUND = 2.5
        try: tap(s, ('watch',)); spin(.8); self.assertGreater(p.running, 4); a = p.view.lon; spin(.4); self.assertNotAlmostEqual(a, p.view.lon, delta=3); spin(2.2); self.assertIsNone(p.running)
        finally: G.ROUND = own
        tap(p, ('watch',)); spin(.2); tap(p, ('watch',)); self.assertIsNone(p.running); spin(1.5); self.assertFalse(p.beat.isActive())
    def test_nothing_runs_unseen(self): p, _ = both(); p.watch(); spin(.1); p.hide(); self.assertFalse(p.beat.isActive() or p.minute.isActive()); self.assertIsNone(p.running)
    def test_still_means_still(self): p, _ = both(); spin(1.3); n = []; o = p.update; p.update = lambda *a: n.append(1) or o(*a); spin(.6); self.assertFalse(p.beat.isActive() or p.straight); self.assertEqual(n, [])
    def test_hush(self):
        p, _ = both(); spin(.2); p.watch(); spin(.5); p.hush(); self.assertFalse(p.beat.isActive() or p.straight or p.glass and p.glass.isVisible()); self.assertIsNone(p.running); a = p.view.lon; spin(.3); self.assertEqual(a, p.view.lon); p.home(); spin(1.6); self.assertGreater(p.spot(G.K)[1], .5)
    def test_everyone(self): p, s = both(); tap(s, ('everyone',)); self.assertTrue(p.all_ways); spin(1.3); self.assertGreater(p.spot(G.K)[1], .99); tap(p, ('prayer', 'asr')); self.assertFalse(p.all_ways)
    def test_mats(self): p = page(); p.set_mats(3, [(51, 0), (24, 55)]); p.grab(); self.assertEqual(p.count, 3); p.set_mats(0, [(1, 2)]); self.assertEqual(p.others, [])
    def test_your_own_times_are_left_to_the_banner(self): p, _ = both(); tap(p, ('you',)); self.assertIs(p.town, p.me); p.grab(); self.assertFalse([1 for _, x in p.card_spots if x[0] in ('keep', 'remove')])
    def test_no_place_set(self): p = page(); p.set_place(None, None); p.grab(); Panel(p).grab(); p.do(('you',)); self.assertEqual(p.mode, 'main')
    def test_close(self): p, s = both(); got = []; p.left.connect(lambda: got.append(1)); tap(s, ('close',)); self.assertEqual(got, [1])
    def test_slows_itself_down(self):
        """On a mat that is slow, whichever way it moves; and still, it is always drawn whole."""
        g = Globe.get(); own, show, was = g._draw, g.show, []
        for direct in (True, False):
            OurWorld.direct, OurWorld.level, OurWorld.missed = direct, 0, 0; p, _ = both(); spin(.3); was = []; g._draw = lambda t, c, size, qt: (was.append(size), time.sleep(.045), own(t, c, size, qt))[2]
            try: p.pick(p.towns.find('jakarta')[0]); spin(2.2); self.assertGreater(OurWorld.level, 0); self.assertEqual(was[-1], 1.); self.assertLess(min(was), 1.); p.hide()
            finally: del g._draw; OurWorld.direct, OurWorld.level = True, 0
    def test_moves_on_a_window_of_its_own(self):
        """And takes it away afterwards, with the same picture under it."""
        p, _ = both(); spin(.3); g = Globe.get(); own = g.show; n = []; g.show = lambda *a: (n.append(1), own(*a))[1]
        try: p.pick(p.towns.find('jakarta')[0]); spin(.6); self.assertTrue(p.straight and p.glass.isVisible() and n); spin(1.4); self.assertFalse(p.straight or p.glass.isVisible()); self.assertIsNotNone(p.still)
        finally: del g.show
    def test_no_window_to_be_had(self):
        """It waits a moment, then moves on the page itself; after three times it stops asking."""
        OurWorld.direct = True; OurWorld.missed = 0; G.Glass.isExposed = lambda s: False
        try:
            p, _ = both(); spin(.2)
            for n in ('jakarta', 'lagos', 'jakarta'): self.assertTrue(OurWorld.direct); p.pick(p.towns.find(n)[0]); spin(2.2); self.assertGreater(p.spot(p.town.v)[1], .4); self.assertFalse(p.straight or p.beat.isActive())
            self.assertFalse(OurWorld.direct)
        finally: del G.Glass.isExposed; OurWorld.direct = True; OurWorld.missed = 0
    def test_every_dress(self):
        for t in ('colour', 'light', 'dark'):
            for lang in ('en', 'ur'):
                p = page(theme=t, lang=lang); s = Panel(p); s.resize(633, 1080)
                for h in (('prayer', 'fajr'), ('everyone',), ('makkah',), ('you',), ('add',), ('key', 'k'), ('town', p.towns.find('cairo')[0]), ('keep',)): p.do(h); self.assertFalse(p.grab().isNull() or s.grab().isNull())
    def test_other_sizes(self):
        for w, h in ((1920, 1080), (1280, 740), (1920, 1200), (900, 900)): p = page(); p.resize(w, h); tap(p, ('prayer', 'isha')); self.assertEqual(p.prayer, 'isha')
    def test_no_graphics(self):
        own = Globe.one, Globe.failed; Globe.one, Globe.failed = None, True
        try: p = page(); self.assertFalse(p.ready); p.grab()
        finally: Globe.one, Globe.failed = own

@unittest.skipUnless(os.path.isdir(REAL), 'APP not given')
class Real(unittest.TestCase):
    def test_same_times_as_the_app(self):
        sys.path.insert(0, REAL); from salaah.prayer_times import times_for, Place; t = Towns(os.path.join(REAL, 'assets', 'content', 'cities.json')); r = random.Random(5); self.assertGreater(len(t.rows), 30000)
        for _ in range(800):
            x = r.choice(t.all); d = datetime.date(2026, 1, 1)+datetime.timedelta(days=r.randrange(365)); k = r.choice((1, 2)); a = times_for(d, Place(x.lat, x.lon), 'hanafi' if k == 2 else 'standard', 0.)
            for p in sky.PRAYERS: b = sky.begins(p, x.lat, x.lon, d, k, p in ('fajr', 'isha')); self.assertEqual(None if b is None else (math.ceil(b*60-1e-6) if p == 'maghrib' else round(b*60)) % 1440, None if a[p] is None else a[p].hour*60+a[p].minute, (x.name, d, p))
    def test_always_something_to_show(self):
        """Every prayer, all day: how often it is out over the sea with nowhere even near."""
        p = OurWorld(Towns(os.path.join(REAL, 'assets', 'content', 'cities.json'))); none = 0
        for m in range(0, 1440, 15):
            for k in sky.PRAYERS: l, _ = p.reached(k, NOON.replace(hour=m//60, minute=m % 60)); none += not l
        self.assertEqual(none, 0)

if __name__ == '__main__': unittest.main()
