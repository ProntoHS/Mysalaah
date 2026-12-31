"""Whoever is chosen in Settings, "Who is shown", is shown: nothing else asks."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from salaah.qt import QtWidgets
from salaah.settings import Settings
from salaah.topics import film_folders, menu_film, story_film

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])      # kept: pictures need it


class FilmsForWhoeverIsShown(unittest.TestCase):
    """films/girl holds the pages drawn again. The rest are the ones everybody has."""

    def setUp(self):
        self.box = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.box, True)
        self.films = self.box / "content" / "topics" / "wudu" / "films"
        (self.films / "girl").mkdir(parents=True)
        for name in ("01.webp", "01-rtl.webp", "02.webp", "03.webp", "04.gif"):
            (self.films / name).write_bytes(b"x")

    def girl(self, *names):
        for name in names:
            (self.films / "girl" / name).write_bytes(b"x")

    def test_a_page_drawn_again_is_hers_and_the_others_are_everybodys(self):
        self.girl("03.webp")
        self.assertEqual(self.films / "girl" / "03.webp", story_film(self.box, "wudu", 2, "girl"))
        self.assertEqual(self.films / "02.webp", story_film(self.box, "wudu", 1, "girl"))
        self.assertEqual(self.films / "04.gif", story_film(self.box, "wudu", 3, "girl"))
        self.assertIsNone(story_film(self.box, "wudu", 4, "girl"))

    def test_the_boy_never_sees_hers(self):
        self.girl("03.webp", "05.webp")
        for given in ((), ("boy",), ("",)):
            self.assertEqual(self.films / "03.webp", story_film(self.box, "wudu", 2, *given))
            self.assertIsNone(story_film(self.box, "wudu", 4, *given))

    def test_the_picture_menu_keeps_its_places_to_touch(self):
        """Arabic and Urdu have the picture the other way round, and the places to touch with it. So
        her left-to-right picture is not used there: his right-to-left one is, until hers comes."""
        self.girl("01.webp")
        self.assertEqual(self.films / "girl" / "01.webp", menu_film(self.box, "wudu", "en", "girl"))
        self.assertEqual(self.films / "01-rtl.webp", menu_film(self.box, "wudu", "ur", "girl"))
        self.girl("01-rtl.webp")
        self.assertEqual(self.films / "girl" / "01-rtl.webp", menu_film(self.box, "wudu", "ur", "girl"))
        self.assertEqual(self.films / "01-rtl.webp", menu_film(self.box, "wudu", "ur"))

    def test_with_nothing_drawn_again_every_topic_is_as_it_was(self):
        for folder in sorted((ASSETS / "content" / "topics").glob("*/films")):
            topic = folder.parent.name
            if (folder / "girl").is_dir():
                continue
            for i in range(14):
                self.assertEqual(story_film(ASSETS, topic, i), story_film(ASSETS, topic, i, "girl"))

    def test_the_topic_page_asks_for_whoever_settings_says(self):
        from unittest import mock
        from salaah import topics
        asked = []

        class Panel:
            def set_menu(self, *a): pass
            def show_path(self, path): return False

        class Win:
            assets = ASSETS
            settings = Settings(figure="girl")

        class Page:
            win, film_panel, topic = Win(), Panel(), "wudu"
            data = {"items": [{"a": 1}, {"a": 2}], "menu": True}
            def lang(self): return "en"

        page = Page()
        with mock.patch.object(topics, "story_film", lambda *a, **k: asked.append(a[-1])), \
                mock.patch.object(topics, "menu_film", lambda *a, **k: asked.append(a[-1])):
            for item in page.data["items"]:
                topics.TopicScreen.show_the_film(page, item)
        self.assertEqual({"girl"}, set(asked))


class HerOwnPictures(unittest.TestCase):
    """The pages Harry made for the girl. The rest of wu'du is hands, arms and feet, and the rest of
    the pillars has nobody in it. Her sujood came on 31 December 2026 and waits for his scholar."""
    HERS = {"wudu": ["01-rtl", "01", "03", "04", "05", "07", "08"], "pillars": ["01-rtl", "01", "02", "03"]}

    def test_these_and_no_others(self):
        for topic, names in self.HERS.items():
            films = ASSETS / "content" / "topics" / topic / "films"
            self.assertEqual(sorted(f"{n}.webp" for n in names), sorted(f.name for f in (films / "girl").iterdir()))

    def test_each_is_the_size_and_length_of_the_one_it_stands_in_for(self):
        from salaah.qt import QtGui
        for topic, names in self.HERS.items():
            films = ASSETS / "content" / "topics" / topic / "films"
            for name in names:
                with self.subTest(topic=topic, name=name):
                    his, hers = (QtGui.QImageReader(str(d / f"{name}.webp")) for d in (films, films / "girl"))
                    self.assertEqual((1280, 580), (hers.size().width(), hers.size().height()))
                    self.assertEqual(his.imageCount(), hers.imageCount())
                    his.read(), hers.read()
                    self.assertEqual(his.nextImageDelay(), hers.nextImageDelay())
                    self.assertLess((films / "girl" / f"{name}.webp").stat().st_size, 3_000_000)

    def test_the_sujood_is_her_own(self):
        films = ASSETS / "content" / "topics" / "pillars" / "films"
        self.assertEqual(films / "girl" / "03.webp", story_film(ASSETS, "pillars", 2, "girl"))
        self.assertEqual(films / "03.webp", story_film(ASSETS, "pillars", 2))


class TheBridgeDoesNotAsk(unittest.TestCase):
    def test_its_menu_has_the_rakaat_and_the_games_and_nothing_about_who(self):
        from salaah.salaah_bridge import SalaahBridge
        for lang in ("en", "ur", "ru"):
            game = SalaahBridge(lang, "colour", who="girl")
            game.side.resize(600, 1024)
            game.side.show_menu(False)
            game.side.grab()
            self.assertEqual(6, len(game.side.buttons))
            for box, do in list(game.side.buttons)[:3]:
                do()
            self.assertEqual("girl", game.view.who)
            self.assertFalse(hasattr(game.side, "whoTapped"))

    def test_no_words_are_left_over(self):
        for path in (ASSETS / "salaah-bridge" / "strings").glob("*.json"):
            words = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse({"who", "boy", "girl"} & set(words), path.name)


if __name__ == "__main__":
    unittest.main()
