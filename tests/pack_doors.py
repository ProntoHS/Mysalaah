"""The tests the salaah_doors pack came with (3.38), pointed at salaah/salaah_doors. tests/test_ui.py runs them."""
import json, os, re, sys, time, unittest
from datetime import datetime, time as clock
if not (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
QEvent = QtCore.QEvent
QPoint = QtCore.QPoint
QPointF = QtCore.QPointF
QImage = QtGui.QImage
QMouseEvent = QtGui.QMouseEvent
QApplication = QtWidgets.QApplication
QWidget = QtWidgets.QWidget
from salaah.salaah_doors import Arches, Walk, Parts, Prayed, Stage, PRAYERS, load_words
from salaah.salaah_doors import stage as S, side as D, screen as C
APP = QApplication.instance() or QApplication([]); GL = Stage.get() is not None
HALLS = dict(fajr=[('sunnah', 2), ('farz', 2)], dhuhr=[('sunnah', 4), ('farz', 4), ('sunnah', 2), ('nafl', 2)], asr=[('sunnah', 4), ('farz', 4)], maghrib=[('farz', 3), ('sunnah', 2), ('nafl', 2)], isha=[('sunnah', 4), ('farz', 4), ('sunnah', 2), ('nafl', 2), ('witr', 3), ('nafl', 2)])
W, H = 480, 272
def home(size=(W, H), **k): a = Arches(**k); a.resize(*size); a.set_labels({p: ('', p.capitalize()) for p in PRAYERS}); a.set_time('13:20'); return a
def hall(p, size=(W, H), done=(), **k): a = Arches([e for e, _ in HALLS[p]], **k); a.resize(*size); a.set_labels({str(i+1): (str(n), e) for i, (e, n) in enumerate(HALLS[p])}); a.set_dome(p); a.set_done(done); return a
def tap(w, p): p = QPointF(p); w.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, p, p, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
def until(ok, secs=20):
    t = time.time()
    while not ok() and time.time()-t < secs: APP.processEvents()
    return ok()
def grid(im, n=24): im = im.convertToFormat(QImage.Format.Format_RGB32).scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); return [(c.red(), c.green(), c.blue()) for y in range(n) for x in range(n) for c in [im.pixelColor(x, y)]]
def apart(a, b): return sum(abs(p-q) for u, v in zip(a, b) for p, q in zip(u, v))/len(a)/3
gl = unittest.skipUnless(GL, 'this needs a desktop with graphics')

class Taps(unittest.TestCase):
    def test_every_arch_answers_to_its_own_name(self):
        for size in ((1920, 1090), (1280, 800), (800, 900)):
            for a in [home(size)]+[hall(p, size) for p in HALLS]:
                got = []; a.chosen.connect(got.append)
                for n in a.arches: tap(a, a.arch_centre(n))
                self.assertEqual(got, a.arches, size)
    def test_arches_do_not_overlap(self):
        for a in [home((1920, 1090))]+[hall(p, (1920, 1090)) for p in HALLS]:
            b = [a.box(n) for n in a.arches]
            for l, r in zip(b, b[1:]): self.assertLess(l.center().x(), r.center().x()); self.assertLess(l.right()-r.left(), .12*min(l.width(), r.width()))
    def test_every_arch_is_on_the_screen_and_big_enough_for_a_finger(self):
        for a in [home((1920, 1090))]+[hall(p, (1920, 1090)) for p in HALLS]:
            for n in a.arches: b = a.box(n); self.assertGreater(b.left(), -20); self.assertLess(b.right(), 1940); self.assertGreater(b.width(), 200); self.assertGreater(b.height(), 200)
    def test_the_ground_and_the_sky_do_nothing(self):
        for a in (home(), hall('isha')):
            got = []; a.chosen.connect(got.append); tap(a, QPointF(W/2, 4)); tap(a, QPointF(W/2, H-4)); self.assertEqual(got, [])
    def test_the_same_from_whichever_door(self):
        a = hall('isha', (1920, 1090)); at = [a.arch_centre(n) for n in a.arches]
        for d in range(5):
            a.came_through(d); a.look.hx = S.front_x(d)
            for p, q in zip(at, (a.arch_centre(n) for n in a.arches)): self.assertLess((p-q).manhattanLength(), 3)

