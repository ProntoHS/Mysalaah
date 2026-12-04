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


def axes_of(caps: dict) -> set[int]:
    """The absolute axis codes in a device's capabilities, however evdev chose to give them.

    THIS EXISTS BECAUSE 2.66 SHIPPED DOING NOTHING AT ALL, and it is worth the paragraph.

    `dev.capabilities()` takes an `absinfo` argument that defaults to TRUE, and with it every
    EV_ABS entry comes back as a PAIR -- `(1, AbsInfo(min=.., max=..))` -- not as the bare code
    the other event types give. 2.66 asked `ABS_Y in caps[EV_ABS]`, which compares the number 1
    against a list of pairs and is therefore always false. The ring never went down the gesture
    path, every button fell through to the key rule, and all three stayed NEXT: exactly the
    fault the release said it had fixed.

    AND THE TEST AGREED WITH ME, which is the worse half. The stand-in device I wrote returned
    its axes as bare numbers, because bare numbers are what I assumed evdev returned. A fake
    built to match an assumption confirms the assumption. The fake now answers the way the real
    one does -- see PretendDevice -- and this function is written to accept either shape, so a
    future evdev that changes its mind cannot break it the same way.
    """
    out = set()
    for item in caps.get(EV_ABS, ()) or ():
        code = first_number(item)
        if code is not None:
            out.add(code)
    return out


