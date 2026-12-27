"""The eighteen kinds of du'a, drawn as tiles on the big screen.

Touching Du'as on the 7" used to drop straight into one long list. That list is only going to
get longer -- there is a du'a for waking, for eating, for setting off, for worry -- and a single
scroll of them is no way to find the one you want while you are stood at the door. So the list
is now reached through a picture: eighteen tiles, and behind each one only the du'as that belong
to it.

The tiles are one drawing cut into eighteen, the same way the 7" menu is, so they share a hand
and the lettering on them is part of the design. Black on white, inverted for the dark screen by
the same cache that inverts the posture figures.

A category with nothing behind it yet still shows. It is drawn, it is touchable, and it lands on
the screen that says there is nothing here yet -- named, so it says WHICH one is empty. Hiding
the empty ones would make the menu change shape every time a du'a is added, and would quietly
tell nobody that the mat is missing most of them.
"""
from __future__ import annotations

from .qt import QtCore, QtWidgets, Qt, Signal
from .filmsheet import FilmSheet
from .pagedsheet import PagedSheet
from .render import Banner
from .knowledge import Tile

# In the order they were drawn: six across, three down. The name is the picture's file name,
# the word the rest of the app knows the category by, and what `cat` says in duas.json.
CATEGORIES = (
    "morning", "evening", "sleep", "waking", "food", "home",
    "mosque", "travel", "prayer", "protection", "forgiveness", "guidance",
    "gratitude", "family", "health", "worry", "knowledge",
)
# SEVENTEEN since 2.80. The eighteenth square was the six kalima, which are not a kind of du'a.
# Harry, 11 December 2026: "in the du'as section we have 6 Kalima icon, can you remove it and
# place it in knowledge menu next to wu'du". The tile is now drawn in the Knowledge menu's
# films and the square here is empty in every language and both themes -- see
# tools/move_kalima_tile.py. Before that it was "General du'as", the bin everything that did
# not fit went into, which Harry took out.
ACROSS = 6


# The eighteen headings on the hadith sheet, in the order Harry drew them: six across, three
# down. What `cats` says in hadith.json, and the name of each tile's picture.
#
# Twelve when the section was built, four across. Harry redrew the sheet with six more on a
# third row -- marriage, business, justice, greetings, dress, health -- and the first twelve
# smaller to make room. Read off the drawing rather than remembered: the order here is the
# order the tiles appear in, and the boxes come out of menu.json, cut from that same sheet.
#
# A narration can be filed under several of these at once. `cats` is a list and the board asks
# whether a heading is in it, which is how the du'as have always worked, so nothing here had to
# change for it.
SAYINGS = ("faith", "prayer", "purification", "fasting", "charity", "hajj",
           "knowledge", "character", "family", "community", "daily", "hereafter",
           "marriage", "business", "justice", "greetings", "dress", "health")
SAYINGS_ACROSS = 6

#: The games that came after the first eight (3.39). Since 3.44 they are dealt with the rest.
CHILDREN_PAGE_2 = ("wuduguide",)


def drawn_in(folder, name: str, lang: str):
    """The picture of this tile in that language, or the English one if it was not drawn.

    The still menus have the same problem the animated ones do: the words are part of the
    drawing, not text laid over it, so following the language means a different FILE. The
    animated sheets solve it with a films map in menu.json; a grid of stills has no such file,
    so the language goes on the end of the name -- step-hands.fr.png beside step-hands.png.

    English keeps the bare name. It is the one every other part of the mat falls back to, and
    renaming it to step-hands.en.png would have meant every folder of stills needing the full
    set before any of it worked.
    """
    if lang and lang != "en":
        said = folder / f"{name}.{lang}.png"
        if said.is_file():
            return said
    return folder / f"{name}.png"


