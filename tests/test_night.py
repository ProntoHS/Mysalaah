"""Night and auto (3.43). Harry, 26 December 2026: "i think add auto after maghrib inside screen
mode, colour, night, auto". Night is the coloured pictures on black, with cream words."""
import ast
import importlib
import json
import os
import sys
import tempfile
import time as clock_
import unittest
from datetime import datetime, time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from salaah import theme                                                             # noqa: E402
from salaah.settings import Settings, carried_over                                   # noqa: E402

ASSETS = ROOT / "assets"


def light(colour: str) -> float:
    c = colour.lstrip("#")
    part = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in part)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + .05) / (y + .05)


class Put(unittest.TestCase):
    def setUp(self):
        was = theme.palette()
        self.addCleanup(lambda: setattr(theme._Current, "palette", was))


class TheNightTest(Put):
    def test_it_is_the_coloured_look_on_black(self):
        theme.set_mode("night")
        self.assertTrue(theme.is_night() and theme.is_dark() and theme.is_colour())
        self.assertEqual("#000000", theme.palette().paper)
        for mode in ("colour", "light", "dark"):
            theme.set_mode(mode)
            self.assertFalse(theme.is_night(), mode)

    def test_every_word_can_be_read_on_it(self):
        c = theme.NIGHT
        for name, least in (("ink", 12), ("soft", 7), ("highlight", 6), ("green", 6), ("lapis", 6)):
            for ground in (c.paper, c.panel):
                self.assertGreater(contrast(getattr(c, name), ground), least, (name, ground))

    def test_an_older_mat_keeps_the_nearest_look_and_nobody_is_moved_to_auto(self):
        self.assertEqual("colour", carried_over("light"))
        self.assertEqual("night", carried_over("dark"))
        for mode in theme.MODES:
            self.assertEqual(mode, carried_over(mode))
        with tempfile.TemporaryDirectory() as folder:
            for old, new in (("light", "colour"), ("dark", "night"), ("colour", "colour"),
                             ("night", "night"), ("auto", "auto")):
                path = Path(folder) / f"{old}.json"
                path.write_text(json.dumps({"theme": old}), encoding="utf-8")
                self.assertEqual(new, Settings.load(path).theme, old)

    def test_the_sun_is_down_at_night_and_where_it_is_otherwise(self):
        theme.set_mode("night")
        self.assertFalse(theme.evening(True, .5)[0])
        self.assertEqual((False, .8), theme.evening(False, .8))
        theme.set_mode("colour")
        self.assertEqual((True, .5), theme.evening(True, .5))


