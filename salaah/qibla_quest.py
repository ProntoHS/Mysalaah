"""Qibla Quest: choose the direction of Makkah from five cities.

The rules contain no Qt and no clock.  The screen supplies both, so the game can be played
thousands of times by the kit's fairness checker without a display.  Every round deals the
four compass choices afresh: no fixed ring press can learn the position of the answer.

THE 16-INCH IS THE MAP AND NOTHING ELSE; the words and the four choices are on the 7-inch
companion.  This game and Build the Salaah were the last two that never used the second screen
at all, which made them the odd ones out beside the jigsaw, the maze, Pillar Match and Prayer
Day.  The split follows the same rule as those: what you look at stays on the big screen, what
you read and press goes on the panel.  Prayer Day is the precedent for the answers themselves
moving -- its answers are words too.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass

from . import parchment
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import palette
from .winning import announce_if_won


@dataclass(frozen=True)
class Round:
    city: str
    answer: str
    point: tuple[float, float]


# Bearings are classified into broad quadrants rather than pretending this is a compass.
# The places deliberately span several parts of the world and each wrong answer remains a
# plausible compass direction.  A qualified reviewer has not yet checked the teaching copy.
#
# THE POINTS ARE A FRACTION OF assets/children/qibla-quest.png, and they have now been wrong
# twice, in two different ways, so it is worth writing down how they are arrived at.
#
# The numbers this module arrived with put London in the Mediterranean, Cape Town in the Indian
# Ocean, Istanbul out to sea and Jakarta on Australia -- up to 130 px out, a ninth of the map's
# width.  Those were replaced by the drawing prototype's own coordinates.
#
# Then in October 2026 the map was redrawn, and every one of them was wrong again. Not by a
# mistake: the new drawing is 1672x941 where the old was 1600x786, an aspect of 1.78 against
# 2.04, so it is a different projection and a fraction that meant London on one sheet means the
# Bay of Biscay on the other. A REDRAWN MAP INVALIDATES EVERY POINT HERE. There is nothing in
# the app that can notice, because a fraction is a valid fraction wherever it lands.
#
# How these were derived.  Eleven coastal landmarks were measured off the silhouette -- capes
# and peninsula tips, which are unambiguous on any world map -- and a linear fit taken through
# them:
#
#     x = 4.6825 * longitude + 740.5          residuals under 16 px
#     y = -5.2510 * latitude  + 566.4         residuals under  8 px
#
# Longitude is linear because it has to be: every cylindrical projection makes it so.  Latitude
# is the part that needed checking, and it is linear to within 8 px from 54 S to 59 N -- which
# is the whole band these five cities sit in -- while departing badly above 60 N, where this
# map stretches the Arctic (northern Greenland is 62 px off a linear fit).  Mercator was tried
# and ruled out at 46 px.
#
# Two fits that LOOKED right and were not, which is why none of this is taken on trust: one
# using only southern-hemisphere landmarks put London in Scotland, and a Miller projection put
# it in northern Spain.  Both had respectable residuals against their own reference points.
# What settled it was drawing the five pins on the map and looking at them.  Five of the five
# land on ink; Makkah does too.  tools/ARTWORK-MEASURED.md has the overlay.
#
# The answers do NOT depend on the map.  They are great-circle bearings to 21.4225 N, 39.8262 E
# binned to eight points: London 119.0, Cape Town 23.4, Tashkent 240.3, Jakarta 295.2, Istanbul
# 151.6.  All five agree with the quadrant below, and tests/test_ui.py recomputes them.
# ELEVEN CITIES AND EIGHT ANSWERS SINCE 2.62. Harry, 28 November 2026: "in qibla quest, why
# don't we have N, S, E & W answers? i want to expand so all compass points are covered, this
# will mean obtaining new origin points, expand all across globe."
#
# THE BINNING WAS ALREADY EIGHT-POINT. Nobody ever chose to leave out north, south, east and
# west: the five cities this game shipped with simply all happened to have diagonal bearings
# to Makkah, so only four answers were ever needed. The limitation was the city list.
#
# AND GOING TO EIGHT POINTS BROKE TWO OF THEM, which is why this is a replacement and not an
# addition. On four answers the bins are 90 degrees wide and everything sat comfortably. On
# eight they are 45, and measured against the new boundaries:
#
#     Cape Town  23.4 deg -> ne, and 0.9 deg from being "n"
#     Jakarta   295.2 deg -> nw, and 2.7 deg from being "w"
#
# A child or a teacher checking Cape Town against a compass app would get a different answer
# from the mat and be right. Both are gone. London (6.5 clear), Istanbul (5.9) and Tashkent
# (7.2) are tight but defensible -- nobody looking at a map would call London->Makkah anything
# but south-east -- and they stay because they are familiar.
#
# HOW THE NEW POINTS WERE DERIVED, and how they were checked, because this file has had them
# wrong twice before. The fit recorded above was applied to each city's real coordinates:
#
#     x = 4.6825 * longitude + 740.5      y = -5.2510 * latitude + 566.4      on 1672x941
#
# That fit was not taken on trust either: run on London, Istanbul and Tashkent it reproduces
# the three fractions already in this file to four decimal places, which is what says it is
# the same fit that produced them.
#
# Then every pin was drawn on the map and looked at, and tested against the artwork: a pin is
# only kept if the pixels under it are drawn land rather than white sea. CAIRO AND MARRAKESH
# WERE THROWN OUT BY THAT TEST. Both bin beautifully -- 21 degrees clear each -- and both land
# in the water, because the latitude fit has an 8px residual and they sit within a few pixels
# of a coast. Timbuktu replaced Marrakesh: inland, nothing near it, and a better place for a
# child to hear about anyway. Cairo was not replaced because London and Istanbul already carry
# south-east.
#
# Bearings are great-circle to 21.4225 N, 39.8262 E, and tests/test_ui.py recomputes every one
# of them rather than trusting this comment.
ROUNDS = (
    Round("nairobi", "n", (0.5460, 0.6091)),
    Round("khartoum", "ne", (0.5341, 0.5154)),
    Round("toronto", "ne", (0.2206, 0.3583)),
    Round("timbuktu", "e", (0.4345, 0.5083)),
    Round("london", "se", (0.4425, 0.3145)),
    Round("istanbul", "se", (0.5240, 0.3731)),
    Round("moscow", "s", (0.5482, 0.2908)),
    Round("tashkent", "sw", (0.6368, 0.3715)),
    Round("delhi", "w", (0.6591, 0.4422)),
    Round("sydney", "w", (0.8664, 0.7909)),
    Round("sanaa", "nw", (0.5666, 0.5161)),
)
DIRECTIONS = ("n", "ne", "e", "se", "s", "sw", "w", "nw")

#: How many of the eight are offered in a round. Harry: "there is no need to show all of them
#: on answer screen, show 4, the answer has to be among the 4. a grid of 2x2."
#:
#: Four is also what keeps the game winnable. Eight boxes on the 7in would be a one-in-eight
#: guess and a wall of small targets for a child's finger; four in a square is the same odds
#: the game has always had, with eight possible answers behind it instead of four.
SHOWN = 4

#: How many cities one game asks about. Five since the game was written, and still five now
#: that there are eleven to draw them from.
ROUNDS_PER_GAME = 5
#: AGAIN WENT WITH THE RING AT 2.58. It was what the model's press() returned when a press on
#: the finished screen started the game over; nothing returns it now, because touching the
#: finished screen goes straight to the screen's own start_again(). Removed rather than left
#: sitting there: an unused third state in this tuple reads as a state the game can be in.
ANSWERED, NOTHING = "answered", "nothing"


class QiblaQuest:
    """Rules for the five-round direction quiz, drawn from eleven cities.

    THE CITIES COME IN A SHUFFLED ORDER.  Asked in a fixed order the five answers were a fixed
    sequence -- south-east, north-east, south-west, north-west, south-east -- and one
    playthrough taught the whole game by heart without teaching anything about where Makkah is.
    The prayer game's fixed dawn-to-night order is right because the order IS the lesson there.
    Here the order carries nothing, so it is shuffled.
    """

    def __init__(self, shuffle=None):
        self._shuffle = shuffle if shuffle is not None else random.shuffle
        self.restart()

    def restart(self) -> None:
        self.order = list(range(len(ROUNDS)))
        self._shuffle(self.order)
        # FIVE OF THE ELEVEN, not all eleven. The city list more than doubled at 2.62 and
        # nobody asked for the game to take twice as long: a child sat in front of eleven
        # questions is a child who stops before the end. The extra cities are there to make
        # one game differ from the next, which is variety rather than length -- the same
        # thing the jigsaw's eight pictures do for a five-piece board.
        del self.order[ROUNDS_PER_GAME:]
        self.at = 0
        self.score = 0
        self.done = False
        self.deal()

    def deal(self) -> None:
        """Four of the eight, with the right one always among them.

        THE ANSWER IS PUT IN FIRST AND THE REST DRAWN ROUND IT, rather than drawing four and
        hoping. Four random picks out of eight would leave the answer off the screen rather
        more than half the time, and a round with no right answer is not a hard round, it is
        a broken one.

        The three wrong ones are drawn from the other seven, so which distractors a city gets
        changes from game to game: the same question cannot be learned as the same square.
        """
        answer = self.round.answer
        others = [d for d in DIRECTIONS if d != answer]
        self._shuffle(others)
        picks = [answer] + others[:SHOWN - 1]
        self._shuffle(picks)
        self.choices = tuple(picks)
        self.active = 0
        self.locked = False
        self.chosen: int | None = None

    @property
    def round(self) -> Round:
        return ROUNDS[self.order[self.at]]

    @property
    def rounds(self) -> int:
        # THE ORDER DEALT, NOT THE CITY LIST. These were the same number until 2.62, when
        # eleven cities started feeding a five-round game; asking ROUNDS here would have the
        # mat count "1 of 11" through a game that stops at five.
        return len(self.order)

    @property
    def correct(self) -> int:
        return self.choices.index(self.round.answer)

    @property
    def right(self) -> bool | None:
        return None if self.chosen is None else self.chosen == self.correct

    # THERE IS NO step() AND NO press(), AS OF 2.58, and this is the same removal
    # prayer_day_journey and build_the_salaah already had. Harry, 27 November 2026: "qibla
    # quest still has its ring control active for gameplay, touchscreen only."
    #
    # step() walked a highlight round the four answers every 1.35 seconds and press() answered
    # whichever one it had reached -- the ring's one button, with no way to say WHICH answer,
    # so the game had to offer them in turn and wait to be stopped. On a touchscreen a child
    # presses the answer. Both of those are now only reachable by touch, through answer().
    #
    # REMOVING step() IS NOT TIDYING, IT IS THE POINT. A highlight crawling round four answers
    # with nothing behind it any more is worse than a useless animation: it draws a border
    # round one of four answers, by itself, before anybody has touched anything, and a child
    # reads that as the game pointing at the answer. The same fault was found and written down
    # on the prayer day journey when its ring went, and it is the reason the state goes rather
    # than just the press.
    #
    # `active` stays. It is no longer a resting place that moves on its own -- it is simply
    # the last thing a finger touched, which is what answer() sets it to.

    def answer(self, which: int) -> str:
        if self.done or self.locked or not 0 <= which < len(self.choices):
            return NOTHING
        self.active = which
        self.chosen = which
        self.locked = True
        if self.right:
            self.score += 1
        return ANSWERED

    def go_on(self) -> None:
        if not self.locked:
            return
        if self.at + 1 >= len(self.order):
            self.done = True
            self.locked = False
            self.chosen = None
            return
        self.at += 1
        self.deal()


class DirectionBox(QtWidgets.QAbstractButton):
    IDLE, ACTIVE, RIGHT, WRONG = "idle", "active", "right", "wrong"
    WORDS_PX = 38

    def __init__(self, window, on_side: bool = False):
        super().__init__()
        self.win = window
        #: MEASURED IN THE PANEL'S OWN PIXELS when it lives on the panel. window.px() scales by
        #: the MAIN screen's height; on a 1080x1920 panel beside a 1920x1200 display that makes
        #: every control about half the size it was drawn at, which is the thin strip of
        #: unreadable boxes Harry photographed in 2.00. The box paints itself, so a stylesheet
        #: cannot rescue it the way it rescues a QPushButton -- the scale has to be right here.
        self.on_side = on_side
        self.state = self.IDLE
        #: Which of the eight this box is offering, for picking Harry's drawing. Empty until
        #: a round deals one, and empty again on the finished screen, where the boxes are
        #: blank -- compass() returns nothing for an empty point and the box draws plain.
        self.point = ""
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(self.px(88 if on_side else 105))

    def px(self, n: float) -> int:
        return self.win.side_px(n) if self.on_side else self.win.px(n)

    def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.update()

    def paintEvent(self, _):
        c = palette()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        # INK AND NOT line FOR THE RESTING EDGE. line is #D9DCD6 on #FFFFFF paper, about
        # 1.2 to 1, which is no visible edge at all -- the same fault Prayer Day's answer
        # buttons had. It survived this long because these boxes were on the 16in, where the
        # test that measures edges does not look; on the panel they are measured, and they
        # should match the bordered controls on the other five panels anyway.
        edge, ink, thick = c.ink, c.ink, self.px(3)
        fill = QtGui.QColor(c.paper)
        if self.state == self.ACTIVE:
            edge, thick, fill = c.lapis, self.px(7), QtGui.QColor(c.pressed)
        elif self.state == self.RIGHT:
            edge, ink, thick, fill = c.green, c.green, self.px(7), QtGui.QColor(c.pressed)
        elif self.state == self.WRONG:
            edge, ink, thick = c.highlight, c.highlight, self.px(7)
        if self.isDown():
            fill = QtGui.QColor(c.pressed)
        box = QtCore.QRectF(self.rect()).adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        radius = self.px(18)
        p.setPen(QtGui.QPen(QtGui.QColor(edge), thick))
        p.setBrush(fill)
        p.drawRoundedRect(box, radius, radius)
        font = QtGui.QFont(Fonts.for_panel(self.text()))
        font.setPixelSize(max(12, self.px(self.WORDS_PX)))
        font.setWeight(QtGui.QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QtGui.QColor(ink))

        # HARRY'S COMPASS, ABOVE THE WORD. 28 November 2026: "the side screen is looking a
        # little too simple... show 4... a grid of 2x2."
        #
        # THE WORD STAYS, and that is a decision rather than an oversight. His drawings have
        # the Latin letter for the point built into the needle -- N, S, E, W -- so on an Urdu
        # or Chinese mat an icon on its own would be the only Latin thing on the screen,
        # naming the answer in a script the rest of the page is not in. With the word under
        # it, the letter inside the drawing is part of the picture and the word does the
        # naming, in whichever of ten languages the mat is set to.
        face = self.compass()
        words = QtCore.QRect(self.rect())
        if not face.isNull():
            inset = self.px(14)
            room = self.rect().adjusted(inset, inset, -inset, -inset)
            tall = max(1, round(font.pixelSize() * 1.5))
            side = max(1, min(room.width(), room.height() - tall))
            drawn = face.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
            # THE DRAWING SITS AT THE TOP AND THE WORD TAKES THE REST, and it is deliberate
            # that this does not centre the two as a group. That change was written at 2.62
            # and taken out again the same afternoon, which is worth a note so nobody spends
            # the afternoon twice.
            #
            # It went in because a render showed a dead band under the word about a quarter
            # of the box deep. The render was wrong: it resized this screen's companion to
            # 1080x1920 by hand on a window built with NO side screen, so win.side_px fell
            # back to the main screen's scale, every label came out a different size and the
            # boxes inherited 773px of height where the mat gives them 600. Measured on the
            # two shapes the mat actually builds -- 490x600 with a side screen, 640x480
            # without -- the slack below the group is 4px and 0px. Centring moves the drawing
            # by two pixels and nothing, and no test of it can fail.
            p.drawPixmap(room.center().x() - drawn.width() // 2, room.top(), drawn)
            words = QtCore.QRect(room.left(), room.top() + drawn.height(),
                                 room.width(), room.bottom() - room.top() - drawn.height())
        p.drawText(words, int(Qt.AlignmentFlag.AlignCenter), self.text())

    #: The drawings, kept once per theme rather than reloaded on every repaint. A jigsaw-sized
    #: mistake: these are 512px and a box repaints on every press and every theme change.
    _faces: dict = {}

    def compass(self):
        """Harry's drawing for whichever direction this box is offering, in the page's theme.

        Returns a null pixmap when there is nothing to show -- a box with no direction set
        yet, or a mat whose assets predate these -- and the box then draws as it always did,
        which is what keeps an old asset tree from turning the game into empty squares.
        """
        point = getattr(self, "point", "")
        if not point:
            return QtGui.QPixmap()
        theme = getattr(self.win.settings, "theme", "light")
        folder = theme if theme in ("light", "dark", "colour") else "light"
        key = (folder, point)
        if key not in self._faces:
            where = self.win.assets / "children" / "compass" / folder / f"{point}.png"
            self._faces[key] = QtGui.QPixmap(str(where)) if where.is_file() else QtGui.QPixmap()
        return self._faces[key]


#: 3.14: the sky over the map. A step every 100 ms is ten repaints a second of a few small strips.
SKY_STEP_MS = 100
#: Where each of the five clouds floats: (row as a fraction of the map's height, pace in map pixels a
#: second, where on its path it starts as a fraction). Different rows and paces, so they never
#: drift in step; about a minute to cross the map.
CLOUD_ROWS = ((0.20, 24.0, 0.05), (0.38, 33.0, 0.40), (0.55, 21.0, 0.70), (0.72, 29.0, 0.20),
              (0.12, 37.0, 0.90))


class MapPanel(QtWidgets.QFrame):
    """Harry's map artwork with the current city picked out on top of it.

    MAKKAH IS PART OF THE DRAWING, not something this paints. It said "the current city and
    Makkah" here for a long while and only ever drew one of them -- there was no Makkah marker
    anywhere in this file -- which is a docstring describing a thing that was never written.
    Harry found it from the other end: "the qibla quest has this picture but no kaaba on it".
    He has drawn the Kaaba into the map itself at 2.39, which is the better answer: the one
    fixed point in a game about which way to face should not blink in and out with the round.
    So exactly one thing is painted here, and it is the city being asked about.

    THE MAP TURNS OVER AFTER DARK, like every other drawing on this mat. Harry: "the qibla
    quest map is currently white background and black continents on dark theme but i want
    this reversed... easier on the eye in their respective themes".

    It is not a new convention, it is the one this app already has, and this screen was the
    one place not following it. journey_jigsaw._image sets out where the line is drawn: ship
    the light half and invert it for the dark screen works for LINE ART -- black ink on white
    paper, where the inverse really is the night version of the same drawing -- and not for
    pictures of real places, where it produces a photographic negative. A flat black
    silhouette of the continents on white paper is line art by that test, so it inverts.

    The reason it did not is mechanical rather than a decision: the postures go through
    window.images, a PixmapCache that scales, inverts for the dark palette and caches both
    versions. This loaded its own QPixmap and did all three itself, so it got none of them.
    Asking the cache instead is the fix, and it is the same call the postures make.
    """

    ART = "children/qibla-quest.png"

    def _paint_the_pin(self, p, c, box) -> None:
        x = box.left() + int(box.width() * self.point[0])
        y = box.top() + int(box.height() * self.point[1])
        radius = self.win.px(16)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(c.highlight))
        p.drawEllipse(QtCore.QPoint(x, y), radius, radius)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.point = (0.5, 0.5)
        self.path = window.assets / "children" / "qibla-quest.png"
        #: Kept only to answer [ready]. What gets DRAWN comes from the cache below, so that the
        #: theme is applied by the one piece of code that knows how.
        self.map = QtGui.QPixmap(str(self.path))
        # 3.14: the see-through map, with mountains, drawn in the theme's ink, and clouds that drift
        # across it. Either file missing and the screen draws the map it has always had.
        self.drawn_path = window.assets / "children" / "qibla-quest-map-transparent.png"
        self.line_map = QtGui.QPixmap(str(self.drawn_path))
        self.cloud_sheet = QtGui.QPixmap(str(window.assets / "children" / "qibla-clouds.png"))
        self.clouds = self._read_clouds(window.assets / "children" / "qibla-clouds.json")
        self._tinted: dict = {}
        self.cloud_clock = 0.0
        self.sky = QtCore.QTimer(self)
        self.sky.setInterval(SKY_STEP_MS)
        self.sky.timeout.connect(self.drift)
        self.setMinimumHeight(window.px(280))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)

    @property
    def ready(self) -> bool:
        return not self.map.isNull() or not self.line_map.isNull()

    @property
    def sees_through(self) -> bool:
        return not self.line_map.isNull()

    @staticmethod
    def _read_clouds(path) -> list[dict]:
        """The clouds on the sheet, each with where it floats: a row of the map and a pace.

        The pace is in map pixels a second (the map is 1672 wide), slow enough that a cloud takes
        about a minute to cross, and the five are on different rows and at different speeds so they
        never drift in step."""
        try:
            sheet = json.loads(path.read_text(encoding="utf-8")).get("clouds", [])
        except (OSError, ValueError):
            return []
        rows = CLOUD_ROWS
        out = []
        for i, cloud in enumerate(sheet):
            row, pace, start = rows[i % len(rows)]
            out.append({**{k: int(cloud[k]) for k in ("x", "y", "width", "height")},
                        "row": row, "pace": pace, "start": start})
        return out

    def showEvent(self, ev):
        super().showEvent(ev)
        if self.sees_through and self.clouds and not self.sky.isActive():
            self.sky.start()

    def hideEvent(self, ev):
        # Nobody is looking at it: no clouds drifting behind a screen that is not on show.
        self.sky.stop()
        super().hideEvent(ev)

    def _map_box(self) -> QtCore.QRect:
        """Where the map is drawn: fitted to the panel and centred."""
        size = self.line_map.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QtCore.QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                            size.width(), size.height())

    def _inked(self, key: str, picture: QtGui.QPixmap, size: QtCore.QSize, opacity: float = 1.0):
        """A picture scaled to a size and laid in the theme's ink, kept so it is done once."""
        ink = QtGui.QColor(palette().ink)
        token = (key, size.width(), size.height(), ink.rgba(), opacity)
        found = self._tinted.get(token)
        if found is None:
            if len(self._tinted) > 40:
                self._tinted.clear()
            scaled = picture.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
            found = QtGui.QPixmap(scaled.size())
            found.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(found)
            q.drawPixmap(0, 0, scaled)
            q.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceIn)
            q.fillRect(found.rect(), ink)
            if opacity < 1.0:
                q.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_DestinationIn)
                q.fillRect(found.rect(), QtGui.QColor(0, 0, 0, round(255 * opacity)))
            q.end()
            self._tinted[token] = found
        return found

    def cloud_at(self, cloud: dict, box: QtCore.QRect) -> QtCore.QRect:
        """Where one cloud is just now, in widget pixels, on the clock as it stands."""
        scale = box.width() / max(1, self.line_map.width())
        # Across the whole panel, edge to edge, and out of sight at both ends: a cloud that wrapped at
        # the edge of the map would pop out of the air in the margin.
        span = self.width() / scale + cloud["width"]
        x = (cloud["start"] * span + self.cloud_clock * cloud["pace"]) % span - cloud["width"]
        y = cloud["row"] * self.line_map.height() - cloud["height"] / 2
        return QtCore.QRect(round(x * scale), box.top() + round(y * scale),
                            round(cloud["width"] * scale), round(cloud["height"] * scale))

    def drift(self) -> None:
        """One step of the sky. Only the strips the clouds cover are repainted, before and after."""
        if not self.sees_through:
            return
        box = self._map_box()
        before = [self.cloud_at(c, box) for c in self.clouds]
        self.cloud_clock += SKY_STEP_MS / 1000.0
        for was, cloud in zip(before, self.clouds):
            self.update(was.united(self.cloud_at(cloud, box)).adjusted(-2, -2, 2, 2))

    def set_point(self, point: tuple[float, float]) -> None:
        self.point = point
        self.update()

    def paintEvent(self, _):
        c = palette()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        parchment.fill(p, self.rect(), c.paper)
        if self.sees_through:
            box = self._map_box()
            p.drawPixmap(box.topLeft(), self._inked("map", self.line_map, box.size()))
            for cloud in self.clouds:
                at = self.cloud_at(cloud, box)
                if not at.intersects(self.rect()):
                    continue
                part = self.cloud_sheet.copy(cloud["x"], cloud["y"], cloud["width"], cloud["height"])
                p.drawPixmap(at.topLeft(), self._inked(f"cloud{cloud['x']}", part, at.size(), .55))
            # The question's city, on top of the map AND the clouds: a cloud never hides it.
            self._paint_the_pin(p, c, box)
            return
        if self.ready:
            shown = self.win.images.get(self.path, self.size())
            left = (self.width() - shown.width()) // 2
            top = (self.height() - shown.height()) // 2
            p.drawPixmap(left, top, shown)
            x = left + int(shown.width() * self.point[0])
            y = top + int(shown.height() * self.point[1])
            # A FILLED DOT, not a ring, and bigger. Harry: "make it slightly bigger and fill it
            # in, so its a red dot rather than a circle." A ring on a map of coastlines is one
            # more outline among thousands; a solid disc is the only thing on the screen that
            # is neither black nor white, so the eye finds it without being told where to look.
            #
            # The ring was 13 across the radius with a 5-wide stroke, so it covered 36 pixels
            # of width and left the middle of it showing whatever was underneath -- which for
            # a city is the very pixel being pointed at.
            radius = self.win.px(16)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(c.highlight))
            p.drawEllipse(QtCore.QPoint(x, y), radius, radius)
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(c.line), self.win.px(3)))
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(self.win.px(2), self.win.px(2),
                                                                 -self.win.px(2), -self.win.px(2)),
                              self.win.px(18), self.win.px(18))


