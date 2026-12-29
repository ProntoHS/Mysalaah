"""The short noises the games make (3.27): a paddle, a shot, a right letter, a wrong one, the end.

Harry, 23 December 2026: "in star rally, can i have sound effects? ... in light the letters, a
shooting sound when laser is fire and a sound when an object is hit but wrong letter and another
sound for correct letter."

Each one is its own short-lived player, started and not waited for, so a game never stops to make
a noise. They are silent when the Settings switch is off, when the volume bar reads silent, while
the call to prayer is up and while the mat is asleep.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

from . import audio

NAMES = ("paddle", "finish", "laser", "right", "wrong", "tile", "collect", "jingle")
#: The sounds that end a game, and how long each lasts, so the spoken praise can follow one
#: instead of talking over it. "jingle" is the three-second one (3.28).
ENDINGS = {"finish": 1.0, "jingle": 3.0}
#: Never more than this many at once, however fast the fire button is pressed.
AT_ONCE = 6

#: Quickest to start first. A volume of 0-100 goes in as each one likes it.
PLAYERS = {
    "pw-play": lambda f, v: ["pw-play", f"--volume={v / 100:.2f}", str(f)],
    "paplay": lambda f, v: ["paplay", f"--volume={int(65536 * v / 100)}", str(f)],
    "ffplay": lambda f, v: ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                            "-volume", str(v), str(f)],
}


def find_player() -> str | None:
    return next((name for name in PLAYERS if shutil.which(name)), None)


class Effects:
    def __init__(self, window, assets: Path, player: str | None = None):
        self.win = window
        self.folder = Path(assets) / "sfx"
        self.player = player or find_player()
        self.running: list = []
        self.voice = None
        self.finish_over = 0.0

    def arm(self) -> None:
        """Asked as a game comes up, not at every hit: putting the level on the output is a
        command the screen would have to wait for."""
        if audio.THE_OUTPUT is not None:
            audio.THE_OUTPUT.again()

    @property
    def allowed(self) -> bool:
        s = self.win.settings
        return bool(s.game_sounds and s.recitation and s.volume > audio.MIN_VOLUME
                    and getattr(self.win, "call_box", None) is None
                    and not getattr(self.win, "asleep", False))

    def play(self, name: str) -> bool:
        if not self.sound(self.folder / f"{name}.wav", name in ENDINGS):
            return False
        if name in ENDINGS:
            self.finish_over = time.monotonic() + ENDINGS[name]
        return True

    def say(self, path: Path) -> bool:
        """A recorded word (3.53). It takes the place of the one before it: two are never heard at once."""
        self.hush()
        if not self.sound(path, True):
            return False
        self.voice = self.running[-1]
        return True

    def hush(self) -> None:
        if self.voice is not None and self.voice.poll() is None:
            self.voice.terminate()
        self.voice = None

    def sound(self, path: Path, always: bool = False) -> bool:
        if not self.allowed or self.player is None or not path.is_file():
            return False
        self.running = [p for p in self.running if p.poll() is None]
        # The end of a game is always heard; anything else gives way when there are too many.
        if len(self.running) >= AT_ONCE and not always:
            return False
        out = audio.THE_OUTPUT
        level = audio.MAX_VOLUME if out is not None and out.carrying else self.win.settings.volume
        try:
            self.running.append(subprocess.Popen(
                PLAYERS[self.player](path, level), stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL))
        except OSError:
            return False
        return True

    def stop(self) -> None:
        for p in self.running:
            if p.poll() is None:
                p.terminate()
        self.running = []
        self.finish_over = 0.0

    def wait_for_finish(self) -> int:
        """Milliseconds until the end-of-game sound is over. 0 if there was none."""
        return max(0, int((self.finish_over - time.monotonic()) * 1000))
