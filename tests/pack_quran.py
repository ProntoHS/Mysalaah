"""The tests the quran_room pack came with (3.38; version 4 of the pack since), pointed at salaah/quran_room. tests/test_ui.py runs them."""
import json, os, re, sys, time, types, unittest
if not (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QEvent = QtCore.QEvent
QPointF = QtCore.QPointF
QColor = QtGui.QColor
QImage = QtGui.QImage
QMouseEvent = QtGui.QMouseEvent
QApplication = QtWidgets.QApplication
QStackedWidget = QtWidgets.QStackedWidget
QVBoxLayout = QtWidgets.QVBoxLayout
QLabel = QtWidgets.QLabel
QWidget = QtWidgets.QWidget
from salaah.quran_room import Glide, Panel, Places, QuranRoom, Repeat, Stage, load_words
from salaah.quran_room import stage as S, juz as J, room as R, panel as P, glide as G
APP = QApplication.instance() or QApplication([]); GL = Stage.get() is not None; gl = unittest.skipUnless(GL, 'this needs a desktop with graphics'); W, H = 1920, 1080
SURAHS = [types.SimpleNamespace(number=i+1, arabic='سورة', name=f'Surah {i+1}', meaning=f'Meaning {i+1}', place='medinan' if i+1 in S.MADINAN else 'meccan', verses=v) for i, v in enumerate(J.VERSES)]
def until(ok, secs=20):
    t = time.time()
    while not ok() and time.time()-t < secs: APP.processEvents()
    return ok()
def tap(w, p, to=None):
    a, b = QPointF(p), QPointF(to if to is not None else p); left, no = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    w.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, a, a, left, left, no)); w.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease, b, b, left, Qt.MouseButton.NoButton, no))
def grid(im, n=24): im = im.convertToFormat(QImage.Format.Format_RGB32).scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); return [(c.red(), c.green(), c.blue()) for y in range(n) for x in range(n) for c in [im.pixelColor(x, y)]]
def apart(a, b): return sum(abs(p-q) for u, v in zip(a, b) for p, q in zip(u, v))/len(a)/3
PAINTED = False       # these are of the 3D room, which the line themes still have; tests/test_painted_quran.py runs them again on the paintings (3.50)
def room(size=(W, H), juz=None, place=None, case=0, view=None, **k): p = Places(); p.place = place; r = QuranRoom(SURAHS, p, **k); r.resize(*size); r.case = case; r.view = view or ('juz' if juz else 'surah'); r.juz = juz; r.paintings = PAINTED; return r

class Divisions(unittest.TestCase):
    def test_every_verse_is_in_one_volume_and_in_order(self):
        for d in J.DIVISIONS:
            l = [(s, v, n) for n in range(1, 31) for s, a, b in J.parts(n, d) for v in range(a, b+1)]; self.assertEqual(len(l), 6236); self.assertEqual([e[:2] for e in l], [(s+1, v+1) for s, k in enumerate(J.VERSES) for v in range(k)]); self.assertTrue(all(J.juz_of(s, v, d) == n for s, v, n in l))
    def test_the_two_ways_differ_in_seven_places(self): self.assertEqual([i+1 for i in range(30) if J.MADINAH[i] != J.INDOPAK[i]], [4, 7, 11, 14, 20, 21, 23])
    def test_known_ones(self): self.assertEqual(J.parts(1), [(1, 1, 7), (2, 1, 141)]); self.assertEqual(J.parts(5), [(4, 24, 147)]); self.assertEqual(J.parts(30)[0], (78, 1, 40)); self.assertEqual(J.parts(30)[-1], (114, 1, 6)); self.assertEqual(J.juz_of(2, 255), 3); self.assertEqual(J.juz_of(36, 27), 22); self.assertEqual(J.juz_of(36, 27, 'indopak'), 23)
    def test_no_such_verse(self): self.assertFalse(any(J.real(*p) for p in ((0, 1), (115, 1), (1, 8), (1, 0), ('1', 1), (1, 1.5)))); self.assertTrue(J.real(114, 6))

