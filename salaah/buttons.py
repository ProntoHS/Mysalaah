"""Reads Bluetooth buttons (selfie ring, AB Shutter3) straight from Linux input devices.

Reading devices directly, like the original Pi app did, means presses reach the app even when the
desktop would normally take them (volume keys change the volume). Bluetooth devices are "grabbed"
so their presses only go to the prayer app.

TWO KINDS OF DEVICE SINCE 2.66, and which one a device is depends on what it reports rather
than on what it is called.

A device that sends an absolute Y position is played by GESTURES -- see Gesture, which has the
measurements. The D01 Pro ring is one: all three of its buttons send the same key event and
differ only in how Y moves, so the key rules below made every button a NEXT, which is the
fault 2.66 fixes.

Everything else keeps the KEY rules, unchanged and deliberately so: any press on a Bluetooth
input device means NEXT, except back-type keys (Volume Down, Previous, Page Up, Left). A press
held longer than HOLD seconds is ignored, because that is what a palm pressing on a ring in
sujood looks like; deliberate clicks are short. The selfie ring and the AB Shutter3 this file
was written for behave exactly as they always have, and so does the owner's XinYi remote.
"""
from __future__ import annotations

import select
import sys
import threading
import time
from typing import Callable

NEXT, BACK = "next", "back"
#: Added at 2.66 for the gesture ring's top and bottom buttons. NEXT and BACK are unchanged,
#: and the ring's middle button is a NEXT like any other -- the fault being fixed is that the
#: other two were ALSO NEXT.
LOUDER, QUIETER = "louder", "quieter"

EV_KEY = 0x01
EV_ABS = 0x03
BUS_BLUETOOTH = 0x05
BACK_CODES = {114, 165, 104, 105}  # KEY_VOLUMEDOWN, KEY_PREVIOUSSONG, KEY_PAGEUP, KEY_LEFT

ABS_Y = 0x01
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39
BTN_TOUCH = 330

#: The axes a ring's position can arrive on.
#:
#: ABS_Y IS WHAT THIS RING ACTUALLY SENDS, and the multi-touch axis is in the list only
#: because the device has already changed its presentation once between sessions -- two
#: interfaces at 18:42 on 2 December, one at 21:13 -- and a reader that insists on tonight's
#: shape breaks at the next reconnect.
#:
#: I spent four documents believing this was ABS_MT_POSITION_Y and it never was. The capture
#: script gathered Y from either axis and printed neither name, and I wrote down the
#: multi-touch one; the device reports BTN_TOOL_PEN with ABS_X and ABS_Y, which is a pen
#: digitiser. A rule written against the multi-touch axis would have matched nothing and the
#: fix would have shipped doing nothing at all.
#:
#: THE AXIS AND NOT THE EVENT TYPE. The owner's other remote, a XinYi, also carries EV_ABS --
#: its one axis is ABS_VOLUME -- so "has absolute axes" would capture it and send a working
#: key remote down the gesture path.
POSITION_AXES = (ABS_Y, ABS_MT_POSITION_Y)

#: How far a ring press moves the volume, in percentage points of the selected output.
VOLUME_STEP = 5


def action_for(code: int) -> str:
    return BACK if code in BACK_CODES else NEXT


class PressFilter:
    """Turns raw key down/up events into actions: act on release, ignore long holds and repeats."""

    def __init__(self, hold: float = 1.0):
        self.hold = hold
        self._down: dict[int, float] = {}

    def event(self, code: int, value: int, t: float) -> str | None:
        if value == 1:  # pressed
            self._down[code] = t
            return None
        if value == 0:  # released
            start = self._down.pop(code, None)
            if start is None or t - start > self.hold:
                return None
            return action_for(code)
        return None  # 2 = auto-repeat while held


