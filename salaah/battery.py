"""The battery: a Waveshare UPS HAT (E) with four 21700 cells, read over I2C.

Harry, 30 December 2026: "i want the app to show battery level, give a popup when low, shutdowns
automatically when low".

A mat without the board is as it was: nothing is found, nothing is drawn and nothing is asked. What
the board says is in Waveshare's register manual, docs.waveshare.com/UPS-HAT-E-Tutorials-Register.

THE PIN IT SHARES WITH THE BUTTON. I2C is GPIO 2 and GPIO 3, and GPIO 3 is also where the power button
goes, because it is the pin that starts a halted Pi. gpiozero takes a pin by making it an input, and
an input is no longer I2C: with the button watched that way the battery cannot be read at all. So on
a mat with the board the button on GPIO 3 is watched by LOOKING at the pin (SharedButton) and never
by claiming it. A press holds the line down for tens of milliseconds at least; the bus holds it for
millionths of a second, and the two take turns through BUS.

Looking at the pin that way is written for the Pi 3 and 4 and their compute modules. A Pi 5 keeps its
pins somewhere else, so there GPIO 3 is not watched at all on a mat with the board.

To see what the board says, on the mat:     python3 -m salaah.battery
"""
from __future__ import annotations

import ctypes
import mmap
import os
import struct
import subprocess
import sys
import threading
import time
from dataclasses import dataclass

BUS_FILE = "/dev/i2c-1"
ADDRESS = 0x2D

#: Held while the bus is being used, so that nothing on it can be taken for a finger.
BUS = threading.Lock()

# ---- when it speaks up ----
LOW = 20            # per cent: the first box, once
VERY_LOW = 10       # per cent: the second box, once
EMPTY = 5           # per cent: a minute's notice, then the mat turns itself off
FLOOR = 2           # per cent: as EMPTY, and a prayer no longer holds it back
#: The same two lines in millivolts of the weakest cell while it is working. The board's own cut-off has
#: been seen at about 3200, and it cuts without asking the Pi. Its percentage takes a few full charges to
#: learn new cells, so whichever of the two speaks first is believed.
CELL_EMPTY = 3350
CELL_FLOOR = 3270
#: And a percentage that says empty over a cell this well is NOT believed: that is a board still
#: learning, and a mat that turned itself off for it would do so every time it was started.
CELL_WELL = 3600
#: Readings in a row before EMPTY or FLOOR counts. One bad reading must not turn a mat off.
SURE = 3
#: Below this many per cent, on the battery, an update is not started.
ENOUGH_TO_UPDATE = 30

EVERY = 3.0         # seconds between looks at whether the charger is in, so that the bolt follows it
FULL = 10.0         # seconds between whole readings. The less said to the board, the less a press can cut across
AFTER_A_PRESS = .3  # seconds of quiet after the button has come up
SILENT = 60.0       # seconds without an answer before the mat says that it cannot read the battery
COUNTED = 10.0      # seconds between the readings that count towards turning off: SURE of them in a row

FINE, IS_LOW, IS_VERY_LOW, IS_EMPTY, AT_THE_FLOOR = range(5)


#: A charger giving less than this, in millivolts, is the wrong one (3.64). The pack is four cells, about 15 V. Harry's
#: right charger reads 15.2 V and the wrong one 4.6 V: this catches every charger that only gives USB's 5 V.
WEAK_CHARGER = 8000

@dataclass(frozen=True)
class Reading:
    percent: int
    plugged: bool               # the charger is in
    current: int                # milliamps; less than nothing is coming out of the cells
    minutes: int                # left at this rate, or 0 when the board does not say
    cells: tuple[int, ...]      # millivolts
    # The rest is for the page in Settings, and nothing is decided on it.
    volts: int = 0              # millivolts, all four together
    held: int = 0               # milliamp-hours in it now
    to_full: int = 0            # minutes, or 0
    status: int = 0             # register 0x02 as it stands
    charger: tuple[int, int, int] = (0, 0, 0)      # millivolts, milliamps and milliwatts coming in

    @property
    def weak_charger(self) -> bool:
        """Something is plugged in that gives too little (3.64). No figure at all is not the same as a low one."""
        return self.plugged and 0 < self.charger[0] < WEAK_CHARGER

    @property
    def stage(self) -> int:
        return self.status & 7

    @property
    def draining(self) -> bool:
        """Going down. A charger too weak to keep up is plugged in and still draining."""
        return self.current < -50 or not self.plugged

    @property
    def weakest(self) -> int:
        return min(self.cells)


