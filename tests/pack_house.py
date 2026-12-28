"""The tests the dua_house pack came with (3.43), pointed at salaah/dua_house. tests/test_ui.py runs them."""
import datetime, glob, json, os, re, sys, time, unittest
from unittest import mock
if not (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import API, QtCore, QtGui, QtWidgets, Qt
QEvent, QPointF, QRectF = QtCore.QEvent, QtCore.QPointF, QtCore.QRectF
QFontDatabase, QImage, QMouseEvent = QtGui.QFontDatabase, QtGui.QImage, QtGui.QMouseEvent
QApplication, QLabel, QStackedWidget, QVBoxLayout, QWidget = (QtWidgets.QApplication, QtWidgets.QLabel,
                                                              QtWidgets.QStackedWidget, QtWidgets.QVBoxLayout, QtWidgets.QWidget)
from salaah.dua_house import KINDS, PLACES, DuaHouse, Duas, Glide, Panel, Stage, Through, Voice, load, load_words, moment
from salaah.dua_house import stage as S, room as R, voice as V
from salaah.dua_house.places import NAMES, STOP, STOPS
from salaah.dua_house.room import MOST
APP = QApplication.instance() or QApplication([]); GL = Stage.get() is not None; gl = unittest.skipUnless(GL, 'this needs a desktop with graphics'); W, H = 1920, 1080; REAL = os.environ.get('DUAS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets'); real = unittest.skipUnless(REAL, 'DUAS is not set')
MANY = dict(protection=8, gratitude=8, morning=6, evening=6, forgiveness=5, prayer=5, worry=4, knowledge=4, sleep=4, food=4, travel=4)
def item(k, cats): return dict(key=k, cats=cats, title='Title '+k, ref='Book', arabic='بسم الله الرحمن الرحيم', text={'en': 'Words. '*6, 'ur': 'الفاظ '*6}, audio=k+'.mp3', seconds=4., times=[[0, 1000], [1000, 2000], [2000, 3000], [3000, 4000]])
ITEMS = [item(f'{c}{i}', [c]) for c in KINDS for i in range(MANY.get(c, 3))]
class Fake:
    """A player that plays nothing, by a clock of ours."""
    def __init__(self, sounds=True): self.t = 0.; self.on = None; self.sounds = sounds; self.log = []
    def play(self, path, secs): self.log.append(('play', path)); self.on = (self.t, secs) if self.sounds else None; return True
    def stop(self): self.log.append(('stop',)); self.on = None
    def position(self): return self.t-self.on[0] if self.on and self.t-self.on[0] < self.on[1] else None
def seen(r): r.isVisible = lambda: True; r._before = lambda: (None, None); return r       # as if it were on the screen, with nothing moving
def until(ok, secs=20):
    t = time.time()
    while not ok() and time.time()-t < secs: APP.processEvents()
    return ok()
def tap(w, p):
    p = QPointF(p); e = lambda k: QMouseEvent(k, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); w.mousePressEvent(e(QEvent.Type.MouseButtonPress)); w.mouseReleaseEvent(e(QEvent.Type.MouseButtonRelease))
def swipe(w, a, b): a, b = QPointF(*a), QPointF(*b); e = lambda k, p: QMouseEvent(k, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); w.mousePressEvent(e(QEvent.Type.MouseButtonPress, a)); w.mouseReleaseEvent(e(QEvent.Type.MouseButtonRelease, b))
def grid(im, n=24): im = im.convertToFormat(QImage.Format.Format_RGB32).scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); return [(c.red(), c.green(), c.blue()) for y in range(n) for x in range(n) for c in [im.pixelColor(x, y)]]
def apart(a, b): return sum(abs(p-q) for u, v in zip(a, b) for p, q in zip(u, v))/len(a)/3
PAINTED = False       # these are of the 3D street, which the line themes still have; tests/test_painted_house.py runs them again on the paintings (3.51)
def room(size=(W, H), duas=None, player=None, **k): r = DuaHouse(duas or Duas(ITEMS), player, **k); r.resize(*size); r.paintings = PAINTED; return r
def run(r, f, secs, step=.03):
    """Let the voice's time pass, without waiting for it. Returns the words that were lit, and the states."""
    seen = []; v = r.voice; v.timer.stop()
    for _ in range(int(secs/step)):
        f.t += step; v.busy and v.tick(); s = (v.state, v.at)
        if not seen or seen[-1] != s: seen.append(s)
    return seen

