"""The main screen: the mosque, with an arch for each prayer.

On a dark screen the drawing is turned over: a white mosque on a black sky, the time in black on
the white dome. The time sits in white on the dome, and whichever prayer's time it is has its arch lit up. Tap an
arch to start that prayer.
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import parchment, saver
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .theme import palette

GREEN = QtGui.QColor("#1E9E57")            # the name of the prayer whose time it is
GREEN_DARK = QtGui.QColor("#4CD187")       # the same, on a dark screen
NAME_BAND = (0.0, 0.58, 1.0, 0.98)         # where a drawn-in name sits in its arch, as
                                           # fractions of the arch box: left, top, right,
                                           # bottom. This is only the fall-back for a drawing
                                           # that does not say -- the 1.84 mosque, whose
                                           # lettering ran from 0.610 (Hindi) to 0.971 (Urdu
                                           # and Arabic) in a box that was solid panel right
                                           # across from 0.58 down to 0.98.
                                           #
                                           # A drawing says for itself in its "text": "name",
                                           # measured off all ten languages at build time. It
                                           # has to, now there are two mosques a release apart
                                           # with the words in different places: 2.41 puts them
                                           # at 0.533-0.817 of a taller arch, and the old band
                                           # would have tinted the bottom fifth of an empty
                                           # panel and cut the top off the Bengali.
def _overlaid(described: dict, changes: dict) -> dict:
    """[described] with [changes] laid over it, ONE LEVEL DOWN as well as at the top.

    A flat merge replaces a whole section when the overlay mentions any part of it, so saying
    the colour drawing's dome takes light lettering would throw away the box the lettering goes
    in. Found by rendering it: the time came out in the dark red meant for a pale dome, on a
    dome the colour of deep teal.

    One level is enough for everything here and is what makes the colour block readable -- it
    says only what differs, and the arch boxes, the clock box and the minarets, which do not,
    are written down once.

    AN EMPTY SECTION CLEARS THE ONE UNDER IT rather than merging with it, which is the one
    thing a merge cannot otherwise say. The colour block needs to say it: the painted mosques
    carry a map of ten drawings, one per language, and the coloured one is a single picture for
    all ten, so "images": {} has to mean "there is no such map here" and not "change nothing
    about the map". Found by rendering an Urdu mat in colour and getting the black-and-white
    drawing, because the merge had quietly put the ten back.
    """
    out = dict(described)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict) and value:
            out[key] = {**out[key], **value}
        else:
            out[key] = value
    return out


#: 3.15: the time was red on the black-and-white mosques (2.42) and Harry has taken the red off:
#: "the clock ... displayed in red during light theme, change it to white; ... during dark theme,
#: change it to black; ... in white during coloured theme, change it to gold". The names keep
#: their old meaning: CLOCK_INK is the time on a dome the colour of night (the light theme's
#: black dome), CLOCK_INK_ON_PALE the time on a dome the colour of day (the dark theme's white
#: dome), so it is still the dome that decides and not the theme.
CLOCK_INK = QtGui.QColor("#FFFFFF")        # the time, on a dome the colour of night
CLOCK_INK_ON_PALE = QtGui.QColor("#000000")   # and on a dome the colour of day
#: And on Harry's coloured mosque. "when displaying time on dome in coloured version, change
#: font colour to white" -- 18 November 2026. Red on his teal dome is two strong colours
#: arguing; white is the only thing on the picture that is not one of his.
#:
#: Chosen the same way the two reds are, by asking how dark the dome came out rather than by
#: the theme alone, so a pale coloured dome drawn later still gets lettering that reads instead
#: of white on cream. On the teal dome he has drawn, that question answers "dark" and this is
#: what shows.
#: 3.15: gold, the gold of the finial and the bands on his dome, which reads on the teal.
CLOCK_INK_IN_COLOUR = QtGui.QColor("#F5C242")
                                           # Red since 2.42, asked for; black and white until
                                           # then. The two are the app's own reds out of
                                           # theme.py, and they are used the OTHER way round
                                           # from everything else that wears them, because the
                                           # dome is the other way round: after dark the mat is
                                           # black and the dome is white, so the time takes the
                                           # daytime red, and in daylight the drawing is turned
                                           # over and the dome is black, so it takes the
                                           # night-time one. Named rather than taken from
                                           # palette() at paint time because this screen is
                                           # drawn into a scaled pixmap and knows the theme
                                           # only as `flipped`.
CLOCK_PROBE = 200                          # any size at all: the lettering is drawn at it once
                                           # to see what shape it is, and then scaled. Big
                                           # enough that the shape is not coarse, small enough
                                           # to cost nothing.
                                           #
                                           # GONE AT 2.42: CLOCK_BOOST 1.15, CLOCK_TRIM 0.95,
                                           # CLOCK_ROOM 0.35 and CLOCK_LIFT 0.07. All four were
                                           # nudges applied to a fit made against the wrong
                                           # rectangle -- room either side so a boosted digit
                                           # was not clipped, a lift because the lettering hung
                                           # low. Fitting the ink itself removes the thing they
                                           # were correcting for. See clock_type.
CLOCK_WEIGHT = 0.05                        # the time's strokes thickened by this much of its
                                           # own height, which is how it is made bolder.
                                           # Not by asking for a heavier weight: the face the
                                           # mat falls back to has Regular and Bold and
                                           # nothing above, so 800 and 900 draw exactly what
                                           # 700 draws -- measured, 10,424 dark pixels for
                                           # all three. Stroking the lettering works in any
                                           # face, including whichever one a Pi happens to
                                           # have, and is the same thickening at every size.
SUN = QtGui.QColor(255, 193, 7)
MOON = QtGui.QColor(232, 233, 228)
MOON_EDGE = QtGui.QColor(120, 124, 130)
STARS = 22                                 # twinkling in the night sky
BIRDS = 4                                  # fluttering across by day
SKY_STEP = 200                             # milliseconds between frames: gentle, and cheap


class GearButton(QtWidgets.QWidget):
    """A settings cog, drawn rather than lettered, so it needs no icon font."""
    pressed_signal = Signal()

    def __init__(self, size: int, colour: QtGui.QColor | None = QtGui.QColor("white")):
        super().__init__()
        self.colour = colour          # None: the theme's ink, black by day and white after dark
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        middle = QtCore.QPointF(self.width() / 2, self.height() / 2)
        radius = min(self.width(), self.height()) / 2 * 0.94

        tooth = QtGui.QPainterPath()
        tooth.addRoundedRect(QtCore.QRectF(-radius * 0.17, -radius, radius * 0.34, radius * 2),
                             radius * 0.07, radius * 0.07)
        gear = QtGui.QPainterPath()
        for i in range(4):     # four bars crossing gives eight teeth
            spin = QtGui.QTransform().translate(middle.x(), middle.y()).rotate(i * 45)
            gear = gear.united(spin.map(tooth))
        body = QtGui.QPainterPath()
        body.addEllipse(middle, radius * 0.68, radius * 0.68)
        gear = gear.united(body)
        hole = QtGui.QPainterPath()
        hole.addEllipse(middle, radius * 0.30, radius * 0.30)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.colour if self.colour is not None else QtGui.QColor(palette().ink))
        painter.drawPath(gear.subtracted(hole))

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()):
            self.pressed_signal.emit()


class ArchButton(QtWidgets.QWidget):
    """One arch, drawn from the shape taken off the artwork, with its own number and label.

    Drawn rather than pictured, so a prayer can have as many arches as it has units and each
    can say what it is. Tapping it chooses that unit.
    """
    chosen = Signal(object)

    def colours(self) -> tuple[QtGui.QColor, QtGui.QColor, QtGui.QColor]:
        """The panel, the outline and the lettering.

        Straight off the theme rather than shades of its own, so the arch is an outline on the
        page it sits on - white inside by day, black inside after dark - and it can never drift
        out of step with the screen around it. The panel is still painted rather than left
        clear: it covers whatever is behind, which is what lets the walk into the arch dissolve
        into these.
        """
        colours = palette()
        return (QtGui.QColor(colours.paper), QtGui.QColor(colours.ink),
                QtGui.QColor(colours.ink))

    def __init__(self, shape: "ArchShape", count: str, label: str, payload, family: str = ""):
        super().__init__()
        self.shape = shape
        self.count = count
        self.label = label
        self.payload = payload
        self.family = family
        self.pressed = False
        self._drawn: QtGui.QPixmap | None = None
        self._drawn_dark = False
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def aspect(self) -> float:
        return self.shape.aspect

    def resizeEvent(self, _):
        self._drawn = None

    PAD = 0.03     # so the arch's base line is never clipped
    PAD_X = 0.04   # and a little clear either side, so neighbouring arches never touch

    def arch_rect(self) -> QtCore.QRect:
        """The arch, as large as fits, centred in the widget."""
        room_h = int(self.height() * (1 - 2 * self.PAD))
        room_w = int(self.width() * (1 - 2 * self.PAD_X))
        width = min(room_w, int(room_h * self.aspect))
        height = int(width / self.aspect)
        return QtCore.QRect((self.width() - width) // 2, (self.height() - height) // 2,
                            width, height)

    def paintEvent(self, _):
        box = self.arch_rect()
        if box.width() < 4 or box.height() < 4:
            return
        panel, border, text = self.colours()
        if self._drawn is None or self._drawn_dark != palette().dark:
            self._drawn = self.shape.draw(box.size(), panel, border)
            self._drawn_dark = palette().dark
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        if self.pressed:
            painter.setOpacity(0.75)
        painter.drawPixmap(box.topLeft(), self._drawn)
        painter.setOpacity(1.0)

        # The number sits in the belly of the arch, the label under it.
        painter.setPen(text)
        number_font = QtGui.QFont(self.family) if self.family else painter.font()
        number_font.setPixelSize(max(10, int(box.height() * 0.26)))
        number_font.setWeight(QtGui.QFont.Weight(700))
        painter.setFont(number_font)
        top = QtCore.QRect(box.x(), box.y() + int(box.height() * 0.22), box.width(), int(box.height() * 0.30))
        painter.drawText(top, int(Qt.AlignmentFlag.AlignCenter), self.count)

        # The label is as large as fits between the arch's sides, so "Sunnah" is never clipped.
        bottom = QtCore.QRect(box.x() + int(box.width() * 0.08),
                              box.y() + int(box.height() * 0.58),
                              int(box.width() * 0.84), int(box.height() * 0.26))
        label_font = QtGui.QFont(self.family) if self.family else painter.font()
        label_font.setWeight(QtGui.QFont.Weight(700))
        size = max(8, int(box.height() * 0.17))
        label_font.setPixelSize(size)
        while size > 8 and QtGui.QFontMetrics(label_font).horizontalAdvance(self.label) > bottom.width():
            size -= 1
            label_font.setPixelSize(size)
        painter.setFont(label_font)
        painter.drawText(bottom, int(Qt.AlignmentFlag.AlignCenter), self.label)

    def mousePressEvent(self, _):
        self.pressed = True
        self.update()

    def mouseReleaseEvent(self, event):
        self.pressed = False
        self.update()
        if self.rect().contains(event.position().toPoint()):
            self.chosen.emit(self.payload)


class ArchShape:
    """The arch outline and the panel inside it, ready to be drawn at any size."""

    def __init__(self, assets: Path):
        folder = assets / "mosque"
        self.outer = QtGui.QImage(str(folder / "arch-outer.png"))
        self.inner = QtGui.QImage(str(folder / "arch-inner.png"))
        self._cache: dict[tuple[int, int, str, str], QtGui.QPixmap] = {}

    @property
    def ready(self) -> bool:
        return not self.outer.isNull() and not self.inner.isNull()

    @property
    def aspect(self) -> float:
        return self.outer.width() / self.outer.height() if self.ready else 0.68

    KEEP = 8        # how many sizes to remember; a resize or a theme change makes new ones

    def draw(self, size: QtCore.QSize, panel: QtGui.QColor,
             border: QtGui.QColor) -> QtGui.QPixmap:
        key = (size.width(), size.height(), panel.name(), border.name())
        if key not in self._cache:
            picture = QtGui.QPixmap(size)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QtGui.QPainter(picture)
            for mask, colour in ((self.outer, border), (self.inner, panel)):
                # The mask is shrunk to size first and the colour put on afterwards. Colouring
                # first would mean shrinking a picture four times the weight for the same
                # result, which the Pi feels. The shrinking is what smooths the edge.
                small = mask.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
                layer = QtGui.QImage(small.size(), QtGui.QImage.Format.Format_ARGB32)
                layer.fill(colour)
                layer.setAlphaChannel(small.convertToFormat(QtGui.QImage.Format.Format_Grayscale8))
                painter.drawImage(0, 0, layer)
            painter.end()
            if len(self._cache) >= self.KEEP:
                self._cache.clear()
            self._cache[key] = picture
        return self._cache[key]


class ZoomVeil(QtWidgets.QWidget):
    """Walks into the arch: the mosque swells towards the arch that was tapped and fades out,
    leaving the prayer's own arches behind it.

    It is only a picture laid over the top. The screen underneath has already changed before
    this starts, so if it is cut short, or never runs at all, nothing is left half done - the
    worst that happens is that the change is instant. That matters on a mat: an animation is
    never allowed to be the thing that decides which screen you are on.

    The picture is taken once, at half size, and blown up without smoothing. Nothing stands
    still long enough to see the difference, and it saves the Pi three quarters of the work on
    every frame.
    """
    finished = Signal()

    MS = 1000           # how long the walk takes
    STEP = 33           # milliseconds a frame: about 30 a second, which is plenty this quick
    ZOOM = 2.8          # how much nearer the arch ends up
    DISSOLVE = 0.45     # the last of the walk over which the mosque thins away
    COARSE = 2          # the picture is taken at one part in this of full size

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.picture = QtGui.QPixmap()
        self.focus = QtCore.QPointF()
        self.began = 0.0
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(self.STEP)
        self.timer.timeout.connect(self.tick)
        self.hide()

    def start(self, shot: QtGui.QPixmap, area: QtCore.QRect, focus: QtCore.QPoint) -> None:
        """Walks into the point [focus] of [shot], a picture of the screen as it was a moment
        ago, laid over [area]. The picture is taken by the caller, before the screen changes."""
        if shot.isNull() or area.width() < 8 or area.height() < 8:
            return self.give_up()
        self.picture = shot.scaled(shot.size() / self.COARSE,
                                   Qt.AspectRatioMode.IgnoreAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        self.focus = QtCore.QPointF(focus) / self.COARSE
        self.setGeometry(area)
        self.began = time.monotonic()
        self.show()
        self.raise_()
        self.timer.start()
        self.update()

    def give_up(self) -> None:
        """Nothing to show: say it is over, so whoever is waiting carries on regardless."""
        self.stop()

    def stop(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
        self.picture = QtGui.QPixmap()
        self.hide()
        self.finished.emit()

    @property
    def running(self) -> bool:
        return self.timer.isActive()

    def how_far(self) -> float:
        """How far through the walk, nought to one.

        It builds and then eases off, rather than starting at full pelt: a step that begins
        fast reads as a jolt, where a walk towards something gathers pace.
        """
        gone = (time.monotonic() - self.began) * 1000 / self.MS
        step = min(1.0, max(0.0, gone))
        return step * step * (3 - 2 * step)

    def tick(self) -> None:
        if self.how_far() >= 1.0:
            return self.stop()
        self.update()

    def frame(self, along: float) -> tuple[QtCore.QRectF, float]:
        """Where the picture goes this frame, and how solid it is.

        The arch drifts from where it was tapped to the middle of the screen while everything
        swells around it, which is what reading as walking towards it depends on. It thins out
        late, so the mosque is still there for most of the move.
        """
        grown = 1 + (self.ZOOM - 1) * along
        middle = QtCore.QPointF(self.width() / 2, self.height() / 2)
        here = QtCore.QPointF(self.focus.x() * self.COARSE, self.focus.y() * self.COARSE)
        aim = here + (middle - here) * along
        wide, tall = self.picture.width() * self.COARSE, self.picture.height() * self.COARSE
        box = QtCore.QRectF(aim.x() - self.focus.x() * self.COARSE * grown,
                            aim.y() - self.focus.y() * self.COARSE * grown,
                            wide * grown, tall * grown)
        return box, max(0.0, min(1.0, (1 - along) / self.DISSOLVE))

    def paintEvent(self, _):
        if self.picture.isNull():
            return
        box, solid = self.frame(self.how_far())
        painter = QtGui.QPainter(self)
        painter.setClipRect(self.rect())        # no work on the part that has left the screen
        painter.setOpacity(solid)
        painter.drawPixmap(box, self.picture, QtCore.QRectF(self.picture.rect()))


class Sky:
    """What moves in the sky behind the mosque: stars that twinkle after dark, birds that
    flutter across by day. Everything is held as fractions of the picture, so it lands in the
    same place whatever the screen size, and is drawn behind the mosque."""

    def __init__(self, seed: int = 7):
        chance = random.Random(seed)
        # Stars sit in the upper part of the sky, away from the very edges.
        self.stars = [(chance.uniform(0.04, 0.96), chance.uniform(0.04, 0.46),
                       chance.uniform(0.6, 1.0), chance.uniform(0, 6.28))
                      for _ in range(STARS)]
        # Birds: where they start, how fast they drift, how high, how fast they flap.
        self.birds = [(chance.uniform(0, 1), chance.uniform(0.012, 0.022),
                       chance.uniform(0.10, 0.32), chance.uniform(0, 6.28))
                      for _ in range(BIRDS)]

    @staticmethod
    def now() -> float:
        return time.monotonic()

    def star_alpha(self, twinkle: float, phase: float, moment: float) -> int:
        """How bright a star is just now: a slow breath in and out, each on its own beat."""
        wave = (math.sin(moment * 1.6 + phase) + 1) / 2
        return int(90 + 160 * twinkle * wave)

    def bird_at(self, bird, moment: float) -> tuple[float, float, float]:
        """Where a bird is, as fractions across and down, and how far through a wingbeat."""
        start, speed, height, phase = bird
        across = (start + moment * speed) % 1.25 - 0.12     # off one side, back on the other
        up_down = height + 0.012 * math.sin(moment * 0.9 + phase)
        return across, up_down, math.sin(moment * 7.0 + phase)


@dataclass(frozen=True)
class Arch:
    """One arch: what it is called in the drawing, and where it sits in the picture.

    It used to carry a mask of its inside as well, for lifting the lettering off the artwork.
    Nothing reads one any more -- see the note where name_in_green used to be -- so the
    arch-<name>.png files beside a drawing are no longer opened.
    """
    prayer: str
    box: QtCore.QRect


# The artwork, kept once instead of once per screen. There are three mosques now -- the front
# door, the five prayers and the six kalima -- and every settings change rebuilds all of them,
# so without this a change of language throws away and re-reads about twenty megabytes of
# picture. QPixmap and QImage are shared inside Qt, so handing the same one to several screens
# costs nothing; everything that uses them here takes a copy before touching them.
_ARTWORK: dict = {}


def _load_once(path: Path, as_image: bool = False):
    """The picture at this path, read from disk the first time and remembered after.

    Keyed by the file's modification time as well as its name, so rebuilding the artwork while
    the app is running picks up the new drawing rather than the old one.
    """
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        stamp = 0
    key = (str(path), stamp, as_image)
    if key not in _ARTWORK:
        _ARTWORK[key] = QtGui.QImage(str(path)) if as_image else QtGui.QPixmap(str(path))
    return _ARTWORK[key]


class MosqueScreen(QtWidgets.QWidget):
    """Draws the mosque to fit, and turns taps on an arch into a prayer."""
    chosen = Signal(str)

    def __init__(self, assets: Path, clock_font: str = "", folder: str = "mosque",
                 idle_glow: bool = True, anywhere: bool = False,
                 lang: str = "en", rtl: bool = False):
        super().__init__()
        # The language the mat is set to, and whether it is read right to left. Both are only
        # read while loading: a change of language restarts the app, so there is no case where
        # one of these changes under a screen that is already up.
        self.lang = lang or "en"
        self.rtl = bool(rtl)
        # Whether a touch that lands on no arch counts as a touch on the first one. Off for a
        # menu, where the arches are the choice and the sky between them means nothing. On for
        # the front door, which is a way in rather than a choice: Harry asked for the whole
        # screen, so a finger on a palm tree opens it the same as a finger on the name.
        self.anywhere = anywhere
        # Which drawing this is. Nothing about the screen is specific to the five prayers: it is
        # a picture, a box for the clock, and a box per arch, so the six kalima get the same
        # front door by pointing this at their own folder.
        self.folder = folder
        # The main screen glows its minarets when no prayer is due, meaning "nothing to pray
        # just now". On a menu of things to read that would be saying something untrue, so it
        # can be turned off.
        self.idle_glow = idle_glow
        self.arches: list[Arch] = []
        # Which screen the artwork was drawn for. The first mosque was dark ink on a light
        # ground and is turned inside out after dark; the ones drawn since are white lines on
        # black and are shown as they are, and turned inside out by day instead. The drawing
        # says which it is, so the two kinds can sit side by side.
        self.drawn_dark = False
        self.picture = QtGui.QPixmap()
        # A drawing that moves, if the folder has one beside the still. The still is still what
        # the arch boxes and the clock box were measured on, so the two have to be the same
        # canvas -- load() checks that rather than trusting it.
        self.film: QtGui.QMovie | None = None
        self._frame: QtGui.QPixmap | None = None
        self._frame_key: tuple = ()
        self.clock_box = QtCore.QRect()
        # What goes inside each arch: the number of units and what kind they are. Empty on the
        # drawings whose arches say their own names; filled on the five prayer pages, whose
        # drawings had their words taken out at build time precisely so these could be in the
        # language the mat is set to. See tools/build_prayer_pages.py for why.
        self.labels: dict[str, tuple[str, str]] = {}
        # Whether this drawing carries its own words in its arches. The front page did not
        # between 1.63 and 1.83 -- the app wrote the five names into empty arches -- and does
        # again from 1.84, because Harry drew the mosque ten times over, once per language,
        # with the names printed in. When the drawing has them, the app must not write them
        # too, and the prayer whose time it is is shown by tinting the word he drew rather than
        # by writing a green one. The drawing says which it is.
        self.own_names = False
        # And, when it does, whether the artist put them in the other order in the languages
        # that read right to left. The 1.84 mosque did: فجر was in the RIGHTMOST arch on the
        # Urdu one. The 2.41 mosque does not -- Harry drew all ten the same way round, Fajr on
        # the left -- and a mat that reversed them anyway showed the green on Dhuhr when it was
        # Maghrib and opened Isha when Fajr was pressed. Neither way is wrong; what is wrong is
        # the app deciding for itself, so the drawing says. Seen rendered, both ways.
        self.mirror_names = False
        self.label_face = ""
        # Where in an arch those two lines sit, as fractions of its height, measured off the
        # drawing by the builder so the app puts the words back where they were drawn.
        self.bands = {"number": (0.32, 0.59), "label": (0.70, 0.88)}
        # And where a name the DRAWING carries sits, which is the only part of an arch the app
        # may turn green. Four numbers rather than two: the stone either side of the opening
        # has to be kept out of it as well as the stone above. See NAME_BAND.
        self.name_band = NAME_BAND
        # Whether the app paints a sky behind this drawing. The first two mosques are outlines
        # with a see-through sky, so the app supplies the sun, the moon, the stars and the
        # birds. The front door brings its own, all of them moving, and painting a second moon
        # beside the one already drawn would be worse than painting none -- so the drawing
        # says, and when it says no, the sky is not drawn and its clock is not run.
        self.own_sky = True
        # Whether the numbers on the dome are dark. An outline dome is a hole in the picture
        # and takes light numbers; a solid one takes dark. Both flip with the artwork.
        self.clock_dark = False
        self.lit: str | None = None
        self.minarets: dict[str, QtCore.QRect] = {}
        self.sun_up = True
        self.sky = Sky()
        self.flutter = QtCore.QTimer(self)      # only while the main screen is on show
        self.flutter.setInterval(SKY_STEP)
        self.flutter.timeout.connect(self.update)
        self.through = 0.5      # how far across the sky the sun or moon has travelled
        self.time_text = ""
        self.clock_font = clock_font
        self._scaled: QtGui.QPixmap | None = None
        self._scaled_dark = False
        self.assets = assets
        #: Which of the two drawings is loaded. follow_theme reads the other one in when the
        #: colour theme goes on or off, and does nothing between light and dark, which share.
        self._loaded_in_colour = palette().colour
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.load(assets)

    # Loading

    def load(self, assets: Path) -> None:
        """Read the drawing and everything written down about it.

        SAFE TO RUN AGAIN, which it is whenever the colour theme goes on or off -- the arches
        and minarets are emptied first because they are appended to, and the scaled copy is
        dropped because it is of the old picture. A theme change is still a repaint rather than
        a rebuild: this reloads one JSON and one pixmap, both of which _load_once has already,
        and the widget keeps its place, its labels and the prayer it has lit.
        """
        self.assets = assets
        folder = assets / self.folder
        try:
            described = json.loads((folder / "mosque.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.arches = []
        self.minarets = {}
        self._scaled = None
        # WHAT THE COLOUR THEME CHANGES ABOUT THIS DRAWING, if the drawing says. Harry's
        # coloured mosques are a different picture with their arches left empty -- the names
        # are written in by the app, so one picture serves all ten languages where the painted
        # ones need ten -- and they carry their own night sky, so the mat must not paint stars
        # over it. Everything else about the drawing, the arch boxes above all, is the same:
        # measured, not assumed, and the overlay is in tools/ARTWORK-MEASURED.md.
        if palette().colour:
            described = _overlaid(described, described.get("colour", {}))
        self.picture = _load_once(folder / self.drawing_for(described, self.lang))
        self.own_names = described.get("names") == "drawn"
        self.mirror_names = described.get("names_in_rtl") == "mirrored"
        self.drawn_dark = described.get("drawn", "light") == "dark"
        self.own_sky = bool(described.get("sky", True))
        self.load_film(folder / "mosque.gif")      # after own_sky: the film is checked against it
        for which, band in described.get("text", {}).items():
            if which in self.bands and len(band) == 2:
                self.bands[which] = (float(band[0]), float(band[1]))
            elif which == "name" and len(band) == 4:
                self.name_band = tuple(float(v) for v in band)
        box = described["clock"]["box"]
        self.clock_dark = described["clock"].get("ink", "light") == "dark"
        self.clock_box = QtCore.QRect(box[0], box[1], box[2] - box[0], box[3] - box[1])
        for side, box in described.get("minarets", {}).items():
            self.minarets[side] = QtCore.QRect(box[0], box[1], box[2] - box[0], box[3] - box[1])
        for prayer, arch in described["arches"].items():
            x0, y0, x1, y1 = arch["box"]
            self.arches.append(Arch(prayer, QtCore.QRect(x0, y0, x1 - x0, y1 - y0)))
        self.face_the_other_way()

    def follow_theme(self) -> None:
        """Called when the screen mode changes. Reads the drawing again only if the answer to
        "is this the colour theme?" has actually moved, because light and dark share one
        drawing and only colour has another."""
        if palette().colour == self._loaded_in_colour:
            return
        self._loaded_in_colour = palette().colour
        self.load(self.assets)
        self.update()

    @staticmethod
    def drawing_for(described: dict, lang: str) -> str:
        """Which drawing of this mosque to show, for the language the mat is set to.

        The same idea as the menus (see FilmSheet.sheet_for): Harry drew the front of the
        mosque once per language, with the five prayer names printed in the arches, so the
        words are part of the picture rather than lettering laid over it. The BOXES are not per
        language -- every drawing is the same canvas with the same arches in the same places,
        and there is a test that measures that rather than taking my word for it.

        A language with no drawing of its own, and the two screens that have one drawing
        between them -- the kalima menu and the five prayer pages -- fall back to "image".
        """
        drawings = described.get("images") or {}
        return drawings.get(lang) or drawings.get("en") or described["image"]

    def face_the_other_way(self) -> None:
        """Where the artist put the names in the other order in Urdu and Arabic, the names
        belong to other boxes.

        The 1.84 mosque was drawn that way: فجر in the RIGHTMOST arch and عشاء in the leftmost,
        which is how the five would be read. The boxes do not move -- they are where the panels
        are -- so the prayer each box belongs to is what turns round, and with it which arch
        lights up and which prayer a finger on it opens. Leaving it out would have shown Fajr's
        name on the right and opened Isha when it was pressed.

        It is NOT done unless the drawing asks for it. The 2.41 mosque has Fajr on the left in
        all ten languages, and reversing that one did exactly the harm this was written to
        prevent -- the mirror image of it, which is the same bug.

        Only where the drawing carries its own names either way: the five prayer pages number
        rakats in arches of their own, and 1, 2, 3, 4 is not a thing to reverse.
        """
        if not (self.rtl and self.own_names and self.mirror_names) or len(self.arches) < 2:
            return
        names = [arch.prayer for arch in self.arches]
        boxes = sorted((arch.box for arch in self.arches), key=lambda b: b.x())
        self.arches = [Arch(prayer, box) for prayer, box in zip(names, reversed(boxes))]

    def load_film(self, path: Path) -> None:
        """The moving version of this drawing, if there is one and it fits the still.

        Refused if the two are different sizes: every box on this screen -- the arches, the
        clock -- was measured against the still, so a film on a different canvas would put the
        picture and the places you can touch out of step with each other.

        Refused too if the drawing wants an app-painted sky and the film has none of its own.
        The sky is painted first and the film over it, so a film with a solid black rectangle
        where the sky should be would bury the sun, the moon and every star behind it. The
        builder cuts the sky out of every frame; this is what notices when it has not.
        """
        if not path.is_file():
            return
        movie = QtGui.QMovie(str(path))
        if not movie.isValid() or movie.frameCount() < 2:
            return
        movie.jumpToFrame(0)
        if movie.currentPixmap().size() != self.picture.size():
            print(f"{path.name}: {movie.currentPixmap().size().width()}x"
                  f"{movie.currentPixmap().size().height()} does not match the still "
                  f"({self.picture.width()}x{self.picture.height()}); showing the still",
                  file=sys.stderr)
            return
        if self.own_sky and not movie.currentPixmap().hasAlphaChannel():
            print(f"{path.name}: no see-through sky, and this drawing has the app paint one; "
                  f"showing the still", file=sys.stderr)
            return
        movie.setParent(self)
        movie.frameChanged.connect(self.next_frame)   # a bound method: Qt drops it with us
        self.film = movie

    def next_frame(self, _frame: int) -> None:
        self.update()

    def film_frame(self, size: QtCore.QSize, flip: bool):
        """This frame of the film, at the size the still is drawn, or None.

        Kept from one paint to the next and worked out again only when the frame, the size or
        the theme changes. The stars twinkle far faster than the film moves, so without this
        every one of those repaints would rescale a one-and-a-half megapixel picture.
        """
        if self.film is None:
            return None
        key = (self.film.currentFrameNumber(), size.width(), size.height(), flip)
        if key != self._frame_key or self._frame is None:
            frame = self.film.currentPixmap()
            if frame.isNull():
                return None
            frame = frame.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            if flip:
                from .render import invert
                frame = invert(frame)
            self._frame, self._frame_key = frame, key
        return self._frame

    @property
    def ready(self) -> bool:
        return not self.picture.isNull() and bool(self.arches)

    # What to show

    def set_dome(self, text: str) -> None:
        """What is written across the dome. The time on the front door and on the kalima menu;
        the prayer's own name, in the language the mat is set to, on the five prayer pages. One
        setter rather than two, because it is one piece of lettering in one box -- what it says
        is the caller's business."""
        if text != self.time_text:
            self.time_text = text
            self.update()

    def set_time(self, text: str) -> None:
        self.set_dome(text)

    def set_labels(self, labels: dict[str, tuple[str, str]], face: str = "") -> None:
        """The number and the kind inside each arch, keyed by the arch's name in the drawing."""
        if (labels, face) != (self.labels, self.label_face):
            self.labels, self.label_face = dict(labels), face
            self.update()

    def set_lit(self, prayer: str | None) -> None:
        """The prayer that may be prayed now. None lights the minarets instead: no prayer is due."""
        if prayer != self.lit:
            self.lit = prayer
            self.update()

    def set_sky(self, sun_up: bool, through: float) -> None:
        if (sun_up, round(through, 3)) != (self.sun_up, round(self.through, 3)):
            self.sun_up, self.through = sun_up, max(0.0, min(1.0, through))
            self.update()

    # Drawing

    @property
    def flipped(self) -> bool:
        """Whether the drawing is being shown inside out -- because the screen is not the one
        it was drawn for. Everything laid OVER the artwork keys off this rather than off the
        theme: what matters to the clock and the green name is whether the dome and the arch
        panel under them came out light or dark, not what colour the page is."""
        if palette().colour:
            # 3.09: the coloured mosque is drawn on a transparent sky over the parchment, so it
            # is never shown inside out whatever it was drawn for.
            return False
        return palette().dark != self.drawn_dark

    def placement(self) -> tuple[QtGui.QPixmap, QtCore.QPoint, float]:
        """The picture scaled to fit, where it sits, and by how much it was scaled."""
        flip = self.flipped
        if self._scaled is None or self._scaled_dark != flip or (
                self._scaled.width() != self.width() and self._scaled.height() != self.height()):
            self._scaled = self.picture.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation)
            if flip:
                from .render import invert
                self._scaled = invert(self._scaled)
            self._scaled_dark = flip
        scale = self._scaled.width() / self.picture.width()
        origin = QtCore.QPoint((self.width() - self._scaled.width()) // 2,
                               (self.height() - self._scaled.height()) // 2)
        return self._scaled, origin, scale

    def lettering(self, font: QtGui.QFont, text: str) -> QtGui.QPainterPath:
        """The words as a shape, with the thickening counted in. Drawn from the origin; where
        it goes is decided afterwards, from the shape itself."""
        path = QtGui.QPainterPath()
        path.addText(0, 0, font, text)
        edge = max(1.0, font.pixelSize() * CLOCK_WEIGHT) / 2
        return path, path.boundingRect().adjusted(-edge, -edge, edge, edge)

    def clock_type(self, box: QtCore.QRect, text: str,
                   fallback: QtGui.QFont | None = None) -> QtGui.QFont:
        """As large as it can be and still fill the box: scaled by the size of its OWN INK,
        across and down, rather than by what the font says about itself.

        REWRITTEN AT 2.42, and what it replaces is worth keeping in view. It used to set the
        size from the box's height, shrink until the font's horizontalAdvance fitted the box's
        width, and leave the height alone -- two assumptions that hold for "17:46" in a Latin
        face and for almost nothing else:

        - A SHORT WORD NEVER SHRANK, so it kept the full height-derived size and its ink came
          out far taller than the box. The Urdu ظہر and the Chinese 昏礼 are three and two
          characters, and they hung off the bottom of the dome into the black.
        - A FONT'S ADVANCE IS NOT ITS INK. Scripts with marks above and below -- Arabic,
          Devanagari, Bengali -- fill a line box quite differently from digits, so fitting the
          advance fitted the wrong rectangle.

        Measuring the ink answers both at once, in any script, with no list of exceptions. It
        also makes the box in the drawing's description mean something it did not mean before:
        the rectangle the lettering fills, which is a thing that can be measured on the dome
        and tested. CLOCK_BOOST, CLOCK_TRIM, CLOCK_ROOM and CLOCK_LIFT are gone with it -- four
        numbers that existed to nudge a fit that was being made against the wrong shape.
        """
        # 3.11: worked out once per text, box and face -- it measured a vector path on every repaint.
        key = (text, box.width(), box.height(), self.clock_font,
               fallback.family() if fallback is not None else "")
        kept = getattr(self, "_clock_type_cache", None)
        if kept is not None and kept[0] == key:
            return QtGui.QFont(kept[1])
        font = QtGui.QFont(self.clock_font) if self.clock_font else QtGui.QFont(fallback or QtGui.QFont())
        font.setWeight(QtGui.QFont.Weight(700))
        font.setPixelSize(CLOCK_PROBE)
        _, ink = self.lettering(font, text)
        if ink.width() <= 0 or ink.height() <= 0:
            return font
        fit = min(box.width() / ink.width(), box.height() / ink.height())
        font.setPixelSize(max(8, int(CLOCK_PROBE * fit)))
        self._clock_type_cache = (key, QtGui.QFont(font))
        return font

    def draw_the_time(self, painter: QtGui.QPainter, font: QtGui.QFont,
                      where: QtCore.QRect, ink: QtGui.QColor) -> None:
        """The words across the dome, drawn as a shape and then thickened.

        Placed by the middle of the INK, for the same reason it is sized by it. A path is laid
        down from its baseline and there is no alignment flag for one, and the old sum --
        ascent less descent -- is a fact about the font rather than about the word, so a script
        that sits low in its line box came out low on the dome.

        Stroked as well as filled, which is what makes it bolder -- see CLOCK_WEIGHT.
        """
        # 3.11: THE LETTERING IS DRAWN ONCE AND KEPT. The sky repaints this widget five times a
        # second and the clock changes once a minute; filling and stroking a vector path of five
        # digits on every repaint was about 40% of an idle repaint on the profile Harry's mat sent.
        # The picture is keyed by everything that can change it, so a new minute, size, font or
        # colour draws it again and nothing else does.
        key = (self.time_text, font.family(), font.pixelSize(), ink.rgba(), where.size().width(),
               where.size().height())
        cached = getattr(self, "_clock_cache", None)
        if cached is None or cached[0] != key:
            path, box = self.lettering(font, self.time_text)
            pen = QtGui.QPen(ink)
            pen.setWidthF(max(1.0, font.pixelSize() * CLOCK_WEIGHT))
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            margin = int(pen.widthF()) + 3
            size = QtCore.QSize(int(box.width()) + 2 * margin, int(box.height()) + 2 * margin)
            image = QtGui.QImage(size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            q = QtGui.QPainter(image)
            q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            path.translate(margin - box.left(), margin - box.top())
            q.setPen(pen)
            q.setBrush(ink)
            q.drawPath(path)
            q.end()
            cached = (key, QtGui.QPixmap.fromImage(image), margin)
            self._clock_cache = cached
        _, pix, margin = cached
        painter.drawPixmap(where.center().x() - pix.width() // 2,
                           where.center().y() - pix.height() // 2, pix)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    # GONE IN 1.63: name_in_green, _stencil and glow_for.
    #
    # The prayer's name used to be part of the drawing, so showing the current one in green
    # meant lifting its lettering off the artwork pixel by pixel: fill each arch's mask row by
    # row, and whatever the filled shape covers but the mask does not is the word. It worked,
    # and it was forty lines of per-pixel Python to avoid the simple thing.
    #
    # The names are not in the drawing any more. Harry's new main page has empty arches and the
    # app writes the names in from the pack, in whatever language the mat is set to -- so the
    # green one is the word painted green, in draw_labels, and there is nothing to lift. The
    # masks those three read, arch-<prayer>.png, are no longer loaded either.
    #
    # glow_for went with them. It filled an arch with yellow and had not been called since the
    # yellow box over the lit arch was dropped; the only thing that mentioned it was a test
    # making sure it was not used.

    def sky_body(self, scaled: QtGui.QPixmap, origin: QtCore.QPoint) -> tuple[QtCore.QPointF, float]:
        """Where the sun or moon sits: along an arc across the sky, rising and setting at the
        sides and highest in the middle, so a glance tells you roughly what time of day it is."""
        width, height = scaled.width(), scaled.height()
        radius = max(8.0, width * 0.035)
        left = origin.x() + width * 0.14
        span = width * 0.72
        x = left + span * self.through
        import math
        top = origin.y() + height * 0.06
        bottom = origin.y() + height * 0.46
        y = bottom - (bottom - top) * math.sin(math.pi * self.through)
        return QtCore.QPointF(x, y), radius

    def showEvent(self, event):
        super().showEvent(event)
        self.live()

    def live(self) -> None:
        """Move, while there is somebody to see it; but not in Saver."""
        if self.own_sky:
            self.flutter.stop() if saver.still else self.flutter.start()
        if self.film is not None:
            self.film.stop() if saver.still else self.film.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.flutter.stop()
        if self.film is not None:
            self.film.stop()

    def draw_stars(self, painter: QtGui.QPainter, scaled: QtGui.QPixmap,
                   origin: QtCore.QPoint) -> None:
        """Twinkling stars, drawn in the ink of the day: white on the night screen, black on
        the white one, so they suit the line-drawn style either way."""
        moment = self.sky.now()
        ink = QtGui.QColor(palette().ink)
        size = max(1.6, scaled.width() * 0.0026)
        painter.setPen(Qt.PenStyle.NoPen)
        for across, down, twinkle, phase in self.sky.stars:
            ink.setAlpha(self.sky.star_alpha(twinkle, phase, moment))
            painter.setBrush(ink)
            middle = QtCore.QPointF(origin.x() + scaled.width() * across,
                                    origin.y() + scaled.height() * down)
            painter.drawEllipse(middle, size * twinkle, size * twinkle)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def draw_birds(self, painter: QtGui.QPainter, scaled: QtGui.QPixmap,
                   origin: QtCore.QPoint) -> None:
        """A few little birds, each a pair of wings that flap as it drifts across."""
        moment = self.sky.now()
        pen = QtGui.QPen(QtGui.QColor(palette().ink))
        span = max(4.0, scaled.width() * 0.012)
        pen.setWidthF(max(1.2, span * 0.16))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for bird in self.sky.birds:
            across, down, beat = self.sky.bird_at(bird, moment)
            if not -0.1 <= across <= 1.1:
                continue
            x = origin.x() + scaled.width() * across
            y = origin.y() + scaled.height() * down
            rise = span * 0.75 * beat                 # both wings go up and down together
            wing = QtGui.QPainterPath()                # a gull: two strokes meeting at the body
            wing.moveTo(x - span, y)
            wing.quadTo(x - span * 0.5, y - rise, x, y - rise * 0.12)
            wing.quadTo(x + span * 0.5, y - rise, x + span, y)
            painter.drawPath(wing)

    def draw_sky(self, painter: QtGui.QPainter, scaled: QtGui.QPixmap, origin: QtCore.QPoint) -> None:
        centre, radius = self.sky_body(scaled, origin)
        painter.setPen(Qt.PenStyle.NoPen)
        if self.sun_up:
            # The halo FADES out instead of being a flat disc at a quarter strength. Flat, it
            # is a quarter of amber mixed with whatever is behind -- a soft bloom on the white
            # screen and a hard dark brown ring on the black one, which is what the mat showed
            # whenever it was set to dark during the day. A gradient reads as light either
            # way: nearly the sun's own colour where it meets the sun, nothing at all by the
            # time it reaches the rim, so there is no edge to be the wrong colour.
            glow = QtGui.QRadialGradient(centre, radius * 1.9)
            near, far = QtGui.QColor(SUN), QtGui.QColor(SUN)
            near.setAlpha(150)
            far.setAlpha(0)
            glow.setColorAt(radius / (radius * 1.9), near)
            glow.setColorAt(0.0, near)
            glow.setColorAt(1.0, far)
            painter.setBrush(QtGui.QBrush(glow))
            painter.drawEllipse(centre, radius * 1.9, radius * 1.9)
            painter.setBrush(SUN)
            painter.drawEllipse(centre, radius, radius)
        else:
            # A crescent: the moon's disc with a second disc taken out of it.
            painter.setBrush(MOON)
            pen = QtGui.QPen(MOON_EDGE)
            pen.setWidthF(max(1.0, radius * 0.06))
            painter.setPen(pen)
            path = QtGui.QPainterPath()
            path.addEllipse(centre, radius, radius)
            bite = QtGui.QPainterPath()
            bite.addEllipse(QtCore.QPointF(centre.x() + radius * 0.42, centre.y() - radius * 0.18),
                            radius * 0.92, radius * 0.92)
            painter.drawPath(path.subtracted(bite))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def band_rect(self, box: QtCore.QRectF, which: str) -> QtCore.QRectF:
        """One of the two lines inside an arch, at the height the drawing had it."""
        top, bottom = self.bands[which]
        return QtCore.QRectF(box.x(), box.y() + box.height() * top,
                             box.width(), box.height() * (bottom - top))

    ROOM = 0.84      # of an arch's width the lettering may use, as the drawing's own does

    def fitted(self, line: QtCore.QRectF, text: str) -> QtGui.QFont:
        """As large as the band is tall, then shrunk until it fits across the arch."""
        font = QtGui.QFont(self.label_face) if self.label_face else QtGui.QFont()
        font.setWeight(QtGui.QFont.Weight(700))
        size = max(8, int(line.height()))
        font.setPixelSize(size)
        room = line.width() * self.ROOM
        while size > 8 and QtGui.QFontMetrics(font).horizontalAdvance(text) > room:
            size -= 1
            font.setPixelSize(size)
        return font

    def one_size(self, which: str, scale: float) -> QtGui.QFont:
        """One size for a whole row of arches: the largest that fits the worst of them.

        Fitted arch by arch, "Maghrib" comes out half the height of "Asr" beside it and the row
        reads as five unrelated labels. Harry's drawings have them all one size, which is what
        a row of the same thing should look like, so the longest word in the narrowest arch
        decides for all of them.
        """
        font = None
        for arch in self.arches:
            said = self.labels.get(arch.prayer)
            if not said:
                continue
            text = said[0] if which == "number" else said[1]
            if not text:
                continue
            box = QtCore.QRectF(0, 0, arch.box.width() * scale, arch.box.height() * scale)
            here = self.fitted(self.band_rect(box, which), text)
            if font is None or here.pixelSize() < font.pixelSize():
                font = here
        return font

    def draw_labels(self, painter: QtGui.QPainter, origin: QtCore.QPoint, scale: float) -> None:
        """The number of units and what kind they are, written into each arch.

        The arches on these drawings are solid, with their words taken out at build time, so
        this is ordinary lettering laid on top rather than anything lifted off the artwork --
        and that is the point: it comes from the pack, so it is Urdu on an Urdu mat, in the
        pack's own face, and changes with the language like everything else.

        On the main page it is the prayer's name, and the one whose time it is goes green. That
        used to be a stencil cut out of the artwork; now the word belongs to the app, it is the
        word in a different colour.
        """
        if palette().colour:
            # The arches of the coloured mosque are empty, so the parchment shows through them:
            # the names are dark ink on cream, and the one whose time it is green.
            plain, green = QtGui.QColor(palette().ink), GREEN
        else:
            plain = QtGui.QColor("black") if self.flipped else QtGui.QColor("white")
            green = GREEN_DARK if self.flipped else GREEN
        fonts = {which: self.one_size(which, scale) for which in ("number", "label")}
        for arch in self.arches:
            said = self.labels.get(arch.prayer)
            if not said:
                continue
            painter.setPen(green if arch.prayer == self.lit else plain)
            box = QtCore.QRectF(origin.x() + arch.box.x() * scale,
                                origin.y() + arch.box.y() * scale,
                                arch.box.width() * scale, arch.box.height() * scale)
            for which, text in zip(("number", "label"), said):
                if not text or fonts[which] is None:
                    continue
                line = self.band_rect(box, which)
                painter.setFont(fonts[which])
                painter.drawText(line, int(Qt.AlignmentFlag.AlignCenter)
                                 | int(Qt.TextFlag.TextDontClip), text)

    def tint_the_lit_name(self, painter: QtGui.QPainter, drawn: QtGui.QPixmap,
                          origin: QtCore.QPoint, scale: float) -> None:
        """Turn the drawn name green in the arch whose time it is.

        Between 1.63 and 1.83 the app wrote the five names itself and the one that was due was
        simply written in green. The names are back in the artwork from 1.84, so the green has
        to be got out of a picture -- and the one thing that must not happen is a second word
        laid over Harry's.

        It is done by multiplying, which is one operation inside Qt rather than a loop over
        pixels here: inside an arch the panel is black and the lettering white, and multiplying
        by green leaves black alone (0 x anything is 0) and turns white into green. Turned
        inside out after dark the picture is the other way up -- black letters on a white panel
        -- and the same job is done by lightening, which keeps white white and lifts black to
        green. Either way nothing is drawn that was not already there; one colour is changed.

        Only the band the words sit in, which the DRAWING gives -- measured off all ten of its
        languages when it was built, because the tall scripts decide where the top of it is and
        the Latin ones would put it a fifth of an arch too low. Outside that band the box takes
        in the white stone beside the arch's curve and along its sides, and white is exactly
        what this turns green.
        """
        arch = next((a for a in self.arches if a.prayer == self.lit), None)
        if arch is None or drawn.isNull():
            return
        flip = self.flipped
        left, low, right, high = self.name_band
        here = QtCore.QRect(int((arch.box.x() + arch.box.width() * left) * scale),
                            int((arch.box.y() + arch.box.height() * low) * scale),
                            int(arch.box.width() * (right - left) * scale),
                            int(arch.box.height() * (high - low) * scale))
        here = here.intersected(QtCore.QRect(QtCore.QPoint(0, 0), drawn.size()))
        if here.isEmpty():
            return
        piece = drawn.copy(here)
        tint = QtGui.QPainter(piece)
        tint.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Lighten if flip
                                else QtGui.QPainter.CompositionMode.CompositionMode_Multiply)
        tint.fillRect(piece.rect(), GREEN_DARK if flip else GREEN)
        tint.end()
        painter.drawPixmap(origin + here.topLeft(), piece)

    def draw_minaret_glow(self, painter: QtGui.QPainter, origin: QtCore.QPoint, scale: float) -> None:
        """With no prayer due, the tops of the two minarets glow instead of an arch."""
        painter.setPen(Qt.PenStyle.NoPen)
        for box in self.minarets.values():
            where = QtCore.QRectF(origin.x() + box.x() * scale, origin.y() + box.y() * scale,
                                  box.width() * scale, box.height() * scale)
            middle = where.center()
            for step, alpha in ((2.0, 40), (1.5, 70), (1.15, 120)):
                painter.setBrush(QtGui.QColor(255, 193, 7, alpha))
                painter.drawEllipse(middle, where.width() * step * 0.5, where.height() * step * 0.5)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        parchment.fill(painter, self.rect(), palette().paper)
        if not self.ready:
            return
        scaled, origin, scale = self.placement()
        flip = self.flipped
        if self.own_sky:
            if self.sun_up:
                self.draw_birds(painter, scaled, origin)
            else:
                self.draw_stars(painter, scaled, origin)
            self.draw_sky(painter, scaled, origin)
        if self.lit is None and self.idle_glow:
            self.draw_minaret_glow(painter, origin, scale)
        # The film REPLACES the still rather than going over it. Both are complete pictures of
        # the same drawing, so laying one on the other would leave the still's walkers standing
        # where frame one put them while the film's copies walked away from them. The still is
        # what gets drawn when there is no film, or before its first frame arrives.
        frame = self.film_frame(scaled.size(), flip)
        shown = scaled if frame is None else frame
        painter.drawPixmap(origin, shown)
        if self.labels:
            self.draw_labels(painter, origin, scale)
        if self.own_names and self.lit:
            self.tint_the_lit_name(painter, shown, origin, scale)

        # Which prayer it is now: its name on the arch in green, and its time in green in the
        # banner. No box over the arch; that was more shout than help. The green name is drawn
        # by draw_labels above, along with the other four -- it is the same word in a different
        # colour now that the app writes the words rather than the drawing carrying them.
        if self.time_text:
            box = QtCore.QRect(origin.x() + int(self.clock_box.x() * scale),
                               origin.y() + int(self.clock_box.y() * scale),
                               int(self.clock_box.width() * scale),
                               int(self.clock_box.height() * scale))
            font = self.clock_type(box, self.time_text, painter.font())
            self.draw_the_time(painter, font, box, self.clock_ink())

    def clock_ink(self) -> QtGui.QColor:
        """What colour the time on the dome is written in.

        One question, asked of the DOME rather than of the screen: did the dome come out pale
        or dark? `clock_dark` is what the drawing says about its own dome and `flipped` is
        whether the drawing is being shown inside out, so the two together answer it whichever
        way up the artwork is.

        Pale dome, dark lettering; dark dome, light. The two reds are the light and dark
        answers for a black-and-white mosque, where red is the only colour on the screen. On a
        coloured one red is a third colour arguing with Harry's, so a dark dome takes white --
        which is what he asked for -- and a pale coloured dome, should one ever be drawn, still
        takes the dark red rather than disappearing.
        """
        pale = self.clock_dark != self.flipped
        if pale:
            return CLOCK_INK_ON_PALE
        return CLOCK_INK_IN_COLOUR if palette().colour else CLOCK_INK

    # Choosing

    def arch_centre(self, prayer: str) -> QtCore.QPoint | None:
        """The middle of one arch, in this widget's own pixels. The zoom uses it to know what
        it is walking towards."""
        if not self.ready:
            return None
        _, origin, scale = self.placement()
        for arch in self.arches:
            if arch.prayer == prayer:
                middle = arch.box.center()
                return QtCore.QPoint(origin.x() + int(middle.x() * scale),
                                     origin.y() + int(middle.y() * scale))
        return None

    def arch_at(self, point: QtCore.QPoint) -> str | None:
        if not self.ready:
            return None
        _, origin, scale = self.placement()
        x = (point.x() - origin.x()) / scale
        y = (point.y() - origin.y()) / scale
        for arch in self.arches:
            if arch.box.contains(int(x), int(y)):
                return arch.prayer
        return None

    def mousePressEvent(self, event):
        prayer = self.arch_at(event.position().toPoint())
        if not prayer and self.anywhere and self.arches:
            prayer = self.arches[0].prayer
        if prayer:
            self.chosen.emit(prayer)
