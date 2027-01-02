"""A grown-ups' PIN that somebody has forgotten.

Harry, 27 December 2026: a parent must not need a code, a card or a computer to get back in. So
"Forgotten PIN?" clears it ONE DAY LATER. A child can press that as well, and what stops it being a
way round the PIN is that it cannot be done quietly: the 7" says so all that day, the right PIN
stops it, online play goes off with the PIN, and the 7" says it was reset for three days after.

Only times and the settings are here; the box is challenge_ui.GrownUps and the strip is side.py's.
"""
from __future__ import annotations

import os
import time

from .family import wipe_the_records

DAY = 24 * 3600.0
TOLD_FOR = 3 * DAY          # how long the 7" goes on saying that it was reset
JUMP = 60.0                 # a clock that moves this much more than it should was put right
SYNCHRONISED = "/run/systemd/timesync/synchronized"     # made once the internet has given the time


def the_time_is_right() -> bool:
    return os.path.exists(SYNCHRONISED)


def ask(settings, now: float, right: bool = False) -> None:
    """Forgotten: clear it this time tomorrow. Asked again, the first time still stands."""
    if settings.parent_pin and not settings.pin_clears_at:
        settings.pin_clears_at, settings.pin_time_right = now + DAY, right


def stop(settings) -> bool:
    """The right PIN was given, or there is none any more. True if it was counting."""
    was, settings.pin_clears_at = bool(settings.pin_clears_at), 0.0
    return was


def forget(settings) -> None:
    """No PIN, and online play off with it, as on a new mat. The children's lamps and times go too: the next PIN may be a
    child's own, and it must not open what a parent was shown."""
    wipe_the_records(settings)
    settings.parent_pin, settings.online_play, settings.online_find = "", False, False
    settings.pin_clears_at = 0.0


class Clock:
    """Looks at the time every so often. THE MAT HAS NO CLOCK OF ITS OWN that runs while it is off,
    so it starts each time a little or a lot behind, and jumps when it is back on the internet.

    If the count was begun by a clock that was right (settings.pin_time_right), a jump is only the
    hours the mat was off, and they count. If it was begun by one that was not, a jump says nothing
    about how long it has been, and whatever is being counted is moved along with it."""

    def __init__(self, settings, wall=time.time, steady=time.monotonic, right=the_time_is_right):
        self.settings, self.wall, self.steady, self.right = settings, wall, steady, right
        self.last = wall(), steady()
        self.first = True

    def look(self) -> bool:
        """True if something changed and has to be saved and shown."""
        s, now, going = self.settings, self.wall(), self.steady()
        jumped = (now - self.last[0]) - (going - self.last[1])
        self.last = now, going
        first, self.first = self.first, False
        before = s.parent_pin, s.pin_clears_at, s.pin_reset_at, s.pin_time_right
        if abs(jumped) > JUMP and not s.pin_time_right:
            s.pin_clears_at = s.pin_clears_at and s.pin_clears_at + jumped
            s.pin_reset_at = s.pin_reset_at and s.pin_reset_at + jumped
        if s.pin_clears_at and not s.parent_pin:
            s.pin_clears_at = 0.0
        if not s.pin_time_right and (s.pin_clears_at or s.pin_reset_at) and self.right():
            if first and s.pin_clears_at:         # put right before the app was up: no telling how
                s.pin_clears_at = now + DAY       # long it has been, so a day from here
            s.pin_time_right = True
        if s.pin_clears_at > now + DAY:           # never more than a day, whatever the clock says
            s.pin_clears_at, s.pin_time_right = now + DAY, False
        if s.pin_reset_at > now:
            s.pin_reset_at = now
        if s.pin_clears_at and now >= s.pin_clears_at:
            forget(s)
            s.pin_reset_at, s.pin_time_right = now, self.right()
        if s.pin_reset_at and now - s.pin_reset_at >= TOLD_FOR:
            s.pin_reset_at = 0.0
        return before != (s.parent_pin, s.pin_clears_at, s.pin_reset_at, s.pin_time_right)

    def when(self) -> tuple[str, str] | None:
        """While it is counting: which words say when, and the time to put in them."""
        due = self.settings.pin_clears_at
        if not due:
            return None
        at, now = time.localtime(due), time.localtime(self.wall())
        today = (at.tm_year, at.tm_yday) == (now.tm_year, now.tm_yday)
        return ("challenge.pin_today" if today else "challenge.pin_tomorrow",
                time.strftime("%H:%M", at))
