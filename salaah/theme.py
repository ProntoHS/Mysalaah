"""Screen colours: Harry's coloured artwork, on cream parchment by day and on black by night.

Everything the app draws itself reads its colours from here at the moment it paints, so a change
of theme is a repaint, never a rebuild, and a prayer in progress keeps its place.

Settings offers three choices:

    colour  the coloured artwork, in dark ink on cream parchment (3.09)
    night   THE SAME ARTWORK on black, with warm cream words. Only the pictures that are a pale
            card by day have a dark copy (picture_now), and it does not dim anything:
            brightness has its own setting.
    auto    night from Maghrib until sunrise, and colour the rest of the day

WHY THERE ARE TWO LOOKS AND NOT THREE. Harry, 26 December 2026: "i am wondering if light & dark
is actually useful, considering how great the coloured theme looks", and then "colour, night,
auto". Light and dark were black-and-white drawings of everything, so every picture had to be
made three times. Light did what colour now does. Dark was there for Fajr in a dark room, and
night does that with the pictures he likes. A mat that was on light comes back on colour, and one
that was on dark comes back on night: see settings.carried_over.

NIGHT IS BOTH dark AND colour. `colour` asks "are the pictures the coloured ones?" and `dark` asks
"is the ground black?", and at night both are so. Code that asks `dark` first and means "the line
drawings" has to ask `colour` as well.

AUTO NEVER CHANGES THE SCREEN UNDER ANYBODY. It turns only while the mat is at rest: see
MainWindow.at_rest. Maghrib is exactly when people begin to pray.

LIGHT and DARK below are not offered any more. They are still here, with their drawings, until
the drawings come out of the app; nothing but the tests asks for them.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

MODES = ("colour", "night", "auto")


@dataclass(frozen=True)
class Palette:
    dark: bool
    paper: str          # the background
    ink: str            # the words and lines
    soft: str           # hints and notes
    faint: str          # dividers, the unlit band on the compass
    line: str           # thin borders
    pressed: str        # a button while it is held
    panel: str          # a surface a step off the background (the banner, a pressed pill)
    lapis: str          # headings and links
    highlight: str      # the word being recited
    green: str          # the prayer whose time it is now
    progress_track: str
    progress_fill: str
    #: Last, and with a default, because every field before it has none and a dataclass will
    #: not take a defaulted field ahead of a bare one. Only the two places that choose a
    #: picture and the lettering on the dome ask this; everything else asks `dark`, which is
    #: true in colour as well.
    colour: bool = False


LIGHT = Palette(dark=False, paper="#FFFFFF", ink="#000000", soft="#444444", faint="#BBBBBB",
                line="#D9DCD6", pressed="#DDDDDD", panel="#000000", lapis="#274B8F",
                highlight="#C0392B", green="#3DD07A", progress_track="#2A2E31",
                progress_fill="#5B7FC7")
DARK = Palette(dark=True, paper="#000000", ink="#FFFFFF", soft="#BBBBBB", faint="#555555",
               line="#3A3D40", pressed="#333333", panel="#1C1C1C", lapis="#8FB1F0",
               highlight="#FF5A47", green="#4CD187", progress_track="#2A2E31",
               progress_fill="#5B7FC7")
#: COLOUR IS A LIGHT PALETTE AS OF 3.09: dark ink on cream parchment. Until 3.08 it was the dark
#: palette (Harry drew the coloured artwork on black); on 18 December 2026 he moved the coloured
#: theme onto parchment -- cream #fdf8ec, ink #20463F, gold-brown #986C28, teal #266864,
#: terracotta #A4563E -- and approved dark ink for every word. `dark` is therefore False here, so
#: anything drawn black-on-white in the light theme is drawn the same way on the parchment; what
#: the coloured theme adds is the coloured pictures (`colour`), the parchment and the film frame
#: (see parchment.py). The banner (`panel`) is the ink, with cream lettering, as in light.
COLOUR = Palette(dark=False, paper="#FDF8EC", ink="#20463F", soft="#46635C", faint="#B9A97F",
                 line="#986C28", pressed="#E9DDBF", panel="#20463F", lapis="#266864",
                 highlight="#A4563E", green="#2E7D4F", progress_track="#D8CBA6",
                 progress_fill="#266864", colour=True)

#: NIGHT: the coloured artwork on black (26 December 2026). The words are a warm cream rather than
#: white, because white on black glares in a dark room, and the greens and golds are the parchment's
#: own, lifted until they can be read on black.
NIGHT = Palette(dark=True, paper="#000000", ink="#F1E2C6", soft="#BFAE92", faint="#5A4E3E",
                line="#6B5B45", pressed="#332A20", panel="#1B1611", lapis="#7FC4BD",
                highlight="#FF7A5A", green="#6FC58E", progress_track="#2C251C",
                progress_fill="#3C8D86", colour=True)


#: Which palette each mode uses. The one place that knows.
PALETTES = {"light": LIGHT, "dark": DARK, "colour": COLOUR, "night": NIGHT}


class _Current:
    """The palette in use. A holder rather than a variable, so every module that imported it
    sees a change."""
    palette: Palette = LIGHT


def palette() -> Palette:
    return _Current.palette


def set_mode(mode: str) -> bool:
    """Switches the palette to one of the looks. Returns True if that changed anything.

    "auto" is not a look: ask showing() first, which says which of the two it means just now.
    Anything unknown lands on colour, which is what the mat looks like out of the box by day.
    """
    wanted = PALETTES.get(mode, COLOUR)
    if _Current.palette is wanted:
        return False
    _Current.palette = wanted
    return True


def set_dark(dark: bool) -> bool:
    """Light or dark, the two-way switch this had before there were three modes.

    Kept because it says exactly what it means and a good deal of the suite is written in terms
    of it. It cannot reach the colour palette; set_mode is for that.
    """
    return set_mode("dark" if dark else "light")


def mode() -> str:
    """Which of MODES is in use, by name.

    is_dark() answers two-thirds of this and has since before there were three modes, but
    "not dark" is not the same as "light" now that colour exists, and pillar_match needs to
    tell colour from dark to pick a board. Read back off the palette rather than stored
    beside it, so it cannot drift from what set_mode actually did.
    """
    for name, chosen in PALETTES.items():
        if _Current.palette is chosen:
            return name
    return "light"


def is_dark() -> bool:
    return _Current.palette.dark


def is_colour() -> bool:
    return _Current.palette.colour


# THERE IS NO other(). 2.06 had one -- the strip across the top was deliberately the inverse
# of the mat, white at night and black by day -- and 2.07 takes it out at Harry's asking after
# he saw it on the mat. The strip is the mat's own theme again: black with white lettering when
# the mat is dark, white with black when it is light.
#
# It is noted rather than simply deleted because the idea was sound and the colours were
# already there for it, so it will look tempting again. What it cost was legibility of a
# different kind: a strip that disagrees with everything under it reads as a separate device
# bolted to the top of the screen. If it ever comes back, it comes back because somebody looked
# at the mat and wanted it, not because the palette makes it easy.


def is_night() -> bool:
    return _Current.palette is NIGHT


def picture_now(path):
    """The picture to show as the mat looks now: at night `NAME-night.png` if there is one, a dark
    copy of a picture that is a pale card by day. Found on disk, like filmsheet's twins."""
    if path is None or not is_night():
        return path
    twin = path.with_name(f"{path.stem}-night{path.suffix}")
    return twin if twin.is_file() else path