class Memory(unittest.TestCase):
    def test_place_and_ribbons_come_back(self):
        p = Places(); self.assertTrue(p.at(36, 12)); self.assertFalse(p.at(36, 12)); p.ribbon(2, 255); p.ribbon(67, 1); q = Places(json.loads(json.dumps(p.dump()))); self.assertEqual((q.place, q.ribbons), ((36, 12), [(2, 255), (67, 1)])); self.assertFalse(q.ribbon(2, 255)); self.assertEqual(q.ribbons, [(67, 1)])
    def test_a_glance_does_not_lose_the_place(self):
        p = Places(); p.at(36, 12); self.assertFalse(p.look(67, 1, 100.)); self.assertFalse(p.look(67, 1, 119.)); p.closed(); self.assertFalse(p.look(18, 1, 130.)); self.assertEqual(p.place, (36, 12)); self.assertTrue(p.look(18, 10, 131.)); self.assertEqual(p.place, (18, 10)); p.closed(); self.assertFalse(p.look(67, 1, 200.)); self.assertTrue(p.look(67, 1, 221.)); self.assertEqual(p.place, (67, 1))
        p.closed(); p.at(36, 12); self.assertFalse(p.look(36, 1, 300.)); self.assertFalse(p.look(36, 1, 310.)); self.assertTrue(p.look(36, 5, 311.)); p.closed(); self.assertFalse(p.look(36, 5, 400.)); self.assertTrue(p.look(36, 9, 401.))
    def test_no_more_than_five(self): p = Places(); [p.ribbon(s, 1) for s in range(1, 9)]; self.assertEqual(p.ribbons, [(s, 1) for s in range(4, 9)])
    def test_a_place_that_is_not_in_the_quran_is_not_kept(self): p = Places(); self.assertFalse(p.at(1, 8)); self.assertFalse(p.ribbon(115, 1)); self.assertIsNone(p.place); self.assertEqual(p.ribbons, [])
    def test_favourites(self):
        p = Places(); self.assertEqual(p.favourites(), [36, 67, 18]); p.opened(112); self.assertEqual(p.favourites(), [36, 67, 18]); p.opened(112); p.opened(112); p.opened(18); p.opened(18); self.assertEqual(p.favourites(), [112, 18, 36])
    def test_a_damaged_save_is_an_empty_one(self):
        for s in (None, 3, [], 'x', {'place': 5}, {'place': [1]}, {'place': [1, 99]}, {'place': [True, 1]}, {'ribbons': 4}, {'ribbons': [3, None, [0, 0], ['a', 1]]}, {'opens': [1]}, {'opens': {'x': 1, '5': 'y', '900': 2, '-1': 3}}): p = Places(s); self.assertEqual((p.place, p.ribbons, p.opens), (None, [], {}), s)

class Saying(unittest.TestCase):
    def run_(self, r, most=999):
        out = [r.verse]
        while len(out) < most:
            v, _ = r.after()
            if v is None: return out
            out.append(v)
    def test_the_order(self):
        self.assertEqual(self.run_(Repeat(5, 5, 3)), [5]*3); self.assertEqual(self.run_(Repeat(1, 3)), [1, 2, 3]); self.assertEqual(self.run_(Repeat(1, 2, 2, 2)), [1, 1, 2, 2]*2); self.assertEqual(self.run_(Repeat(4, 2)), [2, 3, 4]); self.assertEqual(len(self.run_(Repeat(1, 7, 10, 10))), 700)
    def test_the_gap_and_the_end(self): r = Repeat(1, 1, 2, wait=True); self.assertEqual(r.after(), (1, True)); self.assertEqual(r.after(), (None, True)); self.assertEqual(r.after(), (None, False)); self.assertEqual(r.start(), 1); self.assertEqual(r.after(), (1, True))