def first_number(item):
    """The first whole number anywhere in a capability entry, left to right, or None.

    The three shapes evdev can hand over are a bare code, `(code, AbsInfo)` and, if anybody
    ever asks for verbose, `(('ABS_X', 0), AbsInfo)` -- so the code is one level deeper in the
    last of them and unwrapping blindly by [0] lands on the NAME. Reading left to right finds
    the code in all three and stops before AbsInfo, which is itself a tuple of numbers and
    would otherwise offer up its `min` as an axis.
    """
    if isinstance(item, bool):
        return None
    if isinstance(item, int):
        return item
    if isinstance(item, tuple):
        for part in item:
            found = first_number(part)
            if found is not None:
                return found
    return None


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
        #: Where the finger was left by the last contact that said. Kept ACROSS contacts --
        #: see ended() -- because the kernel reports a position only when it changes.
        self.resting: int | None = None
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
        # NOT cleared here, deliberately: see `resting` below and ended().

    def saw(self, y: int) -> None:
        if self.first is None:
            self.first = self.low = self.high = y
        self.low = min(self.low, y)
        self.high = max(self.high, y)
        self.last = y
        self.resting = y

    def ended(self) -> str | None:
        """What the contact that just finished was, or None for nothing worth acting on.

        A CONTACT THAT REPORTED NO POSITION HAPPENED WHERE THE LAST ONE DID, and that is not
        a workaround -- it is what the kernel means.

        `[mat]` Harry, 3 December 2026, twenty minutes after 2.69 reached the mat: the middle
        button paused the radio once and then did nothing, "until a volume button is pressed
        prior". Five middle presses in a row: the first worked and the other four did not.

        EV_ABS is emitted only when a value CHANGES. The middle button reports one position,
        1904, and holds it. So the first middle press after the finger has been anywhere else
        sends ABS_Y 1904 and decodes; the second sends a touch down and a touch up with NO
        position between them, because 1904 is where Y already was. first stayed None and
        this returned None. A volume swing moved Y to 3200 or 500, which re-armed exactly one
        middle press -- which is the pattern he described before anyone looked at the code.

        So an absent sample is read as "unchanged", because that is precisely what the kernel
        is saying by not sending one. `resting` survives forget(), which clears the contact
        in flight and not the position the finger is at; a Gesture is per device and goes with
        it, so nothing stale outlives a disconnect.

        This changes no other reading. Top and bottom always travel far enough to report, and
        a contact arriving before ANY position is known is still ignored.
        """
        if self.first is None and self.resting is not None:
            self.first = self.last = self.low = self.high = self.resting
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
                 hold: float = 1.0, ring: str = "", remember: Callable[[str], None] | None = None):
        self.on_action = on_action
        self.on_devices = on_devices
        #: THE RING THIS MAT ANSWERS TO, as a Bluetooth address, or "" for a mat that has not
        #: met one yet. See _is_ours. [remember] is how a newly learnt address gets written
        #: down; None means a caller that does not want it kept, which is every test that is
        #: not about the binding.
        self.ring = (ring or "").strip().lower()
        self.remember = remember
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
        #: Whether this mat has a real ring at all -- see the note in _scan for why it is
        #: remembered rather than asked fresh.
        #:
        #: TRUE FROM THE FIRST SCAN ON A MAT THAT IS ALREADY BOUND, which it was not until
        #: the hardware workstream wrote "keep XinYi media keys available throughout" and the
        #: case was tried. A bound mat booting with the ring asleep -- a battery ring at six
        #: in the morning, which is the normal case rather than the odd one -- had seen no
        #: ring yet, so it fell back to taking every Bluetooth key device and swallowed the
        #: owner's speaker buttons until the ring woke up. An address written in the settings
        #: IS the knowledge that this mat has a ring; there is no need to see it again.
        self._ever_a_ring = bool(self.ring)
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
            if axes_of(caps) & set(POSITION_AXES):
                if not self._is_ours(dev):
                    dev.close()
                    continue
                self._gestures[path] = Gesture()
            self._devices[path] = dev
            changed = True
        # AND ONCE A REAL RING IS HERE, NOTHING ELSE IS TAKEN. 2.66 grabbed every Bluetooth
        # device with keys on it, which on Harry's mat meant his SPEAKER as well -- "XinYi
        # (AVRCP)" and "XinYi Consumer Control" were both being held, so its own play and
        # volume buttons were being swallowed by the mat. He asked for the ring and nothing
        # else, and he is right.
        #
        # ONLY WHEN THIS MAT HAS ONE, though. A mat whose ring is an AB Shutter3 or a selfie
        # ring has no device with a position axis at all, and dropping the key devices there
        # would take its only button away. So this narrows the field when it can and leaves it
        # alone when it cannot -- the worst case is the behaviour of every release before this.
        #
        # AND IT STAYS NARROWED ONCE IT HAS NARROWED, which is the hardware workstream's
        # catch and a good one: "the no-ring fallback can still take XinYi speaker controls".
        # A ring is a battery device that goes to sleep. Asking "is a ring here RIGHT NOW"
        # means the speaker's own keys are handed back the moment the ring nods off and taken
        # again when it wakes -- buttons that work sometimes, which is worse than buttons that
        # never work because nobody can tell what is wrong.
        #
        # "Has this mat got a real ring" is a fact about the mat, not about this instant, so
        # it is remembered. The cost, stated because it is a real one: when the ring's battery
        # dies, the speaker's keys stay the speaker's rather than going back to advancing the
        # prayer. Harry chose that -- "the mysalaah ring should only accept the D01 and
        # nothing else" -- and swapping a D01 for an older ring now needs the app restarted.
        if self._gestures:
            self._ever_a_ring = True
        if self._ever_a_ring:
            for path in [p for p in self._devices if p not in self._gestures]:
                self._let_go(path)
                changed = True
        # EVERY SCAN, not once when the device arrived. A grab that failed used to stay failed
        # for the life of the process with nothing said, and an ungrabbed ring is not a ring
        # that merely does not work -- it is a pointing device pressing whatever is on the
        # mat, which the owner watched happen on 2 December 2026.
        # AND WHAT IS REPORTED NOW DEPENDS ON THE GRAB, so a retry that finally succeeds has
        # to be news as well. Until 2.68 this said `if changed`, meaning changed DEVICES -- a
        # ring sitting there ungrabbed and then captured on the fourth scan would have gone
        # on reading "Not connected" with nothing to shake it. The hardware workstream asked
        # for the row to update on success; this is where that happens.
        held = set(self._grabbed)
        for path, dev in self._devices.items():
            self._hold(path, dev)
        if changed or held != self._grabbed:
            self._report()

    def _is_ours(self, dev) -> bool:
        """Whether this ring is THE ring. Learns the first one; refuses every other after.

        Harry, 3 December 2026: "i want to actually bind it, wont accept anything else." Until
        2.68 nothing here read an address at all -- a device was a ring if it reported a
        position axis, full stop -- so a Bluetooth tablet or a neighbour's gadget could have
        driven his son's prayer mat. He had believed it was already bound, which is the gap
        this closes.

        A RING WITH NO ADDRESS IS NEVER LEARNT FROM. `uniq` comes back empty on some devices,
        and writing "" down as the mat's ring would bind it to everything rather than to one
        thing -- the exact opposite of what was asked for. An unnamed device is simply used
        without being remembered, which leaves the mat in the state it was already in.
        """
        mine = (getattr(dev, "uniq", "") or "").strip().lower()
        if self.ring:
            return mine == self.ring
        if not mine:
            return True             # usable, but there is nothing here worth binding to
        self.ring = mine
        if self.remember is not None:
            try:
                self.remember(mine)
            except Exception:       # noqa: BLE001 - failing to write it down is not fatal
                self._say(f"could not write down the ring {mine}; it will be learnt again")
        self._say(f"this mat now answers to the ring at {mine}")
        return True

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
        """Say which buttons the mat actually has. GRABBED ONES ONLY, since 2.68.

        A device the mat holds open but could not take for itself is not a button it has. Its
        presses go to whatever is in front on the screen instead, and for a ring -- which is a
        pointing device -- they move the pointer. `[mat]` The owner watched that happen on 2
        December. Counting it as working made the Settings row say "Connected" for a ring
        whose buttons did nothing, which is the most misleading answer available.

        Harry chose this shape over a third state on 3 December 2026, from three options with
        the costs set out. It means the row answers the question that is actually being asked
        -- can I use my ring? -- rather than the one about Bluetooth, and it needed no new
        words in ten languages to say it.

        The honest limit, written down because choosing it was a trade: a ring that is paired
        but uncapturable reads the same as a ring that is flat or out of range. The log tells
        those apart; the row does not.
        """
        names = sorted({dev.name for path, dev in self._devices.items()
                        if path in self._grabbed})
        self.on_devices(names)

    def _let_go(self, path: str) -> None:
        """Release a device we have decided is not ours, without telling anyone it vanished.

        Separate from _drop because the two mean different things: _drop is "the ring went out
        of range", which is news, while this is "we should never have taken it" -- and the
        caller reports once for the whole scan rather than once per device.
        """
        dev = self._devices.pop(path, None)
        self._gestures.pop(path, None)
        if dev is not None and path in self._grabbed:
            try:
                dev.ungrab()
            except OSError:
                pass            # already gone, or never really held; closing it is enough
        self._grabbed.discard(path)
        self._ungrabbed.discard(path)
        if dev is not None:
            try:
                dev.close()
            except OSError:
                pass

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
