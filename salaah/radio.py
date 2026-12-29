"""Radio: a short list of stations, and one of them playing.

WHY THIS AND NOT A SHELF OF RECORDINGS, which is the whole design of it.

The tile here was Nasheeds until 1.70, and that section existed in an awkward shape: the mat
could not ship any recordings, because the artists worth listening to are on labels and the
"copyright free" collections of them are put up by people who do not hold the rights, so it
was a player pointed at a folder the owner had to fill themselves. A shelf with nothing on it
and a note explaining why.

A station is the other way round. Nothing is copied, nothing is stored, nothing is passed on:
the mat opens a public stream the way a radio set does, and the station carries its own music
licences because broadcasting is what it does. Harry: "this way i dont need to store anything,
no violation etc". He is right, and the Zain Bhikha question goes with it.

TWO THINGS THAT FOLLOW FROM IT BEING A RADIO.

It needs the internet, which the mat may not have -- and "has a Wi-Fi network" is not the same
as "can reach anything", which is a distinction network.py already makes. With nothing to
reach, the screen says so and offers the way to the Wi-Fi screen rather than listing stations
that cannot play.

And a station can be off the air. A file either plays or is missing; a stream can be listed,
addressed correctly, and simply not answer this evening. So the screen waits a couple of
seconds and then says that one is not answering -- see audio.Stream.

WHAT IS IN THE LIST. assets/content/radio/stations.json, which ships and can be replaced by a
release when an address changes, because they do: stations move host and the old URL goes
quiet. tools/check_stations.py is how that is found out before somebody's child finds it out.
"""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

from .audio import Stream
from .pager import AT, TOUCHED, Arrow
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal

# A station's square, at 1080p: how big it is allowed to get, and how little it may shrink
# to before the grid gives up a column instead. The number of columns follows from those two
# and how many stations there are -- see RadioScreen.across.
BOX_MOST = 400
BOX_LEAST = 240
BOX_GAP = 24
# HOW MUCH MORE AIR GOES BETWEEN THE ROWS THAN BETWEEN THE COLUMNS. Harry: "in the radio
# section with the 10 icons, there is only a thin space separating top row with bottom row,
# make space bigger by 300%" -- so four times BOX_GAP, down only. Sideways it stays at
# BOX_GAP, because the width arithmetic in across() and the square's side are both built on
# that number and the columns did not need moving.
ROW_GAP_TIMES = 4
# What is kept clear down each side of the block, at 1080p. It was 20 while there were four
# squares to a row and they were capped at 400, so the block came nowhere near the edges and
# the number never had to be right. Five to a row is decided by the width, so it does: at 20
# the ten squares came within 22 points of both edges and read as a grid run off the screen
# rather than a block standing on it.
BOX_SIDE_ROOM = 40
# The white line round a square, and how round its corners are. Bold, as asked: this is the
# same look as the tiles on the 7" menu, which is where somebody has just come from.
BOX_EDGE = 6
BOX_ROUND = 18
# 3.44: EIGHT TO A PAGE, with < and >. Harry, 26 December 2026: "could i have a 8 grid for radio
# page & the same < & > buttons. there are 12 on there and its crowded", then "also make this
# random aswell". Harry's new pictures carry their own margin, so they are drawn to the whole card.
PER_PAGE, PAGE_ACROSS = 8, 4
#: Kept clear under two rows for "stop in 30 minutes": the block is centred, so twice over.
UNDER_A_PAGE = 90


# How much of the square the logo is allowed, across and down, inside the border. Short of
# the whole of it on purpose: these are marks drawn by as many different people as there are
# stations, and the breathing room is what makes them look like one set.
#
# Wider than tall because the allowances do different jobs. A square or upright mark is
# settled by the height and never comes near the width, so the width only ever binds on the
# wide ones -- Unity FM's wordmark is nearly four times as wide as it is tall -- and holding
# them to the same 0.74 made them small in a way that read as a worse logo rather than a
# wider one.
LOGO_WIDE = 1.0
LOGO_TALL = 1.0


# THE FILL OF A STATION THAT IS NOT PLAYING, IN COLOUR (3.20). Near-black warmed towards the
# page's ink teal (#20463F), as Harry asked in the mock-up: dark enough that the thin marks
# (Mishary's line portrait, Radio Seerah's mosque, Inspire FM) keep the contrast black gave them.
CARD_FILL = "#13231F"


# HOW LONG IT PLAYS FOR WHEN ASKED TO STOP BY ITSELF, in minutes, and how a dropped station is
# rejoined: how many seconds to wait before each go, and how long it must then play before the
# goes are counted from the beginning again. A Wi-Fi blip is over in a second or two; a station
# that has gone off the air will not be back within all three, and the screen says so.
STOP_AFTER = 30
AGAIN_AFTER = (1.0, 3.0, 6.0)
STEADY = 30.0


