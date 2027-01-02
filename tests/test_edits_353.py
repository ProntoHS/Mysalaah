"""3.53, Harry's "edits to be made": the Well Done box off, home after a quarter of an hour on a mat set never to sleep, a slightly smaller earth,
the radio's < and > where the menus' are, and a prophet's tile going blank when touched like the others."""
import os, sys, types, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_two_screens import Mat, settle
from salaah import pager
from salaah.qt import QtCore, QtGui
from salaah.our_world.page import STRIP, OurWorld
from salaah.theme import palette
from salaah.ui import MainWindow
import salaah.ui as ui
NEVER_HOME = getattr(ui, "NEVER_HOME", 15)


class TheWellDoneBox(Mat):
    def test_it_is_off_and_no_praise_is_played(self):
        w = self.mat(); w.open_a_game('starrally'); g = w.games['starrally']; settle(); said = []; w.praise.play = said.append
        w.say_well_done(g); settle()
        self.assertFalse(MainWindow.WELL_DONE); self.assertIsNone(w.praise_box); self.assertIsNone(w.notice); self.assertEqual([], said)

    def test_it_is_only_switched_off(self):
        w = self.mat(); w.WELL_DONE = True; w.open_a_game('starrally'); settle(); w.say_well_done(w.games['starrally']); self.assertIsNotNone(w.praise_box)


class NeverToSleep(Mat):
    def away(self, **s):
        w = self.mat(sleep_after=0, **s); w.open_the_knowledge_menu(); settle(); w.stir(); return w

    def at_home(self, w):
        return w.stack.currentWidget() is w.welcome

    def test_a_quarter_of_an_hour_is_counted(self):
        w = self.away(); self.assertEqual(15 * 60_000, NEVER_HOME * 60_000); self.assertTrue(w.idle.isActive()); self.assertEqual(NEVER_HOME * 60_000, w.idle.interval())

    def test_then_home_and_still_awake(self):
        w = self.away(); w.maybe_sleep(); settle(); self.assertTrue(self.at_home(w)); self.assertFalse(w.asleep); self.assertIsNone(w.notice, 'no sleep warning')

    def test_the_radio_keeps_the_page(self):
        w = self.away(); w.radio_screen.playing = {'id': 'x'}; w.maybe_sleep(); self.assertFalse(self.at_home(w)); self.assertTrue(w.idle.isActive()); w.radio_screen.playing = None

    def test_a_recitation_a_passage_a_prayer_sounding_or_an_update_keep_it(self):
        for name in ('reciting', 'passage', 'sounding', 'updating'):
            with self.subTest(name):
                w = self.away()
                if name == 'reciting': w.reader.reciting = True
                if name == 'passage': w.saying_a_passage = lambda: True
                if name == 'sounding': w.something_is_sounding = lambda: True
                if name == 'updating': w.updating = True
                w.maybe_sleep(); self.assertFalse(self.at_home(w)); self.assertTrue(w.idle.isActive())
                if name == 'reciting': w.reader.reciting = False

    def test_a_paused_recitation_does_not(self):
        w = self.away(); w.reader.reciting = True; w.recitation_is_held = lambda: True; w.maybe_sleep(); self.assertTrue(self.at_home(w)); w.reader.reciting = False

    def test_a_mat_that_does_sleep_is_as_it_was(self):
        w = self.mat(sleep_after=3); w.open_the_knowledge_menu(); w.stir(); self.assertEqual(180_000, w.idle.interval()); w.maybe_sleep(); self.assertIsNotNone(w.notice); self.assertFalse(self.at_home(w))


class TheEarth(unittest.TestCase):
    def test_a_touch_smaller_beside_the_small_screen_and_only_there(self):
        for w, h in ((1980, 1080), (900, 1080)):      # limited by the height, then by the width
            box = QtCore.QRectF(0, 0, w, h); at = lambda beside: OurWorld.ball_at.fget(types.SimpleNamespace(beside=beside, globe_box=box, zoom=1., fit=(1., w + 2 * STRIP if beside else w, h)))[1]
            self.assertAlmostEqual(min(w / 2 / 1.07, h * .56) * .95, at(True)); self.assertAlmostEqual(min((w - 56) / 2, (h - 52) / 2, 505.), at(False))


class TheRadioArrows(Mat):
    def test_where_the_menus_have_theirs(self):
        w = self.mat(); w.open_the_children_menu(); r = w.radio_screen; w.corner_screen.setCurrentWidget(r); r.online = lambda: True; r.retitle(); r.fill(); settle()
        k = min(r.width() / 1980, r.height() / 1080); top = (r.height() - 1080 * k) / 2
        for a in r.arrows:
            self.assertAlmostEqual(top + pager.AT[a.which][1] * k, a.geometry().center().y(), delta=1.5)


class AProphetsTile(Mat):
    def test_touched_it_goes_blank_like_the_others(self):
        w = self.mat(); w.open_the_prophets_menu(); settle(); tile = w.prophets_menu.tiles[1]
        def colours():
            im = tile.grab().toImage()
            return {im.pixelColor(x, y).name() for x in range(4, im.width() - 4, 11) for y in range(4, im.height() - 4, 11)}
        self.assertGreater(len(colours()), 1); tile.setDown(True); self.assertEqual({QtGui.QColor(palette().pressed).name()}, colours()); tile.setDown(False)


if __name__ == '__main__':
    unittest.main()