class TheNightPicturesTest(Put):
    """Pictures that are pale cards by day have a dark copy, and the big menus a coloured one."""

    NAMES = ASSETS / "content" / "topics" / "names"

    def test_every_pale_card_has_its_night_copy_of_the_same_size(self):
        from PIL import Image
        cards = ([self.NAMES / "99-names.png", self.NAMES / "title.png"]
                 + [self.NAMES / "cards" / f"{n:02d}.png" for n in range(1, 100)]
                 + [ASSETS / "content" / "topics" / "kalima" / "pages" / f"{n}.png" for n in range(1, 7)])
        for path in cards:
            theme.set_mode("night")
            night = theme.picture_now(path)
            self.assertTrue(night.name.endswith("-night.png"), path.name)
            with Image.open(path) as a, Image.open(night) as b:
                self.assertEqual(a.size, b.size, path.name)
                self.assertLess(b.convert("L").resize((1, 1), Image.BOX).getpixel((0, 0)), 70, path.name)
            theme.set_mode("colour")
            self.assertEqual(path, theme.picture_now(path))

    def test_the_lettering_of_every_name_is_the_same_lettering(self):
        """The name on the dark card is the name on the pale one, mark for mark."""
        from PIL import Image, ImageChops
        for n in range(1, 100):
            with Image.open(self.NAMES / "cards" / f"{n:02d}.png") as a, \
                    Image.open(self.NAMES / "cards" / f"{n:02d}-night.png") as b:
                box = (80, 260, 1120, 1080)
                day = a.convert("L").crop(box).point(lambda v: 255 if v < 160 else 0)
                night = b.convert("L").crop(box).point(lambda v: 255 if v > 120 else 0)
            other = ImageChops.difference(day, night).histogram()[255]
            self.assertGreater(day.histogram()[255], 20000, n)
            self.assertLess(other / day.histogram()[255], .02, f"name {n}")

    def test_a_picture_without_a_copy_is_shown_as_it_is(self):
        theme.set_mode("night")
        self.assertEqual(ASSETS / "none.png", theme.picture_now(ASSETS / "none.png"))
        self.assertIsNone(theme.picture_now(None))

    def test_the_title_of_the_call_has_one_for_every_prayer(self):
        from salaah.call import title_picture
        theme.set_mode("night")
        for prayer in ("fajr", "dhuhr", "asr", "maghrib", "isha"):
            path = title_picture(ASSETS, prayer)
            self.assertTrue(path.is_file() and path.stem.endswith("-night"), path)

    def test_every_tile_of_the_big_menus_is_in_colour_on_black(self):
        import colorsys
        from PIL import Image
        for folder in ("children", "knowledge-menu"):
            boxes = json.loads((ASSETS / folder / "menu.json").read_text(encoding="utf-8"))["tiles"]
            for size in ("", "-1848x1008"):
                with Image.open(ASSETS / folder / f"menu-transparent{size}-black.webp") as film:
                    self.assertEqual(36, film.n_frames)
                    k = film.width / 1980
                    first = film.convert("RGBA")
                for name, box in boxes.items():
                    if name.startswith("spare"):
                        continue            # an empty box, waiting for a page
                    tile = first.crop([round(v * k) for v in box]).resize((60, 60), Image.BOX)
                    data = tile.tobytes()
                    strong = 0
                    for i in range(0, len(data), 4):
                        r, g, b, a = data[i:i + 4]
                        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                        strong += a > 128 and s > .4 and v > .3
                    self.assertGreater(strong, 200, (folder, size, name))


class TheRoomsAndGamesKnowNightTest(unittest.TestCase):
    """Every table of colours that has a coloured look has a night one, with nothing missing."""

    def tables(self):
        for path in sorted((ROOT / "salaah").rglob("*.py")):
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if not (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)):
                    continue
                v = node.value
                keys = ({k.value for k in v.keys if isinstance(k, ast.Constant)} if isinstance(v, ast.Dict)
                        else {k.arg for k in v.keywords} if isinstance(v, ast.Call) else set())
                if {"colour", "light", "dark"} <= keys and path.name != "theme.py":
                    name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
                    yield name, node.targets[0].id, getattr(importlib.import_module(name), node.targets[0].id)

    def test_each_has_the_same_colours_named(self):
        seen = 0
        for module, name, table in self.tables():
            with self.subTest(f"{module}.{name}"):
                self.assertIn("night", table)
                if isinstance(table["colour"], dict):
                    self.assertLessEqual(set(table["colour"]), set(table["night"]))
                seen += 1
        self.assertGreater(seen, 20)

    def test_the_words_of_each_can_be_read(self):
        pairs = (("ink", "bg"), ("ink", "paper"), ("ink", "box"), ("ink", "back"), ("soft", "bg"),
                 ("soft", "box"), ("soft", "back"), ("barink", "bar"), ("buttonink", "button"),
                 ("onink", "on"), ("accent", "bg"), ("ink", "dua"), ("on", "board"), ("said", "back"),
                 ("pickon", "pick"))
        for module, name, table in self.tables():
            c = table["night"]
            if not isinstance(c, dict):
                continue
            for a, b in pairs:
                if a in c and b in c and not (a == "on" and "onink" in c):
                    with self.subTest(f"{module}.{name}", words=a, on=b):
                        self.assertGreater(contrast(c[a], c[b]), 4.5, (c[a], c[b]))

    def test_the_names_on_the_pale_rooms_of_a_plan_stay_dark(self):
        for name in ("mosque_explorer", "umrah_explorer", "hajj_explorer", "pillars_five"):
            c = importlib.import_module(f"salaah.{name}.side").THEMES["night"]
            rooms = [v for k, v in c.items() if k in ("hall", "yard", "masa", "mataf", "mina", "arafah", "library", "entrance")]
            self.assertTrue(rooms, name)
            for ground in rooms:
                self.assertGreater(contrast(c["plan"], ground), 4.5, (name, ground))

    def test_no_line_of_code_leaves_the_night_out(self):
        """A look asked for by name (`== 'colour'`) has to be asked for as the night too."""
        import re
        for path in sorted((ROOT / "salaah").rglob("*.py")):
            if path.parent.name == "salaah" and path.name not in ("star_rally.py", "star_rally_side.py",
                                                                  "light_letters.py", "challenge_ui.py"):
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(re.search(r"""[!=]= ['"]colour['"]""", line), f"{path.name}:{n}")
                if re.match(r"[A-Z]+ = ", line):
                    continue                # a table: its night is on a line of its own, above
                for small in re.findall(r"""\{['"]colour['"]: [^{}]*['"]light['"][^{}]*\}(?!\.get)|dict\(colour=\([^()]*\), light[^)]*\)""", line):
                    self.assertIn("night", small, f"{path.name}:{n}")


