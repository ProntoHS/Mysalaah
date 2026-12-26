"""The tests the star-rally-3 pack came with (3.40), pointed at the app. tests/test_ui.py runs them."""
import json, os, random, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import stand_in_rally as stand_in
HOME = os.path.normpath(os.path.join(HERE, '..'))
if not (os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')): os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from salaah.qt import QtCore, QtWidgets
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from salaah import challenge, star_rally as sr, star_sky, theme
from salaah.star_rally import LEFT, RIGHT, Rules
DT = 1/60


def play(g, seconds, follow=(LEFT, RIGHT), until=None):
    out = []
    for _ in range(int(seconds/DT)):
        for side in follow: g.move(side, g.y+g.span(side)*.2)
        out += g.step(DT)
        if until and until(): break
    return out


class TheRules(unittest.TestCase):
    def test_together_nobody_loses_and_every_hit_lights(self):
        g = Rules(random.Random(1), 0, 2, True); g.ready(); seen = play(g, 200, until=lambda: g.finished)
        self.assertTrue(g.complete); self.assertEqual(g.lit, g.needed); self.assertEqual([0, 0], g.score); self.assertIsNone(g.winner); self.assertEqual(1, len([e for e in seen if e[0] == 'picture']))
        self.assertEqual([], g.step(1))
    def test_together_a_miss_keeps_the_stars_and_comes_back_to_whoever_missed(self):
        for side in (LEFT, RIGHT):
            g = Rules(random.Random(1), 0, 2, True); g.serve(); g.lit, g.rally = 5, 3; g.x, g.y, g.vx, g.vy = (200., 100., -500., 0.) if side == LEFT else (1700., 100., 500., 0.); g.move(side, 900)
            seen = play(g, 2, (), until=lambda: g.serving); self.assertEqual([('oops', side)], seen); self.assertEqual((5, 0, [0, 0]), (g.lit, g.rally, g.score)); self.assertEqual(-1 if side == LEFT else 1, g.toward)
    def test_together_is_slower_and_less_steep(self):
        a, b = Rules(random.Random(1)), Rules(random.Random(1), 0, 2, True); self.assertLess(b.serve_speed, a.serve_speed*.8); b.ready(); play(b, 300, until=lambda: b.finished); self.assertLessEqual(b.speed, b.serve_speed*sr.GENTLE_FASTEST+1)
    def test_a_longer_lantern_reaches_further_and_stays_on_the_pitch(self):
        for level in range(3):
            for reach in range(3):
                g = Rules(random.Random(1), level); g.reach = [reach, 0]; g.serve(); half = g.span(LEFT)/2; self.assertAlmostEqual(min(sr.LONGEST, g.paddle*sr.REACH[reach]), 2*half)
                g.move(LEFT, 0); self.assertGreaterEqual(g.paddles[LEFT]-half, 0); g.move(LEFT, 540); g.x, g.y, g.vx, g.vy = 200., 540+half-5, -900., 0.; g.step(.1); self.assertGreater(g.vx, 0); self.assertAlmostEqual(g.paddle, g.span(RIGHT))
    def test_the_computer_learns_from_every_point_and_leans_with_the_score(self):
        g = Rules(random.Random(1), 1, 1); before = g.skill; g.score = [3, 0]; self.assertGreater(g.skill, before); g.score = [0, 3]; self.assertLess(g.skill, before); g.score = [0, 0]
        g._learn(LEFT); self.assertGreater(g.skills[1], before); g._learn(RIGHT); g._learn(RIGHT); self.assertLess(g.skills[1], before); [g._learn(RIGHT) for _ in range(99)]; self.assertEqual(0, g.skill); [g._learn(LEFT) for _ in range(99)]; self.assertEqual(1, g.skill); self.assertEqual(sr.LEVELS[0][3], g.skills[0]); g.restart(); self.assertEqual(1, g.skills[1])
    def test_two_children_teach_the_computer_nothing(self): g = Rules(random.Random(1)); g._learn(LEFT); self.assertEqual(sr.LEVELS[0][3], g.skills[0])
    def test_a_better_player_gets_a_better_computer(self):
        """Somebody who misses one in five and somebody who misses one in twenty both end up with a close game."""
        ends = []
        for miss in (.35, .08):
            r = random.Random(4); g = Rules(random.Random(5), 0, 1); won = 0
            for n in range(24):
                g.restart(); g.ready(); off = 0; way = False
                for _ in range(60*400):
                    if (g.vx < 0) != way: way = g.vx < 0; off = 400 if r.random() < miss else 60
                    g.move(LEFT, g.y+off if g.y < 540 else g.y-off); g.step(DT)
                    if g.finished: break
                won += n >= 8 and g.winner == LEFT
            ends.append((g.skills[0], won))
        self.assertGreater(ends[1][0], ends[0][0]); [self.assertTrue(3 <= w <= 13, ends) for _, w in ends]
    def test_as_a_partner_the_computer_does_not_miss(self): g = Rules(random.Random(2), 2, 1, True); g.ready(); seen = play(g, 300, (LEFT,), until=lambda: g.finished); self.assertTrue(g.complete); self.assertNotIn(('oops', RIGHT), seen)


class ThePictures(unittest.TestCase):
    def test_every_picture_is_whole_at_the_last_hit_and_hidden_at_first(self):
        for i, n in enumerate(star_sky.NAMES):
            stars = star_sky.stars_of(i); self.assertTrue(40 <= len(stars) <= 70, n); self.assertTrue(all(0 <= v <= 100 for p in stars for v in p), n)
            for one in sr.LEVELS: seen = [star_sky.lit_after(i, k, one[4]) for k in range(one[4]+1)]; self.assertEqual((0, len(stars)), (seen[0], seen[-1])); self.assertTrue(all(b > a for a, b in zip(seen, seen[1:]))); self.assertEqual(len(stars), star_sky.lit_after(i, one[4]+3, one[4]))
    def test_there_is_a_word_for_everything(self):
        with open(os.path.join(HOME, 'assets', 'content', 'packs', 'en', 'pack.json'), encoding='utf-8') as f: words = json.load(f)['ui']
        for key in ['starrally.picture.'+n for n in star_sky.NAMES]+['starrally.tap.%d' % i for i in range(challenge.WAVES)]+['starrally.lantern.%d' % i for i in range(len(sr.REACH))]: self.assertTrue(words.get(key), key)


class TwoMats(unittest.TestCase):
    def two(self, knows=2, how='host', lag=.06, seed=1, miss=.15):
        f = stand_in.PretendFriend(knows=knows, after=.1, lag=lag, miss=miss, seed=seed); m = challenge.Match(f, how, rng=random.Random(seed)); return f, m
    def run_for(self, f, m, seconds, until=None, good=True):
        out = []
        for _ in range(int(seconds/DT)):
            f.step(DT)
            if m.state == 'playing': m.rules.move(LEFT, m.rules.y+(60 if good else 700))
            out += m.step(DT)
            if until and until(): break
        return out
    def test_together_over_a_slow_line_both_finish_the_same_picture(self):
        for lag in (0., .15, .4):
            for seed in range(6):
                f, m = self.two(lag=lag, seed=seed); self.run_for(f, m, 2); self.assertTrue(m.both_can); m.play(True, 5); self.run_for(f, m, 400, lambda: m.rules.finished and f.friend.rules.finished)
                a, b = m.rules, f.friend.rules; self.assertTrue(a.complete and b.complete, (lag, seed, a.lit, b.lit)); self.assertEqual((5, 5, a.needed, a.needed), (a.picture, b.picture, a.lit, b.lit)); self.assertEqual([0, 0], a.score)
    def test_a_match_still_ends_the_same_on_both(self):
        for seed in range(6):
            f, m = self.two(seed=seed, lag=.2, miss=.4); self.run_for(f, m, 2); m.play(); self.run_for(f, m, 600, lambda: m.rules.finished and f.friend.rules.finished); self.assertEqual(m.rules.score, f.friend.rules.score[::-1]); self.assertEqual(7, max(m.rules.score))
    def test_an_older_mat_or_service_gets_the_match_it_knows(self):
        f, m = self.two(knows=1); m.reach = 2; self.run_for(f, m, 2); self.assertFalse(m.both_can); m.play(True, 3); self.assertFalse(m.rules.together); self.assertEqual([0, 0], m.rules.reach); self.assertEqual({'t': 'start', 'level': 0}, f.sent[-1]); self.assertEqual([], m.wave(1)); self.assertNotIn('wave', [x['t'] for x in f.sent]); self.run_for(f, m, 5); self.assertGreater(m.rules.longest+f.friend.rules.longest, 0)
    def test_lanterns_are_told_to_a_friend_and_never_used_on_a_stranger(self):
        f, m = self.two(); m.reach = 1; self.run_for(f, m, 2); m.play(); self.run_for(f, m, .5); self.assertEqual(([1, 0], [0, 1]), (m.rules.reach, f.friend.rules.reach))
        f, m = self.two(how='find'); m.reach = 2; self.run_for(f, m, 4); self.assertEqual('playing', m.state); self.assertEqual(([0, 0], [0, 0]), (m.rules.reach, f.friend.rules.reach))
    def test_a_tap_crosses_and_cannot_be_hammered(self):
        f, m = self.two(); self.run_for(f, m, 2); self.assertEqual([('wave', LEFT, 0)], m.wave(0)); self.assertEqual([], m.wave(1)); seen = self.run_for(f, m, 3); self.assertIn(('wave', RIGHT, 0), seen); self.assertEqual([('wave', LEFT, 3)], m.wave(3))
        got = [m.heard('{"t":"wave","n":1}') for _ in range(20)]; self.assertLessEqual(sum(map(len, got)), 1)
    def test_nonsense_is_ignored(self):
        f, m = self.two(); self.run_for(f, m, 2); m.play(); self.run_for(f, m, 1); before = (m.rules.together, list(m.rules.reach), m.their_reach, m.friend_can)
        for bad in ('{"t":"wave"}', '{"t":"wave","n":"x"}', '{"t":"reach","n":null}', '{"t":"reach"}', '{"t":"start","level":0,"mode":1}'): self.assertEqual([], m.heard(bad), bad)
        self.assertEqual(before, (m.rules.together, list(m.rules.reach), m.their_reach, m.friend_can)); m.heard('{"t":"can","n":"x"}'); self.assertFalse(m.both_can)


class TheScreen(unittest.TestCase):
    def game(self, lang='en', mode='colour', friend=None, **settings):
        theme.set_mode(mode); w = stand_in.Window(HOME, lang, sound=False, **settings); g = sr.Screen(w); g.game.rng = random.Random(3); g.resize(1920, 1200); g.show(); g._timer.stop(); g.companion.resize(600, 1024); g.companion.show(); self.addCleanup(g.companion.close); self.addCleanup(g.close); g.F = friend
        if friend: g.connect_to = lambda url: friend
        return w, g
    def go(self, g, seconds, until=None):
        for _ in range(int(seconds/DT)):
            if g.F: g.F.step(DT)
            for side in (LEFT,) if g.match else (LEFT, RIGHT): g.game.move(side, g.game.y+60)
            g.advance(DT); g._timer.stop()
            if until and until(): return
    def test_the_picture_is_looked_at_before_well_done(self):
        w, g = self.game(); won = []; g.won.connect(lambda: won.append(g.shone)); self.assertEqual('start', g.page); self.assertTrue(g.poster_shown.isVisible()); g.together_button.click(); self.assertEqual('game', g.page); self.assertTrue(g.sky_shown.isVisible() and g.new_button.isVisible()); self.assertFalse(g.board.isVisible() or g.poster_shown.isVisible() or g.together_button.isVisible()); self.assertGreater(g.game.wait, 2); self.go(g, 300, lambda: g.game.finished); self.assertEqual([], won); self.assertEqual('A mosque!', g.status.text()); self.assertEqual('jingle', w.heard[-1]); self.go(g, 6); self.assertEqual(1, len(won)); self.assertGreaterEqual(won[0], sr.SHINE); self.assertEqual(len(star_sky.stars_of(0)), len(g.landed))
        g.start_again(); g._timer.stop(); self.assertEqual('start', g.page); self.assertEqual((1, 0, []), (g.game.picture, g.game.lit, g.landed)); self.assertTrue(g.game.together)
    def test_modes_and_players_and_level_can_be_changed_at_any_moment(self):
        w, g = self.game(); r = random.Random(1); g.game.ready()
        for _ in range(120): r.choice([g.match_button, g.together_button, g.players_button, g.level_button, g.new_button, *g.lantern_buttons]).click(); g.game.ready(); self.go(g, r.random()*3); g.grab()
    def test_it_remembers_only_what_it_should(self):
        w, g = self.game(); g.lantern_buttons[0].click(); self.assertEqual([1, 0], w.settings.star_rally['reach']); self.assertGreater(w.saved, 0); w2, g2 = self.game(star_rally=dict(w.settings.star_rally, skills=[.9, .1, .2])); self.assertEqual(([1, 0], [.9, .1, .2]), (g2.game.reach, g2.game.skills))
        for bad in ({'skills': 'x', 'reach': [9, 'a'], 'picture': -4}, {'skills': [2, 0, 0], 'reach': 3}, {'skills': [None]*3}): _, g3 = self.game(star_rally=bad); self.assertEqual(([0, 0], [.35]*3, 0), (g3.game.reach, g3.game.skills, g3.game.picture))
        w4, g4 = self.game(); del w4.settings.star_rally; g4.lantern_buttons[1].click(); self.assertEqual([0, 1], g4.game.reach)
    def test_everything_fits_on_the_small_screen(self):
        for lang in ('en', 'ur'):
            for f in (lambda g: None, lambda g: g.together_button.click(), lambda g: g.match_button.click()): _, g = self.game(lang); f(g); g._timer.stop(); APP.processEvents(); self.assertLessEqual(g.companion.minimumSizeHint().height(), 1024, lang); self.assertLessEqual(g.companion.minimumSizeHint().width(), 600, lang)
    def test_online_from_the_code_to_playing_again(self):
        F = stand_in.PretendFriend(after=.2, seed=2, miss=0); w, g = self.game(friend=F); g.challenge_button.click(); g.overlay.buttons['host'].click(); self.go(g, 1); self.assertEqual(['together', 'play', 'cancel'], list(g.overlay.buttons)); g.overlay.buttons['together'].click(); self.assertFalse(g.overlay.isVisible()); self.assertTrue(g.wave_rows[0].isVisible()); self.assertFalse(g.match_button.isVisible())
        g.wave_buttons[0].click(); self.assertEqual(0, g.bubbles[LEFT][1]); self.go(g, 1.9); self.assertEqual(0, g.bubbles[RIGHT][1]); self.go(g, 4); self.assertEqual([None, None], g.bubbles)
        won = []; g.won.connect(lambda: won.append(1)); self.go(g, 300, lambda: bool(won)); self.assertTrue(g.game.complete and F.friend.rules.complete); self.assertTrue(g.new_button.isVisible() and g.match_button.isVisible())
        w.box = 1; w.let_go_of_the_praise_box = lambda: setattr(w, 'box', None); g.match_button.click(); g._timer.stop(); self.assertEqual((False, 0, None, 2), (g.game.together, g.game.lit, w.box, g.match.games)); self.assertFalse(g.match_button.isVisible()); self.go(g, 1); self.assertFalse(F.friend.rules.together)
        F.miss = 1; self.go(g, 400, lambda: g.game.finished); self.assertEqual(2, len(won)); g.exit_button.click(); g.interrupted('pray'); self.assertIsNone(g.match); self.assertEqual({'t': 'bye', 'why': 'pray'}, F.sent[-1])
    def test_close_leaves_at_once_or_asks_in_the_middle_of_a_game(self):
        from PyQt6.QtTest import QTest; from PyQt6.QtCore import QPoint, Qt
        for size in ((1920, 1200), (1920, 1080), (1280, 800)):
            w, g = self.game(); g.resize(*size); left = []; g.leave.connect(lambda: left.append(1)); at = g.close_box().center().toPoint(); self.assertTrue(g.rect().contains(g.close_box().toAlignedRect())); before = list(g.game.paddles)
            QTest.mousePress(g, Qt.MouseButton.LeftButton, pos=at); QTest.mouseRelease(g, Qt.MouseButton.LeftButton, pos=at); self.assertEqual([1], left); self.assertEqual((before, False), (g.game.paddles, g.game.started))
            g.choose_mode(False); self.go(g, 4); was = (g.game.x, g.game.rally); QTest.mousePress(g, Qt.MouseButton.LeftButton, pos=at); QTest.mouseRelease(g, Qt.MouseButton.LeftButton, pos=QPoint(600, 600)); self.assertFalse(g._menu_up())           # slid off it
            QTest.mouseClick(g, Qt.MouseButton.LeftButton, pos=at); self.assertEqual(['carry_on', 'exit'], list(g.overlay.buttons)); self.assertFalse(g._timer.isActive()); g.overlay.buttons['carry_on'].click(); self.assertTrue(g._timer.isActive()); g._timer.stop(); self.assertEqual(was, (g.game.x, g.game.rally)); self.assertEqual([1], left)
            g.close_tapped(); g.overlay.buttons['exit'].click(); self.assertEqual([1, 1], left)
    def test_a_sliding_finger_is_never_close(self):
        """A finger that came down on the pitch stays with its lantern, even over Close."""
        import types; from PyQt6.QtCore import QEvent, QPointF; from PyQt6.QtGui import QEventPoint
        w, g = self.game(); g.choose_mode(False); g._timer.stop(); P = QEventPoint.State; close = QPointF(g.close_box().center())
        def touch(kind, *points): made = [types.SimpleNamespace(id=lambda n=n: n, state=lambda s=s: s, position=lambda at=at: at) for n, s, at in points]; g.event(types.SimpleNamespace(type=lambda: getattr(QEvent.Type, kind), points=lambda: made, accept=lambda: None))
        touch('TouchBegin', (0, P.Pressed, QPointF(1500, 700))); touch('TouchUpdate', (0, P.Updated, close)); touch('TouchEnd', (0, P.Released, close)); self.assertFalse(g._menu_up()); self.assertLess(g.game.paddles[RIGHT], 200)
        touch('TouchBegin', (0, P.Pressed, QPointF(200, 700)), (1, P.Pressed, close)); self.assertEqual({0: LEFT}, g.fingers); touch('TouchEnd', (0, P.Stationary, QPointF(200, 700)), (1, P.Released, close)); self.assertTrue(g._menu_up())
    def test_close_in_a_match_with_a_friend_does_not_stop_the_friend(self):
        F = stand_in.PretendFriend(after=.2, seed=2, miss=0); w, g = self.game(friend=F); g.open_challenge(); g.make_a_code(); self.go(g, 1); g.play_the_friend(); self.go(g, 3); g._timer.start(); g.close_tapped(); self.assertTrue(g._timer.isActive()); self.assertEqual('leave', g.overlay.page); self.go(g, 1); self.assertEqual('leave', g.overlay.page); g.overlay.buttons['carry_on'].click(); self.assertIsNotNone(g.match)
        g.close_tapped(); F.friend.leave('pray'); self.go(g, 1); self.assertEqual(('over', 'friend_pray'), (g.overlay.page, g.overlay.detail))
    def test_the_little_sky_counts_with_the_rally(self): w, g = self.game(); g.choose_mode(False); self.go(g, 9); self.assertGreater(g.game.rally, 0); self.assertIn('Rally: %d' % g.game.rally, [k[2] for k in g._pictures if k[0] == 'rally sky'])
    def test_the_speaker_is_the_apps_own_switch(self): w, g = self.game(); g.speaker.click(); self.assertFalse(w.settings.game_sounds); self.assertEqual(1, w.saved); g.speaker.click(); self.assertTrue(w.settings.game_sounds)
    def test_the_mat_that_joined_is_cheered_every_time(self):
        """A second game with the same friend used to leave the flag up, so no Well Done came."""
        F = stand_in.PretendFriend(after=.2, seed=2, miss=1); w, g = self.game(friend=F); won = []; g.won.connect(lambda: won.append(1)); g.open_challenge(); g.join_with('482915')
        for n in (1, 2):
            self.go(g, 3, lambda: F.friend is not None and F.friend.state == 'ready' or n == 2); F.friend.play(); self.go(g, 1); self.go(g, 400, lambda: g.game.finished); self.assertEqual(n, len(won))
    def test_only_what_moved_is_painted_and_nothing_is_left_behind(self):
        """The picture made by painting only the parts that moved is the same as one painted whole."""
        from PyQt6.QtGui import QImage, QPainter
        for together in (False, True):
            w, g = self.game(); g.choose_mode(together); g._timer.stop(); g.game.wait = .5; image = QImage(g.size(), QImage.Format.Format_RGB32); asked = []; image.fill(0); g.render(image); g.update = lambda *a: asked.append(a[0] if a else None); small = 0
            for k in range(1100):
                self.go(g, DT*1.01); region = asked; asked = []; g.update = lambda *a: asked.append(a[0] if a else None)
                if None in region: g.render(image); continue
                for one in region: g.render(image, one.boundingRect().topLeft(), one) if not one.isEmpty() else None; small += 1
                if k % 100 == 99: whole = QImage(g.size(), QImage.Format.Format_RGB32); g.render(whole); self.assertTrue(near(whole, image), (together, k))
            self.assertGreater(small, 900)


def near(a, b):
    """The same but for a faint difference where a soft edge met the side of a part."""
    x, y = (bytes(i.constBits().asarray(i.sizeInBytes())) for i in (a, b))
    if x == y: return True
    return sum(1 for i in range(0, len(x), 4) if x[i:i+3] != y[i:i+3] and max(abs(p-q) for p, q in zip(x[i:i+3], y[i:i+3])) > 40) < 40