class Gesture:
    """One contact on a gesture ring, turned into at most one action.

    `[mat]` The D01 Pro sends the same two key events for all three of its buttons --
    BTN_TOUCH down then up -- and they differ only in how the absolute Y position moves
    between them. `[source]` action_for() reads key codes, BTN_TOUCH is not one of the four
    BACK codes, so every button came out NEXT. The information that separates them is in
    EV_ABS and nothing in the application was reading it. That is the whole fault.

    The numbers, measured on the mat with nothing grabbed:

        button   Y first -> last   travel   range   samples   duration
        top      1012 -> 3200      +2188    2188    9         270 ms
        middle   1904 -> 1904          0       0    1          31 ms
        bottom   3200 ->  500      -2700    2700    9         271 ms

    WHY SELECT IS DECIDED BY WHERE THE CONTACT STARTS, not by how little it moved. The first
    draft of this rule said "select when the travel is small", and the hardware workstream
    found the hole: a top press released after its first step has travelled +88, which is
    small, so a half-pressed top button would have been a confident Select -- a wrong action
    rather than an ignored one, which is the worse kind. The three buttons start from
    distinctly different places, and that separates them with more margin than travel does.

    WHY THE RANGE AND NOT THE TRAVEL. A contact that goes out and comes back has travelled
    nothing, so last-minus-first cannot tell it from a tap. The full spread of Y across the
    contact can. `[mat]` On this ring the two are the same number, because the firmware steps
    Y monotonically; the guard is insurance against a device that is not this one, and
    against a dropped or reordered sample.

    WHY 800 AND NOT 500 for a swipe. The margins are ample either way -- 2.7x for top and
    3.4x for bottom -- so the threshold is not chosen to separate the three gestures. It
    decides what a RELEASED-EARLY gesture counts as. At 30 ms per 300-unit step, a press let
    go after one step travels about 300 and after two about 600; both are ignored at 800 and
    both would fire a volume change at 500. Three steps or more is a deliberate swipe.

    THE MIDDLE BAND IS ONE PRESS WIDE AND IS PROVISIONAL. 1904 give or take 400 comes from a
    single captured press. Widening or tightening it needs repeated presses to look at.
    """

    #: Where the middle button's contact starts. Provisional -- see the class note.
    MIDDLE = (1504, 2304)
    #: A select may not spread more than this across the whole contact.
    STILL = 100
    #: A volume swipe must travel at least this.
    SWIPE = 800

    def __init__(self):
        self.forget()

    def forget(self) -> None:
        """Drop any contact in flight.

        Called when the ring disconnects or its events are lost. Without it a device that
        vanishes mid-gesture has its half-finished travel applied to whatever comes next,
        which is one wrong action per reconnect -- and reconnecting is the normal life of a
        Bluetooth ring rather than an edge case.
        """
        self.first: int | None = None
        self.last: int | None = None
        self.low: int | None = None
        self.high: int | None = None

    def saw(self, y: int) -> None:
        if self.first is None:
            self.first = self.low = self.high = y
        self.low = min(self.low, y)
        self.high = max(self.high, y)
        self.last = y

    def ended(self) -> str | None:
        """What the contact that just finished was, or None for nothing worth acting on."""
        if self.first is None or self.last is None:
            return None
        first, travel, span = self.first, self.last - self.first, self.high - self.low
        self.forget()
        if self.MIDDLE[0] <= first <= self.MIDDLE[1] and span <= self.STILL:
            return NEXT
        if travel >= self.SWIPE:
            return LOUDER
        if travel <= -self.SWIPE:
            return QUIETER
        # The band between is deliberately dead. An incomplete or ambiguous gesture is ignored
        # rather than guessed at: a child's half-press should do nothing at all.
        return None

    def event(self, kind: int, code: int, value: int) -> str | None:
        """Feed one raw event in; get an action out, or None.

        Both ways of marking a contact are honoured -- BTN_TOUCH and ABS_MT_TRACKING_ID --
        for the reason POSITION_AXES lists two axes.
        """
        if kind == EV_ABS:
            if code in POSITION_AXES:
                self.saw(value)
            elif code == ABS_MT_TRACKING_ID:
                if value < 0:
                    return self.ended()
                self.forget()
            return None
        if kind == EV_KEY and code == BTN_TOUCH:
            if value == 0:
                return self.ended()
            self.forget()
        return None


