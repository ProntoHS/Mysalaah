"""3.64, the first three of Harry's "edits to be made": Mosque Explorer to the children's section, the battery page's
batteries drawn like the one on the top strip, and square Normal and Saver keys with bigger lettering."""
import unittest
from unittest import mock

from tests.test_battery import APP, ASSETS, MainWindow, OnTheMat, going, charging
from salaah import battery, theme
from salaah.qt import QtCore, QtGui, QtWidgets


class MosqueExplorerIsAChildrensGame(unittest.TestCase):
    mat, wait = OnTheMat.mat, OnTheMat.wait

    def setUp(self):
        OnTheMat.setUp(self)
        # A stand-in for the walk's drawing window, as in test_ui: without a graphics card Qt itself falls over.
        from salaah.mosque_explorer import view as V
        for name, stand_in in (("showFullScreen", lambda v: setattr(v, "shown", True)),
                               ("show", lambda v: setattr(v, "shown", True)),
                               ("hide", lambda v: setattr(v, "shown", False)),
                               ("isVisible", lambda v: getattr(v, "shown", False))):
            patcher = mock.patch.object(V.MosqueView, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)
        plain = staticmethod(lambda window, parent=None: QtWidgets.QWidget(parent))
        patcher = mock.patch.object(QtWidgets.QWidget, "createWindowContainer", plain)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_it_is_on_the_childrens_menu_and_not_on_knowledge(self):
        w = self.mat()
        self.assertIn("explorer", w.children_menu.sheet.names)
        self.assertNotIn("explorer", w.knowledge_menu.sheet.names)

    def test_its_tile_and_its_name_went_with_it(self):
        for end in ("", "-black", "-mono", "-mono-white", "-night"):
            self.assertTrue((ASSETS / "children" / "tiles" / f"explorer{end}.webp").is_file(), end)
        for lang in ("en", "ar", "fr", "es", "ur", "hi", "zh", "ru", "pt", "bn"):
            self.assertTrue((ASSETS / "children" / "labels" / f"explorer.{lang}.png").is_file(), lang)

    def test_the_tile_opens_it_and_closing_it_comes_back_to_the_childrens_menu(self):
        w = self.mat()
        w.open_the_children_menu()
        next(t for t in w.children_menu.tiles if t.name == "explorer").click()
        self.addCleanup(w.close_the_explorer)
        self.wait()
        self.assertTrue(w.explorer.is_open)
        w.explorer.game.view._close()
        self.wait()
        self.assertIs(w.corner_screen.currentWidget(), w.children_menu)


class TheBatteryPage(unittest.TestCase):
    mat, wait = OnTheMat.mat, OnTheMat.wait

    def setUp(self):
        OnTheMat.setUp(self)

    def page(self, reading, mode="colour"):
        w = self.mat(theme=mode)
        w.battery.hear(reading)
        w.open_battery()
        self.wait()
        return w, w.battery_page.drawn

    def test_on_the_charger_the_batteries_are_outlined_in_the_strips_green(self):
        for mode in ("colour", "dark", "light"):
            with self.subTest(mode):
                w, page = self.page(charging(60), mode)
                self.assertEqual([QtGui.QColor(theme.palette().green).name()] * 5, [c.name() for c in page.outlines()])

    def test_on_the_battery_they_are_in_the_strips_ink(self):
        w, page = self.page(going(60, cell=3700))
        self.assertEqual([QtGui.QColor(theme.palette().ink).name()] * 5, [c.name() for c in page.outlines()])

    def test_low_and_going_down_the_big_one_is_red(self):
        w, page = self.page(going(15, cell=3500), "light")
        self.assertEqual("#b4443a", page.outlines()[0].name())

    def test_the_outline_colour_is_what_is_painted(self):
        w, page = self.page(charging(60))
        image = page.grab().toImage()
        u = min(page.width() / 1920, page.height() / 900)
        left = (page.width() - 1920 * u) / 2 + 54 * u                  # the big battery's left side, above its fill
        on_the_side = image.pixelColor(round(left), round(230 * u))
        self.assertEqual(QtGui.QColor(theme.palette().green).name(), on_the_side.name())

    def test_the_two_keys_are_square_and_bigger_lettered(self):
        for lang in ("en", "ru", "ur"):
            with self.subTest(lang):
                w = self.mat(lang=lang)
                w.battery.hear(going(60, cell=3700))
                w.open_battery()
                self.wait()
                keys = w.battery_page.drawn.keys
                self.assertEqual(2, len(keys))
                for key in keys:
                    self.assertEqual(key.width(), key.height())
                    self.assertGreaterEqual(key.font().pixelSize(), w.px(38))       # the four boxes' lettering was 31
                    self.assertLessEqual(max(key.fontMetrics().horizontalAdvance(line)
                                             for line in key.text().split("\n")), key.width() - w.px(8), key.text())
                self.assertFalse(keys[0].geometry().intersects(keys[1].geometry()))
