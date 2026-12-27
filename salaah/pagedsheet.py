"""A menu shown eight tiles to a page, in an order that changes each time it is opened (3.44).

Harry, 26 December 2026: "i want every time the knowledge menu is opened, the tiles are in a
different order, makes you see all the topics and encourages exploring, do the same with childrens
menu". The order is shuffled when the menu is opened from the front, and then stays put: turning
the page, or coming back from a topic or a game, finds everything where it was left. Empty boxes
are always at the end.

Each tile is its own small film and its own picture of its name (labels/), so any tile can stand in
any of the eight boxes: "paged" in menu.json says where the boxes are.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from . import filmsheet
from .filmsheet import KEEP, FilmSheet, tile_path, tinted
from .knowledge import Tile
from .qt import QtCore, QtGui, QtWidgets
from .theme import palette

PER_PAGE = 8


class PagedSheet(FilmSheet):
    def __init__(self, window, folder: str, names, luck: random.Random | None = None):
        # NOT FilmSheet.__init__, which lays one drawn sheet out once. The fields it sets are set
        # here and everything that draws and moves the tiles is its own.
        QtWidgets.QWidget.__init__(self)
        self.win = window
        self.folder = folder
        self.setObjectName("filmSheet")
        self.where = Path(window.assets) / folder
        self.lang = window.settings.lang
        self.luck = luck or random.Random()
        self.names = list(names)
        self.dealt = list(names)
        self.page = 0
        self.tiles: list[Tile] = []
        self.boxes: dict[str, tuple] = {}
        self.order: list[str] = []
        self.reels: dict = {}
        self.spare_boxes: dict = {}
        self.spare_cards: dict = {}
        self.overlays: dict = {}
        self.overlay_spec: dict = {}
        self.overlay_theme = None
        self.overlay_transparent = False
        self.film = None
        self.sheet = None
        self.plain = None
        self.words = QtGui.QPixmap()
        self.words_cached = QtGui.QPixmap()
        self.words_cached_key = None
        self.playing_key = None
        self.playing_colour = False
        self.transparent = True
        self.tiled = False
        self.mono = False
        self.turns = KEEP
        self.cursor = 0
        self.shape = QtCore.QSize()
        self.slots: list[tuple] = []
        self.name_at = (217, 391)
        try:
            described = json.loads((self.where / "menu.json").read_text(encoding="utf-8"))
            self.shape = QtCore.QSize(*(int(n) for n in described["size"]))
            paged = described["paged"]
            self.slots = [tuple(box) for box in paged["slots"]]
            self.name_at = tuple(paged["name_at"])
        except (OSError, ValueError, KeyError, TypeError):
            return
        for name in self.names:
            tile = Tile(window.images, self.where / f"{name}.png", name, quiet=True)
            tile.setParent(self)
            tile.clicked.connect(lambda _=False, n=name: self.chose.emit(n))
            self.tiles.append(tile)
        self.deal_out()

    # Which tiles are on the page

    @property
    def pages(self) -> int:
        return max(1, (len(self.names) + PER_PAGE - 1) // PER_PAGE)

    def on_page(self) -> list[str]:
        start = self.page * PER_PAGE
        return self.dealt[start:start + PER_PAGE]

    def shuffle(self) -> None:
        """A new order, from the first page. Never the same order twice running."""
        was = list(self.dealt)
        while len(self.names) > 1 and self.dealt == was:
            self.dealt = self.luck.sample(self.names, len(self.names))
        self.page = 0
        self.deal_out()

    def turn(self, by: int) -> None:
        self.page = (self.page + by) % self.pages
        self.deal_out()

    # Putting them on the screen

    @property
    def look(self) -> tuple:
        c = palette()
        return (c.dark, c.colour, c.ink)

    def deal_out(self) -> None:
        """Stand this page's tiles in the boxes, the rest of the boxes empty."""
        self.stop_reels()
        self.mono = filmsheet.MONO and not palette().colour
        self.order = self.on_page()
        self.boxes = dict(zip(self.order, self.slots))
        self.spare_boxes = {f"blank{i}": box for i, box in enumerate(self.slots[len(self.order):])}
        self.reels = self.open_reels(self.where)
        self.spare_cards = self.open_spares(self.where)
        self.words = tinted(self.names_of_the_page(), palette().ink)
        self.words_cached_key = None
        self.tiled = bool(self.reels)
        self.playing_key = self.look
        self.playing_colour = palette().colour
        self.cursor = 0
        for tile in self.tiles:
            tile.setVisible(tile.name in self.boxes)
        self.lay_out_the_targets()
        if self.isVisible():
            self.start_reels()
        self.update()

    def names_of_the_page(self) -> QtGui.QPixmap:
        sheet = QtGui.QPixmap(self.shape)
        sheet.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(sheet)
        for name, box in self.boxes.items():
            label = self.label_of(name)
            if not label.isNull():
                painter.drawPixmap(box[0] + self.name_at[0] - label.width() // 2,
                                   box[1] + self.name_at[1] - label.height() // 2, label)
        painter.end()
        return sheet

    def label_of(self, name: str) -> QtGui.QPixmap:
        for lang in (self.lang, "en"):
            path = self.where / "labels" / f"{name}.{lang}.png"
            if path.is_file():
                return QtGui.QPixmap(str(path))
        return QtGui.QPixmap()

    def open_spares(self, folder: Path) -> dict:
        # Asked the old way when coloured, as open_reels asks, and for the same reason.
        path = (tile_path(folder, "blank", palette().dark, mono=True) if self.mono
                else tile_path(folder, "blank", palette().dark))
        card = QtGui.QPixmap(str(path)) if path.is_file() else QtGui.QPixmap()
        return {} if card.isNull() else {name: card for name in self.spare_boxes}

    def lay_out_the_targets(self) -> None:
        box, scale = self.placement()
        for tile in self.tiles:
            if tile.name not in self.boxes:
                continue
            left, top, right, bottom = self.boxes[tile.name]
            tile.setGeometry(box.x() + int(left * scale), box.y() + int(top * scale),
                             max(1, int((right - left) * scale)),
                             max(1, int((bottom - top) * scale)))
            tile.raise_()

    @property
    def ready(self) -> bool:
        return self.tiled and bool(self.tiles)

    def play(self, _sheet=None) -> bool:
        self.deal_out()
        return self.tiled

    def follow_theme(self) -> None:
        if self.playing_key != self.look:
            self.deal_out()
        self.update()

    def play_overlays(self) -> None:
        pass
