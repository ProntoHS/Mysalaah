"""Star Rally: which side of the pitch somebody sits on (3.54).     xvfb-run -a python3 -m unittest tests.test_rally_side"""
import os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_rally as P
from salaah import challenge, star_rally as sr
from salaah.qt import QtCore
from salaah.star_rally import FACE, LEFT, RIGHT, WIDE


class Sitting(P.TheScreen.__bases__[0]):
    go = P.TheScreen.go

    def game(self, lang='en', players=1, right=None, **k):
        w, g = P.TheScreen.game(self, lang, **k, **({} if right is None else {'star_rally': {'right': right}}))
        while g.game.players != players:
            g.players_button.click(); g._timer.stop()
        return w, g

    def at(self, g, x, y=540.0):
        """A place on the big screen, from one on the pitch as it is seen."""
        s, ox, oy = g.layout_of()
        return QtCore.QPointF(ox + x * s, oy + y * s)

    def test_left_until_somebody_says_right_and_then_it_is_remembered(self):
        w, g = self.game(); self.assertFalse(g.turned); self.assertTrue(g.side_buttons[0].chosen)
        g.side_buttons[1].click(); self.assertTrue(g.turned); self.assertEqual([False, True], [b.chosen for b in g.side_buttons])
        self.assertIs(True, w.settings.star_rally['right']); self.assertGreater(w.saved, 0); self.assertGreater(g.glows[LEFT], 0)
        _, again = self.game(right=w.settings.star_rally['right']); self.assertTrue(again.turned)
        for nonsense in ('yes', 1, None, []): self.assertFalse(P.TheScreen.game(self, star_rally={'right': nonsense})[1].right)

    def test_a_finger_on_the_right_moves_the_lantern_on_the_right(self):
        for right in (False, True):
            _, g = self.game(right=right); mine, theirs = (WIDE-100, 100) if right else (100, WIDE-100)
            self.assertEqual((LEFT, RIGHT), (g.side_of(mine), g.side_of(theirs)))
            before = g.game.paddles[RIGHT]; g.finger(g.side_of(theirs), 200); self.assertEqual(before, g.game.paddles[RIGHT])       # the computer's half is not to be had
            g.finger(g.side_of(mine), 300); self.assertEqual(300, g.game.paddles[LEFT]); self.assertAlmostEqual(FACE[RIGHT if right else LEFT], g.over(FACE[LEFT]), delta=1)

    def test_the_lantern_and_the_star_are_drawn_where_they_should_be(self):
        """The yellow of the lantern at the top of its half, and not on the other side."""
        for right in (False, True):
            _, g = self.game(right=right); g.game.ready(); g.game.move(LEFT, 250); g.game.move(RIGHT, 850); im = g.grab().toImage()
            def lit(x, y): c = im.pixelColor(self.at(g, x, y).toPoint()); return c.red() > 150 and c.blue() < 160
            row = lambda side: any(lit(FACE[side]+d, 250+e) for d in range(-34, 35, 3) for e in range(-60, 61, 6))
            self.assertEqual((not right, right), (row(LEFT), row(RIGHT)))

    def test_the_score_and_the_names_sit_with_the_players(self):
        for right in (False, True):
            _, g = self.game(right=right); g.match_button.click(); g._timer.stop(); g.game.score = [5, 2]; g.retell()
            self.assertEqual(('2', '5') if right else ('5', '2'), (g.left_score.text(), g.right_score.text()))
            self.assertEqual(['Computer', 'You'] if right else ['You', 'Computer'], [n.text() for n in g.names])

    def test_the_figures_on_the_big_screen_change_places_too(self):
        def figures(right, score):
            _, g = self.game(right=right); g.match_button.click(); g._timer.stop(); g.game.score = list(score); g.retell(); im = g.grab().toImage()
            def white(x, y): c = im.pixelColor(self.at(g, x, y).toPoint()); return min(c.red(), c.green(), c.blue()) > 200
            return [frozenset((x, y) for x in range(-50, 51, 7) for y in range(20, 200, 7) if white(middle + x, y)) for middle in (WIDE/2 - 200, WIDE/2 + 200)]
        plain, turned = figures(False, [5, 2]), figures(True, [5, 2])
        self.assertTrue(all(plain)); self.assertNotEqual(plain[0], plain[1]); self.assertEqual([plain[1], plain[0]], turned)

    def test_it_is_asked_before_a_game_and_never_in_the_middle_of_one(self):
        _, g = self.game(); self.assertTrue(g.side_row.isVisibleTo(g.companion)); g.match_button.click(); self.go(g, 2); self.assertFalse(g.side_row.isVisibleTo(g.companion))
        g.new_button.click(); g._timer.stop(); self.assertTrue(g.side_row.isVisibleTo(g.companion))

    def test_two_children_at_one_mat_have_a_side_each(self):
        _, g = self.game(players=2, right=True); self.assertFalse(g.turned); self.assertFalse(g.side_row.isVisibleTo(g.companion)); self.assertEqual((LEFT, RIGHT), (g.side_of(100), g.side_of(WIDE-100)))

    def test_a_mat_online_chooses_for_itself_and_tells_nobody(self):
        F = P.stand_in.PretendFriend(after=.2, seed=2, miss=0); w, g = self.game(players=2, friend=F); g.open_challenge(); g.make_a_code(); g._timer.stop()
        g.retell(); self.assertTrue(g.side_row.isVisibleTo(g.companion)); g.side_buttons[1].click(); self.assertTrue(g.turned)
        self.go(g, 1); g.play_the_friend(); self.go(g, 3); self.assertFalse(g.side_row.isVisibleTo(g.companion)); self.assertEqual(['Friend', 'You'], [n.text() for n in g.names])
        for x in (100, WIDE-100): self.assertEqual(LEFT, g.side_of(x))                          # the whole pitch is theirs, as before
        self.assertEqual({'host', 'can', 'start', 'ping', 'pong', 'p', 'serve', 'hit', 'miss'} | {m['t'] for m in F.sent}, {'host', 'can', 'start', 'ping', 'pong', 'p', 'serve', 'hit', 'miss'})
        self.assertGreater(g.game.rally+g.game.longest, 0)


class AllOfItFromTheRight(P.TheScreen):
    """The tests of the game itself, by somebody sitting on the right."""
    def game(self, lang='en', mode='colour', friend=None, **settings):
        w, g = P.TheScreen.game(self, lang, mode, friend, **settings); g.right = True; g.retell(); return w, g


class TheSmallScreen(__import__('test_rally_fits').TheSmallScreen):
    """Every page still fits, with a side to choose on it, and while waiting for a friend."""
    def every_page(self, lang):
        yield from super().every_page(lang)
        F = P.stand_in.PretendFriend(after=60); _, g = self.game(lang, friend=F); g.open_challenge(); g.make_a_code(); self.go(g, .5); g.retell(); yield 'waiting for a friend', g
        F = P.stand_in.PretendFriend(after=.2); _, g = self.game(lang, friend=F); g.open_challenge(); g.make_a_code(); self.go(g, 1); g.retell(); yield 'a friend is here', g


if __name__ == '__main__':
    unittest.main()
