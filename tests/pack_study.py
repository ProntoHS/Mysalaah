"""The tests the hadith_study pack came with (3.43), pointed at salaah/hadith_study. tests/test_ui.py runs them."""
import datetime, json, os, re, sys, time, unittest
if not (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QEvent, QPointF, QRectF = QtCore.QEvent, QtCore.QPointF, QtCore.QRectF
QImage, QMouseEvent = QtGui.QImage, QtGui.QMouseEvent
QApplication, QLabel, QStackedWidget, QVBoxLayout, QWidget = (QtWidgets.QApplication, QtWidgets.QLabel,
                                                              QtWidgets.QStackedWidget, QtWidgets.QVBoxLayout, QtWidgets.QWidget)
from salaah.hadith_study import HEADINGS, Glide, HadithStudy, Panel, Sayings, Stage, load, load_words
from salaah.hadith_study import stage as S, room as R
from salaah.hadith_study.room import MOST
APP = QApplication.instance() or QApplication([]); GL = Stage.get() is not None; gl = unittest.skipUnless(GL, 'this needs a desktop with graphics'); W, H = 1920, 1080; REAL = os.environ.get('HADITH', '')
def item(k, cats, n=1): return dict(key=k, cats=cats, title='t', ref=f'Book {k}', arabic='حدثنا فلان عن فلان قال قال النبي', text={'en': 'Words. '*n, 'ur': 'الفاظ '*n})
ITEMS = [item(f'{c}{i}', [c], 6+9*i) for m, c in enumerate(HEADINGS) for i in range(1+m % 12)]
def until(ok, secs=20):
    t = time.time()
    while not ok() and time.time()-t < secs: APP.processEvents()
    return ok()
def tap(w, p):
    p = QPointF(p); e = lambda k: QMouseEvent(k, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); w.mousePressEvent(e(QEvent.Type.MouseButtonPress)); isinstance(w, Panel) and w.mouseReleaseEvent(e(QEvent.Type.MouseButtonRelease))
def grid(im, n=24): im = im.convertToFormat(QImage.Format.Format_RGB32).scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); return [(c.red(), c.green(), c.blue()) for y in range(n) for x in range(n) for c in [im.pixelColor(x, y)]]
def apart(a, b): return sum(abs(p-q) for u, v in zip(a, b) for p, q in zip(u, v))/len(a)/3
PAINTED = False       # these are of the 3D study, which the line themes still have; tests/test_painted_study.py runs them again on the paintings (3.50)
def room(size=(W, H), **k): r = HadithStudy(Sayings(ITEMS), **k); r.resize(*size); r.paintings = PAINTED; return r

class Words(unittest.TestCase):
    def test_today(self):
        s = Sayings(ITEMS); d = datetime.date(2026, 12, 25); self.assertEqual(s.today(d), s.today(d)); self.assertGreater(len({s.today(d+datetime.timedelta(i)) for i in range(60)}), 40)
    def test_a_changed_text_is_given_whole(self): s = Sayings([dict(item('bukhari_13', ['faith']))]); self.assertEqual(s.parts('bukhari_13'), ('', ITEMS[0]['arabic']))
    def test_meaning_falls_back_to_english(self): s = Sayings(ITEMS); self.assertEqual(s.meaning('faith0', 'hi')[1], 'en'); self.assertEqual(s.meaning('faith0', 'ur')[1], 'ur')
    def test_strings(self):
        en = load_words('en'); self.assertEqual(load_words('xx'), en); self.assertEqual(set(en['names']), set(HEADINGS))
    @unittest.skipUnless(REAL, 'HADITH is not set')
    def test_the_apps_own_file(self):
        s = a = load(REAL); shown = [k for h in HEADINGS for k in s.under(h)]; self.assertEqual(sorted(set(shown)), sorted(i['key'] for i in json.load(open(REAL, encoding='utf-8'))['items'])); self.assertEqual(set(load_words('en')['titles']), set(shown)); self.assertTrue(set(s.daily) <= set(s.items)); self.assertTrue(all(s.under(h) for h in HEADINGS)); self.assertLessEqual(max(len(s.under(h)) for h in HEADINGS), 12); self.assertTrue(set(load_words('en')['titles']) <= set(s.items))
        for k, i in a.items.items():
            chain, saying = a.parts(k); self.assertTrue(chain and saying, k); self.assertEqual(re.sub(r'\s', '', chain+saying), re.sub(r'\s', '', i['arabic']), k); self.assertRegex(re.sub('[\u064b-\u065f\u0670]', '', saying), 'النبي|رسول الله', k)
    def test_one_qt_only(self):
        d = os.path.dirname(S.__file__)
        for f in os.listdir(d):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(d, f), encoding='utf-8') as h: self.assertIsNone(re.search(r'(?m)^\s*(from|import) (PyQt|PySide|numpy|OpenGL)', h.read()), f)

