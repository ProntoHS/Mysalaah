"""The five Knowledge topics: the pillars, the six articles of faith, Ramadan and fasting, the
Prophet's life and the 99 names.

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
from .render import (ArrowButton, Fonts, TextBox, arrows_to_the_edge, back_to_the_edge,
                     both_edges)

TOPICS = ("pillars", "iman", "fasting", "seerah", "names")
RTL = ("ur",)
ARABIC_FLOOR = 34
ARABIC_CAP = 120
BODY_BASE_PX = 30
BODY_TOP_PX = 62
BODY_SHARE = 0.5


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


class ScrollingPicture(QtWidgets.QScrollArea):
    """One tall picture, scrolled with the app's own scrollbar (2.85: the 99 names).

    The picture is 1920 wide and about 5000 tall, drawn for the theme and the language, and it is
    scaled to the width of the screen with its height following. Its look is the app's own
    scrollbar style (see QScrollArea#listScroll in ui.py), so it is the one scrollbar used
    everywhere. Nothing else on the page: the text is in the picture.
    """

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("listScroll")
        self.setWidgetResizable(False)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.label = QtWidgets.QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.setWidget(self.label)
        self.source = QtGui.QPixmap()
        self.path = ""

    def show_picture(self, path: Path) -> bool:
        pixmap = QtGui.QPixmap(str(path))
        self.path = str(path)
        self.source = pixmap
        self.verticalScrollBar().setValue(0)
        self.rescale()
        return not pixmap.isNull()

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


class TopicScreen(QtWidgets.QWidget):
    """One topic, a page at a time."""

    back = Signal()

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.topic = ""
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

        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(window.px(12))
        self.back_button = QtWidgets.QPushButton(window.t("corner.back").upper())
        self.back_button.setObjectName("readerBack")
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self.back.emit)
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
        outer.addLayout(body, 1)
        self.outer, self.body = outer, body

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
        self.fitted = FittedPicture(window)
        self.fitted.hide()
        outer.addWidget(self.fitted, 1)
        self.body_widgets = (self.head, self.arabic, self.how, self.words, self.grid_holder, self.ref)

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
        if self.topic not in TOPICS:
            return None
        i = TOPICS.index(self.topic) + (1 if forward else -1)
        return TOPICS[i] if 0 <= i < len(TOPICS) else None

    def turn(self, forward: bool) -> None:
        if not self.pages:
            return
        step = 1 if forward else -1
        if 0 <= self.at + step < len(self.pages):
            self.at += step
            self.show_page()
            return
        # off the end of this topic: the next topic from its first page, the one before it from
        # its last, and the menu when there is none before the first
        other = self.neighbour(forward)
        if other is not None:
            self.open(other, 0 if forward else 10 ** 6)
        elif not forward:
            self.back.emit()

    def show_page(self) -> None:
        if not self.data or not self.pages:
            return
        lang = self.lang()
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
        self.outer.setStretchFactor(self.body, 1)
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
        self.fit_the_words()

    def show_the_picture(self, lang: str) -> None:
        """One whole picture for the theme and the language, with no scrollbar."""
        for w in self.body_widgets:
            w.hide()
        self.board.hide()
        self.scroller.hide()
        self.outer.setStretchFactor(self.body, 0)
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
        self.outer.setStretchFactor(self.body, 0)
        path = picture_for(self.win.assets, self.data, self.win.settings.theme or "light", lang)
        self.scroller.show()
        if path is not None:
            self.scroller.show_picture(path)

    def show_the_board(self, lang: str) -> None:
        """One black page, no arrows: only Back is left on it."""
        for w in self.body_widgets:
            w.hide()
        self.scroller.hide()
        self.fitted.hide()
        self.outer.setStretchFactor(self.body, 0)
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

    def several(self, page: list[dict], lang: str) -> None:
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
        if self.board.isVisible() or self.earlier.isHidden():
            # No arrows on the pillars' board to match: Back is a button of its own size.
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

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.match_buttons()
        self.fit_the_words()
