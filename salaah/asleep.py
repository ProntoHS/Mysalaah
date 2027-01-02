"""What the mat does without while it sleeps on its battery, and how much each sleep took.

Harry, 2 January 2027: the battery went from 100% to 30% in ten hours asleep. "when in sleep can we switch off wifi &
bluetooth & when awake it comes back on?" and "we should lose this function of ring waking up pi to save battery".

    Radios      Wi-Fi and Bluetooth off, half a minute into a sleep, and back on with the screens
    Log         one line for each sleep, in sleep-log.txt beside the settings: how long, from what to what, and the watts

ONLY ON THE BATTERY, and only on a mat with a battery board and a button. With the charger in there is nothing to save, and the
mat can then still be reached over SSH. Without a button the ring is the only way to wake it, and it needs Bluetooth.

NOBODY IS EVER LEFT WITHOUT WI-FI. NetworkManager remembers "off" through a restart, so what was switched off is written down
BEFORE it is switched off, and put back when the app starts if it did not live to do it itself. Only what was on is switched off, and only
what this switched off is switched on.
"""
from __future__ import annotations

import json
import queue
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from .bluetooth import run_bluetoothctl, Sound
from .network import run_nmcli
from .settings import PATH

WIFI, BLUE = "wifi", "bluetooth"
SETTLED = 30            # seconds asleep before anything is switched off: somebody may have pressed by mistake
AHEAD = 90              # seconds before a call to prayer that Bluetooth is back, when a speaker was on it
KEPT = "radios-off.json"
LOG, LINES = "sleep-log.txt", 60


