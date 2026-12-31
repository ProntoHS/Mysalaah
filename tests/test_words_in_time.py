"""The words go red when they are heard, not when the player is launched. Put in tests/, beside the others."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock
sys.path.insert(0, os.environ.get("APP", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from salaah import audio, duaboard, passages, reading, ui      # noqa: E402
from salaah.passages import Passage                            # noqa: E402


class Player:
    """A real Recitation's clock, set by hand: seconds since the player was launched."""
    at, busy = 0.0, True
    def position(self): return self.at


class TheWordsWaitForTheVoiceTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(audio, "LATE", 0.5); p.start(); self.addCleanup(p.stop); self.player = Player(); self.lit = []

    def at(self, tick, *times):
        out = []
        for t in times:
            self.lit.clear(); self.player.at = t; tick(); out.append(self.lit[-1])
        return out

    def test_the_sum(self):
        self.assertIsNone(audio.heard(None)); self.assertAlmostEqual(1.5, audio.heard(2.0)); self.assertAlmostEqual(-0.3, audio.heard(0.2)); self.assertEqual(2.0, audio.heard(2.0, NS(tapped=True))); self.assertAlmostEqual(1.5, audio.heard(2.0, NS(tapped=False)))

    def test_the_quran_page(self):
        words = NS(whole_only=lambda *_: False, word_at=lambda s, v, t: next((i for i, (a, b) in enumerate(((0, 1), (1, 2))) if a <= t < b), None))
        page = NS(reciting=True, held=False, resting=0, waiting=False, win=NS(recitation=self.player, word_times=words), keep_up=lambda: None, number=1, at_verse=0, spread=NS(verses=[NS(number=1)], highlight_at=lambda v, w: self.lit.append(w), clear_highlight=lambda: self.lit.append(None)))
        self.assertEqual([None, 0, 0, 1, 1, None], self.at(lambda: reading.Reader.tick(page), .4, .6, 1.4, 1.6, 2.4, 2.6))

    def passage(self):
        p = object.__new__(Passage); object.__setattr__(p, "times", ((0, 1000), (1000, 2000))); return p

    def test_a_passage_and_a_dua(self):
        line = NS(set_highlight=lambda h: self.lit.append(h and h[1]), set_progress=lambda *_: None); win = NS(recitation=self.player)
        page = NS(saying=True, win=win, at=0, passages=NS(at=lambda _i: self.passage()), arabic=line); self.assertEqual([None, 0, 1, None], self.at(lambda: passages.PassageReader.tick(page), .4, .6, 1.6, 2.6))
        board = NS(said_by=NS(item=self.passage(), words=line), win=win); self.assertEqual([None, 0, 1, None], self.at(lambda: duaboard.DuaBoard.tick(board), .4, .6, 1.6, 2.6))

    def timings(self, note):
        folder = Path(tempfile.mkdtemp()); f = folder / "x.json"; f.write_text(json.dumps({"schema": audio.SCHEMA, "file": "x.mp3", "note": note, "segments": [{"start": 0, "end": 2, "words": [{"start": 0, "end": 1}, {"start": 1, "end": 2}]}]}), encoding="utf-8"); return audio.Timings.load(f)

    def test_the_prayer_and_the_beads_unless_they_were_tapped_in_on_the_mat(self):
        from salaah.timing import TapSession
        plain = self.timings("worked out"); session = TapSession(["a b"], plain); session.tap(1.6); tapped = self.timings(session.timings()["note"]); self.assertFalse(plain.tapped); self.assertTrue(tapped.tapped)
        for timings, want in ((plain, [None, 0, 1]), (tapped, [0, 0, 1])):
            lines = NS(set_highlight=lambda h: self.lit.append(h and h[1])); w = NS(current_page=NS(arabic=["a b"], first_segment=0), audio_for=lambda _p: timings, recitation=self.player, slide=lines); self.assertEqual(want, self.at(lambda: ui.MainWindow.follow_audio(w), .4, .6, 1.6))
            w = NS(dhikr_now=("x", lines), recitation=self.player, timings={"x": timings}); self.assertEqual(want, self.at(lambda: ui.MainWindow.follow_dhikr(w), .4, .6, 1.6))

    def test_nothing_else_lights_a_word_by_the_players_own_clock(self):
        root = Path(audio.__file__).parent; found = {p.name for p in root.glob("*.py") if ".recitation.position()" in p.read_text(encoding="utf-8")}; self.assertEqual({"ui.py", "reading.py", "passages.py", "duaboard.py", "timing.py", "story.py"}, found)     # story.py lights by its own heard()


if __name__ == "__main__":
    unittest.main()