try:
    import test_ui as T
except Exception as why:                                                             # noqa: BLE001
    T, WHY = None, repr(why)
else:
    WHY = ""


@unittest.skipIf(T is None, f"the app's own test window is not to be had: {WHY}")
class AutoOnTheMatTest(Put):
    """Auto turns the screen by itself, but never under anybody."""

    TIMES = {"fajr": time(6, 0), "sunrise": time(8, 0), "dhuhr": time(12, 10), "asr": time(14, 0),
             "maghrib": time(16, 0), "isha": time(18, 0)}

    def window(self, mode="auto", hour=15):
        w = T.MainWindow(T.load(ASSETS), T.available_packs(ASSETS),
                         Settings(theme=mode, recitation=False, place="Bury"), scale=1.0,
                         save_settings=False, aspect=None, side=True)
        self.addCleanup(lambda: (T.shut(w), theme.set_mode("light")))
        w.prayer_times = lambda now=None: self.TIMES
        self.hour = hour
        w.look_now = lambda: theme.showing(w.settings.theme, datetime(2026, 12, 26, self.hour), self.TIMES)
        w.resize(1920, 1080)
        w.show()
        w.side.resize(600, 1024)
        w.side.show()
        w.go_home()
        w.tick()
        T.settle()
        return w

    def test_it_turns_at_maghrib_and_back_at_sunrise_from_the_front_door(self):
        w = self.window()
        self.assertFalse(theme.is_night())
        self.hour = 16
        w.tick()
        self.assertTrue(theme.is_night())
        w.go_to_prayers()
        self.hour = 8
        w.tick()
        self.assertFalse(theme.is_night(), "the five arches are a place to change too")
        self.assertEqual("auto", w.settings.theme, "the setting is left as it was chosen")

    def test_a_prayer_a_book_a_game_and_a_menu_are_never_changed_under_anybody(self):
        w = self.window()
        for name, go in (("prayer", lambda: w.start("asr", w.school.prayers["asr"][-1])),
                         ("Qur'an", lambda: w.open_surah(36)),
                         ("game", lambda: w.open_a_game("starrally")),
                         ("topic", lambda: w.open_topic("wudu")),
                         ("settings", w.open_settings)):
            with self.subTest(name):
                self.hour = 15
                w.go_home() if not w.playing else None
                w.tick()
                self.assertFalse(theme.is_night())
                go()
                T.settle()
                self.hour = 17
                for _ in range(3):
                    w.tick()
                self.assertFalse(theme.is_night(), "it changed under somebody")
                if w.playing:
                    w.stop()
                w.go_home()
                T.settle()
                self.assertTrue(theme.is_night(), "it did not change once they were back")

    def test_a_3d_game_over_the_front_door_is_not_changed_either(self):
        from types import SimpleNamespace
        w = self.window()
        w.walks = {"explorer": SimpleNamespace(is_open=True, close=lambda: None)}
        self.hour = 17
        w.tick()
        self.assertFalse(theme.is_night())
        w.walks = {}
        w.tick()
        self.assertTrue(theme.is_night())

    def test_the_call_at_maghrib_brings_the_night(self):
        w = self.window()
        w.open_topic("wudu")
        self.hour = 16
        w.call_to_prayer("maghrib")
        self.assertTrue(theme.is_night())
        w.let_go_of_the_box()

    def test_a_look_that_is_chosen_changes_at_once_and_stays(self):
        w = self.window("colour", hour=22)
        self.assertFalse(theme.is_night())
        w.open_settings()
        w.set_theme("night")
        self.assertTrue(theme.is_night())
        w.set_theme("auto")
        self.assertTrue(theme.is_night(), "it is after Maghrib")
        w.set_theme("colour")
        w.go_home()
        w.tick()
        self.assertFalse(theme.is_night(), "colour was asked for")

    def test_both_of_the_older_games_are_there_and_open_at_night(self):
        w = self.window("night")
        self.assertLessEqual({"lightletters", "starrally"}, set(w.game_builders))
        for game in ("lightletters", "starrally"):
            with self.subTest(game):
                w.open_a_game(game)
                T.settle()
                shot = w.games[game].grab().toImage()
                self.assertLess(shot.pixelColor(4, shot.height() // 2).lightness(), 110)
                w.go_home()

    def test_the_brightness_is_not_touched(self):
        w = self.window()
        before = w.settings.brightness
        self.hour = 20
        w.tick()
        self.assertEqual(before, w.settings.brightness)

    def test_the_kalima_pages_change_with_it(self):
        from salaah.passages import FRAME_INK, KalimaFrame
        w = self.window("colour")
        w.open_passage("kalima", 0)
        frame = w.findChildren(KalimaFrame)[0]
        self.assertEqual(FRAME_INK, frame.arabic.ink_color)
        w.set_theme("night")
        self.assertEqual("#F1E2C6", frame.arabic.ink_color)
        T.settle()
        shot = frame.grab().toImage()
        self.assertLess(shot.pixelColor(shot.width() // 2, shot.height() - 60).lightness(), 60)

    def test_every_page_opens_at_night_and_is_dark_at_its_edges(self):
        w = self.window("night", hour=12)
        pages = [("front door", w.go_home), ("settings", w.open_settings), ("about", w.open_about),
                 ("words", w.open_sources), ("place", w.open_place), ("knowledge", w.open_the_knowledge_menu),
                 ("children", w.open_the_children_menu), ("prophets", w.open_the_prophets_menu),
                 ("names", lambda: w.open_topic("names")), ("kalima", lambda: w.open_section("kalima")),
                 ("one kalima", lambda: w.open_passage("kalima", 2)), ("surahs", w.open_corner_list),
                 ("a surah", lambda: w.open_surah(1)), ("radio", lambda: w.open_corner("radio"))]
        for name, go in pages:
            with self.subTest(name):
                go()
                T.settle()
                shot = w.grab().toImage()
                edge = [shot.pixelColor(x, y).lightness() for x in (3, shot.width() - 4)
                        for y in range(shot.height() // 3, shot.height(), 97)]
                self.assertLess(sorted(edge)[len(edge) // 2], 60)


if __name__ == "__main__":
    unittest.main()
