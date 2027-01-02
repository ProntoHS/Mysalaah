"""The three small signs beside the battery on the top strip (3.64): Wi-Fi, Bluetooth and the MySalaah ring.

Lit when connected, faint when not, and amber for a Wi-Fi network that reaches nothing. Wi-Fi and Bluetooth are
pressed to open their own pages; the ring has no page, because the mat is bound to one ring and offers no choice.
Drawn rather than lettered, so there is nothing to translate and nothing to mirror.
"""
from __future__ import annotations

from .qt import QtCore, QtGui, QtWidgets, Qt

ON, OFF, HALF = "on", "off", "half"
AMBER = "#C08A2E"
FAINT = .28


class Icon(QtWidgets.QAbstractButton):
    def __init__(self, kind: str, wide: int, tall: int, px, colours):
        """[colours]: () -> the theme's palette, asked at every painting so that a change of theme needs nothing."""
        super().__init__()
        self.kind, self.state, self.px, self.colours = kind, OFF, px, colours
        self.setFixedSize(wide, tall)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.update()

    def ink(self) -> QtGui.QColor:
        band = self.colours()
        colour = QtGui.QColor(band.green if self.state == ON else AMBER if self.state == HALF else band.ink)
        if self.state == OFF:
            colour.setAlphaF(FAINT)
        return colour

    def paintEvent(self, _event) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = self.ink()
        pen = QtGui.QPen(colour, self.px(5), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                         Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Drawn round the middle in the screen's own units, as tall as the battery beside it.
        p.translate(self.width() / 2, self.height() / 2)
        k = self.px(140) / 100 * min(1.0, self.height() / max(1, self.px(92)))
        p.scale(k, k)
        pen.setWidthF(5)
        p.setPen(pen)
        getattr(self, "draw_" + self.kind)(p, colour)

    def draw_wifi(self, p, colour) -> None:
        foot = QtCore.QPointF(0, 17)
        for r in (13, 25, 37):
            p.drawArc(QtCore.QRectF(foot.x() - r, foot.y() - r, 2 * r, 2 * r), 45 * 16, 90 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawEllipse(foot, 4.5, 4.5)

    def draw_bluetooth(self, p, _colour) -> None:
        points = [(-14, -13), (14, 13), (0, 26), (0, -26), (14, -13), (-14, 13)]
        p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points]))

    def draw_ring(self, p, colour) -> None:
        """A band with its stone on top."""
        pen = p.pen()
        pen.setWidthF(7)
        p.setPen(pen)
        p.drawEllipse(QtCore.QPointF(0, 6), 18, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in ((-10, -19), (0, -29), (10, -19), (0, -10))]))


#: Which of a digital figure's seven bars are lit: a is the top, then round clockwise to f, and g is the middle.
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
            "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


class DigitalClock(QtWidgets.QWidget):
    """The time in the figures of a digital clock (3.66, Harry), beside the ring. The bars are drawn here, so there
    is no lettering to ship, and a clock reads left to right on a mirrored strip too."""

    def __init__(self, tall: int, colour):
        """[tall]: the height of a figure. [colour]: () -> the strip's ink, asked at every painting."""
        super().__init__()
        self.colour, self.said = colour, ""
        self.figure = (max(4, round(tall * .54)), tall)
        self.bar = max(2, round(tall * .13))
        self.gap = max(2, round(tall * .15))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedSize(self.wide("00:00"), tall)

    def text(self) -> str:
        return self.said

    def set_time(self, said: str) -> None:
        self.setAccessibleName(said)
        if said != self.said:
            self.said = said
        self.update()               # the theme may have changed with the minute the same

    def wide(self, said: str) -> int:
        return sum(self.bar if c == ":" else self.figure[0] for c in said) + self.gap * (len(said) - 1)

    def sizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(self.wide("00:00"), self.figure[1])

    def paintEvent(self, _event) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(self.colour()))
        wide, tall = self.figure
        bar, half = self.bar, self.bar / 2
        x = 0.
        for c in self.said:
            if c == ":":
                for y in (tall * .32, tall * .68):
                    p.drawRect(QtCore.QRectF(x, y - half, bar, bar))
                x += bar + self.gap
                continue
            for name in SEGMENTS.get(c, ""):
                if name in "agd":
                    y = {"a": half, "g": tall / 2, "d": tall - half}[name]
                    self.bar_between(p, QtCore.QPointF(x + half, y), QtCore.QPointF(x + wide - half, y))
                else:
                    across = x + (wide - half if name in "bc" else half)
                    top, foot = (half, tall / 2) if name in "bf" else (tall / 2, tall - half)
                    self.bar_between(p, QtCore.QPointF(across, top), QtCore.QPointF(across, foot))
            x += wide + self.gap

    def bar_between(self, p, a: QtCore.QPointF, b: QtCore.QPointF) -> None:
        """One bar, pointed at both ends, with a hair of daylight between it and its neighbours."""
        half, clear = self.bar / 2, max(1., self.bar * .12)
        level = abs(a.y() - b.y()) < .1
        along = QtCore.QPointF(1, 0) if level else QtCore.QPointF(0, 1)
        side = QtCore.QPointF(0, 1) if level else QtCore.QPointF(1, 0)
        a, b = a + along * clear, b - along * clear
        p.drawPolygon(QtGui.QPolygonF([a, a + along * half + side * half, b - along * half + side * half,
                                       b, b - along * half - side * half, a + along * half - side * half]))
