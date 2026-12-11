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


# --------------------------------------------------------------------------------------------
# 2.78b: A WINDOW THAT STARTS ON THE RIGHT SCREEN AND ENDS ON THE WRONG ONE.
#
# Harry's journal from the mat, 11 December 2026, after the screens were being chosen correctly
# every time ("screens: all there and settled", main HDMI-A-1 1920x1200 at 1080,0, posture
# HDMI-A-2 1080x1920 at 0,0):
#
#     posture window on: HDMI-A-2 (wanted HDMI-A-2), 1080x1920        <- most starts
#     'Salaah (posture)': the desktop would not put it on HDMI-A-2, so it was covered by hand
#     posture window on: HDMI-A-1 (wanted HDMI-A-2), 1080x1195        <- about one start in three
#
# and "it outputs to the correct screen for a split second before messing up". So the choice
# was right and the window was asked for the right screen; the desktop (a Wayland compositor)
# put it somewhere else at the last moment. The app then did the worst available thing: it
# "covered it by hand" -- set a position -- and on Wayland a client cannot set a position, so
# that turned a full-screen window into an ordinary one on the wrong screen (1080x1195).
#
# WHAT THIS DOES INSTEAD: ask again. The screen a window is on is reported by the desktop a
# moment after the window is mapped, and a request made before the report arrives can be
# overtaken by it. So the request is made, the report is waited for, and if the window is not
# where it belongs it is taken out of full screen, pointed at its screen and put back --
# several times if need be. It cannot be proved from here that the race is this one (there
# is no Wayland compositor in the place this is built); what is proved is that a window which
# is somewhere else is asked again, and that the mat says what it saw each time.
# --------------------------------------------------------------------------------------------

#: How many times a window is put back before the app stops trying.
PUT_BACK_TIMES = 5

#: How long, after asking, to wait for the desktop to say where the window went.
LOOK_FOR = 1.0

#: How long the window must stay put for the answer to be believed.
STAYED_FOR = 0.4


def settle_on_screen(current, ask_again, *, sleep, now, attempts: int = PUT_BACK_TIMES,
                     look_for: float = LOOK_FOR, stayed_for: float = STAYED_FOR,
                     every: float = 0.05, say=print, name: str = "window") -> bool:
    """Get a window onto its screen and keep it there for a moment.

    [current] says whether the window is on its screen now. [ask_again] takes it out of full
    screen, points it at its screen and puts it back. Returns True when the window stayed on
    its screen for [stayed_for]; False after [attempts] goes without that.
    """
    for go in range(attempts):
        began = now()
        right_since = None
        while now() - began < look_for + stayed_for:
            if current():
                if right_since is None:
                    right_since = now()
                if now() - right_since >= stayed_for:
                    if go:
                        say(f"{name}: on its screen after {go + 1} tries")
                    return True
            else:
                right_since = None
            sleep(every)
        say(f"{name}: not on its screen (try {go + 1} of {attempts}); putting it back")
        ask_again()
    return False