class BluetoothButtons:
    """Background thread watching for Bluetooth input devices. Calls [on_action] with NEXT/BACK
    and [on_devices] with the list of connected device names. Callbacks run on the reader thread."""

    RESCAN = 2.0

    def __init__(self, on_action: Callable[[str], None], on_devices: Callable[[list[str]], None],
                 hold: float = 1.0):
        self.on_action = on_action
        self.on_devices = on_devices
        self.filter = PressFilter(hold)
        self._stop = threading.Event()
        self._devices = {}
        #: path -> Gesture, for the devices driven by position rather than by key codes.
        #: A device not in here keeps the key behaviour it has always had.
        self._gestures: dict[str, Gesture] = {}
        #: The paths actually grabbed. Kept apart from _devices because a grab can fail and
        #: then succeed later -- see _hold.
        self._grabbed: set[str] = set()
        #: The paths whose grab has failed and been complained about, so the complaint is
        #: made once rather than every rescan.
        self._ungrabbed: set[str] = set()
        self._thread: threading.Thread | None = None
        self.available = True
        try:
            import evdev  # noqa: F401
        except ImportError:
            self.available = False

    def start(self) -> None:
        if not self.available:
            return
        self._thread = threading.Thread(target=self._run, name="bt-buttons", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _scan(self) -> None:
        import evdev
        changed = False
        for path in evdev.list_devices():
            if path in self._devices:
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            caps = dev.capabilities()
            if dev.info.bustype != BUS_BLUETOOTH or EV_KEY not in caps:
                dev.close()
                continue
            # BY THE AXIS, NOT THE EVENT TYPE -- see POSITION_AXES. A device that reports an
            # absolute position is played by gestures; everything else keeps the key path the
            # selfie ring and the AB Shutter3 have always used, untouched.
            if any(axis in caps.get(EV_ABS, ()) for axis in POSITION_AXES):
                self._gestures[path] = Gesture()
            self._devices[path] = dev
            changed = True
        # EVERY SCAN, not once when the device arrived. A grab that failed used to stay failed
        # for the life of the process with nothing said, and an ungrabbed ring is not a ring
        # that merely does not work -- it is a pointing device pressing whatever is on the
        # mat, which the owner watched happen on 2 December 2026.
        for path, dev in self._devices.items():
            self._hold(path, dev)
        if changed:
            self._report()

    def _hold(self, path: str, dev) -> None:
        """Grab the device if it is not already grabbed. Says so when it fails, and again
        when it recovers, at most once each way -- a line per rescan would be one every two
        seconds for as long as the mat is powered."""
        if path in self._grabbed:
            return
        try:
            dev.grab()
        except OSError as why:
            if path not in self._ungrabbed:
                self._ungrabbed.add(path)
                self._say(f"cannot take {dev.name!r} on {path} for the app alone ({why}); "
                          "its presses may also reach the screen behind. Retrying.")
            return
        self._grabbed.add(path)
        if path in self._ungrabbed:
            self._ungrabbed.discard(path)
            self._say(f"{dev.name!r} on {path} is the app's alone again")

    @staticmethod
    def _say(what: str) -> None:
        """To the log, and never raise: a reader thread must not die of a print."""
        try:
            print(f"buttons: {what}", file=sys.stderr)
        except Exception:                       # noqa: BLE001 - a log is not worth a crash
            pass

    def _report(self) -> None:
        names = sorted({d.name for d in self._devices.values()})
        self.on_devices(names)

    def _drop(self, path: str) -> None:
        dev = self._devices.pop(path, None)
        # AND THE HALF-FINISHED GESTURE GOES WITH IT. A ring that vanishes part way through a
        # swipe must not have that travel added to the first contact after it comes back.
        self._gestures.pop(path, None)
        self._grabbed.discard(path)
        self._ungrabbed.discard(path)
        if dev:
            try:
                dev.close()
            except OSError:
                pass
        self._report()

    def _run(self) -> None:
        self.on_devices([])
        last_scan = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            if now - last_scan > self.RESCAN:
                self._scan()
                last_scan = now
            if not self._devices:
                self._stop.wait(0.5)
                continue
            by_fd = {d.fd: (p, d) for p, d in self._devices.items()}
            try:
                ready, _, _ = select.select(list(by_fd), [], [], 0.5)
            except (OSError, ValueError):
                ready = []
            self._pump(by_fd, ready)

    def _pump(self, by_fd: dict, ready) -> None:
        """Read whatever is waiting on each ready device and act on it.

        Lifted out of _run at 2.66 so that a test can feed it the recorded ring traces
        without a thread, a select() or a device. The reading rules are the thing worth
        testing and they were unreachable while they sat inside the loop.
        """
        for fd in ready:
            path, dev = by_fd[fd]
            gesture = self._gestures.get(path)
            try:
                for ev in dev.read():
                    # A GESTURE DEVICE CONTRIBUTES NO KEY ACTIONS. Without this the key
                    # path still fires NEXT on every press, on top of the gesture -- which
                    # is the fault being fixed rather than a tidiness point.
                    if gesture is not None:
                        action = gesture.event(ev.type, ev.code, ev.value)
                    elif ev.type == EV_KEY:
                        action = self.filter.event(ev.code, ev.value, time.monotonic())
                    else:
                        action = None
                    if action:
                        self.on_action(action)
            except OSError:  # device went away (switched off or out of range)
                self._drop(path)