class Radios:
    """look() is asked when the mat sleeps and wakes, and every fifteen seconds. The switching is done on a thread."""

    def __init__(self, window, folder: Path | None = None, wifi=run_nmcli, blue=run_bluetoothctl):
        self.win, self.folder, self.wifi, self.blue = window, Path(folder or PATH.parent), wifi, blue
        self.able = self.over = False
        self.slept = None                       # when this sleep began
        self.wanted = frozenset()               # what should be off
        self.kept: dict = {}                    # what this has switched off: {"wifi": True, "bluetooth": [speakers]}
        self.jobs: queue.Queue = queue.Queue()
        self.busy = threading.Event()

    # ---- on the window's thread ----

    def start(self) -> None:
        """Only main.py calls this, on a mat with a button to wake it."""
        try:
            self.kept = dict(json.loads((self.folder / KEPT).read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.kept = {}
        self.able = True
        threading.Thread(target=self.work, daemon=True, name="radios").start()
        if self.kept:
            print(f"radios: {', '.join(self.kept)} was left off by the last sleep; switching on", file=sys.stderr)
            self.ask(frozenset())

    def look(self) -> None:
        if not self.able or self.over:
            return
        if not self.win.asleep:
            self.slept = None
        elif self.slept is None:
            self.slept = time.monotonic()
        wanted = self.should_be_off()
        if wanted != self.wanted or (not wanted and self.kept and not self.busy.is_set()):     # or it did not work last time
            self.ask(wanted)

    def should_be_off(self) -> frozenset:
        win, keeper = self.win, self.win.battery
        r = keeper.now
        if not win.asleep or win.updating or r is None or keeper.lost or not r.draining or time.monotonic() - self.slept < SETTLED:
            return frozenset()
        return frozenset({WIFI}) if self.kept.get(BLUE) and self.call_is_near() else frozenset({WIFI, BLUE})

    def call_is_near(self) -> bool:
        if not self.win.settings.azaan:
            return False
        now = datetime.now()
        soon = now + timedelta(seconds=AHEAD)
        return any(due is not None and now - timedelta(seconds=AHEAD) <= datetime.combine(day.date(), due) <= soon
                   for day in {now.date(): now, soon.date(): soon}.values() for due in self.calls(day))

    def calls(self, day) -> list:
        from .prayer_times import PRAYERS
        times = self.win.prayer_times(day)
        return [times.get(p) for p in PRAYERS]

    def ask(self, wanted: frozenset) -> None:
        self.wanted = wanted
        self.busy.set()
        self.jobs.put(wanted)

    def finish(self, seconds: float = 6.) -> None:
        """The app is closing: back on, for whatever runs next. What does not get done is done when the app starts."""
        if not self.able or self.over:
            return
        self.over = True
        if self.kept or self.busy.is_set():
            self.ask(frozenset())
            until = time.monotonic() + seconds
            while self.busy.is_set() and time.monotonic() < until:
                time.sleep(.05)
        self.jobs.put(None)

    # ---- on its own thread ----

    def work(self) -> None:
        while True:
            wanted = self.jobs.get()
            while not self.jobs.empty():            # only the last word counts
                wanted = self.jobs.get()
            if wanted is None:
                return
            try:
                self.switch(wanted)
            except Exception as problem:            # a radio may never cost the mat anything
                print(f"radios: {problem}", file=sys.stderr)
            if self.jobs.empty():
                self.busy.clear()

    def switch(self, off: frozenset) -> None:
        if WIFI in off and WIFI not in self.kept and self.said(self.wifi, "radio", "wifi") == "enabled":
            self.note(WIFI, True)
            if not self.does(self.wifi, "radio", "wifi", "off"):
                self.note(WIFI, None)
        if BLUE in off and BLUE not in self.kept:
            sound = Sound(self.blue)
            if sound.there():
                self.note(BLUE, [d.mac for d in sound.connected() if d.audio])
                if not self.does(self.blue, "power", "off"):
                    self.note(BLUE, None)
        if WIFI not in off and WIFI in self.kept and self.does(self.wifi, "radio", "wifi", "on"):
            self.note(WIFI, None)
        if BLUE not in off and BLUE in self.kept and self.does(self.blue, "power", "on"):
            speakers = self.kept[BLUE] or []
            self.note(BLUE, None)
            for mac in speakers * 2:                # a speaker may be still waking: twice
                if self.over or not self.jobs.empty():
                    break
                if not Sound(self.blue).about(mac).connected:
                    Sound(self.blue).connect(mac)

    def said(self, run, *args) -> str:
        code, out, _ = run(list(args), timeout=10)
        return out.strip().lower() if code == 0 else ""

    def does(self, run, *args) -> bool:
        code, out, err = run(list(args), timeout=15)
        if code:
            print(f"radios: {' '.join(args)}: {(err or out).strip()}", file=sys.stderr)
        return code == 0

    def note(self, what: str, value) -> None:
        """On the card before anything is switched, so that a mat that stops here knows what to put back."""
        kept = {k: v for k, v in self.kept.items() if k != what}
        if value is not None:
            kept[what] = value
        self.kept = kept
        path = self.folder / KEPT
        if not kept:
            path.unlink(missing_ok=True)
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".new")
        spare.write_text(json.dumps(kept), encoding="utf-8")
        spare.replace(path)


class Log:
    """One line for each sleep on the battery, so that one night can be held against another."""

    def __init__(self, folder: Path | None = None):
        self.folder, self.able = Path(folder or PATH.parent), False
        self.began = self.first = self.last = None
        self.watts: list[float] = []
        self.plugged = False

    def begin(self, reading) -> None:
        self.began, self.first, self.last, self.watts, self.plugged = time.time(), reading, reading, [], False

    def hear(self, reading) -> None:
        if self.began is None or reading is None:
            return
        self.first = self.first or reading
        self.last = reading
        self.plugged = self.plugged or reading.plugged
        if time.time() - self.began > SETTLED * 2:          # once everything is off
            self.watts.append(-reading.volts * reading.current / 1e6)

    def end(self) -> str:
        """The mat woke, or is closing. What was written, or nothing."""
        began, self.began = self.began, None
        if began is None or self.first is None or not self.watts or not self.able:
            return ""
        now, mean = time.time(), sum(self.watts) / len(self.watts)
        minutes = round((now - began) / 60)
        line = (f"{datetime.fromtimestamp(began):%a %d %b %H:%M} to {datetime.fromtimestamp(now):%H:%M}   {minutes // 60} h {minutes % 60:02d} min   "
                f"{self.first.percent}% to {self.last.percent}%   " + ("charger in, so no watts" if self.plugged else f"{mean:.1f} W"))
        path = self.folder / LOG
        try:
            before = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
            self.folder.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join((before + [line])[-LINES:]) + "\n", encoding="utf-8")
        except (OSError, UnicodeError) as problem:
            print(f"sleep log: {problem}", file=sys.stderr)
        print(f"slept: {line}", file=sys.stderr)
        return line
