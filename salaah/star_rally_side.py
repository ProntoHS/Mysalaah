"""What Star Rally's small screen is made of, in the look of the other games (Time Keeper, Light to the
Ka'bah, Walk to the Mosque ...): a title bar with a speaker, big coloured buttons with a line of help, and
gold-edged boxes on parchment. Laid out for 600 by 1024, and scaled by the window's side_px.
"""
from __future__ import annotations

from .qt import QtCore, QtGui, QtWidgets, Qt
from .render import Fonts
from .theme import mode as theme_mode

#: The other games' own colours. A name in HUES is a kind of button; in black and white they are all alike.
THEMES = {
    "colour": dict(bg="#fdf8ec", ink="#20463f", bar="#266864", barink="#fdf8ec", accent="#986c28", line="#d99a2b",
                   box="#f3e6c6", button="#266864", buttonink="#fdf8ec"),
    "light": dict(bg="#ffffff", ink="#000000", bar="#ffffff", barink="#000000", accent="#000000", line="#000000",
                  box="#ffffff", button="#ffffff", buttonink="#000000"),
    "dark": dict(bg="#000000", ink="#ffffff", bar="#000000", barink="#ffffff", accent="#ffffff", line="#ffffff",
                 box="#000000", button="#000000", buttonink="#ffffff")}
THEMES["night"] = dict(THEMES["colour"], bg="#000000", ink="#f1e2c6", bar="#1d4541", barink="#fdf8ec", accent="#d9b46a", line="#8a6a3a", box="#1b1611")
HUES = {"together": "#266864", "match": "#4a6fa0", "online": "#4a4380", "go": "#266864", "leave": "#986c28"}


def colours() -> dict:
    return THEMES[theme_mode()]


def face(win, words: str, px: int, bold: bool = True):
    """A font that can write [words] in the mat's language."""
    urdu = win.pack.lang == "ur" and bool(words.strip(" 0123456789:"))     # a score is only figures
    font = QtGui.QFont(Fonts.arabic("noto") if urdu else Fonts.for_text(words))
    font.setPixelSize(max(1, int(px)))
    font.setWeight(QtGui.QFont.Weight.DemiBold if bold else QtGui.QFont.Weight.Medium)
    return font


def fit(win, words: str, px: int, wide: float, bold: bool = True):
    """The same, made smaller until the words go on one line."""
    while True:
        font = face(win, words, px, bold)
        if px <= 12 or QtGui.QFontMetricsF(font).horizontalAdvance(words) <= wide:
            return font
        px -= 1


class Tile(QtWidgets.QPushButton):
    """A button of the other games. [kind] is one of HUES, or "box" for a choice in a gold-edged box."""

    def __init__(self, win, kind: str, high: int, size: int, press):
        super().__init__()
        self.win, self.kind, self.size_ = win, kind, size
        self.help = ""
        self.picture = None
        self.chosen = False                    # one of a pair, and this is the one
        self.setObjectName("gameButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(win.side_px(high))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda _=False: press())

    def sizeHint(self):
        return QtCore.QSize(self.win.side_px(120), self.minimumHeight())

    minimumSizeHint = sizeHint

    def say(self, words: str, help: str = "", picture=None) -> None:
        if (words, help) != (self.text(), self.help) or picture is not self.picture:
            self.help, self.picture = help, picture
            self.setText(words)
            self.update()

    def choose(self, chosen: bool) -> None:
        if chosen != self.chosen:
            self.chosen = chosen
            self.update()

    def paintEvent(self, _):
        c, plain, px = colours(), theme_mode() not in ("colour", "night"), self.win.side_px
        box = self.kind == "box" and (plain or not self.chosen)
        p = QtGui.QPainter(self)
        p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        back = QtGui.QColor(c["box"] if box else c["button"] if plain else HUES.get(self.kind, HUES["go"]))
        ink = QtGui.QColor(c["ink"] if box else c["buttonink"])
        if self.isDown() or plain and self.chosen:
            back, ink = (ink, back) if plain else (back.darker(118), ink)
        edge = px(3)
        p.setPen(QtGui.QPen(QtGui.QColor(c["line"]), edge) if plain or box else Qt.PenStyle.NoPen)
        p.setBrush(back)
        whole = QtCore.QRectF(self.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2)
        p.drawRoundedRect(whole, px(20), px(20))
        p.setPen(ink)
        inside = whole.adjusted(px(16), px(4), -px(16), -px(4))
        words = self.text()
        font = fit(self.win, words, px(self.size_), inside.width() - (self.picture.width() + px(12) if self.picture else 0))
        if self.picture is not None:
            wide = QtGui.QFontMetricsF(font).horizontalAdvance(words)
            if self.help:                      # the small line may be the longer of the two
                small = face(self.win, self.help, px(23), False)
                wide = max(wide, min(QtGui.QFontMetricsF(small).horizontalAdvance(self.help) + px(4),
                                     inside.width() - self.picture.width() - px(12)))
            left = inside.center().x() - (self.picture.width() + px(12) + wide) / 2
            rtl = self.win.pack.rtl
            at = left + wide + px(12) if rtl else left
            p.drawPixmap(QtCore.QPointF(at, inside.center().y() - self.picture.height() / 2), self.picture)
            inside = QtCore.QRectF(left if rtl else left + self.picture.width() + px(12), inside.y(), wide + 2, inside.height())
        p.setFont(font)
        one_line = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextSingleLine
        if self.help:
            p.drawText(QtCore.QRectF(inside.x(), inside.y() + inside.height() * .06, inside.width(), inside.height() * .52), one_line, words)
            p.setFont(fit(self.win, self.help, px(23), inside.width(), False))
            p.drawText(QtCore.QRectF(inside.x(), inside.y() + inside.height() * .55, inside.width(), inside.height() * .38), one_line, self.help)
        else:
            p.drawText(inside, one_line, words)
        p.end()


class Speaker(QtWidgets.QPushButton):
    """The speaker in the title bar, as in the other games. It is the app's own "game sounds" switch."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(win.side_px(96), win.side_px(96))
        self.clicked.connect(self.turn)

    def turn(self) -> None:
        self.win.settings.game_sounds = not self.win.settings.game_sounds
        self.win.persist()
        self.update()

    def paintEvent(self, _):
        c, k = colours(), self.win.side_px(100) / 100
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(c["bar"]))
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(k, k)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(c["barink"]))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*at) for at in
                                       ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))]))
        p.setPen(QtGui.QPen(QtGui.QColor(c["barink"]), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.win.settings.game_sounds:
            for r in (11, 21):
                p.drawArc(QtCore.QRectF(4 - r, -r, 2 * r, 2 * r), -48 * 16, 96 * 16)
        else:
            p.drawLine(12, -9, 28, 9)
            p.drawLine(28, -9, 12, 9)
        p.end()


def framed(picture, radius: float, edge: float):
    """A picture with round corners and the other games' gold edge."""
    out = QtGui.QPixmap(picture.size())
    out.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    path = QtGui.QPainterPath()
    path.addRoundedRect(QtCore.QRectF(out.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2), radius, radius)
    p.fillPath(path, QtGui.QBrush(picture))
    p.setPen(QtGui.QPen(QtGui.QColor(colours()["line"]), edge))
    p.drawPath(path)
    p.end()
    return out
