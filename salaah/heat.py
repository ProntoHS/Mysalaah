"""What the mat says and does when it is too hot. The fan is power.Fan, and comes on long before any of this.

    80 for a minute     once: a box, and Saver comes on until it has cooled to 70.
    85 for a minute     a minute's notice, counted down, and then the mat turns itself off. Cooling stops it.
                        A prayer or the call is let finish, unless it reaches 90.

Asleep there is nobody to tell, so it simply turns off. An update being installed is never cut short.

THESE ARE THE PI'S OWN DEGREES AND NOT THE BATTERY'S. The Pi slows itself down from 80 and harder at 85, so it is
in no danger: what this is for is the case round it, and the cells in the case, which mind heat far sooner than a
Pi does. The battery board has no thermometer. Until there is one beside the cells, this is the nearest there is.
"""
from __future__ import annotations

import sys

from .qt import QtCore

WARM, HOT, FLOOR, COOL = 80., 85., 90., 70.
#: Once counting, a reading this much lower still counts: a Pi that is slowing itself down hovers at the line.
HOVER = 2.
#: Readings in a row, fifteen seconds apart: a minute.
SURE = 5


class Heat(QtCore.QObject):
    NOTICE = 60

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.warm = self.hot = self.left = 0
        self.told = self.refused = False
        self.box = None
        self.tick = QtCore.QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self.count)

    def stop(self) -> None:
        self.tick.stop()

    def hear(self, degrees: float | None) -> None:
        """Every fifteen seconds, awake or asleep. A thermometer that cannot be read changes nothing here; the
        fan is already running for it."""
        if degrees is None:
            return
        self.warm = self.warm + 1 if degrees >= WARM - (HOVER if self.warm else 0) else 0
        self.hot = self.hot + 1 if degrees >= HOT - (HOVER if self.hot else 0) else 0
        if degrees <= COOL:
            if self.told:
                self.put_away()
            self.told = self.refused = False
            return self.win.saver.end("heat")
        if self.hot >= SURE:
            return self.turn_off_soon(degrees)
        if self.warm >= SURE and not self.told and self.may_say():
            self.told = True
            self.win.saver.begin("heat")
            self.show_box(self.win.t("heat.warm"))

    def may_say(self) -> bool:
        win = self.win
        return not (win.asleep or win.updating or win.playing or win.calling or win.notice is not None)

    def showing(self) -> bool:
        from .ui import sip_deleted
        return self.box is not None and not sip_deleted(self.box) and self.box is self.win.notice

    def show_box(self, message: str) -> None:
        win = self.win
        win.stir()
        win.say(message, title="heat.title", times=1.5, modal=False)
        self.box = win.notice
        self.box.finish(message, win.t("update.close"))
        win.let_a_press_elsewhere_close(self.box)

    def put_away(self) -> None:
        self.tick.stop()
        self.left = 0
        if self.showing():
            self.box.reject()
        self.box = None

    def turn_off_soon(self, degrees: float) -> None:
        win = self.win
        if self.refused or self.tick.isActive() or win.updating or win.battery.tick.isActive():
            return
        if (win.playing or win.calling) and degrees < FLOOR:
            return
        if win.asleep:
            return self.turn_off()
        if win.notice is not None:
            win.notice.reject()
        self.told, self.left = True, self.NOTICE
        self.show_box(win.t("heat.off", seconds=self.left))
        self.tick.start()

    def count(self) -> None:
        """Every second of the last minute. Closing the box does not stop it, and it comes back for the last ten
        seconds; only cooling does."""
        self.left -= 1
        degrees = self.win.fan.degrees()
        if self.win.updating or (degrees is not None and degrees < WARM - HOVER):
            self.hot = 0
            return self.put_away()
        if self.left <= 0:
            self.put_away()
            return self.turn_off()
        said = self.win.t("heat.off", seconds=self.left)
        if self.showing():
            self.box.text.setText(said)
        elif self.left <= 10 and self.win.notice is None and not self.win.asleep:
            self.show_box(said)

    def turn_off(self) -> None:
        print(f"heat: {self.win.fan.degrees()}C for a minute; turning the mat off", file=sys.stderr)
        self.refused = True              # asked once; cooling is what clears it
        keeper = self.win.battery
        # On the battery the board takes the power away as well, as it does when the battery is empty.
        if self.win.shut_the_mat_down() and keeper.board is not None and keeper.now is not None and keeper.now.draining:
            keeper.board.cut_the_power_soon()
