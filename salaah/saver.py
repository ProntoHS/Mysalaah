"""Normal and Saver: what the mat does to make the battery last.

Harry, 31 December 2026: "could we implement some sort of power saving mode ... at 20%", and "power mode ...
settings get adjusted automatically ... buttons in battery page". Two and not three: a middle one would have
to be explained. Measured on his mat: 12.3 W with the screens bright and 11.3 W with them dim.

    DIMMER      no brighter than BRIGHT, on whatever the screens answer to.
    SOONER      asleep after MINUTES on the home page. A page that is open keeps its own time: somebody may
                be reading it, and a prayer keeps its three minutes whatever this says.
    STILL       the home page, the moving skies and the Knowledge pictures stop on one frame. The films that
                teach a movement, the wu'du and the prayer, go on.

THE SOUND IS LEFT ALONE. It costs almost nothing, and a quieter azaan is a missed prayer.

IT IS ON when somebody chose it on the Battery page; when the battery reached 20%, until the charger is in; or
when the mat was too warm, until it has cooled (heat.py). None of what it does is written into the settings, so
there is nothing to put back. A brightness or a sleeping time set by hand while it is on is obeyed at once.
"""
from __future__ import annotations

BRIGHT, MINUTES = 40, 1

#: Whether decoration keeps still. One answer for the whole application, as the theme is, because the pictures
#: that ask are built all over it and some of them long after this was decided.
still = False


class Saver:
    def __init__(self, window):
        self.win = window
        self.because: set[str] = set()      # "battery", "heat": it came on by itself
        self.aside: set[str] = set()        # "brightness", "sleep": set by hand since, and so left to the hand
        self.was = False

    @property
    def on(self) -> bool:
        """What was chosen counts only while the battery can be read: without it there is no way to the page
        that would turn it off again."""
        keeper = self.win.battery
        return bool(self.because) or (self.win.settings.saver and keeper.now is not None and not keeper.lost)

    def choose(self, saver: bool) -> None:
        """A finger on the Battery page. Normal means normal: it does not come back until the next low battery."""
        self.win.settings.saver = saver
        if not saver:
            self.because.clear()
        self.win.persist()
        self.look_again()

    def begin(self, why: str) -> None:
        self.because.add(why)
        self.look_again()

    def end(self, why: str) -> None:
        self.because.discard(why)
        self.look_again()

    def look_again(self) -> None:
        if self.on != self.was:
            self.was = self.on
            self.aside.clear()
            self.win.saver_has_changed()

    def brightness(self) -> int:
        chosen = self.win.settings.brightness
        return min(chosen, BRIGHT) if self.on and "brightness" not in self.aside else chosen

    def minutes(self) -> int:
        """Before the mat sleeps; 0 for never."""
        chosen = getattr(self.win.settings, "sleep_after", 0)
        if not self.on or "sleep" in self.aside:
            return chosen
        return MINUTES if self.win.at_rest() else chosen or 3


def keep_still(yes: bool) -> None:
    global still
    still = yes
