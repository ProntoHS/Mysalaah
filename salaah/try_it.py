"""At the end of a topic, the game that goes with it: its picture, Try and Dismiss (3.43).

Harry, 26 December 2026: "in the last slide of the hajj slides, a pop icon should appear of Hajj
Explorer and 2 options Try or Dismiss. the try button will open hajj explorer" -- and the same for
Umrah, Wu'du, Friday and the Five Pillars.

It lies over the topic's last slide and nothing under it can be touched until it is answered. The
picture is the game's own moving tile from the menu it is opened from.
"""
from __future__ import annotations

from .filmsheet import tile_path
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import palette

#: topic: (the game's tile, the menu folder its picture is in, the title's place)
OFFERS = {
    "hajj": ("hajjexplorer", "knowledge-menu", ("hajj-explorer", None)),
    "umrah": ("umrahexplorer", "knowledge-menu", ("umrah-explorer", None)),
    "wudu": ("wuduguide", "children-2", (None, "popup.wuduguide")),
    "friday": ("mosque", "children", ("walk-to-the-mosque", None)),
    "pillars": ("pillars", "children", ("build-upon-five", None)),
}


class TryIt(QtWidgets.QWidget):
    wanted = Signal(str)            # Try was pressed: the game's tile

    def __init__(self, screen):
        super().__init__(screen)
        self.win = screen.win
        self.tile = ""
        self.title = ""
        self.movie: QtGui.QMovie | None = None
        self.try_button = QtWidgets.QPushButton(self)
        self.no_button = QtWidgets.QPushButton(self)
        for button in (self.try_button, self.no_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.try_button.clicked.connect(self._try)
        self.no_button.clicked.connect(self.put_away)
        screen.installEventFilter(self)
        self.hide()

    def offer(self, topic: str, title: str) -> None:
        self.tile, folder, _ = OFFERS[topic]
        self.title = title
        colours = palette()
        where = self.win.assets / folder
        file = tile_path(where, self.tile, black=colours.dark, mono=not colours.colour)
        self.drop_the_film()
        self.movie = QtGui.QMovie(str(file), parent=self)
        self.movie.frameChanged.connect(lambda _n: self.update(self.picture_box()))
        self.try_button.setText(self.win.t("popup.try"))
        self.no_button.setText(self.win.t("popup.dismiss"))
        self.setGeometry(self.parentWidget().rect())
        self.place()
        self.show()
        self.raise_()
        self.movie.start()

    def drop_the_film(self) -> None:
        if self.movie is not None:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def put_away(self) -> None:
        self.drop_the_film()
        self.hide()

    def _try(self) -> None:
        tile = self.tile
        self.put_away()
        self.wanted.emit(tile)

    # ---- where everything is ----
    def card(self) -> QtCore.QRect:
        tall = round(self.height() * .80)
        wide = min(round(tall * .90), round(self.width() * .90))
        box = QtCore.QRect(0, 0, wide, tall)
        box.moveCenter(self.rect().center())
        return box

    def picture_box(self) -> QtCore.QRect:
        card = self.card()
        side = min(round(card.height() * .74), round(card.width() * .88))
        return QtCore.QRect(card.center().x() - side // 2,
                            card.top() + round(card.height() * .045), side, side)

    def title_box(self) -> QtCore.QRect:
        """Inside the tile's frame, where the menu writes the game's name."""
        picture = self.picture_box()
        side = picture.width()
        return QtCore.QRect(picture.left() + round(side * .09), picture.top() + round(side * .73),
                            round(side * .82), round(side * .20))

    def place(self) -> None:
        card = self.card()
        gap = card.width() // 20
        wide, tall = (card.width() - 3 * gap) // 2, round(card.height() * .15)
        top = card.bottom() - tall - gap
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        left, right = card.left() + gap, card.left() + 2 * gap + wide
        self.try_button.setGeometry(left if rtl else right, top, wide, tall)
        self.no_button.setGeometry(right if rtl else left, top, wide, tall)
        colours = palette()
        size = max(10, round(tall * .34))
        face = (f"font-size:{size}px; font-weight:bold; border-radius:{tall // 4}px;"
                f" border:{max(2, tall // 30)}px solid {colours.ink};")
        self.try_button.setStyleSheet(
            f"QPushButton {{ {face} background:{colours.ink}; color:{colours.paper}; }}")
        self.no_button.setStyleSheet(
            f"QPushButton {{ {face} background:{colours.paper}; color:{colours.ink}; }}")

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QtCore.QEvent.Type.Resize and not self.isHidden():
            self.setGeometry(obj.rect())
            self.place()
        return False

    def hideEvent(self, event) -> None:
        # Leaving the topic by any way out: it is not waiting there next time.
        self.drop_the_film()
        if not self.isHidden():
            self.hide()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        colours = palette()
        painter = QtGui.QPainter(self)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing
                               | QtGui.QPainter.RenderHint.SmoothPixmapTransform
                               | QtGui.QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 150))
        card = self.card()
        edge = max(2, card.height() // 160)
        painter.setPen(QtGui.QPen(QtGui.QColor(colours.ink), edge))
        painter.setBrush(QtGui.QColor(colours.paper))
        painter.drawRoundedRect(card, card.height() * .05, card.height() * .05)
        if self.movie is not None:
            frame = self.movie.currentPixmap()
            if not frame.isNull():
                box = self.picture_box()
                size = frame.size().scaled(box.size(), Qt.AspectRatioMode.KeepAspectRatio)
                where = QtCore.QRect(QtCore.QPoint(0, 0), size)
                where.moveCenter(box.center())
                painter.drawPixmap(where, frame)
        painter.setPen(QtGui.QColor(colours.ink))
        box = self.title_box()
        font = QtGui.QFont(Fonts.for_panel(self.title))
        font.setBold(True)
        size = max(10, round(box.height() * .52))
        font.setPixelSize(size)
        wide = QtGui.QFontMetrics(font).horizontalAdvance(self.title)
        if wide > box.width():
            font.setPixelSize(max(10, size * box.width() // wide))
        painter.setFont(font)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.title)