class Words(unittest.TestCase):
    def test_the_app_s_times_are_used_when_the_words_are_not_ours(self): d = Duas(ITEMS); self.assertEqual(d.times('sleep0'), [(0, 1), (1, 2), (2, 3), (3, 4)])
    def test_a_changed_text_does_not_get_old_times(self): i = dict(item('no_burden', ['sleep'])); self.assertEqual(len(Duas([i]).times('no_burden')), 4); i['times'] = []; self.assertEqual(Duas([i]).times('no_burden'), [])
    def test_meaning_falls_back_to_english(self): d = Duas(ITEMS); self.assertEqual(d.meaning('sleep0', 'fr')[1], 'en'); self.assertEqual(d.meaning('sleep0', 'ur')[1], 'ur')
    def test_for_now(self):
        t = dict(fajr=6, sunrise=8, dhuhr=12.2, asr=13.8, maghrib=16, isha=18); self.assertEqual([moment(h, t) for h in (0, 4.9, 5.5, 7.9, 9, 13, 15, 17, 18.5, 19, 23.9)], ['sleep', 'sleep', 'waking', 'waking', 'morning', 'food', 'evening', 'evening', 'evening', 'sleep', 'sleep']); d = Duas(ITEMS); day = datetime.date(2026, 12, 25); self.assertEqual({d.for_now('food', day+datetime.timedelta(i)) for i in range(4)}, set(d.under('food')))
    def test_strings(self): en = load_words('en'); self.assertEqual(load_words('xx'), en); self.assertEqual(set(en['names']), set(KINDS)); self.assertEqual(set(PLACES), set(KINDS))
    def test_one_qt_only(self):
        d = os.path.dirname(S.__file__)
        for f in os.listdir(d):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(d, f), encoding='utf-8') as h: self.assertIsNone(re.search(r'(?m)^\s*(from|import) (PyQt|PySide|numpy|OpenGL)', h.read()), f)