class StationBox(QtWidgets.QAbstractButton):
    """One station: a square with a bold white border and the station's mark in the middle.

    Painted rather than built out of a styled QPushButton with a label or two inside it,
    because what goes in the square has to stay inside it at whatever size the grid hands it,
    and because what goes in the square is not always the same thing: the logo if there is
    one, the name wrapped across two or three lines if there is not, and underneath either of
    them, when it happens, the word that the station is not answering. A stylesheet cannot
    wrap a button's text, and a button with labels laid out inside it stops being one thing
    to press.

    THE LOGO IS A STENCIL, not a picture -- see assets/content/radio/logos/README.md. Only
    its alpha is kept, and the ink is painted through it here, at the moment of drawing. That
    is what lets one file be black on the day screen, white on the night one and white again
    over the red of the station that is playing, instead of three files that have to be kept
    in step with each other and with the theme.

    Red when it is playing -- the colour the mat uses for the thing happening now, the same
    as a lit prayer arch or a station's row before this was squares.
    """

    def __init__(self, window, station: dict):
        super().__init__()
        self.win = window
        self.station = station
        self.about = station.get("about", "")
        # Set when this station was pressed and nothing came back. Kept as a fact of its own
        # rather than worked out from the line of text, which is what the first version did:
        # the message and the station's own description went through the same field and the
        # square had to compare its text against a translation to know which it was holding.
        self.silent = False
        # Pressed, and not heard yet. Its border breathes towards red until the sound begins,
        # and only then does the square turn red: red means that you can hear it.
        self.waiting = False
        self.logo = QtGui.QPixmap(station["logo"]) if station.get("logo") else QtGui.QPixmap()
        if self.logo.isNull():
            self.logo = None
        #: The station's mark in its own colours, for the colour theme. A stencil cannot do
        #: this: a stencil has had its colour thrown away so the mat can paint its own ink
        #: through the shape, and the whole point here is the colour. So it is a second file
        #: beside the first, cut out of Harry's coloured radio sheet by
        #: tools/radio/install_colour.py, and it is DRAWN rather than painted through.
        self.painted: QtGui.QPixmap | None = None
        if station.get("logo"):
            spot = Path(station["logo"])
            bright = spot.with_name(f"{spot.stem}-colour{spot.suffix}")
            if bright.is_file():
                shown = QtGui.QPixmap(str(bright))
                self.painted = None if shown.isNull() else shown
        # The name is set on the button even when it is never drawn: it is what the station
        # is called, and anything that asks a button what it says -- a test, a screen reader,
        # somebody debugging a list of six identical squares -- should get an answer.
        self.setText(station["name"])
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def stencilled(self, where: QtCore.QRect, ink: QtGui.QColor) -> QtGui.QPixmap:
        """The logo at [where]'s size, in [ink].

        Scaled and tinted every time it is drawn rather than kept: a square is repainted when
        it is pressed, when the theme turns over and when the grid is relaid, which is not
        often enough to be worth a cache, and a cache here is six pixmaps per window held for
        the life of the app on a machine with a gigabyte in it. The scale is the expensive
        half and the raster engine does it at the size asked for, once.
        """
        small = self.logo.scaled(where.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        # SourceIn keeps what is already there as a shape and replaces its colour, which is
        # the whole trick: the alpha survives, including the soft edge of every stroke, and
        # the white underneath it is thrown away.
        p = QtGui.QPainter(small)
        p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(small.rect(), ink)
        p.end()
        return small

    def say(self, about: str) -> None:
        """The line under the name, on a square that has no logo: what the station carries."""
        if about != self.about:
            self.about = about
            self.update()

    def not_answering(self, yes: bool) -> None:
        """Whether this station was pressed and stayed silent. The one thing a square says in
        words now, and it only says it when something has gone wrong."""
        if yes != self.silent:
            self.silent = yes
            self.update()

    def hold_on(self, yes: bool) -> None:
        """Whether this station has been pressed and is still being reached."""
        if yes != self.waiting:
            self.waiting = yes
            self.update()

    def paintEvent(self, _):
        # Imported here rather than at the top: ui imports this module, so a plain import
        # would close the circle. The same dodge duaboard uses for ARABIC_ONLY.
        from .theme import palette
        from .ui import BRICK
        c = palette()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        edge = max(2, self.win.px(BOX_EDGE))
        box = QtCore.QRectF(self.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2)
        # IN COLOUR (3.09) A STATION IS A DARK CARD ON THE PARCHMENT, like the menu tiles: the
        # coloured logos were drawn for black and their pale parts vanish on cream.
        card = c.colour
        line, thick = QtGui.QColor(c.line if card else c.ink), float(edge)
        if self.waiting:
            # Once in a second and a half, slowly, and never quite back to how it was: a border
            # that flashed would say that something is wrong.
            much = 0.6 - 0.4 * math.cos(2 * math.pi * time.monotonic() / 1.5)
            to = QtGui.QColor(BRICK)
            line = QtGui.QColor(*(int(a + (b - a) * much) for a, b in
                                  zip(line.getRgb()[:3], to.getRgb()[:3])))
            thick = edge * (1 + 0.5 * much)
        pen = QtGui.QPen(line)
        pen.setWidthF(thick)
        p.setPen(pen)
        if card:
            idle = QtGui.QColor("#333333" if self.isDown() else CARD_FILL)
        else:
            idle = QtGui.QColor(c.pressed if self.isDown() else c.paper)
        p.setBrush(QtGui.QColor(BRICK) if self.isChecked() else idle)
        p.drawRoundedRect(box, self.win.px(BOX_ROUND), self.win.px(BOX_ROUND))

        room = box.adjusted(edge * 2, edge * 2, -edge * 2, -edge * 2)
        ink = QtGui.QColor("white") if (self.isChecked() or card) else QtGui.QColor(c.ink)
        quiet = (QtGui.QColor("#F0D6D3") if self.isChecked()
                 else QtGui.QColor("#BBBBBB") if card else QtGui.QColor(c.soft))

        # One line of text ever gets drawn on a square now, and only when something is wrong:
        # that the station is not answering. Harry: "the icons should be self explanatory so
        # no text needed underneath". A fault is not self-explanatory, so the message keeps
        # its place and the logo moves up out of its way to make the room.
        trouble = self.win.t("radio.silent") if self.silent else ""
        under = QtCore.QRectF(room.x(), room.bottom() - room.height() * 0.22,
                              room.width(), room.height() * 0.22)
        if trouble:
            room = QtCore.QRectF(room.x(), room.y(), room.width(), room.height() * 0.76)

        if self.logo is not None:
            shape = QtCore.QRect(0, 0, int(room.width() * LOGO_WIDE),
                                 int(room.height() * LOGO_TALL))
            # IN COLOUR, THE MARK IS DRAWN AS IT IS -- but only while the station is not
            # playing. A playing square turns red, and a mark in its own colours on red is
            # two brand colours fighting; the stencil in white reads cleanly on it, which is
            # what the red is for. So colour gives way at exactly the moment something else
            # has to be legible.
            if self.painted is not None and c.colour and not self.isChecked():
                drawn = self.painted.scaled(shape.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            else:
                drawn = self.stencilled(shape, ink)
            p.drawPixmap(int(room.center().x() - drawn.width() / 2),
                         int(room.center().y() - drawn.height() / 2), drawn)
        else:
            # No artwork for this one, which is what every station had before 1.74: its name
            # as large as it will go, wrapped, and the line about what it carries underneath.
            name = QtCore.QRectF(room.x(), room.y(), room.width(),
                                 room.height() * (1.0 if trouble else 0.66))
            p.setPen(ink)
            p.setFont(self.fitted(self.station["name"], name, bold=True,
                                  most=int(room.height() * 0.22)))
            p.drawText(name, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                       self.station["name"])
            if self.about and not trouble:
                p.setPen(quiet)
                said = QtCore.QRectF(room.x(), room.bottom() - room.height() * 0.30,
                                     room.width(), room.height() * 0.30)
                p.setFont(self.fitted(self.about, said, bold=False,
                                      most=int(room.height() * 0.11)))
                p.drawText(said, int(Qt.AlignmentFlag.AlignHCenter
                                     | Qt.AlignmentFlag.AlignTop
                                     | Qt.TextFlag.TextWordWrap), self.about)

        if trouble:
            p.setPen(quiet)
            p.setFont(self.fitted(trouble, under, bold=False,
                                  most=int(under.height() * 0.46)))
            p.drawText(under, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                       trouble)

    def fitted(self, words: str, where: QtCore.QRectF, bold: bool, most: int) -> QtGui.QFont:
        """The largest size that puts [words] inside [where], wrapped, and no larger."""
        font = QtGui.QFont(self.win.pack_face())
        font.setBold(bold)
        size = max(10, most)
        while size > 10:
            font.setPixelSize(size)
            metrics = QtGui.QFontMetrics(font)
            needs = metrics.boundingRect(where.toRect(),
                                         int(Qt.AlignmentFlag.AlignCenter
                                             | Qt.TextFlag.TextWordWrap), words)
            if needs.height() <= where.height() and needs.width() <= where.width():
                break
            size -= 2
        font.setPixelSize(size)
        return font


class EmptyBox(QtWidgets.QWidget):
    """A square with nothing in it, so that a short page keeps its stations where eight would be."""

    def __init__(self, window):
        super().__init__()
        self.win = window

    def paintEvent(self, _):
        from .theme import palette
        c = palette()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        edge = max(2, self.win.px(BOX_EDGE))
        box = QtCore.QRectF(self.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2)
        pen = QtGui.QPen(QtGui.QColor(c.line))
        pen.setWidthF(edge)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, self.win.px(BOX_ROUND), self.win.px(BOX_ROUND))


class PageArrow(Arrow):
    """The menus' < and >, at either end of this screen. The menus put theirs over a drawing;
    there is no drawing here, so they are placed as if one of the same shape filled the screen, and
    (3.53) at the height the menus have theirs, over the corners of the lower row."""

    def place(self) -> None:
        screen = self.menu
        k = min(screen.width() / 1980, screen.height() / 1080)
        side = max(1, round(TOUCHED * k))
        x, y = AT[self.which]
        where = QtCore.QRect(0, 0, side, side)
        where.moveCenter(QtCore.QPoint(round((screen.width() - 1980 * k) / 2 + x * k),
                                       round((screen.height() - 1080 * k) / 2 + y * k)))
        where.moveLeft(max(0, min(where.left(), screen.width() - side)))
        self.setGeometry(where)
        self.raise_()


class StopAfter(QtWidgets.QAbstractButton):
    """The one other thing on this screen, and only while a station is playing: stop by itself.

    A station plays until it is turned off, on through the screens going dark, which is as Harry
    asked. It also means the Qur'an put on at bedtime is still going at four in the morning. One
    press and it stops in half an hour; press again and it does not.

    ON THIS SCREEN AND NOT ON THE 7", which is showing the menu the whole time the radio is up
    because that is the way out of here. It lies in the empty space under the stations, so
    nothing moves when it comes and goes.
    """

    def __init__(self, window, parent):
        super().__init__(parent)
        self.win = window
        self.left: int | None = None        # whole minutes, or None when it is not set
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("radioStopAfter")
        self.tell(None)

    def tell(self, left: int | None) -> None:
        said = (self.win.t("radio.stop_after", n=STOP_AFTER) if left is None
                else self.win.t("radio.stops_in", n=left))
        if left != self.left or said != self.text():
            self.left = left
            self.setText(said)
            self.setFixedSize(self.sizeHint())
            self.update()

    def face(self) -> QtGui.QFont:
        font = QtGui.QFont(self.win.pack_face())
        font.setBold(True)
        font.setPixelSize(max(12, self.win.px(26)))
        return font

    def sizeHint(self) -> QtCore.QSize:
        words = QtGui.QFontMetrics(self.face()).horizontalAdvance(self.text())
        return QtCore.QSize(words + self.win.px(118), self.win.px(66))

    def paintEvent(self, _):
        from .theme import palette
        c, on = palette(), self.left is not None
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        edge = max(2, self.win.px(3))
        box = QtCore.QRectF(self.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2)
        pen = QtGui.QPen(QtGui.QColor(c.green if on else c.line if c.colour else c.ink))
        pen.setWidthF(edge)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(c.pressed if self.isDown() else c.green if on else c.paper))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        # A new moon: this is for the end of the day.
        ink = QtGui.QColor(c.paper if on else c.ink)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        size = box.height() * 0.46
        at = self.win.px(32)
        moon = QtCore.QRectF(box.right() - at - size if rtl else box.x() + at,
                             box.center().y() - size / 2, size, size)
        whole, bite = QtGui.QPainterPath(), QtGui.QPainterPath()
        whole.addEllipse(moon)
        bite.addEllipse(moon.translated(size * 0.34, -size * 0.14))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawPath(whole.subtracted(bite))
        p.setPen(ink)
        p.setFont(self.face())
        gap = self.win.px(16)
        words = (QtCore.QRectF(box.x() + gap, box.y(), moon.x() - gap * 2, box.height()) if rtl
                 else QtCore.QRectF(moon.right() + gap, box.y(),
                                    box.right() - moon.right() - gap * 2, box.height()))
        p.drawText(words, int(Qt.AlignmentFlag.AlignCenter), self.text())