class Taps(unittest.TestCase):
    def test_every_niche(self):
        for rtl in ('en', 'ar'):
            r = room(lang=rtl)
            for i, c in enumerate(HEADINGS): b = r.niche_box(i); p = QPointF(b.center().x(), b.y()+b.height()*.35); self.assertEqual(r.hit(p), ('heading', c)); tap(r, p); self.assertEqual(r.cat, c); r.to_the_room()
    def test_every_label_can_be_read(self):
        """Nothing on the desk covers a name on the cabinet, or a thing in it, and all of the cabinet is in the picture."""
        r = room(); lamp = r.box(S.LAMP[0]-.12, S.DESK_TOP, S.LAMP[0]+.12, S.DESK_TOP+.72*S.LIT, S.LAMP[2], S.HOME); pens = r.box(.90, S.DESK_TOP, 1.14, 1.05, S.DESK_Z+.1, S.HOME)
        for i in range(18):
            b = r.niche_box(i); self.assertTrue(QRectF(0, 0, W, H).contains(b), i); self.assertFalse(b.intersects(lamp) or b.intersects(pens), i); self.assertGreater(b.width(), 290); self.assertGreater(b.height(), 260)
    def test_the_big_screen_is_only_for_choosing(self): r = room(saved=dict(kept=['faith0'], last='hajj0')); self.assertEqual(r.low_boards(), {}); self.assertTrue(all(r.hit(QPointF(x, H-40)) is None for x in range(20, W, 50)))
    def test_without_the_small_screen(self):
        r = room(side=False); self.assertEqual(list(r.low_boards()), ['today']); r.keep('faith0'); r.keep('dress1'); self.assertEqual([r.hit(b.center()) for b in r.low_boards().values()], [('open', r.today), ('open', 'dress1')])
        for b in r.low_boards().values(): self.assertTrue(QRectF(0, 0, W, H).contains(b)); self.assertFalse(any(b.intersects(r.niche_box(i)) for i in range(18)))
    def test_cards_do_not_overlap(self):
        for lang in ('en', 'ur'):
            for size in ((W, H), (1920, 1124), (1200, 1000)):
                r = room(size, lang=lang)
                for c in HEADINGS:
                    r.cat = c; l = r.cards(); self.assertEqual(len(l), len(r.sayings.under(c))); d = r.desk_boards(); all_ = l+list(d.values())
                    for i, a in enumerate(all_):
                        self.assertTrue(QRectF(0, 0, *size).contains(a), (c, i)); self.assertFalse(any(a.adjusted(1, 1, -1, -1).intersects(b) for b in all_[:i]), (c, i))
                    for k, b in zip(r.sayings.under(c), l): self.assertEqual(r.hit(b.center()), ('open', k))
    def test_in_and_out(self):
        r = room(); said = []; r.looked.connect(lambda c: said.append(c)); r.read.connect(lambda k: said.append(k)); r.open_heading('prayer'); r.open('prayer1'); self.assertEqual((r.cat, r.key), ('prayer', 'prayer1')); self.assertFalse(r.next()); self.assertTrue(r.before()); self.assertEqual(r.key, 'prayer0'); self.assertTrue(r.go_back()); self.assertEqual((r.cat, r.key), ('prayer', None)); self.assertTrue(r.go_back()); self.assertIsNone(r.cat); self.assertFalse(r.go_back()); self.assertEqual(said, ['prayer', None, 'prayer', 'prayer1', 'prayer', 'prayer0', 'prayer', None, None, None])
    def test_keeping(self):
        r = room(); n = []; r.changed.connect(lambda: n.append(r.dump())); [r.keep(f'{c}0') for c in HEADINGS[:7]]; self.assertEqual(len(r.kept), MOST); self.assertEqual(r.kept[0], 'knowledge0'); self.assertEqual(len(n), 7); r.keep('purification0'); self.assertEqual((r.kept[0], len(r.kept)), ('purification0', MOST)); r.let_go('purification0'); self.assertEqual(len(r.kept), 4); r.keep('nothing'); r.let_go('nothing'); self.assertEqual(len(n), 9); r.open('health2'); self.assertEqual(n[-1]['last'], 'health2'); r.go_back()
        s = room(saved=json.loads(json.dumps(r.dump()))); self.assertEqual(s.dump(), r.dump())
    def test_what_was_saved_may_be_anything(self):
        for x in (None, 'faith0', 7, [], {}, {'kept': 'faith0'}, {'kept': [1, None, 'gone', ['a']], 'last': 3}, {'kept': None, 'last': 'gone'}): self.assertEqual(room(saved=x).dump(), dict(kept=[], last=None), x)
        self.assertEqual(room(saved={'kept': ['faith0', 'faith0']}).kept, ['faith0'])
    def test_a_kept_one_opens_over_any_heading(self):
        r = room(saved=dict(kept=['health2'])); r.open_heading('prayer'); r.open('health2'); self.assertEqual((r.cat, r.key, r.row), ('prayer', 'health2', ['health2'])); self.assertFalse(r.next() or r.before()); r.grab(); r.go_back(); self.assertEqual((r.cat, r.key), ('prayer', None)); r.go_back(); r.open('health2'); r.go_back(); self.assertIsNone(r.cat)
    def test_foot(self): r = room(); r.cat = 'fasting'; r.key = 'fasting1'; self.assertEqual([r.hit(r.foot()[k].center()) for k in ('back', 'before', 'after')], [('back',), ('turn', -1), ('turn', 1)]); r.set_language('ar'); self.assertGreater(r.foot()['before'].x(), r.foot()['after'].x())

