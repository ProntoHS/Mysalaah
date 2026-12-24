"""The world tile: the earth turning, with the way to the Kaaba drawn on it.

What it is for. The mat already knows which way to face -- there is a compass in its frame and a
screen that lines you up with it. This answers the question behind that one, which a child asks
first and an adult never quite stops wondering: where IS it, and where am I? A bearing is a
number. A line bending across half a turning planet from your own town to Mecca is the same
fact, and it is the one you remember.

It is drawn on the mat's own place, not on Bury. Set the postcode in Settings and the line
starts from there, because a line that always started in Lancashire would be a picture rather
than an answer.

More than one mat. The screen is built to draw any number of them -- a list of places, a line
from each, and a column at the side counting them -- and for now that list holds exactly one,
this mat, because nothing tells a mat about any other. That takes a service for mats to check
in with, which is a decision about children's home locations before it is a piece of code, so
it is deliberately not here yet. What IS here is the shape it will arrive into: put more mats in
the list and the screen already draws them.

A mat can be in the list and not on the screen, because half the earth is facing away. Bury and
Sydney are a hundred and fifty-three degrees apart, so they share the visible face for six frames
out of seventy-two -- around six tenths of a second in each turn. A count of two beside a single
line would look like a mistake, so the column dims a mat's dot while it is round the back. The
number and the picture then agree with each other.

The globe itself is an animation, and everything else is drawn over the top of it frame by
frame -- see globe.py for how the app knows where anything is on it. The Kaaba end of the line
needs no marker: the animator drew one, it turns with the globe, and the measurement that places
the line was taken from that marker, so the line ends on it.

The line is dotted rather than solid because it is a route and not a border, and red because
everything drawn over the app's black and white is.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .filmsheet import KEEP, STAMP, film_now, how_it_turns
from .globe import Globe, KAABA
from .qt import QtCore, QtGui, QtWidgets, Qt
from .theme import palette

#: 3.18: the line-art globes for the light and dark themes, when their files are there.
MONO = True


@dataclass(frozen=True)
class Mat:
    """One mat on the globe: where it is, and what the column calls it.

    Only this mat is ever named. A remote one would be a dot and nothing else: a town beside a
    dot is a household, and this screen is looked at by children.
    """
    latitude: float
    longitude: float
    name: str
    mine: bool = False


class Pip(QtWidgets.QWidget):
    """The dot beside a mat's name in the column. Lit while that mat is on the near side of the
    earth and faint while it is round the back, so the count and the lines agree."""

    def __init__(self, size: int):
        super().__init__()
        self.lit = True
        self.setFixedSize(size, size)

    def light(self, on: bool) -> None:
        """Kept so the callers need not change. Since 3.11 the dot does NOT follow the globe: it
        flickered grey, blue, grey as the earth turned, which Harry asked to be taken out."""
        return

    def paintEvent(self, _):
        colours = palette()
        shade = QtGui.QColor(colours.green)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawEllipse(self.rect())


class TurningWorld(QtWidgets.QWidget):
    """The globe, and what is drawn on it."""

    def __init__(self, window, globe: Globe):
        super().__init__()
        self.win = window
        self.globe = globe
        self.mats: list[Mat] = []
        self.film: QtGui.QMovie | None = None
        self.turns = STAMP
        self.showing_colour = False
        self.open_film()
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(window.px(240))

    @property
    def there(self) -> bool:
        return self.film is not None

    @property
    def home(self) -> tuple[float, float]:
        return self.win.settings.latitude, self.win.settings.longitude

    def show_mats(self, mats: list[Mat]) -> None:
        self.mats = list(mats)
        self.update()

    def open_film(self) -> None:
        """Open the globe for the screen as it is set now.

        The colour theme has its own earth: the same seventy-two frames and the same rotation,
        drawn in colour on black instead of as black land on a white sea. It is the same
        animation re-rendered, so globe.json's fitted geometry -- the centre, the radius, the
        tilt, the longitude facing us at the start and the degrees per frame -- holds for both,
        and the line to the Kaaba lands on the marker the animator drew on either one. That is
        measured in the suite rather than assumed.
        """
        if not self.globe.there:
            return
        wanted = self.film_for_now()
        movie = QtGui.QMovie(str(wanted))
        if not movie.isValid() or movie.frameCount() < 2:
            return
        movie.setParent(self)
        # A bound method rather than a lambda, for the reason the call box learned it: a lambda
        # holding this widget outlives it, and a frame arriving after the widget has gone took
        # one of the two Qt kits down with it.
        movie.frameChanged.connect(self.turned)
        was, self.film = self.film, movie
        if was is not None:
            was.stop()
            try:
                was.frameChanged.disconnect(self.turned)
            except (TypeError, RuntimeError):
                pass
            was.setParent(None)
            was.deleteLater()
        movie.jumpToFrame(0)
        # The line drawings are already drawn in the right ink for their theme (black for light,
        # white for dark), so they are never turned inside out as the black-on-white film was.
        self.turns = KEEP if wanted.name.startswith("globe-mono") else how_it_turns(movie.currentPixmap())
        self.showing_colour = palette().colour
        self.showing_dark = palette().dark
        if self.isVisible():
            movie.start()

    def film_for_now(self) -> Path:
        """3.18: the colour theme turns the painted earth; light turns a black line drawing of
        it and dark a white one. The line drawings are rendered with the SAME geometry as the
        painting (globe.json), so the line to the Kaaba lands on the badge in all three. A mat
        without the new files keeps the painting."""
        if MONO and not palette().colour:
            inked = self.globe.folder / ("globe-mono-white.webp" if palette().dark
                                         else "globe-mono.webp")
            if inked.is_file():
                return inked
        return film_now(self.globe.film)

    def follow_theme(self) -> None:
        """The colour theme turns the painted earth; light and dark each turn a line drawing."""
        if (self.showing_colour != palette().colour
                or getattr(self, "showing_dark", None) != palette().dark):
            self.open_film()
        self.update()

    def turned(self, _frame: int) -> None:
        self.update()

    def start(self) -> None:
        if self.film is not None:
            self.film.start()

    def stop(self) -> None:
        if self.film is not None:
            self.film.stop()

    def showEvent(self, ev):
        self.start()
        super().showEvent(ev)

    def hideEvent(self, ev):
        # Off screen means stopped. A film left running is a timer waking the Pi ten times a
        # second to repaint something nobody is looking at.
        self.stop()
        super().hideEvent(ev)

    def circle(self) -> tuple[int, int, int]:
        """Where the globe is drawn in this widget: left, top, and how wide.

        CENTRED AGAIN IN 2.25, after one release against the left edge.

        2.23 moved it left because centring it put all the spare width on one side -- about
        450px of black -- while the column of names was crushed into 200px. Widening the
        column to 300 was the half of that change that was actually wanted. Moving the globe
        was the half that was not: it did not remove the black, it only moved it from the
        globe's left to its right, where it sat between the world and the column instead and
        read as a gap rather than as a margin.

        I said so in the note at the time, and Harry looked at it on the glass: "spinning
        globe in world page, needs to be recentred in screen, you were right". So the globe
        is centred and the column keeps its extra width, which is where the two halves of
        that change should have landed in the first place.
        """
        side = min(self.width(), self.height())
        return (self.width() - side) // 2, (self.height() - side) // 2, side

    def paintEvent(self, _):
        if self.film is None:
            return
        frame = self.film.currentPixmap()
        if frame.isNull():
            return
        colours = palette()
        left, top, side = self.circle()
        drawn = frame.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        if colours.dark and self.turns != KEEP:
            # The black-and-white globe is drawn black on white, like every other picture here.
            # On the dark screen it is turned inside out rather than shipped twice: one pass
            # over a 600-pixel square, ten times a second, which is nothing next to a second
            # copy of the film on every mat.
            #
            # NOT THE COLOURED ONE. Colour is a dark palette -- Harry drew the coloured artwork
            # on black -- so this test on its own turned his earth into a photographic
            # negative: blue land in an orange sea. The question is what the drawing wants,
            # which is filmsheet.how_it_turns, and a drawing in colour wants nothing done to
            # it. The same fault put the coloured mosque upside down at 2.45; this is the place
            # that sweep missed.
            shot = drawn.toImage()
            shot.invertPixels()
            drawn = QtGui.QPixmap.fromImage(shot)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.drawPixmap(left, top, drawn)

        at = self.film.currentFrameNumber()
        wide = drawn.width()

        def place(spot):
            return QtCore.QPointF(left + spot.x * wide, top + spot.y * wide)

        # Everything drawn on the globe is sized off the globe, not off the window. The screen
        # it is drawn on can be a 7" panel or a monitor, and a line that is four pixels either
        # way is a rope on one and a thread on the other.
        thick = max(2.0, wide / 85)
        # 3.00: THE MAT'S RED, not the theme's blue -- Harry: "change colour of origin point and line
        # to the same red like the others on the mat". The Back buttons and the countdown use it.
        from .ui import BRICK                  # ui imports this module, so not at the top
        red = QtGui.QColor(BRICK)
        # The casing is always the globe's own cream: the picture is the same on every theme now.
        paper = QtGui.QColor("#FCF8EC")

        def dotted(width: float, colour: QtGui.QColor) -> QtGui.QPen:
            pen = QtGui.QPen(colour, width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            # Given in units of the pen's own width, which is why the two pens are given
            # different numbers: it keeps the dots of the casing under the dots of the line.
            pen.setDashPattern([thick * 0.9 / width, thick * 2.0 / width])
            return pen

        # Every line first, then every marker, rather than each mat's pair in turn. With mats
        # close together a line would otherwise be laid over the marker of the mat beside it,
        # and a ring with a dotted line through it reads as a smudge.
        drawn_at = []
        for mat in (self.mats or [Mat(*self.home, "", True)]):
            spot = mat.latitude, mat.longitude
            run = self.globe.route(at, spot, KAABA)
            # Laid down twice: once in the background's own colour a little wider, then the red
            # over it. The route crosses land and sea, which on this globe are black and white,
            # and one red would be lost on one of them. The casing gives it an edge on whichever
            # it is crossing and disappears into the other.
            if len(run) > 1:
                line = QtGui.QPolygonF([place(s) for s in run])
                for pen in (dotted(thick * 2.1, paper), dotted(thick, red)):
                    p.setPen(pen)
                    p.drawPolyline(line)
            here = self.globe.at(at, *spot)
            if here.seen:
                drawn_at.append(place(here))

        # A ring rather than a dot: a dot on a black continent is a hole, and this has to read
        # over land and sea both.
        for middle in drawn_at:
            size = wide / 26
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QtGui.QPen(paper, thick * 2.1))
            p.drawEllipse(middle, size, size)
            p.setPen(QtGui.QPen(red, thick * 1.1))
            p.drawEllipse(middle, size, size)
            p.setBrush(red)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(middle, size * 0.36, size * 0.36)
        p.end()


class WorldScreen:
    """The globe with a line of words under it.

    Not a widget itself, deliberately. It makes the two things that go on the page and hands
    them over; being a widget as well would mean a parentless window sitting in the application
    for as long as the mat is on, holding a film.
    """

    ROWS = 8        # as many mats as the column can list before it runs out of page

    def __init__(self, window, page, lay):
        self.win = window
        self.globe = Globe(window.assets / "world")
        self.page = page
        self.world = TurningWorld(window, self.globe)
        self.pips: list[tuple[Pip, Mat]] = []

        # The globe is square and the screen is not, so on every screen the mat has there is
        # spare width beside it -- 275px of it on the 7" panel, because the globe's size is
        # decided by the height left over and never by the width. The column goes in that
        # spare room and costs the globe nothing at all.
        across = QtWidgets.QHBoxLayout()
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(window.px(18))
        across.addWidget(self.world, 1)

        rail = QtWidgets.QFrame()
        rail.setObjectName("worldRail")
        rail.setFixedWidth(max(1, window.px(2)))
        across.addWidget(rail)

        side = QtWidgets.QVBoxLayout()
        side.setContentsMargins(0, window.px(12), 0, 0)
        side.setSpacing(window.px(4))
        self.heading = QtWidgets.QLabel(window.t("world.active"))
        self.heading.setObjectName("worldTallyHead")
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(self.heading)
        self.count = QtWidgets.QLabel("")
        self.count.setObjectName("worldTally")
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(self.count)
        side.addSpacing(window.px(10))
        self.who = QtWidgets.QVBoxLayout()
        self.who.setSpacing(window.px(6))
        # Indented so the list sits under the number rather than against the rail.
        self.who.setContentsMargins(window.px(40), 0, 0, 0)
        side.addLayout(self.who)
        side.addStretch(1)
        self.column = QtWidgets.QWidget()
        self.column.setLayout(side)
        # HALF AS WIDE AGAIN, 200 to 300. Harry: "some places will have longer names than
        # Bury ;)" -- and he is right that the list was sized to the one place name anybody
        # had ever seen on it. "Kuala Lumpur" and "Nizhny Novgorod" are on the town list this
        # mat now carries, and both are wider than 200px at this size.
        #
        # It costs the globe nothing: the globe is sized by the HEIGHT of the page, so the
        # extra hundred pixels come out of the black that used to sit to its left.
        # 410 since 3.30 (380 at 3.29), when the names went up a fifth: the same names need a fifth more room.
        self.column.setFixedWidth(window.px(410))
        across.addWidget(self.column)
        lay.addLayout(across, 1)

        # There was a line of words under the globe -- "Bury to Makkah, about 5,030 km" -- and
        # it is gone at Harry's asking. It was a fact rather than a thing to look at, and it
        # sat across the bottom of a screen whose whole job is the picture above it.
        if self.world.there:
            # The dots follow the film, so they dim on the frame the mat goes over the edge
            # rather than on the next time something else happens to redraw them.
            self.world.film.frameChanged.connect(self.relight)

    @property
    def there(self) -> bool:
        return self.world.there

    def mats(self) -> list[Mat]:
        """Every mat to draw: this one, and whoever else has checked in.

        This mat is drawn from the settings at full precision, because it is the only one
        whose exact position this mat is entitled to know -- its own. The rest come from the
        remembered answer in whole degrees, which is all that ever left their houses.

        READ FROM THE CACHE AND NEVER FROM THE NETWORK. This runs every time the screen is
        opened and every time it is redrawn; a request here would put a web call on the path
        of a child pressing a button. The cache is filled by a background check-in, and an
        empty one simply means this mat has not managed to reach the service yet.

        NOTHING IS DRAWN FROM THE CACHE WHILE THE SWITCH IS OFF. A mat that has left the map
        is not part of the community and should not be shown it -- and `onthemap.stop` throws
        the cache away on the way out, so this is the second lock rather than the only one.

        ONE ENTRY IS DROPPED, and which one matters. This mat checked in, so the service's
        answer contains this mat's own row; drawn as well as the dot above it would be the
        same household twice and a count one too high. So exactly one entry matching this
        mat's own rounded position is removed -- one, not all of them, because a genuine
        neighbour seventy miles away shares that square and has as much right to a dot as
        anybody.
        """
        mine = Mat(self.win.settings.latitude, self.win.settings.longitude,
                   self.win.settings.place or self.win.t("world.mine"), mine=True)
        if not getattr(self.win.settings, "on_the_map", False):
            return [mine]

        from . import onthemap
        here = (onthemap.whole(mine.latitude), onthemap.whole(mine.longitude))
        others, dropped = [], False
        for north, east in onthemap.remembered():
            if not dropped and (north, east) == here:
                dropped = True
                continue
            others.append(Mat(float(north), float(east), "", mine=False))
        return [mine] + others

    def relight(self, _frame: int = 0) -> None:
        """Dim the dot of any mat that has gone round the back, so the number beside the globe
        and the lines drawn on it never disagree."""
        if not self.world.there:
            return
        at = self.world.film.currentFrameNumber()
        for pip, mat in self.pips:
            pip.light(self.globe.at(at, mat.latitude, mat.longitude).seen)

    def retell(self) -> None:
        """Fill the column beside the globe."""
        mats = self.mats()
        self.heading.setText(self.win.t("world.active"))

        # THE NUMBER COUNTS MATS ON THE MAP, NOT DOTS ON THE GLOBE, and those are not the same
        # thing. This mat always gets a dot -- it is where you are, and the globe would be a
        # strange thing without it -- but a mat whose family has turned the switch off is not
        # on the map at all. Counting dots meant the screen said "1" to somebody who had just
        # opted out and whose row really had been deleted from the service, which Harry caught
        # on the mat within a day of 2.21: "i have deactivated show this mat BUT it still
        # showing Active = 1. shouldn't this be 0 now?" It should, and it does.
        on_the_map = bool(getattr(self.win.settings, "on_the_map", False))
        self.count.setText(f"{len(mats) if on_the_map else 0:,}")
        while self.who.count():
            old = self.who.takeAt(0)
            if old.widget() is not None:
                old.widget().deleteLater()
            elif old.layout() is not None:
                while old.layout().count():
                    inner = old.layout().takeAt(0)
                    if inner.widget() is not None:
                        inner.widget().deleteLater()
        self.pips = []
        # A row each, up to what the column has room for. The cap is here because a list that
        # grows without a limit is a page that pushes its own Back button off the bottom, and
        # the day the community arrives is not the day to find that out.
        #
        # THE LIST HAS TO AGREE WITH THE NUMBER ABOVE IT. Once the number started saying 0 to
        # a mat that had opted out, listing this mat underneath it put "Checked in / 0" above
        # a row saying Bury -- two true things that read as a contradiction. The dot stays on
        # the globe, because that is where you are and the line to the Kaaba is drawn from it;
        # it is the COLUMN that lists who is checked in, and when nobody is, it is empty.
        listed = mats if on_the_map else []
        for mat in listed[:self.ROWS]:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(self.win.px(10))
            pip = Pip(self.win.px(16))
            row.addWidget(pip, 0, Qt.AlignmentFlag.AlignVCenter)
            # Only this mat is named. A remote one gets the dot and nothing else.
            name = QtWidgets.QLabel(mat.name if mat.mine else "")
            name.setObjectName("worldWho")
            name.setWordWrap(True)       # a very long town takes a second line, not the edge
            row.addWidget(name, 1, Qt.AlignmentFlag.AlignVCenter)
            # Every row left aligned against a shared indent, so the dots line up in a line
            # whether the row beside them carries a name or not.
            self.who.addLayout(row)
            self.pips.append((pip, mat))
        self.world.show_mats(mats)
        self.relight()