class Heights(unittest.TestCase):
    def test_fardh_and_witr_stand_taller_than_the_rest(self):
        a = hall('isha', (1920, 1090)); h = [a.box(n).height() for n in a.arches]; self.assertEqual([q for _, _, q in S.bays(a.kinds)], [0, 1, 0, 0, 2, 0]); self.assertAlmostEqual(h[1], h[4], delta=2)
        for i in (0, 2, 3, 5): self.assertGreater(h[1], h[i]*1.08)
class Lamps(unittest.TestCase):
    fajr = clock(6, 20)
    def test_lit_today_and_out_tomorrow(self):
        p = Prayed(); p.mark('dhuhr', 0, datetime(2027, 1, 5, 13), self.fajr); p.mark('dhuhr', 1, datetime(2027, 1, 5, 13, 9), self.fajr)
        self.assertEqual(p.today('dhuhr', datetime(2027, 1, 5, 22), self.fajr), {0, 1}); self.assertEqual(p.today('asr', datetime(2027, 1, 5, 22), self.fajr), set()); self.assertEqual(p.today('dhuhr', datetime(2027, 1, 6, 13), self.fajr), set())
    def test_isha_after_midnight_belongs_to_the_day_before(self):
        p = Prayed(); p.mark('isha', 1, datetime(2027, 1, 5, 23, 50), self.fajr); p.mark('isha', 4, datetime(2027, 1, 6, 1, 10), self.fajr); self.assertEqual(p.today('isha', datetime(2027, 1, 6, 6, 19), self.fajr), {1, 4}); self.assertEqual(p.today('isha', datetime(2027, 1, 6, 6, 20), self.fajr), set())
    def test_saved_and_opened_again(self):
        p = Prayed(); n = datetime(2027, 1, 5, 13); p.mark('asr', 1, n); p.mark('asr', 1, n); q = Prayed(json.loads(json.dumps(p.dump()))); self.assertEqual(q.today('asr', n), {1}); self.assertEqual(q.dump()['parts'], {'asr': [1]})
    def test_a_damaged_save_is_an_empty_one(self):
        for s in (None, 3, 'x', [], {}, {'day': 4, 'parts': {}}, {'day': '2027-01-05'}, {'day': '2027-01-05', 'parts': 7}, {'day': '2027-01-05', 'parts': {'asr': None}}, {'day': '2027-01-05', 'parts': {'asr': ['x']}}): self.assertEqual(Prayed(s).today('asr', datetime(2027, 1, 5, 13)), set(), s)
    def test_a_time_with_a_place_in_it(self):
        from datetime import timezone
        p = Prayed(); n = datetime(2027, 1, 5, 13, tzinfo=timezone.utc); f = datetime(2027, 1, 5, 6, 20, tzinfo=timezone.utc); p.mark('asr', 0, n, f); self.assertEqual(p.today('asr', n, f), {0})
    def test_the_next_part_is_the_first_not_lit(self):
        self.assertEqual([hall('isha', done=d).coming for d in ((), (0,), (0, 1), (1,), range(6))], [0, 1, 2, 0, None]); self.assertIsNone(home().coming)

class Side(unittest.TestCase):
    def panel(self, p, **k): s = Parts(**k); s.resize(600, 1024); s.show_prayer(p, [e for e, _ in HALLS[p]], [n for _, n in HALLS[p]]); s.grab(); return s
    def test_a_row_is_the_same_as_its_arch(self):
        for lang in ('en', 'ar'):
            for p in HALLS:
                s = self.panel(p, lang=lang); got = []; s.chosen.connect(got.append)
                for r in s.rows: tap(s, r.center())
                self.assertEqual(got, hall(p).arches)
    def test_the_right_line_for_each_part(self):
        want = dict(fajr=['sunnah_before', 'farz'], dhuhr=['sunnah_before', 'farz', 'sunnah_after', 'nafl'], asr=['sunnah_before_light', 'farz'], maghrib=['farz', 'sunnah_after', 'nafl'], isha=['sunnah_before_light', 'farz', 'sunnah_after', 'nafl', 'witr', 'nafl'])
        for p, l in want.items(): k = [e for e, _ in HALLS[p]]; self.assertEqual([D.about(p, k, i) for i in range(len(k))], l); [self.assertIn(x, load_words('en')['about']) for x in l]
    def test_themes_and_lamps_can_be_seen(self):
        seen = []
        for t in D.THEMES: s = self.panel('isha', theme=t); a = grid(s.grab().toImage()); s.show_prayer('isha', s.kinds, s.numbers, (0, 1, 2, 3, 4, 5)); s.grab(); seen.append(a); im = s.grab().toImage(); self.assertGreater(apart(a, grid(im)), .02)
        self.assertGreater(apart(seen[1], seen[2]), 60)
        for name, t in zip(D.THEMES, seen):
            if name not in ('colour', 'night'): self.assertTrue(all(max(c)-min(c) < 6 for c in t), name)   # night is a coloured look
    def test_words(self):
        en = load_words('en'); self.assertEqual(load_words('xx'), en); d = os.path.join(D.ASSETS, 'strings')
        def shape(a): return {k: shape(v) if isinstance(v, dict) else '' for k, v in a.items()}
        for f in os.listdir(d):
            with open(os.path.join(d, f), encoding='utf-8') as h: self.assertEqual(shape(json.load(h)), shape(en), f)