class Sound(unittest.TestCase):
    def make(self, repeat=1, sounds=True): f = Fake(sounds); r = room(player=f, repeat=repeat); r.voice.now = lambda: f.t; r.kind = 'sleep'; r.key = 'sleep0'; return r, f
    def test_once(self):
        r, f = self.make(); r.listen(); s = run(r, f, 8); self.assertEqual([a for a in s if a[1] >= 0], [('listen', i) for i in range(4)]); self.assertEqual(s[-1], ('quiet', -1)); self.assertEqual(sum(l[0] == 'play' for l in f.log), 1)
    def test_the_words_wait_for_the_voice(self):
        keep = V.LATE
        try:
            for late in (0., .5): V.LATE = late; r, f = self.make(); lit = {}; r.voice.word.connect(lambda i: lit.setdefault(i, f.t)); r.listen(); run(r, f, 4.4); self.assertAlmostEqual(lit[2], 2+late, delta=.05)
        finally: V.LATE = keep
    def test_the_last_word_is_lit_even_if_the_player_is_done_first(self):
        r, f = self.make(); lit = []; r.voice.word.connect(lambda i: lit.append((i, f.t))); r.voice.start('a.mp3', [(0, 1), (1, 3.8), (3.8, 4)], 3.7); run(r, f, 7); d = dict(lit); self.assertIn(2, d); self.assertAlmostEqual(d[2], 3.8+V.LATE, delta=.05); self.assertFalse(r.voice.busy)
    def test_three_times(self): r, f = self.make(3); r.listen(); s = run(r, f, 25); self.assertEqual(sum(a == ('listen', 3) for a in s), 3); self.assertEqual(sum(a[0] == 'breath' for a in s), 2); self.assertFalse(r.voice.busy)
    def test_your_turn_is_silent(self):
        r, f = self.make(); r.listen(True); s = run(r, f, 5); self.assertEqual(s[-1][0], 'turn'); self.assertIsNone(f.on); n = len(f.log); s = run(r, f, 9); self.assertEqual([a[1] for a in s if a[0] == 'turn' and a[1] >= 0][-1], 3); self.assertEqual(len(f.log), n); self.assertFalse(r.voice.busy)
    def test_tap_again_to_stop(self): r, f = self.make(); r.listen(); r.listen(); self.assertFalse(r.voice.busy); self.assertIsNone(f.on); r.listen(); r.listen(True); self.assertTrue(r.voice.mine); self.assertTrue(r.voice.busy)
    def test_nothing_over_the_azaan(self):
        r, f = self.make(); r.listen(); r.hush(); self.assertIsNone(f.on); self.assertFalse(r.voice.busy); n = len(f.log); r.listen(); r.listen(True); r.middle(); r.open('sleep1', True); r.go_back(); r.open('sleep2', True); self.assertEqual([l for l in f.log[n:] if l[0] == 'play'], []); r.hush(False); r.listen(); self.assertIsNotNone(f.on)
    def test_it_stops_when_the_page_changes(self):
        for act in (lambda r: r.next(), lambda r: r.go_back(), lambda r: r.to_the_street(), lambda r: r.go_in('food'), lambda r: r.do(('close',))): r, f = self.make(); r.listen(); act(r); self.assertIsNone(f.on); self.assertFalse(r.voice.busy)
    def test_the_play_mark_opens_and_says(self): r, f = self.make(); seen(r); r.key = None; r.do(('play', 'sleep2')); self.assertEqual(r.key, 'sleep2'); self.assertEqual(f.log[-1], ('play', 'sleep2.mp3')); r.go_back(); r.do(('open', 'sleep1')); self.assertFalse(r.voice.busy)
    def test_no_loudspeaker(self): r, f = self.make(sounds=False); r.listen(); s = run(r, f, 6); self.assertEqual([a[1] for a in s if a[1] >= 0], [0, 1, 2, 3]); self.assertFalse(r.voice.busy)
    def test_no_player(self): r = room(); r.key = 'sleep0'; r.listen(); self.assertTrue(r.voice.mute); r.voice.stop()
    def test_somebody_else_stops_it(self): r, f = self.make(); r.listen(); run(r, f, 2); f.on = None; run(r, f, .1); self.assertFalse(r.voice.busy)
    def test_through(self):
        class Rec:
            def play(s, p, span): s.got = p, span; return True
            def stop(s): pass
            def position(s): return 1.
        r = Rec(); t = Through(r, lambda a, b: (a, b)); self.assertTrue(t.play('/a/b.mp3', 3.)); self.assertEqual((str(r.got[0]), r.got[1]), ('/a/b.mp3', (0., 3.)))

