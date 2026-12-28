"""3.52: nothing on the big screen that the 7" has already, the menus' arrows clear of the names, and no four-pointed sparkles on the tiles."""
import glob, os, sys, unittest
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from test_ramadan import APP, settle, shut
from salaah.qt import QtGui
from salaah.content import available_packs, load
from salaah.main import ASSETS
from salaah.settings import Settings
from salaah.ui import MainWindow
C, K = load(ASSETS), available_packs(ASSETS)

class Mat(unittest.TestCase):
    def mat(self, side=True, **s):
        w = MainWindow(C, K, Settings(**{'theme': 'colour', 'place': 'Bury', **s}), scale=1200/1080, save_settings=False, aspect=None, side=side); w.resize(1920, 1200); w.show()
        if w.side is not None: w.side.resize(600, 1024); w.side.show()
        self.addCleanup(lambda: shut(w)); settle(); return w

class OnlyOneOfEachButton(Mat):
    def both(self, page, panel): page.grab(); panel.grab(); return page, panel
    def test_the_world(self):
        w = self.mat(); w.rooms.enter_world(); settle(); m = w.rooms.world
        if m is None: self.skipTest('no OpenGL here')
        m.grab(); p = w.rooms.world_panel; p.grab(); left = {k[0] for _, k in m.card_spots}; self.assertLessEqual(left, {'town'}); self.assertLessEqual({'prayer', 'watch', 'everyone', 'home', 'add', 'close'}, {k[0] for _, k in p.spots})
        for go in (lambda: m.do(('add',)), lambda: m.do(('makkah',)), m.everyone): go(); m.grab(); self.assertFalse([k for _, k in m.card_spots if k[0] != 'town'])
    def test_mosques_near_you(self):
        w = self.mat(); w.rooms.enter_near(); settle(); m = w.rooms.near; m.grab(); p = w.rooms.near_panel; p.grab(); here = {k[0] for _, k in m.spots}
        self.assertLessEqual(here, {'pick', 'want'}); self.assertLessEqual({'pick', 'turn', 'star', 'close'}, {k[0] for _, k in p.spots}); m.star(); m.grab(); p.grab(); self.assertNotIn('edit', {k[0] for _, k in m.spots}); self.assertIn('edit', {k[0] for _, k in p.spots})
    def test_the_duas(self):
        w = self.mat(); w.rooms.enter_the_house(); settle(); h = w.rooms.house
        if h is None: self.skipTest('no OpenGL here')
        h.grab(); p = w.rooms.house_panel; p.grab(); self.assertFalse(h.close_button); self.assertNotEqual(('close',), h.hit(h.close_box().center())); self.assertIn(('close',), [k for _, k in p.spots])
    def test_without_the_small_screen_everything_is_on_the_big_one(self):
        w = self.mat(side=False); r = w.rooms; r.enter_near(); settle(); r.near.grab(); self.assertLessEqual({'star', 'turn'}, {k[0] for _, k in r.near.spots})
        if r.world is not None: r.enter_world(); settle(); r.world.grab(); self.assertLessEqual({'prayer', 'watch', 'everyone', 'add'}, {k[0] for _, k in r.world.card_spots})
        if r.house is not None: self.assertTrue(r.house.close_button)
    def test_words_stay_on_the_card_in_every_language(self):
        """The narrow words beside the earth, and the narrower card of a mosque."""
        for lang in ('en', 'ar', 'ur', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'zh'):
            with self.subTest(lang):
                w = self.mat(lang=lang); r = w.rooms; r.enter_near(); settle(); r.near.grab(); self.assertTrue(r.near.card_box.contains(r.near.code_box))
                if r.world is not None:
                    r.enter_world(); settle(); r.world.grab(); self.assertFalse(r.world.card_box.intersects(r.world.globe_box)); self.assertTrue(all(r.world.card_box.contains(b) for b, _ in r.world.card_spots))

class TheArrows(Mat):
    def test_no_name_is_behind_one(self):
        from salaah import pager
        w = self.mat()
        for sheet in (w.knowledge_menu.sheet, w.children_menu.sheet):
            foot = 0
            for name in sheet.names:
                for f in glob.glob(str(sheet.where / 'labels' / f'{name}.*.png')):
                    r = QtGui.QRegion(QtGui.QBitmap.fromImage(QtGui.QImage(f).createAlphaMask())).boundingRect(); h = QtGui.QImage(f).height(); foot = max(foot, sheet.name_at[1]-h//2+r.bottom()+1)
            top = pager.AT['prev'][1]-pager.DRAWN//2; low = pager.AT['prev'][1]+pager.DRAWN//2
            self.assertGreater(top, sheet.slots[0][1]+foot); self.assertLess(low, sheet.slots[4][1]+sheet.name_at[1]-60)

class RoundDots(unittest.TestCase):
    def test_a_sparkle_is_round_now(self):
        """Where one of the largest was: ink in the middle, and nothing out where its points used to be."""
        for name, x, y in (('knowledge-menu/tiles/umrah', 351, 74), ('knowledge-menu/tiles/wudu', 338, 84)):
            for look in ('', '-night', '-mono', '-mono-white'):
                m = QtGui.QMovie(str(ASSETS / f'{name}{look}.webp'))
                for t in range(0, 36, 7):
                    m.jumpToFrame(t); i = m.currentImage(); a = lambda dx, dy: i.pixelColor(x+dx, y+dy).alpha()
                    with self.subTest(name+look, t=t): self.assertGreater(a(0, 0), 200); self.assertFalse([d for d in (11, 13, 15) if max(a(d, 0), a(-d, 0), a(0, d), a(0, -d)) > 90])

if __name__ == '__main__': unittest.main()
