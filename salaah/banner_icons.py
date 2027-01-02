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
