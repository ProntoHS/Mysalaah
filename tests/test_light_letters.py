"""Light the Letters, made again (3.53).     python3 -m unittest tests.test_light_letters"""
import json, os, random, sys, unittest, wave
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_ramadan import APP, settle, shut
from salaah import light_letters as L
from salaah.buttons import BACK, LOUDER, NEXT, QUIETER
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.qt import QtCore, QtGui, Qt
from salaah.settings import Settings
from salaah.ui import MainWindow

class TheRules(unittest.TestCase):
    def play(self, many, seed, mode=L.FIND): return L.Rules(random.Random(seed), many, mode)
    def test_every_script_names_all_twenty_eight_and_never_with_the_letter(self):
        self.assertEqual(28, len(set(L.LETTERS))); self.assertEqual(28, len(set(L.FILES)))
        for script, names in L.NAMES.items(): self.assertEqual((28, 28), (len(names), len(set(names))), script); self.assertFalse([n for n in names if set(n) & set(L.LETTERS)])
    def test_all_twenty_eight_are_asked_for_once_and_there_is_always_a_choice(self):
        for many, n in enumerate(L.HOW_MANY):
            for seed in range(25):
                g = self.play(many, seed); asked = []
                while not g.finished:
                    self.assertEqual(n, len(set(g.hung))); self.assertIn(g.target, g.hung); self.assertNotIn(g.target, g.lit); asked.append(g.target); self.assertEqual('right', g.touch(g.target)); g.next()
                    if g.big: break
                self.assertEqual(sorted(L.LETTERS), sorted(asked)); self.assertFalse(g.finished)
    def test_three_lanterns_are_never_alike_while_there_are_others_to_hang(self):
        for seed in range(40):
            g = self.play(0, seed); self.assertFalse([(a, b) for a in g.hung for b in g.hung if a < b and (L.alike(a, b) or L.alike(a, b, L.SOUNDS))])
    def test_seven_have_some_that_are_alike(self):
        for seed in range(40): g = self.play(2, seed); self.assertGreaterEqual(sum(L.alike(a, b) for a in g.hung for b in g.hung if a < b), 2)
    def test_a_wrong_one_costs_nothing_and_the_same_is_asked_again(self):
        g = self.play(1, 3); t = g.target; hung = list(g.hung); bad = next(c for c in g.hung if c != t); self.assertEqual(['wrong']*3, [g.touch(bad) for _ in range(3)]); self.assertEqual((t, hung, [], 3), (g.target, g.hung, g.lit, g.misses))
    def test_learning_goes_through_the_alphabet_seven_at_a_time_from_the_right(self):
        g = self.play(0, 1, L.LEARN); seen = []
        while not g.finished:
            seen += g.hung[::-1]
            for c in list(g.hung): self.assertEqual('right', g.touch(c)); self.assertEqual('again' if not g.finished else '', g.touch(c)); new = g.next()
            self.assertEqual([] if g.finished else list(range(7)), new)
        self.assertEqual(L.LETTERS, tuple(seen))

    def test_they_drift_turn_come_lower_and_float_up_again(self):
        for many in range(3):
            g = self.play(many, 2); xs, lows, ways = [], [], 0; way = g.way
            for _ in range(int(150/.033)): g.step(.033, 200); xs.append(g.drift); lows.append(g.low); ways += g.way != way; way = g.way
            self.assertEqual((-200, 200), (min(xs), max(xs))); self.assertGreater(ways, 5); self.assertLessEqual(max(lows), L.LOWEST); self.assertGreater(max(lows), 150); self.assertIn(0, lows[lows.index(max(lows)):]); self.assertLess(max(abs(a-b) for a, b in zip(lows, lows[1:])), 5); self.assertEqual([], g.lit); self.assertFalse(g.finished)
        g = self.play(0, 2, L.LEARN); g.step(5, 200); self.assertEqual((0, 0), (g.drift, g.low))
    def test_the_big_lantern_is_caught_three_times_on_the_right_letter(self):
        for many in range(3):
            g = self.play(many, 4)
            while not g.big: g.touch(g.target); g.next()
            held = L.PACE[many][2]; asked = []
            for n in range(L.CATCHES):
                asked.append(g.target); self.assertEqual(4, len(set(g.faces))); self.assertIn(g.target, g.faces); self.assertNotEqual(g.target, g.face()); wrong = g.face(); self.assertEqual(('wrong', wrong), g.catch()); g.step(1., 300); self.assertEqual(wrong, g.face(), 'it stays while its name is said'); g.step(1., 300)
                while g.face() != g.target: g.step(.05, 300)
                for _ in range(int(held/.05)+3): g.step(.05, 300)
                self.assertNotEqual(g.target, g.face()); self.assertEqual(('right', asked[-1]), g.catch(), 'a moment late still counts'); self.assertEqual(asked[-1], g.face()); g.step(1., 300); self.assertEqual(asked[-1], g.face()); self.assertEqual(n == 2, g.finished); g.finished or g.next()
            self.assertEqual(3, len(set(asked)))