class Taps(unittest.TestCase):
    def test_every_surah_is_in_one_bookcase(self): self.assertEqual([c*S.EACH+i+1 for c in range(3) for i in range(S.books(c))], list(range(1, 115))); self.assertEqual(S.books(S.JUZ), 30)
    def test_every_book_answers(self):
        for k in ({}, dict(lang='ur')):
            for size in ((1920, 1080), (1920, 1200), (1280, 720)):
                for c in range(3):
                    r = room(size, case=c, **k)
                    for i in range(38):
                        b = r.book_box(i); self.assertGreater(b.width(), size[0]*.043)
                        for f in (.08, .3, .5, .7, .85): self.assertEqual(r.hit(QPointF(b.center().x(), b.top()+b.height()*f)), ('surah', c*38+i+1, 1), (c, i, f))
                r = room(size, view='juz', **k)
                for i in range(30): self.assertEqual(r.hit(r.book_box(i).center()), ('juz', i+1))
    def test_they_run_the_way_the_language_does(self):
        for lang, way in (('en', 1), ('ur', -1)): r = room(lang=lang); self.assertGreater(way*(r.book_box(1).x()-r.book_box(0).x()), 0); self.assertGreater(way*(S.along(1, r.rtl)-S.along(0, r.rtl)), 0); self.assertEqual(list(r.arrows()), ['right' if way > 0 else 'left'])
    def test_the_arrows(self):
        for k in ({}, dict(lang='ar')):
            for c, to in ((0, [1]), (1, [0, 2]), (2, [1])):
                r = room(case=c, **k); a = r.arrows(); self.assertEqual(sorted(n for _, n in a.values()), to)
                for b, n in a.values():
                    self.assertEqual(r.hit(b.center()), ('case', n)); self.assertGreater(b.width(), 95); self.assertTrue(0 <= b.left() and b.right() <= W)
                    self.assertFalse(any(b.intersects(r.book_box(i)) for i in range(38)))
        self.assertEqual(room(view='juz').arrows(), {})
    def test_the_stand(self):
        r = room(place=(36, 12)); at = lambda x, y, z: r.hit(QPointF(*r.spot(x, y, z)))
        for x, y in ((0, .80), (.5, .95), (-.5, .95), (.3, .60), (0, .55)): self.assertEqual(at(x, y, 1.6), ('carry',), (x, y))
    def test_a_swipe_turns_and_never_opens(self):
        for k, way in (({}, 1), (dict(lang='ur'), -1)):
            r = room(case=1, **k); got = []; r.opened.connect(lambda *a: got.append(a)); p = r.book_box(9).center(); q = QPointF
            tap(r, p, p-q(260, 20)); self.assertEqual(r.case, 1+way); tap(r, p, p+q(260, 20)); self.assertEqual(r.case, 1); tap(r, p, p+q(50, 0)); tap(r, p, p+q(10, 200)); self.assertEqual((r.case, got), (1, [])); tap(r, p, p+q(9, -9)); self.assertEqual(got, [(48, 1)])
        r = room(case=2); tap(r, QPointF(900, 300), QPointF(500, 300)); self.assertEqual(r.case, 2); r = room(juz=4); tap(r, QPointF(900, 300), QPointF(500, 300)); self.assertEqual(r.juz, 5)
    def test_where_it_opens(self):
        r = room(place=(67, 4)); got = []; r.moved.connect(lambda *a: got.append(a)); r.to_the_shelf(); self.assertEqual(got, [('surah', 1)]); r.open(114, 1); self.assertEqual((r.case, got[-1]), (2, ('surah', 2))); r.to_the_shelf(); self.assertEqual(r.case, 1)
    def test_the_two_shelves(self):
        r = room(case=2); got = []; r.moved.connect(lambda *a: got.append(a)); r.show_shelf('juz'); r.take(3); r.show_shelf('surah'); self.assertIsNone(r.juz); self.assertEqual(r.case, 2); r.show_shelf('juz'); r.go_to(0); r.show_shelf('nonsense'); r.go_to(7); self.assertEqual(got, [('juz', 2), ('surah', 2), ('juz', 2), ('surah', 0)])
    def test_the_colours_are_as_the_app_has_them(self): self.assertEqual(len(S.MADINAN), 28); self.assertEqual({s.number for s in SURAHS if s.place == 'medinan'}, set(S.MADINAN)); self.assertEqual([S.kind_of(0, 0), S.kind_of(0, 1), S.kind_of(2, 37)], ['a', 'b', 'a'])
    def test_every_surah_in_every_volume_answers_with_its_own_verse(self):
        for k in ({}, dict(lang='ur'), dict(division='indopak')):
            for n in range(1, 31):
                r = room(juz=n, **k); l = r.cells(n); self.assertEqual([e[1:] for e in l], J.parts(n, r.division))
                for box, s, a, _ in l: self.assertEqual(r.hit(box.center()), ('surah', s, a)); self.assertGreater(box.height(), 52); self.assertTrue(r.spread().contains(box))
                for i, x in enumerate(l): self.assertFalse(any(x[0].intersects(y[0]) for y in l[i+1:])); self.assertFalse(any(x[0].intersects(f) for f in r.foot().values()))
    def test_without_a_side_screen(self):
        self.assertEqual(room().low_boards(), {}); r = room(side=False, place=(36, 12)); b = r.low_boards(); self.assertEqual(r.hit(b['carry'].center()), ('carry',)); self.assertEqual(r.hit(b['other'].center()), ('shelf', 'juz')); r.view = 'juz'; self.assertEqual(r.hit(b['other'].center()), ('shelf', 'surah'))
        self.assertFalse(any(x.intersects(r.book_box(i)) for x in b.values() for i in range(30)))
    def test_the_foot_of_a_volume(self):
        r = room(juz=1); f = r.foot(); self.assertEqual(r.hit(f['back'].center()), ('back',)); self.assertEqual(r.hit(f['after'].center()), ('turn', 2)); self.assertIsNone(r.hit(f['before'].center())); r.juz = 30; self.assertIsNone(r.hit(f['after'].center())); self.assertEqual(r.hit(f['before'].center()), ('turn', 29))
    def test_what_is_sent(self):
        r = room(place=(2, 255)); got = []; r.opened.connect(lambda s, v: got.append((s, v))); r.looked.connect(got.append); r.carry_on(); tap(r, r.book_box(35).center()); r.show_shelf('juz'); tap(r, r.book_box(4).center()); self.assertEqual(r.juz, 5); tap(r, r.cells(5)[0][0].center()); self.assertTrue(r.go_back()); self.assertFalse(r.go_back()); self.assertEqual(got, [(2, 255), (36, 1), 5, (4, 24), None]); self.assertEqual(r.places.opens, {2: 1, 36: 1, 4: 1})
    def test_with_nothing_read_yet_it_begins_at_the_beginning(self): r = room(); got = []; r.opened.connect(lambda s, v: got.append((s, v))); r.carry_on(); self.assertEqual(got, [(1, 1)])

