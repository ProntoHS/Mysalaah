"""The du'as and the six kalima: short pieces read whole, on the big screen.

Nothing here paginates. A surah can run to thirty pages and needs a book; a du'a is a few lines
and needs a page. So one passage fills the screen: the Arabic set as large as it will go, the
transliteration under it for somebody still learning the letters, and the meaning under that.

The two sections are the same shape on disk and the same shape on screen, which is why one module
serves both. What differs is where the words came from: the du'as are slices of the Qur'an,
checked verse by verse against it, while the kalima were written out from knowledge and then
read over by Harry, which is what the file's "reviewed" flag records.

The kalima also have a recording each, and per-word times so the word being said goes red. Those
times are estimated rather than measured -- see tools/build_kalima_times.py for exactly which
parts of them are trustworthy.

Correcting either file needs no change to the app. They are read off the disk each time a
passage is opened.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import theme
from .audio import WHOLE, Span, heard
from .mosque import MosqueScreen
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .reading import RECITE_SHARE
from .render import ArrowButton, Fonts, TextBox, arrows_to_the_edge, balance, edge_px, pads

# The Arabic is never drawn smaller than this (at 1080p), nor larger.
ARABIC_FLOOR = 34
ARABIC_CAP = 150

SECTIONS = ("duas", "kalima")
RTL = ("ur",)

# Every language the mat can show a meaning in, in the order they are offered. A language only
# appears on a section's list when something in that section actually has a line in it.
ORDER = ("en", "fr", "ur", "es", "zh", "hi", "ru", "pt", "bn")

# Meanings the owner has a right to read but the mat has no right to pass on, laid over the
# bundled ones. Same folder, same file names: ~/.salaah/content/duas/duas.json holds the same
# items keyed the same way, and only their `text` is taken from it -- never the Arabic, never a
# recording, never the word times. A translation under copyright can sit there, on one mat, for
# one family, without ever entering the repository or a signed release.
PRIVATE = Path.home() / ".salaah" / "content"

# The play button, as a glyph rather than a word: the reader's bar is crowded enough.
PLAY = "\u25b6"
STOP = "\u25a0"

#: The six kalima pages, since 2.82. Harry, 12 December 2026: "the back & <> buttons, play
#: buttons are too small, they should be the same size from the quran recitation pages ... move
#: back button far left as possible. increase the translation text underneath by 3x ... remove
#: '1of6' text, just have <> buttons." Only the kalima: the du'a and hadith pages that share this
#: reader were not asked about.
KALIMA = "kalima"

#: The play button on a kalima page, as a share of the arrows' height: the Qur'an reader's own,
#: 1.8 (2.99). Harry, 15 December 2026: "make this play button the same size as the play button in
#: quran recitation." It was 1 (2.93) so the bar would match the six kalima's own page; the
#: asking since is the later one, and it is the Qur'an's number rather than a copy of it so the
#: two cannot drift apart.
KALIMA_PLAY_SHARE = RECITE_SHARE
#: The du'a and hadith meaning is fitted between these (3.12), at the 1920-wide size.
PAGE_MEANING_FLOOR_PX = 30
PAGE_MEANING_CAP_PX = 76
#: The translation under the Arabic, as a multiple of the 30px it was. TWICE since 2.84: Harry,
#: 12 December 2026, "I had you previously increase the translation text for 6 kalima by 3x, it
#: should have been 2x." Where it fits; the longest kalima may not, and a translation that pushes
#: the Arabic off the page is worse than one that is a little smaller. See PassageReader.fit_the_meaning.
MEANING_TIMES = 2
MEANING_BASE_PX = 30
#: After the last word, the page stays red for this long (ms), then goes white. As the Qur'an.
RED_AFTER_THE_END = 2500


#: THE SIX KALIMA'S PAGES, since 2.99: one frame each (assets/content/topics/kalima/pages/N.png,
#: 1280x580, the Arabic rubbed out of the artwork) with the Arabic drawn over it LIVE, so each
#: word can turn red as it is said, and the translation in the band under the divider.
#: Harry, 15 December 2026: "i want the words to change red ... one fitted block, make use of the
#: 25% space." The frame is cream whatever the theme, so the ink is its own and not the theme's.
KALIMA_PAGES = ("content", "topics", "kalima", "pages")
FRAME_SIZE = (1280, 580)
#: (x, y, width, height) in the frame's own pixels: where the Arabic goes (the top three
#: quarters, above the divider at y 418) and the band below it for the words.
FRAME_ARABIC = (120, 36, 1040, 362)
FRAME_BAND = (80, 436, 1120, 124)
FRAME_PAPER = "#FCF8EC"
FRAME_INK = "#20463F"          # the artwork's own green
FRAME_SAID = "#6A5A3C"
FRAME_RED = "#C0392B"          # the Qur'an's red for a word being said, on a light page
#: The same four on the dark frame of the night (pages/N-night.png).
NIGHT_FRAME = ("#14100B", "#F1E2C6", "#BFAE92", "#FF7A5A")


def frame_colours() -> tuple[str, str, str, str]:
    """The frame's paper, ink, small words and red, as the mat looks now."""
    return NIGHT_FRAME if theme.is_night() else (FRAME_PAPER, FRAME_INK, FRAME_SAID, FRAME_RED)