def evening(up: bool, through: float) -> tuple[bool, float]:
    """The sky for a room or a mosque. In the night look the sun is always down, so that a mat that
    was asked to be dark in the daytime is not full of daylight. The turning world is not asked: it
    shows where the sun really is."""
    return (False, 0.35) if up and is_night() else (up, through)


def showing(mode: str, now: datetime, times: dict) -> str:
    """Which look a mode means at this moment: "auto" is night from Maghrib until sunrise."""
    if mode == "auto":
        return "night" if _auto_is_dark(now, times) else "colour"
    return mode


def _auto_is_dark(now: datetime, times: dict) -> bool:
    """Auto's rule: dark from Maghrib until sunrise, and without the times (a place so far north
    the sun does not set) the clock, 7pm to 7am."""
    sunrise, maghrib = times.get("sunrise"), times.get("maghrib")
    if sunrise is None or maghrib is None:
        return now.hour >= 19 or now.hour < 7
    clock = now.time()
    return clock >= _time(maghrib) or clock < _time(sunrise)


def _time(value):
    return value.time() if isinstance(value, datetime) else value


def place_blue() -> str:
    """The place name and its pin on the top strip (3.64): a bright light blue on a dark strip, and on a light one a
    deeper blue, because light blue on the parchment cannot be read."""
    return "#4FC3F7" if palette().dark else "#0277BD"
