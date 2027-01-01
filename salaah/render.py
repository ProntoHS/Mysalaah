"""Drawing the prayer screen: Arabic above English on the left, the posture figure on the right.

Text is drawn rather than baked into pictures, so it can be as large as the screen allows. Each
box picks the biggest font size that fits, never smaller than a size readable from standing.
"""
from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .theme import palette

# Smallest sizes we accept, as a fraction of screen height at 1080p. Below these, the text is
# split over more pages instead of shrunk. Arabic needs more height for its vowel marks.
MIN_ARABIC_PX = 46      # the size we would like to keep to
MIN_ENGLISH_PX = 30
MAX_ARABIC_PX = 340     # a single short line should fill its box
MAX_ENGLISH_PX = 64
FLOOR_PX = 20           # but a long surah is shown whole, however small that makes it


# Arabic faces the user can pick between, in the order they appear in Settings.
# key -> (font files, name shown on screen). All are SIL Open Font License 1.1.
FONTS = {
    "scheherazade": (("ScheherazadeNew-Bold.ttf", "ScheherazadeNew-Regular.ttf"), "Clear naskh"),
    "noto": (("NotoNaskhArabic-Regular.ttf",), "Noto naskh"),
    "amiri": (("Amiri-Regular.ttf",), "Traditional"),
}
DEFAULT_FONT = "scheherazade"

# Faces for scripts the system font cannot be relied on to have. Raspberry Pi OS ships none of
# Chinese, Devanagari or Bengali, so without these the words would come out as empty boxes --
# and only on the device, never on a desktop that happens to have the fonts.
# Each is cut down to only the characters it needs, which is why they are a few hundred
# kilobytes rather than the ten megabytes a whole CJK face would cost.
#
# BENGALI IS CUT TO THE WHOLE OF ITS BLOCK rather than to the characters in use, unlike the
# other two. It is an Indic script: its conjuncts are built by the font's own substitution
# rules out of letters that may not appear on screen themselves, so cutting to "the characters
# the words use" is cutting to the wrong set -- and the block entire costs 124 KB, which is
# cheaper than finding out the hard way which conjunct is missing. GSUB, GPOS and GDEF are
# kept for the same reason: without them the letters arrive but do not join up.
SCRIPT_FONTS = {
    "han": "NotoSansSC-Subset.ttf",
    "devanagari": "NotoSansDevanagari-Subset.ttf",
    "bengali": "NotoSansBengali-Subset.ttf",
}


#: How far the page arrows stand from the edge of the screen, in the mat's px, since 2.77.
#: Harry, 10 December 2026: "move <> button to right edge as possible". Not nothing: a button
#: with rounded corners laid flat against the glass looks cut off, and the banner's own corner
#: buttons are the only things on this mat that are meant to touch it.
#: 2.78: flush, then. Harry, 10 December: "move > button as far left as possible, there is still a
#: little gap" -- he meant the edge it stands on, which is the right in English and the left in
#: Urdu; read that way, and the 6 is gone.
ARROW_EDGE = 0


def edge_px(window) -> int:
    """ARROW_EDGE in real pixels. window.px never gives less than 1, so a flush edge has to be
    said as 0 here; px(0) is a one-pixel gap, which is what Harry could still see."""
    return window.px(ARROW_EDGE) if ARROW_EDGE else 0


def arrows_to_the_edge(outer, rtl: bool, window, room: int) -> tuple:
    """Take the page's margin on the arrows' side down to ARROW_EDGE, and say what to put back.

    [outer] is the page's layout and [room] the margin it was given, in px before scaling. The
    arrows are the last thing in the bar along the top, so the bar can only reach the edge if the
    page's own margin there goes -- and Qt will not take a negative margin on a child row to do
    it for one row alone (it clamps to nothing, found by trying). So the page gives its margin up
    and everything that is not the bar is handed back the difference: the tuple returned is the
    (left, top, right, bottom) of a layout to put those things in. In Urdu and Arabic the pair is
    at the left, and the margin that gives is the left one: Qt's margins are physical, so they do
    not swap with the layout.
    """
    give = max(0, window.px(room) - edge_px(window))
    left, top, right, bottom = outer.getContentsMargins()
    if rtl:
        outer.setContentsMargins(left - give, top, right, bottom)
        return (give, 0, 0, 0)
    outer.setContentsMargins(left, top, right - give, bottom)
    return (0, 0, give, 0)


def back_to_the_edge(outer, rtl: bool, window, room: int) -> tuple:
    """The same trick for Back, which is the FIRST thing in the bar: take the page's margin on
    Back's side down to the edge and say what to hand back to everything under the bar. Back is
    at the left, and at the right in Urdu and Arabic. Harry, 12 December 2026: "move back button
    far left as possible." The two tuples add, so a page that does both sums them."""
    give = max(0, window.px(room) - edge_px(window))
    left, top, right, bottom = outer.getContentsMargins()
    if rtl:
        outer.setContentsMargins(left, top, right - give, bottom)
        return (0, 0, give, 0)
    outer.setContentsMargins(left - give, top, right, bottom)
    return (give, 0, 0, 0)


def both_edges(a: tuple, b: tuple) -> tuple:
    return tuple(x + y for x, y in zip(a, b))


class ArrowButton(QtWidgets.QPushButton):
    """A square-shouldered chevron, drawn rather than typed.

    Every way-back and next on the mat used to be the character "‹" set in whatever face
    the pack is written in, and that is where it went wrong: a guillemet is punctuation, drawn
    small and light because it belongs beside words, so in a button the size of a thumb it
    came out as a speck in a slab. Harry: "the <> text is small where as the button its in is
    big, make both <> big white bold and use a more angular font".

    There is no angular face to reach for -- the mat falls back to whatever the Pi has -- so
    the chevron is two straight strokes meeting at a point, painted here. It is as big as we
    say it is at any screen size, it is the same shape in every language, and the weight is a
    number rather than whatever the font designer thought a quotation mark should weigh.

    The button itself is still a QPushButton with an objectName, so the box around it -- its
    colour, its corners, its pressed state -- is the stylesheet's business as it was before.
    """

    # Of the button's height: how tall the chevron stands, and how thick its strokes are.
    # The height is the A's cap height on the text-size control beside it, which is what
    # Harry asked them to match; the weight is measured to read as bold rather than drawn.
    TALL = 0.52
    WEIGHT = 0.11
    REACH = 0.42        # how far out the arms come, as a fraction of the chevron's height

    def __init__(self, forward: bool, rtl: bool = False, parent=None):
        super().__init__("", parent)
        # Which way the point faces. In Urdu and Arabic the pair swaps corners, so an arrow
        # that mirrored its position but not its head would point away from where it goes.
        self.points_left = forward == rtl
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def ink(self) -> QtGui.QColor:
        """White, and a dead grey when there is nothing that way.

        The same grey the stylesheet gives a disabled page arrow, so a button that is drawn
        here and a button that is drawn by Qt look alike when neither can be pressed.
        """
        return QtGui.QColor("white" if self.isEnabled() else "#555555")

    def paintEvent(self, event):
        super().paintEvent(event)       # the box, from the stylesheet
        tall = self.height() * self.TALL
        if tall < 4:
            return
        middle = QtCore.QPointF(self.width() / 2, self.height() / 2)
        reach = tall * self.REACH
        tip = middle.x() + (-reach / 2 if self.points_left else reach / 2)
        back = middle.x() + (reach / 2 if self.points_left else -reach / 2)
        path = QtGui.QPainterPath()
        path.moveTo(back, middle.y() - tall / 2)
        path.lineTo(tip, middle.y())
        path.lineTo(back, middle.y() + tall / 2)
        pen = QtGui.QPen(self.ink())
        pen.setWidthF(max(2.0, self.height() * self.WEIGHT))
        # Mitred and squared off: a round join rolls the point over into a blob at this
        # weight, which is the opposite of angular.
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(pen)
        painter.drawPath(path)


#: How much taller the play button is than the arrows: the Qur'an reader's bar is as tall as it.
RECITE_SHARE = 1.8


def pads(bar) -> tuple:
    """Two spacers for either side of a bar's title, which [balance] sets. Put them in the bar
    in this order: Back (and play), left pad, stretch, TITLE, stretch, right pad, the arrows."""
    left = QtWidgets.QSpacerItem(0, 0, QtWidgets.QSizePolicy.Policy.Fixed,
                                 QtWidgets.QSizePolicy.Policy.Minimum)
    right = QtWidgets.QSpacerItem(0, 0, QtWidgets.QSizePolicy.Policy.Fixed,
                                  QtWidgets.QSizePolicy.Policy.Minimum)
    return left, right


def balance(bar, left_pad, right_pad, left: list, right: list, back=None) -> None:
    """Two things a Knowledge bar is given, both asked of the sizes the buttons really have.

    THE TITLE IN THE MIDDLE OF THE BAR (3.00: "move the title in banner during knowledge options
    to the centre of the banner screen"), not in what is left between Back and the arrows:
    whichever side is narrower is padded to the width of the other. [left] and [right] are the
    widgets either side of the title; hidden ones take no room.

    THE BAR AS TALL AS THE QUR'AN READER'S. Its bar is as tall as its play button, 1.8 times the
    arrows, with Back, the title and the arrows centred in that, so they stand half the
    difference lower than on a bar of their own height. Harry, 15 December 2026: "the quran
    recitation banner sits slightly down so its play button fits nicely whereas the top banner
    during knowledge menu and 6 kalima menu sits slightly higher ... make banner placement
    similar to quran recitation." The pads are as tall as the play button would be, so the bar
    is, and everything in it is centred in the same room. [back] is the button whose height the
    arrows' is.
    """
    def room(widgets) -> int:
        shown = [w for w in widgets if not w.isHidden()]
        # Each widget costs one gap, so a side with none still counts the gaps round its pad.
        width = sum(max(w.width(), w.sizeHint().width()) if w.width() <= 1 else w.width()
                    for w in shown)
        return width + bar.spacing() * len(shown)

    a, b = room(left), room(right)
    tall = int((back.height() if back is not None else 0) * RECITE_SHARE)
    want = ((max(0, b - a), tall), (max(0, a - b), tall))
    have = tuple((p.sizeHint().width(), p.sizeHint().height()) for p in (left_pad, right_pad))
    if want != have:
        for pad, (width, high) in zip((left_pad, right_pad), want):
            pad.changeSize(width, high, QtWidgets.QSizePolicy.Policy.Fixed,
                           QtWidgets.QSizePolicy.Policy.Minimum)
        bar.invalidate()


