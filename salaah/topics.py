"""The nine Knowledge topics: wu'du (2.95), the pillars, the six articles of faith, Ramadan and fasting, the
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
from pathlib import Path

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import (ArrowButton, Banner, Fonts, TextBox, arrows_to_the_edge,
                     back_to_the_edge, both_edges, lay_out_words)

TOPICS = ("wudu", "pillars", "iman", "fasting", "seerah", "names", "umrah", "hajj", "friday")
#: The Knowledge menu's order, which is the order < and > walk (2.87). Wu'du and the six kalima
#: are not topic screens but they are in the menu, and a < that stops at the pillars when the
#: menu has two tiles before them is a < that skips them.
# Wu'du is a topic since 2.95 but still comes first, with the six kalima second.
ORDER = ("wudu", "kalima") + tuple(t for t in TOPICS if t != "wudu")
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


class PillarsBoard(QtWidgets.QWidget):
    """The five pillars on one black page, as Harry's artwork lays them out (2.84): a title, the
    hadith and its reference, a white rule, five coloured columns -- name and gloss in a coloured
    box, the sentence between two coloured lines, a coloured bar under it -- and a white rule.

    Drawn from widgets, not a picture, so all nine languages and every size of screen get the
    same page. BLACK IN EVERY THEME: the artwork is, and the colours were chosen for black.
    """

    FLOOR_PX, TOP_PX = 18, 40

    #: The three looks Harry supplied (12 December 2026): the coloured one for the Colour theme,
    #: and a black-on-white and a white-on-black one, with grey boxes, for Light and Dark.
    LOOKS = {
        "colour": dict(page="#000000", ink="#FFFFFF", sub="#FFD43B", ref="#BBBBBB", rule="#FFFFFF",
                       head=None, head_edge=None, head_ink="#000000", line=None),
        "light": dict(page="#FFFFFF", ink="#000000", sub="#000000", ref="#222222", rule="#000000",
                      head="#AAAAAA", head_edge="#000000", head_ink="#000000", line="#000000"),
        "dark": dict(page="#000000", ink="#FFFFFF", sub="#FFFFFF", ref="#DDDDDD", rule="#FFFFFF",
                     head="#555555", head_edge="#FFFFFF", head_ink="#FFFFFF", line="#FFFFFF"),
    }

    def look(self) -> dict:
        mode = getattr(self.win.settings, "theme", "light")
        return self.LOOKS.get(mode, self.LOOKS["light"])

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("pillarsBoard")
        px = window.px
        self.text_px = 0
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(px(40), px(6), px(40), px(14))
        col.setSpacing(px(4))
        self.title = self.label("pillarsTitle", 0, bold=True)
        self.sub = self.label("pillarsSub", 0, bold=True)
        self.hadith = self.label("pillarsHadith", 0)
        self.hadith.setWordWrap(True)
        self.ref = self.label("pillarsRef", 0)
        for w in (self.title, self.sub, self.hadith, self.ref):
            col.addWidget(w)
        col.addWidget(self.rule())
        col.addSpacing(px(6))
        self.columns = QtWidgets.QHBoxLayout()
        self.columns.setSpacing(px(14))
        col.addLayout(self.columns, 1)
        col.addSpacing(px(6))
        col.addWidget(self.rule())
        self.names: list[QtWidgets.QLabel] = []
        self.glosses: list[QtWidgets.QLabel] = []
        self.texts: list[QtWidgets.QLabel] = []
        self.boxes: list[QtWidgets.QFrame] = []

    def label(self, name: str, size: int, bold: bool = False) -> QtWidgets.QLabel:
        w = QtWidgets.QLabel()
        w.setObjectName(name)
        w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return w

    def rule(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("pillarsRule")
        bar.setFixedHeight(max(1, self.win.px(14)))
        bar.setStyleSheet(f"background:{self.look()['rule']}; border-radius:{self.win.px(7)}px;")
        return bar

    def show_data(self, data: dict, lang: str) -> None:
        px = self.win.px
        look = self.look()
        self.setStyleSheet(f"QWidget#pillarsBoard {{ background:{look['page']}; }} "
                           f"QWidget#pillarsBoard QWidget {{ background:transparent; }} "
                           f"QWidget#pillarsBoard QLabel {{ background:transparent; color:{look['ink']}; }}")
        for r in self.findChildren(QtWidgets.QFrame, "pillarsRule"):
            r.setStyleSheet(f"background:{look['rule']}; border-radius:{px(7)}px;")
        intro = data["items"][0]
        direction = Qt.LayoutDirection.RightToLeft if lang in RTL else Qt.LayoutDirection.LeftToRight
        self.title.setText(said(data.get("title", {}), lang))
        self.sub.setText(said(intro.get("head", {}), lang))
        self.hadith.setText(said(intro.get("body", {}), lang))
        self.ref.setText(intro.get("ref", ""))
        for w in (self.title, self.sub, self.hadith, self.ref):
            w.setLayoutDirection(direction)
        while self.columns.count():
            item = self.columns.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.names, self.glosses, self.texts, self.boxes = [], [], [], []
        for c in data["columns"]:
            colour = c["colour"]
            fill = look["head"] or colour
            edge = f"border:{px(3)}px solid {look['head_edge']}; " if look["head_edge"] else ""
            stroke = look["line"] or colour
            one = QtWidgets.QWidget()
            one.setObjectName("pillarsColumn")
            lay = QtWidgets.QVBoxLayout(one)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(px(8))
            head = QtWidgets.QFrame()
            head.setObjectName("pillarsHead")
            head.setStyleSheet(f"QFrame#pillarsHead {{ background:{fill}; {edge}"
                               f"border-radius:{px(12)}px; }} QLabel {{ color:{look['head_ink']}; }}")
            hl = QtWidgets.QVBoxLayout(head)
            hl.setContentsMargins(px(4), px(8), px(4), px(8))
            hl.setSpacing(0)
            name = self.label("pillarsName", 0, bold=True)
            gloss = self.label("pillarsGloss", 0)
            name.setText(said(c["name"], lang))
            gloss.setText(said(c["gloss"], lang))
            hl.addWidget(name)
            hl.addWidget(gloss)
            lay.addWidget(head, 0)
            middle = QtWidgets.QHBoxLayout()
            middle.setSpacing(px(6))
            for side in (0, 1):
                line = QtWidgets.QFrame()
                line.setObjectName("pillarsLine")
                line.setFixedWidth(max(2, px(4)))
                line.setStyleSheet(f"background:{stroke}; border-radius:{px(2)}px;")
                if side == 0:
                    middle.addWidget(line)
                    text = self.label("pillarsText", 0)
                    text.setWordWrap(True)
                    text.setText(said(c["text"], lang))
                    text.setLayoutDirection(direction)
                    middle.addWidget(text, 1)
                else:
                    middle.addWidget(line)
            lay.addLayout(middle, 1)
            bar = QtWidgets.QFrame()
            bar.setObjectName("pillarsBar")
            bar.setFixedHeight(max(1, px(22)))
            bar.setStyleSheet(f"background:{stroke}; border-radius:{px(8)}px;")
            lay.addWidget(bar, 0)
            self.columns.addWidget(one, 1)
            self.names.append(name)
            self.glosses.append(gloss)
            self.texts.append(text)
            self.boxes.append(head)
        self.fit()

    def fit(self) -> None:
        """Sizes follow the page: lettering scaled to the height, and the five sentences set at
        the one size that lets the longest of them fit its column."""
        h = self.height()
        if h <= 0 or not self.texts:
            return
        px = self.win.px
        sizes = {"pillarsTitle": max(px(28), int(h * 0.075)), "pillarsSub": max(px(20), int(h * 0.045)),
                 "pillarsHadith": max(px(14), int(h * 0.034)), "pillarsRef": max(px(11), int(h * 0.022))}
        for w in (self.title, self.sub, self.hadith, self.ref):
            size = sizes[w.objectName()]
            w.setStyleSheet(f"font-size:{size}px;" + ("font-weight:bold;" if w in (self.title, self.sub) else "")
                            + (f"color:{self.look()['sub']};" if w is self.sub else "")
                            + (f"font-style:italic;color:{self.look()['ref']};" if w is self.ref else ""))
        head_px, gloss_px = max(px(18), int(h * 0.05)), max(px(12), int(h * 0.03))
        for n, g in zip(self.names, self.glosses):
            n.setStyleSheet(f"font-size:{head_px}px; font-weight:bold; color:{self.look()['head_ink']};")
            g.setStyleSheet(f"font-size:{gloss_px}px; color:{self.look()['head_ink']};")
        # the sentences: the largest size at which every one fits the height of its column
        # What is left of the page's height once everything that is not a sentence has been
        # given its own: the heading block, the two rules, the coloured boxes and bars.
        for w in (self.title, self.sub, self.hadith, self.ref, *self.names, *self.glosses):
            w.ensurePolished()
        wide = max(1, self.width() - px(80))
        used = (self.title.sizeHint().height() + self.sub.sizeHint().height()
                + self.hadith.heightForWidth(wide) + self.ref.sizeHint().height()
                + self.names[0].sizeHint().height() + self.glosses[0].sizeHint().height()
                + px(16) + px(2 * 14) + px(22) + px(8 * 2) + px(30) + px(20))
        room_h = max(px(40), h - used)
        # ...and what the layout has really given them, once it has: the estimate above is only
        # as good as the sizes it adds up, and a sentence that fits the estimate but not the
        # column is the one thing this page must not do.
        real = [t.height() for t in self.texts if t.isVisible() and px(40) < t.height() < h]
        if real:
            room_h = min(room_h, min(real))
        room_w = max(1, (self.width() - px(80) - px(14) * 4) // max(1, len(self.texts)) - px(30))
        top, floor = px(self.TOP_PX), px(self.FLOOR_PX)
        size = top
        # Measured on the labels themselves, in the face the app really sets them in: a bare
        # QFont does not know the Chinese or Devanagari face, and measured Chinese far too wide.
        while size > floor:
            fits = True
            for t in self.texts:
                t.setStyleSheet(f"font-size:{size}px;")
                t.ensurePolished()
                face = QtGui.QFont(t.font())
                face.setPixelSize(size)       # the app's face at this size, not a stale metric
                metrics = QtGui.QFontMetrics(face)
                box = metrics.boundingRect(QtCore.QRect(0, 0, room_w, 10 ** 5),
                                           int(Qt.TextFlag.TextWordWrap), t.text())
                widest = max((metrics.horizontalAdvance(w) for w in t.text().split()), default=0) \
                    if " " in t.text() else 0      # Chinese has no spaces: it breaks anywhere
                need = box.height()
                if t.width() > px(40) and t.hasHeightForWidth():
                    # the label's own answer, which counts its margins and padding as mine does not
                    need = max(need, t.heightForWidth(t.width()))
                if need > room_h or widest > room_w:
                    fits = False
                    break
            if fits:
                break
            size -= max(1, px(2))
        size = max(size, floor)
        self.text_px = size
        for t in self.texts:
            t.setStyleSheet(f"font-size:{size}px;")

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()
        QtCore.QTimer.singleShot(0, self.fit)       # again once the layout has settled

    def showEvent(self, ev):
        super().showEvent(ev)
        self.fit()
        QtCore.QTimer.singleShot(0, self.fit)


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
    return index.get(f"{theme}/{lang}") or index.get(f"{theme}/en")


def name_at(grid: dict | None, x: float, y: float, pad: int = 8) -> int | None:
    """Which of the ninety-nine names the point (x, y) of the long picture falls in, or None.

    In the PICTURE's own pixels, not the screen's: the screen scales the picture to its width,
    so the caller turns a touch into picture pixels first and this is the same question on every
    screen. [pad] makes each tile a little larger than its border, into the gap between tiles
    (which is 18 px), so a finger that lands on the edge still counts; it is under half the gap,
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

    2.87: IT TAKES ITSELF DOWN THE PAGE, as "where the words come from" does -- Harry, 12
    December 2026: "I want to implement an auto scroll like the one we have for where the words
    come from section in settings" -- with the same crawl (TakesItselfToTheBottom), started afresh
    each time the picture is shown, and the same rule: the first touch ends it for good. And each
    tile is a button: `tapped` carries the number of the name that was touched.
    """

    tapped = Signal(int)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("listScroll")
        self.setWidgetResizable(False)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.label = TapLabel(window.px(16))
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.label.tapped.connect(self.touched)
        self.setWidget(self.label)
        self.source = QtGui.QPixmap()
        self.path = ""
        self.grid: dict | None = None
        self.crawl = None

    def show_picture(self, path: Path, grid: dict | None = None, crawl: bool = True) -> bool:
        pixmap = QtGui.QPixmap(str(path))
        self.path = str(path)
        self.source = pixmap
        self.grid = grid
        self.verticalScrollBar().setValue(0)
        self.rescale()
        if crawl:
            self.start_the_crawl()
        return not pixmap.isNull()

    def start_the_crawl(self) -> None:
        """A new crawl from the top, in place of whatever the last one was doing."""
        from .ui import TakesItselfToTheBottom      # ui imports this module, so not at the top
        if self.crawl is not None:
            self.crawl.stop()
            self.crawl.deleteLater()
        self.crawl = TakesItselfToTheBottom(self)

    def touched(self, where) -> None:
        """A tap on the picture, in the label's pixels: turn it into the picture's and ask which
        tile that is."""
        if self.source.isNull() or self.label.width() <= 0:
            return
        scale = self.source.width() / self.label.width()
        n = name_at(self.grid, where.x() * scale, where.y() * scale)
        if n is not None:
            self.tapped.emit(n)

    def rescale(self) -> None:
        if self.source.isNull():
            self.label.clear()
            return
        width = max(1, self.viewport().width())
        scaled = self.source.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        self.label.setPixmap(scaled)
        self.label.resize(scaled.size())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.rescale()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.rescale()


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


class TappablePicture(FittedPicture):
    """A fitted picture with touch targets drawn on it (2.87: the six kalima).

    [tiles] are rectangles in the PICTURE's own pixels -- (x, y, width, height) -- and `tapped`
    carries the number, from 1, of the one that was touched. The picture is drawn aspect-fit in
    the middle of the label, so a touch is turned into picture pixels the way it was drawn
    rather than being compared with the label's own size, which on a screen of another shape
    would be off by the bars either side. A tile lights while a finger is on it.
    """

    tapped = Signal(int)

    PAD = 7             # of the picture's pixels, into the gap: under half of it

    def __init__(self, window):
        super().__init__(window)
        self.tiles: list[tuple] = []
        self.down = -1
        self.lit = -1

    def placement(self) -> tuple[float, float, float]:
        """Where the picture is drawn: the left, the top and the scale from picture to screen."""
        shown = self.pixmap()
        if self.source.isNull() or shown is None or shown.isNull():
            return 0.0, 0.0, 1.0
        wide, high = shown.deviceIndependentSize().width(), shown.deviceIndependentSize().height()
        return (self.width() - wide) / 2, (self.height() - high) / 2, wide / self.source.width()

    def tile_at(self, pos) -> int:
        left, top, scale = self.placement()
        if scale <= 0:
            return -1
        x, y = (pos.x() - left) / scale, (pos.y() - top) / scale
        for i, (tx, ty, tw, th) in enumerate(self.tiles):
            if tx - self.PAD <= x <= tx + tw + self.PAD and ty - self.PAD <= y <= ty + th + self.PAD:
                return i
        return -1

    def mousePressEvent(self, ev):
        self.down = self.lit = self.tile_at(ev.position().toPoint())
        self.update()
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        was, self.down, self.lit = self.down, -1, -1
        self.update()
        if was >= 0 and self.tile_at(ev.position().toPoint()) == was:
            self.tapped.emit(was + 1)
        super().mouseReleaseEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.lit < 0 or self.lit >= len(self.tiles):
            return
        left, top, scale = self.placement()
        x, y, w, h = self.tiles[self.lit]
        painter = QtGui.QPainter(self)
        light = QtGui.QColor(self.background()).lightness() > 128
        painter.fillRect(QtCore.QRectF(left + x * scale, top + y * scale, w * scale, h * scale),
                         QtGui.QColor(0, 0, 0, 40) if light else QtGui.QColor(255, 255, 255, 50))


KALIMA_FOLDER = ("content", "topics", "kalima")


def kalima_picture(assets: Path, theme: str) -> Path | None:
    """The picture of the six kalima for a theme: one drawing, English, for every language (Harry,
    12 December 2026: the six kalima do not need a language pack, "this will be the default for
    all languages")."""
    path = assets.joinpath(*KALIMA_FOLDER) / theme / "six-kalimas.png"
    return path if path.is_file() else None


def kalima_tiles(assets: Path) -> list[tuple]:
    """The six columns as (x, y, width, height) in the picture's pixels, from six-kalimas.json."""
    try:
        data = json.loads((assets.joinpath(*KALIMA_FOLDER) / "six-kalimas.json")
                          .read_text(encoding="utf-8"))
        return [tuple(int(v) for v in t) for t in data["tiles"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


class KalimaPicture(QtWidgets.QWidget):
    """The six kalima as one picture with six touchable columns, in place of the mosque's six
    arches (2.87). Harry, 12 December 2026: "I want to remove the main 6 kalima page with the 6
    doors and instead replace it with the image supplied in the zip ... I want each tile to be
    clickable and proceed to the page that was already wired previously."

    Back, the title and < > are the same bar the other Knowledge pages wear. `chose` carries the
    kalima's number, from 1, and the window opens the page it has always opened for it.
    """

    chose = Signal(int)
    back = Signal()
    step = Signal(bool)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("kalimaPicture")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.banner = Banner(window, window.t("corner.kalima"))
        self.banner.back.connect(self.back.emit)
        self.banner.step.connect(self.step.emit)
        lay.addWidget(self.banner)
        self.picture = TappablePicture(window)
        self.picture.tiles = kalima_tiles(window.assets)
        self.picture.tapped.connect(self.chose.emit)
        lay.addWidget(self.picture, 1)
        self.show_it()

    @property
    def ready(self) -> bool:
        return bool(self.picture.tiles) and any(
            kalima_picture(self.win.assets, t) for t in ("colour", "light", "dark"))

    def show_it(self) -> None:
        theme = self.win.settings.theme or "light"
        path = kalima_picture(self.win.assets, theme)
        if path is None:
            return
        if self.picture.path != str(path):
            self.picture.show_picture(path)
        self.setStyleSheet(f"QWidget#kalimaPicture {{ background:{self.picture.background()}; }}")

    def showEvent(self, ev):
        super().showEvent(ev)
        self.show_it()


def picture_for(assets: Path, data: dict, theme: str, lang: str) -> Path | None:
    """The picture for a "layout": "scroll" topic: assets/content/topics/<images>/<theme>/
    <name>[.<lang>].png, English (no suffix) where there is none for the language."""
    folder = assets / "content" / "topics" / data.get("images", data.get("topic", ""))
    name = data.get("picture", "picture")
    for stem in (f"{name}.{lang}.png", f"{name}.png"):
        path = folder / theme / stem
        if path.is_file():
            return path
    return None


def story_film(assets: Path, topic: str, index: int) -> Path | None:
    """The little film for page [index] (from 0) of a topic, or None.

    assets/content/topics/<topic>/films/NN.gif, numbered from 01, one set for every theme and
    every language since there is no writing in them (2.88). A page without one keeps its
    words across the whole screen, so a topic can be given its films a few at a time.
    """
    path = assets / "content" / "topics" / topic / "films" / f"{index + 1:02d}.gif"
    return path if path.is_file() else None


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

    def start(self) -> None:
        if self.film is not None and self.isVisible():
            self.safely(self.film.start)

    def stop(self) -> None:
        if self.film is not None:
            self.safely(self.film.stop)

    def next_frame(self, _n: int = 0) -> None:
        self.update()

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
        p.drawPixmap(where, frame)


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
        self.ref.setStyleSheet(f"font-size:{px(40)}px;")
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
        sheet = f"font-size:{px(40)}px;"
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
            self.ref, self.ref.text(), px(40), width)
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
    #: Off the end of a topic into a neighbour that is not a topic screen: Wu'du or the six
    #: kalima, which the window opens. Carries the name the Knowledge menu knows it by.
    elsewhere = Signal(str)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.topic = ""
        self.viewing = 0            # which of the 99 names is up full size, or 0
        self.scroll_at = 0          # where the long picture was when a name was opened
        self.data: dict | None = None
        self.pages: list[list[dict]] = []
        self.at = 0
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
        bar.addWidget(self.title)
        bar.addStretch(1)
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
        self.film_panel = StoryFilm()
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

        # The pillars' one-page board (2.84), shown instead of all of the above when a topic's
        # file says "layout": "columns".
        self.board = PillarsBoard(window)
        self.board.hide()
        outer.addWidget(self.board, 1)
        self.scroller = ScrollingPicture(window)
        self.scroller.hide()
        outer.addWidget(self.scroller, 1)
        self.scroller.tapped.connect(self.show_a_tile)
        self.fitted = FittedPicture(window)
        self.fitted.hide()
        outer.addWidget(self.fitted, 1)
        # One name at full size, opened from the long picture (2.87)
        self.tile_view = FittedPicture(window)
        self.tile_view.hide()
        outer.addWidget(self.tile_view, 1)
        self.body_widgets = (self.head, self.arabic, self.how, self.words, self.grid_holder, self.ref)
        #: The page's words on the 7in when its film has this screen to itself (2.90). Built the
        #: first time a mat with a second screen needs it.
        self.companion: SideWords | None = None
        self.aside = False
        self.current: tuple | None = None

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
        # A picture or a board is one page, whatever the data under it holds
        self.pages = [data["items"][:1]] if data.get("layout") in ("scroll", "columns", "picture") \
            else pages_of(data)
        self.at = max(0, min(at, len(self.pages) - 1))
        self.show_page()
        return True

    def neighbour(self, forward: bool) -> str | None:
        """The topic before or after this one in the Knowledge menu's order, or None."""
        if self.topic not in ORDER:
            return None
        i = ORDER.index(self.topic) + (1 if forward else -1)
        return ORDER[i] if 0 <= i < len(ORDER) else None

    def pressed_back(self) -> None:
        """Back: out of a name to the long picture when one is up, else out of the topic."""
        if self.viewing:
            self.leave_the_tile()
        else:
            self.back.emit()

    def turn(self, forward: bool) -> None:
        if not self.pages:
            return
        if self.viewing:
            # < and > walk the names while one is open full size
            n = self.viewing + (1 if forward else -1)
            if 1 <= n <= NAMES:
                self.show_a_tile(n)
            return
        step = 1 if forward else -1
        if 0 <= self.at + step < len(self.pages):
            self.at += step
            self.show_page()
            return
        # off the end of this topic: the next topic from its first page, the one before it from
        # its last, and the menu when there is none before the first
        other = self.neighbour(forward)
        if other in TOPICS:
            self.open(other, 0 if forward else 10 ** 6)
        elif other is not None:
            self.elsewhere.emit(other)
        elif not forward:
            self.back.emit()

    def show_page(self) -> None:
        if not self.data or not self.pages:
            return
        lang = self.lang()
        self.viewing = 0
        self.tile_view.hide()
        self.film_panel.hide()
        self.earlier.setEnabled(True)
        # THE ARROWS GO FROM TOPIC TO TOPIC at the ends of a topic's pages, since 2.85, and the
        # "3 / 7" between them is gone: Harry, 12 December 2026, "we dont need the text in between
        # < and > ... the < & > button will now act moving forward & backwards in knowledge
        # section."
        self.later.setEnabled(self.at < len(self.pages) - 1 or self.neighbour(True) is not None)
        self.where.hide()
        self.title.setText(said(self.data.get("title", {}), lang))
        self.title.show()
        self.earlier.show()
        self.later.show()
        layout = self.data.get("layout")
        self.current = None
        if layout in ("columns", "scroll", "picture"):
            self.give_back_the_side()
        if layout == "columns":
            self.show_the_board(lang)
            return
        if layout == "scroll":
            self.fitted.hide()
            self.show_the_scroll(lang)
            return
        if layout == "picture":
            self.show_the_picture(lang)
            return
        self.board.hide()
        self.scroller.hide()
        self.fitted.hide()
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
            self.companion.show_page(head, arabic, how, body, ref, self.rtl_text())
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
        if side is None or self.companion is None:
            return
        try:
            mine = side.stack.currentWidget() is self.companion
        except RuntimeError:       # the window is closing and the small screen has gone already
            return
        if mine:
            side.show_idle()

    def show_the_picture(self, lang: str) -> None:
        """One whole picture for the theme and the language, with no scrollbar."""
        for w in self.body_widgets:
            w.hide()
        self.board.hide()
        self.scroller.hide()
        self.outer.setStretchFactor(self.split, 0)
        path = picture_for(self.win.assets, self.data, self.win.settings.theme or "light", lang)
        self.fitted.show()
        if path is not None:
            self.fitted.show_picture(path)
            self.setStyleSheet(f"QWidget#topicScreen {{ background:{self.fitted.background()}; }}")

    def show_the_scroll(self, lang: str) -> None:
        """One tall picture in a scroll area, for the theme and the language."""
        for w in self.body_widgets:
            w.hide()
        self.board.hide()
        self.setStyleSheet("")
        self.outer.setStretchFactor(self.split, 0)
        theme = self.win.settings.theme or "light"
        path = picture_for(self.win.assets, self.data, theme, lang)
        self.scroller.show()
        if path is not None:
            self.scroller.show_picture(path, tiles_index(self.win.assets, theme, lang))

    # One name at full size (2.87)

    def tile_for(self, n: int) -> Path | None:
        """The full-size picture of name [n]: assets/content/topics/names/tiles/<theme>/<lang>/
        NN.png, in English where the language has none."""
        theme = self.win.settings.theme or "light"
        folder = self.win.assets / "content" / "topics" / "names" / "tiles" / theme
        for lang in (self.lang(), "en"):
            path = folder / lang / f"{n:02d}.png"
            if path.is_file():
                return path
        return None

    def show_a_tile(self, n: int) -> None:
        """Name [n] at full size, in place of the long picture. The long picture stays where it
        was, so Back lands on the same name it left."""
        path = self.tile_for(n)
        if path is None or not 1 <= n <= NAMES:
            return
        if not self.viewing:
            self.scroll_at = self.scroller.verticalScrollBar().value()
        self.viewing = n
        self.scroller.hide()
        self.tile_view.show()
        self.tile_view.show_picture(path)
        self.setStyleSheet(f"QWidget#topicScreen {{ background:{self.tile_view.background()}; }}")
        self.earlier.setEnabled(n > 1)
        self.later.setEnabled(n < NAMES)

    def leave_the_tile(self) -> None:
        """Back from a name to the long picture, at the place it was left."""
        self.viewing = 0
        self.tile_view.hide()
        self.setStyleSheet("")
        self.scroller.show()
        self.scroller.verticalScrollBar().setValue(self.scroll_at)
        self.earlier.setEnabled(True)
        self.later.setEnabled(self.neighbour(True) is not None)

    def show_the_board(self, lang: str) -> None:
        """One black page, no arrows: only Back is left on it."""
        for w in self.body_widgets:
            w.hide()
        self.scroller.hide()
        self.fitted.hide()
        self.outer.setStretchFactor(self.split, 0)
        self.setStyleSheet(f"QWidget#topicScreen {{ background:{self.board.look()['page']}; }}")
        self.board.show_data(self.data, lang)
        self.board.show()
        self.match_buttons()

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

    def show_the_film(self, item: dict) -> None:
        """The page's film beside its words, when there is one (2.88)."""
        try:
            index = self.data["items"].index(item)
        except (KeyError, ValueError):
            index = -1
        path = story_film(self.win.assets, self.topic, index) if index >= 0 else None
        # show_page has hidden the film already, so a page with none, or one that will not play,
        # has nothing more to do and the words keep the whole width.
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
            return
        arrow = self.earlier.size()
        if arrow.width() <= 0 or arrow.height() <= 0:
            return
        wide = max(arrow.width(), self.back_button.sizeHint().width())
        if self.back_button.size() != QtCore.QSize(wide, arrow.height()):
            self.back_button.setFixedSize(wide, arrow.height())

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
        # Leaving the topic by any way out gives the small screen back.
        self.give_back_the_side()
        super().hideEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.match_buttons()
        self.fit_the_words()