class NeverStuck(unittest.TestCase):
    def setUp(self): self.keep = Stage.one, Stage.failed
    def tearDown(self): Stage.one, Stage.failed = self.keep
    def test_without_graphics_the_page_says_so_and_the_walk_ends_at_once(self):
        Stage.one, Stage.failed = None, True; a = home(); par = QWidget(); par.resize(W, H); w = Walk(par); got = []; w.finished.connect(lambda: got.append(1)); self.assertFalse(a.ready); a.grab(); self.assertIsNone(a.walk('asr', par)); w.start(None); self.assertEqual(got, [1]); self.assertFalse(w.running)
        got = []; a.chosen.connect(got.append); tap(a, a.arch_centre('asr')); self.assertEqual(got, ['asr'])
    @gl
    def test_graphics_that_fail_in_the_middle_of_a_walk(self):
        par = QWidget(); par.resize(W, H); a = home(); a.setParent(par); par.show(); APP.processEvents(); w = Walk(par); w.start(a.walk('asr', par)); self.assertTrue(until(lambda: w.t > 0)); w.timer.stop(); self.assertTrue(w.running); real = Stage.draw; done = []; w.finished.connect(lambda: done.append(1)); err, sys.stderr = sys.stderr, open(os.devnull, 'w'); from salaah.salaah_doors.painted import Glide; glide = Glide.draw
        def bad(*_, **__): raise RuntimeError('no graphics')
        try: Stage.draw = Glide.draw = bad; until(lambda: w.tick() or not w.running, 3)
        finally: Stage.draw = real; Glide.draw = glide; sys.stderr.close(); sys.stderr = err
        self.assertFalse(w.running); self.assertEqual(done, [1]); self.assertFalse(a.ready); a.grab(); par.close()
    def test_a_prayer_with_no_parts_or_far_too_many(self): self.assertFalse(Arches([]).ready); self.assertFalse(Arches(['nafl']*9).ready)
    def test_names_it_does_not_know(self): a = home(); a.set_lit('sunrise'); a.set_labels({}); a.grab(); self.assertIsNone(a.arch_centre('x')); self.assertIsNone(a.walk('x', a)); a.came_through(9)

