#!/usr/bin/env python3
"""The mat's watcher: brings back a frozen mat with nobody opening the case.

    sudo python3 salaah/mat_watch.py --install      once on each mat
    sudo python3 salaah/mat_watch.py --remove       takes all of it away again
    python3 salaah/mat_watch.py --status            what it is doing, and what it has done

It is a service of its own, run by root from a COPY in /usr/local/lib/mysalaah, so that a frozen, broken
or half-installed app cannot take it down. It uses nothing but Python itself and imports nothing of ours.

    the app stops answering      it is closed, and run.sh starts it again
    button held for 10 seconds   the same
    still held at 20 seconds     the Pi is restarted

The button's quick press and its two-second hold belong to the app and are not touched. This only LOOKS
at GPIO 3, as the app does, so the two do not get in each other's way, nor in the battery's, whose bus the
pin is too. GPIO 17 is not looked at: nothing holds that pin up while the app is not running, so an app
being restarted would look like somebody leaning on the button.

A Pi that freezes altogether is the Pi's own watchdog's business. Raspberry Pi OS has that switched on.
"""
from __future__ import annotations

import glob
import json
import mmap
import os
import shutil
import signal
import struct
import subprocess
import sys
import time

VERSION = 1
PIN = 3
APP_AT, PI_AT = 10.0, 20.0              # seconds the button is held
STEP = 0.1                              # seconds between looks
LOOK_AT_APP, LOOK_AT_TOUCH = 2.0, 30.0
MOST_ALLOWED = 1200.0                   # seconds; whatever the app asks for
FEW = 3                                 # frozen apps closed in WHILE before it leaves the app alone
WHILE = 600.0
STILL_THERE = 10.0                      # seconds a closed app may take to go
REBOOTS_AN_HOUR = 2                     # of the watcher's own accord; the button is not counted

HOME = "/usr/local/lib/mysalaah/mat_watch.py"
UNIT = "/etc/systemd/system/mysalaah-watch.service"
LOG = "/var/log/mysalaah-watch.log"
KEEP = 300                              # lines
STATE = "/var/lib/mysalaah-watch"
SERVICE = f"""[Unit]
Description=MySalaah: restarts a frozen mat
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/python3 -I {HOME}
Restart=always
RestartSec=5
OOMScoreAdjust=-900
Nice=-5
StateDirectory=mysalaah-watch

[Install]
WantedBy=multi-user.target
"""


# ---- what it can see and do on a real mat ----