class QiblaQuestScreen(QtWidgets.QWidget):
    """The map on the 16in, with the question and the four answers on the 7in companion."""

    #: NO CYCLE SINCE 2.58. It was 1350 -- how often the ring's highlight moved to the next
    #: answer. Nothing walks round the answers any more; see the note where step() used to be.
    SHOWN = 1900
    leave = Signal()
    won = Signal()

    def __init__(self, window, shuffle=None):
        super().__init__()
        self.win = window
        self.game = QiblaQuest(shuffle)
        self.setObjectName("qiblaQuestScreen")

        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(window.px(30), window.px(8), window.px(30), window.px(26))
        column.setSpacing(window.px(9))

        self.map = MapPanel(window)
        column.addWidget(self.map, 1)
        #: STAYS ON THE BIG SCREEN, where the missing artwork is. A note saying the map is not
        #: installed belongs beside the hole, not on the other screen.
        self.map_note = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.map_note.setObjectName("sourceNote")
        self.map_note.setWordWrap(True)
        column.addWidget(self.map_note)

        self.companion = self._build_companion()

        # ONE TIMER ON THIS SCREEN, NOT TWO. The other was the stepper, which moved the
        # ring's highlight; `waiting` is how long the right answer stays up before the next
        # round, which is touch's own business and stays.
        self.waiting = QtCore.QTimer(self)
        self.waiting.setSingleShot(True)
        self.waiting.timeout.connect(self.go_on)
        # STYLED HERE AND NOT LEFT TO THE FIRST THEME CHANGE. SideWindow.show_game calls
        # follow_theme on the COMPANION, and the companion is a bare QWidget -- the method is
        # on the screen. Without this the panel never gets its stylesheet, every label falls
        # through to the app-wide QWidget rule at the main screen's scale, and the panel is
        # the thin strip again. Pillar Match and the jigsaw both style themselves here; this
        # file did not, and the type-scale test caught it at 24px against 48.
        self.follow_theme()
        self.retell()

    def _build_companion(self):
        """The 7in panel: title, where we are, the city, the question, the four answers.

        Every button is a bare value with no label in front of it -- see the note in
        prayer_day_journey.retell. A button does not wrap, so a prefix is width the panel has
        to find in ten languages and the longest translation sets it for everybody.
        """
        panel = QtWidgets.QWidget()
        panel.setObjectName("qiblaQuestCompanion")
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(self.win.side_px(20), self.win.side_px(18),
                                  self.win.side_px(20), self.win.side_px(18))
        layout.setSpacing(self.win.side_px(10))

        # NAMED, every one of them, or the stylesheet cannot size them: a label matching
        # neither #gameTitle nor #gameStatus falls through to the app-wide QWidget rule, which
        # is the MAIN screen's scale. That omission has now been found in two other games.
        self.title = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.title.setObjectName("gameTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.where = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.where.setObjectName("gameStatus")
        layout.addWidget(self.where)

        self.city = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.city.setObjectName("gameCity")
        self.city.setWordWrap(True)
        layout.addWidget(self.city)

        self.question = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.question.setObjectName("gameStatus")
        self.question.setWordWrap(True)
        layout.addWidget(self.question)

        # TWO BY TWO, as Harry asked: "a grid of 2x2". Four boxes stacked in a column was a
        # ladder of thin letterboxes down a 1920-tall panel, which is where "looking a little
        # too simple" came from -- there was no room in any of them for a picture. Square
        # cells give his compasses somewhere to be drawn.
        answers = QtWidgets.QGridLayout()
        answers.setSpacing(self.win.side_px(14))
        self.boxes: list[DirectionBox] = []
        for i in range(SHOWN):
            box = DirectionBox(self.win, on_side=True)
            box.clicked.connect(lambda _=False, n=i: self.touched(n))
            answers.addWidget(box, i // 2, i % 2)
            self.boxes.append(box)
        for n in range(2):
            answers.setRowStretch(n, 1)
            answers.setColumnStretch(n, 1)
        layout.addLayout(answers, 1)
        #: Kept so the finished screen can take the room back -- see show_boxes.
        self.answers = answers
        self.panel = layout

        self.said = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.said.setObjectName("gameStatus")
        self.said.setWordWrap(True)
        layout.addWidget(self.said)

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(self.win.side_px(10))
        self.new_button = QtWidgets.QPushButton()
        self.new_button.setObjectName("controlButton")
        self.new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_button.setMinimumHeight(self.win.side_px(64))
        self.new_button.clicked.connect(self.start_again)
        controls.addWidget(self.new_button, 1)
        self.exit_button = QtWidgets.QPushButton()
        self.exit_button.setObjectName("controlButton")
        self.exit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.exit_button.setMinimumHeight(self.win.side_px(64))
        self.exit_button.clicked.connect(self.leave.emit)
        controls.addWidget(self.exit_button, 1)
        layout.addLayout(controls)
        return panel

    def _font(self, words, size, bold=False):
        """In the PANEL'S pixels. pillar_match sizes these in the main screen's and is saved
        by its stylesheet; sizing them right here means the two agree instead of one quietly
        overriding the other."""
        font = QtGui.QFont(Fonts.for_panel(words))
        font.setPixelSize(max(12, self.win.side_px(size)))
        if bold:
            font.setWeight(QtGui.QFont.Weight.Bold)
        return font

    def start_again(self) -> None:
        self.waiting.stop()
        self.game.restart()
        self.retell()

    def touched(self, which: int) -> None:
        # Touching anything on the finished screen plays again, which is what the ring press
        # used to do from here. It goes straight to start_again() now rather than through a
        # model press() that no longer exists.
        if self.game.done:
            self.start_again()
        elif self.game.answer(which) == ANSWERED:
            self.win.effects.play("right" if self.game.right else "wrong")
            self.settled()

    def press(self, action: str = "") -> None:
        """BACK leaves. NOTHING ELSE DOES ANYTHING, and that is what Harry asked for.

        Word for word the same as build_the_salaah.Screen.press and prayer_day_journey's, and
        for the same reason: the ring's job on this mat is the prayer steps, and a game played
        on two touchscreens has no one-button reading. Answering, playing again and leaving are
        each a thing to touch on the panel beside the map.

        The ring is not dead on this screen, only the playing of it -- BACK still gets you out,
        as it does from every other game.
        """
        from .buttons import BACK
        if action == BACK or str(action).lower() in ("back", "exit", "escape"):
            self.leave.emit()

    def settled(self) -> None:
        if self.game.locked:
            self.waiting.start(self.SHOWN)
        self.retell()

    def go_on(self) -> None:
        self.game.go_on()
        self.retell()

    def retell(self) -> None:
        t, game = self.win.t, self.game
        self.title.setText(t("qiblaquest.title"))
        self.new_button.setText(t("qiblaquest.new_game"))
        self.exit_button.setText(t("qiblaquest.exit"))
        self.map_note.setText("" if self.map.ready else t("qiblaquest.map_missing"))
        if game.done:
            self.where.setText("")
            self.city.setText("")
            self.question.setText(t("qiblaquest.done", score=game.score, of=game.rounds))
            self.said.setText(t("qiblaquest.again"))
        else:
            self.where.setText(t("corner.item", at=game.at + 1, of=game.rounds))
            named = t(f"qiblaquest.city.{game.round.city}")
            self.city.setText(named)
            self.question.setText(t("qiblaquest.question", city=named))
            if game.chosen is None:
                # NOTHING, where this used to say "wait for your answer to glow, then press
                # the ring". The answers are on a touchscreen now and that is how this is
                # played; the question is directly above the four boxes and says it already.
                # The glow and the ring both still work -- a ring press still answers whichever
                # box is lit -- so nothing has been taken away, but a child should not be told
                # to wait for a light when they can simply press the answer. Left blank rather
                # than reworded because a new sentence would be nine unreviewed translations.
                self.said.setText("")
            else:
                direction = t(f"qiblaquest.direction.{game.round.answer}")
                self.said.setText(t("qiblaquest.right" if game.right else "qiblaquest.wrong",
                                    direction=direction))
            self.map.set_point(game.round.point)
        self.title.setFont(self._font(self.title.text(), 40, True))
        self.where.setFont(self._font(self.where.text(), 22, True))
        self.city.setFont(self._font(self.city.text(), 32, True))
        self.question.setFont(self._font(self.question.text(), 26))
        self.said.setFont(self._font(self.said.text(), 24))
        self.new_button.setFont(self._font(self.new_button.text(), 28, True))
        self.exit_button.setFont(self._font(self.exit_button.text(), 28, True))
        self.show_boxes()
        # No `changed` signal in this file -- retell IS what runs after
        # every change, so the question is asked from here.
        self._look_for_a_win()

    def show_boxes(self) -> None:
        game = self.game
        for i, box in enumerate(self.boxes):
            if game.done:
                # HIDDEN AT 2.65, NOT JUST EMPTIED. Blanking the text and the drawing left four
                # large rounded rectangles filling the panel under "You found 5 out of 5
                # directions", which reads as a screen that has not finished loading rather
                # than a game that has finished. Pre-existing and not a 2.62 regression: 2.61
                # did the same thing with four empty bars, found by rendering that version from
                # the proven tree rather than by assuming the newer code was at fault.
                box.setText("")
                box.point = ""
                box.set_state(DirectionBox.IDLE)
                box.hide()
                continue
            box.show()
            box.point = game.choices[i]
            box.setText(self.win.t(f"qiblaquest.direction.{game.choices[i]}"))
            if not game.locked:
                # NO ACTIVE STATE BEFORE ANYBODY HAS TOUCHED ANYTHING, since 2.58. This marked
                # where the ring's highlight was resting, and it moved on its own every 1.35
                # seconds so it read as a thing in motion rather than a claim. With the ring
                # gone it would mark `active` -- which starts at 0 -- from the moment the round
                # opened: a border the game draws round one of four answers, before a finger
                # has gone near it, for a child to read as a hint.
                #
                # Exactly the fault found on the prayer day journey when its ring went. Found
                # there by a test rather than by looking, which is why the same test is on this
                # screen now.
                box.set_state(DirectionBox.IDLE)
            elif i == game.correct:
                box.set_state(DirectionBox.RIGHT)
            elif i == game.chosen:
                box.set_state(DirectionBox.WRONG)
            else:
                box.set_state(DirectionBox.IDLE)

        # AND THE SPACE GOES BACK TO THE MESSAGE. Hiding the boxes alone left the panel blank
        # from the score to the buttons -- about 1,400 pixels of nothing, which reads as a
        # screen that failed to load rather than a game that finished. Rendered and looked at
        # before and after, because the first attempt at this fix was worse than the fault.
        #
        # The grid keeps its stretch even with every child hidden, so the room has to be handed
        # over explicitly rather than merely emptied. BOTH halves are needed and the second was
        # found by measuring, not by reading: with only setStretchFactor the finished screen
        # still left a 699px hole between the score and "Press to play again", because a
        # QGridLayout whose ROWS carry a stretch reports itself as wanting to expand however
        # many of its children are hidden. Measured at 1080x1920 with a real side screen -- the
        # companion-resized-by-hand harness lies about this panel and has done before.
        for n in range(2):
            self.answers.setRowStretch(n, 0 if game.done else 1)
        self.panel.setStretchFactor(self.answers, 0 if game.done else 1)
        # AND THE TWO LABELS THAT CARRY NOTHING. retell() blanks `where` and `city` on the
        # finished screen; blank is not the same as gone, and they were holding 132px of the
        # room above the score. Same fault as the boxes, same fix.
        self.where.setVisible(not game.done)
        self.city.setVisible(not game.done)
        self.question.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Expanding if game.done
            else QtWidgets.QSizePolicy.Policy.Preferred)

    def follow_theme(self) -> None:
        c = palette()
        radius = self.win.side_px(11)
        edge = self.win.side_px(3)
        # TYPE SIZES IN THE PANEL'S OWN PIXELS, and paper AND ink rather than panel and paper.
        # Both of those have been got wrong twice in this app: a panel styled background:panel
        # with color:paper reads as black on #1C1C1C after dark, which measured 1.1 to 1, and
        # a button whose border is its own fill has no visible edge at all. paper and ink are
        # the one pair this palette guarantees to be opposites in both themes.
        title = self.win.side_px(40)
        body = self.win.side_px(26)
        city = self.win.side_px(32)
        label = self.win.side_px(28)
        self.companion.setStyleSheet(
            f"QWidget#qiblaQuestCompanion {{ background: {c.paper}; color: {c.ink}; }}"
            f"QLabel {{ color: {c.ink}; background: {c.paper}; }}"
            f"QPushButton#controlButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; border-radius: {radius}px; }}"
            f"QPushButton#controlButton:pressed {{ background: {c.pressed}; color: {c.ink}; }}"
            f"QLabel#gameTitle {{ font-size: {title}px; font-weight: bold; }}"
            f"QLabel#gameCity {{ font-size: {city}px; font-weight: bold; }}"
            f"QLabel#gameStatus {{ font-size: {body}px; }}"
            f"QPushButton#controlButton {{ font-size: {label}px; font-weight: bold; }}")
        for box in self.boxes:
            box.update()
        self.map.update()
        self.retell()
        self.update()

    def showEvent(self, event):
        self.win.effects.arm()
        self.follow_theme()
        super().showEvent(event)

    def hideEvent(self, event):
        self.waiting.stop()
        super().hideEvent(event)

    def _look_for_a_win(self) -> None:
        """Runs after every change. See salaah/winning.py for why it is once and not always."""
        announce_if_won(self, self.game.done)