def joined(text: str) -> str:
    """[text] for a label, with Urdu and Arabic given a face that can join their letters (3.62): the Latin face
    has some of Urdu's letters and not others, and a word drawn from two faces comes apart."""
    face = Fonts.arabic("noto")
    if not face or Fonts.for_panel(text) != face:
        return text
    return f'<span style="font-family:\'{face}\';">{text}</span>'


class Banner(QtWidgets.QWidget):
    """The bar along the top of a Knowledge page: Back at the far left, the title, and < > at the
    far right (2.87).

    The Five Pillars and the other topic screens have always built this inline. Harry, 12
    December 2026: "the wu'du section does not have a banner like 5 pillars, give it the same
    one." Wu'du's seven tiles and the six kalima are not topic screens -- one is a sheet of film
    and the other a picture -- so the bar is a widget of its own that they can both wear, with
    the same names the topic screen gives its parts (readerBack, readerTitle, turnPage) so the
    stylesheet that dresses one dresses the other.

    It does nothing by itself. Back and the two arrows are signals, and the page it sits on
    decides where they lead: that is how the six kalima's arrows can go to Wu'du and the
    pillars while Wu'du's earlier arrow goes out to the menu.
    """

    back = Signal()
    step = Signal(bool)         # True for >, False for <

    def __init__(self, window, title: str = ""):
        super().__init__()
        self.win = window
        self.setObjectName("knowledgeBanner")
        row = QtWidgets.QHBoxLayout(self)
        # Flush at both edges, as on the topic screens: Back at the far left, the arrows at the
        # far right (and the other way round in Urdu and Arabic, where the layout mirrors).
        row.setContentsMargins(edge_px(window), window.px(8), edge_px(window), 0)
        row.setSpacing(window.px(12))
        rtl = bool(window.pack.rtl)
        self.back_button = QtWidgets.QPushButton(window.t("corner.back").upper())
        self.back_button.setObjectName("readerBack")
        self.back_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back_button.clicked.connect(self.back.emit)
        row.addWidget(self.back_button)
        self.title = QtWidgets.QLabel(joined(title))
        self.title.setObjectName("readerTitle")
        # THE TITLE IN THE MIDDLE OF THE BAR (3.00): a stretch and a pad either side of it.
        self.left_pad, self.right_pad = pads(row)
        row.addSpacerItem(self.left_pad)
        row.addStretch(1)
        row.addWidget(self.title, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        row.addSpacerItem(self.right_pad)
        self.row = row
        self.earlier = ArrowButton(False, rtl)
        self.later = ArrowButton(True, rtl)
        for button, forward in ((self.earlier, False), (self.later, True)):
            button.setObjectName("turnPage")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _=False, f=forward: self.step.emit(f))
            row.addWidget(button)

    def set_title(self, text: str) -> None:
        self.title.setText(joined(text))

    def without_arrows(self) -> None:
        """A page with no slides of its own has nothing for < and > to walk (3.00): the six
        kalima's picture. They are taken off, and Back keeps the size it has beside them."""
        self.earlier.hide()
        self.later.hide()
        self.arrowless = True

    arrowless = False

    def match_buttons(self) -> None:
        """Back as tall as the arrows beside it, as on the topic screens."""
        if self.arrowless:
            # The size Back has beside the arrows, from the arrows' own hint though they are hidden
            arrow = self.earlier.sizeHint()
            size = QtCore.QSize(max(arrow.width(), self.back_button.sizeHint().width()), arrow.height())
            if self.back_button.size() != size:
                self.back_button.setFixedSize(size)
            balance(self.row, self.left_pad, self.right_pad, [self.back_button], [], self.back_button)
            return
        arrow = self.earlier.size()
        if arrow.width() <= 0 or arrow.height() <= 0:
            return
        wide = max(arrow.width(), self.back_button.sizeHint().width())
        if self.back_button.size() != QtCore.QSize(wide, arrow.height()):
            self.back_button.setFixedSize(wide, arrow.height())
        balance(self.row, self.left_pad, self.right_pad, [self.back_button],
                [self.earlier, self.later], self.back_button)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.match_buttons()
        QtCore.QTimer.singleShot(0, self.match_buttons)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.match_buttons()


