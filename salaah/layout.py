"""Waiting for the screens to be there, and noticing if they were not.

WHY THIS EXISTS. Harry, 10 December 2026: "when I update or reboot the app from the app itself,
it sometimes outputs both onto the same display, the side menu is displayed on the main menu. This
happens 50% of the time, it's random." His own log, from the mat, said what the app had seen at
the starts that went wrong:

    posture screen: none                                   (the 7in was not there yet)
    posture screen: HDMI-A-2 1920x1080 at 1920,0 (named)    (there, but not yet turned upright)
    forgetting the remembered posture screen 'HDMI-A-2'    (the same, one start later)

and `wlr-randr` a moment afterwards showed the layout he had set in Screen Configuration, in
full, both outputs enabled. So the layout was never wrong. The app had looked at the screens
once, at the instant it was started, while the desktop was still putting them back after the
last copy of the app went away -- and a posture screen that is not there is exactly what the app
is built to cope with: it puts the posture picture on the left of the main screen, which is the
fault as it appeared on the mat. It never looked again.

A cold boot is fine because the displays have been up for a long time before the app starts.
A restart is the app replacing itself, with the desktop not yet finished with the old one.

THE TWO HALVES
  * wait_for_the_screens: before choosing, wait until the screens the mat is known to have are
    all there and the layout has stood still for a couple of seconds.
  * should_start_again: after choosing, for a short while, if the layout changes underneath the
    choice, say so, so the app can start over and choose again -- with a cap, so a layout that
    never stops changing cannot make a loop.

Nothing in here touches Qt: the app hands in what the screens look like, and the clock.
"""
from __future__ import annotations

import os

#: How long the layout must stand unchanged before it is believed. The 7in being turned upright
#: arrives a moment after the output itself does; this has to outlast that gap.
SETTLED_FOR = 2.0

#: How long to wait for a screen that is known to be part of the mat before giving up and
#: starting with what there is. A mat with a cable out must still come up.
GIVE_UP_AFTER = 20.0

#: How often to look, in seconds.
LOOK_EVERY = 0.1

#: How long after starting a change in the layout is taken to mean "I started too early", and
#: not "a screen was unplugged" or "the mat woke from sleep", which also change it.
WATCH_FOR = 30.0

#: How many times the app may start over on account of the layout, in a row. The count is kept
#: in the environment, which an exec keeps; it is cleared once a start has stood for WATCH_FOR.
MOST_RESTARTS = 3
ENVIRONMENT_KEY = "SALAAH_LAYOUT_RESTARTS"


def snapshot(screens) -> tuple:
    """What the screens look like, in a form two looks can be compared by.

    EVERY TOUCH OF A SCREEN CAN RAISE: a display that has gone leaves a wrapper Qt has already
    deleted (see main.fill_screen). A screen that raises is a screen that is not there.
    """
    seen = []
    for screen in screens:
        try:
            g = screen.geometry()
            seen.append((screen.name(), g.x(), g.y(), g.width(), g.height()))
        except RuntimeError:
            continue
    return tuple(sorted(seen))


def names_in(look: tuple) -> set:
    return {entry[0].lower() for entry in look}


def expected_outputs(main_name: str, side_name: str, remembered_main: str,
                     remembered_side: str, side_screen: str = "auto") -> set:
    """The outputs this mat is known to have, by lower-case name.

    The ones asked for on the command line, else the ones remembered from the last start. The
    7in is only expected when the app is going to use a second screen ("auto"). A mat that has
    never been told its outputs expects nothing, so it never waits: nothing is held up on a
    mat that has just the one screen.
    """
    names = [main_name or remembered_main]
    if side_screen == "auto":
        names.append(side_name or remembered_side)
    return {name.strip().lower() for name in names if name and name.strip()}


def wait_for_the_screens(look, expected: set, *, sleep, now,
                         settled_for: float = SETTLED_FOR,
                         give_up_after: float = GIVE_UP_AFTER,
                         every: float = LOOK_EVERY, say=print) -> bool:
    """Wait until every expected screen is there and the layout has stood still.

    [look] is called for the current snapshot; [sleep] is called between looks and is where the
    caller lets Qt hear about the desktop's changes. Returns True when the layout settled,
    False when it gave up -- in which case the app carries on with whatever it can see.
    Nothing expected means nothing to wait for: True at once.
    """
    if not expected:
        return True
    began = now()
    last = None
    stood_since = began
    said_why = ""
    while True:
        current = look()
        missing = sorted(expected - names_in(current))
        if current != last:
            last = current
            stood_since = now()
        elif not missing and now() - stood_since >= settled_for:
            if said_why:
                say(f"screens: all there and settled after {now() - began:.1f}s")
            return True
        why = (f"waiting for {', '.join(missing)}" if missing
               else "waiting for the layout to stand still")
        if why != said_why:
            said_why = why
            say(f"screens: {why}")
        if now() - began >= give_up_after:
            say(f"screens: gave up after {give_up_after:.0f}s "
                f"({', '.join(missing) if missing else 'still changing'}); "
                f"starting with what is there")
            return False
        sleep(every)


def should_start_again(taken: tuple, fresh: tuple, expected: set, *, restarts: int,
                       since_start: float, watch_for: float = WATCH_FOR,
                       most: int = MOST_RESTARTS) -> bool:
    """Has the layout changed under the choice that was made, early enough to mean the app
    started too soon?

    Only inside the first [watch_for] seconds, and never more than [most] starts in a row. With
    screens the mat is known to have, any change counts. With none known, only a screen
    ARRIVING does: a screen going is somebody pulling a cable, not the app being early.
    """
    if since_start > watch_for or restarts >= most:
        return False
    if taken == fresh:
        return False
    if not expected:
        return len(names_in(fresh)) > len(names_in(taken))
    return True


def restarts_so_far(environment=None) -> int:
    environment = os.environ if environment is None else environment
    try:
        return max(0, int(environment.get(ENVIRONMENT_KEY, "0")))
    except ValueError:
        return 0