#: The words in the band are as large as they will go down from this (a multiple of 30px, as
#: before) and never smaller than FRAME_FLOOR_PX; the transliteration goes at SAID_SHARE of it.
FRAME_FLOOR_PX = 20
SAID_SHARE = 0.7


def frame_picture(assets: Path, number: int) -> Path | None:
    path = Path(assets).joinpath(*KALIMA_PAGES) / f"{number}.png"
    return theme.picture_now(path) if path.is_file() else None


class KalimaFrame(QtWidgets.QWidget):
    """One kalima's page: the frame, the Arabic over it, and the words in the band below.

    The picture is drawn aspect-fit and the three things on it are placed by the same scale, so
    a screen of another shape moves nothing relative to the frame. The transliteration and the
    translation are ONE BLOCK, fitted together: the biggest the translation will go (twice the
    old size, as 2.84) while both still fit in the band, centred in it.
    """

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("kalimaFrame")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.number = 0
        self.picture = QtGui.QPixmap()
        self.arabic = TextBox(Fonts.arabic(window.settings.arabic_font),
                              ARABIC_FLOOR, ARABIC_CAP, rtl=True, by_word=True)
        self.arabic.setParent(self)
        self.arabic.scale = window.s
        _, self.arabic.ink_color, _, self.arabic.highlight_color = frame_colours()
        self.arabic.grow = True
        self.said = QtWidgets.QLabel(self)
        self.said.setObjectName("passageSaid")
        self.said.setWordWrap(True)
        self.said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meaning = QtWidgets.QLabel(self)
        self.meaning.setObjectName("kalimaMeaning")
        self.meaning.setWordWrap(True)
        self.meaning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meaning_px = 0
        self.said_px = 0
        self.shown = (0, 0)
        #: The Arabic has the whole frame, and what it means is on the 7" (kalima_story.py).
        self.alone = False

    def have_it_alone(self, alone: bool) -> None:
        if alone != self.alone:
            self.alone = self.arabic.centred = alone
            self.lay_out()
            self.update()

    def follow_theme(self) -> None:
        """Day to night or back: the other frame, and the ink that shows on it."""
        _, self.arabic.ink_color, _, self.arabic.highlight_color = frame_colours()
        number, self.number = self.number, 0
        if number:
            self.show_page(number)
            self.fit_the_words()
        self.arabic.update()

    def show_page(self, number: int) -> None:
        if number == self.number:
            return
        self.number = number
        path = frame_picture(self.win.assets, number)
        self.picture = QtGui.QPixmap(str(path)) if path else QtGui.QPixmap()
        self.update()

    def placement(self) -> tuple[float, float, float]:
        """The left, the top and the scale from frame pixels to screen pixels."""
        wide, high = FRAME_SIZE
        scale = min(self.width() / wide, self.height() / high) if self.width() > 0 else 1.0
        return ((self.width() - wide * scale) / 2, (self.height() - high * scale) / 2, scale)

    def region(self, box: tuple) -> QtCore.QRect:
        left, top, scale = self.placement()
        x, y, w, h = box
        return QtCore.QRect(round(left + x * scale), round(top + y * scale),
                            max(1, round(w * scale)), max(1, round(h * scale)))

    def paintEvent(self, _):
        if self.alone and self.number:
            from .kalima_story import draw_frame
            p = QtGui.QPainter(self)
            draw_frame(p, QtCore.QRectF(self.rect()), self.number, self.width() / FRAME_SIZE[0], frame_colours()[0])
            p.end()
            return
        left, top, scale = self.placement()
        wide, high = FRAME_SIZE
        where = QtCore.QRectF(left, top, wide * scale, high * scale)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self.picture.isNull():
            # No frame on this mat (an update that brought the code and not the pictures): a
            # plain cream card, so the green ink is never left on a dark page.
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(frame_colours()[0]))
            p.drawRoundedRect(where, 24 * scale, 24 * scale)
        else:
            p.drawPixmap(where, self.picture, QtCore.QRectF(self.picture.rect()))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.lay_out()

    def lay_out(self) -> None:
        """Put the Arabic and the block of words where the frame has room for them."""
        if self.alone:                  # clear of the number above and of the Story mode key below
            self.arabic.setGeometry(round(self.width() * .07), round(self.height() * .07),
                                    max(1, round(self.width() * .86)), max(1, round(self.height() * .77)))
            return
        self.arabic.setGeometry(self.region(FRAME_ARABIC))
        band = self.region(FRAME_BAND)
        self.fit_the_words(band)

    def block_height(self, width: int, size: int, said_size: int) -> tuple[int, int]:
        """(the transliteration's height, the translation's) at these sizes, wrapped to [width]."""
        flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignCenter)
        heights = []
        for label, px, italic in ((self.said, said_size, True), (self.meaning, size, False)):
            text = label.text()
            if not text or label.isHidden():
                heights.append(0)
                continue
            font = QtGui.QFont(label.font())
            font.setPixelSize(px)
            font.setItalic(italic)
            heights.append(QtGui.QFontMetrics(font).boundingRect(
                QtCore.QRect(0, 0, width, 10 ** 5), flags, text).height())
        return heights[0], heights[1]

    def fit_the_words(self, band: QtCore.QRect | None = None) -> None:
        band = band or self.region(FRAME_BAND)
        if band.width() <= 0 or band.height() <= 0:
            return
        px = self.win.px
        size = px(MEANING_BASE_PX * MEANING_TIMES)
        floor = px(FRAME_FLOOR_PX)
        gap = px(6)
        step = max(1, px(2))
        while True:
            said_size = max(px(14), round(size * SAID_SHARE))
            said_h, mean_h = self.block_height(band.width(), size, said_size)
            both = said_h and mean_h
            total = said_h + mean_h + (gap if both else 0)
            if total <= band.height() or size <= floor:
                break
            size = max(floor, size - step)
        top = band.top() + max(0, (band.height() - total) // 2)
        self.said.setGeometry(band.left(), top, band.width(), said_h)
        self.meaning.setGeometry(band.left(), top + said_h + (gap if both else 0),
                                 band.width(), mean_h)
        if (size, said_size) != self.shown:
            # A style sheet on the labels themselves, because the app's own sheet sets every
            # widget's type size and colour and a setFont() is quietly overruled by it.
            self.shown = (size, said_size)
            self.meaning_px, self.said_px = size, said_size
            self.meaning.setStyleSheet(f"font-size:{size}px; color:{frame_colours()[1]}; background:transparent;")
            self.said.setStyleSheet(f"font-size:{said_size}px; color:{frame_colours()[2]}; "
                                    f"font-style:italic; background:transparent;")


@dataclass(frozen=True)
class Passage:
    key: str
    title: str
    ref: str               # "2:201", or "The Word of Purity"
    arabic: str
    said: str              # the transliteration
    cats: tuple = ()       # the du'a kinds it is filed under; a du'a can sit
                           # under more than one, and most of them do
    text: dict = field(default_factory=dict)      # language -> meaning
    trimmed: tuple = ()    # languages showing only the supplication, not the whole verse
    audio: str = ""        # a file under assets/audio, if there is a recording
    times: tuple = ()      # (start_ms, end_ms) per word of the Arabic
    estimated: bool = True  # whether those times were measured or worked out
    fact: dict = field(default_factory=dict)      # language -> one thing to know about it, for the 7"
    titles: dict = field(default_factory=dict)    # language -> which one it is, and its name
    refs: dict = field(default_factory=dict)      # language -> what it is called in that language
    lines: tuple[int, ...] = ()                   # how many words each line has in Story mode, where the break matters

    def word_at(self, seconds: float) -> int | None:
        """Which word is sounding, or None between words and after the last."""
        when = seconds * 1000.0
        for i, span in enumerate(self.times):
            if span[0] <= when < span[1]:
                return i
        return None

    def called(self, lang: str) -> tuple[str, str, str]:
        """Which one it is, its name and what it is called, in that language: "Fourth Kalima", "Tawheed", "The Word of Oneness".
        English where the file has no other. A du'a has a title alone."""
        which, _, name = self.title.partition(" · ")
        return (*self.titles.get(lang, (which, name)), self.refs.get(lang) or self.ref)

    def meaning(self, lang: str) -> str:
        """The meaning in that language, or in English if that is all there is.

        The du'as have five languages. Showing English to somebody who chose Hindi is not
        ideal, but it beats an empty half of the screen with no explanation.
        """
        got = self.text.get(lang, "")
        return got or self.text.get("en", "")

    def opening(self, words: int = 4) -> str:
        return " ".join(self.arabic.split()[:words])


class Passages:
    """One section read off the disk, and whether its words have been checked."""

    def __init__(self, assets: Path, section: str, folder: str = "duas",
                 private: Path | None = None):
        # The folder is separate from the section because content/duas already holds a
        # hadith.json -- the thirty-eight du'as lifted out of hadith, which is a build
        # intermediate and not a section of the mat. The sayings have a folder of their own.
        self.path = Path(assets) / "content" / folder / f"{section}.json"
        # Taken as an argument so a test can point it somewhere harmless rather than at the
        # home folder of whoever is running the tests.
        self.mine = (Path(private) if private is not None else PRIVATE) / folder / f"{section}.json"
        self.section = section
        self._items: list[Passage] | None = None
        self._reviewed = True

    @property
    def there(self) -> bool:
        return self.path.is_file()

    @property
    def reviewed(self) -> bool:
        self.items                       # reading the file is what settles this
        return self._reviewed

    @property
    def items(self) -> list[Passage]:
        if self._items is not None:
            return self._items
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._items = []
            return self._items
        # Either a plain list, or a wrapper that also says whether it has been checked.
        rows = raw if isinstance(raw, list) else raw.get("items", [])
        if isinstance(raw, dict):
            self._reviewed = bool(raw.get("reviewed", True))
        self._items = []
        for row in rows:
            if not isinstance(row, dict) or not row.get("arabic"):
                continue            # a half-copied file shows what it has, not an error screen
            self._items.append(Passage(
                key=str(row.get("key", "")),
                cats=tuple(str(c) for c in (row.get("cats") or [])),
                title=str(row.get("title", "")),
                ref=str(row.get("ref", "")),
                arabic=str(row["arabic"]),
                said=str(row.get("said", "")),
                text={k: str(v) for k, v in (row.get("text") or {}).items()},
                trimmed=tuple(row.get("trimmed") or ()),
                audio=str(row.get("audio", "")),
                # Only as many word times as there are words: a recording timed against an
                # older wording must not light a word that is no longer there.
                times=tuple(tuple(int(x) for x in pair)
                            for pair in (row.get("times") or [])
                            )[:len(str(row["arabic"]).split())],
                estimated=bool(row.get("estimated", True)),
                fact={k: str(v) for k, v in (row.get("fact") or {}).items()},
                titles={k: tuple(str(x) for x in v) for k, v in (row.get("titles") or {}).items() if len(v) == 2},
                refs={k: str(v) for k, v in (row.get("refs") or {}).items()},
                lines=tuple(int(n) for n in row.get("lines") or ()),
            ))
        self.lay_mine_over_it()
        return self._items

    def lay_mine_over_it(self) -> None:
        """Add this mat's own meanings to the bundled ones, matched by key.

        Only the meanings. The Arabic, the transliteration, the recording and the word times
        stay as they were shipped, whatever the private file says about them -- a translation
        is a thing to add, and the scripture it sits under is not.

        A key the bundled file has not got is ignored rather than added: these are meanings
        FOR the pieces on the mat, and a passage with a meaning and no Arabic would be a row
        that opens on nothing.
        """
        try:
            raw = json.loads(self.mine.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        rows = raw if isinstance(raw, list) else raw.get("items", [])
        extra = {str(r.get("key", "")): {k: str(v) for k, v in (r.get("text") or {}).items() if v}
                 for r in rows if isinstance(r, dict)}
        if not any(extra.values()):
            return
        self._items = [replace(item, text={**item.text, **extra[item.key]})
                       if extra.get(item.key) else item
                       for item in (self._items or [])]

    def languages(self) -> tuple:
        """Every language any passage in this section has a meaning in, in the app's order."""
        have = {lang for item in self.items for lang, text in item.text.items() if text}
        return tuple(lang for lang in ORDER if lang in have)

    def at(self, index: int) -> Passage | None:
        return self.items[index] if 0 <= index < len(self.items) else None


class PassageList(QtWidgets.QWidget):
    """The pieces in a section, one touchable row each."""

    chose = Signal(int)

    def __init__(self, window, passages: Passages, heading: str):
        super().__init__()
        self.win = window
        self.passages = passages
        self.heading_text = heading
        self.setObjectName("passageList")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(self.win.px(20), self.win.px(10), self.win.px(20), 0)
        self.title = QtWidgets.QLabel(heading)
        self.title.setObjectName("readerTitle")
        bar.addWidget(self.title)
        bar.addStretch(1)
        outer.addLayout(bar)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setObjectName("listScroll")      # so it gets the wide, touchable slider
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        self.rows = QtWidgets.QVBoxLayout(inner)
        self.rows.setContentsMargins(self.win.px(20), self.win.px(10),
                                     self.win.px(20), self.win.px(20))
        self.rows.setSpacing(self.win.px(10))
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll, 1)
        self.only = None            # a category name, or None for the whole section
        self.filled = None          # which filter the rows standing here were built for

    def showEvent(self, ev):
        self.fill()
        super().showEvent(ev)

    def show_only(self, cat: str | None, heading: str = "") -> None:
        """Narrow the list to one category, or widen it again with None.

        The row still carries its place in the WHOLE section, so opening one goes through the
        same door as before -- the filter changes what is listed, not what anything is called.
        """
        self.only = cat or None
        if heading:
            self.title.setText(heading)
        self.fill()

    def wanted(self) -> list[tuple[int, Passage]]:
        return [(i, item) for i, item in enumerate(self.passages.items)
                if self.only is None or self.only in item.cats]

    def fill(self) -> None:
        want = (self.only, len(self.passages.items))
        if self.filled == want:
            return
        self.filled = want
        while self.rows.count():
            old = self.rows.takeAt(0)
            if old.widget() is not None:
                old.widget().deleteLater()
        for i, item in self.wanted():
            self.rows.addWidget(self.row(i, item))
        self.rows.addStretch(1)

    def row(self, index: int, item: Passage) -> QtWidgets.QWidget:
        b = QtWidgets.QPushButton()
        b.setObjectName("surahRow")          # the same row as the surah list: one look, not two
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setMinimumHeight(self.win.px(96))
        b.clicked.connect(lambda _=False, n=index: self.chose.emit(n))

        lay = QtWidgets.QHBoxLayout(b)
        lay.setContentsMargins(self.win.px(16), self.win.px(8), self.win.px(16), self.win.px(8))
        lay.setSpacing(self.win.px(12))

        names = QtWidgets.QVBoxLayout()
        names.setSpacing(0)
        top = QtWidgets.QLabel(item.title)
        top.setObjectName("surahName")
        under = QtWidgets.QLabel(item.ref)
        under.setObjectName("surahMeaning")
        names.addWidget(top)
        names.addWidget(under)
        lay.addLayout(names, 1)

        arabic = QtWidgets.QLabel(item.opening())
        arabic.setObjectName("surahArabic")
        arabic.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(arabic)
        return b

    def to_the_top(self) -> None:
        self.fill()
        self.scroll.verticalScrollBar().setValue(0)

    def retitle(self) -> None:
        self.title.setText(self.heading_text)


class PassageReader(QtWidgets.QWidget):
    """One passage, whole: Arabic, how it is said, and what it means."""

    back = Signal()

    def __init__(self, window, passages: Passages):
        super().__init__()
        self.win = window
        self.passages = passages
        self.at = 0
        self.large = passages.section == KALIMA
        #: 3.12: the du'a and hadith pages wear the kalima's banner (Back far left in capitals,
        #: the play and the arrows the same size, the title in the middle); only the kalima has
        #: the picture frame behind its words.
        self.banner = passages.section in (KALIMA, "duas", "hadith")
        self.meaning_size = 0
        self.setObjectName("passageReader")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(self.win.px(16), self.win.px(8), self.win.px(16), self.win.px(16))
        outer.setSpacing(self.win.px(8))
        give_back = arrows_to_the_edge(outer, self.win.pack.rtl, self.win, 16)
        if self.banner:
            # BACK AS FAR TO ITS EDGE AS IT WILL GO. The arrows have the other edge (above), and
            # the page keeps what each of them gave up.
            left, top, right, bottom = outer.getContentsMargins()
            room = max(0, self.win.px(16) - edge_px(self.win))
            if self.win.pack.rtl:
                outer.setContentsMargins(left, top, right - room, bottom)
                give_back = (give_back[0], 0, room, 0)
            else:
                outer.setContentsMargins(left - room, top, right, bottom)
                give_back = (room, 0, give_back[2], 0)

        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(self.win.px(12))
        self.back_button = QtWidgets.QPushButton(
            self.win.t("corner.back").upper() if self.banner else self.win.t("corner.back_list"))
        self.back_button.setObjectName("readerBack" if self.banner else "backButton")
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self.back.emit)
        # CENTRED IN THE BAR AGAIN (3.00), like the Qur'an reader's. 2.99 top-aligned Back and the
        # arrows so that the bigger play button hung below them -- and Harry saw the play button
        # "sat further down compared to rest of banner": the Knowledge banners stood higher than
        # the Qur'an's. They are all lowered to the Qur'an's line now (render.balance), and
        # everything in this bar is centred on the play button as it is there.
        bar.addWidget(self.back_button)

        self.say_button = QtWidgets.QPushButton("" if self.banner else PLAY)
        self.say_button.setObjectName("reciteButton")
        self.say_button.setToolTip(self.win.t("quran.recite"))
        self.say_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.say_button.clicked.connect(self.toggle_saying)
        bar.addWidget(self.say_button)
        # NO PLAY BUTTON ON A HADITH (3.30). Harry: "in hadith pages and on the individual
        # hadith pages, remove the play button. its not required here." There is no hadith
        # recording, so it never played anything. The button is still made, hidden, so the bar
        # is measured the same way on every page that has one.
        if passages.section == "hadith":
            self.say_button.hide()

        self.title = QtWidgets.QLabel()
        # The du'a and hadith title is plain words on the page, in the theme's ink (3.12); the
        # kalima keeps its thin ring.
        self.title.setObjectName("readerTitle" if self.large else "passageTitle")
        self.bar = bar
        if self.banner:
            # THE TITLE IN THE MIDDLE OF THE BAR (3.00), with Back and play balanced by the arrows
            self.left_pad, self.right_pad = pads(bar)
            bar.addSpacerItem(self.left_pad)
            bar.addStretch(1)
            bar.addWidget(self.title, 0, Qt.AlignmentFlag.AlignVCenter)
            bar.addStretch(1)
            bar.addSpacerItem(self.right_pad)
        else:
            bar.addWidget(self.title)
            bar.addStretch(1)

        # The language buttons that sat here have gone, with the matching row on the Qur'an
        # screen. See the note on ReadingScreen: the mat asks for a language once, in Settings,
        # and three places to answer it meant a du'a could be read in a language the menu that
        # opened it was not written in.
        self.buttons: dict[str, QtWidgets.QPushButton] = {}

        # Pointing the way the reading goes: in Urdu and Arabic the pair mirrors to the
        # other side, so the heads turn with it. See ArrowButton in render.py.
        self.earlier = ArrowButton(False, self.win.pack.rtl)
        self.later = ArrowButton(True, self.win.pack.rtl)
        for b, forward in ((self.earlier, False), (self.later, True)):
            b.setObjectName("turnPage")
            b.clicked.connect(lambda _=False, f=forward: self.turn(f))
        self.where = QtWidgets.QLabel()
        self.where.setObjectName("readerWhere")
        bar.addWidget(self.earlier)
        bar.addWidget(self.where)
        bar.addWidget(self.later)
        # "1 of 6" has gone from the kalima: the arrows grey at either end and say the same.
        self.where.setVisible(not self.banner)
        outer.addLayout(bar)
        # TO THE EDGE, since 2.77 -- the same asking as the du'a and hadith boards, and the Qur'an
        # reader. The page keeps what the arrows gave up: see render.arrows_to_the_edge.
        body = QtWidgets.QVBoxLayout()
        body.setContentsMargins(*give_back)
        body.setSpacing(self.win.px(8))
        outer.addLayout(body, 1)

        if self.large:
            # The kalima's page is a frame with the words laid on it (2.99): KalimaFrame.
            self.frame = KalimaFrame(self.win)
            body.addWidget(self.frame, 1)
            self.arabic, self.said, self.meaning = (self.frame.arabic, self.frame.said,
                                                    self.frame.meaning)
        else:
            self.arabic = TextBox(Fonts.arabic(self.win.settings.arabic_font),
                                  ARABIC_FLOOR, ARABIC_CAP, rtl=True, by_word=True)
            self.arabic.scale = self.win.s
            self.arabic.grow = passages.section == "duas"      # not the hadith: not asked for
            body.addWidget(self.arabic, 3)
            self.body = body

            self.said = QtWidgets.QLabel()
            self.said.setObjectName("passageSaid")
            self.said.setWordWrap(True)
            self.said.setAlignment(Qt.AlignmentFlag.AlignCenter)
            body.addWidget(self.said, 0)

            self.meaning = QtWidgets.QLabel()
            self.meaning.setObjectName("passageMeaning")
            self.meaning.setWordWrap(True)
            self.meaning.setAlignment(Qt.AlignmentFlag.AlignCenter)
            body.addWidget(self.meaning, 2 if self.banner else 0)

        self.saying = False
        self.follow = QtCore.QTimer(self)
        self.follow.setInterval(50)
        self.follow.timeout.connect(self.tick)

        #: The kalima's alone: Story mode, and the 7" beside the page. See kalima_story.py.
        self.story = self.beside = None
        if self.large:
            from .kalima_story import KalimaStory, MenuWords
            self.beside = MenuWords(window)
            self.story = KalimaStory(self)

        outer.addSpacing(self.win.px(4))
        if self.banner:
            self.draw_say_mark()

    @property
    def aside(self) -> bool:
        """Whether the Arabic has this screen to itself, and what goes with it is on the 7"."""
        return self.large and getattr(self.win, "side", None) is not None

    def tell_the_small_screen(self) -> None:
        item = self.passages.at(self.at)
        if self.beside is None or item is None or not self.isVisible():
            return
        if not self.aside:
            return self.beside.give_back()
        lang = self.language()
        name, fact = item.called(lang or "ar")[1], item.fact.get(lang or "ar") or item.fact.get("en", "")
        if not lang:                    # Arabic only: its name and the thing to know, in Arabic, and no meaning
            self.beside.lend(name, "", fact, "", True)
        else:
            self.beside.lend(name, item.said, item.meaning(lang), fact, lang in RTL)

    # The kalima's bar is the Qur'an reader's, in size

    def match_buttons(self) -> None:
        """Back the arrows' size and the play button twice as tall, as on the Qur'an pages.
        Measured off the arrows once the stylesheet has laid them out, for the reason given on
        Reader.match_buttons: Back is a different length in every language."""
        if not self.banner:
            return
        arrow = self.earlier.size()
        if arrow.width() <= 0 or arrow.height() <= 0:
            return
        wide = max(arrow.width(), self.back_button.sizeHint().width())
        if self.back_button.size() != QtCore.QSize(wide, arrow.height()):
            self.back_button.setFixedSize(wide, arrow.height())
        # As tall as the arrows and Back, so the bar is the height of the one on the six kalima's
        # own page (Banner in render.py). Harry, 14 December 2026: "in the 6 kalima individual
        # screens, their own top banner is different to its parents banner, the buttons and
        # layout should be same size." It was 1.8 times the arrows, which made the whole bar
        # taller and pushed everything in it down.
        side = int(arrow.height() * KALIMA_PLAY_SHARE)
        if self.say_button.size() != QtCore.QSize(side, side):
            self.say_button.setFixedSize(side, side)
            self.draw_say_mark()
        balance(self.bar, self.left_pad, self.right_pad, [self.back_button, self.say_button],
                [self.earlier, self.later], self.back_button)

    def draw_say_mark(self) -> None:
        """The drawn play mark, or the stop square in the same ring, as on the Qur'an pages."""
        from .reading import RECITE_MARK
        from .theme import palette
        from .ui import play_icon
        side = max(self.win.px(30), int(self.say_button.height() * RECITE_MARK))
        held = self.saying and getattr(self.win.recitation, "held", False)
        pause = self.saying and not held and self.large
        stop = self.saying and not self.large
        icon = play_icon(side, palette().ink, stop=stop, pause=pause)
        self.say_button.setIcon(QtGui.QIcon(icon))
        self.say_button.setIconSize(icon.size())

    def showEvent(self, ev):
        super().showEvent(ev)
        if self.banner:
            self.match_buttons()
            QtCore.QTimer.singleShot(0, self.match_buttons)
            self.fit_the_meaning()
        if self.story is not None:
            self.tell_the_small_screen()
            self.story.look()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.banner:
            self.match_buttons()
            self.fit_the_meaning()
        if self.story is not None:
            QtCore.QTimer.singleShot(0, self.story.place)

    def fit_the_meaning(self) -> None:
        """The words in the band under the Arabic, as large as the band lets them be: measured,
        not guessed, because the longest kalima's translation at twice the old size would not
        fit. KalimaFrame does it, the transliteration and the translation as one block."""
        if self.large:
            self.frame.lay_out()
        elif self.banner:
            self.fit_the_words_on_the_page()

    def fit_the_words_on_the_page(self) -> None:
        """3.12. The du'a and hadith meaning as large as the page lets it be, not the one size it
        had: Harry, "its text is still small, it should use more of the screen". The hadith has
        no Arabic on the glass, so the words get the whole body; a du'a gives the Arabic the
        larger share and the words the rest. Measured, as the kalima's are."""
        px = self.win.px
        if not hasattr(self, "body"):
            return
        text = self.meaning.text()
        if not text or self.meaning.isHidden():
            return
        margins = self.body.contentsMargins()
        wide = max(1, self.width() - px(32) - margins.left() - margins.right())
        high = max(1, self.height() - self.bar_height() - px(64))
        share = 1.0 if self.arabic.isHidden() else 0.4
        room = int(high * share) - (0 if self.said.isHidden() else self.said.sizeHint().height())
        flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignCenter)
        size, floor, step = px(PAGE_MEANING_CAP_PX), px(PAGE_MEANING_FLOOR_PX), max(1, px(2))
        while size > floor:
            font = QtGui.QFont(self.meaning.font())
            font.setPixelSize(size)
            if QtGui.QFontMetrics(font).boundingRect(
                    QtCore.QRect(0, 0, wide, 10 ** 5), flags, text).height() <= room:
                break
            size -= step
        if size != self.meaning_size:
            self.meaning_size = size
            self.meaning.setStyleSheet(f"font-size:{size}px;")

    def bar_height(self) -> int:
        return self.bar.sizeHint().height() if self.bar is not None else 0

    @property
    def meaning_px(self) -> int:
        return self.frame.meaning_px if self.large else 0


    # Saying it aloud

    def can_say(self) -> bool:
        item = self.passages.at(self.at)
        return bool(item and item.audio and item.times
                    and self.win.recitation.available
                    and (self.win.assets / "audio" / item.audio).is_file())

    def toggle_saying(self) -> None:
        """The play button and the ring. On the kalima it is PLAY AND PAUSE, since 2.84, as the
        Qur'an's ring is: Harry, 12 December 2026, "it should act as play and pause, same as quran
        recitation". Playing, it holds the voice where it is; held, it lets it go from the same
        word; and anything else starts from the top. The du'a and hadith pages keep play and stop."""
        if not self.saying:
            return self.start_saying()
        if not self.large:
            return self.stop_saying()
        said = self.win.recitation
        if getattr(said, "held", False):
            said.carry_on()
        else:
            said.hold()
        self.draw_say_mark()
        self.say_button.setToolTip(self.win.t("quran.recite" if getattr(said, "held", False)
                                              else "quran.stop_reciting"))

    def hideEvent(self, ev):
        """LEAVING THE PAGE STOPS THE VOICE, since 2.84. Harry: "if another menu option is
        pressed, the audio should stop, at the moment it continues." Whatever the road out -- Back,
        another tile, the front door, a screen taking over -- the reader stops being visible, and
        that is the one thing they all have in common."""
        super().hideEvent(ev)
        if getattr(self, "saying", False):
            self.stop_saying()
        if getattr(self, "story", None) is not None:
            self.story.stop()
            self.beside.give_back()

    def start_saying(self) -> None:
        item = self.passages.at(self.at)
        if item is None or not self.can_say():
            return
        if not self.win.recitation.play(self.win.assets / "audio" / item.audio,
                                        Span(0.0, WHOLE)):
            return
        self.saying = True
        self.arabic.set_progress(None)
        if self.banner:
            self.draw_say_mark()
        else:
            self.say_button.setText(STOP)
        self.say_button.setToolTip(self.win.t("quran.stop_reciting"))
        self.follow.start()

    def stop_saying(self, keep_red: bool = False) -> None:
        self.follow.stop()
        self.saying = False
        self.win.recitation.stop()
        self.arabic.set_highlight(None)
        if keep_red:
            # Said to the end: the whole line stays red for a moment, as the Qur'an page does.
            self.arabic.set_progress((10 ** 6, 0))
            QtCore.QTimer.singleShot(RED_AFTER_THE_END, self.fade_the_red)
        else:
            self.arabic.set_progress(None)
        if self.banner:
            self.draw_say_mark()
        else:
            self.say_button.setText(PLAY)
        self.say_button.setToolTip(self.win.t("quran.recite"))

    def fade_the_red(self) -> None:
        if not self.saying:
            self.arabic.set_progress(None)

    def tick(self) -> None:
        """Light the word being said. One line of Arabic, so the line is always nought."""
        if not self.saying:
            return
        position = self.win.recitation.position()
        if position is None and not self.win.recitation.busy:
            return self.stop_saying(keep_red=True)
        if position is None:
            return
        item = self.passages.at(self.at)
        word = item.word_at(heard(position)) if item else None
        self.arabic.set_highlight(None if word is None else (0, word))
        if word is not None:
            # EVERY WORD SAID STAYS RED, as on the Qur'an pages (2.81): the line fills as it is
            # read, and goes white when it is stopped or said again.
            self.arabic.set_progress((0, word))

    def open(self, index: int) -> None:
        if getattr(self, "saying", False):
            self.stop_saying()
        self.at = max(0, min(index, len(self.passages.items) - 1))
        self.reload()

    def language(self) -> str:
        """Which meaning to show: the mat's language, English if this section has not got it,
        and "" -- no meaning at all -- when the mat is set to Arabic only.

        One setting decides it. There were three until 1.58: the language, a separate
        "translation beside Arabic", and a row of buttons on this very bar, all written to
        different places. See the note on DuaBoard.language(), which makes the same choice so
        a du'a reads the same on the board and on the page it opens.
        """
        from .ui import ARABIC_ONLY
        wanted = self.win.settings.lang or "en"
        if wanted == ARABIC_ONLY:
            return ""
        return wanted if wanted in self.passages.languages() else "en"

    def reload(self) -> None:
        item = self.passages.at(self.at)
        if item is None:
            self.title.setText("")
            self.arabic.set_lines([])
            self.said.setText("")
            self.meaning.setText("")
            self.say_where()
            return
        lang = self.language()
        if self.large:
            self.frame.show_page(self.at + 1)
        # Its name is the heading on the 7" when the words are there, so it is not said twice.
        which, name, ref = item.called(lang or "ar")
        self.title.setText(" · ".join(part for part in (which, "" if self.aside else name, ref) if part))
        # The sayings show no Arabic at all. Harry asked for the translation and the play
        # button and nothing else, and a reader that still opened on the Arabic would be the
        # one screen in the section that disagreed with the board in front of it. The Arabic
        # stays in hadith.json, because it is what the wording was checked against and what any
        # reviewer will read first; it is simply not on the glass.
        #
        # UNLESS the mat is set to Arabic only, where the translation is the thing not shown.
        # Hiding both would leave the hadith reader as an empty screen with a play button on
        # it -- the one place where "no Arabic" and "no meaning" meet, and the Arabic is what
        # that reader came for.
        sayings = self.passages.section == "hadith" and lang != ""
        self.arabic.set_lines([] if sayings else [item.arabic])
        self.arabic.setVisible(not sayings)
        # The du'as show no transliteration; the kalima still do. Same reader, different
        # sections, and the du'as are the ones where it appeared on some and not others.
        self.said.setText("" if self.passages.section in ("duas", "hadith") else item.said)
        self.said.setVisible(self.passages.section not in ("duas", "hadith"))
        self.meaning.setText(item.meaning(lang) if lang else "")
        self.meaning.setVisible(bool(lang))
        if self.large:
            self.frame.have_it_alone(self.aside)
            if self.aside:
                self.said.hide()
                self.meaning.hide()
        self.fit_the_meaning()
        rtl = lang in RTL
        self.meaning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meaning.setLayoutDirection(Qt.LayoutDirection.RightToLeft if rtl
                                        else Qt.LayoutDirection.LeftToRight)
        self.say_where()
        if self.story is not None:
            self.tell_the_small_screen()
            self.story.look()

    def turn(self, forward: bool) -> bool:
        """The next or previous passage. The ring button turns these as it turns pages."""
        wanted = self.at + (1 if forward else -1)
        if not 0 <= wanted < len(self.passages.items):
            return False
        self.at = wanted
        self.reload()
        if self.story is not None:
            self.story.turned()
        return True

    def say_where(self) -> None:
        total = max(1, len(self.passages.items))
        self.where.setText("" if self.banner else self.win.t("corner.item", at=self.at + 1, of=total))
        self.earlier.setEnabled(self.at > 0)
        self.later.setEnabled(self.at < len(self.passages.items) - 1)

    def follow_theme(self) -> None:
        self.arabic.update()
        if self.banner:
            self.draw_say_mark()


