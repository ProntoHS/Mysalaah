"""The coloured theme's parchment: a cream backdrop behind every screen, and the torn frame round a film.

Harry, 18 December 2026: the coloured theme was black, because his coloured artwork was drawn on
black. It is now drawn on cream parchment, and this is where the parchment is kept. Light and dark
do not come here at all -- every function answers "nothing to draw" in those modes -- so they stay
as they were, pixel for pixel.

THE RULES THAT MATTER
  * One picture is loaded and scaled ONCE per size, and kept. A repaint is one drawPixmap.
  * It is scaled to COVER the window and cropped, never stretched.
  * A missing or unreadable file is a flat cream (#fdf8ec), never black.
"""
from __future__ import annotations

from pathlib import Path

from .qt import QtCore, QtGui, Qt

#: The cream the backdrop is made of, and what the screen is when the picture is not there.
CREAM = "#fdf8ec"
#: The ink everything is drawn in on cream.
INK = "#20463F"

MAIN = "backgrounds/parchment-main-1920x1080.jpg"
SIDE = "backgrounds/parchment-side-600x1024.jpg"
FRAME = "frames/film-frame-1320x620.png"
#: What the frame is drawn round: a 1280x580 film sits at (20, 20) inside a 1320x620 frame.
FRAME_SIZE = (1320, 620)
FILM_SIZE = (1280, 580)
FILM_AT = (20, 20)

_root: Path | None = None
_cache: dict = {}


def use(assets: Path) -> None:
    """Where the pictures are. Called once, by the window; a different folder clears the cache."""
    global _root
    if _root != Path(assets):
        _root = Path(assets)
        _cache.clear()


def clear() -> None:
    _cache.clear()


def _load(name: str) -> QtGui.QPixmap | None:
    key = ("file", name)
    if key not in _cache:
        picture = None
        if _root is not None:
            pixmap = QtGui.QPixmap(str(_root / name))
            if not pixmap.isNull():
                picture = pixmap
        _cache[key] = picture
    return _cache[key]


def covered(name: str, width: int, height: int) -> QtGui.QPixmap | None:
    """The picture scaled to cover width x height and cropped to exactly that, or None."""
    key = ("cover", name, width, height)
    if key not in _cache:
        source = _load(name)
        made = None
        if source is not None and width > 0 and height > 0:
            scaled = source.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            left, top = (scaled.width() - width) // 2, (scaled.height() - height) // 2
            made = scaled.copy(left, top, width, height)
        _cache[key] = made
    return _cache[key]


def paint(painter: QtGui.QPainter, rect: QtCore.QRect, kind: str = MAIN) -> None:
    """Paint the parchment over [rect] -- the picture, or flat cream if it is not there. At night
    the ground is black, and everything else about the coloured theme is the same."""
    from .theme import is_night, palette
    if is_night():
        painter.fillRect(rect, QtGui.QColor(palette().paper))
        return
    picture = covered(kind, rect.width(), rect.height())
    if picture is None:
        painter.fillRect(rect, QtGui.QColor(CREAM))
    else:
        # 3.11: ONLY WHAT IS BEING REPAINTED. A tile film changes a small square and asks for just
        # that square; copying the whole 1920x1080 picture under it for every frame was 4 ms of a
        # Pi's time, forty times a second. The clip is the dirty region Qt hands the paint event.
        clip = painter.clipBoundingRect().toAlignedRect() if painter.hasClipping() else rect
        dirty = clip.intersected(rect)
        if dirty.isEmpty():
            return
        painter.drawPixmap(dirty, picture, dirty.translated(-rect.topLeft()))


def frame_for(width: int) -> QtGui.QPixmap | None:
    """The torn frame scaled so a film [width] wide fits inside it, pre-scaled and kept."""
    key = ("frame", width)
    if key not in _cache:
        source = _load(FRAME)
        made = None
        if source is not None and width > 0:
            full = round(width * FRAME_SIZE[0] / FILM_SIZE[0])
            made = source.scaledToWidth(full, Qt.TransformationMode.SmoothTransformation)
        _cache[key] = made
    return _cache[key]


def fill(painter: QtGui.QPainter, rect: QtCore.QRect, colour) -> None:
    """The fill that used to start a paintEvent: the screen's paper, in light and dark.

    In the coloured theme it does NOTHING, so the parchment the window painted underneath shows
    through; a page that filled opaque cream here would be a flat patch on the paper.
    """
    from .theme import palette
    if palette().colour:
        return
    painter.fillRect(rect, QtGui.QColor(colour))
