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
from .render import ArrowButton, Fonts, TextBox, arrows_to_the_edge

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
        give_back = arrows_to_the_edge(outer, window.pack.rtl, window, 16)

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
        self.pages = pages_of(data)
        self.at = max(0, min(at, len(self.pages) - 1))
        self.show_page()
        return True

    def turn(self, forward: bool) -> None:
        if not self.pages:
            return
        step = 1 if forward else -1
        if not 0 <= self.at + step < len(self.pages):
            if not forward:
                self.back.emit()
            return
        self.at += step
        self.show_page()

    def show_page(self) -> None:
        if not self.data or not self.pages:
            return
        lang = self.lang()
        direction = Qt.LayoutDirection.RightToLeft if self.rtl_text() \
            else Qt.LayoutDirection.LeftToRight
        for w in (self.head, self.words, self.how, self.ref):
            w.setLayoutDirection(direction)
        self.title.setText(said(self.data.get("title", {}), lang))
        self.earlier.setEnabled(True)
        self.later.setEnabled(self.at < len(self.pages) - 1)
        self.where.setText(f"{self.at + 1} / {len(self.pages)}")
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