class Mat:
    def __init__(self):
        self.level = self._pin()

    @staticmethod
    def now() -> float:
        return time.monotonic()

    @staticmethod
    def _pin():
        """A function giving whether the button is down, or None on a mat where it is not to be looked at."""
        try:
            with open("/proc/device-tree/model", encoding="utf-8", errors="replace") as f:
                model = f.read()
            if not any(k in model for k in ("Pi 3", "Pi 4", "Module 3", "Module 4")):
                return None
            try:
                with open("/etc/mysalaah/carrier.json", encoding="utf-8") as f:
                    if json.load(f).get("watch_pin_3") is False:
                        return None
            except (OSError, ValueError, AttributeError):
                pass
            line = os.open("/dev/gpiomem", os.O_RDONLY | os.O_SYNC)
            try:
                page = mmap.mmap(line, 4096, mmap.MAP_SHARED, mmap.PROT_READ)
            finally:
                os.close(line)
        except OSError:
            return None
        return lambda: not struct.unpack_from("<I", page, 0x34)[0] & 1 << PIN

    def down(self) -> bool:
        return self.level is not None and self.level()

    def pulse(self) -> dict | None:
        """The app's last word, if the app that said it is still here."""
        for path in glob.glob("/run/user/*/mysalaah-pulse.json"):
            try:
                line = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(line) as f:
                    owner, said = os.fstat(f.fileno()).st_uid, json.loads(f.read(1000))
                said = {"pid": int(said["pid"]), "beat": float(said["beat"]), "doing": str(said["doing"]),
                        "allow": min(max(float(said["allow"]), 30.0), MOST_ALLOWED)}
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if self.is_the_app(said["pid"], owner):
                return said
        return None

    @staticmethod
    def is_the_app(pid: int, owner: int | None = None) -> bool:
        """The file is the app's to write, so what it says is checked before anything is closed for it."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                words = f.read().split(b"\0")
            with open(f"/proc/{pid}/stat", "rb") as f:
                gone = f.read().rsplit(b")", 1)[1].split()[0] in (b"Z", b"X")
            return (not gone and b"-m" in words and words[words.index(b"-m") + 1] == b"salaah"
                    and (owner is None or os.stat(f"/proc/{pid}").st_uid == owner))
        except (OSError, IndexError):
            return False

    def app(self) -> int | None:
        said = self.pulse()
        if said:
            return said["pid"]
        return next((int(p) for p in os.listdir("/proc") if p.isdigit() and self.is_the_app(int(p))), None)

    @staticmethod
    def close(pid: int) -> None:
        # KILL and nothing gentler. A frozen app does not hear a polite request, and one that did would
        # leave with "closed on purpose", which is the one thing run.sh does not start it again after.
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass

    @staticmethod
    def _run(*words) -> str:
        try:
            return subprocess.run(words, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    def going_down(self) -> bool:
        return self._run("systemctl", "is-system-running") == "stopping"

    def reboot(self) -> None:
        self._run("systemctl", "--no-block", "reboot")

    def blink(self) -> None:
        for _ in range(3):
            for level in ("dl", "dh"):
                self._run("pinctrl", "set", "27", "op", level)
                time.sleep(0.12)

    def supply(self) -> str:
        return self._run("vcgencmd", "get_throttled") or "supply not known"

    @staticmethod
    def touch() -> set[str]:
        """The touchscreens plugged in: USB, and marked as something you put a finger on."""
        found = set()
        try:
            with open("/proc/bus/input/devices", encoding="utf-8", errors="replace") as f:
                for block in f.read().split("\n\n"):
                    said = dict(line[3:].split("=", 1) for line in block.splitlines()
                                if line[:3] in ("N: ", "B: ") and "=" in line)
                    if "Bus=0003" in block and int(said.get("PROP", "0"), 16) & 2:
                        found.add(said.get("Name", "?").strip('"'))
        except (OSError, ValueError):
            pass
        return found

    @staticmethod
    def note(what: str) -> None:
        """The time and the cause, and nothing about anybody."""
        print(what, flush=True)
        try:
            try:
                with open(LOG, encoding="utf-8") as f:
                    old = f.read().splitlines()[-(KEEP - 1):]
            except OSError:
                old = []
            with open(LOG + ".new", "w", encoding="utf-8") as f:
                f.write("\n".join([*old, f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {what}"]) + "\n")
            os.replace(LOG + ".new", LOG)
        except OSError:
            pass

    @staticmethod
    def may_reboot() -> bool:
        """Of its own accord, no more than twice an hour, however many starts that is."""
        path, now = os.path.join(STATE, "reboots.json"), time.time()
        try:
            with open(path, encoding="utf-8") as f:
                past = [t for t in json.load(f) if 0 <= now - t < 3600]
        except (OSError, ValueError, TypeError):
            past = []
        if len(past) >= REBOOTS_AN_HOUR:
            return False
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump([*past, now], f)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            return False                # what it cannot count it does not do
        return True


# ---- what it decides ----

class Watcher:
    def __init__(self, mat):
        self.mat = mat
        self.since = None               # when this press began
        self.ups = 0
        self.done = 0                   # 1 once the app has been restarted by this press, 2 the Pi
        #: Down already when watching began: a cushion on the button, or a wire that has come off. It has
        #: to come up before it counts, or a mat could restart itself for ever.
        self.leaning = mat.down()
        self.closing = None             # (pid, when) of a frozen app that was closed
        self.closed: list[float] = []
        self.gave_up = False
        self.well_since = None          # since when the app has been answering without a break
        self.next_app = self.next_touch = mat.now()
        self.touches = None
        if self.leaning:
            mat.note("the button was already down at the start, so it is ignored until it comes up")

    def step(self) -> None:
        now = self.mat.now()
        self.button(now)
        if now >= self.next_app:
            self.next_app = now + LOOK_AT_APP
            self.app(now)
        if now >= self.next_touch:
            self.next_touch = now + LOOK_AT_TOUCH
            self.screens()

    def updating(self, now: float) -> bool:
        said = self.mat.pulse()
        return bool(said and said["doing"] == "updating" and now - said["beat"] <= said["allow"])

    def button(self, now: float) -> None:
        if not self.mat.down():
            self.ups += 1
            if self.ups >= 2:           # one look alone may have caught the battery's bus
                self.since, self.done, self.leaning = None, 0, False
            return
        self.ups = 0
        if self.leaning:
            return
        if self.since is None:
            self.since = now
        held = now - self.since
        if self.done == 0 and held >= APP_AT:
            self.done = 1
            if self.updating(now):
                self.done = 2           # and the Pi is left alone for the rest of this press too
                return self.mat.note("button held for 10 seconds during an update: left alone")
            pid = self.mat.app()
            self.mat.note("button held for 10 seconds: " + ("restarting the app" if pid else "the app is not running"))
            if pid:
                self.mat.close(pid)
            self.closed, self.gave_up = [], False
            self.mat.blink()
        elif self.done == 1 and held >= PI_AT:
            self.done = 2
            self.mat.note("button held for 20 seconds: restarting the Pi")
            self.mat.blink()
            self.mat.reboot()

    def answering(self, now: float) -> None:
        """Leaving a frozen app alone is not for ever: once it has answered for WHILE without a break,
        the next freeze is closed like the first."""
        said = self.mat.pulse()
        if said is None or now - said["beat"] > said["allow"]:
            self.well_since = None
            return
        if self.well_since is None:
            self.well_since = now
        if self.gave_up and now - self.well_since >= WHILE:
            self.gave_up, self.closed = False, []
            self.mat.note("the app has been answering for ten minutes: watching it again")

    def app(self, now: float) -> None:
        self.answering(now)
        if self.closing:
            pid, when = self.closing
            if not self.mat.is_the_app(pid):
                self.closing = None
            elif now - when >= STILL_THERE:
                self.closing = None
                if self.mat.going_down():
                    return
                self.gave_up = True             # said once; a finger on the button still works
                if self.mat.may_reboot():
                    self.mat.note("the frozen app would not close: restarting the Pi")
                    self.mat.reboot()
                else:
                    self.mat.note("the frozen app would not close, and the Pi has been restarted enough: waiting")
            return
        said = self.mat.pulse()
        if said is None or self.gave_up or now - said["beat"] <= said["allow"]:
            return
        if self.mat.going_down():
            return
        quiet = f"no answer from the app for {now - said['beat']:.0f} seconds ({said['doing']})"
        self.closed = [t for t in self.closed if now - t < WHILE]
        if len(self.closed) >= FEW:
            self.gave_up = True
            return self.mat.note(f"{quiet}: closed {FEW} times already, so it is left. Holding the button still works")
        self.closed.append(now)
        self.mat.note(f"{quiet}: restarting it. {self.mat.supply()}")
        self.mat.close(said["pid"])
        self.closing = (said["pid"], now)

    def screens(self) -> None:
        """Lost touch is another fault, and only written down."""
        now = self.mat.touch()
        if self.touches is not None and now != self.touches:
            for name in sorted(self.touches - now):
                self.mat.note(f"touch lost: {name}. {self.mat.supply()}")
            for name in sorted(now - self.touches):
                self.mat.note(f"touch back: {name}")
        self.touches = now


# ---- the service ----

def run() -> int:
    mat = Mat()
    mark = os.path.join(STATE, "running")
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as f:
            boot = f.read().strip()
        if os.path.exists(mark):
            with open(mark, encoding="utf-8") as f:
                if f.read().strip() != boot:
                    mat.note("the Pi stopped last time without shutting down: the power went, or its own watchdog restarted it")
        with open(mark, "w", encoding="utf-8") as f:
            f.write(boot)
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass
    over = []
    for asked in (signal.SIGTERM, signal.SIGINT):
        signal.signal(asked, lambda *_: over.append(1))
    print(f"watching. The button is {'watched' if mat.level else 'NOT watched'}", flush=True)
    watcher = Watcher(mat)
    while not over:
        watcher.step()
        time.sleep(STEP)
    try:
        os.unlink(mark)
    except OSError:
        pass
    return 0


def install() -> int:
    os.makedirs(os.path.dirname(HOME), exist_ok=True)
    if os.path.realpath(__file__) != HOME:
        shutil.copyfile(os.path.realpath(__file__), HOME)
    os.chmod(HOME, 0o755)
    with open(UNIT, "w", encoding="utf-8") as f:
        f.write(SERVICE)
    for words in (("daemon-reload",), ("enable", "mysalaah-watch"), ("restart", "mysalaah-watch")):
        if subprocess.run(["systemctl", *words]).returncode:
            print("systemctl would not: nothing is being watched", file=sys.stderr)
            return 1
    time.sleep(2)
    return status()


def remove() -> int:
    subprocess.run(["systemctl", "disable", "--now", "mysalaah-watch"])
    for path in (UNIT, HOME, LOG):
        if os.path.exists(path):
            os.unlink(path)
    shutil.rmtree(STATE, ignore_errors=True)
    subprocess.run(["systemctl", "daemon-reload"])
    print("The watcher is gone.")
    return 0


def status() -> int:
    on = subprocess.run(["systemctl", "is-active", "mysalaah-watch"], capture_output=True, text=True).stdout.strip()
    mat = Mat()
    said = mat.pulse() if on == "active" else None
    print(f"watcher {VERSION}: {on or 'not installed'}")
    print("button:  " + ("watched on pin 5" if mat.level else "not watched on this mat"))
    print("app:     " + (f"answering, {mat.now() - said['beat']:.0f} seconds ago" if said else
                         "running, but it does not say so" if mat.app() else "not running"))
    try:
        with open(LOG, encoding="utf-8") as f:
            print("\nLast things written down:\n" + "\n".join(f.read().splitlines()[-10:]))
    except OSError:
        print("\nNothing written down yet.")
    return 0 if on == "active" else 1


def main(words: list[str]) -> int:
    if words == ["--status"]:
        return status()
    if words not in ([], ["--install"], ["--remove"]):
        print(__doc__)
        return 2
    if os.geteuid() != 0:
        print("This needs sudo in front of it.", file=sys.stderr)
        return 2
    return {(): run, ("--install",): install, ("--remove",): remove}[tuple(words)]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
