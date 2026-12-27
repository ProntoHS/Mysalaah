"""Start again, in Umrah Explorer and Hajj Explorer.     python3 -m unittest tests.test_start_again"""
import importlib, json, os, sys, unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from salaah.qt import QtCore, QtGui, QtWidgets, Qt
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
GAMES = {'umrah': ('UmrahExplorer', 9, 'miqat'), 'hajj': ('HajjExplorer', 13, 'hotel')}
FRESH = {'found': [], 'step': 0, 'walk': '', 'lap': 0.0}
LANGS = ('en', 'bn', 'es', 'fr', 'hi', 'pt', 'ru', 'ur', 'zh')

def game(name, progress=None, lang='en'):
    pack = importlib.import_module('salaah.%s_explorer' % name); g = getattr(pack, GAMES[name][0])(lang, 'colour', progress=progress); g.saved = []; g.progressChanged.connect(g.saved.append); g.side.resize(600, 1024); g._changed(); g.saved.clear(); g.view.step(.001); return g
def tap(s, x, y):
    E = QtGui.QMouseEvent
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease): app.sendEvent(s, E(kind, QtCore.QPointF(x, y), QtCore.QPointF(x, y), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
def middle(r): return r.center().x(), r.center().y()

class StartAgain(unittest.TestCase):
    def fresh(self, name, g):
        v = g.view; at = v.x, v.z; self.assertEqual({k: v.progress()[k] for k in FRESH}, FRESH, name); [v.step(.05) for _ in range(40)]
        self.assertEqual((v.room, v.x, v.z), (GAMES[name][2], *at)); self.assertFalse(v.path or v.jump or v.card or v.item or v.fade); self.assertEqual(v.toast[0], v.words['hint'])
    def test_from_every_step_and_the_middle_of_every_long_walk(self):
        for name, (_, last, _) in GAMES.items():
            for at in range(last+1):
                for lap in (0, 3.4):
                    g = game(name, {'step': at, 'lap': lap, 'walk': 'x' if lap else '', 'found': ['ihram', 'kiswah']}); g.view.restart(); self.fresh(name, g); self.assertEqual({k: g.saved[-1][k] for k in FRESH}, FRESH)
    def test_from_the_middle_of_anything(self):
        """Walking, turning, changing place, on the bus, a card open, a pebble in the air: none of it carries on afterwards."""
        for name in GAMES:
            V = importlib.import_module('salaah.%s_explorer.view' % name)
            g = game(name); v = g.view; i = V.ITEMS['ihram']; v.walk_to(i['stand'], i); v.step(.1); self.assertTrue(v.path); v.restart(); self.fresh(name, g)
            g = game(name, {'step': 4 if name == 'umrah' else 9}); v = g.view; v.go_room('hall'); v.step(.02); self.assertTrue(v.jump); v.restart(); self.fresh(name, g)
            g = game(name, {'step': 4 if name == 'umrah' else 9}); v = g.view; left = []; v.itemLeft.connect(lambda: left.append(1)); v._open(V.ITEMS['kiswah']); self.assertTrue(v.card and g.side.item); v.restart(); self.assertEqual((left, g.side.item), ([1], None)); self.fresh(name, g)
            g = game(name, {'step': 4 if name == 'umrah' else 9, 'walk': 'tawaf', 'lap': 1.}); v = g.view; v.walk_lap(); [v.step(.05) for _ in range(900) if v.lap < 1.2]; self.assertTrue(v.path); self.assertGreater(v.lap, 1); v.restart(); self.fresh(name, g)
        g = game('hajj', {'step': 5, 'walk': 'pick', 'lap': 2}); v = g.view; v.toss(); [v.step(.05) for _ in range(400) if not v.fly]; v.toss(); v.restart(); self.fresh('hajj', g); self.assertIsNone(v.fly); self.assertEqual(v.sun[0], 1)
        g = game('hajj', {'step': 5}); v = g.view; v.bus = 'jam'; v.restart(); self.fresh('hajj', g); self.assertEqual(v.bus, '')
    def test_the_sound_switch_stays_as_it_was(self):
        for name in GAMES:
            g = game(name, {'step': 3, 'sound_on': False}); g.view.restart(); self.assertFalse(g.saved[-1]['sound_on'])
    def test_it_can_be_played_again_afterwards(self):
        for name in GAMES:
            V = importlib.import_module('salaah.%s_explorer.view' % name); g = game(name, {'step': 6}); v = g.view; v.restart(); v.step(.01); i = V.ITEMS['ihram']; v.walk_to(i['stand'], i)
            for _ in range(2000):
                v.step(.05)
                if not v.path: break
            self.assertEqual((v.at, v.card), (1, 'ihram'))
    def test_the_button_is_there_only_when_there_is_something_to_go_back_from(self):
        for name, (_, last, _) in GAMES.items():
            for p, want in ((None, False), ({'step': 1}, True), ({'found': ['ihram']}, True), ({'step': last}, False)):       # at the end, the box at the top already says Start again
                s = game(name, p).side; self.assertEqual(s._bottom()[1] is not None, want, (name, p)); tap(s, 442, 969); self.assertEqual(s.asking, want, (name, p))
    def test_it_asks_first(self):
        for name in GAMES:
            for lang in LANGS:
                g = game(name, {'step': 4 if name == 'umrah' else 9, 'walk': 'tawaf', 'lap': 2.5, 'found': ['ihram']}, lang); v, s = g.view, g.side; skip, again = s._bottom(); self.assertFalse(skip.intersects(again)); before = v.progress()
                for where in (middle(s.GO_ON), (300, 50), (300, 990), middle(skip)):                                         # Carry on, or anywhere else
                    tap(s, *middle(again)); self.assertTrue(s.asking); s.grab(); tap(s, *where); self.assertFalse(s.asking); self.assertEqual(v.progress(), before)
                self.assertFalse(s.YES.contains(again.center()))                                                         # so a double tap cannot say Yes
                tap(s, *middle(again)); tap(s, *middle(s.YES)); self.assertFalse(s.asking); self.assertEqual(s.at, 0); self.assertEqual(s.found, set()); self.fresh(name, g); self.assertIsNone(s._bottom()[1])
    def test_the_way_to_the_7th_still_works(self):
        for name in GAMES:
            g = game(name, {'step': 4 if name == 'umrah' else 9, 'walk': 'tawaf', 'lap': 2.5}); tap(g.side, *middle(g.side._bottom()[0])); self.assertEqual((g.view.lap, g.side.asking), (6, False))
    def test_a_card_or_the_map_coming_up_takes_the_question_away(self):
        for name in GAMES:
            s = game(name, {'step': 3}).side; s.asking = True; s.show_card('ihram'); self.assertFalse(s.asking); s.asking = True; s.show_map(); self.assertFalse(s.asking)
    def test_the_words_are_there_in_every_language(self):
        for name in GAMES:
            V = importlib.import_module('salaah.%s_explorer.view' % name)
            for lang in LANGS:
                with open(os.path.join(V.ASSETS, 'strings', lang+'.json'), encoding='utf-8') as f: d = json.load(f)
                for k in ('again', 'sure', 'carry_on'): self.assertTrue(d[k].strip(), (name, lang, k))

if __name__ == '__main__': unittest.main()
