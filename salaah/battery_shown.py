"""What the mat shows, says and does about its battery. The reading of it is battery.py.

The level is in the strip at the top of every page, beside the red key. Three boxes, all silent:

    20%   once, and Saver comes on (saver.py) until the charger is in. It waits until nothing is open: not
          over a prayer, the call, a recitation or a game.
    10%   once. It closes a game, and still waits for a prayer or the call.
     5%   a minute's notice, counted down, and then the mat turns itself off. A prayer or the call is
          let finish, unless the battery cannot last it (2%). Plugging in the charger stops it at once:
          in that minute the board is asked every second, and once more before anything that cannot
          be taken back.

Asleep there is nobody to tell, so at 5% it simply turns off. An update being installed is never cut
short. Closing the last box does not stop the mat turning off: nothing but the charger can.
"""
from __future__ import annotations

import sys
import time

from . import battery, battery_page, charger, theme
from .charging_light import ChargingLight
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal

BRICK = "#B4443A"


class Mark(QtWidgets.QWidget):
    """The battery on one strip: standing up, the figures inside it, and a bolt beside it on the mains.

    Harry, 30 December 2026: "a vertical battery icon rather than the current horizontal", with "a lightning
    bolt next to battery icon" when the charger is in. Placed by hand and not in the strip's row, so that
    the place and the times stay exactly where they are.

    Green: the charger is in and keeping up. The strip's own ink: on the battery, or, with a bolt, the
    charger is in and the mat is using more than it gives. Red: 20% or less and going down.
    """


    # In the strip's own units. The strip and the red key beside it are 118 tall.
    WIDE, TALL, CAP, BOLT, GAP = 60, 92, 8, 30, 6
    #: Between it and the key beside it. 16 until 3.60: Harry, "give some space between battery icon and the
    #: red button to its right".
    CLEAR = 36

    def __init__(self, banner, label, keeper):
        super().__init__(banner)
        self.setObjectName("batteryMark")
        self.banner, self.label, self.keeper = banner, label, keeper
        self.beside = True          # whether there is room for the bolt beside it
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(keeper.win.t("battery.title"))
        self.hide()
        for w in (banner, label):
            w.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move, QtCore.QEvent.Type.Show):
            QtCore.QTimer.singleShot(0, self.place)
        return False

    @property
    def bolted(self) -> bool:
        """The bolt is for the charger being in, whether or not it is keeping up."""
        return self.keeper.now is not None and self.keeper.now.plugged and not self.keeper.lost

    def place(self) -> None:
        """Between the times and the keys at the end of the strip, whichever end that is. The bolt's
        place is kept when there is no bolt, so that nothing moves when the charger goes in. Where a long
        town leaves no room for it, the bolt goes inside, where the % would be."""
        if (self.keeper.now is None and not self.keeper.lost) or not self.label.width():
            return self.hide()
        px, words = self.keeper.win.px, self.label.geometry()
        row = self.banner.layout()
        rest = [row.itemAt(i).widget() for i in range(row.count()) if row.itemAt(i).widget() is not None]
        rest = [w for w in rest[rest.index(self.label) + 1:] if not w.isHidden()] if self.label in rest else []
        if not rest:
            return self.hide()
        mirrored = rest[0].x() < words.x()
        edge = max(w.geometry().right() for w in rest) + 1 if mirrored else min(w.x() for w in rest)
        room = (words.left() - edge if mirrored else edge - words.right() - 1) - px(self.CLEAR)
        wide = px(self.WIDE) + px(self.GAP) + px(self.BOLT)
        self.beside = room >= wide
        if not self.beside:
            wide = px(self.WIDE)
        self.setGeometry(edge + px(self.CLEAR) if mirrored else edge - px(self.CLEAR) - wide, 0, wide, words.center().y() * 2 + 1)
        self.show()
        self.update()

    def paintEvent(self, _event) -> None:
        r, lost = self.keeper.now, self.keeper.lost
        if r is None and not lost:
            return
        px, band = self.keeper.win.px, theme.palette()
        if lost:                    # an old level would be worse than none
            r = battery.Reading(0, False, 0, 0, (0,) * 4)
        low = r.draining and r.percent <= battery.LOW
        colour = QtGui.QColor(band.green if not r.draining else (band.highlight if band.dark else BRICK) if low else band.ink)
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        R = QtCore.QRectF
        # The battery stands next to the key, and the bolt on the side the times are.
        mirrored = self.label.x() > self.x()
        pen = px(4)
        top = (self.height() - px(self.TALL)) / 2
        body = R((0 if mirrored else self.width() - px(self.WIDE)) + pen / 2, top + px(self.CAP) + pen / 2,
                 px(self.WIDE) - pen, px(self.TALL) - px(self.CAP) - pen)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(colour)
        q.drawRoundedRect(R(body.center().x() - px(13), top, px(26), px(self.CAP) + 1), px(3), px(3))
        # How full: pale, so the figures can be read over it at any level.
        inside = body.adjusted(px(4), px(4), -px(4), -px(4))
        full = 0 if lost else inside.height() * max(r.percent, 4) / 100
        pale = QtGui.QColor(colour)
        pale.setAlphaF(.34)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(inside, px(5), px(5))
        q.save()
        q.setClipPath(shape)
        q.fillRect(R(inside.x(), inside.bottom() - full, inside.width(), full), pale)
        q.restore()
        q.setPen(QtGui.QPen(colour, pen))
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawRoundedRect(body, px(9), px(9))
        self.write(q, inside, None if lost else r.percent, colour if low else QtGui.QColor(band.ink))
        if self.bolted:
            wide = px(self.BOLT) if self.beside else px(16)
            c = QtCore.QPointF(self.width() - wide / 2 if mirrored else wide / 2, body.center().y()) if self.beside else \
                QtCore.QPointF(body.center().x(), inside.y() + inside.height() * .78)
            q.setPen(QtGui.QPen(colour, px(2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            q.setBrush(colour)
            q.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(c.x() + dx * wide, c.y() + dy * wide) for dx, dy in
                                           ((.16, -.86), (-.42, .12), (-.03, .12), (-.16, .86), (.42, -.12), (.03, -.12))]))
        q.end()

    def write(self, q, inside, percent: int | None, colour) -> None:
        """The figures, as large as they go, with a small % under them, unless the bolt is there."""
        px = self.keeper.win.px
        font = QtGui.QFont(self.label.font())
        font.setBold(True)
        size, words = px(38), "?" if percent is None else str(percent)
        while size > 9:
            font.setPixelSize(size)
            if QtGui.QFontMetricsF(font).horizontalAdvance(words) <= inside.width() - px(2):
                break
            size -= 1
        q.setPen(colour)
        q.setFont(font)
        middle = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        q.drawText(QtCore.QRectF(inside.x(), inside.y() + px(2), inside.width(), inside.height() * (1 if percent is None else .62)), middle, words)
        if percent is None or (self.bolted and not self.beside):
            return
        font.setPixelSize(max(9, px(22)))
        q.setFont(font)
        q.drawText(QtCore.QRectF(inside.x(), inside.y() + inside.height() * .60, inside.width(), inside.height() * .36), middle, "%")

    def mousePressEvent(self, event) -> None:
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()
        if self.rect().contains(event.position().toPoint()):
            self.keeper.tell()