def understand(status: bytes, pack: bytes, cells: bytes, charger: bytes = bytes(6)) -> Reading | None:
    """Registers 0x02, 0x20-0x2B, 0x30-0x37 and 0x10-0x15. None for numbers no battery could have."""
    volts, current, percent, held, empty_in, full_in = struct.unpack("<HhHHHH", pack)
    each = struct.unpack("<HHHH", cells)
    if percent > 100 or not all(2000 <= mv <= 4500 for mv in each):
        return None
    return Reading(percent, bool(status[0] & 0x20), current,
                   empty_in if current < 0 and 0 < empty_in < 24 * 60 else 0, each, volts, held,
                   full_in if current > 0 and 0 < full_in < 24 * 60 else 0, status[0], struct.unpack("<HHH", charger))


class _Message(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16),
                ("buf", ctypes.POINTER(ctypes.c_char))]


class _Messages(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(_Message)), ("nmsgs", ctypes.c_uint32)]


I2C_RDWR = 0x0707
I2C_M_RD = 0x0001


class ButtonDown(OSError):
    """Nothing was said to the board, because the button is down."""


class Board:
    """The board itself. Needs no library: /dev/i2c-1 is asked directly.

    IT IS NEVER SPOKEN TO WHILE THE BUTTON IS DOWN. The button pulls the bus's own clock low. On Harry's
    mat, 31 December 2026, long presses with readings going on under them froze the board: it held the
    clock down itself, no restart of the Pi could free it, and only its own power switch did.
    """

    def __init__(self, path: str = BUS_FILE, line="find"):
        self.path = path
        self.line = _clock_line() if line == "find" else line       # whether the clock is up, or None

    def is_free(self) -> bool:
        """Whether the button is up, and has been for a moment. True where the pin cannot be looked at."""
        if self.line is None:
            return True
        if not self.line():
            PRESSED["at"] = time.monotonic()
        return time.monotonic() - PRESSED["at"] >= AFTER_A_PRESS

    def _talk(self, *parts) -> None:
        import fcntl
        messages = (_Message * len(parts))(*parts)
        with BUS:
            if not self.is_free():
                raise ButtonDown("the button is down")
            line = os.open(self.path, os.O_RDWR)
            try:
                fcntl.ioctl(line, I2C_RDWR, _Messages(messages, len(parts)))
            finally:
                os.close(line)

    def read(self, register: int, length: int) -> bytes:
        where = ctypes.create_string_buffer(bytes([register]), 1)
        into = ctypes.create_string_buffer(length)
        char = ctypes.POINTER(ctypes.c_char)
        self._talk(_Message(ADDRESS, 0, 1, ctypes.cast(where, char)),
                   _Message(ADDRESS, I2C_M_RD, length, ctypes.cast(into, char)))
        return into.raw

    def write(self, register: int, value: int) -> None:
        said = ctypes.create_string_buffer(bytes([register, value]), 2)
        self._talk(_Message(ADDRESS, 0, 2, ctypes.cast(said, ctypes.POINTER(ctypes.c_char))))

    def status(self) -> int | None:
        """Register 0x02 alone, which says whether the charger is in: a tenth of a whole reading."""
        try:
            return self.read(0x02, 1)[0]
        except OSError:
            return None

    def look(self) -> Reading | None:
        """What the battery is doing, or None if the board did not answer sensibly."""
        try:
            needed = self.read(0x02, 1), self.read(0x20, 12), self.read(0x30, 8)
        except (OSError, ValueError, struct.error):
            return None
        try:
            charger = self.read(0x10, 6)
        except OSError:
            charger = bytes(6)      # only the page in Settings wants it, so it never costs a reading
        try:
            return understand(*needed, charger)
        except (ValueError, struct.error):
            return None

    def cut_the_power_soon(self) -> bool:
        """Thirty seconds from now the board takes the power away, and gives it back when the charger
        is plugged in, which starts the mat. IT CANNOT BE TAKEN BACK, so it is only ever asked for once
        the Pi has agreed to halt. Without it a halted mat goes on draining cells that are already empty."""
        for _ in range(10):
            if self.is_free():
                break
            time.sleep(.3)
        try:
            self.write(0x01, 0x55)
            return True
        except OSError as problem:
            print(f"battery: the board would not be told ({problem})", file=sys.stderr)
            return False


