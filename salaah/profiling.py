"""A thirty-second profile of the running app, for the mat. See main.py (SALAAH_PROFILE)."""
from __future__ import annotations

import cProfile
import io
import pstats
from pathlib import Path

from .qt import QtCore


def report(profile: "cProfile.Profile", where: Path) -> Path:
    """Write the busiest functions, by time spent in each and by time including what it called."""
    out = io.StringIO()
    stats = pstats.Stats(profile, stream=out)
    out.write("== by time in the function itself ==\n")
    stats.sort_stats("tottime").print_stats(20)
    out.write("\n== by time including what it called ==\n")
    stats.sort_stats("cumulative").print_stats(20)
    where.write_text(out.getvalue(), encoding="utf-8")
    return where


def profile_for(seconds: float, where: Path | None = None):
    """Start profiling now and write the report after `seconds`. Returns the profile and the timer."""
    where = where or Path.home() / "salaah-profile.txt"
    profile = cProfile.Profile()
    profile.enable()
    timer = QtCore.QTimer()
    timer.setSingleShot(True)

    def done() -> None:
        profile.disable()
        try:
            report(profile, where)
        except OSError:
            pass

    timer.timeout.connect(done)
    timer.start(int(seconds * 1000))
    profile_for.keep = timer        # a timer nobody holds is collected before it fires
    return profile, timer