class Side(unittest.TestCase):
    def press(self, p, *what): p.grab(); c = next((r.center() for r, w in p.spots if w == what), None); self.assertIsNotNone(c, what); k, x, y = p.fit; tap(p, QPointF(c.x()*k+x, c.y()*k+y))
    def test_it_does_everything(self):
        r = room(); p = Panel(r); p.resize(600, 1024); self.press(p, 'open', r.today); self.assertEqual(r.key, r.today); self.press(p, 'back'); self.assertIsNone(r.key); r.open_heading('charity'); r.open('charity1'); self.press(p, 'turn', 1); self.assertEqual(r.key, 'charity2'); self.press(p, 'keep', 'charity2'); self.assertEqual(r.kept, ['charity2']); self.press(p, 'let_go', 'charity2'); self.assertEqual(r.kept, []); self.press(p, 'keep', 'charity2'); self.press(p, 'back'); self.press(p, 'back'); self.assertIsNone(r.cat)
        r.open_heading('hajj'); self.press(p, 'open', 'charity2'); self.assertEqual((r.cat, r.key), ('hajj', 'charity2')); self.press(p, 'back'); self.press(p, 'back'); self.press(p, 'let_go', 'charity2'); self.assertEqual(r.kept, []); self.press(p, 'open', r.last); self.assertEqual(r.key, 'charity2')
    def test_no_headings_on_it(self):
        r = room(saved=dict(kept=['faith0'], last='dress1')); p = Panel(r); p.resize(600, 1024)
        for c in (None, 'hajj'): r.cat = c; p.grab(); self.assertFalse(any(w[0] == 'heading' for _, w in p.spots)); self.assertEqual({w[1] for _, w in p.spots if w[0] == 'open'}, {'faith0', r.today, 'dress1'} if c is None else {'faith0'})
    @unittest.skipUnless(REAL, 'HADITH is not set')
    def test_a_hadith_is_always_whole(self):
        """In every language: today's with five kept, and the one you are reading, on both screens. None may lose its end."""
        s = load(REAL); drawn = []; own = R.Pen.text
        class Q:                                                                  # hears what is really written
            def __init__(self, q): self.q = q
            def __getattr__(self, n): return getattr(self.q, n)
            def drawText(self, box, text, o): drawn.append(text); self.q.drawText(box, text, o)
        def text(p, box, t, *a, **k): p.q = Q(p.q); n = len(drawn); h = own(p, box, t, *a, **k); p.q = p.q.q; self.assertEqual(drawn[n], t); return h
        try:
            R.Pen.text = text
            for lang in ('en', 'fr', 'ur'):
                r = HadithStudy(s, lang=lang, saved=dict(kept=list(s.items)[:MOST], last=s.daily[0])); r.resize(W, H); p = Panel(r); p.resize(600, 1024); days = {}
                d = datetime.date(2026, 1, 1)
                while len(days) < len(s.daily): days.setdefault(s.today(d), d); d += datetime.timedelta(1)
                for d in days.values(): r.day = d; p.grab()
                for k in s.items: r.key = k; p.grab(); r.leaf_picture(k)
        finally: R.Pen.text = own
        self.assertGreater(len(drawn), 400)
    def test_nothing_overlaps(self):
        for lang, kept, last in (('en', 0, None), ('en', 5, 'dress1'), ('ur', 5, 'dress1'), ('en', 2, None)):
            r = room(lang=lang, saved=dict(kept=[f'{c}0' for c in HEADINGS[:kept]], last=last)); p = Panel(r); p.resize(600, 1024)
            for cat, key in [(None, None), (None, 'faith0'), ('hajj', 'faith0')]+[(c, None) for c in HEADINGS]+[('health', 'health2')]:
                r.cat, r.key = cat, key; p.grab(); l = [b for b, _ in p.spots]
                for i, b in enumerate(l): self.assertTrue(QRectF(0, 92, 600, 932).contains(b), (cat, key, i)); self.assertFalse(any(b.adjusted(1, 1, -1, -1).intersects(o) for o in l[:i]), (cat, key, i))
    def test_other_sizes(self): r = room(); p = Panel(r); p.resize(1080, 1920); self.press(p, 'open', r.today); self.assertEqual(r.key, r.today)