class Side(unittest.TestCase):
    def panel(self, **k): p = Panel(SURAHS, **k); p.resize(600, 1024); return p
    def spot(self, p, what): p.grab(); return next((r.center() for r, w in p.spots if w == what), None)
    def press(self, p, *what): c = self.spot(p, what); self.assertIsNotNone(c, what); tap(p, c)
    def test_choosing(self):
        p = self.panel(); p.places.place = (36, 12); p.places.ribbons = [(2, 255), (67, 1)]; got = []; p.opened.connect(lambda s, v: got.append((s, v))); p.changed.connect(lambda: got.append('changed')); self.press(p, 'open', 36, 12); self.press(p, 'open', 67, 1); self.press(p, 'take', 67, 1); self.assertEqual(got, [(36, 12), (67, 1), 'changed']); self.assertEqual(p.places.ribbons, [(2, 255)])
    def test_the_shelf(self):
        p = self.panel(); p.divisions = [('madinah', 'M'), ('indopak', 'I')]; got = []; p.bookcase.connect(got.append); p.shelf.connect(got.append); p.divided.connect(got.append); p.opened.connect(lambda *a: got.append(a)); self.press(p, 'case', 2); self.press(p, 'shelf', 'surah'); self.press(p, 'shelf', 'juz'); self.assertIsNone(self.spot(p, ('divide', 'indopak')))
        p.show_shelf('juz', 1); self.assertIsNone(self.spot(p, ('case', 2))); self.press(p, 'divide', 'indopak'); p.places.heard_to(67, 9, 1.); self.press(p, 'often', 67); self.press(p, 'often', 18); self.assertEqual(got, [2, 'juz', 'indopak', (67, 9), (18, 1)])      # often read: where it was left (3.48)
    def test_listening(self):
        for lang in ('en', 'ar'):
            p = self.panel(lang=lang); got = []; p.listen.connect(got.append); p.stopped.connect(lambda: got.append('stop')); p.show_reading(2, 255); self.press(p, 'step', 'last', 1); self.press(p, 'step', 'last', 1); self.press(p, 'step', 'first', -1); self.press(p, 'set', 'each', 5); self.press(p, 'set', 'whole', 3); self.press(p, 'wait'); self.press(p, 'listen'); r = got[0]; self.assertEqual((r.first, r.last, r.each, r.whole, r.wait), (254, 257, 5, 3, True)); self.assertIsNone(self.spot(p, ('listen',))); self.assertIsNone(self.spot(p, ('step', 'last', 1))); self.press(p, 'stop'); self.assertEqual(got[1:], ['stop'])
    def test_the_verses_stay_in_the_surah_and_in_order(self):
        p = self.panel(); p.show_reading(108, 1); [p.step('last', 1) for _ in range(9)]; self.assertEqual((p.first, p.last), (1, 3)); p.step('first', 5); self.assertEqual((p.first, p.last), (3, 3)); p.step('last', -1); self.assertEqual((p.first, p.last), (2, 2)); self.assertIsNone(self.spot(p, ('step', 'first', -9)))
    def test_they_follow_the_page_until_they_are_set(self):
        p = self.panel(); p.show_reading(36, 1); p.show_reading(36, 9); self.assertEqual((p.first, p.last), (9, 9)); p.step('last', 1); p.show_reading(36, 20); self.assertEqual((p.first, p.last), (9, 10)); p.show_reading(67, 1); self.assertEqual((p.first, p.last), (1, 1))
    def test_a_ribbon(self):
        p = self.panel(); p.show_reading(18, 10); got = []; p.changed.connect(lambda: got.append(1)); self.press(p, 'ribbon'); self.assertEqual(p.places.ribbons, [(18, 10)]); self.press(p, 'ribbon'); self.assertEqual(p.places.ribbons, []); self.assertEqual(got, [1, 1])
    def test_a_finger_kept_on_goes_on(self): p = self.panel(); p.show_reading(2, 1); p.down = ('last', 1); [p._again() for _ in range(40)]; self.assertGreater(p.last, 100); p.hide(); p.mouseReleaseEvent(None); self.assertFalse(p.held.isActive())
    def test_nothing_overlaps_and_all_is_on_the_screen(self):
        p = self.panel(); p.places.place = (2, 286); p.places.ribbons = [(s, 1) for s in range(1, 6)]
        p.divisions = [('madinah', 'M'), ('indopak', 'I')]
        for go in (p.show_choosing, lambda: p.show_shelf('juz', 0), lambda: p.show_reading(2, 286)):
            go(); p.grab()
            for r, w in p.spots: self.assertTrue(0 <= r.left() and r.right() <= 600 and r.bottom() <= 1024, w); self.assertGreaterEqual(min(r.width(), r.height()), 48, w)
            l = [(r, w) for r, w in p.spots if w[0] not in ('open', 'take')]; self.assertFalse(any(a[0].intersects(b[0]) for i, a in enumerate(l) for b in l[i+1:]))
    def test_plain_themes(self):
        for t in ('light', 'dark'):
            p = self.panel(theme=t); p.places.place = (1, 1); p.places.ribbons = [(2, 2)]
            for go in (p.show_choosing, lambda: p.show_reading(1, 1)): go(); self.assertTrue(all(max(c)-min(c) < 6 for c in grid(p.grab().toImage())))

