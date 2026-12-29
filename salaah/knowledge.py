"""What the 7" screen offers between prayers: six tiles, chosen here, opened on the big screen.

That division is the point of it. The little screen is within reach of somebody sitting on the
mat, so it holds the controls; the big screen is a few feet away, so it holds the words, at a
size worth reading from there.

Three of the six have something behind them -- the Qur'an, the du'as and the six kalima. The
other three are drawn and touchable and land on a screen that says so. They are here rather
than left out because the menu is one picture cut into six, and because a tile that is coming
is easier to live with than a menu that changes shape later.

It takes the place the Qibla compass used to have. The mat now has a mechanical compass set into
its frame, so the screen no longer has to be one.

The tiles are pictures rather than drawn here, because they were drawn by hand and the lettering
on them is part of the design. They are black on white, so on the dark screen they are inverted
the same way the posture figures are -- three white slabs glowing at Fajr would be no good.
"""
from __future__ import annotations

from pathlib import Path

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .theme import palette

# The tiles, in reading order: two across, three down, the way they were drawn. The name is
# the picture's file name and the word the rest of the app knows the section by.
# "salaah" is not a section of the Knowledge Corner at all: it is the way back to the front
# door, and it took the square the six kalima had until the du'a menu gave them one of its own.
# A tile rather than a button because this menu is six squares and always has been.
# Eight now rather than six: Harry redrew the sheet with Wu'du and a sixth on the end and the
# other six smaller. That sixth was Nasheeds until 1.70 and is Radio now -- the shelf of
# recordings nobody could legally fill became a handful of stations played off the internet.
# Reading order off Harry's sheet, which he has now reordered three times -- so this is read
# off the drawing rather than remembered. Two across, four down.
# Wu'du gave that square up in 1.88. It is now Children, and the wu'du steps are the first
# thing behind it -- so nothing has been taken away, it has been moved one press deeper to make
# room for the things meant for a child. The box is the same box; only the drawing in it and
# the name of it changed. See ui.open_the_children_menu.
#
# TEN at 1.89, and the grid is a row taller: Learn and Knowledge went in, and the boxes moved
# with them, so assets/knowledge/menu.json carries new coordinates rather than renamed ones.
# Reading order off the new sheet again -- Qur'an/Salaah, Hadith/Du'as, Children/Learn,
# Knowledge/World, Settings/Radio -- which is NOT the old order with two appended: Radio and
# Settings and World all moved. tools/check_menu_names.py reads the words out of the drawing
# and refuses this list if it ever drifts from them again.
#
# Wu'du came back within reach at 1.89 too, one press behind Knowledge. Harry's new children's
# sheet has no Wu'du tile on it at all, so without that route it was unreachable from anywhere.
# TEN STILL AT 2.31, but Learn has gone and Local has arrived. Harry drew a new sheet in all
# ten languages: "i have removed learn and shuffled a few icons around. you will need to map
# accordingly." The boxes have NOT moved -- the grid is the same ten rectangles -- so nothing
# in menu.json's coordinates changed. What changed is which word is drawn in two of them, and
# that is exactly the kind of change nothing in the app can see: box 5 used to say Learn and
# now says Knowledge, box 6 used to say Knowledge and now says Local.
#
# Each of the ten drawings was cropped at these coordinates and read before this list was
# touched. Learn had no screen behind it in any case -- it fell through to "Not filled in
# yet" -- so nothing was lost with it.
TILES = ("quran", "salaah", "hadith", "duas", "children", "knowledge", "local", "world",
         "settings", "radio")
ACROSS = 2


class Tile(QtWidgets.QAbstractButton):
    """One touchable picture, as large as its share of the screen allows.

    An QAbstractButton rather than a QPushButton with an icon: a button draws its own frame and
    background and fights the picture, and on a touchscreen the whole tile should be the target
    rather than a rectangle somewhere inside it.
    """

    #: 3.53. A touched tile shows the pressed colour alone, as the films' menus do. Harry asked it of the prophets.
    blank_when_pressed = False

    def __init__(self, pictures, path: Path, name: str, quiet: bool = False):
        super().__init__()
        self.pictures = pictures
        self.path = path
        self.name = name
        # A quiet tile draws nothing but the press. It is the touch target laid over an animated
        # sheet, where the picture is the film underneath and this is only the part you put your
        # finger on -- but it still knows its name and its still picture, so the rest of the mat
        # cannot tell the two kinds apart and the fallback to stills needs no second code path.
        self.quiet = quiet
        self.setObjectName("tile")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(80)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        colours = palette()
        if self.isDown():
            p.fillRect(self.rect(), QtGui.QColor(colours.pressed))
            if self.blank_when_pressed:
                return
        if self.quiet:
            return
        # The cache inverts for the dark screen and scales to the box, so the tile is drawn the
        # same way as every other picture in the app rather than by its own rules.
        picture = self.pictures.get(self.path, self.rect().size())
        if picture.isNull():
            p.setPen(QtGui.QColor(colours.ink))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.name)
            return
        where = picture.rect()
        where.moveCenter(self.rect().center())
        p.drawPixmap(where.topLeft(), picture)

    def sizeHint(self):
        return QtCore.QSize(433, 448)      # the size they were drawn at


class KnowledgeScreen(QtWidgets.QWidget):
    """The six tiles, two across and three down, filling the 7" screen.

    No heading over them. The tiles carry their own words, so a title above was saying a third
    thing on a screen that only has room for two -- and it took height the tiles wanted.
    """

    chose = Signal(str)

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("knowledge")
        lay = QtWidgets.QGridLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        # One moving picture if the folder has one; the eight stills if it does not.
        from .filmsheet import FilmSheet
        self.sheet = FilmSheet(window, "knowledge", list(TILES))
        if self.sheet.ready:
            self.sheet.chose.connect(self.chose.emit)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.sheet, 0, 0)
            self.tiles = self.sheet.tiles
            return
        self.sheet.deleteLater()
        self.sheet = None

        self.tiles = []
        for i, name in enumerate(TILES):
            tile = Tile(self.win.images, self.win.assets / "knowledge" / f"{name}.png", name)
            tile.clicked.connect(lambda _=False, n=name: self.chose.emit(n))
            lay.addWidget(tile, i // ACROSS, i % ACROSS)
            self.tiles.append(tile)
        # No row or column stretch set here. A tile is already Expanding in both directions, so
        # the grid shares the screen out between them on its own -- lines that set the stretch
        # as well changed nothing, which was proved by taking them out and measuring.

    def follow_theme(self) -> None:
        if self.sheet is not None:
            self.sheet.follow_theme()
        for tile in self.tiles:
            tile.update()          # the cache keys on light or dark, so this is all it takes

    def retitle(self) -> None:
        """Nothing to retitle: the words are drawn into the tiles. Kept so the screen still
        answers the call the rest of the app makes when the language changes."""