class NeverStuck(unittest.TestCase):
    def setUp(self): self.keep = Stage.one, Stage.failed
    def tearDown(self): Stage.one, Stage.failed = self.keep; Glide.direct = True; Glide.missed = 0
    def test_without_graphics(self): Stage.one, Stage.failed = None, True; r = room(); self.assertFalse(r.ready); r.grab(); r.open_heading('faith'); r.open('faith0'); self.assertEqual(r.key, 'faith0'); r.grab(); r.go_back()

@gl
class Pictures(unittest.TestCase):
    def test_drawn_again_only_when_something_changes(self): r = room((960, 545)); r.grab(); r.grab(); self.assertEqual(r.made, 1); r.cat = 'faith'; r.grab(); self.assertEqual(r.made, 2); r.grab(); self.assertEqual(r.made, 2)
    def test_plain_themes(self):
        for t in ('light', 'dark'):
            r = room((960, 545), theme=t, side=False, saved=dict(kept=['faith0']))
            for cat, key in ((None, None), ('purification', None), ('purification', 'purification1')): r.cat, r.key = cat, key; self.assertLess(max(max(c)-min(c) for c in grid(r.grab().toImage())), 6, (t, cat, key))
        self.assertLess(sum(sum(c) for c in grid(r.grab().toImage(), 48))/48**2/3, 70)
    def test_it_begins_and_ends_on_the_still_pictures(self):
        r = room((960, 545)); plans = []; r._go = lambda kind, secs, where, *_: plans.append(where); st = Stage.get(); part = lambda im: grid(im.copy(int(im.width()*.28), 0, int(im.width()*.72), im.height())); shot = lambda t, w, g=grid: g(st.picture(*w(t), 960, 545)); r.grab(); plain = grid(r.still.toImage()); r.open_heading('purification'); desk = part(r.grab().toImage()); w = plans.pop(); self.assertLess(apart(shot(0., w), plain), 2.5); self.assertLess(apart(shot(1., w, part), desk), 4)
        r.open('purification1'); leaf = grid(r.grab().toImage()); w = plans.pop(); self.assertLess(apart(shot(0., w, part), desk), 4); self.assertLess(apart(shot(1., w), leaf), 4)
    def test_everything_has_its_thing_and_it_fits(self):
        from salaah.hadith_study.sayings import THINGS
        self.assertEqual(set(THINGS), set(HEADINGS)); self.assertEqual(len(set(THINGS.values())), 18)
        for n in THINGS.values(): a, b, _ = S.PIECES['span'][n]; self.assertLess(b-a, .80, n); self.assertLessEqual((b-a)*S.grown(n), .7801, n); self.assertGreater(S.grown(n), 1., n)
    def test_the_jug_goes_from_its_niche_to_the_desk(self): a, _, k = S.carried(2, 0.); x, y = S.niche(2); self.assertEqual((a[0], a[1], k), (S.outward(x), y, 0)); b, _, k = S.carried(2, 1.); [self.assertAlmostEqual(p, q, 6) for p, q in zip(b, S.STAND)]

