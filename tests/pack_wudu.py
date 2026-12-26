"""The tests the wudu_guide pack came with (3.39), pointed at salaah/wudu_guide. tests/test_ui.py runs them."""
import json, math, os, random, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from salaah.wudu_guide import WuduGuide, load_words
from salaah.wudu_guide.course import NAMES, Course
from salaah.wudu_guide.parts import back, dot, put, turn
from salaah.wudu_guide.qt import Qt, QtCore, QtGui, QtWidgets
from salaah.wudu_guide.steps import NECK, Boy
from salaah.wudu_guide.view import DATA, KNOB
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
WORDS = load_words('en')

class Skins(unittest.TestCase):
    @classmethod
    def setUpClass(c): c.c = Course(DATA)
    def each(self):
        for s in self.c.skins.values():
            for u in s.uses: s.use(u); s.clear(); yield s
    def test_dry_at_first(self):
        for s in self.each(): self.assertEqual((s.share, s.washed, max(s.wet)), (0, False, 0))
    def test_every_part_can_be_seen(self):
        for s in self.each():
            if s.name != 'face': self.assertTrue(all(s.sees[v] for v in range(s.n) if s.zone[v] < 255), s.name)
            self.assertTrue(all(a > 0 for a in s.all), s.name); self.assertTrue(all(a > 0 for a in s.count), s.name)
    def test_sums_agree(self):
        r = random.Random(1)
        for s in self.each():
            asked = [v for v in range(s.n) if s.zone[v] < 255]
            for _ in range(60): v = r.choice(asked); s.rub(s.at[v], s.out[v], .3)
            real = [sum(s.weight[v] for v in asked if s.zone[v] == z and s.wet[v] >= 150) for z in range(len(s.all))]
            for a, b in zip(real, s.done): self.assertAlmostEqual(a, b, 4)
            for p in range(len(s.poses)): self.assertAlmostEqual(s.left[p], sum(s.weight[v] for v in s.show[p] if s.wet[v] < 150), 3)
    def test_not_through_the_arm(self):
        s = self.c.skins['arm']; s.use('arm'); s.clear(); p, n = s.find((-1.8, 0, 4), (0, 0, -1)); s.rub(p, n, .9)
        for v, w in enumerate(s.wet):
            if w: self.assertGreaterEqual(dot(s.out[v], n), -.46)
    def test_missing_one_place_is_noticed(self):
        for s in self.each():
            for z in range(len(s.all)): s.clear(); s.wash([v for v in range(s.n) if s.zone[v] not in (z, 255)]); self.assertFalse(s.washed, (s.name, z)); s.fill(); self.assertTrue(s.washed)
    def test_the_elbow_and_the_ankle_are_asked_for(self):
        s = self.c.skins['arm']; s.use('arm'); self.assertGreater(max(s.at[v][0] for v in range(s.n) if s.zone[v] < 255), .2); s = self.c.skins['foot']; s.use('foot'); self.assertGreater(max(s.at[v][1] for v in range(s.n) if s.zone[v] < 255), .15)
    def test_a_turn_and_back(self):
        for mirror in (False, True): m = turn(.7, -1.2, .3, mirror); q = back(m, (1, 2, 3), put(m, (1, 2, 3), (.4, -.5, .6))); [self.assertAlmostEqual(a, b, 9) for a, b in zip(q, (.4, -.5, .6))]