class ArchMenu(QtWidgets.QWidget):
    """A mosque whose arches are a menu, with the clock on its dome.

    The same drawing, the same clock, the same sun and moon and birds and stars as the front
    door -- because it is the same widget, pointed at a different folder. The six kalima are
    chosen by touching an arch, which is a better thing to reach for on a mat than a row of
    words, and it tells a child which of the six he is about to hear before he can read either
    language.

    The minaret glow is off here. On the main screen it means "no prayer is due just now";
    on a menu of things to read it would be saying something that is not about anything.
    """

    chose = Signal(int)        # which arch, counting from one
    leave = Signal()

    def __init__(self, window, folder: str, clock_font: str = ""):
        super().__init__()
        self.win = window
        self.setObjectName("archMenu")
        self.mosque = MosqueScreen(self.win.assets, clock_font, folder=folder, idle_glow=False)
        self.mosque.chosen.connect(self.picked)
        self.number_the_arches()

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(self.win.px(20), self.win.px(10), self.win.px(20), 0)
        # No bar of its own: the way home is in the banner above, so the mosque gets the
        # whole screen and lines up with the front door's.
        outer.addWidget(self.mosque, 1)

    def number_the_arches(self) -> None:
        """1 to 6 across the arches, the same in every language.

        Harry's drawing arrives with the arches empty, the way the prayer pages do, but for a
        different reason and with a different answer. There the words are Sunnah and Fardh and
        have to follow the mat's language; here they are numbers, and -- his call -- "1 to 10
        is universal regardless of language", so they are written in the interface face as the
        plain digits whatever the pack says. Nothing is looked up and nothing is translated.

        Still written by the app rather than drawn in, because that is what lets one builder
        handle this drawing and the five prayer pages, and because a number knocked out of the
        artwork cannot be moved if an arch ever does.
        """
        if not self.mosque.ready:
            return
        self.mosque.set_labels({a.prayer: ("", a.prayer) for a in self.mosque.arches},
                               Fonts.english_family)

    @property
    def ready(self) -> bool:
        return self.mosque.ready

    def picked(self, name: str) -> None:
        """The arches are named for their numbers, so the name is the number."""
        try:
            self.chose.emit(int(name))
        except ValueError:
            pass                    # a drawing whose arches are named something else

    def follow_clock(self, text: str, sun_up: bool, through: float) -> None:
        """Driven from the window's ten-second clock, the same one the front door uses."""
        self.mosque.set_time(text)
        self.mosque.set_sky(sun_up, through)

    # Nothing here starts or stops the birds: MosqueScreen already does that in its own
    # showEvent and hideEvent. Doing it again here looked like care and was dead code -- the
    # test passed just as happily with it deleted, which is how it was found.

    def retitle(self) -> None:
        pass
