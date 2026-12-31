"""The app saying "I am alive", for mat_watch.py to hear.

A line in a small file, in memory and not on the card, written from the screen's own thread every few
seconds. NEVER from another thread: a thread goes on writing happily behind a screen that has frozen.

Each line says how long the next may be in coming, because the app knows and the watcher does not. An
update has the screen's thread to itself for minutes, and a mat restarted half way through one is the
worst thing this could do. So starting and updating are given longer, and say so before they begin.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

NAME = "mysalaah-pulse.json"
EVERY = 5000                    # milliseconds between beats
ALLOW = {"running": 60, "starting": 240, "updating": 600, "leaving": 60}       # seconds


def where() -> Path | None:
    """The session's own folder in memory. None where there is not one: Windows, and the tests."""
    folder = os.environ.get("XDG_RUNTIME_DIR", "")
    return Path(folder) / NAME if folder and os.path.isdir(folder) and hasattr(os, "getuid") else None


class Pulse:
    def __init__(self, path: Path | None = None, now=time.monotonic):
        self.path, self.now = path, now
        self.last = ("", -1e9)
        self.timer = None

    def beat(self, doing: str = "running") -> None:
        """Never raises: nothing may stop the mat for want of saying that it is well."""
        now = self.now()
        if self.path is None or (doing == self.last[0] and now - self.last[1] < 2):
            return
        self.last = (doing, now)
        try:
            spare = self.path.with_suffix(".new")
            spare.write_text(json.dumps({"pid": os.getpid(), "beat": now, "doing": doing, "allow": ALLOW[doing]}))
            os.replace(spare, self.path)
        except OSError:
            pass

    def start(self, window) -> None:
        """From here on by itself, on the thread the screens are drawn by."""
        from .qt import QtCore
        self.timer = QtCore.QTimer(window)
        self.timer.setInterval(EVERY)
        self.timer.timeout.connect(lambda: self.beat("updating" if window.updating else "running"))
        self.timer.start()
        self.beat()

    def leave(self) -> None:
        """The app is closing because it was asked to."""
        if self.timer is not None:
            self.timer.stop()
        self.beat("leaving")

    def gone(self) -> None:
        try:
            if self.path is not None:
                self.path.unlink(missing_ok=True)
        except OSError:
            pass