class Taps(unittest.TestCase):
    def test_every_place(self):
        for lang in ('en', 'ur'):
            for size in ((W, H), (1920, 1124), (1200, 1000)):
                r = room(size, lang=lang)
                for k in KINDS: r.stop = STOP[k]; b = r.label_box(k); self.assertEqual(r.hit(b.center()), ('place', k), size); self.assertEqual(r.hit(r.tap_box(k).center())[0], 'place', k)
    def test_every_kind_is_in_one_part(self): self.assertEqual(sorted(k for l in STOPS for k in l), sorted(KINDS)); self.assertEqual(set(NAMES), set(KINDS)); self.assertTrue(all(5 <= len(l) <= 7 for l in STOPS))
    def test_names_are_large_and_do_not_cover_each_other(self):
        for side in (True, False):
            r = room(side=side)
            for i, part in enumerate(STOPS):
                r.stop = i; l = [(k, r.label_box(k)) for k in part]+[('close', r.close_box())]+[(n, b) for n, b in r.arrows().items()]+([] if side else [('now', r.now_box())])
                for j, (k, a) in enumerate(l): self.assertTrue(QRectF(0, 0, W, H).contains(a), k); [self.assertFalse(a.intersects(b), (k, n)) for n, b in l[:j]]
                for k, a in l[:len(part)]: self.assertAlmostEqual(a.height(), 58, delta=2); self.assertGreater(min(r.tap_box(k).width(), r.tap_box(k).height()), 95, k)
    def test_along_the_street(self):
        r = room(); self.assertEqual(r.stop, 1); self.assertEqual(set(r.arrows()), {-1, 1}); tap(r, r.arrows()[1].center()); self.assertEqual(r.stop, 2); self.assertEqual(set(r.arrows()), {-1}); self.assertFalse(r.next()); self.assertFalse(r.walk(5)); tap(r, QPointF(3, r.arrows()[-1].center().y())); tap(r, r.arrows()[-1].center()); self.assertEqual(r.stop, 0); self.assertEqual(set(r.arrows()), {1}); self.assertFalse(r.before()); self.assertTrue(r.next()); self.assertEqual(r.stop, 1)
    def test_a_swipe_is_never_a_touch(self):
        for lang in ('en', 'ur'):
            r = room(lang=lang); c = r.label_box('food').center(); swipe(r, (c.x(), c.y()), (c.x()-300, c.y()+20)); self.assertEqual((r.stop, r.kind), (2, None)); swipe(r, (500, 500), (900, 500)); self.assertEqual(r.stop, 1); swipe(r, (c.x(), c.y()), (c.x()+60, c.y())); self.assertEqual((r.stop, r.kind), (1, None)); swipe(r, (c.x(), c.y()), (c.x()+12, c.y()+9)); self.assertEqual(r.kind, 'food'); swipe(r, (1200, 500), (800, 500)); self.assertEqual((r.kind, r.stop), ('food', 1)); r.open('food1'); swipe(r, (1200, 500), (800, 500)); self.assertEqual(r.key, 'food0' if lang == 'ur' else 'food2')
    def test_it_opens_where_the_du_a_for_now_belongs_and_goes_back_where_you_were(self):
        r = room(); r.now_kind = 'sleep'; r.to_the_street(); self.assertEqual(r.stop, 0); r.go_in('mosque'); r.go_back(); self.assertEqual(r.stop, 2)
    def test_the_big_screen_is_only_for_choosing(self): r = room(); self.assertFalse(any(r.hit(QPointF(x, y)) == ('open', r.now) for x in range(20, W, 60) for y in range(850, H, 30)))
    def test_keeping(self):
        r = room(); n = []; r.changed.connect(lambda: n.append(r.dump())); [r.keep(f'{c}0') for c in KINDS[:7]]; self.assertEqual(len(r.kept), MOST); self.assertEqual(r.kept[0], f'{KINDS[6]}0'); r.keep(f'{KINDS[4]}0'); self.assertEqual((r.kept[0], len(r.kept)), (f'{KINDS[4]}0', MOST)); r.let_go(f'{KINDS[4]}0'); self.assertEqual(len(r.kept), 4); m = len(n); r.keep('nothing'); r.let_go('nothing'); self.assertEqual(len(n), m); r.open('health2'); self.assertEqual(n[-1]['last'], 'health2'); r.go_back(); self.assertEqual(room(saved=json.loads(json.dumps(r.dump()))).dump(), r.dump())
        for x in (None, 'food0', 7, [], {}, {'kept': 'food0'}, {'kept': [1, None, 'gone', ['a']], 'last': 3}, {'kept': None, 'last': 'gone'}): self.assertEqual(room(saved=x).dump(), dict(kept=[], last=None), x)
    def test_a_kept_one_opens_over_any_place(self): r = room(saved=dict(kept=['health2'])); r.go_in('food'); r.open('health2'); self.assertEqual((r.kind, r.key, r.row), ('food', 'health2', ['health2'])); self.assertFalse(r.next() or r.before()); r.grab(); r.go_back(); self.assertEqual((r.kind, r.key), ('food', None)); r.go_back(); r.open('health2'); self.assertEqual(r.row, ['health2']); r.grab(); r.go_back(); self.assertIsNone(r.kind)
    def test_cards_do_not_overlap(self):
        for lang in ('en', 'ur'):
            for size in ((W, H), (1920, 1124), (1200, 1000)):
                r = room(size, lang=lang)
                for c in KINDS:
                    r.kind = c; l = r.cards(); self.assertEqual(len(l), len(r.duas.under(c))); all_ = l+list(r.boards().values())
                    for i, a in enumerate(all_): self.assertTrue(QRectF(0, 0, *size).contains(a), (c, i)); self.assertFalse(any(a.adjusted(1, 1, -1, -1).intersects(b) for b in all_[:i]), (c, i))
                    for k, b in zip(r.duas.under(c), l): self.assertEqual(r.hit(QPointF(b.center().x(), b.bottom()-8)), ('open', k)); self.assertEqual(r.hit(r.card_play(b).center()), ('play', k)); self.assertTrue(b.contains(r.card_play(b)))
    def test_in_and_out(self):
        r = room(); said = []; r.looked.connect(lambda c: said.append(c)); r.read.connect(lambda k: said.append(k)); r.go_in('prayer'); r.open('prayer3'); self.assertTrue(r.next()); self.assertFalse(r.next()); self.assertTrue(r.before()); self.assertTrue(r.go_back()); self.assertEqual((r.kind, r.key), ('prayer', None)); self.assertTrue(r.go_back()); self.assertFalse(r.go_back()); self.assertEqual(said, ['prayer', None, 'prayer', 'prayer3', 'prayer', 'prayer4', 'prayer', 'prayer3', 'prayer', None, None, None])
    def test_for_now(self): r = room(side=False); r.now_kind = 'food'; tap(r, QPointF(r.now_box().right()-20, r.now_box().center().y())); self.assertEqual((r.kind, r.key), (None, r.now)); self.assertEqual(r.row, r.duas.under('food')); r.next() or r.before(); r.go_back(); self.assertIsNone(r.key)
    def test_foot(self):
        for lang in ('en', 'ur'):
            r = room(lang=lang); r.kind = 'food'; r.key = 'food1'; self.assertEqual([r.hit(r.on_page(r.foot()[k]).center()) for k in ('before', 'back', 'listen', 'turns', 'repeat', 'after')], [('turn', -1), ('back',), ('listen',), ('turns',), ('repeat',), ('turn', 1)]); l = list(r.foot().values()); self.assertFalse(any(a.intersects(b) for i, a in enumerate(l) for b in l[:i])); [r.do(('repeat',)) for _ in range(2)]; self.assertEqual(r.repeat, 10); r.do(('repeat',)); self.assertEqual(r.repeat, 1)
    def test_close(self): r = room(); n = []; r.left.connect(lambda: n.append(1)); tap(r, r.close_box().center()); self.assertEqual(n, [1]); r = room(close=False); self.assertNotEqual(r.hit(r.close_box().center()), ('close',))