@gl
class Moving(unittest.TestCase):
    def setUp(self):
        self.par = QWidget(); l = QVBoxLayout(self.par); l.setContentsMargins(0, 0, 0, 0); b = QLabel('banner'); b.setFixedHeight(30); l.addWidget(b); self.stack = QStackedWidget(); l.addWidget(self.stack, 1); self.r = room((960, 545)); self.stack.addWidget(self.r); self.par.resize(960, 575); self.par.show(); until(lambda: self.par.windowHandle() and self.par.windowHandle().isExposed()); Glide.direct = True; Glide.missed = 0
    def tearDown(self): g = self.r.glide; g and g.stop(); self.par.close()
    def end(self): g = self.r.glide; self.assertTrue(until(lambda: not g.running)); self.assertFalse(g.timer.isActive()); self.assertTrue(g.isHidden()); self.assertEqual(g.held, {}); return g
    def test_there_and_back(self):
        r = self.r; way = []
        for act in (lambda: r.open_heading('fasting'), lambda: r.open('fasting1'), r.next, r.before, r.go_back, r.go_back, lambda: r.open(r.today), r.go_back, lambda: r.open_heading('hajj'), lambda: r.open('health2'), r.go_back): act(); self.assertTrue(r.glide.running); way.append(self.end().way)
        self.assertTrue(all(way), way); self.assertEqual(r.cat, 'hajj'); self.assertFalse(Stage.failed); self.assertLessEqual(len(Stage.get().pages), 3)
    def test_all_headings(self):
        for c in HEADINGS: self.r.open_heading(c); g = self.r.glide; until(lambda: g.t > .5); g.stop(); self.r.go_back(); g.stop()
        self.assertFalse(Stage.failed); self.assertLessEqual(len(Stage.get().words), 121)
    def test_the_slower_way(self):
        try: Glide.direct = False; self.r.open_heading('faith'); self.assertFalse(self.end().way)
        finally: Glide.direct = True
    def test_a_mistake_does_not_close_the_app(self):
        err, sys.stderr = sys.stderr, open(os.devnull, 'w'); real = S.carried
        try: S.carried = lambda *_: 1/0; self.r.open_heading('purification'); self.end(); self.assertEqual(self.r.cat, 'purification')
        finally: S.carried = real; Glide.direct = True; Stage.failed = False; sys.stderr.close(); sys.stderr = err
        Stage.one = None; self.assertIsNotNone(Stage.get())
if __name__ == '__main__': unittest.main()