class Order(unittest.TestCase):
    def setUp(self): self.log = []; self.c = Course(DATA, lambda *a: self.log.append(a)); self.far = []
    def go(self, secs, person=False, until=lambda: False):
        c = self.c
        for _ in range(int(secs*30)):
            if person and c.phase == 'play' and c.showing is None and c.move == 0:
                if c.needs_tap: c.tap()
                else: c.step.auto(1/30)
            c.update(1/30)
            for b in [getattr(c.step, 'boy', None)]:
                if b and c.phase == 'play': self.far.append(b.yaw)
            if until(): return True
        return False
    def test_learn(self):
        c = self.c; c.play('learn'); self.assertTrue(self.go(500, True, lambda: c.phase == 'shut'), (c.name, c.phase)); self.assertEqual([a[1:] for a in self.log if a[0] == 'washed'], [(n, k) for n, t in (('hands', 6), ('mouth', 3), ('nose', 3), ('face', 3), ('arms', 6), ('head', 1), ('feet', 6)) for k in range(1, t+1)]); self.assertNotIn(('finished',), self.log); c.tap(); self.assertEqual(c.phase, 'end'); self.assertIn(('finished',), self.log); self.assertFalse(c.water)
    def test_basin_goes_on_by_itself(self):
        c = self.c; c.play('basin'); self.assertTrue(self.go(300, False, lambda: c.phase == 'end'), c.name); self.assertFalse(c.water)
    def test_basin_can_wait(self):
        c = self.c; c.auto_next = False; c.play('basin'); self.go(80); self.assertEqual(c.name, 'hands'); c.next(); self.go(2); self.assertEqual(c.name, 'mouth'); c.back(); self.go(2); self.assertEqual(c.name, 'hands')
    def test_own_order(self):
        c = self.c; c.play('own'); self.assertFalse(c.choose(4)); self.assertEqual(c.words(), 'not_yet'); self.assertFalse(c.choose(3)); self.assertEqual(c.words(), 'first'); self.assertEqual(c.phase, 'choose')
        for i in range(8): self.assertTrue(c.choose(i)); self.assertTrue(self.go(120, True, lambda: c.phase in ('choose', 'shut')), NAMES[i]); self.assertEqual(c.over, set(range(i+1)))
        self.assertEqual(c.phase, 'shut')
    def test_no_water_no_washing(self): c = self.c; c.play('own', ['arms']); c.choose(4); self.go(2); self.assertEqual(c.needs_tap, 'open'); c.step.auto(1/30); c.step.wet(((-1.8, 0, .3), (0, 0, 1))); self.assertEqual(c.step.skin.share, 0)
    def test_head_is_wiped_once_with_the_tap_off(self):
        c = self.c; c.play('own', ['head']); c.choose(5); self.assertTrue(self.go(30, True, lambda: c.step.phase == 'back')); self.assertFalse(c.water); self.assertEqual(c.step.along, 0); c.step.up = 1; c.step._slide(-.5); self.assertEqual(c.step.along, 0); c.step._slide(1.); self.assertEqual(c.step.phase, 'forward'); c.step._slide(.5); c.step._slide(-1.); self.assertEqual((c.step.count, c.step.phase), (1, 'rest'))
    def test_show_me_does_not_count(self):
        c = self.c; c.play('own', ['mouth']); c.choose(1); self.go(2); c.tap(); c.show(); self.assertEqual(c.showing, 'full'); self.assertTrue(self.go(30, False, lambda: c.showing is None)); self.assertEqual(c.step.count, 0); self.assertEqual([a for a in self.log if a[0] == 'washed'], [])
    def test_show_me_keeps_what_is_done(self):
        c = self.c; c.play('own', ['arms']); c.choose(4); self.assertTrue(self.go(200, True, lambda: c.step.count == 4 and c.step.phase == 'rub')); c.show(); self.go(3); c.touched(); self.assertEqual((c.step.count, c.step.side, c.step.time), (4, 1, 2))
    def test_his_face_is_never_turned_to_you(self):
        c = self.c; c.play('learn'); self.go(500, True, lambda: c.phase == 'shut'); self.assertLessEqual(max(self.far), -.50); self.assertGreaterEqual(min(self.far), -math.pi+.50)
        for s in ('face', 'ears', 'head'): self.assertTrue(all(-math.pi+.50 <= p[0] <= -.50 for p in c.steps['ears'].skin.known[s][4]))
    def test_the_arms_reach(self):
        b = Boy(); M, O = b.place()
        for left in (False, True):
            for p in ((-1.7, .6, 0.), (-1., 1., .3), (0., 2.6, .4), (.9, 1., .4)): m, o, w, e, s = b.arm(p, (1., .1, 0.), (.1, 1., 0.), left); self.assertTrue(all(math.isfinite(x) for x in (*w, *e))); self.assertAlmostEqual(math.dist(e, s), 1.75, 1)
    def test_a_line_for_everything(self):
        said = set()
        for mode in ('learn', 'basin'): c = self.c; c.play(mode); self.go(500, True, lambda: said.add(c.words()) or c.phase in ('shut', 'end'))
        for n, s in self.c.steps.items():
            if s.kind == 'rub': said |= {n+'_do', *(f'{n}_dry{z}' for z in range(len(s.skin.known[s.use][2])))}; said |= {n+'_half'} if s.sides == 2 else set()
        self.assertEqual([w for w in said if w and w not in WORDS], []); self.assertTrue(all(len(WORDS[k]) == 8 for k in ('names', 'texts', 'is_fardh')))

class Words(unittest.TestCase):
    def test_missing_language(self): self.assertEqual(load_words('xx'), load_words('en'))
    def test_from_the_app(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'w.json'); item = lambda i: dict(head={'en': f'N{i}', 'ur': f'U{i}'}, body={'en': f'B{i}'})
            with open(p, 'w') as f: json.dump(dict(items=[dict(wide=True, head={'en': 'x'})]+[item(i) for i in range(8)]), f)
            w = load_words('ur', p); self.assertEqual((w['names'][2], w['texts'][7]), ('U2', 'B7')); self.assertEqual(load_words('en', p+'x')['names'], WORDS['names'])