class DuaMenu(QtWidgets.QWidget):
    """A sheet of tiles filling the big screen: eighteen of them, du'as or hadith headings."""

    chose = Signal(str)
    back = Signal()             # the banner's Back, when there is one
    step = Signal(bool)         # and its < and >

    def __init__(self, window, names=CATEGORIES, folder="duas-menu", across=ACROSS, title=None,
                 paged=False):
        # The three arguments are what the hadith menu needed: twelve tiles four across, out of
        # its own drawing. Everything else about the screen -- the grid, the picture cache that
        # inverts for the dark screen, the empty-kind fallback -- is the same, and a second copy
        # of it would have been a second place to fix anything found in the first.
        super().__init__()
        self.win = window
        self.folder = folder
        self.across = across
        self.setObjectName("duaMenu")
        self.banner: Banner | None = None
        if title is None:
            lay = QtWidgets.QGridLayout(self)
        else:
            # A BANNER ACROSS THE TOP when the menu is given a title (2.87: Wu'du). The same bar
            # the Five Pillars wear -- Back, the title, < > -- above the tiles, flush to the
            # edges as theirs is, with the tiles in a holder of their own below it so that the
            # margin they have always had stays theirs and does not push the bar in.
            outer = QtWidgets.QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
            self.banner = Banner(window, title)
            self.banner.back.connect(self.back.emit)
            self.banner.step.connect(self.step.emit)
            outer.addWidget(self.banner)
            holder = QtWidgets.QWidget()
            outer.addWidget(holder, 1)
            lay = QtWidgets.QGridLayout(holder)
        lay.setContentsMargins(window.px(12), window.px(12), window.px(12), window.px(12))
        lay.setSpacing(window.px(10))
        top = 0

        # Drawn as one moving picture if the folder has one, and as the separate stills if it
        # does not. The sheet keeps the same Tile objects for its touch targets, so everything
        # downstream -- the names, the pictures, what a press does -- is the same either way.
        self.sheet = (PagedSheet if paged else FilmSheet)(window, folder, list(names))
        if self.sheet.ready:
            self.sheet.chose.connect(self.chose.emit)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.sheet, top, 0, 1, max(1, across))
            self.tiles: list[Tile] = self.sheet.tiles
            return
        self.sheet.deleteLater()
        self.sheet = None

        # The grid follows the app's layout direction, so in Urdu and Arabic the first tile is
        # the RIGHTMOST one and the row reads right to left.
        #
        # 1.59 pinned this to left-to-right. That was mine and it was wrong. The reasoning was
        # that Harry had drawn the Urdu and Arabic sheets with step 1 on the left like the
        # others, so mirroring them showed his drawing back to front -- true at the time, and
        # the wrong conclusion: the right fix was the drawing, not the layout. He has redrawn
        # both sheets with step 1 on the right, which is how somebody reading Urdu or Arabic
        # comes to a row of seven things, and they are cut to match. The pin has gone with it.
        self.tiles: list[Tile] = []
        for i, name in enumerate(names):
            tile = Tile(window.images, drawn_in(window.assets / folder, name,
                                                window.settings.lang), name)
            tile.clicked.connect(lambda _=False, n=name: self.chose.emit(n))
            lay.addWidget(tile, top + i // across, i % across)
            self.tiles.append(tile)

    @property
    def ready(self) -> bool:
        """Whether the drawing is there. Without it the du'as fall back to the plain list
        rather than to eighteen empty rectangles.

        WHICH DRAWING depends on which one is being shown. With a film, the film is the whole
        picture and the tiles above it are invisible buttons built with quiet=True; the still
        PNG each one names is never drawn. Asking for those stills anyway is a requirement the
        screen does not have, and in 1.97 it took the children's menu away altogether: the
        sixth tile arrived with a film that draws it perfectly well and no mosque.png behind
        it, so every tile but one had a still, `ready` said no, and ui.py deleted the menu and
        set it to None. The Children tile on the main menu then read "not filled in yet".

        That is the second time this has happened -- see the note in
        test_every_menu_has_a_still_for_every_tile_it_wires, where three missing PNGs did the
        same thing in October -- and the first time it was fixed by supplying the files. The
        files were the wrong fix. A still that nothing draws is not what makes this screen
        work, and a menu is not unready because a picture it will never show is absent.

        Without a film the stills ARE the drawing, and there the old question is the right
        one, so it is still asked.
        """
        if self.sheet is not None:
            return self.sheet.ready
        return all(t.path.is_file() for t in self.tiles)

    def follow_theme(self) -> None:
        if self.sheet is not None:
            self.sheet.follow_theme()
        for tile in self.tiles:
            tile.update()

    def retitle(self, title: str | None = None) -> None:
        """The words are drawn into the tiles, so there is nothing here to translate -- except
        the banner's title, when there is a banner and the caller says what it is now. Kept so
        the screen answers the call the rest of the app makes when the language changes."""
        if self.banner is not None and title is not None:
            self.banner.set_title(title)

    def sizeHint(self):
        return QtCore.QSize(1920, 1008)
