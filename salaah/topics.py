"""The nine Knowledge topics: wu'du (2.95), the pillars and the six articles of faith (2.96: each
a picture to touch, then a filmed page per pillar or article), Ramadan and fasting, the
Prophet's life, the 99 names, Umrah, Hajj and Friday (2.94).

Each is a file under assets/content/topics/ and one screen reads all of them, because they are
the same shape: a list of pages, one idea to a page, read with the arrows. The names are the one
exception to "one to a page" -- ninety-nine of those at one a page would be a hundred presses --
so a file can say `per_page` and the screen then lays that many out in two columns.

THE TEXT WAS WRITTEN FOR THIS APP and has not been read by a scholar. Every file says which school
it follows (`school`, Hanafi for now, kept in the data so a second school can be added without
reshaping anything) and the Hanafi particulars -- the intention until midday, the kaffarah, the
list of names -- are the ones to have checked. The nine translations are Claude's own.

THE ARABIC PACK GETS NO NEW STRINGS, by the standing rule, so a mat set to Arabic shows the
English text (the file has no "ar" in it) with the Arabic scripture and names as they are. Titles
and notes live in the files for the same reason: nothing here touches pack.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import audio, parchment, saver
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .theme import mode as the_look, palette, picture_now
from .story import Story
from .story_names import NamesStory
from .try_it import OFFERS, TryIt
from .render import (ArrowButton, Banner, Fonts, TextBox, arrows_to_the_edge,
                     back_to_the_edge, balance, both_edges, joined, lay_out_words, pads)

#: How long each of the 99 names stays on the small screen on its own (3.00): "2 secs apart", then "from 2 to 5 seconds" (3.01).
TOUR_MS = 5000

TOPICS = ("wudu", "pillars", "iman", "fasting", "seerah", "names", "umrah", "hajj", "friday", "isa", "nuh", "musa", "adam",
          "yusuf", "ibrahim", "ayub", "dawud", "yunus",
          "angels", "eidfitr", "eidadha")
#: The Prophets menu (3.06), in the order of its tiles: the prophets in the order of their stories, and (3.12)
#: Muhammad last, after Isa. `seerah` is the life of the Prophet Muhammad. Every one is a topic above; none is a tile of the
#: Knowledge menu any more -- that has one tile, Prophets, which opens them.
PROPHETS = ("adam", "nuh", "ibrahim", "yusuf", "ayub", "musa", "dawud", "yunus", "isa", "seerah")
#: The Knowledge menu's order, which is the order < and > walk (2.87). Wu'du and the six kalima
#: are not topic screens but they are in the menu, and a < that stops at the pillars when the
#: menu has two tiles before them is a < that skips them.
# Wu'du is a topic since 2.95 but still comes first, with the six kalima second.
ORDER = ("wudu", "kalima", "pillars", "iman", "fasting", "prophets", "names", "umrah", "hajj", "friday", "angels", "eidfitr", "eidadha")
NAMES = 99
ACROSS = 5
RTL = ("ur",)
ARABIC_FLOOR = 34
ARABIC_CAP = 120
ARABIC_SIDE_FLOOR = 28
#: The Arabic on the 7in is given the room it needs to be read at this size, up to a limit
#: (45% of the panel, in fit()).
ARABIC_SIDE_READ = 46
BODY_BASE_PX = 30
BODY_TOP_PX = 62
BODY_SHARE = 0.5
#: How the width is shared when a page has a film: the film a little the larger.
FILM_SHARE = 11
WORDS_SHARE = 9


def load(assets: Path, topic: str) -> dict | None:
    """The file for a topic, or None if it is missing or is not the shape this expects."""
    path = assets / "content" / "topics" / f"{topic}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list) or not data["items"]:
        return None
    return data


def pages_of(data: dict) -> list[list[dict]]:
    """The items grouped into pages: one to a page, or `per_page` of them, with any item marked
    "wide" (an introduction) always on a page of its own."""
    per = max(1, int(data.get("per_page", 1)))
    pages: list[list[dict]] = []
    run: list[dict] = []
    for item in data["items"]:
        if item.get("wide") or per == 1:
            if run:
                pages.append(run)
                run = []
            pages.append([item])
            continue
        run.append(item)
        if len(run) == per:
            pages.append(run)
            run = []
    if run:
        pages.append(run)
    return pages


def said(table: dict, lang: str) -> str:
    """The text for a language, English where this file has none (as it has none for "ar")."""
    return table.get(lang) or table.get("en", "")


def topic_title(assets: Path, name: str, lang: str) -> str:
    """What a topic is called, from its own file; "" if it is not on the mat."""
    try:
        return said(json.loads((assets / "content" / "topics" / f"{name}.json").read_text(encoding="utf-8"))["title"], lang)
    except (OSError, ValueError, KeyError, AttributeError):
        return ""


def banner_title(assets: Path, name: str, lang: str, fallback: str = "") -> str:
    """The title for a Knowledge page that has no file of its own (Wu'du), from
    assets/content/topics/banner-titles.json: English for a language with none -- the Arabic
    pack gets no new strings, so a mat in Arabic reads English here as it does on the topics --
    and [fallback] if the file is missing."""
    try:
        table = json.loads((assets / "content" / "topics" / "banner-titles.json")
                           .read_text(encoding="utf-8")).get(name, {})
    except (OSError, ValueError):
        table = {}
    return said(table, lang) or fallback


def scripture(assets: Path, ref: list) -> tuple[str, str]:
    """The Arabic and how it is said, for [surah, first verse, last verse], read out of the
    app's own Qur'an text so it is never a second copy that could differ."""
    try:
        surah, first, last = ref
        rows = json.loads((assets / "content" / "quran" / "ar" / f"{surah}.json")
                          .read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return "", ""
    chosen = [r for r in rows if first <= r.get("n", 0) <= last]
    return " ".join(r["text"] for r in chosen), " ".join(r.get("said", "") for r in chosen)


def tiles_index(assets: Path, theme: str, lang: str) -> dict | None:
    """Where the ninety-nine tiles stand in the long picture for this theme and language
    (2.87), read off assets/content/topics/names/tiles.json: the picture's size, the five columns
    (x, width), the twenty rows (y, height) and whether the grid runs right to left. English where
    the language has no entry."""
    try:
        index = json.loads((assets / "content" / "topics" / "names" / "tiles.json")
                           .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return index.get(f"{theme}/{lang}") or index.get(f"{theme}/en") or index.get("all")


def name_at(grid: dict | None, x: float, y: float, pad: int = 8) -> int | None:
    """Which of the ninety-nine names the point (x, y) of the long picture falls in, or None.

    In the PICTURE's own pixels, not the screen's: the screen scales the picture to its width,
    so the caller turns a touch into picture pixels first and this is the same question on every
    screen. [pad] makes each tile a little larger than its border, into the gap between tiles
    (which is 20 px), so a finger that lands on the edge still counts; it is under half the gap,
    so no touch can belong to two names.
    """
    if not grid:
        return None
    row = next((i for i, (top, high) in enumerate(grid["rows"])
                if top - pad <= y <= top + high + pad), None)
    col = next((i for i, (left, wide) in enumerate(grid["cols"])
                if left - pad <= x <= left + wide + pad), None)
    if row is None or col is None:
        return None
    n = row * ACROSS + (ACROSS - 1 - col if grid.get("rtl") else col) + 1
    return n if 1 <= n <= NAMES else None


class TapLabel(QtWidgets.QLabel):
    """A label that says where it was tapped. A press that moves further than [slop] before it
    lets go is a drag and not a tap."""

    tapped = Signal(object)

    def __init__(self, slop: int = 16):
        super().__init__()
        self.slop = slop
        self.down = None

    def mousePressEvent(self, ev):
        self.down = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        here = ev.position().toPoint()
        if self.down is not None and (here - self.down).manhattanLength() <= self.slop:
            self.tapped.emit(here)
        self.down = None
        super().mouseReleaseEvent(ev)


class ScrollingPicture(QtWidgets.QScrollArea):
    """One tall picture, scrolled with the app's own scrollbar (2.85: the 99 names).

    The picture is 1920 wide and about 5000 tall, drawn for the theme and the language, and it is
    scaled to the width of the screen with its height following. Its look is the app's own
    scrollbar style (see QScrollArea#listScroll in ui.py), so it is the one scrollbar used
    everywhere. Nothing else on the page: the text is in the picture.

    2.87 made it take itself down the page; 3.00 TOOK THAT AWAY -- Harry, 15 December 2026: "in 99
    names, take auto scroll down but instead have an auto button presser that shows the first name
    on small screen, then second, and so on, 2 secs apart" -- which is TopicScreen's tour of the
    names, below. The picture only moves when a finger moves it, or to bring the marked name into
    view. Each tile is a button: `tapped` carries the number of the name that was touched.
    """

    tapped = Signal(int)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("listScroll")
        self.setWidgetResizable(False)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.label = TapLabel(window.px(16))
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.label.tapped.connect(self.touched)
        self.setWidget(self.label)
        self.source = QtGui.QPixmap()
        self.path = ""
        self.grid: dict | None = None
        self.lit = 0            # the name whose card is up on the small screen (2.97), or 0

    def show_picture(self, path: Path, grid: dict | None = None) -> bool:
        pixmap = QtGui.QPixmap(str(path))
        self.path = str(path)
        self.source = pixmap
        self.lit = 0
        self.grid = grid
        self.verticalScrollBar().setValue(0)
        self.rescale()
        return not pixmap.isNull()

    def touched(self, where) -> None:
        """A tap on the picture, in the label's pixels: turn it into the picture's and ask which
        tile that is."""
        if self.source.isNull() or self.label.width() <= 0:
            return
        scale = self.source.width() / self.label.width()
        n = name_at(self.grid, where.x() * scale, where.y() * scale)
        if n is not None:
            self.tapped.emit(n)

    def tile_box(self, n: int) -> tuple[float, float, float, float] | None:
        """Name [n]'s tile in the picture's own pixels: (x, y, width, height)."""
        grid = self.grid
        if not grid or not 1 <= n <= NAMES:
            return None
        row, col = divmod(n - 1, ACROSS)
        if grid.get("rtl"):
            col = ACROSS - 1 - col
        (x, wide), (y, high) = grid["cols"][col], grid["rows"][row]
        return x, y, wide, high

    def light(self, n: int) -> None:
        """Mark name [n] on the picture (0 for none) and bring it into view if it is out of it."""
        self.lit = n
        self.rescale()
        box = self.tile_box(n) if n else None
        if box is not None and self.label.width() > 0 and not self.source.isNull():
            scale = self.label.width() / self.source.width()
            top, bottom = box[1] * scale, (box[1] + box[3]) * scale
            bar = self.verticalScrollBar()
            if top < bar.value() or bottom > bar.value() + self.viewport().height():
                bar.setValue(round(top - (self.viewport().height() - (bottom - top)) / 2))

    def rescale(self) -> None:
        if self.source.isNull():
            self.label.clear()
            return
        width = max(1, self.viewport().width())
        scaled = self.source.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        box = self.tile_box(self.lit) if self.lit else None
        if box is not None:
            scale = scaled.width() / self.source.width()
            p = QtGui.QPainter(scaled)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            pen = QtGui.QPen(QtGui.QColor("#E0A526"), max(3.0, 9 * scale))
            p.setPen(pen)
            p.drawRoundedRect(QtCore.QRectF(box[0] * scale, box[1] * scale, box[2] * scale, box[3] * scale),
                              18 * scale, 18 * scale)
            p.end()
        self.label.setPixmap(scaled)
        self.label.resize(scaled.size())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.rescale()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.rescale()


class NameCard(QtWidgets.QWidget):
    """One of the 99 names at full size, drawn for the 7in screen (2.97).

    The card is the artwork's: the number, the Arabic and the transliteration, with the lower
    part left plain on purpose. The meaning of the name goes there, written here in the
    language of the app and the app's own font, so the 99 cards are the same in every language.
    Drawn aspect-fit in the middle of whatever room it has, on the card's own background
    colour, so the big screen of a mat with no small one can carry the same widget.
    """

    CARD = (1200, 2048)             # the card's own pixels
    BAND = (1400, 1880)             # where the plain parchment is, from top to bottom
    SIDE = 100                      # clear space either side of the meaning
    INK = "#21443D"                 # the ink of the Arabic on the cards
    NIGHT_INK = "#F1E2C6"           # and on the dark cards of the night
    BIGGEST, SMALLEST = 120, 44     # the meaning's size, in card pixels

    def __init__(self, window, parent=None):
        # A PARENT, always: a widget with none is a top-level window that nothing deletes, and the
        # suite counts those (the globe's test) -- two of these were left behind by every window.
        super().__init__(parent)
        self.win = window
        self.source = QtGui.QPixmap()
        self.path = ""
        self.meaning = ""
        self.rtl = False
        self.size_used = 0
        self.setMinimumSize(1, 1)

    def show_card(self, path: Path, meaning: str, rtl: bool = False) -> bool:
        self.path, self.meaning, self.rtl = str(path), meaning, rtl
        self.source = QtGui.QPixmap(str(path))
        self.update()
        return not self.source.isNull()

    def background(self) -> str:
        if self.source.isNull():
            return "#000000"
        return QtGui.QColor(self.source.toImage().pixel(2, 2)).name()

    def placement(self) -> tuple[float, float, float]:
        """The left, the top and the scale from the card's pixels to this widget's."""
        wide, high = self.CARD
        scale = min(self.width() / wide, self.height() / high)
        return (self.width() - wide * scale) / 2, (self.height() - high * scale) / 2, scale

    def lettering(self, meaning: str) -> QtGui.QFont:
        """The face of the meaning: for Urdu, one that can join its letters (3.62)."""
        font = QtGui.QFont(self.font())
        if Fonts.for_panel(meaning) == Fonts.arabic("noto"):
            font.setFamilies([Fonts.arabic("noto")])
        font.setWeight(QtGui.QFont.Weight.Medium)
        return font

    def meaning_rect(self) -> QtCore.QRect:
        wide, _ = self.CARD
        return QtCore.QRect(self.SIDE, self.BAND[0] + 40, wide - 2 * self.SIDE, self.BAND[1] - self.BAND[0] - 80)

    def fit(self, font: QtGui.QFont) -> int:
        """The largest size, in card pixels, at which the meaning fits the plain band."""
        room = self.meaning_rect()
        flags = int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap)
        size = self.BIGGEST
        while size > self.SMALLEST:
            font.setPixelSize(size)
            box = QtGui.QFontMetrics(font).boundingRect(QtCore.QRect(0, 0, room.width(), 10 ** 5), flags,
                                                        self.meaning)
            if box.height() <= room.height():
                break
            size -= 4
        return size

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(self.background()))   # the card's own ground, even on parchment
        if self.source.isNull():
            return
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        left, top, scale = self.placement()
        p.translate(left, top)
        p.scale(scale, scale)
        wide, high = self.CARD
        p.drawPixmap(QtCore.QRect(0, 0, wide, high), self.source)
        if self.meaning:
            font = self.lettering(self.meaning)
            self.size_used = self.fit(font)
            font.setPixelSize(self.size_used)
            p.setFont(font)
            p.setPen(QtGui.QColor(self.NIGHT_INK if self.path.endswith("-night.png") else self.INK))
            p.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.rtl else Qt.LayoutDirection.LeftToRight)
            p.drawText(self.meaning_rect(), int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
                       self.meaning)


class FittedPicture(QtWidgets.QLabel):
    """One picture drawn whole and as large as the page allows, never scrolled (2.86: the six
    articles). The page behind it takes the picture's own background colour, so a screen of a
    different shape than the picture's 16:9 shows no border of another colour."""

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(1, 1)
        self.source = QtGui.QPixmap()
        self.path = ""

    def show_picture(self, path: Path) -> bool:
        self.path = str(path)
        self.source = QtGui.QPixmap(str(path))
        self.rescale()
        return not self.source.isNull()

    def background(self) -> str:
        if self.source.isNull():
            return "#000000"
        return QtGui.QColor(self.source.toImage().pixel(2, 2)).name()

    def rescale(self) -> None:
        if self.source.isNull():
            self.clear()
            return
        self.setStyleSheet(f"background:{self.background()};")
        self.setPixmap(self.source.scaled(max(1, self.width()), max(1, self.height()),
                                          Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.rescale()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.rescale()


KALIMA_TOPIC = "kalima"


class KalimaPicture(QtWidgets.QWidget):
    """The six kalima as a picture to touch, in place of the mosque's six arches (2.87) -- and
    since 2.99 an animated one: each parchment glows in turn, its name is written over it in the
    mat's language, and a touch opens that kalima's page. Harry, 15 December 2026: "i want to
    replace the 6 kalima version with this one instead. i have a main menu image & 5 [six]
    individual pages."

    It is the picture menu the pillars, the articles of faith and Wu'du have (TapFilm, menu_film,
    menu_taps), whose files sit in assets/content/topics/kalima: films/01.gif, and 01-rtl.gif
    mirrored for Arabic and Urdu; menu/taps.json and menu/labels/. Back, the title and < > are
    the bar the other Knowledge pages wear. `chose` carries the kalima's number, from 1, and the
    window opens the page it has always opened for it.
    """

    chose = Signal(int)
    back = Signal()

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("kalimaPicture")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.banner = Banner(window, window.t("corner.kalima"))
        self.banner.back.connect(self.back.emit)
        # A picture of six things to touch has no slides of its own: no < and > (3.00).
        self.banner.without_arrows()
        lay.addWidget(self.banner)
        self.film = TapFilm()
        self.film.tapped.connect(self.chose.emit)
        lay.addWidget(self.film, 1)
        self.key = None             # Story mode, for the six of them: put there by give_it_a_key
        self.beside = None          # what the 7" says meanwhile
        self.show_it()

    def give_it_a_key(self, story) -> None:
        """Story mode under the picture, and the 7" beside it: kalima_story.py. Where there is a 7"."""
        from .kalima_story import Key, MenuWords
        self.beside = MenuWords(self.win)
        self.key = Key(story, self)
        self.look()

    def look(self) -> None:
        """The key and the 7", for the language as it is now."""
        if self.key is None:
            return
        from .kalima_story import about
        story = self.key.story
        story.names = story.words()
        there = bool(story.names) and story.ready and getattr(self.win, "side", None) is not None
        self.key.setVisible(there)
        if there:
            self.key.says(story.names[0], "play")
            self.key.place()
            self.key.raise_()
            QtCore.QTimer.singleShot(0, self.key.place)
        if self.isVisible():
            lang = self.lang()
            self.beside.lend(self.win.t("corner.kalima"), "", about(self.win.assets, lang), "", lang in (*RTL, "ar"))

    def hideEvent(self, ev):
        if self.beside is not None:
            self.beside.give_back()
        super().hideEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.key is not None:
            QtCore.QTimer.singleShot(0, self.key.place)

    def lang(self) -> str:
        return self.win.settings.lang or "en"

    @property
    def ready(self) -> bool:
        taps = menu_taps(self.win.assets, KALIMA_TOPIC, self.lang())[0]
        return len(taps) == 6 and menu_film(self.win.assets, KALIMA_TOPIC, "en") is not None

    def show_it(self) -> None:
        """The film and the names for the mat's language, as of now."""
        from .theme import palette
        lang = self.lang()
        path = menu_film(self.win.assets, KALIMA_TOPIC, lang)
        taps, labels, canvas = menu_taps(self.win.assets, KALIMA_TOPIC, lang)
        self.film.set_menu(taps, labels, canvas)
        if path is not None:
            self.film.show_path(path)
        self.setStyleSheet(f"QWidget#kalimaPicture {{ background:{palette().paper}; }}")

    def showEvent(self, ev):
        super().showEvent(ev)
        self.show_it()
        self.look()


def picture_for(assets: Path, data: dict, theme: str, lang: str) -> Path | None:
    """The picture for a "layout": "scroll" topic: assets/content/topics/<images>/<theme>/
    <name>[.<lang>].png, English (no suffix) where there is none for the language."""
    folder = assets / "content" / "topics" / data.get("images", data.get("topic", ""))
    name = data.get("picture", "picture")
    for stem in (f"{name}.{lang}.png", f"{name}.png"):
        path = folder / theme / stem
        if path.is_file():
            return path
    # one picture for every theme and language (2.97: the 99 names)
    path = folder / f"{name}.png"
    return picture_now(path) if path.is_file() else None


_WEBP: bool | None = None


def format_name(f) -> bytes:
    """A QByteArray from QMovie.supportedFormats() as lower-case bytes, whichever binding gave it.
    PySide6 (which the mat runs) does not turn one into bytes the way PyQt does -- 3.03 asked
    bytes(f), got something else, decided WebP was missing and hid every Adam and Yusuf picture on a
    mat that could play them. So the bytes are asked for three ways, and any that works is used."""
    out = b""
    for get in (lambda: bytes(f.data()), lambda: bytes(f), lambda: str(f).encode("utf-8", "replace")):
        try:
            out += get().lower() + b" "
        except Exception:
            continue
    return out


def can_play_webp() -> bool:
    """Whether this Qt has the WebP image plugin. On the mat the app runs on Debian's Qt6, which needs
    qt6-image-formats-plugins (the Qt5 package does nothing for it). Looked up once; said once on
    stderr when it is missing, since the pages whose films are WebP would otherwise just lose their
    pictures without a word."""
    global _WEBP
    if _WEBP is None:
        _WEBP = any(b"webp" in format_name(f) for f in QtGui.QMovie.supportedFormats())
        if not _WEBP:
            print("WebP films cannot play here: install the Qt WebP plugin "
                  "(sudo apt install qt6-image-formats-plugins) and restart", file=sys.stderr)
    return _WEBP


def film_folders(assets: Path, topic: str, figure: str) -> list[Path]:
    """Where a topic's films are looked for, first one first. films/girl holds the pages drawn again
    for "Who is shown" in Settings, under the same names. It need not hold them all: hands and feet
    are anybody's, so a page that is not there is the one everybody has."""
    films = assets / "content" / "topics" / topic / "films"
    return [films / figure, films] if figure and figure != "boy" else [films]


def story_film(assets: Path, topic: str, index: int, figure: str = "boy") -> Path | None:
    """The little film for page [index] (from 0) of a topic, or None.

    assets/content/topics/<topic>/films/NN.webp or NN.gif, numbered from 01, one set for every
    theme and every language since there is no writing in them (2.88). Full-colour WebP is
    preferred (3.03: Adam and Yusuf came as WebP) and a GIF is the fallback, also when this Qt
    cannot read WebP. A page without one keeps its words across the whole screen, so a topic can
    be given its films a few at a time.
    """
    # The plugin check only chooses between the two files. A page with no GIF is tried as WebP
    # whatever the check says (it was wrong on 3.03), and StoryFilm.show_path, which refuses a
    # film whose first frame will not draw, has the last word.
    for folder in film_folders(assets, topic, figure):
        webp = folder / f"{index + 1:02d}.webp"
        gif = folder / f"{index + 1:02d}.gif"
        if webp.is_file() and (can_play_webp() or not gif.is_file()):
            return webp
        if gif.is_file():
            return gif
    return None


class StoryFilm(QtWidgets.QWidget):
    """One looping GIF, drawn as large as its box allows without being stretched.

    A QMovie with the default cache, which keeps nothing: a five-second loop at 880x660 held
    whole is 150MB of frames, and the Pi has better uses for it. It runs only while it is on
    screen, so a mat left open on this page and then put to sleep (which goes home, which hides
    this) is not decoding a picture nobody can see.
    """

    RADIUS = 14

    def __init__(self):
        super().__init__()
        self.setObjectName("storyFilm")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.film: QtGui.QMovie | None = None
        self.path: Path | None = None
        self.drift = None           # story.Drift while a story is told (3.59), else None
        self.wide = None            # story_wide.Wide while the picture has the whole screen, else None

    def put(self, p: QtGui.QPainter, where: QtCore.QRect, frame: QtGui.QPixmap) -> None:
        """The film's picture, moving slowly while Story mode is telling the page."""
        if self.drift is None:
            p.drawPixmap(where, frame)
        else:
            self.drift.draw(p, QtCore.QRectF(where), frame)

    def as_it_is(self) -> QtGui.QPixmap | None:
        """The picture inside its frame exactly as it is on the screen, to melt from."""
        try:
            frame = self.film.currentPixmap() if self.film is not None else QtGui.QPixmap()
        except RuntimeError:
            return None
        if frame.isNull():
            return None
        room = self.contentsRect()
        scale = self.film_box(room, frame.width(), frame.height())[2] if self.framed(frame.width(), frame.height()) \
            else min(room.width() / frame.width(), room.height() / frame.height())
        still = QtGui.QPixmap(max(1, round(frame.width() * scale)), max(1, round(frame.height() * scale)))
        p = QtGui.QPainter(still)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        self.put(p, still.rect(), frame)
        p.end()
        return still

    # The box decides how big the picture is drawn, not the picture: see wudu.py's films.
    def sizeHint(self):
        return QtCore.QSize(10, 10)

    def minimumSizeHint(self):
        return QtCore.QSize(10, 10)

    def show_path(self, path: Path) -> bool:
        """Load [path] unless it is already the one playing. False when it will not play."""
        if self.film is not None and self.path == path:
            self.start()
            return True
        self.let_go()
        film = QtGui.QMovie(str(path))
        # isValid() is True for a file that merely starts like a GIF, so the first frame has to
        # come out as a picture before this believes it: a film that cannot be drawn is a blank
        # box beside the words, and the words are better off with the whole width.
        if not film.isValid() or not film.jumpToFrame(0) or film.currentPixmap().isNull():
            film.deleteLater()
            return False
        film.setParent(self)
        # A bound method, not a lambda, so nothing holds the widget through the connection.
        film.frameChanged.connect(self.next_frame)
        self.film, self.path = film, path
        self.start()
        return True

    def let_go(self) -> None:
        film, self.film, self.path = self.film, None, None
        if film is not None:
            self.safely(film.stop)
            film.deleteLater()

    @staticmethod
    def safely(do) -> None:
        """Start or stop a film that Qt may already have taken down on the way out."""
        try:
            do()
        except RuntimeError:
            pass

    def running(self) -> bool:
        try:
            return self.film is not None and self.film.state() == QtGui.QMovie.MovieState.Running
        except RuntimeError:
            return False

    #: A film that teaches a movement goes on in Saver. The rest are decoration, and keep still (saver.py).
    teaches = False

    def start(self) -> None:
        if self.film is not None and self.isVisible():
            if saver.still and not self.teaches:        # on its first frame: a story may have left it elsewhere
                self.safely(self.film.stop)
                self.safely(lambda: self.film.jumpToFrame(0))
            else:
                self.safely(self.film.start)

    def stop(self) -> None:
        if self.film is not None:
            self.safely(self.film.stop)

    def turn_to(self, frame: int) -> None:
        """Held, and turned to [frame]: a film that goes by the voice and not by the clock. Only ever a few frames
        at a time, because each is made from the one before it."""
        if self.film is None or not self.isVisible():
            return
        try:
            if self.film.state() == QtGui.QMovie.MovieState.Running:
                self.film.setPaused(True)
            if self.film.currentFrameNumber() > frame:
                self.film.jumpToFrame(0)
            for _ in range(6):
                if self.film.currentFrameNumber() >= frame or not self.film.jumpToNextFrame():
                    break
        except RuntimeError:
            pass

    def next_frame(self, _n: int = 0) -> None:
        if self.wide is None:       # it looks for new frames by itself, and nothing here can be seen
            self.update()

    @staticmethod
    def framed(wide: int, high: int) -> bool:
        """Whether a film of this size is shown inside the torn frame: the coloured theme, and a
        film 1280x580 -- the wide ones. Anything else (a full-screen film, the 880x660 ones) is
        drawn as it always was."""
        return palette().colour and (wide, high) == parchment.FILM_SIZE

    @staticmethod
    def film_box(room: QtCore.QRect, wide: int, high: int) -> tuple[float, float, float]:
        """Where a framed film goes in [room]: its left, its top and the scale from film pixels.
        The 1320x620 pair is fitted to the room and centred, the film sitting 20px in."""
        fw, fh = parchment.FRAME_SIZE
        scale = min(room.width() / fw, room.height() / fh)
        left = room.left() + (room.width() - fw * scale) / 2 + parchment.FILM_AT[0] * scale
        top = room.top() + (room.height() - fh * scale) / 2 + parchment.FILM_AT[1] * scale
        return left, top, scale

    def showEvent(self, ev):
        super().showEvent(ev)
        self.start()

    def hideEvent(self, ev):
        self.stop()
        super().hideEvent(ev)

    def paintEvent(self, _):
        if self.film is None:
            return
        try:
            frame = self.film.currentPixmap()
        except RuntimeError:
            return
        if frame.isNull() or self.width() < 20 or self.height() < 20:
            return
        room = self.contentsRect()
        if self.framed(frame.width(), frame.height()):
            # THE TORN FRAME (3.09, coloured theme only): the film at (20, 20) inside a
            # 1320x620 area and the frame pre-scaled and laid over it, the pair scaled together
            # and centred. The frame is one cached pixmap, drawn once per repaint and never
            # rescaled; light and dark never come here.
            left, top, scale = self.film_box(room, frame.width(), frame.height())
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            self.put(p, QtCore.QRect(round(left), round(top), round(frame.width() * scale),
                                     round(frame.height() * scale)), frame)
            edge = parchment.frame_for(round(frame.width() * scale))
            if edge is not None:
                p.drawPixmap(round(left - parchment.FILM_AT[0] * scale),
                             round(top - parchment.FILM_AT[1] * scale), edge)
            return
        scale = min(room.width() / frame.width(), room.height() / frame.height())
        size = QtCore.QSize(max(1, int(frame.width() * scale)), max(1, int(frame.height() * scale)))
        where = QtCore.QRect(QtCore.QPoint(0, 0), size)
        where.moveCenter(room.center())
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        clip = QtGui.QPainterPath()
        clip.addRoundedRect(QtCore.QRectF(where), self.RADIUS, self.RADIUS)
        p.setClipPath(clip)
        self.put(p, where, frame)


class TapFilm(StoryFilm):
    """A film with name labels drawn on it and touch targets (2.96: the five pillars and the six
    articles of faith, whose first page is an animated picture you touch).

    [taps] are rectangles in the FILM's own pixels (x, y, width, height); [labels] are
    (pixmap, x, y) in the same pixels. Both are scaled the way the film is drawn, so a screen of
    another shape than the film's changes nothing. `tapped` carries the number, from 1, of the
    tap that was touched. With no taps it is a StoryFilm, which every other page uses.
    """

    tapped = Signal(int)
    PAD = 6

    def __init__(self):
        super().__init__()
        self.taps: list[tuple] = []
        self.labels: list[tuple] = []
        self.canvas = (1280, 580)
        self.down = -1

    def set_menu(self, taps: list[tuple] | None, labels: list[tuple] | None = None,
                 canvas: tuple = (1280, 580)) -> None:
        self.taps, self.labels, self.canvas = list(taps or []), list(labels or []), canvas
        self.down = -1
        self.update()

    def placement(self) -> tuple[float, float, float]:
        """The left, the top and the scale from film pixels to screen pixels."""
        room = self.contentsRect()
        wide, high = self.canvas
        if self.framed(wide, high):
            return self.film_box(room, wide, high)      # inside the torn frame, as it is drawn
        scale = min(room.width() / wide, room.height() / high) if wide and high else 1.0
        left = room.left() + (room.width() - wide * scale) / 2
        top = room.top() + (room.height() - high * scale) / 2
        return left, top, scale

    def tap_at(self, pos) -> int:
        left, top, scale = self.placement()
        if scale <= 0:
            return -1
        x, y = (pos.x() - left) / scale, (pos.y() - top) / scale
        for i, (tx, ty, tw, th) in enumerate(self.taps):
            if tx - self.PAD <= x <= tx + tw + self.PAD and ty - self.PAD <= y <= ty + th + self.PAD:
                return i
        return -1

    def mousePressEvent(self, ev):
        self.down = self.tap_at(ev.position().toPoint())
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        was, self.down = self.down, -1
        if was >= 0 and self.tap_at(ev.position().toPoint()) == was:
            self.tapped.emit(was + 1)
        super().mouseReleaseEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if not self.labels or self.film is None:
            return
        left, top, scale = self.placement()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        for pix, x, y in self.labels:
            target = QtCore.QRectF(left + x * scale, top + y * scale,
                                   pix.width() * scale, pix.height() * scale)
            p.drawPixmap(target, pix, QtCore.QRectF(pix.rect()))


MENU_RTL = ("ar", "ur")


def menu_film(assets: Path, topic: str, lang: str, figure: str = "boy") -> Path | None:
    """The animated picture that is page 1 of a topic with a "menu": films/01.webp or 01.gif,
    and 01-rtl (the same picture mirrored, Shahada on the right) for Arabic and Urdu.

    WebP first since 3.32, when the five pillars came as WebP; the kalima and the articles of
    faith are still GIFs.
    """
    # The right way round comes before the right child: the taps are laid out for the language.
    for stem in ((["01-rtl"] if lang in MENU_RTL else []) + ["01"]):
        for folder in film_folders(assets, topic, figure):
            for suffix in (".webp", ".gif"):
                if (folder / (stem + suffix)).is_file():
                    return folder / (stem + suffix)
    return None


def menu_taps(assets: Path, topic: str, lang: str) -> tuple[list[tuple], list[tuple], tuple]:
    """([tap rectangles], [(label picture, x, y)], canvas) for a topic's picture menu, in the
    order of the topic's pages, from assets/content/topics/<topic>/menu/taps.json and
    labels/<key>.<lang>.png (English where a language has none)."""
    folder = assets / "content" / "topics" / topic / "menu"
    try:
        data = json.loads((folder / "taps.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], [], (1280, 580)
    block = data["rtl" if lang in MENU_RTL else "ltr"]
    taps, labels = [], []
    for key in data["order"]:
        spot = block[key]
        taps.append(tuple(spot["tap"]))
        for stem in (f"{key}.{lang}.png", f"{key}.en.png"):
            path = folder / "labels" / stem
            if path.is_file():
                pix = QtGui.QPixmap(str(path))
                if not pix.isNull():
                    labels.append((pix, spot["label_left"], spot.get("label_top", data.get("label_top", 0))))
                break
    return taps, labels, tuple(data.get("canvas", (1280, 580)))


_names_said: dict[Path, tuple | None] = {}


def names_said(assets: Path) -> tuple[Path, list, list] | None:
    """The recording of the 99 names, where each is in it, and when each has its turn in Story mode; or None.
    assets/content/topics/names/said.json, made by tools/story/build_names.py. A name without a place (null) is not to be said for now."""
    folder = Path(assets) / "content" / "topics" / "names"
    if folder not in _names_said:
        try:
            data = json.loads((folder / "said.json").read_text(encoding="utf-8"))
            file, places, turns = folder / data["audio"], data["names"], data["turns"]
            _names_said[folder] = (file, places, turns) if file.is_file() and len(places) == len(turns) == NAMES else None
        except (OSError, ValueError, KeyError, TypeError):
            _names_said[folder] = None
    return _names_said[folder]


class SideWords(QtWidgets.QWidget):
    """A page's words on the 7" screen, large, while its film has the big one (2.90).

    The film is drawn across the main screen, so the words are laid out here for the small
    upright panel: the heading, the Arabic or scripture when the page has some, the words as
    large as they will go in what is left, and the reference. Mounted on the small screen's
    stack the way a game's panel is (side.show_topic), and given back the same way.
    """

    #: In the units the 7in panel is designed in (px() on the panel's own scale, side_px), where
    #: the games set their titles at 40: the heading a little larger than that, the words
    #: anything from this floor to this ceiling, whichever the page's length lets them have.
    HEAD_PX = 58
    #: The least the words may be at each squeeze step, so they are not the first to give.
    LEAST_PX = (60, 56, 52, 48, 44, 40, 36, 32, 30)
    TOP_PX = 170
    FLOOR_PX = 30
    REF_PX = 40             # the last line: where the words are from
    ref_look = ""           # anything more to say of how that line looks

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("sideWords")
        self.body_px = 0
        px = window.side_px
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(px(24), px(40), px(24), px(40))
        self.column.setSpacing(px(26))
        self.head = QtWidgets.QLabel()
        self.head.setObjectName("topicHead")
        self.head.setStyleSheet(f"font-size:{px(self.HEAD_PX)}px; font-weight:bold;")
        # A smaller floor than the big screen's: a long ayah on a panel 600 wide has to be able
        # to come down to a size that fits it, and be read, rather than be cut off.
        self.arabic = TextBox(Fonts.arabic(window.settings.arabic_font),
                              ARABIC_SIDE_FLOOR, ARABIC_CAP, rtl=True, by_word=True)
        self.arabic.scale = window.side_s or window.s
        self.arabic.setFixedHeight(px(420))
        self.how = QtWidgets.QLabel()
        self.how.setObjectName("passageSaid")
        self.words = QtWidgets.QLabel()
        self.words.setObjectName("kalimaMeaning")
        self.ref = QtWidgets.QLabel()
        self.ref.setObjectName("topicRef")
        self.ref.setStyleSheet(f"font-size:{px(self.REF_PX)}px;")
        for label in (self.head, self.how, self.words, self.ref):
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # The heading is pinned to the top, as a game's title is; what is under it is centred in
        # the room that is left.
        self.column.addWidget(self.head)
        self.column.addStretch(1)
        for w in (self.arabic, self.how, self.words, self.ref):
            self.column.addWidget(w)
        self.column.addStretch(1)

    def show_page(self, head: str, arabic: str, how: str, body: str, ref: str, rtl: bool) -> None:
        direction = Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight
        for label, text in ((self.head, head), (self.how, how), (self.words, body),
                            (self.ref, ref)):
            label.setLayoutDirection(direction)
            label.setText(text)
            label.setVisible(bool(text))
        self.arabic.set_lines([arabic] if arabic else [])
        self.arabic.setVisible(bool(arabic))
        self.fit()

    #: What gives way first when a page is crowded, a long ayah with its transliteration above
    #: all: the Arabic's box and the transliteration's size, in steps, the words keeping their
    #: size for as long as there is a step left to take from the others.
    SQUEEZE = ((1.0, 46, 58, 26), (0.97, 40, 58, 26), (0.94, 36, 58, 26), (0.92, 32, 58, 22),
               (0.9, 28, 52, 18), (0.88, 24, 46, 14), (0.86, 22, 42, 12), (0.85, 20, 40, 10),
               (0.85, 18, 36, 6))

    def height_of(self, label, text: str, size: int, width: int) -> int:
        font = QtGui.QFont(label.font())
        font.setPixelSize(size)
        flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignCenter)
        return QtGui.QFontMetrics(font).boundingRect(QtCore.QRect(0, 0, width, 10 ** 5),
                                                     flags, text).height()

    def apply_sizes(self, size: int, step: tuple) -> None:
        """Set the words, the transliteration and the heading at these sizes, and the gaps."""
        px = self.win.side_px
        _, how_px, head_px, gap = step
        for label, sheet in ((self.words, f"font-size:{size}px;"),
                             (self.how, f"font-size:{px(how_px)}px;"),
                             (self.head, f"font-size:{px(head_px)}px; font-weight:bold;")):
            if label.styleSheet() != sheet:
                label.setStyleSheet(sheet)
                label.ensurePolished()
        if self.column.spacing() != px(gap):
            self.column.setSpacing(px(gap))
        # Re-measured with the panel each time: the reference, and the Arabic's scale, were set
        # when this was built, and the panel may since have been given its real size.
        sheet = f"font-size:{px(self.REF_PX)}px;{self.ref_look}"
        if self.ref.styleSheet() != sheet:
            self.ref.setStyleSheet(sheet)
        self.arabic.scale = self.win.side_s or self.win.s
        edge = self.margin_for(gap)
        sides = self.column.contentsMargins()
        if sides.top() != edge:
            self.column.setContentsMargins(sides.left(), edge, sides.right(), edge)

    def margin_for(self, gap: int) -> int:
        """Room above the heading and below the last line: generous, less on a crowded page."""
        return self.win.side_px(max(16, int(gap * 1.5)))

    def fit(self) -> None:
        """Everything on the page as large as the 7in lets it be, the words most of all.

        The words start at the top size and the other parts at theirs; the words come down a
        step at a time and, at each size, the Arabic and the transliteration are given every
        smaller size they may have before the words are made smaller still. A page with no
        Arabic is the words alone under a heading and takes nearly the whole screen.
        """
        text = self.words.text()
        if not text or self.width() <= 0 or self.height() <= 0:
            return
        px = self.win.side_px
        margins = self.column.contentsMargins()
        width = max(1, self.width() - margins.left() - margins.right())
        room = self.height()
        ref = 0 if self.ref.isHidden() else self.height_of(
            self.ref, self.ref.text(), px(self.REF_PX), width)
        has_arabic, has_how = not self.arabic.isHidden(), not self.how.isHidden()
        has_head = not self.head.isHidden()
        top, floor = px(self.TOP_PX), px(self.FLOOR_PX)
        squeezes = self.SQUEEZE if (has_arabic or has_how) else self.SQUEEZE[:1]
        if has_arabic:
            # What the Arabic needs, so a long ayah is not the thing that gets cut off: the room
            # for it at a readable size, never less than a third of the panel nor more than
            # 45% of it. The other steps take it a little smaller each, but little: the transliteration gives way first.
            lines = list(self.arabic.lines)
            need = lay_out_words(lines, width, self.arabic.family, int(px(ARABIC_SIDE_READ)),
                                 self.arabic.weight, True, self.arabic.gap)[1]
            tall = int(min(room * 0.42, max(room * 0.33, need / 0.88 + px(8))))
            squeezes = tuple((int(tall * f), how, hd, gap) for f, how, hd, gap in squeezes)
        else:
            squeezes = tuple((0, how, hd, gap) for _, how, hd, gap in squeezes)
        chosen = None
        # Stage by stage, the gentlest first: at each, the largest size the words can have that
        # is not below that stage's own least. So the transliteration and the heading are only
        # squeezed when the words would otherwise be small, and the words are only made small
        # when nothing else is left to give.
        for index, step in enumerate(squeezes):
            arabic_h, how_px, head_px, gap = step
            least = floor if index == len(squeezes) - 1 else max(
                floor, px(self.LEAST_PX[min(index, len(self.LEAST_PX) - 1)]))
            size = top
            while size >= least and not chosen:
                self.apply_sizes(size, step)
                # a gap between each part, and one each side of the stretch under the heading
                # and the stretch under the words
                need = (len([w for w in (self.head, self.arabic, self.how, self.ref)
                             if not w.isHidden()]) + 2) * px(gap) + 2 * self.margin_for(gap)
                for label in (self.head, self.how, self.words, self.ref):
                    if not label.isHidden():
                        need += label.heightForWidth(width)
                if has_arabic:
                    need += arabic_h
                if need <= room:
                    chosen = (size, step)
                size -= max(1, px(2))
            if chosen:
                break
        if chosen is None:
            chosen = (floor, squeezes[-1])
        size, (arabic_h, how_px, head_px, gap) = chosen
        self.apply_sizes(size, chosen[1])
        if has_arabic:
            if self.arabic.height() != arabic_h:
                self.arabic.setFixedHeight(arabic_h)
            # The Arabic is set at the largest size that fits its box, chosen here and pinned: the
            # box's own choice has a floor that a long ayah on a narrow panel goes past.
            lines = list(self.arabic.lines)
            letters = px(70)
            while letters > px(18) and lay_out_words(
                    lines, width, self.arabic.family, letters, self.arabic.weight, True,
                    self.arabic.gap)[1] > arabic_h * TextBox.SLACK:
                letters -= 1
            self.arabic.pin(letters)
        self.body_px = size

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()


class TopicScreen(QtWidgets.QWidget):
    """One topic, a page at a time."""

    back = Signal()

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.topic = ""
        self.viewing = 0            # which of the 99 names is up full size, or 0
        self.titled = False         # whether the 99 names' title card is on the small screen (3.00)
        self.tour_next = 0          # the name the tour shows next, from 1; 0 when it is not running
        self.name_until = 0.        # when the name being said will be over
        self.scroll_at = 0          # where the long picture was when a name was opened
        self.covered = False        # whether that name's card is over the picture, not beside it
        self.data: dict | None = None
        self.pages: list[list[dict]] = []
        self.at = 0
        self.offer: TryIt | None = None
        self.body_px = 0
        self.setObjectName("topicScreen")

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(window.px(16), window.px(8), window.px(16), window.px(16))
        outer.setSpacing(window.px(8))
        give_back = both_edges(arrows_to_the_edge(outer, window.pack.rtl, window, 16),
                               back_to_the_edge(outer, window.pack.rtl, window, 16))
        self.give_back = give_back

        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(window.px(12))
        self.back_button = QtWidgets.QPushButton(window.t("corner.back").upper())
        self.back_button.setObjectName("readerBack")
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self.pressed_back)
        bar.addWidget(self.back_button)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("readerTitle")
        # THE TITLE IN THE MIDDLE OF THE BAR (3.00)
        self.left_pad, self.right_pad = pads(bar)
        bar.addSpacerItem(self.left_pad)
        bar.addStretch(1)
        bar.addWidget(self.title, 0, Qt.AlignmentFlag.AlignVCenter)
        bar.addStretch(1)
        bar.addSpacerItem(self.right_pad)
        self.bar = bar
        self.earlier = ArrowButton(False, window.pack.rtl)
        self.later = ArrowButton(True, window.pack.rtl)
        for b, forward in ((self.earlier, False), (self.later, True)):
            b.setObjectName("turnPage")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, f=forward: self.turn(f))
        self.where = QtWidgets.QLabel()
        self.where.setObjectName("readerWhere")
        bar.addWidget(self.earlier)
        bar.addWidget(self.where)
        bar.addWidget(self.later)
        outer.addLayout(bar)

        body = QtWidgets.QVBoxLayout()
        body.setContentsMargins(*give_back)
        body.setSpacing(window.px(8))
        # THE WORDS ONE SIDE AND A LITTLE FILM THE OTHER (2.88), for the pages that have one.
        # The film is added first, so it is on the left and the words on the right, and a mat
        # set to Arabic or Urdu, whose window runs right to left, turns the pair round with
        # everything else. A page with no film hides it and the words have the whole width.
        split = QtWidgets.QHBoxLayout()
        split.setSpacing(window.px(24))
        self.film_panel = TapFilm()
        self.film_panel.tapped.connect(self.chose_a_page)
        self.film_panel.hide()
        split.addWidget(self.film_panel, FILM_SHARE)
        split.addLayout(body, WORDS_SHARE)
        outer.addLayout(split, 1)
        self.outer, self.body, self.split = outer, body, split

        self.head = QtWidgets.QLabel()
        self.head.setObjectName("topicHead")
        self.head.setWordWrap(True)
        self.head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addStretch(1)
        body.addWidget(self.head, 0)

        self.arabic = TextBox(Fonts.arabic(window.settings.arabic_font),
                              ARABIC_FLOOR, ARABIC_CAP, rtl=True, by_word=True)
        self.arabic.scale = window.s
        self.arabic.setMaximumHeight(window.px(280))
        body.addWidget(self.arabic, 2)

        self.how = QtWidgets.QLabel()
        self.how.setObjectName("passageSaid")
        self.how.setWordWrap(True)
        self.how.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.how, 0)

        self.words = QtWidgets.QLabel()
        self.words.setObjectName("kalimaMeaning")
        self.words.setWordWrap(True)
        self.words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.words, 0)

        # The page of several: a grid of cells, shown instead of the four above.
        self.grid_holder = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(self.grid_holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(window.px(12))
        body.addWidget(self.grid_holder, 1)
        self.cells: list[QtWidgets.QWidget] = []

        self.ref = QtWidgets.QLabel()
        self.ref.setObjectName("topicRef")
        self.ref.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.ref, 0)
        body.addStretch(1)

        self.scroller = ScrollingPicture(window)
        self.scroller.hide()
        outer.addWidget(self.scroller, 1)
        self.scroller.tapped.connect(self.chose_a_name)
        self.scroller.viewport().installEventFilter(self)
        self.tour = QtCore.QTimer(self)
        self.tour.setInterval(TOUR_MS)
        self.tour.timeout.connect(self.tour_tick)
        # One name at full size, opened from the long picture (2.87)
        self.tile_view = NameCard(window, self)  # a name's card, here when there is no small screen
        self.tile_view.hide()
        self.card_side = NameCard(window, self)  # and this one is the small screen's
        self.card_side.hide()
        outer.addWidget(self.tile_view, 1)
        self.body_widgets = (self.head, self.arabic, self.how, self.words, self.grid_holder, self.ref)
        #: The page's words on the 7in when its film has this screen to itself (2.90). Built the
        #: first time a mat with a second screen needs it.
        self.companion: SideWords | None = None
        self.aside = False
        self.current: tuple | None = None
        #: The topic told aloud, for one that has a recording (3.59: salaah/story.py)
        self.story = self.told = Story(self)
        self.names_told = NamesStory(self)          # and the 99 names, which go by a clock of their own (3.62)

    # Language

    def lang(self) -> str:
        wanted = self.win.settings.lang or "en"
        return wanted

    def rtl_text(self) -> bool:
        return self.lang() in RTL

    # Opening and turning

    def open(self, topic: str, at: int = 0) -> bool:
        data = load(self.win.assets, topic)
        if data is None:
            return False
        self.topic, self.data = topic, data
        story = self.names_told if topic == "names" else self.told
        if story is not self.story:
            self.story.stop()
            self.story.button.hide()
            self.story = story
        # A picture or a board is one page, whatever the data under it holds
        self.pages = [data["items"][:1]] if data.get("layout") == "scroll" \
            else pages_of(data)
        self.at = max(0, min(at, len(self.pages) - 1))
        self.show_page()
        return True

    def pressed_back(self) -> None:
        """Back, one step up: out of a name to the long picture, out of a pillar's or an article's
        page to the picture of them, and from there out of the topic."""
        self.stop_the_tour()
        # ONE PRESS OUT WHILE THE NAMES ARE ON THE SMALL SCREEN (3.22). Harry: "you have to press
        # back twice to go back to knowledge menu, make it once". The long picture never left the
        # big screen, so there is nothing to step back to: give back the side and go.
        if self.aside and (self.viewing or self.titled):
            self.leave_the_tile() if self.viewing else self.leave_the_title()
            self.back.emit()
        elif self.viewing:
            self.leave_the_tile()
        elif self.titled:
            self.leave_the_title()
        elif self.data and self.data.get("menu") and self.at > 0:
            # (2.97) out of a pillar's or an article's page to the picture it was chosen on
            self.at = 0
            self.show_page()
        else:
            self.back.emit()

    # The game offered on the last slide (3.43: salaah/try_it.py)

    def put_the_offer_away(self) -> None:
        if self.offer is not None:
            self.offer.put_away()

    def arrived(self) -> None:
        """Somebody has just turned or tapped their way to a page. On the last one of a topic
        that has a game to go with it, the game is offered -- every time they get there."""
        if self.topic not in OFFERS or len(self.pages) < 2 or self.at != len(self.pages) - 1:
            return
        if self.offer is None:
            self.offer = TryIt(self)
            self.offer.wanted.connect(self.try_the_game)
        folder, key = OFFERS[self.topic][2]
        self.offer.offer(self.topic, self.win.t(key) if key else self.game_title(folder))

    def game_title(self, folder: str) -> str:
        """The game's own name, from its own words: English where it has none."""
        for lang in (self.lang(), "en"):
            try:
                words = json.loads((self.win.assets / folder / "strings" / f"{lang}.json")
                                   .read_text(encoding="utf-8"))
                return words["title"]
            except (OSError, ValueError, KeyError):
                pass
        return ""

    def try_the_game(self, tile: str) -> None:
        """Try: the game, whose Close comes back to this page. The offer is not made again for
        coming back."""
        self.win.open_a_walk(tile)
        walk = self.win.walks.get(tile)
        if walk is not None and walk.is_open:
            walk.back_to = self

    def turn(self, forward: bool) -> None:
        """< and > walk THIS topic's own slides and no further (3.00). Harry, 15 December 2026:
        "the <> buttons during the knowledge options go straight one topic after another, I don't
        want that, I want the <> during that topic to only cycle through its own slides, the back
        button will take them back." They go grey at the first and the last, like the six
        kalima's; Back is the way out."""
        if not self.pages:
            return
        self.stop_the_tour()
        if self.data.get("layout") == "scroll":
            # The 99 names: the title (if the mat has a small screen to put it on), then 1 to 99
            here = self.viewing if self.viewing else 0
            n = here + (1 if forward else -1)
            if 1 <= n <= NAMES:
                self.show_a_tile(n)
            elif n == 0 and self.viewing:
                if not self.show_the_title():
                    self.leave_the_tile()
            return
        step = 1 if forward else -1
        if 0 <= self.at + step < len(self.pages):
            self.at += step
            self.show_page()
            self.story.turned()
            if not self.story.telling:      # a story offers the game itself, when it is over
                self.arrived()

    # The tour of the 99 names, on the small screen (3.00)

    def stop_the_tour(self) -> None:
        """Whoever touches the page ends the tour for good, as they ended the crawl."""
        self.tour.stop()
        self.tour_next = 0

    def begin_the_tour(self) -> None:
        """The title card, then name 1, 2, 3 ... on the small screen, two seconds apart, as if a
        finger were pressing each tile in turn. Only on a mat with a small screen to show them
        on: without one a name covers the whole picture, which would be no way to look at it."""
        self.stop_the_tour()
        if self.story.telling:          # the page was put up again under a story: that goes on
            return
        if getattr(self.win, "side", None) is None or not self.show_the_title():
            return
        self.tour_next = 1
        self.tour.start()

    def tour_tick(self) -> None:
        """Press the next tile. If something other than the tour has changed what is showing, a
        finger has been at it, and the tour is over."""
        if not self.tour_next or not self.isVisible():
            self.stop_the_tour()
            return
        shown = self.tour_next - 1
        if (shown == 0 and not self.titled) or (shown and self.viewing != shown):
            self.stop_the_tour()
            return
        self.show_a_tile(self.tour_next, aloud=False)       # Story mode is what reads them out
        self.tour_next += 1
        if self.tour_next > NAMES:
            self.stop_the_tour()

    def chose_a_name(self, n: int) -> None:
        """A tap on a tile of the long picture."""
        self.stop_the_tour()
        self.show_a_tile(n)

    def eventFilter(self, who, ev):
        if self.tour.isActive() and who is self.scroller.viewport() and ev.type() in (
                QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.TouchBegin,
                QtCore.QEvent.Type.Wheel):
            self.stop_the_tour()
        return False

    # The names said aloud (3.62)

    @property
    def names_aloud(self) -> bool:
        """Whether a name that is shown now would be heard. In Arabic, so in every language of the mat."""
        win, radio = self.win, getattr(self.win, "radio_screen", None)
        return bool(self.topic == "names" and names_said(win.assets) and win.settings.recitation and win.recitation.available
                    and win.settings.volume and not win.calling and not (radio is not None and radio.saying))

    def say_the_name(self, n: int) -> None:
        """Name [n], as its card opens: for a tap and for the arrows. Story mode plays the recording straight through."""
        if not self.names_aloud:
            return
        self.hush_the_name()
        file, places, _ = names_said(self.win.assets)
        where = places[n - 1]
        if where is not None and self.win.recitation.play(file, audio.Span(*where)):
            self.name_until = time.monotonic() + where[1] - where[0] + .5

    def hush_the_name(self) -> None:
        """Only a name that can still be sounding: the player is everybody's."""
        if time.monotonic() < self.name_until:
            self.win.recitation.stop()
        self.name_until = 0.

    def title_card(self) -> Path | None:
        path = self.win.assets / "content" / "topics" / "names" / "title.png"
        return picture_now(path) if path.is_file() else None

    def show_the_title(self) -> bool:
        """The 99 Names of Allah title card on the small screen, as the beginning (3.00)."""
        path, side = self.title_card(), getattr(self.win, "side", None)
        if path is None or side is None:
            return False
        self.viewing = 0
        self.titled = True
        self.card_side.show_card(path, "", self.rtl_text())
        side.show_topic(self.card_side)
        self.aside = True
        self.tile_view.hide()
        self.scroller.show()
        self.scroller.light(0)
        self.earlier.setEnabled(False)
        self.later.setEnabled(True)
        return True

    def leave_the_title(self) -> None:
        self.titled = False
        self.give_back_the_side()

    def show_page(self) -> None:
        if not self.data or not self.pages:
            return
        lang = self.lang()
        self.viewing = 0
        self.titled = False
        self.put_the_offer_away()       # a new page is a new page
        self.stop_the_tour()
        self.scroller.light(0)
        self.tile_view.hide()
        self.film_panel.hide()
        # THE ARROWS WALK THIS TOPIC'S OWN PAGES (3.00; from 2.85 to 2.99 they went on from one
        # topic to the next), and are grey at the first and the last. The "3 / 7" between them
        # has been gone since 2.85.
        scrolling = self.data.get("layout") == "scroll"
        self.earlier.setEnabled(self.at > 0)
        self.later.setEnabled(scrolling or self.at < len(self.pages) - 1)
        self.where.hide()
        self.title.setText(joined(said(self.data.get("title", {}), lang)))
        self.title.show()
        self.earlier.show()
        self.later.show()
        layout = self.data.get("layout")
        self.current = None
        if layout == "scroll":
            self.give_back_the_side()
            self.show_the_scroll(lang)
            self.story.look()
            return
        self.scroller.hide()
        self.outer.setStretchFactor(self.split, 1)
        self.setStyleSheet("")
        direction = Qt.LayoutDirection.RightToLeft if self.rtl_text() \
            else Qt.LayoutDirection.LeftToRight
        for w in (self.head, self.words, self.how, self.ref):
            w.setLayoutDirection(direction)
        page = self.pages[self.at]
        for cell in self.cells:
            self.grid.removeWidget(cell)
            cell.deleteLater()
        self.cells = []
        if len(page) == 1:
            self.single(page[0], lang)
        else:
            self.several(page, lang)
        # The words are fitted to the width they have NOW, which after a film has come or gone is
        # not the width the layout last settled on until it is told to settle.
        self.place_the_words(lang)
        self.outer.activate()
        self.fit_the_words()
        self.story.look()

    def place_the_words(self, lang: str) -> None:
        """Where this page's words go: beside the film, or on the 7in with the film alone.

        With a second screen and a film, the film takes the whole width of the big screen,
        centred, and the words go to the small one (2.90). A page with no film, or a mat with
        one screen, is as it was: the words on this screen, beside the film when there is one.
        """
        side = getattr(self.win, "side", None)
        film = not self.film_panel.isHidden()
        if film and side is not None and self.current is not None:
            for w in self.body_widgets:
                w.hide()
            # The film alone, centred: no gap for the words, and the same room each side of it.
            self.split.setSpacing(0)
            self.body.setContentsMargins(0, 0, 0, 0)
            gap = self.win.px(16)
            self.film_panel.setContentsMargins(gap, 0, gap, 0)
            self.split.setStretchFactor(self.film_panel, 1)
            self.split.setStretchFactor(self.body, 0)
            if self.companion is None:
                self.companion = SideWords(self.win)
            head, arabic, how, body, ref = self.current
            self.companion.show_page(self.story.dress(head), arabic, how, self.story.dress(body), ref, self.rtl_text())
            side.show_topic(self.companion)
            self.aside = True
            return
        self.split.setSpacing(self.win.px(24))
        self.body.setContentsMargins(*self.give_back)
        self.film_panel.setContentsMargins(0, 0, 0, 0)
        self.split.setStretchFactor(self.film_panel, FILM_SHARE)
        self.split.setStretchFactor(self.body, WORDS_SHARE)
        self.give_back_the_side()

    def give_back_the_side(self) -> None:
        """Hand the 7in back to what it shows between prayers, if these words are on it.

        Only then: a prayer, a game or Wu'du may have the screen by now, and it is theirs.
        """
        self.aside = False
        side = getattr(self.win, "side", None)
        if side is None:
            return
        try:
            now = side.stack.currentWidget()
        except RuntimeError:       # the window is closing and the small screen has gone already
            return
        if now is not None and now in (self.companion, self.card_side):
            side.show_idle()

    def show_the_scroll(self, lang: str) -> None:
        """One tall picture in a scroll area, for the theme and the language."""
        for w in self.body_widgets:
            w.hide()
        self.setStyleSheet("")
        self.outer.setStretchFactor(self.split, 0)
        theme = the_look()
        path = picture_for(self.win.assets, self.data, theme, lang)
        self.scroller.show()
        if path is not None:
            self.scroller.show_picture(path, tiles_index(self.win.assets, theme, lang))
        self.begin_the_tour()

    # One name at full size (2.87)

    def tile_for(self, n: int) -> Path | None:
        """The card of name [n]: assets/content/topics/names/cards/NN.png, one set for every
        theme and language (2.97: the words that change are drawn over it)."""
        path = self.win.assets / "content" / "topics" / "names" / "cards" / f"{n:02d}.png"
        return picture_now(path) if path.is_file() else None

    def meaning_of(self, n: int, lang: str) -> str:
        items = self.data.get("items", []) if self.data else []
        for item in items:
            if item.get("n") == n:
                return said(item.get("body", {}), lang)
        return ""

    def show_a_tile(self, n: int, aloud: bool = True) -> None:
        """Name [n]'s card: on the small screen when there is one, the long picture staying
        where it is with the name marked; otherwise over the long picture, which keeps its place
        so that Back lands on the same name it left."""
        path = self.tile_for(n)
        if path is None or not 1 <= n <= NAMES:
            return
        lang = self.lang()
        theme = the_look()
        meaning = self.meaning_of(n, lang)
        side = getattr(self.win, "side", None)
        was = self.viewing
        self.viewing = n
        if aloud:
            self.say_the_name(n)
        self.titled = False
        self.earlier.setEnabled(True)           # the title, or the long picture, from the first
        self.later.setEnabled(n < NAMES)
        if side is not None:
            self.card_side.show_card(path, meaning, self.rtl_text())
            side.show_topic(self.card_side)
            self.aside = True
            self.tile_view.hide()
            self.scroller.show()
            self.scroller.light(n)
            return
        if not was:
            self.scroll_at = self.scroller.verticalScrollBar().value()
        self.covered = True
        self.story.button.hide()
        self.scroller.hide()
        self.tile_view.show()
        self.tile_view.show_card(path, meaning, self.rtl_text())
        self.setStyleSheet(f"QWidget#topicScreen {{ background:{self.tile_view.background()}; }}")

    def tell_a_tile(self, n: int) -> None:
        """Name [n] in Story mode: its card on the small screen. The long picture is under the story's own."""
        self.titled = False
        self.earlier.setEnabled(True)
        self.later.setEnabled(n < NAMES)
        path, side = self.tile_for(n), getattr(self.win, "side", None)
        if side is not None and path is not None:
            self.card_side.show_card(path, self.meaning_of(n, self.lang()), self.rtl_text())
            side.show_topic(self.card_side)
            self.aside = True

    def leave_the_tile(self) -> None:
        """Back from a name to the long picture: the small screen is given back, the mark is
        taken off, and the picture is at the place it was left."""
        self.hush_the_name()
        self.viewing = 0
        self.tile_view.hide()
        self.setStyleSheet("")
        self.scroller.show()
        self.scroller.light(0)
        self.give_back_the_side()
        if self.covered:
            self.scroller.verticalScrollBar().setValue(self.scroll_at)
            self.story.button.setVisible(self.story.data is not None)
        self.covered = False
        self.earlier.setEnabled(False)
        self.later.setEnabled(True)

    def single(self, item: dict, lang: str) -> None:
        self.grid_holder.hide()
        self.head.show()
        self.words.show()
        self.head.setText(said(item.get("head", {}), lang))
        arabic, how = item.get("arabic", ""), item.get("said", "")
        if item.get("quran"):
            arabic, how = scripture(self.win.assets, item["quran"])
        self.arabic.set_lines([arabic] if arabic else [])
        self.arabic.setVisible(bool(arabic))
        self.how.setText(how)
        self.how.setVisible(bool(how))
        self.words.setText(said(item.get("body", {}), lang))
        self.ref.setText(item.get("ref", ""))
        self.ref.setVisible(bool(item.get("ref")))
        self.current = (said(item.get("head", {}), lang), arabic, how,
                        said(item.get("body", {}), lang), item.get("ref", ""))
        self.show_the_film(item)

    def chose_a_page(self, n: int) -> None:
        """A name on the picture menu was touched: its page (the menu is page 1, so pillar n is
        page n + 1)."""
        if self.data and self.data.get("menu") and self.at == 0 and 0 < n < len(self.pages):
            self.at = n
            self.show_page()
            self.story.turned()
            if not self.story.telling:
                self.arrived()

    def show_the_film(self, item: dict) -> None:
        """The page's film beside its words, when there is one (2.88)."""
        try:
            index = self.data["items"].index(item)
        except (KeyError, ValueError):
            index = -1
        path = story_film(self.win.assets, self.topic, index,
                          self.win.settings.figure) if index >= 0 else None
        self.film_panel.set_menu(None)
        if index == 0 and self.data.get("menu"):
            # The first page is a picture to touch (2.96): the film, its labels and its taps
            lang = self.lang()
            path = menu_film(self.win.assets, self.topic, lang, self.win.settings.figure)
            taps, labels, canvas = menu_taps(self.win.assets, self.topic, lang)
            self.film_panel.set_menu(taps, labels, canvas)
        # show_page has hidden the film already, so a page with none, or one that will not play,
        # has nothing more to do and the words keep the whole width.
        self.film_panel.teaches = self.topic == "wudu"
        if path is not None and self.film_panel.show_path(path):
            self.film_panel.show()

    def several(self, page: list[dict], lang: str) -> None:
        self.current = None
        self.head.hide()
        self.arabic.hide()
        self.how.hide()
        self.words.hide()
        self.ref.hide()
        self.grid_holder.show()
        family = Fonts.arabic(self.win.settings.arabic_font)
        for i, item in enumerate(page):
            cell = QtWidgets.QFrame()
            cell.setObjectName("topicCell")
            lay = QtWidgets.QVBoxLayout(cell)
            lay.setContentsMargins(self.win.px(10), self.win.px(6), self.win.px(10), self.win.px(6))
            lay.setSpacing(self.win.px(2))
            number = QtWidgets.QLabel(f"{item.get('n', '')}")
            number.setObjectName("passageSaid")
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name = QtWidgets.QLabel(item.get("arabic", ""))
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name.setStyleSheet(f"font-family:'{family}'; font-size:{self.win.px(64)}px;")
            name.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            say = QtWidgets.QLabel(item.get("translit", ""))
            say.setObjectName("passageSaid")
            say.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mean = QtWidgets.QLabel(said(item.get("body", {}), lang))
            mean.setObjectName("passageMeaning")
            mean.setWordWrap(True)
            mean.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mean.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.rtl_text()
                                    else Qt.LayoutDirection.LeftToRight)
            for w in (number, name, say, mean):
                lay.addWidget(w)
            self.grid.addWidget(cell, i // 2, i % 2)
            self.cells.append(cell)

    # Sizing

    def fit_the_words(self) -> None:
        """The page's words as large as will fit under what is above them, as the kalima do."""
        if not self.words.isVisible() and self.words.isHidden():
            return
        text = self.words.text()
        if not text or self.width() <= 0:
            return
        top, floor = self.win.px(BODY_TOP_PX), self.win.px(BODY_BASE_PX)
        width = max(1, self.words.width() or self.width() - self.win.px(40))
        allowed = int(self.height() * BODY_SHARE) if self.height() > 0 else 10 ** 6
        flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignCenter)
        font = QtGui.QFont(self.words.font())
        size = top
        while size > floor:
            font.setPixelSize(size)
            box = QtGui.QFontMetrics(font).boundingRect(QtCore.QRect(0, 0, width, 10 ** 5),
                                                         flags, text)
            if box.height() <= allowed:
                break
            size -= max(1, self.win.px(2))
        size = max(size, floor)
        if self.body_px != size:
            self.body_px = size
            self.words.setStyleSheet(f"font-size:{size}px;")

    def match_buttons(self) -> None:
        if self.earlier.isHidden():
            # No arrows to match: Back is a button of its own size. The pillars' board is NOT
            # such a case any more (2.89): it has had the arrows since 2.85, and keeping it to
            # 190px made its Back 51px wider than Wu'du's and every other screen's.
            size = QtCore.QSize(self.win.px(190), self.win.px(64))
            if self.back_button.size() != size:
                self.back_button.setFixedSize(size)
            balance(self.bar, self.left_pad, self.right_pad, [self.back_button], [], self.back_button)
            return
        arrow = self.earlier.size()
        if arrow.width() <= 0 or arrow.height() <= 0:
            return
        wide = max(arrow.width(), self.back_button.sizeHint().width())
        if self.back_button.size() != QtCore.QSize(wide, arrow.height()):
            self.back_button.setFixedSize(wide, arrow.height())
        balance(self.bar, self.left_pad, self.right_pad, [self.back_button],
                [self.earlier, self.later], self.back_button)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.match_buttons()
        QtCore.QTimer.singleShot(0, self.match_buttons)
        self.fit_the_words()
        # Coming back to a page whose words had been handed back (the screen was put to sleep, or
        # left and returned to): put them on the 7in again.
        if self.data and self.pages and self.current is not None and not self.aside:
            self.place_the_words(self.lang())

    def hideEvent(self, ev):
        # Leaving the topic by any way out gives the small screen back, and ends the tour.
        self.stop_the_tour()
        self.hush_the_name()
        self.story.stop()
        self.titled = False
        self.give_back_the_side()
        super().hideEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.match_buttons()
        self.fit_the_words()
        QtCore.QTimer.singleShot(0, self.story.place)