class TextSize(QtWidgets.QWidget):
    """Three A's, each larger than the last. Touch one to set the text at that size.

    Used by the Qur'an and by the wu'du steps, which is why it lives here rather than in
    either of them. What the three sizes MEAN is each screen's own business -- the Qur'an
    fills a page and can take a half as big again twice over, the wu'du steps have a fixed
    panel and a paragraph that has to stay in it -- so the multipliers belong there and only
    the control is shared.

    Drawn rather than pictured. Harry sent it as three screenshots -- small chosen, middle
    chosen, large chosen -- and three pictures would be three files that do not know what size
    the screen is, do not turn over with the theme, and would need a fourth and a fifth if the
    row ever grew. It is three rounded squares and a letter, so it is drawn, the way the
    settings cog on the banner is. The shape, the proportions and the red are measured off his
    drawing: boxes 123, 140 and 156 wide standing on one line, and #DC1824 on the chosen one.

    The letter in each box is drawn at the size that box stands for, which is the whole point
    of the control -- the buttons are a picture of what they do.
    """

    chose = Signal(int)

    CHOSEN = QtGui.QColor("#DC1824")      # off Harry's drawing
    RESTING = QtGui.QColor("#565656")
    WIDTHS = (0.79, 0.90, 1.0)            # of the tallest box, as he drew them
    HEIGHTS = (0.58, 0.79, 1.0)
    GAP = 0.09                            # of the tallest box
    TALL = 52                             # the largest box at 1080p, if nobody says otherwise

    def __init__(self, window, at: int = 0, tall: int = 0):
        super().__init__()
        self.win = window
        self.at = at
        # How big the largest of the three is, at 1080p. The two screens that use this row
        # want different answers: beside the wu'du arrows, which are big square buttons, the
        # row was a trinket, so it stands as tall as they do; on the reading bar it is a
        # little larger than it was and no more, because the bar it sits in is a bar.
        self.tall = int(tall) or self.TALL
        self.pressed: int | None = None
        self.setObjectName("textSize")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Fixed, and sized here rather than left to the layout. A row with a stretch in it
        # gives a widget whatever is left over, which for this one was a sliver of the first
        # box and two slivers of the others -- the boxes are drawn to a proportion, so being
        # handed the wrong shape does not shrink them, it clips them.
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self) -> QtCore.QSize:
        tall = self.win.px(self.tall)
        wide = sum(int(tall * w) for w in self.WIDTHS) + int(tall * self.GAP) * 2
        return QtCore.QSize(wide, tall)

    def stand_as_tall_as(self, tall: int) -> None:
        """Make the largest of the three [tall] pixels high, measured on the screen.

        In screen pixels, not 1080p ones, because what it is being matched to is a button
        whose height the stylesheet works out -- asking the button is the only way to be the
        same size as it, and it is asked again after every resize.
        """
        tall = int(tall)
        if tall > 0 and tall != self.height():
            self.tall = max(1, round(tall / max(0.01, getattr(self.win, "s", 1.0))))
            self.setFixedSize(self.sizeHint())

    def boxes(self) -> list[QtCore.QRectF]:
        """Where the three sit: bottom-aligned on one line, growing to the right."""
        tall = self.height()
        gap = tall * self.GAP
        wide = sum(tall * w for w in self.WIDTHS) + gap * 2
        x = (self.width() - wide) / 2
        out = []
        for w, h in zip(self.WIDTHS, self.HEIGHTS):
            box = QtCore.QRectF(x, self.height() - tall * h, tall * w, tall * h)
            out.append(box)
            x += box.width() + gap
        return out

    def set_at(self, at: int) -> None:
        if at != self.at:
            self.at = at
            self.update()

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for i, box in enumerate(self.boxes()):
            colour = QtGui.QColor(self.CHOSEN if i == self.at else self.RESTING)
            if i == self.pressed:
                colour = colour.lighter(130)
            painter.setBrush(colour)
            painter.drawRoundedRect(box, box.width() * 0.14, box.width() * 0.14)
            font = QtGui.QFont(Fonts.english_family)
            font.setWeight(QtGui.QFont.Weight(700))
            font.setPixelSize(max(8, int(box.height() * 0.58)))
            painter.setFont(font)
            painter.setPen(QtGui.QColor("white"))
            painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), "A")
            painter.setPen(Qt.PenStyle.NoPen)

    def which(self, point: QtCore.QPointF) -> int | None:
        for i, box in enumerate(self.boxes()):
            if box.contains(point):
                return i
        return None

    def mousePressEvent(self, event):
        self.pressed = self.which(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        was, self.pressed = self.pressed, None
        self.update()
        here = self.which(event.position())
        if here is not None and here == was:
            self.set_at(here)
            self.chose.emit(here)


class ColumnChoice(QtWidgets.QWidget):
    """Three columns, two, or one. Touch one to set how the list of surahs is laid out.

    Harry drew these as three SVGs and the shapes here are measured off them -- the columns,
    their corner radius, the three lines across each one and their thickness, all read out of
    his files and expressed as proportions of a 256 square so they hold at any size.

    DRAWN RATHER THAN SHIPPED AS THE SVGs HE SENT, for the same reasons TextSize above is
    drawn rather than pictured: a file does not know how big the screen is, does not turn over
    when the mat goes from dark to light, and three of them would be three more things in the
    release that have to agree with each other. These are nine rectangles and nine lines.

    It follows TextSize because it IS the same control in a different costume -- a row of three
    that makes the words bigger -- so it uses the same red for the chosen one, the same grey
    for the others, the same lighten on press. A child who has used the three A's on the
    reading page has already learned this one.

    Left to right is fewest words per line to most, which is smallest text to largest: the same
    direction the three A's grow in, so the two rows do not contradict each other.
    """

    chose = Signal(int)

    CHOSEN = TextSize.CHOSEN
    RESTING = TextSize.RESTING
    GAP = 0.16                  # of one icon's width
    TALL = 52                   # the icons' height at 1080p, if nobody says otherwise

    #: (columns, bar width, corner radius, line inset, line thickness) as proportions of the
    #: 256 square Harry drew in. The columns stand 28..228 in every one of the three, so they
    #: are all the same height and only the number and the width of them changes.
    SHAPES = (
        (3, 62 / 256, 12 / 256, 15 / 256, 10 / 256),
        (2, 86 / 256, 14 / 256, 19 / 256, 12 / 256),
        (1, 140 / 256, 16 / 256, 24 / 256, 14 / 256),
    )
    TOP, BOTTOM = 28 / 256, 228 / 256
    LINES = (78 / 256, 128 / 256, 178 / 256)
    SPREAD = 220 / 256          # the three-column drawing is the widest; all are centred

    def __init__(self, window, columns: int = 3, tall: int = 0):
        super().__init__()
        self.win = window
        self.columns = columns
        self.tall = int(tall) or self.TALL
        self.pressed: int | None = None
        self.setObjectName("columnChoice")
        # Nothing behind the icons but the page. Without this the widget paints its palette
        # colour first, which on the dark theme is a pale slab under three dark drawings.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedSize(self.sizeHint())

    def one_wide(self) -> float:
        """How wide a single icon is. His drawings are square, so: as tall as they stand."""
        return self.win.px(self.tall)

    def sizeHint(self) -> QtCore.QSize:
        one = self.one_wide()
        return QtCore.QSize(int(one * 3 + one * self.GAP * 2), int(self.win.px(self.tall)))

    def set_columns(self, columns: int) -> None:
        if columns != self.columns:
            self.columns = columns
            self.update()

    def boxes(self) -> list[QtCore.QRectF]:
        one = self.one_wide()
        gap = one * self.GAP
        wide = one * 3 + gap * 2
        x = (self.width() - wide) / 2
        out = []
        for _ in self.SHAPES:
            out.append(QtCore.QRectF(x, 0, one, self.height()))
            x += one + gap
        return out

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for i, (box, shape) in enumerate(zip(self.boxes(), self.SHAPES)):
            columns, bar_w, radius, inset, weight = shape
            colour = QtGui.QColor(self.CHOSEN if columns == self.columns else self.RESTING)
            if i == self.pressed:
                colour = colour.lighter(130)
            unit = min(box.width(), box.height())
            top = box.top() + box.height() * self.TOP
            tall = box.height() * (self.BOTTOM - self.TOP)
            wide = unit * bar_w
            # The columns sit on one line and are centred as a group, exactly as he drew them.
            spread = unit * self.SPREAD
            left = box.center().x() - spread / 2
            step = (spread - wide) / (columns - 1) if columns > 1 else 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            for n in range(columns):
                x = left + step * n if columns > 1 else box.center().x() - wide / 2
                painter.drawRoundedRect(QtCore.QRectF(x, top, wide, tall),
                                        unit * radius, unit * radius)
            pen = QtGui.QPen(QtGui.QColor("white"))
            pen.setWidthF(max(1.0, unit * weight))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for n in range(columns):
                x = left + step * n if columns > 1 else box.center().x() - wide / 2
                for line in self.LINES:
                    y = box.top() + box.height() * line
                    painter.drawLine(QtCore.QPointF(x + unit * inset, y),
                                     QtCore.QPointF(x + wide - unit * inset, y))

    def which(self, point: QtCore.QPointF) -> int | None:
        for i, box in enumerate(self.boxes()):
            if box.contains(point):
                return i
        return None

    def mousePressEvent(self, event):
        self.pressed = self.which(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        was, self.pressed = self.pressed, None
        self.update()
        here = self.which(event.position())
        if here is not None and here == was:
            columns = self.SHAPES[here][0]
            self.set_columns(columns)
            self.chose.emit(columns)


class Fonts:
    """Loads the bundled Arabic faces. Falls back to whatever the system has."""

    families: dict[str, str] = {}
    scripts: dict[str, str] = {}
    english_family = ""

    @classmethod
    def load(cls, assets: Path) -> None:
        for key, (files, _) in FONTS.items():
            for name in files:
                path = assets / "fonts" / name
                if not path.is_file():
                    continue
                fid = QtGui.QFontDatabase.addApplicationFont(str(path))
                families = QtGui.QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
                if families and key not in cls.families:
                    cls.families[key] = families[0]
        for key, name in SCRIPT_FONTS.items():
            path = assets / "fonts" / name
            if not path.is_file():
                continue
            fid = QtGui.QFontDatabase.addApplicationFont(str(path))
            families = QtGui.QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
            if families:
                cls.scripts[key] = families[0]
        cls.english_family = QtWidgets.QApplication.font().family()

    @classmethod
    def arabic(cls, key: str = DEFAULT_FONT) -> str:
        return cls.families.get(key) or cls.families.get(DEFAULT_FONT) or "serif"

    @classmethod
    def for_panel(cls, text: str) -> str:
        """``for_text``, for a game's panel, where Urdu has to be given a face that can join its
        letters (3.25). The Latin face has some of them and not others, and a word put together a
        letter at a time from two faces comes apart. Not folded into ``for_text``: the Arabic face
        is taller, and it made the Urdu Settings page scroll."""
        if any("\u0600" <= ch <= "\u06ff" and ch.isalpha() for ch in text):
            return cls.arabic("noto")
        return cls.for_text(text)

    @classmethod
    def for_text(cls, text: str) -> str:
        """The face to write this text in.

        Chosen from the letters themselves rather than from the language, so a translation added
        later gets the right face without anything here being changed, and so a bundled face is
        only used where the system one would have failed.

        BY WEIGHT, NOT BY FIRST MATCH. The Indic scripts share their punctuation: Bengali ends
        a sentence with U+0964 DEVANAGARI DANDA, which lives in the Devanagari block and is the
        right character to use. Taking the first script seen therefore sent a screenful of
        Bengali to the Devanagari face on the strength of one full stop -- and silently, because
        Qt substitutes a face that has the glyphs rather than drawing boxes, so it looked right
        in a test and would have come out wrong on a mat with no Bengali font of its own.
        Counting cannot be fooled that way: fifty-five Bengali letters outvote one danda.
        """
        counts = {
            "han": sum(1 for ch in text if is_han(ch)),
            "devanagari": sum(1 for ch in text if "ऀ" <= ch <= "ॿ"),
            "bengali": sum(1 for ch in text if "ঀ" <= ch <= "৿"),
        }
        script, how_many = max(counts.items(), key=lambda pair: pair[1])
        if how_many:
            return cls.scripts.get(script) or cls.english_family
        return cls.english_family


LINE_GAP = 0.30   # space between lines, as a share of the font size


def fit_size(lines: list[str], width: int, height: int, family: str, low: int, high: int,
             spacing: float = LINE_GAP, weight: int = 400) -> tuple[int, int]:
    """Largest font size at which [lines] fit in the box, and the height they then take.
    Returns [low] even if that doesn't fit, so text is never shrunk past readable."""
    best = low
    best_h = _height(lines, width, family, low, spacing, weight)
    lo, hi = low, high
    while lo <= hi:
        mid = (lo + hi) // 2
        h = _height(lines, width, family, mid, spacing, weight)
        if h <= height:
            best, best_h, lo = mid, h, mid + 1
        else:
            hi = mid - 1
    return best, best_h


def line_heights(lines: list[str], width: int, family: str, px: int, weight: int = 400) -> list[int]:
    font = QtGui.QFont(family)
    font.setPixelSize(px)
    font.setWeight(QtGui.QFont.Weight(weight))
    fm = QtGui.QFontMetrics(font)
    flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft)
    out = []
    for line in lines:
        r = fm.boundingRect(QtCore.QRect(0, 0, width, 10_000), flags, line)
        out.append(max(r.height(), fm.height()))
    return out


def _height(lines: list[str], width: int, family: str, px: int, spacing: float = LINE_GAP,
            weight: int = 400) -> int:
    """Exactly what TextBox.paintEvent will take up: the lines plus the gaps between them."""
    heights = line_heights(lines, width, family, px, weight)
    if not heights:
        return 0
    return sum(heights) + int(px * spacing) * (len(heights) - 1)


@dataclass
class PlacedWord:
    text: str
    line: int
    x: int
    y: int
    width: int
    height: int


LEADING = 0.80     # the closest the lines may ever be drawn, as a share of the font's line box
INK_ROOM = 0.08    # and always this much of the line box clear of the tallest letters
MEASURE_PX = 120   # the size the letters are measured at; the proportion holds at any size

_ink_share: dict[tuple, float] = {}


def ink_share(lines: list[str], family: str, weight: int) -> float:
    """How much of its own line box this text's letters actually use, at the most.

    A font's line height leaves room for every mark it could ever draw, not the marks this text
    really has. Scheherazade reserves about a third more than these verses need, which on a
    seven-line screen is a third of the height given over to nothing, and the words are fitted
    to the room left. Amiri uses nearly all of its line box, and Al-Fatiha in Amiri genuinely
    needs it. So the room is measured from the text and the font in hand rather than assumed,
    and the lines are only ever closed up as far as the letters allow.
    """
    key = (family, weight, tuple(lines))
    if key not in _ink_share:
        font = QtGui.QFont(family)
        font.setPixelSize(MEASURE_PX)
        font.setWeight(QtGui.QFont.Weight(weight))
        fm = QtGui.QFontMetrics(font)
        box = fm.height() or 1
        tallest = 0
        for line in lines:
            for word in line.split():
                tallest = max(tallest, fm.tightBoundingRect(word).height())
        if len(_ink_share) > 64:                    # a page's worth is plenty to remember
            _ink_share.clear()
        _ink_share[key] = tallest / box
    return _ink_share[key]


def line_box(lines: list[str], family: str, weight: int, fm) -> int:
    """How tall to make each line: as close as these particular letters allow, and never
    further apart than the font itself asks for."""
    share = min(1.0, max(LEADING, ink_share(lines, family, weight) + INK_ROOM))
    return max(1, int(fm.height() * share))


def is_han(ch: str) -> bool:
    """A Chinese character (or Japanese kanji): the ranges that are written without spaces."""
    return ("㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿"
            or "　" <= ch <= "〿")          # and the CJK punctuation with them


def wrappable(text: str) -> list[tuple[str, bool]]:
    """The pieces a line may be broken between, each with whether a space goes before it.

    Words, for a language that writes them with spaces. Chinese does not: a whole verse arrives
    as one long run, and as a single word it would neither wrap - so it ran off the side of the
    column - nor light up a piece at a time with the voice. A run of Han characters is therefore
    broken into its characters, with no space between them, which is where Chinese breaks its
    lines anyway.
    """
    pieces: list[tuple[str, bool]] = []
    gap_next = False
    for word in text.split():
        if any(is_han(ch) for ch in word):
            for ch in word:
                pieces.append((ch, gap_next))
                gap_next = False
        else:
            pieces.append((word, gap_next))
        gap_next = True
    if pieces:
        pieces[0] = (pieces[0][0], False)
    return pieces


def lay_out_words(lines: list[str], width: int, family: str, px: int, weight: int,
                  rtl: bool, gap_share: float = LINE_GAP) -> tuple[list[PlacedWord], int]:
    """Places every word, wrapping each line. Words are drawn one at a time so the one being
    recited can be shown in red; Arabic shapes within a word, so this does not break the script.
    Returns the words and the total height."""
    font = QtGui.QFont(family)
    font.setPixelSize(px)
    font.setWeight(QtGui.QFont.Weight(weight))
    fm = QtGui.QFontMetrics(font)
    space = fm.horizontalAdvance(" ")
    line_h = line_box(lines, family, weight, fm)
    gap = int(px * gap_share)

    placed: list[PlacedWord] = []
    row = 0
    y = 0
    for index, text in enumerate(lines):
        words = wrappable(text)
        if not words:
            continue
        used = 0
        rowed: list[list[tuple[str, int, int]]] = [[]]
        for word, spaced in words:
            w = fm.horizontalAdvance(word)
            before = space if spaced else 0
            need = w if not rowed[-1] else used + before + w
            if rowed[-1] and need > width:
                rowed.append([(word, w, 0)])        # first of a line: no space in front of it
                used = w
            else:
                rowed[-1].append((word, w, before))
                used = need
        for chunk in rowed:
            if rtl:
                # Arabic reads right to left, so the first word of the line sits at the right
                # edge. A space belongs between a word and the one before it, so it is taken off
                # before the word that follows it, never after the word that precedes it.
                x = width
                for n, (word, w, before) in enumerate(chunk):
                    if n:
                        x -= before
                    x -= w
                    placed.append(PlacedWord(word, index, x, y, w, line_h))
            else:
                x = 0
                for word, w, before in chunk:
                    x += before
                    placed.append(PlacedWord(word, index, x, y, w, line_h))
                    x += w
            y += line_h + gap
            row += 1
    height = max(0, y - gap)
    return placed, height


def centre_lines(placed: list[PlacedWord], width: int) -> list[PlacedWord]:
    """Each drawn line moved to the middle of [width], keeping its words' order and spacing.

    2.74, for the prayer screen. Harry, 9 December 2026: "try centering text on screen when
    possible, both screens words should be like pages of a book on either side, centered and
    equal distance." A line is the words that share a y -- wrapping is untouched, only where
    each finished line sits across the column moves.
    """
    lines: dict[int, list[PlacedWord]] = {}
    for word in placed:
        lines.setdefault(word.y, []).append(word)
    out = []
    for word in placed:
        row = lines[word.y]
        left = min(w.x for w in row)
        right = max(w.x + w.width for w in row)
        shift = (width - (right - left)) // 2 - left
        out.append(PlacedWord(word.text, word.line, word.x + shift, word.y, word.width,
                              word.height))
    return out


class TextBox(QtWidgets.QWidget):
    """Draws a few lines of text, as large as will fit, centred in the box."""

    #: Whether the word being said is drawn bigger and bolder (3.22).
    grow = False

    def __init__(self, family: str, min_px: int, max_px: int, rtl: bool = False, weight: int = 400,
                 slack: float = 0.88, by_word: bool = False, gap: float = LINE_GAP,
                 one_line: bool = False):
        super().__init__()
        self.SLACK = slack
        self.gap = gap
        self.one_line = one_line        # never wrap: shrink until each line fits across the box
        self.family = family
        self.min_px = min_px
        self.max_px = max_px
        self.rtl = rtl
        self.weight = weight
        self.by_word = by_word          # lay out word by word, so one can be highlighted
        #: Every line centred across the box, not only a lone one -- see centre_lines. Off by
        #: default; the prayer screen turns it on. 2.74.
        self.centred = False
        self.highlight: tuple[int, int] | None = None   # (line, word being recited)
        #: The furthest word recited so far, (line, word), counted inclusively. Every word up to
        #: it stays lit, so a page turns red as it is read. None: no trail (every screen but the
        #: Qur'an reader, which sets it). 2.81
        self.progress: tuple[int, int] | None = None
        self.highlight_color: str | None = None   # None: the theme's red
        #: None: the theme's ink. Set where the Arabic is drawn on a page that has its own
        #: paper whatever the theme (2.99: the six kalima's cream frames).
        self.ink_color: str | None = None
        self.lines: list[str] = []
        self.scale = 1.0
        # Normally the box picks the biggest size its text will fit at. Pinning overrides that,
        # for when something outside the box has to agree with it: two boxes side by side that
        # would otherwise be set at different sizes and read as two different voices.
        self.pinned: int | None = None
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

    def pin(self, px: int | None) -> None:
        """Draw at exactly this size, or None to go back to filling the box."""
        if px != self.pinned:
            self.pinned = px
            self.update()

    def height_at(self, px: int) -> int:
        """The height the text would take at that size, laid out across this box's width."""
        return self.measure(self.lines, px) if self.lines else 0

    def set_family(self, family: str) -> None:
        if family != self.family:
            self.family = family
            self.update()

    def set_lines(self, lines: list[str]) -> None:
        self.lines = [x for x in lines if x]
        self.highlight = None
        self.progress = None
        self.update()

    def set_highlight(self, where: tuple[int, int] | None) -> None:
        if where != self.highlight:
            self.highlight = where
            self.update()

    def set_progress(self, where: tuple[int, int] | None) -> None:
        if where != self.progress:
            self.progress = where
            self.update()

    SLACK = 0.88   # never fill the box right to its edge; set per box below

    def measure(self, lines: list[str], px: int) -> int:
        """The height these lines will take when drawn, the same way paintEvent draws them."""
        if self.by_word:
            return lay_out_words(lines, self.width(), self.family, px, self.weight, self.rtl,
                                 self.gap)[1]
        return _height(lines, self.width(), self.family, px, self.gap, self.weight)

    def measure_as_lines(self, lines: list[str], px: int) -> int:
        """The height by the line-at-a-time reckoning, whatever this box draws with.

        Laying out word by word packs text about a sixth tighter than laying out whole lines,
        so turning on by_word would silently fit more verses on a page -- Al-Baqarah went from
        23 pages to 19 the moment the Qur'an reader could light a word. Where a page breaks
        should not depend on whether a word can be lit, so the page-breaking asks for this
        measure and gets the same answer it always did. Drawing then takes a little less room
        than was set aside for it, which is the safe way round."""
        return _height(lines, self.width(), self.family, px, self.gap, self.weight)

    def fits(self, lines: list[str]) -> bool:
        """Would these lines fit in the box at the smallest size we allow, with room to spare?"""
        lines = [x for x in lines if x]
        if not lines or self.width() < 50 or self.height() < 50:
            return True
        return self.measure(lines, int(self.min_px * self.scale)) <= self.height() * self.SLACK

    def unwrapped_size(self) -> int:
        """The biggest size at which every line still fits across the box on its own."""
        low, high = int(FLOOR_PX * self.scale), int(self.max_px * self.scale)
        room = self.width() * 0.97          # a little spare, as words are laid out one by one
        best = low
        while low <= high:
            mid = (low + high) // 2
            font = QtGui.QFont(self.family)
            font.setPixelSize(mid)
            font.setWeight(QtGui.QFont.Weight(self.weight))
            fm = QtGui.QFontMetrics(font)
            if max(fm.horizontalAdvance(line) for line in self.lines) <= room:
                best, low = mid, mid + 1
            else:
                high = mid - 1
        return best

    def fitted_size(self) -> int:
        if not self.lines:
            return 0
        if self.pinned:
            return self.pinned
        if self.one_line:
            return min(self._fitted_size(), self.unwrapped_size())
        return self._fitted_size()

    def _fitted_size(self) -> int:
        if not self.by_word:
            px, _ = fit_size(self.lines, self.width(), int(self.height() * self.SLACK), self.family,
                             int(self.min_px * self.scale), int(self.max_px * self.scale),
                             weight=self.weight)
            return px
        room = int(self.height() * self.SLACK)
        low, high = int(FLOOR_PX * self.scale), int(self.max_px * self.scale)
        best = low
        while low <= high:
            mid = (low + high) // 2
            if self.measure(self.lines, mid) <= room:
                best, low = mid, mid + 1
            else:
                high = mid - 1
        return best

    def paintEvent(self, _):
        if not self.lines:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        px = self.fitted_size()
        font = QtGui.QFont(self.family)
        font.setPixelSize(px)
        font.setWeight(QtGui.QFont.Weight(self.weight))
        p.setFont(font)
        ink = QtGui.QColor(self.ink_color or palette().ink)
        lit_ink = QtGui.QColor(self.highlight_color or palette().highlight)
        p.setPen(ink)

        if self.by_word:
            placed, total = lay_out_words(self.lines, self.width(), self.family, px, self.weight,
                                          self.rtl, self.gap)
            top = max(0, (self.height() - total) // 2)
            if self.centred and placed:
                placed = centre_lines(placed, self.width())
            elif self.one_line and placed:           # a line on its own sits in the middle
                left = min(w.x for w in placed)
                right = max(w.x + w.width for w in placed)
                shift = (self.width() - (right - left)) // 2 - left
                placed = [PlacedWord(w.text, w.line, w.x + shift, w.y, w.width, w.height) for w in placed]
            # Each word is drawn on its own, so punctuation at its end (the Arabic comma in the
            # tahlil) takes its side from the painter: right to left for Arabic.
            p.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.rtl
                                 else Qt.LayoutDirection.LeftToRight)
            counts: dict[int, int] = {}
            for word in placed:
                n = counts.get(word.line, 0)
                counts[word.line] = n + 1
                lit = self.highlight == (word.line, n) or (
                    self.progress is not None and (word.line, n) <= self.progress)
                p.setPen(lit_ink if lit else ink)
                box = QtCore.QRect(word.x, top + word.y, word.width + 2, word.height)
                if self.grow and self.highlight == (word.line, n):
                    # THE ARABIC WORD WHOSE TURN IT IS (3.22: the du'as and the kalima too), as on
                    # the Qur'an pages: bigger and bolder, centred on the place it has.
                    big = ParallelText.current_font(ParallelText, font)
                    wide = QtGui.QFontMetrics(big).horizontalAdvance(word.text) + 4
                    box = QtCore.QRect(box.center().x() - wide // 2, box.y(), wide, box.height())
                    p.setFont(big)
                    p.drawText(box, NO_CLIP | int(Qt.AlignmentFlag.AlignHCenter)
                               | int(Qt.AlignmentFlag.AlignVCenter)
                               | int(Qt.TextFlag.TextDontClip), word.text)
                    p.setFont(font)
                else:
                    p.drawText(box, NO_CLIP | int(Qt.AlignmentFlag.AlignLeft)
                               | int(Qt.AlignmentFlag.AlignVCenter), word.text)
            return
        if self.one_line:               # a line on its own reads best in the middle of the box
            flags = NO_CLIP | int(Qt.AlignmentFlag.AlignHCenter)
        else:
            flags = NO_CLIP | int(Qt.TextFlag.TextWordWrap) | int(
                Qt.AlignmentFlag.AlignRight if self.rtl else Qt.AlignmentFlag.AlignLeft)

        heights = line_heights(self.lines, self.width(), self.family, px, self.weight)
        gap = int(px * self.gap)
        total = sum(heights) + gap * (len(heights) - 1)
        y = max(0, (self.height() - total) // 2)
        for line, h in zip(self.lines, heights):
            p.drawText(QtCore.QRect(0, y, self.width(), h), flags, line)
            y += h + gap


#: A word is drawn in a box as wide and as tall as the font SAYS it is, and some letters reach outside it: the
#: tail of a raa, a mark above an alif, the foot of a g. Without this Qt cuts them off at the edge of the box.
NO_CLIP = int(Qt.TextFlag.TextDontClip)


class ParallelText(QtWidgets.QWidget):
    """The Arabic on the right, its meaning on the left, verse level with verse.

    Each verse is a row: the Arabic wraps in its column from the right edge, the translation in
    its column from the left edge, and the row is as tall as whichever is taller. Both start at
    the top of the row, so the eye can go straight across. One size is picked for the whole
    screen, the largest at which every row fits; the translation is set at a fixed share of the
    Arabic size, since Arabic letters sit smaller on their line than Latin ones.

    While the Arabic is recited, its word turns red and so does the stretch of the translation
    that sits at the same point in the verse: a good guess, not a word-for-word match, as the
    two languages put their words in a different order.
    """

    ARABIC_SHARE = 0.50     # of the width, the rest (less the gap) is the translation
    GAP = 44                # between the columns, at 1080p
    LATIN_RATIO = 0.70      # translation size, as a share of the Arabic size
    LATIN_FLOOR = 24        # but never smaller than this, at 1080p
    LATIN_CAP = 84          # nor bigger than this: a short phrase needs no poster lettering
    ROW_GAP = 0.22          # between verses, as a share of the Arabic size
    SLACK = 0.98
    RULE = 2                # the thin line down the middle, at 1080p
    BREATH = 20             # kept clear at each side of the Arabic, for tails and marks that reach outside their word
    #: How big a TRANSLITERATION may grow, as a share of the Arabic size, where the screen
    #: has room -- see layout(). 2.74: Harry, 9 December 2026, "during pages where there are
    #: only a few words like AA-meen could be bigger to mimic the Arabic size visually".
    #: Latin capitals stand taller than Arabic letters at one pixel size, so matching the
    #: LOOK is a little under the number, not the number itself.
    SOUNDS_SHARE = 0.85

    def __init__(self, arabic_family: str, latin_family: str, weight: int = 700):
        super().__init__()
        self.arabic_family = arabic_family
        self.latin_family = latin_family
        self.meaning_family = latin_family     # an Urdu meaning is set in the Arabic face
        self.weight = weight
        self.arabic: list[str] = []
        self.meaning: list[str] = []
        self.meaning_rtl = False
        #: Per row, per Arabic word, which groups of the left column to light -- see lit_meaning.
        self.lights: list | None = None
        self.highlight: tuple[int, int] | None = None
        #: The furthest Arabic word recited, (row, word), inclusive; everything up to it, and
        #: the stretch of the meaning that goes with it, stays red. None: no trail. 2.81
        self.progress: tuple[int, int] | None = None
        self.scale = 1.0
        #: Like pages of a book: each column's lines centred in it, and the shorter side of a
        #: row centred against the taller. Off by default (the Qur'an reader keeps its edges);
        #: the prayer screen turns it on. 2.74.
        self.centred = False
        self._cache = None
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

    def set_family(self, family: str) -> None:
        if family != self.arabic_family:
            self.arabic_family = family
            self._cache = None
            self.update()

    def set_meaning_face(self, family: str, rtl: bool) -> None:
        """Which face the meaning is drawn in, and which way it runs. Urdu is written in the
        Arabic script, right to left, so it takes the Arabic face."""
        if (family, rtl) != (self.meaning_family, self.meaning_rtl):
            self.meaning_family, self.meaning_rtl = family, rtl
            self._cache = None
            self.update()

    def set_lines(self, arabic: list[str], meaning: list[str], rtl: bool = False,
                  lights: list | None = None) -> None:
        """[lights], for a transliteration: per row, per Arabic word, the [first, stop) groups
        of the left column to light red. None for a meaning, which lights in proportion."""
        self.arabic = list(arabic)
        self.meaning = list(meaning) + [""] * (len(arabic) - len(meaning))
        self.meaning_rtl = rtl
        self.lights = list(lights) if lights is not None else None
        self.highlight = None
        self.progress = None
        self._cache = None
        self.update()

    def set_highlight(self, where: tuple[int, int] | None) -> None:
        if where != self.highlight:
            self.highlight = where
            self.update()

    def set_progress(self, where: tuple[int, int] | None) -> None:
        if where != self.progress:
            self.progress = where
            self.update()

    def read_meaning(self, row: int) -> set:
        """The words of the meaning that go with every Arabic word recited so far in this row."""
        if self.progress is None or row > self.progress[0]:
            return set()
        if not self.meaning[row:row + 1]:
            return set()
        if row < self.progress[0]:
            return set(range(len(wrappable(self.meaning[row]))))
        got: set = set()
        for word in range(self.progress[1] + 1):
            got.update(self.lit_meaning(row, word))
        return got

    def columns(self) -> tuple[int, int, int]:
        """Width of the Arabic column, of the translation column, and the gap between."""
        gap = int(self.GAP * self.scale)
        arabic = int((self.width() - gap) * self.ARABIC_SHARE)
        return arabic, max(1, self.width() - gap - arabic), gap

    def latin_px(self, arabic_px: int) -> int:
        return max(int(self.LATIN_FLOOR * self.scale),
                   min(int(self.LATIN_CAP * self.scale), int(arabic_px * self.LATIN_RATIO)))

    def _rows(self, px: int, lpx: int | None = None):
        """Every verse laid out at Arabic size [px] (and the translation at [lpx], or its
        usual share of [px]): (arabic words, translation words, row height) per verse, and
        the total height."""
        wa, wt, _ = self.columns()
        wa -= 2 * int(self.BREATH * self.scale)
        lpx = self.latin_px(px) if lpx is None else lpx
        rows, total = [], 0
        for i, line in enumerate(self.arabic):
            ar, ha = lay_out_words([line], wa, self.arabic_family, px, self.weight, True, 0.18)
            tr, ht = lay_out_words([self.meaning[i]], wt, self.meaning_family, lpx, 400,
                                   self.meaning_rtl, 0.22) if self.meaning[i] else ([], 0)
            height = max(ha, ht)
            rows.append((ar, tr, height))
            total += height
        total += int(px * self.ROW_GAP) * max(0, len(rows) - 1)
        return rows, total

    def layout(self):
        key = (self.width(), self.height(), self.arabic_family, self.meaning_family,
               self.meaning_rtl, self.scale, self.lights is not None)
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]
        room = int(self.height() * self.SLACK)
        low, high = int(FLOOR_PX * self.scale), int(MAX_ARABIC_PX * self.scale)
        best = low
        while low <= high:
            mid = (low + high) // 2
            if self._rows(mid)[1] <= room:
                best, low = mid, mid + 1
            else:
                high = mid - 1
        # THE ARABIC IS SIZED FIRST AND NEVER GIVES UP A PIXEL, and only then does a
        # transliteration grow into whatever room is left, up to SOUNDS_SHARE of the Arabic.
        # In that order on purpose: growing the Latin as part of one fit would shrink the
        # Arabic on every long page to make the short ones look even, which is the wrong way
        # round on the one screen where the Arabic is what is prayed.
        #
        # A transliteration is recognised by carrying a lights map -- a meaning never does --
        # so the Qur'an reader and the translation keep the share they always had.
        lpx = self.latin_px(best)
        # A WORD THAT DOES NOT FIT ITS COLUMN MAKES THE LEFT SIDE SMALLER, SINCE 2.75. Harry,
        # 9 December 2026: "during the prayer steps, the third slide, the one after Allahu
        # akbar, the transliteration is cropped, it needs to made smaller in order to fit."
        # That is "Sub-HAA-na-kal-LAA-hum-ma", one unbroken word wider than its column at the
        # size the Arabic gives it: it ran off the left edge and into the rule.
        #
        # Everything below only GROWS the left side, and the starting size above is a ratio of
        # the Arabic, so nothing ever checked that the ratio itself fits. It is checked here for
        # every page, the Qur'an's translation included -- a long word in a Spanish or Russian
        # meaning crops the same way -- and the size goes down to the largest that fits, never
        # below half the floor, which is where a word would be too small to read at all.
        fit = self.columns()[1]
        if self.across(self._rows(best, lpx)[0]) > fit:
            lo, hi, small = max(1, int(self.LATIN_FLOOR * self.scale) // 2), lpx - 1, None
            while lo <= hi:
                mid = (lo + hi) // 2
                if self.across(self._rows(best, mid)[0]) <= fit:
                    small, lo = mid, mid + 1
                else:
                    hi = mid - 1
            lpx = small if small is not None else max(1, int(self.LATIN_FLOOR * self.scale) // 2)
        if self.lights is not None:
            top = max(lpx, int(best * self.SOUNDS_SHARE))
            lo, hi = lpx, top
            while lo <= hi:
                mid = (lo + hi) // 2
                rows_at, tall = self._rows(best, mid)
                if tall <= room and self.across(rows_at) <= self.columns()[1]:
                    lpx, lo = mid, mid + 1
                else:
                    hi = mid - 1
        rows, total = self._rows(best, lpx)
        self._latin = lpx
        result = (best, rows, total)
        self._cache = (key, result)
        return result

    def lit_meaning(self, row: int, at: int | None = None) -> range:
        """Which translation words to light while the Arabic is on its highlighted word: the
        same stretch of the verse, in proportion. [at] asks about another Arabic word of the
        row instead, which is how the trail of read words is worked out."""
        if at is None:
            if self.highlight is None or self.highlight[0] != row:
                return range(0)
            at = self.highlight[1]
        # Counted the same way the words were laid out, or the red would land on the wrong
        # piece: Chinese is placed character by character, not word by word.
        arabic_words = len(wrappable(self.arabic[row]))
        meaning_words = len(wrappable(self.meaning[row]))
        if not arabic_words or not meaning_words:
            return range(0)
        word = min(at, arabic_words - 1)
        # A TRANSLITERATION NOW CARRIES ITS OWN MAP, AND THIS REVERSES A FINDING FROM 2.72.
        #
        # At 2.72 an "exact" branch was written here, sabotaged, found to change nothing, and
        # removed: the machine draft had one Latin word per Arabic word, and with equal counts
        # the proportion below degenerates to the identity. That was true, for that text.
        #
        # Harry then wrote the transliteration by ear, the way the prayer is SAID, and spoken
        # Arabic ignores written word boundaries in both directions -- "wa" comes off the word
        # it is written onto, and "bismi llāhi" runs together into "Bis-mil-LAA-hir". The
        # counts stopped matching on 42 of 75 lines, and on 40 of them the proportion lights
        # the wrong group: through the whole of the tashahhud's second half it runs one word
        # behind the voice. So the map is worked out from the consonants, which survive both
        # changes, by tools/align_transliteration.py, stored in the pack, and used here.
        #
        # The proportion stays for a meaning, which is what it was always right for.
        if self.lights is not None and row < len(self.lights) and self.lights[row]:
            spans = self.lights[row]
            if word < len(spans) and spans[word]:
                first, stop = spans[word]
                return range(max(0, first), min(stop, meaning_words))
        start = word * meaning_words // arabic_words
        end = max(start + 1, (word + 1) * meaning_words // arabic_words)
        return range(start, min(end, meaning_words))

    def paintEvent(self, _):
        if not self.arabic or self.width() < 50:
            return
        px, rows, total = self.layout()
        colours = palette()
        ink, red = QtGui.QColor(colours.ink), QtGui.QColor(colours.highlight)
        wa, wt, gap = self.columns()
        arabic_x = self.width() - wa
        meaning_x = 0
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        # A thin line down the middle of the gap, so the eye knows which side is which. It is
        # the same colour as the words, so it turns white with them after dark.
        #
        # It runs the whole height of the screen, every screen. It used to be drawn only as tall
        # as that screen's words, which meant it grew and shrank from one recitation to the next
        # and drew the eye to itself instead of dividing the two columns quietly.
        rule = QtGui.QPen(ink)
        rule.setWidth(max(1, int(self.RULE * self.scale)))
        p.setPen(rule)
        middle = arabic_x - gap / 2
        p.drawLine(QtCore.QPointF(middle, 0), QtCore.QPointF(middle, self.height()))
        breath = int(self.BREATH * self.scale)
        arabic_x, wa = arabic_x + breath, wa - 2 * breath
        arabic_font = QtGui.QFont(self.arabic_family)
        arabic_font.setPixelSize(px)
        arabic_font.setWeight(QtGui.QFont.Weight(self.weight))
        latin_font = QtGui.QFont(self.meaning_family)
        latin_font.setPixelSize(self.drawn_latin_px())
        latin_font.setWeight(QtGui.QFont.Weight(400))
        flags = NO_CLIP | int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter)
        y = max(0, (self.height() - total) // 2)
        for n, (arabic, meaning, height) in enumerate(rows):
            arabic_dy = meaning_dy = 0
            if self.centred:
                arabic = centre_lines(arabic, wa)
                meaning = centre_lines(meaning, wt)
                arabic_dy = (height - self.side_height(arabic)) // 2
                meaning_dy = (height - self.side_height(meaning)) // 2
            p.setFont(arabic_font)
            p.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            big_font = self.current_font(arabic_font)
            for i, word in enumerate(arabic):
                lit = self.highlight == (n, i) or (
                    self.progress is not None and (n, i) <= self.progress)
                p.setPen(red if lit else ink)
                box = QtCore.QRect(arabic_x + word.x, y + arabic_dy + word.y,
                                   word.width + 2, word.height)
                if self.highlight == (n, i):
                    # THE ARABIC WORD WHOSE TURN IT IS (3.20), a little bigger and bolder, centred
                    # on the place it has so nothing moves; back to normal when its turn is over.
                    # Harry, 21 Dec 2026: "just the arabic goes slightly bigger & bolder" -- the
                    # translation is NOT enlarged (3.20 first did it there, in error).
                    p.setFont(big_font)
                    wide = QtGui.QFontMetrics(big_font).horizontalAdvance(word.text) + 4
                    box = QtCore.QRect(box.center().x() - wide // 2, box.y(), wide, box.height())
                    p.drawText(box, NO_CLIP | int(Qt.AlignmentFlag.AlignHCenter)
                               | int(Qt.AlignmentFlag.AlignVCenter), word.text)
                    p.setFont(arabic_font)
                else:
                    p.drawText(box, flags, word.text)
            p.setFont(latin_font)
            p.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.meaning_rtl
                                 else Qt.LayoutDirection.LeftToRight)
            lit_words = set(self.lit_meaning(n)) | self.read_meaning(n)
            for i, word in enumerate(meaning):
                p.setPen(red if i in lit_words else ink)
                p.drawText(QtCore.QRect(meaning_x + word.x, y + meaning_dy + word.y,
                                        word.width + 2, word.height), flags, word.text)
            y += height + int(px * self.ROW_GAP)

    #: How much bigger the Arabic word being recited is drawn, and how bold.
    CURRENT_GROW = 1.15
    CURRENT_WEIGHT = 900

    def current_font(self, base: QtGui.QFont) -> QtGui.QFont:
        font = QtGui.QFont(base)
        font.setPixelSize(max(base.pixelSize() + 2, int(round(base.pixelSize() * self.CURRENT_GROW))))
        font.setWeight(QtGui.QFont.Weight(self.CURRENT_WEIGHT))
        return font

    @staticmethod
    def across(rows) -> int:
        """The widest the left column's words reach. A word is never broken, so a single long
        one set big enough runs past its column -- through the rule and off the screen's edge
        once centred -- and fitting the height alone would let it. Found by looking at
        "AA-meen" grown to fill the page and losing its first letter off the left."""
        return max((w.x + w.width for _, meaning, _ in rows for w in meaning), default=0)

    @staticmethod
    def side_height(words: list[PlacedWord]) -> int:
        """How tall one side of a row is drawn: from its first line's top to its last's foot."""
        if not words:
            return 0
        return max(w.y + w.height for w in words) - min(w.y for w in words)

    def drawn_latin_px(self) -> int:
        """The size the left column is drawn at -- worked out with the Arabic in layout()."""
        self.layout()
        return self._latin


class RepeatBadge(QtWidgets.QWidget):
    """How many times a recitation is said, in a black circle: X3 in ruku and sujood, X2 for
    the salam. It sits in the top right corner inside the picture frame, where the figure
    never reaches."""

    def __init__(self, size: int, family: str = ""):
        super().__init__()
        self.size = size
        self.family = family
        self.count = 1
        self.setFixedSize(max(1, size), max(1, size))

    def set_count(self, count: int) -> None:
        if count != self.count:
            self.count = count
            self.update()

    def set_size(self, size: int) -> None:
        size = max(1, int(size))
        if size != self.size:
            self.size = size
            self.setFixedSize(size, size)
            self.update()

    def paintEvent(self, _):
        if self.count <= 1:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        circle = QtCore.QRect(0, 0, self.size, self.size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(palette().ink))
        painter.drawEllipse(circle)
        font = QtGui.QFont(self.family) if self.family else painter.font()
        font.setPixelSize(max(10, int(self.size * 0.46)))
        font.setWeight(QtGui.QFont.Weight(700))
        painter.setFont(font)
        painter.setPen(QtGui.QColor(palette().paper))
        painter.drawText(circle, int(Qt.AlignmentFlag.AlignCenter), f"X{self.count}")


class Switch(QtWidgets.QAbstractButton):
    """An on/off switch, the kind you slide.

    It replaces a pair of circles with one thing to press. Two circles for on and off ask you
    to read both labels and work out which is filled in; a switch is the answer and the control
    at once, and it is a single target rather than two small ones -- which matters on a mat you
    are prodding with a finger.

    Drawn rather than styled, because a checkbox styled into looking like a switch never quite
    does, and this has to read from standing distance.
    """

    WIDE = 92          # at 1080p
    TALL = 48
    EDGE = 3

    def __init__(self, on: bool = False, scale: float = 1.0):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(bool(on))
        self.scale = scale
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self):
        return QtCore.QSize(int(self.WIDE * self.scale), int(self.TALL * self.scale))

    def set_scale(self, scale: float) -> None:
        self.scale = scale
        self.setFixedSize(self.sizeHint())
        self.update()

    #: How thick the rim round the switch is, as a share of its height.
    RIM = 0.07

    def paintEvent(self, _):
        """Harry's switch, 26 November 2026: a plain pill with a plain knob, in the mat's own
        two colours rather than in blue.

        He sent two pictures and described them by THEME, not by state: "there is 2 different
        versions, one for light and the black background & white circle for the dark /
        coloured theme." Which is the reading the pictures bear out -- taken as two states
        they contradict themselves, the filled one having its knob on the left where a
        switch that is on would have it on the right.

        So one rule serves both: the pill is the page's own paper, the knob and the rim are
        its ink. On the light theme that is exactly his second picture -- white pill, black
        edge, black knob. On the dark and coloured themes it is his first -- a black pill
        with a white knob.

        THE RIM IS NOT IN HIS DRAWING AND IS NOT DECORATION. His dark switch is a black pill,
        drawn on the white page of a picture. The mat's dark page is near-black, and a black
        pill on it is not a switch, it is a white dot floating in the dark with no indication
        of how far it can travel or that there is anything to press. The rim is the edge of
        the pill, in the same ink as the knob, and on the light theme it is the edge his own
        drawing has.

        WHAT THIS GIVES UP, which is worth saying rather than discovering later: the colour
        was doing work. Blue for on and grey for off could be read across a room without
        reading anything; two identical pills differing only in which end the knob sits at
        cannot. What carries it now is the knob's position and the word beside it, which
        switch_row has always drawn and which was put there for exactly this reason -- "the
        mat is read from a few feet away and a knob on its own is a small thing to judge at
        that distance".
        """
        colours = palette()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        rim = max(1.0, self.RIM * self.height())
        box = QtCore.QRectF(self.rect()).adjusted(rim / 2, rim / 2, -rim / 2, -rim / 2)
        radius = box.height() / 2
        pen = QtGui.QPen(QtGui.QColor(colours.ink))
        pen.setWidthF(rim)
        painter.setPen(pen)
        painter.setBrush(QtGui.QColor(colours.paper))
        painter.drawRoundedRect(box, radius, radius)
        edge = max(1.0, self.EDGE * self.scale)
        knob = box.height() - 2 * edge
        left = box.right() - edge - knob if self.isChecked() else box.left() + edge
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(colours.ink))
        painter.drawEllipse(QtCore.QRectF(left, box.top() + edge, knob, knob))


def paint_speaker(p: QtGui.QPainter, w: float, h: float, colour: QtGui.QColor,
                  waves: int = 2, crossed: bool = False) -> None:
    """One loudspeaker, drawn into a w by h box at the painter's current origin.

    PULLED OUT OF VolumeBar IN 2.23 so there is exactly one loudspeaker in this app. The
    banner's slider was a bare line with nothing to say what it did -- Harry, 12 November
    2026: "there is no distinguishing feature of slider that tells you its a volume slider"
    -- and the obvious fix was to draw a speaker at each end of it. Drawing a SECOND speaker
    for that would have been the mistake: two hand-made loudspeakers in one app drift apart
    the first time either is touched, and nobody notices until they are side by side.

    So the prayer screen's bar and the banner's icons are now the same eleven lines. waves is
    how many arcs to draw (0, 1 or 2), crossed puts a cross where the arcs would be.
    """
    body = QtGui.QPainterPath()
    body.moveTo(w * 0.06, h * 0.36)
    body.lineTo(w * 0.30, h * 0.36)
    body.lineTo(w * 0.62, h * 0.12)
    body.lineTo(w * 0.62, h * 0.88)
    body.lineTo(w * 0.30, h * 0.64)
    body.lineTo(w * 0.06, h * 0.64)
    body.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    p.drawPath(body)

    pen = QtGui.QPen(colour)
    pen.setWidth(max(1, int(h * 0.07)))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if crossed:
        p.drawLine(QtCore.QPointF(w * 0.70, h * 0.34), QtCore.QPointF(w * 0.96, h * 0.66))
        p.drawLine(QtCore.QPointF(w * 0.96, h * 0.34), QtCore.QPointF(w * 0.70, h * 0.66))
        return
    for i, reach in enumerate((0.20, 0.33)):
        if i >= waves:
            break
        r = w * reach
        span = QtCore.QRectF(w * 0.62 - r, h * 0.5 - r, r * 2, r * 2)
        p.drawArc(span, -50 * 16, 100 * 16)


class Speaker(QtWidgets.QWidget):
    """A loudspeaker on its own, for the ends of the banner's volume slider.

    Not a button: pressing it does nothing. It is a label that happens to be drawn rather
    than typed, and it exists so the line between the two is obviously a volume control and
    not a progress bar or a brightness slider.

    Quiet one on the left with a cross, loud one on the right with two waves, which is the
    arrangement on every volume control a family has already used on a phone or a telly. The
    mat does not need to teach a convention that everybody already knows; it needs to not
    withhold it.
    """

    def __init__(self, size: int, colour: QtGui.QColor, loud: bool = True):
        super().__init__()
        self.setObjectName("speakerIcon")
        self.colour = QtGui.QColor(colour)
        self.loud = loud
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_colour(self, colour: QtGui.QColor) -> None:
        self.colour = QtGui.QColor(colour)
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        paint_speaker(p, self.width(), self.height(), self.colour,
                      waves=2 if self.loud else 0, crossed=not self.loud)
        p.end()


class VolumeBar(QtWidgets.QWidget):
    """How loud the recitation is, as a rectangle above the picture.

    Ten blocks in a bordered rectangle, filled black up to the level, so it reads from standing
    distance. Tap or drag anywhere along it to set the volume; the far left is silence. Drawn in
    the same black and white as the rest of the prayer screen.
    """
    changed = Signal(int)

    BORDER = 3
    BLOCKS = 10

    def __init__(self, height: int, volume: int = 80, family: str = ""):
        super().__init__()
        self.bar_height = max(1, height)
        self.volume = max(0, min(100, int(volume)))
        self.family = family
        self.scale = 1.0
        self.setFixedHeight(self.bar_height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_volume(self, volume: int, tell: bool = False) -> None:
        volume = max(0, min(100, int(volume)))
        if volume != self.volume:
            self.volume = volume
            self.update()
            if tell:
                self.changed.emit(volume)

    def speaker_width(self) -> int:
        return int(self.height() * 0.92)

    def track(self) -> QtCore.QRect:
        """The blocks, with the speaker mark left of them."""
        left = self.speaker_width() + int(self.height() * 0.24)
        return QtCore.QRect(left, 0, max(1, self.width() - left), self.height())

    def _set_from_x(self, x: float) -> None:
        track = self.track()
        if track.width() <= 0:
            return
        share = (x - track.x()) / track.width()
        step = 100 / self.BLOCKS
        blocks = round(max(0.0, min(1.0, share)) * self.BLOCKS)
        self.set_volume(int(blocks * step), tell=True)

    def mousePressEvent(self, e):
        self._set_from_x(e.position().x())
        e.accept()

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._set_from_x(e.position().x())
        e.accept()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        black = QtGui.QColor(palette().ink)     # the ink: white on a dark screen
        self._draw_speaker(p, black)

        track = self.track()
        border = max(1, int(self.BORDER * self.scale))
        pen = QtGui.QPen(black)
        pen.setWidth(border)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(palette().paper))
        half = border / 2
        p.drawRect(QtCore.QRectF(track.x() + half, half,
                                 track.width() - border, track.height() - border))

        filled = round(self.volume / 100 * self.BLOCKS)
        if filled <= 0:
            return
        inset = border + max(1, int(3 * self.scale))
        inner = QtCore.QRectF(track.x() + inset, inset,
                              track.width() - 2 * inset, track.height() - 2 * inset)
        gap = inner.width() / self.BLOCKS * 0.22
        block = (inner.width() - gap * (self.BLOCKS - 1)) / self.BLOCKS
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(black)
        for i in range(filled):
            p.drawRect(QtCore.QRectF(inner.x() + i * (block + gap), inner.y(),
                                     block, inner.height()))

    def _draw_speaker(self, p: QtGui.QPainter, colour: QtGui.QColor) -> None:
        """A loudspeaker, so the rectangle is unmistakably the volume."""
        paint_speaker(p, self.speaker_width(), self.height(), colour,
                      waves=0 if self.volume <= 0 else (2 if self.volume >= 55 else 1),
                      crossed=self.volume <= 0)


class PostureView(QtWidgets.QWidget):
    """The posture figure, in a fixed frame with a black border.

    Standing figures are tall and fill the frame. Bowing, prostrating and sitting figures are
    wide, so they are scaled to the frame's width and left shorter. Every figure sits on the
    bottom of the frame, so the person is always standing on the same line.

    The repeat circle (X3, X2) rides in the frame's top right corner, clear of the figure.
    """

    BORDER = 3
    PAD = 18
    BADGE_SHARE = 0.26      # circle diameter, as a share of the frame's width

    def __init__(self, cache: "PixmapCache", family: str = ""):
        super().__init__()
        self.cache = cache
        self.path: Path | None = None
        self.scale = 1.0
        self.modes: dict[str, float] = {}
        self.badge = RepeatBadge(1, family)
        self.badge.setParent(self)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Expanding)

    def set_image(self, path: Path) -> None:
        if path != self.path:
            self.path = path
            self.update()

    def set_repeat(self, count: int) -> None:
        self.badge.set_count(count)

    def resizeEvent(self, _):
        edge = int((self.BORDER + self.PAD) * self.scale)
        size = max(1, int(self.width() * self.BADGE_SHARE))
        self.badge.set_size(size)
        self.badge.move(max(edge, self.width() - edge - size), edge)
        self.badge.raise_()

    def inner(self) -> QtCore.QSize:
        edge = int((self.BORDER + self.PAD) * self.scale)
        return QtCore.QSize(max(1, self.width() - 2 * edge), max(1, self.height() - 2 * edge))

    def target(self) -> QtCore.QSize:
        """A standing figure fills the frame's height. The others get the share of that height
        the posture really takes, and are capped to the frame's width so nothing is cut off."""
        inner = self.inner()
        share = float(self.modes.get(self.path.stem, 1.0)) if self.path is not None else 1.0
        return QtCore.QSize(inner.width(), max(1, int(inner.height() * share)))

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        border = max(1, int(self.BORDER * self.scale))
        pen = QtGui.QPen(QtGui.QColor(palette().ink))
        pen.setWidth(border)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        half = border / 2
        p.drawRect(QtCore.QRectF(half, half, self.width() - border, self.height() - border))

        if self.path is None:
            return
        pix = self.cache.get(self.path, self.target())
        if pix.isNull():
            return
        edge = int((self.BORDER + self.PAD) * self.scale)
        x = (self.width() - pix.width()) // 2
        y = self.height() - edge - pix.height()          # stand every figure on the same line
        p.drawPixmap(x, max(edge, y), pix)


def load_posture_modes(assets: Path, figure: str = "boy") -> dict[str, float]:
    """How each picture is sized: see PostureView.target. Written by tools/build_postures.py.

    A figure set of its own (assets/postures/girl) may bring its own modes.json; anything it
    does not mention falls back to the original set's."""
    def read(path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    modes = read(assets / "postures" / "modes.json")
    if figure and figure != "boy":
        modes = {**modes, **read(assets / "postures" / figure / "modes.json")}
    return modes


def load_timings(assets: Path) -> dict:
    """Every recitation that has a recording, keyed by recitation name."""
    from .audio import Timings
    out = {}
    for path in sorted((assets / "audio").glob("*.json")):
        timings = Timings.load(path)
        if timings is not None and timings.audio.is_file():
            out[path.stem] = timings
    return out


class PixmapCache:
    """Pictures scaled to the frame, and whatever the dark screen does to them, both cached.

    A line drawing is inverted -- white lines on black, so the figure matches the words -- and
    that was all this did until 2.43. Two things have been added since, and both are decided by
    the picture rather than by a list of filenames, because the list is what nobody updates
    when the artwork is redrawn and this artwork keeps being redrawn.

    A PICTURE IN COLOUR IS NEVER TURNED OVER. Inverting a painting is not a change of theme,
    it is a different picture: Harry's jigsaw Kaaba came out as a white cube in a pink sky.

    A PICTURE MAY SHIP ITS OWN NIGHT VERSION, beside it, as <name>-dark.png, and then that is
    what is shown after dark and nothing is computed at all. The wu'du steps need it: each is
    a coloured drawing with a frame, a numbered badge and a label in black around it, so the
    lettering has to turn over while the boy does not -- which no single rule over the whole
    picture can do. tools/wudu/install_colour.py writes the two together from the one sheet,
    so the night version is derived rather than remembered.
    """

    def __init__(self, capacity: int = 12):
        self.capacity = capacity
        self._items: OrderedDict[tuple[str, int, int, bool], QtGui.QPixmap] = OrderedDict()
        #: Whether each picture is in colour, kept per file rather than per size: the answer
        #: cannot change with the size it is drawn at, and the cache is keyed on size, so
        #: without this every resize would ask again.
        self._colour: dict[str, bool] = {}

    @staticmethod
    def after_dark(path: Path) -> Path:
        """The night version of this picture, whether or not it exists."""
        return path.with_name(f"{path.stem}-dark{path.suffix}")

    @staticmethod
    def in_the_colour_theme(path: Path) -> Path:
        """Harry's coloured version of this picture, whether or not it exists.

        The same naming every other coloured drawing on the mat uses -- filmsheet.coloured_twin
        writes `menu.ur-colour.gif` for a film, this writes `ruku-colour.png` for a picture --
        so one rule covers both and nothing anywhere carries a list of which drawings have a
        coloured version. ASKED OF THE DISK: which ones exist changes with every release Harry
        draws for, and a list is the thing nobody remembers to update.
        """
        return path.with_name(f"{path.stem}-colour{path.suffix}")

    def in_colour(self, path: Path, pix: QtGui.QPixmap) -> bool:
        answer = self._colour.get(str(path))
        if answer is None:
            answer = has_colour(pix)
            self._colour[str(path)] = answer
        return answer

    def get(self, path: Path, size: QtCore.QSize) -> QtGui.QPixmap:
        colours = palette()
        dark = colours.dark
        # The colour theme is keyed separately even though it is a dark palette, because it may
        # read a DIFFERENT FILE: two mats, both dark, would otherwise share one cached picture
        # and whichever drew first would decide what the other saw.
        key = (str(path), size.width(), size.height(), dark, colours.colour)
        pix = self._items.get(key)
        if pix is None:
            drawn = path
            turn = dark
            if colours.colour:
                bright = self.in_the_colour_theme(path)
                if bright.is_file():
                    drawn, turn = bright, False
            if turn:
                night = self.after_dark(path)
                if night.is_file():
                    drawn, turn = night, False
            src = QtGui.QPixmap(str(drawn))
            # Asked of the picture as it came off the disk, not of the scaled copy: scaling
            # does not change whether something is in colour, and a question asked once per
            # file is cheaper than one asked once per size.
            if turn and not src.isNull() and self.in_colour(drawn, src):
                turn = False
            pix = src if src.isNull() else src.scaled(
                size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if turn and not pix.isNull():
                pix = invert(pix)
            self._items[key] = pix
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)
        else:
            self._items.move_to_end(key)
        return pix


def invert(pix: QtGui.QPixmap) -> QtGui.QPixmap:
    """Black for white and white for black, leaving any transparency alone."""
    image = pix.toImage().convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    image.invertPixels(QtGui.QImage.InvertMode.InvertRgb)
    return QtGui.QPixmap.fromImage(image)


#: How far from grey one pixel has to stray to be called a coloured pixel. Well above the two
#: or three levels a palette or a scaling can shift a grey by, and far below any real tint.
COLOUR_PIXEL = 40

#: What share of a picture has to be made of those before the picture counts as being in
#: colour. There is nothing to balance here, which is the point: a black-and-white drawing in
#: this tree does not score "nearly nothing", it scores NOTHING. Swept over all 610 pictures and
#: films the mat now ships:
#:
#:     408  score exactly 0.000000        every line drawing, without exception
#:       1  scores        0.003419        assets/knowledge-menu/menu-colour.gif
#:     201  score         0.02 or more    every other piece of coloured artwork
#:
#: Nothing whatever lies in between, so the bar is not a balance between two risks; it is a
#: number put somewhere in an empty gap, and the only question is where in the gap.
#:
#: IT WAS 0.02 UNTIL 2.49, and that was too high by exactly one file. Harry's coloured knowledge
#: menu is a single wu'du tile on a sheet of eighteen, seventeen of them empty spares waiting to
#: be drawn, so only a third of a per cent of that sheet carries any colour at all -- and a
#: share taken over the whole canvas is diluted by empty space, which is the same way the
#: averaged rule this one replaced got the front door wrong at 2.46. It was inverted on the
#: screen: Harry's black sheet came up white, with black tile outlines, in the colour theme.
#:
#: As the sampling below actually sees it, that film is 30 coloured samples out of 8,432 and a
#: line drawing is 0 out of 8,000-odd. The bar is now eight samples. A drawing would have to
#: carry nine genuinely coloured pixels in a grid sample to be mistaken for artwork, and
#: antialiasing cannot supply them: grey between black and white is grey, and scores nothing.
#:
#: WHAT WAS TRIED INSTEAD, so nobody tries it again. "Never invert a picture that was already
#: drawn on black" is a better question than any threshold -- it is the thing that is actually
#: true of every one of Harry's coloured sheets -- and it is wrong. Six pictures in the tree are
#: white line art ON black and must still invert for the light theme: the muezzin's azaan film,
#: the pillar-match board, the three mosque mazes and the inner arch. The clause would turn all
#: six inside out to fix one.
COLOUR_ENOUGH = 0.001


def has_colour(pix: QtGui.QPixmap, enough: float = COLOUR_ENOUGH) -> bool:
    """Whether a picture is in colour, rather than black, white and greys.

    The mat turns line art over after dark and must not do that to a painting, so something has
    to decide which it is holding. Asking the picture beats keeping a list of which files are
    which: the list is what gets forgotten when the artwork is redrawn, and this artwork has
    been redrawn three times in five releases.

    HOW MUCH OF IT IS COLOURED, not how coloured it is on average. The averaged version shipped
    from 2.43 to 2.45 and it measures the wrong thing: a saturation averaged over the whole
    picture is diluted by whatever surrounds the subject, so a drawing is judged partly on how
    much empty space it was drawn with. Harry's coloured front door -- a gold Kaaba on a black
    field -- came out at 7.8 against a bar of 8.0 and was turned inside out on the screen, which
    is how this was found. The children's menu cleared the same bar by 0.24.

    Counting instead the share of pixels that are clearly coloured takes the surroundings out of
    it, and it separates the mat's own artwork completely: every black-and-white drawing in the
    tree scores nought, and every coloured one scores at least five per cent. Changing to it
    re-answers exactly one of the 544 -- the front door, which was the one being got wrong.

    Sampled on a grid rather than read whole: this runs once per picture at startup on a Pi, and
    a 1600x900 picture is 1.4 million pixels to answer a question that four thousand settle.
    """
    image = pix.toImage()
    if image.isNull():
        return False
    step = max(1, min(image.width(), image.height()) // 64)
    lit = seen = 0
    for y in range(0, image.height(), step):
        for x in range(0, image.width(), step):
            colour = image.pixelColor(x, y)
            if colour.alpha() < 8:
                continue
            if max(colour.red(), colour.green(), colour.blue()) - \
                    min(colour.red(), colour.green(), colour.blue()) > COLOUR_PIXEL:
                lit += 1
            seen += 1
    return seen > 0 and lit / seen >= enough


def paint_power(p: QtGui.QPainter, w: float, h: float, colour: QtGui.QColor) -> None:
    """The power sign, drawn into a w by h box at the painter's current origin: a ring open at
    the top with a stroke through the gap. The same pen as the house, whose place it takes on
    the front door (3.45)."""
    pen = QtGui.QPen(colour)
    pen.setWidthF(max(1.0, h * 0.085))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    ring = QtCore.QRectF(w * 0.10, h * 0.13, w * 0.80, h * 0.80)
    # Qt's angles are sixteenths of a degree, anticlockwise from three o'clock.
    p.drawArc(ring, 125 * 16, 290 * 16)
    p.drawLine(QtCore.QPointF(w * 0.5, h * 0.03), QtCore.QPointF(w * 0.5, h * 0.48))


def paint_house(p: QtGui.QPainter, w: float, h: float, colour: QtGui.QColor) -> None:
    """One house, drawn into a w by h box at the painter's current origin.

    THE WAY HOME, WITHOUT WORDS. The Main screen button is square and fills the banner strip,
    and the words it carried did not fit it in eight of the ten languages this mat speaks:
    "Main screen" overran a 70px button by 27px, and the Russian by 57. Shrinking the words
    into the square meant 13px lettering in Spanish, French, Portuguese and Russian -- under
    half the English size, on the one button that has to be found from across a room.

    A house has no translation to overflow. It is drawn rather than carried as a picture so
    that it is sharp at whatever size the strip turns out to be: the strip's height follows the
    window's shape, and a pixmap scaled into it would be soft on exactly the screens that
    needed it most.

    Stroked rather than filled, with the same round caps and the same proportional pen as the
    loudspeaker beside it, so the two read as one hand.
    """
    pen = QtGui.QPen(colour)
    pen.setWidthF(max(1.0, h * 0.085))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    # The roof: a wide shallow triangle sitting on the walls, with eaves that overhang them.
    roof = QtGui.QPainterPath()
    roof.moveTo(w * 0.08, h * 0.46)
    roof.lineTo(w * 0.50, h * 0.14)
    roof.lineTo(w * 0.92, h * 0.46)
    p.drawPath(roof)

    # The walls, which stop under the eaves rather than at the edge of the box.
    walls = QtGui.QPainterPath()
    walls.moveTo(w * 0.19, h * 0.42)
    walls.lineTo(w * 0.19, h * 0.84)
    walls.lineTo(w * 0.81, h * 0.84)
    walls.lineTo(w * 0.81, h * 0.42)
    p.drawPath(walls)

    # The door, open at the floor so it reads as a door and not as a window.
    door = QtGui.QPainterPath()
    door.moveTo(w * 0.40, h * 0.84)
    door.lineTo(w * 0.40, h * 0.58)
    door.lineTo(w * 0.60, h * 0.58)
    door.lineTo(w * 0.60, h * 0.84)
    p.drawPath(door)