def can_share_the_pin(model: str = "/proc/device-tree/model") -> bool:
    """Whether this is a board whose pins are numbered and laid out as SharedButton expects."""
    try:
        with open(model, encoding="utf-8", errors="replace") as f:
            name = f.read()
    except OSError:
        return False
    return any(kind in name for kind in ("Raspberry Pi 3", "Raspberry Pi 4",
                                         "Compute Module 3", "Compute Module 4"))


def _give_the_pins_back(run=subprocess.run, model="/proc/device-tree/model") -> bool:
    """An app that watched GPIO 3 the old way leaves it an input until the next boot, and so the first
    start after an update would find no battery. A Pi 3 or 4 only: other boards number it otherwise."""
    if not can_share_the_pin(model):
        return False
    try:
        for sudo in ((), ("sudo", "-n")):
            done = run([*sudo, "/usr/bin/pinctrl", "set", "2,3", "a0", "pu"], capture_output=True, text=True, timeout=2)
            if done.returncode == 0:
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def find(board: Board | None = None, may_touch_the_pins: bool = True, give_back=_give_the_pins_back) -> Board | None:
    """The board, if this mat has one."""
    board = board or Board()
    if not os.path.exists(board.path):
        return None
    for again in (False, True):
        if again and not (may_touch_the_pins and give_back()):
            return None
        for _ in range(3):
            if board.look() is not None:
                return board
            time.sleep(0.05)
    return None


def still_there(known: bool, board: Board | None = None, button_is_here: bool = True) -> Board | None:
    """The board although it has not answered, for a mat that is [known] to have one, or that was started
    with its button down so that nobody can tell. It goes on being asked, and the button goes on being
    watched the way that leaves the bus alone."""
    board = board or Board()
    if not os.path.exists(board.path):
        return None
    held = button_is_here and board.line is not None and not board.line()
    return board if known or held else None


class Judge:
    """What a run of readings amounts to: FINE, IS_LOW, IS_VERY_LOW, IS_EMPTY or AT_THE_FLOOR."""

    def __init__(self):
        self.empty = self.floor = 0

    def hear(self, r: Reading) -> int:
        if not r.draining:
            self.empty = self.floor = 0
            return FINE
        believed = r.weakest < CELL_WELL
        self.empty = self.empty + 1 if (r.percent <= EMPTY and believed) or r.weakest <= CELL_EMPTY else 0
        self.floor = self.floor + 1 if (r.percent <= FLOOR and believed) or r.weakest <= CELL_FLOOR else 0
        if self.floor >= SURE:
            return AT_THE_FLOOR
        if self.empty >= SURE:
            return IS_EMPTY
        return IS_VERY_LOW if r.percent <= VERY_LOW else IS_LOW if r.percent <= LOW else FINE


class Watch(threading.Thread):
    """Asks the board every few seconds, off the screen's thread, and passes on each answer. None is
    passed on once, when there has been no answer for SILENT seconds."""

    def __init__(self, board: Board, tell, every: float = EVERY):
        super().__init__(daemon=True, name="battery")
        self.board, self.tell, self.every = board, tell, every
        self.over = threading.Event()
        self.closely = False        # a whole reading every time, while the page in Settings is open
        self.wary = False           # and while the charger in is too weak (3.64)
        self.last = None            # the last reading passed on
        self.read_at = 0.           # when that was
        self.answered = time.monotonic()
        self.lost = False

    def ask(self, now: float) -> None:
        whole = self.last is None or self.closely or self.wary or self.lost or now - self.read_at >= FULL - self.every / 2
        if not whole:
            status = self.board.status()
            if status is not None:
                self.answered = now
                whole = bool(status & 0x20) != self.last.plugged
        if whole:
            reading = self.board.look()
            if reading is not None:
                self.last, self.read_at, self.answered, self.lost = reading, now, now, False
                self.wary = reading.weak_charger
                self.tell(reading)
        if not self.lost and now - self.answered >= SILENT:
            self.lost = True
            print("battery: no answer from the board for a minute", file=sys.stderr)
            self.tell(None)

    def run(self) -> None:
        while not self.over.is_set():
            try:
                self.ask(time.monotonic())
            except RuntimeError:            # the window has gone
                return
            self.over.wait(self.every)

    def stop(self) -> None:
        self.over.set()


