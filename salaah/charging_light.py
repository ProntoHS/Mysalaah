"""The light on the front while the mat sleeps with its charger in: a slow blink until the battery is full.

Harry, 1 January 2027, asked whether the light could show that the mat is charging. Once the Pi is shut down
nothing of ours is running, so that is for the board's own small light. This is for a mat that is asleep.

    steady              the mat is awake, or starting
    a slow blink        asleep, and charging
    dark                asleep, and full or on the battery; or switched off

It goes dark when the battery is full, so that a mat left on its charger does not blink in a bedroom all night.
"""
from __future__ import annotations

from .qt import QtCore

LIT, DARK = 1000, 3000      # milliseconds
GOING_IN, FULL_STAGE = (1, 2, 3), 5         # what the board calls them in register 0x02
AGAIN = 95                  # per cent: once full it is not charging again until it has fallen below this


class ChargingLight(QtCore.QObject):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.lit = self.was_full = self.over = self.gave_up = False
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.turn)

    def is_charging(self) -> bool:
        keeper = self.win.battery
        r = keeper.now
        if r is None or keeper.lost or r.draining:
            self.was_full = False
            return False
        if r.stage == FULL_STAGE or r.percent >= 100:
            self.was_full = True
        elif r.percent < AGAIN:
            self.was_full = False
        return not self.was_full and (r.stage in GOING_IN or (r.stage == 0 and r.current > 50))

    def look(self) -> None:
        """Asked after every reading, and whenever the mat sleeps or wakes."""
        if not self.win.asleep:
            self.timer.stop()               # whoever woke it has lit the light, and it stays lit
            self.lit = self.gave_up = False
            return
        # THROUGH SUDO IT STAYS DARK: every blink would be a line in the system's log, all night.
        wanted = not self.over and not self.gave_up and "sudo" not in self.win.led.prefix and self.is_charging()
        if wanted and not self.timer.isActive():
            self.turn()
        elif not wanted and self.timer.isActive():
            self.timer.stop()
            if self.lit:
                self.set(False)

    def turn(self) -> None:
        if self.set(not self.lit):
            self.timer.start(LIT if self.lit else DARK)
        else:
            self.gave_up = True             # until it is next woken. A light never costs the mat anything

    def set(self, on: bool) -> bool:
        try:
            done = bool(self.win.led.set(on))
        except Exception:                   # the promise show_whether_the_mat_is_awake makes
            done = False
        self.lit = on and done
        return done

    def stop(self) -> None:
        """The app is closing. Whoever closes it puts the light out."""
        self.over = True
        self.timer.stop()