@unittest.skipUnless(os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY'), 'this needs a desktop with graphics')
class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.g = WuduGuide(); c.v = c.g.view; c.c = c.v.course; c.g.sound.can = False; c.said = []; c.v.washed.connect(lambda n, k: c.said.append((n, k))); c.v.finished.connect(lambda: c.said.append('finished')); c.v.pray.connect(lambda: c.said.append('pray')); c.why = []; c.v.broke.connect(c.why.append); c.v.resize(960, 600); c.v.show(); c.v.start()
        for _ in range(100):
            app.processEvents(); QtCore.QThread.msleep(10)
            if c.v.ready: break
        c.v.stop()
    @classmethod
    def tearDownClass(c): c.v.hide()
    def setUp(self): self.v.begin(); self.said.clear(); self.v.hands = {}
    def run_(self, t, stop=lambda: False):
        for _ in range(int(t*30)):
            self.v.step(1/30)
            if stop(): return True
        return False
    def tap(self, at): self.v._down(1, *at); self.v._up(1)
    def spot(self, k): r = dict(self.v.spots())[k].center(); return r.x(), r.y()
    def stroke(self, a, b, n=20):
        v = self.v; v._down(1, *a)
        for i in range(1, n+1): v._move(1, a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n); v.step(1/30)
        v._up(1); v.step(1/30)
    def person(self, name, limit=160):
        """Does a step with a finger on the glass, seeing only what is on the screen."""
        v, c, w = self.v, self.c, self.v; t = 0
        while c.phase == 'play' and c.name == name and t < limit*30:
            t += 1; st = c.step
            if c.showing or c.move: v.step(1/30); continue
            if c.needs_tap: self.tap(self.spot('tap')); self.run_(.6); continue
            r = getattr(st, 'rub', None) or st
            if st.kind == 'wipe' and st.phase in ('back', 'forward'):
                m, o = st.boy.place(); e = .12 if st.phase == 'back' else -.12; a, b = (w.on_screen(put(m, o, st.on_head(max(0, min(1, st.along+k))))) for k in (0, e)); d = math.hypot(b[0]-a[0], b[1]-a[1]) or 1; self.stroke(a, (a[0]+(b[0]-a[0])/d*60, a[1]+(b[1]-a[1])/d*60), 6); t += 6
            elif getattr(st, 'wants', None): self.stroke(w.on_screen(st.now), w.on_screen(st.wants), 12); self.run_(1.2, lambda: st.phase not in ('fill', 'lift', 'left')); t += 30
            elif hasattr(r, 'skin') and hasattr(r, 'place') and r.phase == 'rub' and not getattr(r, 'goal', None) and getattr(r, 'away', None) is None and st.kind != 'wipe':
                s = r.skin; p = s.pose(r.yaw, r.roll); m, o = r.place(); dry = [k for k in s.show[p] if s.wet[k] < 150]
                if len(dry) < 2: self.run_(.4); t += 12; continue
                k = random.Random(t).choice(dry); a = w.on_screen(put(m, o, s.at[k])); b = w.on_screen(put(m, o, s.at[min(dry, key=lambda q: abs(math.dist(s.at[q], s.at[k])-.8))])); self.stroke(a, b, 8); t += 9
            else: v.step(1/30)
        return t/30
    def test_the_whole_of_it_by_finger(self):
        v, c = self.v, self.c; self.tap(self.spot('own')); self.assertEqual(c.phase, 'choose'); took = {}
        for i, n in enumerate(NAMES): self.g._tapped(f'pick{i}'); took[n] = round(self.person(n)); self.assertIn(c.phase, ('choose', 'shut'), (n, getattr(c.step, 'phase', ''), c.step.skin.shares()))
        print('\nseconds by finger:', took, sum(took.values())); self.assertEqual(c.phase, 'shut'); self.tap(self.spot('tap')); self.assertEqual(c.phase, 'end'); self.assertEqual(self.said[-1], 'finished'); self.tap(self.spot('pray')); self.assertEqual(self.said[-1], 'pray')
    def test_it_draws(self):
        self.assertTrue(self.v.ready); self.assertEqual(self.why, []); v, c = self.v, self.c; v.makeCurrent(); v.draw(); seen = set()
        for n in NAMES:
            v.play('basin', [n])
            for t in range(9): self.run_(1.4); v.draw(); self.assertEqual(v.g.GetError(), 0, n)
            im = v.grabFramebuffer(); self.assertGreater(len({im.pixel(x, y) for x in range(0, im.width(), 13) for y in range(0, im.height(), 13)}), 40)
        c.phase = 'end'; v.draw(); v.play('own'); v.draw(); self.assertEqual(v.g.GetError(), 0)
    def test_the_line_of_sight(self):
        v = self.v
        for n in NAMES:
            v.play('own', [n]); v.look(self.c.steps[n].cam)
            for q in ((0, 0, 0), (1., 1.2, .4)): x, y = v.on_screen(q); d = v.sight(x, y); e = tuple(a-b for a, b in zip(q, v.eye)); k = math.sqrt(dot(e, e)); [self.assertAlmostEqual(a, b/k, 6) for a, b in zip(d, e)]
    def arm(self): self.v.play('own', ['arms']); self.c.choose(4); self.run_(2); self.tap(self.spot('tap')); self.run_(.8); return self.c.step
    def test_nothing_gets_wet_before_the_tap(self): self.v.play('own', ['arms']); self.c.choose(4); self.run_(2); st = self.c.step; P = lambda x: self.v.on_screen((1.7+x, .1, .4)); self.stroke(P(-3), P(-1)); self.assertEqual(st.skin.share, 0)
    def test_starting_beside_the_hand_still_washes(self): st = self.arm(); a = st.roll; P = lambda x: self.v.on_screen((1.7+x, .02, .3)); self.stroke(P(-4.5), P(-2.5)); self.assertGreater(st.skin.share, .02); self.assertAlmostEqual(st.roll, a, 6)
    def test_the_hand_stays_in_front_of_him(self):
        for n in ('mouth', 'nose', 'face', 'head'): self.v.play('own', [n]); self.c.choose(NAMES.index(n)); self.run_(2); self.stroke(self.v.on_screen((.8, -.4, 0)), (950, 200)); self.run_(1); self.assertLess(self.c.step.now[0], 1.1)
    def test_drag_beside_the_arm_turns_it(self): st = self.arm(); a = st.roll; self.stroke((480, 560), (480, 500), 5); self.assertLess(st.roll, a-.3); self.assertEqual(st.skin.share, 0)
    def test_turn_button(self): st = self.arm(); a = st.roll; self.tap(self.spot('turn')); self.run_(2); self.assertAlmostEqual(st.roll-a, 1.35, 1)
    def test_a_touch_ends_show_me(self): st = self.arm(); self.c.show(); self.run_(3); self.assertGreater(st.skin.share, 0); self.tap((480, 590)); self.assertIsNone(self.c.showing); self.assertEqual((st.skin.share, st.count), (0, 0))
    def test_real_touch(self):
        v = self.v; st = self.arm(); dev = QtGui.QPointingDevice('t', 77, QtGui.QInputDevice.DeviceType.TouchScreen, QtGui.QPointingDevice.PointerType.Finger, QtGui.QInputDevice.Capability.Position, 5, 0); S = QtGui.QEventPoint.State; T = QtCore.QEvent.Type
        def send(kind, state, pts): app.sendEvent(v, QtGui.QTouchEvent(kind, dev, Qt.KeyboardModifier.NoModifier, [QtGui.QEventPoint(i, state, QtCore.QPointF(*p), v.mapToGlobal(QtCore.QPointF(*p))) for i, p in pts]))
        a, b = v.on_screen((-.3, 0, .4)), v.on_screen((.7, 0, .4)); send(T.TouchBegin, S.Pressed, [(4, a)]); send(T.TouchUpdate, S.Updated, [(4, b)]); self.run_(.5); self.assertGreater(st.skin.share, .02); send(T.TouchEnd, S.Released, [(4, b)]); self.assertEqual(v.hands, {}); self.assertFalse(v.one_finger)
    def test_panel(self):
        s = self.g.side; s.resize(600, 1024); c = self.c
        def press(n): s.grab(); r = next(r for r, k in s.spots if k == n).center(); [app.sendEvent(s, QtGui.QMouseEvent(T, r, r, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)) for T in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease)]
        press('basin'); self.assertEqual(c.mode, 'basin'); press('next'); self.run_(1.5); self.assertEqual(c.name, 'mouth'); press('auto'); self.assertFalse(c.auto_next); press('auto'); press('back'); self.run_(1); self.assertEqual(c.name, 'hands'); press('menu'); self.assertEqual(c.phase, 'menu'); press('own'); press('pick0'); self.assertEqual(c.phase, 'play'); self.run_(1); press('show'); self.assertEqual(c.showing, 'full'); press('again'); press('menu'); press('learn'); self.assertEqual(c.showing, 'demo'); c.phase = 'end'; s.grab(); self.assertIn('pray', [k for _, k in s.spots])
    def test_other_looks(self):
        for lang, theme in (('ar', 'dark'), ('ur', 'light'), ('en', 'colour')): self.g.set_look(lang, theme); self.g.side.resize(1080, 1920); self.g.side.grab(); self.v.makeCurrent(); self.v.draw(); self.assertEqual(self.v.g.GetError(), 0)

if __name__ == '__main__': unittest.main()