class NeverStuck(unittest.TestCase):
    def setUp(self): self.keep = Stage.one, Stage.failed
    def tearDown(self): Stage.one, Stage.failed = self.keep; Glide.direct = True; Glide.missed = 0
    def test_without_graphics_the_room_says_so_and_everything_still_answers(self):
        Stage.one, Stage.failed = None, True; r = room(place=(36, 12)); self.assertFalse(r.ready); r.grab(); got = []; r.opened.connect(lambda *a: got.append(a)); r.carry_on(); r.take(3); r.shelve(); self.assertEqual(got, [(36, 12)])
    def test_half_a_list(self): self.assertFalse(QuranRoom(SURAHS[:50]).ready)
    def test_words(self):
        en = load_words('en'); self.assertEqual(load_words('xx'), en); d = os.path.join(R.ASSETS, 'strings')
        for f in os.listdir(d):
            with open(os.path.join(d, f), encoding='utf-8') as h: o = json.load(h)
            self.assertEqual(set(o), set(en), f); [self.assertEqual(sorted(re.findall(r'{\w+}', o[k])), sorted(re.findall(r'{\w+}', en[k])), (f, k)) for k in en]
    def test_one_qt_only(self):
        d = os.path.dirname(S.__file__)
        for f in os.listdir(d):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(d, f), encoding='utf-8') as h: self.assertIsNone(re.search(r'(?m)^\s*(from|import) (PyQt|PySide|numpy|OpenGL)', h.read()), f)