class Stations:
    """The stations on the list, off the disk, and whether anybody has checked them."""

    def __init__(self, assets: Path):
        self.path = Path(assets) / "content" / "radio" / "stations.json"
        self._items: list[dict] | None = None
        self._reviewed = True

    @property
    def there(self) -> bool:
        return self.path.is_file()

    @property
    def reviewed(self) -> bool:
        """False until somebody has actually listened to every station on the list."""
        self.items
        return self._reviewed

    @property
    def items(self) -> list[dict]:
        if self._items is not None:
            return self._items
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._items = []
            return self._items
        self._reviewed = bool(raw.get("reviewed", True))
        out = []
        for row in raw.get("stations", []):
            # A station with no address is not a station. It would draw a row that does
            # nothing, which is worse than a list one shorter.
            if not isinstance(row, dict) or not str(row.get("url", "")).strip():
                continue
            key = str(row.get("key", ""))
            # The artwork is found by name rather than named in the row: a station's logo is
            # logos/<key>.png or there isn't one, and a station added to this file by hand --
            # which is the point of it being a file -- needs no second entry to remember. A
            # missing file is not a fault; the square carries the station's name instead,
            # which is what all of them did until 1.74.
            logo = self.path.parent / "logos" / f"{key}.png"
            out.append({
                "key": key,
                "name": str(row.get("name", "")) or key,
                "url": str(row["url"]).strip(),
                "about": str(row.get("about", "")),
                "country": str(row.get("country", "")),
                "lang": str(row.get("lang", "")),
                "logo": str(logo) if key and logo.is_file() else "",
            })
        self._items = out
        return self._items