# ---- the button on the pin the bus uses ----

#: When the button was last seen down, by whoever saw it.
PRESSED = {"at": float("-inf")}


def _pin_levels():
    """A function giving the pins' levels as the board has them now. Pi 3 and 4: GPLEV0 at 0x34."""
    line = os.open("/dev/gpiomem", os.O_RDONLY | os.O_SYNC)
    try:
        page = mmap.mmap(line, 4096, mmap.MAP_SHARED, mmap.PROT_READ)
    finally:
        os.close(line)
    return lambda: struct.unpack_from("<I", page, 0x34)[0]


def _clock_line():
    """A function giving whether GPIO 3 is up, or None on a board where it cannot be looked at."""
    try:
        levels = _pin_levels() if can_share_the_pin() else None
    except (OSError, ValueError):
        return None
    return None if levels is None else lambda: bool(levels() & 1 << 3)


class SharedButton:
    """A gpiozero Button, as far as SleepSwitch can tell, that never takes the pin."""

    STEP = 0.025

    def __init__(self, pin, pull_up=True, bounce_time=0.08, hold_time=2.0, levels=None, start=True):
        self.levels = levels or _pin_levels()
        self.bit, self.hold_time = 1 << pin, hold_time
        self.need = max(2, round(bounce_time / self.STEP))      # looks in a row that make a press
        self.when_held = self.when_released = None
        self.low = 0
        self.since = None           # when this press began
        self.told = False           # that it is being held
        self.over = threading.Event()
        self.is_pressed = start and self._first_look()
        if self.is_pressed:
            self.low, self.since = self.need, time.monotonic()
        if start:
            threading.Thread(target=self._run, daemon=True, name="button").start()

    def _down(self) -> bool:
        with BUS:
            down = not self.levels() & self.bit
            if down:
                PRESSED["at"] = time.monotonic()
            return down

    def _first_look(self) -> bool:
        for _ in range(self.need):
            if not self._down():
                return False
            time.sleep(self.STEP)
        return True

    def step(self, down: bool, now: float) -> None:
        """One look at the pin."""
        if down:
            self.low += 1
            if self.low == self.need:
                self.is_pressed, self.since, self.told = True, now, False
            if self.is_pressed and not self.told and now - self.since >= self.hold_time:
                self.told = True
                if self.when_held:
                    self.when_held()
            return
        self.low = 0
        if self.is_pressed:
            self.is_pressed = False
            if self.when_released:
                self.when_released()

    def _run(self) -> None:
        while not self.over.wait(self.STEP):
            self.step(self._down(), time.monotonic())

    def close(self) -> None:
        self.over.set()


def buttons_beside(pin: int, model: str = "/proc/device-tree/model"):
    """What SleepSwitch is given to make its buttons with, on a mat whose [pin] is the battery's too."""
    def make(which, **how):
        if which == pin:
            if not can_share_the_pin(model):
                raise OSError("not watched: the battery uses this pin, and this Pi cannot share it")
            return SharedButton(which, **how)
        from gpiozero import Button
        return Button(which, **how)
    return make


def main() -> int:
    board = find()
    if board is None:
        print("No Waveshare UPS HAT (E) answered. Is I2C on (raspi-config), and has the mat been restarted since?")
        return 1
    r = board.look()
    if r is None:
        print("The board was there, and then did not answer. Try again.")
        return 1
    print(f"{r.percent}%  {'charger in' if r.plugged else 'on the battery'}  {r.current} mA"
          + (f"  about {r.minutes} min left" if r.minutes else "")
          + "  cells " + " ".join(f"{mv / 1000:.2f}V" for mv in r.cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