class Side(unittest.TestCase):
    def press(self, p, *what): p.grab(); c = next((r.center() for r, w in p.spots if w == what), None); self.assertIsNotNone(c, what); k, x, y = p.fit; tap(p, QPointF(c.x()*k+x, c.y()*k+y))
    def test_it_does_everything(self):
        f = Fake(); r = seen(room(player=f)); p = Panel(r); p.resize(1080, 1920); r.go_in('health'); r.open('health1'); self.press(p, 'turn', 1); self.assertEqual(r.key, 'health2'); self.press(p, 'repeat', 3); self.assertEqual(r.repeat, 3); self.press(p, 'listen'); self.assertTrue(r.voice.busy); self.press(p, 'listen'); self.assertFalse(r.voice.busy); self.press(p, 'turns'); self.assertTrue(r.voice.mine); self.press(p, 'keep', 'health2'); self.assertEqual(r.kept, ['health2']); self.press(p, 'back'); self.assertFalse(r.voice.busy); self.press(p, 'open', 'health2'); self.press(p, 'back'); self.press(p, 'back'); self.assertIsNone(r.kind); self.press(p, 'play', r.now); self.assertTrue(r.voice.busy); r.to_the_street(); self.press(p, 'open', r.last); self.press(p, 'back'); self.press(p, 'let_go', 'health2'); self.assertEqual(r.kept, []); n = []; r.left.connect(lambda: n.append(1)); self.press(p, 'close'); self.assertEqual(n, [1])
    def test_no_places_on_it(self):
        r = room(saved=dict(kept=['food0'], last='home1')); p = Panel(r); p.resize(600, 1024)
        for c in (None, 'food'): r.kind = c; p.grab(); self.assertFalse(any(w[0] == 'place' for _, w in p.spots)); self.assertEqual({w[1] for _, w in p.spots if w[0] == 'open'}, {'food0', r.now, 'home1'} if c is None else {'food0', r.now})
    def test_nothing_overlaps(self):
        for lang in ('en', 'ur'):
            for close in (True, False):
                r = room(lang=lang, close=close, saved=dict(kept=[f'{c}0' for c in KINDS[:5]], last='home1') if close else None); p = Panel(r); p.resize(600, 1024)
                for kind, key in [(None, None), (None, 'sleep0')]+[(c, None) for c in KINDS]+[('health', 'health2')]:
                    r.kind, r.key = kind, key; p.grab(); l = [b for b, w in p.spots if w not in (('play', r.now), ('open', r.now) if not close else None)]
                    for i, b in enumerate(l): self.assertTrue(QRectF(0, 92, 600, 932).contains(b), (kind, key, i)); self.assertFalse(any(b.adjusted(1, 1, -1, -1).intersects(o) for o in l[:i]), (kind, key, i))
    def test_hushed(self): r = room(player=Fake()); r.key = 'food0'; r.hush(); p = Panel(r); p.resize(600, 1024); p.grab(); self.assertFalse({('listen',), ('turns',)} & {w for _, w in p.spots}); r.key = None; p.grab(); self.assertFalse(any(w[0] == 'play' for _, w in p.spots))

