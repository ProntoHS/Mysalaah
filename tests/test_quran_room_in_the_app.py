"""The Qur'an room of version 4 joined to the app (salaah/rooms.py). Put in the app's tests/, beside the others."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.environ.get('APP', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
os.environ['HOME'] = tempfile.mkdtemp()
try: from salaah.qt import QtCore, QtWidgets
except ImportError: raise unittest.SkipTest('this one is for the app')
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.settings import Settings
from salaah.ui import MainWindow
from salaah import theme
if not hasattr(theme.Palette, 'strong'): theme.Palette.strong = property(lambda self: self.ink)
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
CONTENT, PACKS = load(ASSETS), available_packs(ASSETS)


def settle(n=15):
    for _ in range(n):
        APP.processEvents()


def shut(w):
    """The app's own way of closing a window (tests/test_ui.py): left to deleteLater alone, a
    window from the test before goes on hearing events half gone, and Qt aborts the run."""
    w.rooms.stop_moving()
    w.shutdown()
    if w.side is not None:
        w.side.close(); w.side.deleteLater()
    w.close(); w.deleteLater(); settle()


class TheRoomOfThreeBookcasesTest(unittest.TestCase):
    def window(self, side=True, **settings):
        w = MainWindow(CONTENT, PACKS, Settings(**{"theme": "colour", "place": "Bury", "latitude": 53.6, "longitude": -2.3, **settings}), scale=1, save_settings=False, aspect=None, side=side)
        w.resize(1920, 1080); w.show(); settle(); self.addCleanup(shut, w); w.open_corner("quran"); settle()
        if not w.rooms.ready: self.skipTest("this needs a desktop with graphics")
        return w, w.rooms

    def still(self, rooms):
        end = time.time() + 20
        while rooms.room.glide and rooms.room.glide.running and time.time() < end: APP.processEvents()

    def test_the_seven_inch_moves_the_shelves_and_knows_where_they_are(self):
        w, r = self.window(quran_places={"place": [67, 4], "ribbons": [], "opens": {}}); self.assertEqual((1, "surah", 1), (r.room.case, r.panel.view, r.panel.case))
        r.panel.bookcase.emit(2); self.assertEqual((2, 2), (r.room.case, r.panel.case)); self.still(r); r.panel.shelf.emit("juz"); self.assertEqual(("juz", "juz"), (r.room.view, r.panel.view)); self.still(r)
        r.room.take(30); self.assertEqual(30, r.panel.volume); self.still(r); r.panel.bookcase.emit(0); self.assertEqual((None, None, 0), (r.room.juz, r.panel.volume, r.panel.case)); self.assertEqual("surah", r.panel.view)

    def test_a_book_opens_its_surah_and_back_is_its_own_bookcase(self):
        w, r = self.window(); r.room.open(112); self.assertIs(w.reader, w.corner_screen.currentWidget()); self.assertEqual(112, w.reader.number); self.assertEqual("book", r.room.glide.kind); self.still(r); r.leave_the_reader(); self.assertIs(r.room, w.corner_screen.currentWidget()); self.assertEqual((2, 2), (r.room.case, r.panel.case))

    def test_from_the_seven_inch_the_book_comes_down_too(self):
        w, r = self.window(quran_places={"place": [36, 12], "ribbons": [], "opens": {}}); r.panel.opened.emit(18, 1); self.assertEqual("book", r.room.glide.kind); self.assertEqual(18, w.reader.number); self.still(r); r.leave_the_reader(); r.places.place = (36, 12); r.panel.opened.emit(36, 12); self.assertEqual("stand", r.room.glide.kind); self.assertEqual(36, w.reader.number)

    def test_the_list_gives_way_to_the_shelf(self):
        w, r = self.window(); w.open_corner_list(); settle(); r.panel.bookcase.emit(1); self.assertIs(r.room, w.corner_screen.currentWidget()); self.assertEqual(1, r.room.case)

    def test_the_ring(self):
        w, r = self.window(); r.room.take(5); self.still(r); self.assertTrue(r.ring_in_the_room()); self.assertIsNone(r.room.juz); self.still(r); self.assertTrue(r.ring_in_the_room()); self.assertFalse(w.showing(r.room))

    def test_one_screen_has_two_boards(self):
        w, r = self.window(side=False); self.assertEqual({"carry", "other"}, set(r.room.low_boards())); w, r = self.window(); self.assertEqual({}, r.room.low_boards())


if __name__ == "__main__":
    unittest.main()