@gl
class Pictures(unittest.TestCase):
    def light_of(self, eye, look, w=480, h=281): im = Stage.get().picture(eye, look, w, h); return sum(.299*r+.587*g+.114*b for r, g, b in grid(im, 96))/96**2
    def test_the_dark_hall_is_dark(self):
        for p in HALLS:
            for done in ((), range(len(HALLS[p]))): a = hall(p, (1920, 1124), done, theme='dark'); a.grab(); self.assertLessEqual(self.light_of(a.eye, a.look, 1920, 1124), 60, p)
            b = hall(p, (1920, 1124), theme='light'); b.grab(); self.assertGreater(self.light_of(b.eye, b.look), 120)
    def test_no_step_of_a_dark_walk_is_bright(self):
        for i, p in enumerate(PRAYERS):
            n = len(HALLS[p]); m = home(theme='dark'); m.set_lit(p); m.set_sky(False, .5); m.dress(); l = m.look; l.hall = [e for e, _ in HALLS[p]]; l.done = tuple(range(n)); l.door = i
            for t in range(0, 41): e = S.walk_in(i, t/40, n); l.hx = 0. if e.z >= -.3 else S.front_x(i); self.assertLess(self.light_of(e, l), 65, (p, t))
            l.hx = 0.
            for b in S.bays(l.hall):
                for t in range(0, 21): self.assertLess(self.light_of(S.walk_on(b, 0., t/20, n), l), 70, (p, b, t))
    def test_the_arches_can_still_be_seen_in_the_dark(self):
        a = hall('isha', (1920, 1124), theme='dark'); a.dress(); im = Stage.get().picture(a.eye, a.look, 1920, 1124)
        def edge(i, up): x, z = S.bay_at(S.bays(a.kinds)[i], 0.); s = S.bays(a.kinds)[i][1]; p = S.Stage.spot(a.eye, x, up*s, z, 1920, 1124); l = [im.pixelColor(int(p[0]), int(p[1])+d).lightness() for d in range(-30, 31)]; return max(l)-min(l)
        for i in range(6): self.assertGreater(edge(i, 3.80 if i in (1, 4) else 3.55), 80, i)
    def shown(self, a): return grid(a.grab().toImage())
    def test_drawn_again_only_when_something_changes(self):
        a = home(); a.set_sky(True, .5); a.grab(); n = a.made; a.grab(); a.set_time('13:21'); a.set_sky(True, .5001); a.set_labels(dict(a.labels)); a.follow_theme(); a.grab(); self.assertEqual(a.made, n); a.set_lit('asr'); a.grab(); self.assertEqual(a.made, n+1); a.resize(W+20, H); a.grab(); self.assertEqual(a.made, n+2)
        b = hall('dhuhr'); b.grab(); n = b.made; b.set_done((0,)); b.grab(); self.assertEqual(b.made, n+1)
    def test_at_rest_when_hidden(self): a = home(); a.show(); APP.processEvents(); self.assertTrue(a.flutter.isActive()); a.hide(); self.assertFalse(a.flutter.isActive())
    def test_light_and_dark_are_black_and_white(self):
        for a in (home(theme='light'), home(theme='dark'), hall('isha', theme='light'), hall('isha', theme='dark')): self.assertTrue(all(max(c)-min(c) < 9 for c in self.shown(a)[24*2:]))
        self.assertGreater(apart(self.shown(home(theme='light')), self.shown(home(theme='dark'))), 50)
    def test_theme_can_be_asked_for(self): t = ['colour']; a = home(theme=lambda: t[0]); x = self.shown(a); t[0] = 'dark'; a.follow_theme(); self.assertGreater(apart(x, self.shown(a)), 40)
    def test_the_day_is_brighter_than_the_night(self): a = home(); a.set_sky(True, .5); d = self.shown(a); a.set_sky(False, .5); n = self.shown(a); self.assertGreater(sum(map(sum, d)), 1.5*sum(map(sum, n)))
    def test_a_lamp_lights_its_own_arch(self):
        a = hall('isha', (960, 545)); a.grab(); x = a.still.toImage()
        for i in range(6):
            a.set_done((i,)); a.grab(); y = a.still.toImage(); far = [apart(grid(x.copy(r), 8), grid(y.copy(r), 8)) for r in (a.box(n).toAlignedRect().adjusted(20, 70, -20, -10) for n in a.arches)]; self.assertEqual(far.index(max(far)), i, far)
    def test_the_due_prayer_has_its_lamps_lit(self):
        a = home((960, 545)); a.set_sky(False, .4); a.grab(); x = a.still.toImage()
        for i, p in enumerate(PRAYERS): a.set_lit(p); a.grab(); y = a.still.toImage(); far = [apart(grid(x.copy(r), 8), grid(y.copy(r), 8)) for r in (a.box(n).toAlignedRect() for n in a.arches)]; self.assertEqual(far.index(max(far)), i, far)