class TheFiles(unittest.TestCase):
    def test_one_clear_recording_to_a_letter(self):
        loud = []
        for n, name in enumerate(L.FILES):
            with wave.open(str(ASSETS/L.ART/'sounds'/f'{n+1:02d}-{name}.wav')) as w: self.assertEqual((1, 2, 44100), w.getparams()[:3]); self.assertTrue(.5 < w.getnframes()/44100 < 1.3, name); b = w.readframes(w.getnframes())
            a = memoryview(b).cast('h'); top = max(abs(v) for v in a); self.assertTrue(6000 < top < 30500, (name, top)); self.assertLess(max(abs(v) for v in a[:60].tolist()+a[-60:].tolist()), 60, name)
        self.assertEqual(30, len(list((ASSETS/L.ART/'sounds').iterdir())))
    def test_a_light_for_every_letter(self): self.assertEqual(len(L.LETTERS), len(L.LIGHTS))
    def test_nine_packs_have_the_words_and_the_arabic_pack_none(self):
        ui = lambda lang: json.loads((ASSETS/'content'/'packs'/lang/'pack.json').read_text(encoding='utf-8'))['ui']; keys = {k for k in ui('en') if k.startswith('lightletters.')}; self.assertEqual(13, len(keys))
        for lang in 'fr es pt ru ur hi bn zh'.split(): self.assertEqual(keys, {k for k in ui(lang) if k.startswith('lightletters.')}); self.assertIn('{name}', ui(lang)['lightletters.wrong']); self.assertIn('{at}', ui(lang)['lightletters.boss']); self.assertIn('{of}', ui(lang)['lightletters.boss'])
        self.assertFalse([k for k in ui('ar') if k.startswith('lightletters.')])

