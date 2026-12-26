"""The tests the local_mosques pack came with (3.41), pointed at salaah/local_mosques. tests/test_ui.py runs them."""
import datetime, json, math, os, random, sys, tempfile, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen'); HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from PyQt6 import QtTest
from salaah.qt import QtCore, QtGui, QtWidgets
from salaah.local_mosques import LocalMosques, Panel, Places
from salaah.local_mosques import page as G, places as P, qr
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
REAL = os.environ.get('PLACES') or os.path.join(HERE, '..', 'assets', 'content', 'local', 'places.json')
try: import cv2, numpy as np
except ImportError: cv2 = None
def make(rows): f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8'); json.dump(dict(places=rows), f); f.close(); return Places(f.name)
def row(i, la, lo, **k): return {**dict(id=str(i), name=f'Mosque {i}', street=f'{i} High Street', town='Town', postcode=f'AA{i} 1AA', phone='0161 700 %04d' % i, lat=la, lon=lo), **k}
HOME = 53.6, -2.3
def twelve(): return make([row(i, HOME[0]+.01*(i+1)*math.cos(i*2.1), HOME[1]+.017*(i+1)*math.sin(i*2.1)) for i in range(12)])
def page(pl=None, at=HOME, **k): p = LocalMosques(pl or twelve(), **k); p.resize(1920, 1082); p.now = lambda: datetime.datetime(2026, 12, 23, 10); p.set_place(*at); p.grab(); return p
def tap(w, what):
    """Touch a button where it really is, as a finger would."""
    w.grab(); r = [r for r, x in w.spots if x[:len(what)] == what][-1]; c = r.center()
    if isinstance(w, Panel): f, x, y = w.fit; pt = QtCore.QPoint(int(c.x()*f+x), int(c.y()*f+y))
    else: f = w.fit[0]; pt = QtCore.QPoint(int(c.x()*f), int(c.y()*f))
    QtTest.QTest.mouseClick(w, QtCore.Qt.MouseButton.LeftButton, pos=pt)

class Lists(unittest.TestCase):
    def test_nearest_first(self): d = [x for x, _ in twelve().near(*HOME)]; self.assertEqual(d, sorted(d)); self.assertEqual(len(d), 12)
    def test_known_distance(self): self.assertAlmostEqual(P.miles(53.4808, -2.2426, 51.5074, -.1278), 163, delta=2)
    def test_which_way(self): self.assertAlmostEqual(math.degrees(P.bearing(53, -2, 54, -2)), 0, delta=.1); self.assertAlmostEqual(math.degrees(P.bearing(53, -2, 53, -1)), 90, delta=1)
    def test_far_ones_are_still_there(self): self.assertEqual(len(make([row(1, 54.6, -2.3)]).near(*HOME)), 1)
    def test_not_from_abroad(self): self.assertEqual(twelve().near(33.6, 73.), [])
    def test_broken_file(self): self.assertEqual(Places('/nowhere').all, []); self.assertEqual(len(make([dict(name='x'), 7, row(1, 53, -2), row(2, 'a', 3), row(3, 1, 1, name=' ')]).all), 1)
    def test_never_too_exact(self): self.assertEqual([P.rough(x) for x in (.1, .99, 1.2, 1.6, 7.4, 23, 38)], [0, 0, 1, 2, 7, 25, 40])
    def test_phone(self): f = lambda n: P.Place(row(1, 1, 1, phone=n)).ring; self.assertEqual(f('0161 763 6884'), 'tel:+441617636884'); self.assertEqual(f(''), ''); self.assertEqual(f('077991 320131'), '')
    def test_same_look_every_time(self): self.assertEqual([p.look for p in twelve().all], [p.look for p in twelve().all])

class Standing(unittest.TestCase):
    def test_none_on_another_or_on_you(self):
        r = random.Random(4); e = (-438, -367, 438, 321); keep = [(476, -443)]
        for _ in range(400):
            it = [(abs(r.gauss(0, 3)), r.random()*6.283*(1 if r.random() < .7 else .1)) for _ in range(r.randint(1, 5))]; at, ring = P.spread(it, 440, 357, 214, 196, (196, 214), e, keep)
            for i, a in enumerate(at):
                self.assertTrue(e[0]-1 <= a[0] <= e[2]+1 and e[1]-1 <= a[1] <= e[3]+1); self.assertGreater(math.hypot(a[0]/196, a[1]/214), .86)
                for b in at[:i]: self.assertGreater(math.hypot((a[0]-b[0])/214, (a[1]-b[1])/196), .84)
    def test_same_spot_twice(self): at, _ = P.spread([(.5, 1.)]*5, 440, 357, 214, 196, (196, 214), (-438, -367, 438, 321)); self.assertEqual(len({(round(x), round(y)) for x, y in at}), 5)
    def test_north_is_up(self): (x, y), = P.spread([(.9, 0.)], 440, 357, 214, 196, (196, 214), (-438, -367, 438, 321))[0]; self.assertLess(y, -200); self.assertAlmostEqual(x, 0, delta=2)