class RadioScreen(QtWidgets.QWidget):
    """The stations, with one playing at a time.

    The same shape as the shelf it replaces: press one to play it, press the one that is
    playing to stop. No queue and no shuffle -- this is a radio on a prayer mat and a child
    picks a station.

    NOTHING ON IT BUT THE STATIONS, as of 1.75: no heading, no way out. Harry asked for both
    to go, and they can go here where they could not on any other screen, because the way out
    is on the other screen -- the 7" panel beside the mat is showing the menu the whole time,
    and touching any tile on it leaves. A heading saying "Radio" over eight station logos was
    saying what the pictures already say, and a Back button was a ninth thing to press on a
    screen whose whole point is that you press a station.

    Leaving still stops the sound: hideEvent does that, and it fires whichever way you leave.
    """

    wifi = Signal()         # "connect Wi-Fi" was pressed: the window knows where that is

    def __init__(self, window, stations: Stations):
        super().__init__()
        self.win = window
        self.stations = stations
        self.player = Stream(volume=window.settings.volume)
        self.playing: dict | None = None
        #: The station the ring's middle button brings back -- the last one pressed. Kept apart
        #: from `playing`, which is None the moment it is stopped. See middle().
        self.last: dict | None = None
        # The station that was pressed and did not answer, kept until something else is.
        # Not worked out from `playing` when the row is drawn: a station that has fallen
        # silent is no longer playing, so the two cannot be the same fact, and the version
        # that tried showed the message for one repaint and then lost it again.
        self.silent: dict | None = None
        self.rows_for: list[dict] = []
        self.boxes: list[StationBox] = []
        self.empties: list[EmptyBox] = []
        self.columns = 0
        # What the mat could reach when it was last asked. True to begin with: a screen that
        # opens saying "connect to Wi-Fi" and then fills in with stations a second later
        # looks broken, where one that lists them and then says it cannot reach them reads
        # as the truth arriving.
        self.reachable = True
        self.errand = None
        self.setObjectName("radioScreen")

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setObjectName("listScroll")      # the wide, touchable slider
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        inner.setObjectName("radioRoot")
        # A grid of squares rather than a list of rows, as Harry asked. Centred, and -- with
        # the heading gone -- centred down the screen as well, because there is no longer
        # anything for the block to sit under. Stretch above and below rather than only
        # below, so eight squares are a block in the middle of the screen and not a block
        # pushed against the top of it.
        held = QtWidgets.QVBoxLayout(inner)
        held.setContentsMargins(window.px(BOX_SIDE_ROOM), window.px(20),
                                window.px(BOX_SIDE_ROOM), window.px(20))
        self.rows = QtWidgets.QGridLayout()
        self.rows.setHorizontalSpacing(window.px(BOX_GAP))
        self.rows.setVerticalSpacing(window.px(BOX_GAP * ROW_GAP_TIMES))
        self.rows.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        held.addStretch(1)
        held.addLayout(self.rows)
        held.addStretch(1)
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll, 1)

        # What the screen says when there is nothing to reach: not an error, a next step. The
        # button goes to the Wi-Fi screen the mat already has, which is one touch rather than
        # a notice saying "connect to Wi-Fi" and leaving somebody to find where.
        self.offline = QtWidgets.QWidget()
        off = QtWidgets.QVBoxLayout(self.offline)
        off.addStretch(1)
        self.offline_said = QtWidgets.QLabel(window.t("radio.offline"))
        self.offline_said.setObjectName("soonText")
        self.offline_said.setWordWrap(True)
        self.offline_said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        off.addWidget(self.offline_said)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        self.wifi_button = QtWidgets.QPushButton(window.t("radio.connect"))
        self.wifi_button.setObjectName("updateButton")      # the mat's big red block
        self.wifi_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.wifi_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wifi_button.clicked.connect(self.wifi.emit)
        row.addWidget(self.wifi_button)
        row.addStretch(1)
        off.addSpacing(window.px(24))
        off.addLayout(row)
        off.addStretch(1)
        outer.addWidget(self.offline, 1)

        # Watches the station that is playing: whether it answered, and whether it has since
        # fallen over. Both are the same question asked at different moments.
        self.watch = QtCore.QTimer(self)
        self.watch.setInterval(400)
        self.watch.timeout.connect(self.look)
        #: Whether the station can be heard, and since when. Asked of the player: see audio.Ear.
        self.heard = False
        self.heard_since: float | None = None
        #: How many times a dropped station has been rejoined, and when to do it next.
        self.goes = 0
        self.again_at: float | None = None
        #: When to stop by itself, or None.
        self.stop_at: float | None = None
        # Only while a station is being reached, and only the one square.
        self.breath = QtCore.QTimer(self)
        self.breath.setInterval(60)
        self.breath.timeout.connect(self.breathe)
        self.stop_after = StopAfter(window, self)
        self.stop_after.clicked.connect(self.set_the_stop)
        self.stop_after.hide()

        #: The stations in the order they are dealt, by key, and the page that is showing.
        self.luck = random.Random()
        self.dealt: list[str] = []
        self.page = 0
        self.arrows = []
        folder = Path(window.assets) / "children" / "pager"
        for which, by in (("prev", -1), ("next", 1)):
            arrow = PageArrow(self, which, folder)
            arrow.clicked.connect(lambda _=False, b=by: self.turn(b))
            arrow.hide()
            self.arrows.append(arrow)

    # Which stations are on the page

    def in_order(self) -> list[dict]:
        """Every station, in the order dealt. One the deal has not seen goes at the end."""
        place = {key: n for n, key in enumerate(self.dealt)}
        return sorted(self.stations.items, key=lambda s: place.get(s["key"], len(place)))

    @property
    def pages(self) -> int:
        return max(1, math.ceil(len(self.stations.items) / PER_PAGE))

    def shuffle(self) -> None:
        """Opened from the front: a new order, from the first page. A station that is playing
        goes first, so that it never has to be hunted for to be stopped."""
        keys = [s["key"] for s in self.stations.items]
        was = list(self.dealt) or keys
        dealt = list(was)
        while len(keys) > 1 and dealt == was:
            dealt = self.luck.sample(keys, len(keys))
        if self.playing is not None:
            dealt.remove(self.playing["key"])
            dealt.insert(0, self.playing["key"])
        self.dealt, self.page = dealt, 0
        self.fill()

    def turn(self, by: int) -> None:
        self.win.stir()
        self.page = (self.page + by) % self.pages
        self.fill()

    # What is on the list

    # Can this mat reach anything

    def online(self) -> bool:
        """What the screen last heard. Never asked here and now -- see ask_the_network."""
        return self.reachable

    def ask_the_network(self) -> None:
        """Find out whether the mat can reach anything, off this thread.

        Off the thread because the test is a name lookup, and a name lookup on a mat with no
        route anywhere can sit there for several seconds before it gives up. On the screen's
        own thread that is the whole app stopped -- including the clock -- at the exact
        moment somebody has pressed a tile. So the stations are listed on what was last
        heard, and the answer rearranges the screen when it arrives.

        One errand at a time: pressing the tile twice should not start two lookups.
        """
        if self.errand is not None and self.errand.isRunning():
            return
        from .network import Wifi
        from .wifiscreen import Errand
        if getattr(self.win, "wifi", None) is None:
            self.win.wifi = Wifi()
        wifi = self.win.wifi
        self.errand = Errand(lambda: wifi.there() and wifi.online())
        self.errand.done.connect(self.heard_back)
        self.errand.start()

    def heard_back(self, answer) -> None:
        was, self.reachable = self.reachable, answer is True
        if was != self.reachable:
            self.fill()

    def across(self, how_many: int) -> int:
        """How many squares to a row.

        As square an arrangement as the stations allow -- four go two by two, nine go three
        by three -- and then as many as the screen can take at a size worth pressing. The
        block is squarer than a single row of eight would be, and it grows down the screen
        rather than off the side of it as the list gets longer.

        WITH NO GAP IN IT, which is the part that is not just the square root. Eight stations
        rounded up to three a row is three, three and two: a block with a corner missing,
        which reads as a station having failed to load rather than as eight stations. So the
        count that divides the list evenly is preferred, taking the first one at or above the
        square root -- eight goes four and four, six goes three and three, nine stays three
        by three. A prime number of stations has no such count worth having (seven would go
        in one long row), so past twice the square root it gives up and takes the ragged
        block, which is the better of the two bad answers.

        AND SHORT ENOUGH TO SEE ALL OF, since twelve. Twelve go four by three by the sum above,
        and three rows of squares are taller than the screen: the page slid, and the button
        under the stations lay on top of them. So if there is a wider block with no gap in it
        that is not too tall, that is the one. Twelve go six and six, as Harry asked, 26
        December 2026. Where there is no such block, the answer is what it always was.
        """
        if how_many < 1:
            return 1
        tidy = math.ceil(math.sqrt(how_many))
        room = max(self.width() - self.win.px(2 * BOX_SIDE_ROOM),
                   self.win.px(BOX_LEAST))
        fits = max(1, (room + self.win.px(BOX_GAP))
                   // (self.win.px(BOX_LEAST) + self.win.px(BOX_GAP)))
        whole = next((n for n in range(tidy, min(how_many, 2 * tidy) + 1)
                      if how_many % n == 0), tidy)
        whole = max(1, min(whole, fits))
        if self.tall(how_many, whole) > self.height():
            whole = next((n for n in range(whole + 1, min(how_many, fits) + 1)
                          if how_many % n == 0 and self.tall(how_many, n) <= self.height()),
                         whole)
        return whole

    def side(self, across: int) -> int:
        """How big a square is with [across] to a row."""
        room = max(self.width() - self.win.px(2 * BOX_SIDE_ROOM),
                   self.win.px(BOX_LEAST))
        side = (room - self.win.px(BOX_GAP) * (across - 1)) // across
        return max(self.win.px(BOX_LEAST), min(self.win.px(BOX_MOST), side))

    def tall(self, how_many: int, across: int) -> int:
        """How much of the screen that many squares take, top to bottom, with their margins."""
        rows = math.ceil(how_many / across)
        return (rows * self.side(across) + (rows - 1) * self.win.px(BOX_GAP * ROW_GAP_TIMES)
                + 2 * self.win.px(20))

    def columns_for_a_page(self) -> int:
        """Four to a row where there are pages; else whatever suits how many there are."""
        if len(self.stations.items) <= PER_PAGE:
            return self.across(len(self.boxes))
        room = max(self.width() - self.win.px(2 * BOX_SIDE_ROOM), self.win.px(BOX_LEAST))
        fits = max(1, (room + self.win.px(BOX_GAP))
                   // (self.win.px(BOX_LEAST) + self.win.px(BOX_GAP)))
        return min(PAGE_ACROSS, fits)

    def size_the_boxes(self) -> None:
        """Every square the same size, as large as the row allows and no larger."""
        if not self.boxes:
            return
        across = self.columns_for_a_page()
        side = self.side(across)
        paged = len(self.stations.items) > PER_PAGE
        gap = self.win.px(BOX_GAP * ROW_GAP_TIMES)
        if paged:
            tallest = (self.height() - gap - 2 * self.win.px(UNDER_A_PAGE)) // 2
            side = max(self.win.px(BOX_LEAST), min(side, tallest))
        for box in self.boxes + self.empties:
            box.setFixedSize(side, side)
        # And laid out again if the number of columns has changed under a resize.
        if across != self.columns:
            self.columns = across
            for i, box in enumerate(self.boxes + self.empties):
                self.rows.addWidget(box, i // across, i % across)
        for arrow in self.arrows:
            arrow.place()

    def fill(self) -> None:
        while self.rows.count():
            old = self.rows.takeAt(0)
            if old.widget() is not None:
                old.widget().deleteLater()
        self.boxes, self.empties = [], []
        self.columns = 0
        self.page %= self.pages
        self.rows_for = self.in_order()[self.page * PER_PAGE:(self.page + 1) * PER_PAGE]
        for station in self.rows_for:
            box = StationBox(self.win, station)
            box.clicked.connect(lambda _=False, s=station: self.touched(s))
            self.boxes.append(box)
        if self.pages > 1:
            self.empties = [EmptyBox(self.win) for _ in range(PER_PAGE - len(self.boxes))]
        self.size_the_boxes()
        here = self.online() and bool(self.rows_for)
        self.scroll.setVisible(here)
        self.offline.setVisible(not here)
        self.offline_said.setText(self.win.t("radio.offline" if not self.online()
                                             else "radio.empty"))
        self.wifi_button.setVisible(not self.online())
        for arrow in self.arrows:
            arrow.setVisible(here and self.pages > 1)
            arrow.raise_()
        self.mark()

    def mark(self) -> None:
        """Show which square is playing, and whichever one is not answering."""
        for box in self.boxes:
            station = box.station
            box.setChecked(station is self.playing and self.heard)
            box.hold_on(station is self.playing and not self.heard)
            box.not_answering(station is self.silent)
            box.say(station.get("about", ""))
            box.update()
        waiting = self.playing is not None and not self.heard
        if waiting != self.breath.isActive():
            self.breath.start() if waiting else self.breath.stop()
        self.show_the_stop()

    def breathe(self) -> None:
        if self.isVisible():
            for box in self.boxes:
                if box.waiting:
                    box.update()

    # Stopping by itself

    def set_the_stop(self) -> None:
        """Pressed: stop in half an hour, or, if it was going to, do not."""
        self.win.stir()
        self.stop_at = None if self.stop_at else time.monotonic() + STOP_AFTER * 60
        self.show_the_stop()

    def show_the_stop(self) -> None:
        self.stop_after.tell(None if self.stop_at is None else
                             max(1, math.ceil((self.stop_at - time.monotonic()) / 60)))
        self.stop_after.setVisible(self.playing is not None and self.online())
        self.place_the_stop()

    def place_the_stop(self) -> None:
        """In the middle of the space under the stations, or at the foot if there is little."""
        if not self.stop_after.isVisible() or not self.boxes:
            return
        tall = self.stop_after.height()
        left = (self.width() - self.stop_after.width()) // 2
        # BETWEEN THE TWO ROWS, IN THE MIDDLE OF THE SCREEN (3.48). Harry, 27 December 2026. It was
        # placed under the last station, so on a page with one row of them it stood elsewhere. The
        # empty squares count: they hold the second row's place.
        cards = self.boxes + self.empties
        if len(cards) > self.columns > 0:
            above, below = cards[0], cards[self.columns]
            foot = above.mapTo(self, QtCore.QPoint(0, above.height())).y()
            head = below.mapTo(self, QtCore.QPoint(0, 0)).y()
            if head - foot >= tall:
                self.stop_after.move(left, foot + (head - foot - tall) // 2)
                return self.stop_after.raise_()
        last = self.boxes[-1]
        foot = last.mapTo(self, QtCore.QPoint(0, last.height())).y()
        self.stop_after.move(left, min(self.height() - tall - self.win.px(10),
                                       max(foot + self.win.px(14), (foot + self.height() - tall) // 2)))
        self.stop_after.raise_()

    # Playing one

    def touched(self, station: dict) -> None:
        if station is self.playing:
            return self.stop()
        self.play(station)

    def middle(self) -> None:
        """The ring's middle button: exactly what a finger on the lit square does.

        Harry, 9 December 2026: "when using touch, you press the radio icon it goes red and
        plays. press it again and red goes off and audio stops, so why when using the middle
        button on the ring make it pause and replay the radio in a different way, should be
        the same as touch."

        THIS REVERSES 2.70's PAUSE. The middle button used to SUSPEND the stream and rejoin it
        (Stream.hold / carry_on), which looked like nothing on the screen -- the square stayed
        red through the pause -- and was a second meaning for one action. A live station has no
        place to resume from anyway: rejoining it is starting it again. So the press now goes
        through touched(), the same door the finger uses, and the two cannot drift.

        WITH NOTHING EVER CHOSEN IT DOES NOTHING. There is no station to bring back, and
        picking one for the child would be the ring choosing what the mat plays.
        """
        if self.playing is not None:
            return self.touched(self.playing)
        if self.last is not None:
            self.touched(self.last)

    def play(self, station: dict) -> None:
        """A station was pressed. NOT WHILE THE SOUND IS OFF: the mat's level is kept while it
        is silenced, so the station came on at that level out of a mat that had been hushed. The
        press shows the volume instead, which is what has to be moved first."""
        self.win.stir()
        self.last = station
        self.silent = None
        if not self.win.settings.recitation or self.win.settings.volume <= 0:
            self.stop()
            self.win.show_that_the_sound_is_off()
            return
        self.goes = 0
        self.join(station)

    def join(self, station: dict) -> None:
        """Reach for a station, the first time or again."""
        self.again_at = None
        self.heard, self.heard_since = False, None
        self.player.volume = self.win.settings.volume
        self.playing = station if self.player.play(station["url"]) else None
        self.heard = self.player.sounding
        self.mark()
        if self.playing is not None:
            self.watch.start()

    def stop(self) -> None:
        self.player.stop()
        self.playing = None
        self.heard, self.heard_since, self.again_at, self.stop_at = False, None, None, None
        self.goes = 0
        self.watch.stop()
        self.mark()

    def quiet(self) -> None:
        """Stop, and forget that anything failed: the screen starts clean next time."""
        self.silent = None
        self.stop()

    def look(self) -> None:
        """How the station is getting on, twice a second or so.

        Red once it can be heard. If it never is, the square says that it is not answering. If it
        WAS heard and then went -- a Wi-Fi blip, most likely -- it is rejoined, three times at
        the most, with the border breathing as it did at the start; and only then is it given up,
        which is shown the same way, because to somebody stood in front of it they are the same.
        """
        if self.playing is None:
            return
        now = time.monotonic()
        if self.stop_at is not None and now >= self.stop_at:
            return self.stop()
        if self.again_at is not None:               # between one go and the next
            if now >= self.again_at:
                self.join(self.playing)
            return self.show_the_stop()
        if self.player.playing and not self.player.lost:
            was, self.heard = self.heard, self.player.sounding
            if self.heard and self.heard_since is None and self.player.proved:
                self.heard_since = now
            if self.goes and self.heard_since is not None and now - self.heard_since > STEADY:
                self.goes = 0
            return self.mark() if was != self.heard else self.show_the_stop()
        dropped = self.heard_since is not None or self.goes > 0
        self.player.stop()
        self.heard, self.heard_since = False, None
        if dropped and self.goes < len(AGAIN_AFTER):
            self.again_at = now + AGAIN_AFTER[self.goes]
            self.goes += 1
            return self.mark()
        silent = self.playing
        self.stop()
        self.silent = silent
        self.mark()

    @property
    def saying(self) -> bool:
        """Whether something is sounding, for the sleep timer.

        Always False, and that is the one deliberate difference from the shelf this replaced.
        A nasheed is a few minutes and the screens stayed on for it; a station plays until it
        is turned off, and a mat that cannot ever go dark while the radio is on is a mat left
        bright all evening. Harry asked for the sound to carry on when the screens do go
        dark, which is what this returning False gets: sleep stops the panels, not the player.
        """
        return False

    def retitle(self) -> None:
        """The language changed, or the screen is being opened. There is no heading to
        rewrite any more -- the only words left are on the Wi-Fi notice, and they are only
        ever seen by somebody who cannot reach a station."""
        self.wifi_button.setText(self.win.t("radio.connect"))
        self.fill()

    def showEvent(self, ev):
        self.fill()
        self.ask_the_network()
        super().showEvent(ev)

    def resizeEvent(self, ev):
        # The squares are sized from the screen, so a different screen is a different size.
        super().resizeEvent(ev)
        self.size_the_boxes()
        QtCore.QTimer.singleShot(0, self.place_the_stop)     # when the squares have moved

    def hideEvent(self, ev):
        """Walking off this screen stops the station -- unless the mat is going to sleep.

        A station playing on from behind the Qur'an could only be stopped by coming back here
        to find it, so leaving stops it. Sleep is not leaving: the panels go dark and the
        screen underneath is swapped back to the front door on the way, which fires this
        exactly as though somebody had walked away. Harry asked for the sound to carry on
        through that, so the one case is excepted. Waking lands at the front door with the
        radio still on, and the tile shows which station when you go back to it.
        """
        if not getattr(self.win, "asleep", False):
            self.stop()
        super().hideEvent(ev)