@gl
class Walking(unittest.TestCase):
    def setUp(self): self.par = QWidget(); self.par.resize(W, H); self.par.show(); self.w = Walk(self.par); self.done = []; self.w.finished.connect(lambda: self.done.append(1))
    def tearDown(self): self.w.stop(); self.par.close()
    def show(self, a): a.setParent(self.par); a.show(); a.raise_(); APP.processEvents(); return a
    def at(self, t): e, l = self.w.where(t); return grid(Stage.get().picture(e, l, W, H))
    def test_every_walk_begins_and_ends_on_the_still_pictures(self):
        for p in PRAYERS:
            a = self.show(home()); a.set_lit(p); a.grab(); b = hall(p, done=(0,)); plan = a.walk(p, self.par); self.w.start(plan, b); self.w.timer.stop(); self.assertLess(apart(self.at(0.), grid(a.still.toImage())), 4, p); end = self.at(1.); self.show(b); b.grab(); self.assertLess(apart(end, grid(b.still.toImage())), 4, p); self.w.stop(); a.hide()
            for n in b.arches: self.w.start(b.walk(n, self.par)); self.w.timer.stop(); self.assertLess(apart(self.at(0.), grid(b.still.toImage())), 4, (p, n)); self.w.stop()
            b.hide()
    def test_smooth_all_the_way(self):
        for i in range(5):
            for n in (2, 3, 4, 6):
                l = [S.walk_in(i, t/200, n) for t in range(201)]; self.even(l); self.assertTrue(all(e.y > .8 for e in l))
                for e in l:
                    if abs(e.z) < .8: self.assertLess(abs(e.x-S.front_x(i)), 1.1)            # through the middle of the arch, not the wall
        for p in HALLS:
            k = [e for e, _ in HALLS[p]]
            for b in S.bays(k): self.even([S.walk_on(b, 0., t/200, len(k)) for t in range(201)])
    def even(self, l):
        s = [((a.x-b.x)**2+(a.y-b.y)**2+(a.z-b.z)**2)**.5 for a, b in zip(l, l[1:])]; self.assertLess(max(s), 4*sum(s)/len(s)); self.assertLess(max(abs(p-q) for p, q in zip(s, s[1:])), .35*max(s)); self.assertLess(max(abs(S.wrap(a.yaw-b.yaw)) for a, b in zip(l, l[1:])), 2.5)
    def test_a_touch_ends_it(self):
        a = self.show(home()); b = hall('asr'); self.w.start(a.walk('asr', self.par), b); self.assertTrue(self.w.running and self.w.isVisible()); self.w.stop(); self.assertFalse(self.w.running or self.w.isVisible() or self.w.timer.isActive()); self.assertEqual(self.done, [1])
    def whole(self):
        self.w.IN = self.w.ON = .4; self.w.FADE = self.w.MEET = .1; a = self.show(home()); b = hall('fajr'); b.setParent(self.par); b.setGeometry(0, 0, W, H); self.w.start(a.walk('fajr', self.par), b); a.hide(); b.show(); self.assertTrue(until(lambda: not self.w.running)); self.assertEqual(self.done, [1]); self.assertFalse(self.w.timer.isActive()); self.assertIsNotNone(b.still)
        way = self.w.way; self.w.start(b.walk('2', self.par)); self.assertTrue(until(lambda: not self.w.running)); self.assertEqual(self.done, [1, 1]); self.assertTrue(self.w.isHidden()); self.assertEqual(self.w.held, {}); return way, self.w.way
    def test_it_ends_by_itself_and_leaves_nothing_running(self): self.assertEqual(self.whole(), (True, True)); self.assertFalse(self.w.glass.isVisible())
    def test_the_slower_way_does_the_same(self):
        try: Walk.direct = False; self.assertEqual(self.whole(), (False, False)); self.assertIsNone(self.w.glass)
        finally: Walk.direct = True
    def test_a_window_that_never_comes(self):
        try:
            C.Glass.isExposed = lambda s: False; self.w.WAIT = .05; self.assertEqual(self.whole(), (False, False)); self.assertTrue(Walk.direct); a = self.show(home()); self.w.start(a.walk('asr', self.par)); self.assertTrue(until(lambda: not self.w.running)); self.assertFalse(Walk.direct)
        finally: del C.Glass.isExposed; Walk.direct = True; Walk.missed = 0
    def test_a_mistake_in_the_middle_does_not_close_the_app(self):
        a = self.show(home()); self.w.start(a.walk('asr', self.par)); real = Walk.where; err, sys.stderr = sys.stderr, open(os.devnull, 'w')
        try: Walk.where = lambda *_: 1/0; self.assertTrue(until(lambda: not self.w.running)); self.assertEqual(self.done, [1])
        finally: Walk.where = real; Walk.direct = True; sys.stderr.close(); sys.stderr = err
    def test_the_page_you_leave_is_what_you_see_first(self): a = self.show(home()); a.grab(); p = a.walk('asr', self.par); self.assertLess(apart(grid(p['still'].toImage()), grid(a.grab().toImage())), 1); self.assertGreater(p['still'].width(), 0)
    def test_what_is_drawn_on_the_window(self):
        a = self.show(home()); b = hall('asr'); self.w.start(a.walk('asr', self.par), b); self.assertTrue(until(lambda: self.w.t > .3)); self.w.timer.stop(); g = self.w.glass; w, h = g.size_now(); st = Stage.get(); e, l = self.w.where(.5); red = QImage(8, 8, QImage.Format.Format_RGB32); red.fill(Qt.GlobalColor.red); t = st.hold(red); self.assertTrue(st.show(g, e, l, w, h, 1., [(t, .25, 1.)])); st.drop(t)
        want = st.picture(e, l, w, h); shot = APP.primaryScreen().grabWindow(int(g.winId())).toImage() if APP.platformName() == 'xcb' else None
        if shot is not None and not shot.isNull(): r = shot.pixelColor(w//2, h//8); self.assertEqual((r.red(), r.green(), r.blue()), (255, 0, 0)); self.assertLess(apart(grid(shot.copy(0, h//2, w, h//2)), grid(want.copy(0, h//2, w, h//2))), 3)
    def test_it_finds_its_own_size(self):
        w = self.w; w.hall = False; keep = Walk.into, Walk.on
        def fresh(level, steady=False): Walk.into = C.Pace(level, steady); Walk.on = C.Pace(3)
        def walk(secs, direct=True): w.frames = [secs(w.pace.level) if callable(secs) else secs]*20; w.settle(direct); return w.pace.level
        try:
            for slow, want in ((.2, 1), (.005, 3), (.03, 2)): fresh(2); self.assertEqual(walk(slow, False), want)
            for secs, want in ((lambda k: 1/60, [4, 4, 4]), (lambda k: 1/60 if k < 4 else 1/30, [4, 3, 3, 3]), (lambda k: 1/60 if k < 3 else 1/30, [2, 2, 2]), (lambda k: 1/60 if k < 2 else 1/30, [2, 4, 4, 4]), (lambda k: 1/60 if k < 1 else 1/30 if k < 4 else 1/20, [2, 4, 3, 3])): fresh(3); self.assertEqual([walk(secs) for _ in want], want)
            fresh(4, True); self.assertEqual([walk(1/30) for _ in range(3)], [4, 4, 4]); self.assertEqual(Walk.on.level, 3); w.hall = True; self.assertEqual(walk(1/30), 2); self.assertEqual(Walk.into.level, 4)      # each kind of walk has its own
            fresh(0); w.hall = False; self.assertEqual(walk(.5), 0)
        finally: Walk.into, Walk.on = keep

class Tidy(unittest.TestCase):
    @gl
    def test_nothing_is_drawn_that_cannot_be_seen(self):
        st = Stage.get(); l = S.Look(); l.hall = ('sunnah', 'farz', 'sunnah', 'nafl', 'witr', 'nafl'); st.picture(S.COURT, l, W, H); out = st.count; st.picture(S.hall_eye(0., 6), l, W, H); self.assertLess(out, 30000); self.assertLess(st.count, 17000)
        for k in ('hall', 'hall2', 'bay', 'bayF', 'bayW', 'col', 'arc', 'over', 'room', 'mat', 'lamp0', 'lamp1'): self.assertIn(k+'~', S.PARTS)
    def test_one_qt_only(self):
        d = os.path.dirname(S.__file__)
        for f in os.listdir(d):
            if f.endswith('.py') and f != 'qt.py':
                with open(os.path.join(d, f), encoding='utf-8') as h: self.assertIsNone(re.search(r'(?m)^\s*(from|import) (PyQt|PySide|numpy|OpenGL)', h.read()), f)
    def test_the_calls_the_app_makes(self):
        for n in 'ready arches set_dome set_time set_labels set_lit set_sky follow_theme arch_centre arch_at chosen own_sky own_names'.split(): self.assertTrue(hasattr(Arches, n), n)
        for n in 'start stop running finished'.split(): self.assertTrue(hasattr(Walk, n), n)
if __name__ == '__main__': unittest.main()
