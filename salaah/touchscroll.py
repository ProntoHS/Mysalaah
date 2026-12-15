"""Every page that scrolls is scrolled with a finger, and none of them has a scrollbar (2.98).

Harry, 15 December 2026: "lets get rid of the vertical scrollbar for the mat entirely and make
the entire touch scrollable." A scrollbar on a mat is a poor thing to aim at, and a finger on the
page itself is what every phone has taught everybody to do.

ONE FILTER FOR THE WHOLE APP rather than a change in each of the twenty-odd scroll areas, so a
scroll area added later is touch-scrolled and bar-less without anybody remembering to say so.
It watches the mouse events that Qt makes from a touch:

  * A press is passed on untouched, so a tile, a button or a name still sees its own touch.
  * A move that goes more than DRAG px up or down, further than it has gone sideways, is a drag.
    From then on the page follows the finger and the moves are not passed on. At that moment the
    widget that was pressed is told the finger has let go somewhere else, which is how a button
    or a tapped picture learns that it was not a tap (it is not a click and it does not open).
  * Letting go after a drag is not passed on either, and the page carries on a little way, slowing,
    at the speed the finger had.

Things that use a finger for themselves are left alone: sliders, scrollbars, text boxes.
"""
from __future__ import annotations

import time

from .qt import QtCore, QtGui, QtWidgets, Qt

#: How far a finger has to move, in pixels at 1080p, before a touch is a drag and not a tap.
DRAG = 14

#: The page carries on after the finger lifts, losing this share of its speed each 16 ms; it stops
#: when it is slower than STOP pixels a second.
FRICTION = 0.94
STOP = 25.0

#: The speed is that of the last part of the drag, this many seconds of it, so that a finger that
#: stopped and then lifted does not throw the page.
WINDOW = 0.08

#: What keeps its own touches.
KEEPS_ITS_TOUCH = (QtWidgets.QAbstractSlider, QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox,
                   QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)


def scroll_area_of(widget) -> QtWidgets.QAbstractScrollArea | None:
    """The nearest scroll area that [widget] is inside and that has somewhere to scroll to."""
    here = widget
    while here is not None:
        if isinstance(here, KEEPS_ITS_TOUCH):
            return None
        parent = here.parentWidget()
        if isinstance(parent, QtWidgets.QAbstractScrollArea) and here is parent.viewport():
            return parent if parent.verticalScrollBar().maximum() > 0 else None
        here = parent
    return None


class TouchScrolling(QtCore.QObject):
    """The app-wide filter. Made once, by the main window."""

    def __init__(self, parent=None, drag_px: int = DRAG):
        super().__init__(parent)
        self.drag_px = max(4, drag_px)
        self.area: QtWidgets.QAbstractScrollArea | None = None
        self.pressed = None             # the widget that got the press
        self.start = QtCore.QPointF()
        self.start_value = 0
        self.dragging = False
        self.samples: list[tuple[float, float]] = []
        self.speed = 0.0                # pixels a second, + is down the page
        self.carry = QtCore.QTimer(self)
        self.carry.setInterval(16)
        self.carry.timeout.connect(self.carry_on)
        self.carrying: QtWidgets.QAbstractScrollArea | None = None
        self.last_tick = 0.0

    # --- the scrollbar goes -------------------------------------------------------------

    @staticmethod
    def no_bar(area: QtWidgets.QAbstractScrollArea) -> None:
        if area.verticalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
            area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    # --- the events ---------------------------------------------------------------------

    def eventFilter(self, obj, ev):
        if self.blind:
            return False
        kind = ev.type()
        try:
            if kind == QtCore.QEvent.Type.Show and isinstance(obj, QtWidgets.QAbstractScrollArea):
                self.no_bar(obj)
                return False
            if kind not in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseMove,
                            QtCore.QEvent.Type.MouseButtonRelease):
                return False
            if not isinstance(obj, QtWidgets.QWidget):
                return False
            if kind == QtCore.QEvent.Type.MouseButtonPress:
                return self.press(obj, ev)
            if self.area is None:
                return False
            if kind == QtCore.QEvent.Type.MouseMove:
                return self.move(ev)
            return self.release(ev)
        except RuntimeError:            # a page was deleted under the finger
            self.forget()
            return False

    def press(self, obj, ev) -> bool:
        if self.area is not None:
            return False                # the same press, offered again to a parent widget
        self.stop_carrying()
        if ev.button() != Qt.MouseButton.LeftButton:
            return False
        area = scroll_area_of(obj)
        if area is None:
            return False
        self.area, self.pressed = area, obj
        self.start = ev.globalPosition()
        self.start_value = area.verticalScrollBar().value()
        self.samples = [(time.monotonic(), self.start.y())]
        return False

    def move(self, ev) -> bool:
        here = ev.globalPosition()
        dy, dx = here.y() - self.start.y(), here.x() - self.start.x()
        if not self.dragging:
            if abs(dy) < self.drag_px or abs(dy) <= abs(dx):
                return False
            self.dragging = True
            self.let_go_of_the_pressed(ev)
        bar = self.area.verticalScrollBar()
        bar.setValue(round(self.start_value - dy))
        self.samples.append((time.monotonic(), here.y()))
        cut = time.monotonic() - WINDOW
        self.samples = [s for s in self.samples if s[0] >= cut] or self.samples[-1:]
        return True

    def release(self, ev) -> bool:
        was = self.dragging
        area = self.area
        if was:
            now = time.monotonic()
            old = self.samples[0] if self.samples else (now, ev.globalPosition().y())
            span = max(now - old[0], 1e-3)
            self.speed = -(ev.globalPosition().y() - old[1]) / span if now - old[0] <= WINDOW * 1.5 else 0.0
        self.forget()
        if was and abs(self.speed) > STOP:
            self.carrying, self.last_tick = area, time.monotonic()
            self.carry.start()
        return was

    def let_go_of_the_pressed(self, ev) -> None:
        """Tell the widget that took the press that the finger has gone off elsewhere, so that
        it is not a click. Posted to the widget, not to the page."""
        target = self.pressed
        if target is None:
            return
        far = QtCore.QPointF(-10_000, -10_000)
        gone = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonRelease, far,
                                 far + QtCore.QPointF(target.mapToGlobal(QtCore.QPoint(0, 0))),
                                 Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                                 Qt.KeyboardModifier.NoModifier)
        self.pressed = None
        # Sent past this filter: it is ours.
        self.blind = True
        try:
            QtWidgets.QApplication.sendEvent(target, gone)
        finally:
            self.blind = False

    blind = False

    # --- carrying on after the finger ---------------------------------------------------

    def carry_on(self) -> None:
        area = self.carrying
        now = time.monotonic()
        elapsed, self.last_tick = now - self.last_tick, now
        try:
            bar = area.verticalScrollBar() if area is not None else None
            if bar is None or abs(self.speed) < STOP:
                return self.stop_carrying()
            before = bar.value()
            bar.setValue(round(before + self.speed * elapsed))
            self.speed *= FRICTION ** (elapsed / 0.016)
            if bar.value() == before:
                self.stop_carrying()
        except RuntimeError:
            self.stop_carrying()

    def stop_carrying(self) -> None:
        self.carry.stop()
        self.carrying = None
        self.speed = 0.0

    def forget(self) -> None:
        self.area = self.pressed = None
        self.dragging = False
        self.samples = []