class OnTheMat(unittest.TestCase):
    def game(self, many=1, **s):
        w = MainWindow(load(ASSETS), available_packs(ASSETS), Settings(**{'theme': 'colour', 'place': 'Bury', **s}), scale=1200/1080, save_settings=False, aspect=None, side=True); w.resize(1920, 1200); w.show(); w.side.resize(600, 1024); w.side.show(); self.addCleanup(lambda: shut(w))
        self.heard = []; w.effects.say = lambda p: self.heard.append(p.stem[3:]) or True; w.effects.sound = lambda p, always=False: self.heard.append(p.stem) or True
        w.open_a_game('lightletters'); settle(); g = w.games['lightletters']; g.choose_many(many); g._timer.stop(); return w, g
    def go(self, g, s):
        for _ in range(round(s/.033)): g.advance(.033)
    def name(self, c): return L.FILES[L.LETTERS.index(c)]
    def press(self, g, at, kind=QtCore.QEvent.Type.MouseButtonPress): APP.sendEvent(g, QtGui.QMouseEvent(kind, at, g.mapToGlobal(at), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    UP = QtCore.QEvent.Type.MouseButtonRelease
    def shoot(self, g, letter):
        """As a child does: a finger down under the lantern, and up again."""
        for _ in range(300):
            if g.ready() and (not g.game.big or g.game.face() == letter): break
            g.advance(.033)
        box = g.lantern_box(0 if g.game.big else g.game.hung.index(letter)); at = QtCore.QPointF(box.center().x(), g.height()-60.); self.press(g, at); self.press(g, at, self.UP); self.assertIsNotNone(g.beam); self.go(g, .5)
    def test_it_asks_and_the_light_goes_up_to_the_right_one_and_the_town(self):
        w, g = self.game(); self.go(g, 2); t = g.game.target; self.assertEqual([self.name(t)], self.heard); before = g.grab().toImage(); self.shoot(g, t); self.go(g, 1.1); self.assertEqual([self.name(t), 'beam', 'lit', self.name(t)], self.heard); self.assertEqual([t], g.game.lit); self.assertEqual({0}, g.on)
        self.go(g, 3); after = g.grab().toImage(); s, ox, oy = g.layout_of(); x, y = L.HOUSES[0][:2]; at = lambda im: im.pixelColor(int(ox+x*s), int(oy+y*s)); self.assertGreater(at(after).red(), at(before).red()+100); self.assertEqual(self.name(g.game.target), self.heard[-1]); self.assertNotIn(t, g.game.hung)
    def test_the_lamp_goes_with_the_finger_and_letting_go_sends_a_beam_straight_up(self):
        w, g = self.game(); self.go(g, 2); s, ox, oy = g.layout_of(); at = lambda x: QtCore.QPointF(ox+x*s, g.height()-50.); self.press(g, at(400)); self.assertAlmostEqual(400, g.lamp, delta=1); self.assertIsNone(g.beam); APP.sendEvent(g, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, at(900), g.mapToGlobal(at(900)), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)); self.assertAlmostEqual(900, g.lamp, delta=1); self.press(g, at(-300), self.UP); self.assertEqual(L.REACH, g.lamp)
        x = g.beam[0]; y = g.beam[1]; g.advance(.05); self.assertEqual(x, g.beam[0]); self.assertAlmostEqual(y-150, g.beam[1], delta=1); self.assertFalse(g.fire(), 'one at a time')
    def test_a_beam_that_meets_nothing_leaves_a_star_and_nothing_is_wrong(self):
        w, g = self.game(); self.go(g, 2); b = [g.lantern_box(i) for i in (1, 2)]; s, ox, _ = g.layout_of(); g.lamp = ((b[0].right()+b[1].left())/2-ox)/s-6; self.heard.clear(); self.assertTrue(g.fire()); self.go(g, 1); self.assertEqual((1, 0, [], ['beam']), (len(g.stars), g.game.misses, g.game.lit, self.heard)); self.assertTrue(g.ready())
        for _ in range(60): g.stars and None; g.beam = [100., -50., None, None, None]; g._fly(.01)
        self.assertEqual(L.STARS, len(g.stars))
    def test_a_wrong_one_says_its_own_name_and_the_question_comes_again(self):
        w, g = self.game(); self.go(g, 2); t = g.game.target; bad = next(c for c in g.game.hung if c != t); self.heard.clear(); self.shoot(g, bad); self.assertIn(g.letter_name(bad), g.status.text()); self.assertEqual(g.letter_name(t), g.name_shown.text()); self.go(g, 3); self.assertEqual(['beam', self.name(bad), self.name(t)], self.heard); self.assertEqual([], g.game.lit)
    def test_every_lantern_can_be_met_from_right_under_it_wherever_it_has_drifted(self):
        for many in range(3):
            w, g = self.game(many); self.go(g, 2)
            for n in range(24):
                i = n % g.count(); letter = g.game.hung[i]; g.game.target = next(c for c in g.game.hung if c != letter); self.shoot(g, letter); self.assertEqual(('wrong', 1+n), (g.said, g.game.misses)); self.go(g, 1.7)
    def test_two_at_once_light_only_one(self):
        w, g = self.game(); self.go(g, 2); t = g.game.target; self.shoot(g, t)
        for i in range(5): self.press(g, g.lantern_box(i).center()); self.press(g, g.lantern_box(i).center(), self.UP)
        self.go(g, .6); self.assertEqual([t], g.game.lit); self.assertEqual(0, g.game.misses)
    def test_the_big_screen_never_says_which(self):
        """Nothing that is drawn tells the one that is asked for from the others, until two have been wrong."""
        w, g = self.game(); self.go(g, 2.5); a = g.grab().toImage(); g.game.target = next(c for c in g.game.hung if c != g.game.target); self.assertEqual(a, g.grab().toImage()); g.game.misses = 2; self.assertNotEqual(a, g.grab().toImage())
    def test_to_the_end_the_big_lantern_the_door_and_well_done_once(self):
        w, g = self.game(); self.go(g, 2)
        while not g.game.big: self.shoot(g, g.game.target); self.go(g, 1.5)
        self.assertEqual(set(range(28)), g.on); self.assertEqual(1, g.count()); self.go(g, 3); self.assertEqual(self.name(g.game.target), self.heard[-1]); self.assertIn('0', g.status.text())
        for n in range(1, 4): self.shoot(g, g.game.target); self.assertEqual(n, g.game.catches); self.go(g, 3.4)
        self.assertTrue(g.game.finished); self.assertEqual('', g.name_shown.text()); g.grab(); self.assertEqual(set(range(29)), g.drawn); self.assertTrue(g._end.isActive()); said = []; g.won.connect(lambda: said.append(1)); g._end.stop(); g._announce(); g._announce(); self.assertEqual([1], said); s, ox, oy = g.layout_of(); lit = QtGui.QImage(str(ASSETS/L.ART/'town-lit.webp')); a, b = g.grab().toImage().pixelColor(int(ox+952*s), int(oy+900*s)), lit.pixelColor(952, 900); self.assertLess(abs(a.red()-b.red()), 12); g.start_again(); g._timer.stop(); self.assertEqual([], g.game.lit); g.grab(); self.assertEqual(set(), g.drawn); self.assertFalse(g.game.big)
    def test_nobody_there_and_it_asks_twice_more_and_then_waits(self): w, g = self.game(); self.go(g, 80); self.assertEqual(3, len(self.heard)); self.assertEqual([], g.game.lit)
    def test_the_board_and_the_big_button_only_say(self):
        w, g = self.game(); self.go(g, 2); self.heard.clear(); b = g.board; at = b.box(5).center(); b.mousePressEvent(QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress, at, at, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)); g.again_button.click(); self.assertEqual(['hha', self.name(g.game.target)], self.heard); self.assertEqual([], g.game.lit); self.assertGreater(b.box(0).x(), b.box(6).x())
    def test_the_ring_puts_the_lamp_under_a_lantern_and_lights_it(self):
        w, g = self.game(); self.go(g, 2); loud = w.settings.volume; self.heard.clear(); w.on_button(NEXT); self.assertEqual([self.name(g.game.target)], self.heard); w.on_button(LOUDER); self.assertEqual(0, g.picked); w.on_button(LOUDER); w.on_button(QUIETER); w.on_button(QUIETER); self.assertEqual(0, g.picked); g.press(BACK); self.assertEqual(1, g.picked); self.assertEqual(loud, w.settings.volume); self.go(g, 3); s, ox, _ = g.layout_of(); self.assertAlmostEqual(g.lantern_box(1).center().x(), ox+g.lamp*s, delta=1); g.picked = g.game.hung.index(g.game.target); w.on_button(NEXT); self.go(g, .5); self.assertEqual(1, len(g.game.lit)); self.assertIs(w.game_in_front, g)
    def test_learning_hangs_still_and_says_each_name_as_it_is_touched(self): w, g = self.game(); g.learn_button.click(); g._timer.stop(); self.go(g, 2); self.assertEqual(7, len(g.game.hung)); self.heard.clear(); a = g.lantern_box(6); self.press(g, a.center()); self.go(g, 2); self.assertEqual(['beam', 'lit', 'alif'], self.heard); self.assertEqual(a, g.lantern_box(6)); self.assertEqual('Alif', g.name_shown.text()); self.assertFalse(g.companion.many_row.isVisible())
    def test_learning_ends_with_the_door_open(self):
        w, g = self.game(); g.learn_button.click(); g._timer.stop(); self.go(g, 2)
        for _ in range(4):
            for i in range(6, -1, -1): self.press(g, g.lantern_box(i).center()); self.go(g, 1.6)
            self.go(g, 3)
        self.assertTrue(g.game.finished); g.grab(); self.assertIn(L.DOOR, g.drawn)
    def test_it_is_quiet_when_it_is_left(self): w, g = self.game(); hushed = []; w.effects.hush = lambda: hushed.append(1); g._run(); w.open_the_children_menu(); settle(); self.assertFalse(g._timer.isActive()); self.assertTrue(hushed)
    def test_without_sound_the_small_screen_says_so_and_still_has_the_name(self): w, g = self.game(game_sounds=False); g.retell(); self.assertEqual('The sound is off.', g.status.text()); self.assertEqual(g.letter_name(g.game.target), g.name_shown.text())
    def test_what_is_painted_again_leaves_nothing_behind(self):
        """Only the parts that move are painted again: the page must be the same as one painted whole."""
        w, g = self.game(); self.go(g, 2); g.advance(.033); size = g.size(); page = QtGui.QImage(size, QtGui.QImage.Format.Format_RGB32); g.render(page)
        for n in range(150):
            if n == 20: g.lamp = 700; g.fire()
            if n == 45: g.lamp = 1500
            if n == 70: g.touch_lantern(g.game.hung.index(g.game.target))
            g.advance(.033); r = g.part; g.render(page, r.boundingRect().topLeft(), r)
            if n % 7 == 0: whole = QtGui.QImage(size, QtGui.QImage.Format.Format_RGB32); g.render(whole); q = QtGui.QPainter(whole); q.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Difference); q.drawImage(0, 0, page); q.end(); d = whole.convertToFormat(QtGui.QImage.Format.Format_RGB888); b = d.constBits(); b.setsize(d.sizeInBytes()); self.assertLessEqual(max(bytes(b)), 2, n)      # the glow is rounded a shade up or down
    def test_the_lanterns_and_the_panel_fit_in_every_look_and_language(self):
        for theme, lang in (('colour', 'en'), ('night', 'ur'), ('light', 'ru'), ('dark', 'bn'), ('colour', 'fr'), ('night', 'hi'), ('colour', 'es'), ('colour', 'pt'), ('colour', 'zh'), ('colour', 'ar')):
            w, g = self.game(theme=theme, lang=lang)
            for many in range(3):
                g.choose_many(many); g._timer.stop(); self.go(g, 1.5)
                for _ in range(40): self.go(g, .5); boxes = [g.lantern_box(i) for i in range(g.count())]; self.assertTrue(all(QtCore.QRectF(g.rect()).contains(b) for b in boxes)); self.assertFalse([1 for a, b in zip(boxes, boxes[1:]) if a.intersects(b)]); self.assertLess(max(b.bottom() for b in boxes), g.lamp_box().top()-60)
                g.lamp = 500; g.fire(); g.advance(.1); g.grab()
            p = g.companion; p.grab(); self.assertLessEqual(p.minimumSizeHint().height(), 1024, lang); self.assertGreaterEqual(g.exit_button.y()-1, g.many_buttons[0].parentWidget().geometry().bottom()); self.assertGreaterEqual(g.find_button.y(), g.board.geometry().bottom(), lang)