class Codes(unittest.TestCase):
    def test_shape(self):
        m = qr.code('hello'); self.assertEqual(len(m), 21); self.assertTrue(all(m[0][:7])); self.assertFalse(m[1][1])
    def test_too_long(self): self.assertRaises(StopIteration, qr.code, 'a'*200)
    @unittest.skipUnless(cv2, 'no reader here')
    def test_the_page_itself_can_be_read(self):
        """A photograph of the page, in every theme, by day and night: the code is found and says the right thing."""
        for theme in ('colour', 'light', 'dark'):
            for want in ('way', 'call'):
                p = page(theme=theme); p.do(('want', want)); r = p.code_box; im = p.grab(r.toAlignedRect().adjusted(-20, -20, 20, 20)).toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888); b = im.constBits(); b.setsize(im.sizeInBytes()); a = np.frombuffer(b, np.uint8).reshape(im.height(), im.bytesPerLine())[:, :im.width()*3].reshape(im.height(), im.width(), 3).copy(); self.assertEqual(cv2.QRCodeDetector().detectAndDecode(a)[0], p.place.way if want == 'way' else p.place.ring)

class Pages(unittest.TestCase):
    def test_five_and_further(self):
        p = page(); self.assertEqual([n for n, _, _ in p.shown], [1, 2, 3, 4, 5]); tap(p, ('turn', 1)); self.assertEqual([n for n, _, _ in p.shown], [6, 7, 8, 9, 10]); self.assertEqual(p.number(p.key), 6); p.turn(5); self.assertEqual(len(p.shown), 2); self.assertTrue(p.go_back()); self.assertEqual(p.page, 0); self.assertFalse(p.go_back())
    def test_touch_each_on_the_map(self):
        p = page()
        for _, _, x in p.shown[1:]: tap(p, ('pick', x.key)); self.assertEqual(p.key, x.key)
    def test_star_puts_it_first(self):
        p = page(); s = Panel(p); s.resize(634, 1082); k = p.shown[3][2].key; tap(s, ('pick', k)); got = []; p.changed.connect(lambda: got.append(1)); tap(p, ('star',)); self.assertEqual(p.ours, k); self.assertEqual(p.shown[0][2].key, k); self.assertEqual(p.key, k); self.assertTrue(got); self.assertEqual(len({x.key for _, _, x in p.list}), 12); tap(s, ('star',)); self.assertIsNone(p.ours); self.assertEqual(p.key, k)
    def test_time_on_either_screen(self):
        p = page(); s = Panel(p); s.resize(634, 1082); tap(p, ('star',)); tap(s, ('edit',)); self.assertEqual(p.editing, 795); tap(p, ('step', 1)); tap(s, ('step', 1)); tap(s, ('step', -1)); tap(p, ('done',)); self.assertEqual(p.time_of(p.key), 800); tap(p, ('edit',)); tap(s, ('remove',)); self.assertIsNone(p.time_of(p.key))
    def test_time_stays_in_the_day(self): p = page(); p.star(); p.edit(); [p.step(1) for _ in range(99)]; self.assertEqual(p.editing, G.LATE); [p.step(-1) for _ in range(199)]; self.assertEqual(p.editing, G.EARLY)
    def test_time_only_for_ours(self): p = page(); p.edit(); self.assertIsNone(p.editing)
    def test_leaving_the_card_forgets_what_was_not_done(self): p = page(); p.star(); p.edit(); p.step(1); p.pick(p.shown[1][2].key); self.assertIsNone(p.editing); self.assertEqual(p.times, {})
    def test_grown_up_first(self):
        asked = []; p = page(ask=asked.append); p.star(); self.assertIsNone(p.ours); asked[0](); self.assertIsNotNone(p.ours); p.edit(); self.assertIsNone(p.editing); asked[1](); self.assertEqual(p.editing, 795)
    def test_kept_and_brought_back(self):
        p = page(); p.pick(p.shown[2][2].key); p.star(); p.edit(); p.step(2); p.do(('done',)); s = json.loads(json.dumps(p.state())); q = page(); q.restore(s); self.assertEqual(q.key, p.ours); self.assertEqual(q.time_of(q.key), 805); self.assertEqual(q.number(q.key), 1)
        for bad in (None, 5, {}, dict(ours=7, times=4), dict(times={'a': dict(at='x')}), dict(ours='gone|X', times={'a': dict(at=99999)})): q.restore(bad); q.grab(); self.assertEqual(q.times, {})
    def test_asks_after_the_clocks_change(self):
        if not hasattr(__import__('time'), 'tzset'): return
        old = os.environ.get('TZ'); os.environ['TZ'] = 'Europe/London'; __import__('time').tzset()
        try:
            p = page(); p.star(); p.edit(); p.do(('done',)); self.assertFalse(p.doubt(p.key)); p.now = lambda: datetime.datetime(2027, 4, 2, 9); self.assertTrue(p.doubt(p.key)); s = Panel(p); s.resize(634, 1082); tap(s, ('still',)); self.assertFalse(p.doubt(p.key)); self.assertEqual(p.time_of(p.key), 795)
        finally: os.environ.pop('TZ') if old is None else os.environ.update(TZ=old); __import__('time').tzset()
    def test_ours_far_away(self):
        """The mosque of where you used to live comes first, and does not push the others into a heap."""
        rows = [row(i, HOME[0]+.004*(i+1), HOME[1]+.003*i) for i in range(6)]+[row(9, 51.5, -.1)]; p = page(make(rows)); p.restore(dict(ours='Mosque 9|AA9 1AA')); self.assertEqual(p.shown[0][2].name, 'Mosque 9'); self.assertLessEqual(p.ring_miles, 3); self.assertGreater(p.stand['Mosque 9|AA9 1AA'][1], 100)
    def test_nowhere(self):
        for at in ((None, None), (31.5, 74.3)): p = page(at=at); s = Panel(p); s.grab(); self.assertTrue(p.empty); self.assertIsNone(p.key); p.star(); p.edit(); p.turn(1); self.assertFalse(p.go_back())
    def test_no_phone(self): p = page(make([row(1, 53.61, -2.3, phone='')])); p.do(('want', 'call')); p.grab(); self.assertFalse([x for _, x in p.spots if x[0] == 'want'])
    def test_close(self): p = page(); s = Panel(p); s.resize(634, 1082); got = []; p.left.connect(lambda: got.append(1)); tap(s, ('close',)); self.assertEqual(got, [1])
    def test_every_dress(self):
        for t in ('colour', 'light', 'dark'):
            for up in (True, False):
                for lang in ('en', 'ur'): p = page(theme=t, lang=lang); s = Panel(p); p.set_sky(up); p.star(); p.edit(); self.assertFalse(p.grab().isNull() or s.grab().isNull())
    def test_other_sizes(self):
        for w, h in ((1920, 1080), (1280, 740), (1920, 1200), (900, 900)): p = page(); p.resize(w, h); p.star(); tap(p, ('edit',)); self.assertIsNotNone(p.editing)
    def test_small_repaint_keeps_every_button(self): p = page(); n = len(p.spots); p.star(); p.grab(); n = len(p.spots); f = p.map_box; p.grab(QtCore.QRect(200, 200, 200, 200)); self.assertGreaterEqual(len(p.spots), n)

@unittest.skipUnless(os.path.isfile(REAL), 'PLACES not given')
class Real(unittest.TestCase):
    def test_every_name_fits(self):
        pl = Places(REAL); self.assertGreater(len(pl.all), 1800); self.assertEqual(len(pl.by), len(pl.all)); p = LocalMosques(pl); p.resize(1920, 1082); q = QtGui.QPainter(im := QtGui.QImage(8, 8, QtGui.QImage.Format.Format_RGB32)); pen = G.Pen(q, '', False)
        for x in pl.all: px, h = pen.fit(666, 160, x.name, 46, least=22); self.assertLessEqual(h, 160, x.name); self.assertGreaterEqual(px, 27, x.name); self.assertLessEqual(len(x.way), 106)
        q.end()

if __name__ == '__main__': unittest.main()