class NeverStuck(unittest.TestCase):
    def setUp(self): self.keep = Stage.one, Stage.failed
    def tearDown(self): Stage.one, Stage.failed = self.keep; Glide.direct = True; Glide.missed = 0
    def test_without_graphics(self): Stage.one, Stage.failed = None, True; r = room(); self.assertFalse(r.ready); r.grab(); r.go_in('food'); r.open('food0', True); self.assertEqual(r.key, 'food0'); r.grab(); r.go_back()

@real
class TheAppsOwn(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = load(os.path.join(REAL, 'content', 'duas', 'duas.json'), os.path.join(REAL, 'audio')); c.font = ''
        for f in glob.glob(os.path.join(REAL, 'fonts', '*chehera*Bold*')): n = QFontDatabase.addApplicationFont(f); c.font = (QFontDatabase.applicationFontFamilies(n) or [''])[0]
    def test_all_are_in_the_house(self): self.assertEqual({k for c in KINDS for k in self.d.under(c)}, set(self.d.items)); self.assertLessEqual(max(len(self.d.under(c)) for c in KINDS), 8); self.assertTrue(all(self.d.under(c) for c in KINDS))
    def test_every_recording_and_every_word(self):
        for k, i in self.d.items.items():
            self.assertTrue(os.path.isfile(self.d.sound(k)), k); self.assertEqual(self.d.found[k]['letters'], len(' '.join(self.d.words(k))), k); t = self.d.times(k); self.assertEqual(len(t), len(self.d.words(k)), k); self.assertTrue(all(a < b for a, b in t) and all(a[0] < b[0] for a, b in zip(t, t[1:])), k); self.assertLessEqual(t[-1][1], i['seconds']+.3, k)
    def test_every_word_is_there_and_inside(self):
        for size in ((W, H), (1920, 1124)):
            r = room(size, self.d, arabic_font=self.font)
            for k in self.d.items: r.key = k; l = r.lay_lines(k); b = r.leaf_parts(k)[0]; self.assertEqual(l.words, self.d.items[k]['arabic'].split()); self.assertGreaterEqual(l.px, 52, k); [self.assertTrue(b.adjusted(-2, -2, 2, 2).contains(a[2]), k) for a in l.at]

    def test_the_one_for_now_is_always_whole(self):
        """On the 7", with five kept: every du'a that may come up has all of its Arabic, inside its card, and all of its meaning."""
        now = {k for c in ('waking', 'morning', 'food', 'evening', 'sleep') for k in self.d.under(c)}
        for lang in ('en', 'fr', 'ur'):
            r = room((W, H), self.d, arabic_font=self.font, lang=lang, saved=dict(kept=list(self.d.items)[:5], last=list(self.d.items)[9])); p = Panel(r); p.resize(600, 1024); drawn = []; own = R.Pen.text
            def text(pen, box, t, *a, **k): h = own(pen, box, t, *a, **k); least = QtGui.QFontMetricsF(pen.q.font()).boundingRect(QRectF(0, 0, box.width(), 99999), Qt.TextFlag.TextWordWrap.value, t).height(); drawn.append((t, least <= box.height()+2)); return h
            try:
                R.Pen.text = text
                for k in self.d.items:
                    with mock.patch.object(DuaHouse, 'now', k): p.grab()
                    key, part, l = p.kept_plan; self.assertEqual(l.words, self.d.items[k]['arabic'].split()); self.assertLessEqual(l.high, key[1]-part-6, k); self.assertGreaterEqual(l.px, 26, k)
                    if k in now: self.assertGreater(part, 0, k); self.assertIn((self.d.meaning(k, lang)[0], True), drawn, k)
            finally: R.Pen.text = own

@gl
class Pictures(unittest.TestCase):
    def test_drawn_again_only_when_something_changes(self): r = room((960, 562)); r.grab(); r.grab(); self.assertEqual(r.made, 1); r.kind = 'food'; r.grab(); self.assertEqual(r.made, 2); r.now_kind = 'sleep'; r.grab(); self.assertEqual(r.made, 2)
    def test_plain_themes(self):
        for t in ('light', 'dark'):
            r = room((960, 562), theme=t)
            for kind, key in ((None, None), ('food', None), ('food', 'food1')): r.kind, r.key = kind, key; self.assertLess(max(max(c)-min(c) for c in grid(r.grab().toImage())), 8, (t, kind, key))
        self.assertLess(sum(sum(c) for c in grid(r.grab().toImage(), 48))/48**2/3, 70)
    def test_a_word_is_painted_as_the_whole_page_would_be(self):
        """Lighting one word paints only that word. It must come out exactly as if everything had been painted."""
        r = room((960, 562)); r.kind = 'food'; r.key = 'food0'; v = r.voice; v.at = 1; v.state = 'listen'; v.timer.stop(); whole = r.grab().toImage(); l = r.lay_lines('food0'); box = r.on_page(l.around(1)).adjusted(-2, -2, 2, 2).toAlignedRect(); part = r.grab(box).toImage(); self.assertLess(apart(grid(part, 40), grid(whole.copy(box), 40)), .6); v.at = -1; self.assertGreater(apart(grid(r.grab(box).toImage(), 40), grid(part, 40)), 2); v.state = 'quiet'
    def test_it_begins_and_ends_on_the_still_pictures(self):
        for lang in ('en', 'ur'):
            r = room((960, 562), lang=lang); plans = []; r._go = lambda kind, secs, where, *_: plans.append(where); st = Stage.get(); shot = lambda t, w: grid(st.picture(*w(t), 960, 562)); r.grab(); plain = grid(r.still.toImage()); r.go_in('food'); r.prepare(); cards = [c.toAlignedRect() for c in r.cards()]; w = plans.pop(); self.assertLess(apart(shot(0., w), plain), 2.5); end, page = st.picture(*w(1.), 960, 562), r.grab().toImage(); [self.assertLess(apart(grid(end.copy(c)), grid(page.copy(c))), 7) for c in cards]; r.open('food1'); leaf = grid(r.grab().toImage()); w = plans.pop(); self.assertLess(apart(shot(1., w), leaf), 4)

@gl
class Moving(unittest.TestCase):
    def setUp(self):
        self.par = QWidget(); l = QVBoxLayout(self.par); l.setContentsMargins(0, 0, 0, 0); b = QLabel('banner'); b.setFixedHeight(30); l.addWidget(b); self.stack = QStackedWidget(); l.addWidget(self.stack, 1); self.f = Fake(); self.r = room((960, 562), player=self.f); self.stack.addWidget(self.r); self.par.resize(960, 592); self.par.show(); until(lambda: self.par.windowHandle() and self.par.windowHandle().isExposed()); Glide.direct = True; Glide.missed = 0
    def tearDown(self): g = self.r.glide; g and g.stop(); self.par.close()
    def end(self): g = self.r.glide; self.assertTrue(until(lambda: not g.running)); self.assertFalse(g.timer.isActive()); self.assertTrue(g.isHidden()); self.assertEqual(g.held, {}); return g
    def test_there_and_back(self):
        r = self.r; way = []
        for act in (lambda: r.go_in('sleep'), lambda: r.open('sleep1'), r.next, r.before, r.go_back, lambda: r.go_in('mosque'), r.go_back, lambda: r.open(r.now), r.go_back, r.before, r.before, r.next, lambda: r.open('health1'), r.go_back, lambda: r.go_in('mosque'), r.go_back): act(); self.assertTrue(r.glide.running); way.append(self.end().way)
        self.assertTrue(all(way), way); self.assertIsNone(r.kind); self.assertFalse(Stage.failed); self.assertLessEqual(len(Stage.get().pages), 3)
    def test_it_is_said_only_when_it_has_stopped_moving(self): r = self.r; r.kind = 'sleep'; r.open('sleep1', True); self.assertFalse(r.voice.busy); self.end(); self.assertTrue(r.voice.busy); r.open('sleep2', True); self.assertFalse(r.voice.busy); self.end(); self.assertEqual(self.f.log[-1], ('play', 'sleep2.mp3')); self.par.hide(); self.assertFalse(r.voice.busy)
    def test_a_change_of_mind_on_the_way(self): r = self.r; r.kind = 'sleep'; r.open('sleep1', True); r.go_back(); self.end(); self.assertIsNone(r.key); self.assertFalse(r.voice.busy)
    def test_all_places(self):
        for c in KINDS: self.r.go_in(c); g = self.r.glide; until(lambda: g.t > .7); g.stop()
        self.assertFalse(Stage.failed); self.assertLessEqual(len(Stage.get().words), 121)
    def test_the_slower_way(self):
        try: Glide.direct = False; self.r.go_in('food'); self.assertFalse(self.end().way)
        finally: Glide.direct = True
    def test_a_mistake_does_not_close_the_app(self):
        err, sys.stderr = sys.stderr, open(os.devnull, 'w'); keep = S.between
        try: S.between = lambda *_: 1/0; self.r.go_in('food'); self.end(); self.assertEqual(self.r.kind, 'food')
        finally: S.between = keep; Glide.direct = True; Stage.failed = False; sys.stderr.close(); sys.stderr = err
        Stage.one = None; self.assertIsNotNone(Stage.get())
if __name__ == '__main__': unittest.main()
