"""The wrong charger (3.64). Harry: "if the right charger is not put in, this causes a voltage drop. can we have a pop up
saying something like incorrect charger input detected. connect correct charger, and then dismiss, popup will ALWAYS
appear until correct / adequate voltage."

The board says what the charger is giving. His right one reads 15.2 V and the wrong one 4.6 V; see
battery.WEAK_CHARGER for where the line is drawn.

A BOX OF ITS OWN, NOT THE MAT'S `notice`. The call to prayer, going to sleep and the ring's questions all wait while
`notice` is up, so a box that comes back for as long as a charger is wrong would hold up all of them. This one gets
out of their way instead, and never shows during a prayer, a call, an update, sleep, or over another question.
"""
from __future__ import annotations

import time

#: Readings of a weak charger in a row before it is believed: a USB charger starts at 5 V and agrees more after.
SURE = 3
#: Seconds after "Dismiss" before it is said again.
AGAIN = 60


class Warning:
    def __init__(self, keeper):
        self.keeper = keeper
        self.win = keeper.win
        self.seen = 0
        self.dismissed_at = None
        self.box = None

    def hear(self, reading) -> None:
        if reading is None or not reading.plugged or reading.charger[0] >= _weak():
            self.seen, self.dismissed_at = 0, None          # put right, pulled out, or no board to ask
            return self.put_away()
        if not reading.weak_charger:
            return                                          # the charger's bytes did not come: nothing is known
        self.seen += 1
        if self.busy():
            return self.put_away()
        if self.seen < SURE or self.box is not None:
            return
        if self.dismissed_at is not None and time.monotonic() - self.dismissed_at < AGAIN:
            return
        self.show()

    def busy(self) -> bool:
        win = self.win
        return bool(win.asleep or win.updating or win.playing or win.calling or win.notice is not None
                    or self.keeper.tick.isActive() or any(walk.is_open for walk in win.walks.values()))

    def show(self) -> None:
        from .render import joined
        from .ui import Notice
        win = self.win
        win.close_the_explorer()            # a box under a game is a box nobody sees
        box = Notice(win, lambda n: win.px(n * 1.5), joined(win.t("battery.charger_title")))
        box.setModal(False)
        box.setLayoutDirection(win.layoutDirection())
        box.finished.connect(lambda *_: self.closed(box))
        box.finish(joined(win.t("battery.charger_wrong")), win.t("battery.charger_dismiss"))
        self.box = box
        box.show()
        box.raise_()

    def closed(self, box) -> None:
        """Somebody pressed Dismiss (or Escape)."""
        if box is self.box:
            self.box, self.dismissed_at = None, time.monotonic()
            box.deleteLater()

    def put_away(self) -> None:
        """Out of the way without being dismissed, so that it comes straight back when there is room."""
        box, self.box = self.box, None
        if box is not None:
            box.hide()
            box.deleteLater()


def _weak() -> int:
    from .battery import WEAK_CHARGER
    return WEAK_CHARGER
