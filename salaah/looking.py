"""Which way the walking games turn when a finger slides (3.55).

Harry, 29 December 2026: his children found the looking around in the walks the other way round from the games they
are used to, and asked for a button. There are two ways, and each is right to somebody:

    the picture   the finger holds the picture and pulls it along: slide right, and you turn left. As it always was.
    the look      the finger points where to look: slide right, and you turn right; slide down, and you look down.

ONE CHOICE FOR ALL FIVE walks, so it is made once: Mosque, Umrah and Hajj Explorer, The Walk to the Mosque and Build upon
Five. The button is in the green bar of the 7" screen, beside the loudspeaker. explorer.py keeps it in the settings.
"""
from .qt import Qt, QtCore, QtGui, Signal

FROM_EDGE = 156             # the middle of the button, from the edge the loudspeaker is at, on a panel 600 wide
REACH = 44                  # how far either side of its middle a finger may land. The loudspeaker has the same


class Looking(QtCore.QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.swapped = False
        self.words = ("Your finger moves the picture.", "Your finger points where to look.")

    @property
    def way(self) -> int:
        return -1 if self.swapped else 1

    def swap(self) -> None:
        self.swapped = not self.swapped
        self.changed.emit()

    def say(self) -> str:
        return self.words[self.swapped]

    # ---- the button. x is given for a panel 600 wide, as those panels paint themselves ----
    @staticmethod
    def middle(rtl: bool) -> float:
        return FROM_EDGE if rtl else 600 - FROM_EDGE

    def under(self, x: float, y: float, rtl: bool) -> bool:
        return y < 100 and abs(x - self.middle(rtl)) <= REACH

    def draw(self, q, rtl: bool, y: float, ink, back) -> None:
        """Two curved arrows going round. Filled in when it has been swapped, so that it can be seen which it is."""
        q.save()
        q.translate(self.middle(rtl), y)
        ink, back = QtGui.QColor(ink), QtGui.QColor(back)
        q.setPen(QtGui.QPen(ink, 3))
        q.setBrush(ink if self.swapped else Qt.BrushStyle.NoBrush)
        q.drawRoundedRect(QtCore.QRectF(-40, -25, 80, 50), 25, 25)
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.setPen(QtGui.QPen(back if self.swapped else ink, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        ring = QtCore.QRectF(-15, -15, 30, 30)
        for turn in (0, 180):                       # the second arrow is the first turned half way round
            q.save()
            q.rotate(turn)
            q.drawArc(ring, 35*16, 120*16)          # over the top, its head at the left
            q.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in ((-16.2, -15.4), (-13.6, -6.3), (-5.2, -10.6))]))
            q.restore()
        q.restore()


#: The one that they all ask.
LOOK = Looking()