class Keeper(QtCore.QObject):
    """The one place that knows what the battery is doing. It does nothing until it is told."""
    heard = Signal(object)          # from the thread that asks the board
    NOTICE = 60                     # seconds between the last box and the mat turning off

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.lost = False           # it has a battery, and there is no reading it
        self.now = None             # the last battery.Reading, or None on a mat without a battery
        self.board = self.watch = None
        self.judged = None          # when a reading last counted towards turning off
        self.judge = battery.Judge()
        self.level = battery.FINE
        self.told = battery.FINE    # the furthest box this run down the battery has shown
        self.box = None
        self.left = 0
        self.refused = False        # the Pi would not halt; it is not asked again until it is charged
        self.marks: list[Mark] = []
        self.tick = QtCore.QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self.count)
        self.heard.connect(self.hear)
        self.light = ChargingLight(window)      # the light on the front, while the mat sleeps on its charger
        self.charger = charger.Warning(self)    # the wrong charger (3.64)

    def start(self, board) -> None:
        self.board = board
        self.watch = battery.Watch(board, self.heard.emit)
        self.watch.start()

    def stop(self) -> None:
        self.tick.stop()
        self.light.stop()
        if self.watch is not None:
            self.watch.stop()

    # ---- the strip ----

    def mark(self, banner, label) -> None:
        from .ui import sip_deleted
        self.marks = [m for m in self.marks if not sip_deleted(m)] + [Mark(banner, label, self)]
        self.marks[-1].place()

    def redraw(self) -> None:
        from .ui import sip_deleted
        self.marks = [m for m in self.marks if not sip_deleted(m)]
        for m in self.marks:
            m.place()
        self.win.redraw_the_battery_page()

    # ---- the boxes ----

    def too_low_to_update(self) -> bool:
        return self.now is not None and self.now.draining and self.now.percent < battery.ENOUGH_TO_UPDATE

    def words(self) -> str:
        """How it is, for a finger on the battery."""
        r, t = self.now, self.win.t
        if not r.draining:
            return t("battery.charging", percent=r.percent)
        if not r.minutes:
            return t("battery.left", percent=r.percent)
        return t("battery.time", percent=r.percent, hours=r.minutes // 60, minutes=r.minutes % 60)

    def tell(self) -> None:
        """A finger on the battery: the Battery page (3.60), or the small box where leaving would cost
        something -- a prayer, a game, or a story being told."""
        win = self.win
        if self.lost:
            return win.open_battery() if battery_page.SHOWN else None
        if self.now is None or win.asleep or win.updating or win.notice is not None:
            return
        busy = win.playing or any(walk.is_open for walk in win.walks.values()) or win.telling_a_story()
        if battery_page.SHOWN and not busy:
            return win.open_battery()
        win.stir()
        self.show_box(self.words())

    def show_box(self, message: str) -> None:
        win = self.win
        win.say(message, title="battery.title", times=1.5, modal=False)
        self.box = win.notice
        self.box.finish(message, win.t("update.close"))
        win.let_a_press_elsewhere_close(self.box)

    def showing(self) -> bool:
        from .ui import sip_deleted
        return (self.box is not None and not sip_deleted(self.box) and self.box is self.win.notice)

    def put_away(self) -> None:
        self.tick.stop()
        self.left = 0
        if self.showing():
            self.box.reject()
        self.box = None

    def hear(self, reading) -> None:
        """A reading; or None, when the board has stopped answering."""
        if reading is None:
            self.lost = self.now is not None or self.win.settings.battery_board
            self.win.saver.look_again()
            self.light.look()
            self.charger.hear(None)
            return self.redraw()
        self.lost = False
        if not self.win.settings.battery_board:
            self.win.settings.battery_board = True
            self.win.persist()
        self.now = reading
        self.win.saver.look_again()
        self.light.look()
        self.redraw()
        self.charger.hear(reading)
        # THE BOARD IS READ EVERY FEW SECONDS so that the bolt keeps up with the charger, but a short dip must
        # not count as empty any sooner for that: only a reading every COUNTED seconds goes to the judge.
        now = time.monotonic()
        if (reading.draining and self.watch is not None and self.judged is not None
                and now - self.judged < battery.COUNTED - 1.5):
            return
        self.judged = now
        self.level = self.judge.hear(reading)
        if not reading.draining:
            if self.told != battery.FINE or self.tick.isActive():
                self.put_away()
            self.told, self.refused = battery.FINE, False
            self.win.saver.end("battery")
            return
        if self.level >= battery.IS_EMPTY:
            return self.turn_off_soon()
        if self.level > self.told and self.may_say(self.level):
            first, self.told = self.told == battery.FINE, self.level
            if self.showing():
                self.put_away()
            # SAVER COMES ON WITH THE FIRST BOX, once: the screen never dims under a prayer, and somebody who
            # has put it back to Normal is not argued with at 10%.
            if first:
                self.win.saver.begin("battery")
            self.show_box(self.win.t("battery.low_saver" if self.level == battery.IS_LOW else "battery.very_low",
                                     percent=reading.percent))

    def may_say(self, level: int) -> bool:
        win = self.win
        if win.asleep or win.updating or win.playing or win.calling:
            return False
        self.charger.put_away()          # the battery running out matters more than which charger it is
        if win.notice is not None and not self.showing():
            return False                 # one question at a time; the next reading asks again
        if level >= battery.IS_VERY_LOW:
            return True
        # NOTHING OPEN, which is every game and page and not only the 3D walks.
        return win.at_rest() and not win.something_is_sounding()

    def turn_off_soon(self) -> None:
        win = self.win
        if self.refused or self.tick.isActive() or win.updating:
            return
        if (win.playing or win.calling) and self.level < battery.AT_THE_FLOOR:
            return
        if win.asleep:
            return self.turn_off()
        if win.notice is not None:
            win.notice.reject()
        self.told, self.left = battery.IS_EMPTY, self.NOTICE
        self.show_box(win.t("battery.off", seconds=self.left))
        self.tick.start()

    def count(self) -> None:
        """Every second of the last minute. The box can be closed; the clock goes on, and the box comes
        back for the last ten seconds so that nobody is surprised."""
        self.left -= 1
        if self.win.updating:
            return self.put_away()
        if self.charger_has_come():
            return
        if self.left <= 0:
            self.put_away()
            return self.turn_off()
        said = self.win.t("battery.off", seconds=self.left)
        if self.showing():
            self.box.text.setText(said)
        elif self.left <= 10 and self.win.notice is None and not self.win.asleep:
            self.show_box(said)

    def charger_has_come(self) -> bool:
        """Asks the board now, rather than waiting for the next reading. True, with everything put
        away, if the battery is no longer going down. A board that does not answer changes nothing."""
        reading = self.board.look() if self.board is not None else None
        if reading is None or reading.draining:
            return False
        self.hear(reading)
        return True

    def turn_off(self) -> None:
        if self.charger_has_come():
            return
        r = self.now
        print(f"battery: {r.percent}%, cells {'/'.join(map(str, r.cells))} mV; turning the mat off", file=sys.stderr)
        self.refused = True              # asked once; charging is what clears it
        # Asked again after the Pi has agreed, which can take some seconds. With the charger in, the
        # board is left alone: the Pi still halts, and the button starts it.
        if self.win.shut_the_mat_down() and self.board is not None and not self.charger_has_come():
            self.board.cut_the_power_soon()
