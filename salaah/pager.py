"""The < and > that turn the pages of the children's menu (3.39).

Harry, 25 December 2026: "2 floating < & > buttons in either ends of middle of the screen in the
apps particular theme". Each floats over one end of the menu's drawing, a little under half way
down, where only the corners of the nearest pictures pass behind it.
"""
from __future__ import annotations

from . import theme
from .qt import QtCore, QtGui, QtWidgets

#: Where the middle of each button lies on the menu's drawing (1980 x 1080), how wide the button
#: is drawn there, and how wide it is to a finger.
#: They stand just under the names of the upper row (which end at 496) and over the corner of the
#: lower row's pictures, so that no name is behind them (3.52).
AT = {"prev": (55, 602), "next": (1925, 602)}
DRAWN, TOUCHED = 200, 260
#: Harry, 26 December 2026: "make twice as big", "same location but 50 % transparency" -- so what
#: is behind them can be seen through them.
SEEN = 0.5


class Arrow(QtWidgets.QAbstractButton):
    def __init__(self, menu, which: str, folder):
        super().__init__(menu)
        self.menu, self.which, self.folder = menu, which, folder
        self.movie: QtGui.QMovie | None = None
        self.shown_file = None
        self.setObjectName("pageArrow")
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        menu.installEventFilter(self)
        self.place()

    def file(self):
        suffix = "" if theme.is_colour() else "-mono-white" if theme.is_dark() else "-mono"
        return self.folder / f"page-{self.which}{suffix}.webp"

    def place(self) -> None:
        """Over the drawing, wherever the screen has put it."""
        sheet = self.menu.sheet
        shape = sheet.shape
        k = min(self.menu.width() / shape.width(), self.menu.height() / shape.height())
        box = sheet.on_screen((AT[self.which][0] - TOUCHED // 2, AT[self.which][1] - TOUCHED // 2,
                               AT[self.which][0] + TOUCHED // 2, AT[self.which][1] + TOUCHED // 2))
        box.translate(sheet.mapTo(self.menu, QtCore.QPoint(0, 0)))
        side = max(1, round(TOUCHED * k))
        where = QtCore.QRect(0, 0, side, side)
        where.moveCenter(box.center())
        # Never off the screen: a button half off an edge is half a button.
        where.moveLeft(max(0, min(where.left(), self.menu.width() - side)))
        self.setGeometry(where)
        self.raise_()

    def start(self) -> None:
        file = self.file()
        if self.movie is None or file != self.shown_file:
            self.stop()
            self.movie = QtGui.QMovie(str(file), parent=self)
            self.movie.frameChanged.connect(self.frame)
            self.shown_file = file
        self.movie.start()

    def frame(self, _n: int = 0) -> None:
        self.update()

    def stop(self) -> None:
        if self.movie is not None:
            self.movie.stop()

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show):
            self.place()
        return False

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self.place()
        self.start()

    def hideEvent(self, ev) -> None:
        self.stop()
        super().hideEvent(ev)

    def follow_theme(self) -> None:
        if self.isVisible():
            self.start()
        self.update()

    def paintEvent(self, _ev) -> None:
        if self.movie is None:
            return
        picture = self.movie.currentPixmap()
        if picture.isNull():
            return
        side = round(self.width() * DRAWN / TOUCHED)
        where = QtCore.QRect(0, 0, side, side)
        where.moveCenter(self.rect().center())
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(SEEN)
        painter.drawPixmap(where, picture)