@gl
class Pictures(unittest.TestCase):
    def test_drawn_again_only_when_something_changes(self):
        r = room((960, 540), place=(36, 12)); r.grab(); n = r.made; r.grab(); r.refresh(); r.places.at(36, 13); r.grab(); self.assertEqual(r.made, n); r.places.at(2, 1); r.grab(); self.assertEqual(r.made, n+1)
        r.case = 1; r.grab(); r.case = 0; r.grab(); r.case = 1; r.grab(); self.assertEqual(r.made, n+2); r.still = None; r.grab(); self.assertEqual(r.made, n+3); r.juz = 4; r.view = 'juz'; r.grab(); r.juz = 5; r.grab(); self.assertLessEqual(r.made, n+5)
    def test_the_other_bookcases_are_drawn_while_nothing_goes_on(self):
        r = room((960, 540)); r.show(); r.grab(); n = r.made
        for _ in range(6): r._idle()
        self.assertEqual(r.made, n+3); r.case = 2; r.grab(); self.assertEqual(r.made, n+3); r.hide()
    def test_plain_themes_are_black_and_white(self):
        for t in ('light', 'dark'):
            for k in ({}, dict(case=2), dict(view='juz'), dict(juz=30)): self.assertTrue(all(max(c)-min(c) < 9 for c in grid(room((960, 540), place=(1, 1), theme=t, **k).grab().toImage())))
    def test_the_dark_room_is_dark_all_the_way(self):
        def light_of(im): return sum(.299*r+.587*g+.114*b for r, g, b in grid(im, 96))/96**2
        for up in (True, False):
            r = room(place=(36, 12), theme='dark'); r.set_sky(up, .5); self.assertLessEqual(light_of(r.grab().toImage()), 66); r.dress(); l = r.look; st = Stage.get()
            for c, i in ((S.JUZ, 0), (S.JUZ, 22), (0, 1), (2, 37)):
                for t in range(0, 21): l.out = (c, i, t/20); self.assertLess(light_of(st.picture(S.home(c), l, 480, 270)), 70, (c, i, t))
            l.out = None
            for t in range(0, 21): self.assertLess(light_of(st.picture(S.lean_in(t/20), l, 480, 270)), 74, t); self.assertLess(light_of(st.picture(S.home(t/10), l, 480, 270)), 74, t)
        self.assertGreater(light_of(room(theme='light').grab().toImage()), 110)
    def test_at_rest_when_hidden(self): r = room((960, 540)); r.show(); APP.processEvents(); self.assertTrue(r.flutter.isActive()); r.hide(); self.assertFalse(r.flutter.isActive())
    def test_the_names_are_on_their_own_books(self):
        """Paint a red spot in the middle of each book of the sheet, and look for it where a finger would go."""
        for lang in ('en', 'ur'):
            r = room(lang=lang, case=1); r.dress(); im = QImage(1760, int(1760*(S.SHEET[3]-S.SHEET[1])/(S.SHEET[2]-S.SHEET[0])), QImage.Format.Format_ARGB32); im.fill(0); k = 1760/(S.SHEET[2]-S.SHEET[0]); red = QColor(255, 0, 0)
            for i in range(38): x, y, _ = S.spot_of(1, i, r.rtl); X, Y = (x-S.along(1, r.rtl)-S.SHEET[0])*k, (S.SHEET[3]-y)*k; [im.setPixelColor(int(X)+a, int(Y)+b, red) for a in range(-9, 10) for b in range(-9, 10)]
            r.look.sheets = {1: (('red', lang), lambda: im)}; o = Stage.get().picture(S.home(1, r.rtl), r.look, W, H)
            for i in range(38): c = o.pixelColor(r.book_box(i).center().toPoint()); self.assertTrue(c.red() > 200 and c.green() < 70, (lang, i))
    def test_the_pages_are_where_the_words_are_put(self):
        r = room(juz=7); r.dress(); l = r.look; red = QImage(20, 12, QImage.Format.Format_ARGB32); red.fill(Qt.GlobalColor.red); l.page = ('red',), lambda: red, 1.; im = Stage.get().picture(S.home(S.JUZ), l, W, H); b = r.spread()
        def red_at(x, y): c = im.pixelColor(int(x), int(y)); return c.red() > 200 and c.green() < 60
        for x, y in ((b.left()+8, b.top()+8), (b.right()-8, b.bottom()-8)): self.assertTrue(red_at(x, y))
        for x, y in ((b.left()-8, b.center().y()), (b.right()+8, b.center().y()), (b.center().x(), b.top()-6)): self.assertFalse(red_at(x, y))
        self.assertGreater(b.top(), 0); self.assertLess(b.bottom(), H); self.assertGreater(b.height(), H*.85)
    def test_a_volume_starts_on_the_shelf_and_ends_open_before_you(self):
        for rtl in (False, True):
            for i in range(30): (x, y, z), a, lid, k = S.volume_at(i, 0., rtl); X, Y, g = S.spot_of(S.JUZ, i, rtl); self.assertAlmostEqual(x, X); self.assertAlmostEqual(y, Y); self.assertAlmostEqual(lid, 0); e = S.volume_at(i, 1., rtl); [self.assertAlmostEqual(a, b) for a, b in zip(e[0], S.held(S.home(S.JUZ, rtl)))]; self.assertAlmostEqual(e[1], 0); self.assertAlmostEqual(e[2], S.math.pi); self.assertEqual(e[3], (1., 1., 1.))
    def test_a_book_starts_on_the_shelf_and_ends_open_on_the_stand(self):
        for rtl in (False, True):
            for c in range(3):
                for i in range(38):
                    (x, y, z), yaw, tilt, fold, _ = S.surah_at(c, i, 0., rtl); X, Y, _ = S.spot_of(c, i, rtl); self.assertAlmostEqual(x, X); self.assertAlmostEqual(y, Y); self.assertAlmostEqual(tilt, S.math.pi/2); self.assertAlmostEqual(fold, S.math.pi/2)
                    (x, y, z), yaw, tilt, fold, k = S.surah_at(c, i, 1., rtl); self.assertAlmostEqual(x, S.along(c, rtl)); self.assertAlmostEqual(y, S.REST[1]); self.assertAlmostEqual(z, S.REST[2]); self.assertAlmostEqual(S.math.cos(yaw), 1); self.assertAlmostEqual(tilt, 0); self.assertAlmostEqual(fold, S.FOLD); self.assertAlmostEqual(k, 1)
    def test_they_do_not_pass_through_the_shelf(self):
        for i in range(30):
            for t in range(0, 101):
                (x, y, z), a, _, _ = S.volume_at(i, t/100)
                if a > -1.5: self.assertGreater(z-.6*abs(S.math.sin(a))-.13, .70, (i, t))          # it turns only once it is clear of the shelf
        for i in range(38):
            for t in range(0, 101):
                (x, y, z), yaw, _, _, _ = S.surah_at(1, i, t/100)
                if yaw > S.math.pi*1.02: self.assertGreater(z+.70*S.math.cos(yaw)-.10, .70, (i, t))
    def test_the_front_can_be_read_before_it_opens(self):
        for i in (0, 18, 37):
            l = [t/100 for t in range(101) for _, yaw, tilt, fold, _ in [S.surah_at(0, i, t/100)] if abs(yaw-1.5*S.math.pi) < .05 and fold > 1.5]; self.assertGreater((l[-1]-l[0])*2.1, .2)