class TheVoice(unittest.TestCase):
    def test_a_second_word_takes_the_place_of_the_first_and_rules_hold(self):
        from types import SimpleNamespace as N; from unittest import mock; from salaah import effects as E
        s = N(game_sounds=True, recitation=True, volume=60); win = N(settings=s, call_box=None, asleep=False); fx = E.Effects(win, ASSETS, player='pw-play'); made = []
        def popen(*a, **k): p = mock.Mock(); p.poll.return_value = None; made.append(p); return p
        f = ASSETS/L.ART/'sounds'/'01-alif.wav'
        with mock.patch.object(E.subprocess, 'Popen', popen):
            self.assertTrue(fx.say(f)); self.assertTrue(fx.say(f)); made[0].terminate.assert_called_once(); made[1].terminate.assert_not_called(); fx.hush(); made[1].terminate.assert_called_once()
            for k, v in (('call_box', 1), ('asleep', True)): setattr(win, k, v); self.assertFalse(fx.say(f)); setattr(win, k, None)
            s.game_sounds = False; self.assertFalse(fx.say(f)); self.assertEqual(2, len(made))


class TheLampFollowsTheFinger(unittest.TestCase):
    """3.53: the lamp stood still while a finger slid, because each move started the timer over."""

    def test_the_picture_keeps_moving_while_a_finger_slides(self):
        import time
        app = APP
        w = MainWindow(load(ASSETS), available_packs(ASSETS), Settings(**{'theme': 'colour', 'place': 'Bury'}), scale=1200/1080,
                       save_settings=False, aspect=None, side=True)
        self.addCleanup(w.close)
        w.resize(1920, 1200); w.show(); w.open_a_game('lightletters'); app.processEvents()
        g = w.games['lightletters']; ticks = []; real = g.advance; g.advance = lambda dt: (ticks.append(dt), real(dt))
        at = g.lamp_box().center(); g.finger(at, 'down'); began = time.monotonic(); ticks.clear()
        while time.monotonic()-began < .6:                  # a move every few thousandths of a second
            g.finger(QtCore.QPointF(at.x()+300*(time.monotonic()-began), at.y()), 'moved'); app.processEvents(); time.sleep(.004)
        self.assertGreater(len(ticks), 6)

if __name__ == '__main__': unittest.main()
