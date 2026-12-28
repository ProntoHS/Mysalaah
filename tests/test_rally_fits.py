"""3.52: Star Rally's small screen fits the 7" in every language, in the faces the mat really uses.     xvfb-run -a python3 -m unittest tests.test_rally_fits"""
import os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import pack_rally as P
from pathlib import Path
from salaah.render import Fonts

LANGUAGES = ('en', 'ar', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh')


class TheSmallScreen(P.TheScreen.__bases__[0]):
    game, go = P.TheScreen.game, P.TheScreen.go

    @classmethod
    def setUpClass(cls):
        Fonts.load(Path(P.HOME) / 'assets')

    def every_page(self, lang):
        """(name, game) for each thing the small screen can show."""
        def made(**k):
            _, g = self.game(lang, **k); return g
        yield 'start', made()
        for name, button in (('match', 'match_button'), ('together', 'together_button')):
            g = made(); getattr(g, button).click(); yield name, g
        g = made(); g.match_button.click(); g.players_button.click(); g.retell(); yield 'match, the other number of players', g
        g = made(); g.match_button.click(); g.game.started = True; g.game.winner = 0; g.game.lit = g.game.needed; g.retell(); yield 'match over', g
        for together in (False, True):
            F = P.stand_in.PretendFriend(after=.2, seed=2, miss=0); g = made(friend=F); g.open_challenge(); g.make_a_code(); self.go(g, 1); g.play_the_friend(); self.go(g, 1)
            if together:
                g.play_with_the_friend(True); self.go(g, 1)
            yield f'with a friend, together={together}', g
            g.game.started = True; g.game.winner = 0; g.game.lit = g.game.needed; g.retell(); yield f'with a friend over, together={together}', g

    def test_everything_fits(self):
        for lang in LANGUAGES:
            for name, g in self.every_page(lang):
                g._timer.stop(); P.APP.processEvents()                    # as the page was left: drawing it again would hide a late size
                wants = g.companion.minimumSizeHint()
                with self.subTest(lang=lang, page=name):
                    self.assertLessEqual(wants.height(), 1024)
                    self.assertLessEqual(wants.width(), 600)


if __name__ == '__main__':
    unittest.main()