@gl
class Moving(unittest.TestCase):
    def setUp(self):
        self.par = QWidget(); l = QVBoxLayout(self.par); l.setContentsMargins(0, 0, 0, 0); b = QLabel('banner'); b.setFixedHeight(30); l.addWidget(b); self.stack = QStackedWidget(); l.addWidget(self.stack, 1); self.r = room((960, 540), place=(36, 12)); self.page = QLabel('the page'); self.stack.addWidget(self.r); self.stack.addWidget(self.page); self.par.resize(960, 592); self.par.show(); APP.processEvents(); self.r.opened.connect(lambda *_: self.stack.setCurrentWidget(self.page)); self.done = []
    def tearDown(self): g = self.r.glide; g and g.stop(); self.par.close()
    def end(self): g = self.r.glide; self.assertTrue(until(lambda: not g.running)); self.assertFalse(g.timer.isActive()); self.assertTrue(g.isHidden()); self.assertEqual(g.held, {}); return g
    def test_there_and_back(self):
        self.r.take(9); self.assertTrue(self.r.glide.running); self.assertEqual(self.r.juz, 9); g = self.end(); self.assertTrue(g.way); self.r.shelve(); self.end(); self.assertIsNone(self.r.juz); self.r.carry_on(); self.assertIs(self.stack.currentWidget(), self.page); self.end()
        self.stack.setCurrentWidget(self.r); self.r.take(30); self.end(); self.r.open(114, 1); self.end(); self.assertIs(self.stack.currentWidget(), self.page)
    def test_along_the_wall_and_a_book_to_the_stand(self):
        self.r.to_the_shelf(); self.assertEqual(self.r.case, 0); self.r.go_to(2); self.assertEqual(self.r.glide.kind, 'along'); self.assertTrue(self.end().way); self.r.open(114, 1); self.assertEqual(self.r.glide.kind, 'book'); self.assertIs(self.stack.currentWidget(), self.page); self.end()
        self.stack.setCurrentWidget(self.r); self.r.open(2, 1); self.assertEqual((self.r.glide.kind, self.r.case), ('book', 0)); self.end(); self.stack.setCurrentWidget(self.r); self.r.show_shelf('juz'); self.end(); self.r.open(67, 1); self.assertEqual(self.r.glide.kind, 'near'); self.end()
    def test_the_book_you_are_reading_is_on_the_stand_already(self): self.r.carry_on(); self.assertEqual(self.r.glide.kind, 'stand'); self.end()
    def test_the_words_are_ready_before_it_moves(self):
        st = Stage.get(); st.pages.clear(); st.words.clear(); st.sheets.clear(); self.r.take(9); self.assertTrue(self.r.glide.running); self.assertEqual(self.r.glide.t, 0.); self.assertEqual(len(st.pages), 1); k = dict(st.pages); self.end(); self.assertEqual(st.pages, k)
        self.r.shelve(); self.end(); self.r.go_to(0); self.end(); st.sheets.clear(); self.r.written = {}; real = self.r.write_spines; asked = []; self.r.write_spines = lambda n: (asked.append(self.r.glide.began), real(n))[1]; self.r.open(100, 1); self.assertEqual(asked, [None]*3); self.assertEqual(len(st.words), 1); self.end()
    def test_a_long_time_getting_ready_does_not_send_it_the_slower_way(self):
        real = self.r.leaves; self.r.leaves = lambda n: (time.sleep(.8), real(n))[1]; Stage.get().pages.clear(); self.r.take(12); self.assertTrue(self.end().way); self.assertEqual(Glide.missed, 0)
    def test_not_much_is_kept_in_the_graphics(self):
        for n in range(1, 31): self.r.take(n); self.r.glide.stop(); self.r.to_the_shelf()
        self.r.show_shelf('surah'); self.r.glide.stop()
        for s in range(1, 115, 5): self.r.open(s, 1); self.r.glide.stop(); self.stack.setCurrentWidget(self.r); APP.processEvents()
        st = Stage.get(); self.assertLessEqual(len(st.pages), 2); self.assertLessEqual(len(st.words), 3); self.assertLessEqual(len(st.sheets), 9); self.assertLessEqual(len(st.shelves), 8); self.assertLessEqual(len(self.r.stills), 4)
    def test_the_slower_way(self):
        try: Glide.direct = False; self.r.take(9); self.assertFalse(self.end().way); self.r.carry_on(); self.end()
        finally: Glide.direct = True
    def test_a_touch_ends_it(self): self.r.take(9); g = self.r.glide; until(lambda: g.t > .2); g.stop(); self.assertFalse(g.running or g.isVisible() or g.timer.isActive()); self.assertEqual(self.r.juz, 9)
    def test_a_mistake_does_not_close_the_app(self):
        err, sys.stderr = sys.stderr, open(os.devnull, 'w'); real = S.volume_at
        try: S.volume_at = lambda *_: 1/0; self.r.take(9); self.end(); self.assertEqual(self.r.juz, 9)
        finally: S.volume_at = real; Glide.direct = True; Stage.failed = False; sys.stderr.close(); sys.stderr = err
        Stage.one = None; self.assertIsNotNone(Stage.get())
    def test_it_begins_and_ends_on_the_still_pictures(self):
        r = self.r; seen = lambda w: grid(w.grab().toImage()); plans = []; r._go = lambda kind, secs, where, *_: plans.append(where); st = Stage.get(); r.arrows = lambda: {}; at = lambda n, t: grid(st.picture(*plans[n](t), 960, 540)); r.resize(960, 540); surah = seen(r)
        r.show_shelf('juz'); shelf = seen(r); self.assertLess(apart(at(0, 0.), surah), 3); self.assertLess(apart(at(0, 1.), shelf), 3); r.take(9); vol = seen(r); self.assertLess(apart(at(1, 0.), shelf), 3); self.assertLess(apart(at(1, 1.), vol), 4); r.shelve(); self.assertLess(apart(at(2, 1.), shelf), 3)
        r.show_shelf('surah'); r.open(5, 1); self.assertLess(apart(at(4, 0.), surah), 3); r.go_to(2); self.assertLess(apart(at(5, 1.), seen(r)), 3)
if __name__ == '__main__': unittest.main()
