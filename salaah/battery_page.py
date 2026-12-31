"""Settings, Battery: everything the board says, for whoever is building or looking after the mat.

Harry, 30 December 2026: "a battery monitoring button somewhere in settings ... full details of charge
cells level & health (i may disable this button later, good to check levels during prototype & use)".

TO TAKE THE ROW OUT OF SETTINGS, make SHOWN False. The level in the strip and the boxes are not touched.

IN ENGLISH ONLY, on purpose: it is a page of volts, and it may not stay. If it does, its words go into the
packs like any others.

THE BOARD HAS NO FIGURE FOR HEALTH, so none is made up. What shows a battery ageing is here instead: how
far apart the four cells are, and how much a full charge holds, which is worked out from what is held now.
"""
from __future__ import annotations

import subprocess
import time

from . import battery, theme
from .qt import QtCore, QtGui, QtWidgets, Qt

SHOWN = True

BRICK, AMBER = "#B4443A", "#B9791F"
#: Millivolts between the best cell and the worst. Mine, and common practice rather than Waveshare's.
CLOSE, APART = 50, 100
#: Under this the cells spread by themselves, and what a full charge holds cannot be told.
TOO_LOW_TO_JUDGE = 20
STAGES = {1: "Charging gently", 2: "Charging", 3: "Charging, nearly full", 4: "Waiting to charge", 5: "Full",
          6: "Charging stopped: it took too long"}


def span(minutes: float) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def state(r) -> str:
    if not r.plugged:
        return "Running on the battery"
    if r.draining:
        return "Charger in, but the mat is using more"
    return "Charging fast" if r.status & 0x40 and r.stage in (2, 3) else STAGES.get(r.stage, "Charger in")


def matched(r) -> tuple[str, str]:
    """What the four cells say about each other, and its colour's name."""
    gap, last = max(r.cells) - min(r.cells), r.cells.index(min(r.cells)) + 1
    if r.percent < TOO_LOW_TO_JUDGE:
        return f"{gap} mV apart. Look again when it is charged.", "soft"
    if gap <= CLOSE:
        return f"Well matched: {gap} mV apart", "green"
    if gap <= APART:
        return f"A little apart: {gap} mV. Cell {last} is lowest.", "amber"
    return f"Cell {last} is behind the others: {gap} mV apart", "brick"


def supply(run=subprocess.run) -> str:
    """The Pi's own word on the power it is getting. It remembers a dip until it is restarted."""
    try:
        said = run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=1).stdout
        bits = int(said.strip().split("=")[1], 16)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return "Not known"
    return "Too low now" if bits & 1 else "Has dipped since it started" if bits & 0x10000 else "Good"


def lines(r, since, pi: str, now: float) -> list[tuple[str, str]]:
    """The table. [since] is when the charger came out and the level then, or None."""
    watts = r.volts * r.current / 1e6
    full = f"About {round(r.held * 100 / r.percent, -1):.0f} mAh" if r.percent >= TOO_LOW_TO_JUDGE and r.held else "Not known at this level"
    volts, amps, power = r.charger
    out = [("The mat is using" if watts < 0 else "Going into the battery", f"{abs(watts):.1f} W" + ("" if watts < 0 or not r.plugged else f"  ({r.current / 1000:.2f} A)")),
           ("Battery voltage", f"{r.volts / 1000:.2f} V"),
           ("Held now", f"{r.held} mAh"),
           ("A full charge holds", full),
           ("Charger", f"{volts / 1000:.1f} V, {power / 1000:.1f} W" if r.plugged else "Not plugged in"),
           ("Power reaching the Pi", pi)]
    if r.plugged and r.draining:
        out[0] = ("Taken from the battery", f"{abs(watts):.1f} W")
    if since and not r.plugged:
        out.append(("Off the charger for", f"{span((now - since[0]) / 60)}, from {since[1]}% to {r.percent}%"))
    return out


class Page(QtWidgets.QWidget):
    """Drawn in one piece, and again at each reading."""

    def __init__(self, keeper):
        super().__init__()
        self.setObjectName("batteryPage")
        self.keeper, self.pi = keeper, "Not known"
        self.lowest_text = 99.0         # the smallest lettering drawn, for the tests

    def showEvent(self, event) -> None:
        self.pi = supply()
        if self.keeper.watch is not None:
            self.keeper.watch.closely = True
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        if self.keeper.watch is not None:
            self.keeper.watch.closely = False
        super().hideEvent(event)

    def text(self, q, box, words, size, colour, bold=False, align=Qt.AlignmentFlag.AlignLeft) -> None:
        font = QtGui.QFont(self.font())
        font.setBold(bold)
        while True:
            font.setPixelSize(max(8, round(size)))
            if size < 12 or QtGui.QFontMetricsF(font).horizontalAdvance(words) <= box.width():
                break
            size *= .96
        self.lowest_text = min(self.lowest_text, size / self.u)
        q.setFont(font)
        q.setPen(QtGui.QColor(colour))
        q.drawText(box, int(align | Qt.AlignmentFlag.AlignVCenter), words)

    LOST = ("The battery cannot be read",
            "The battery board has stopped answering, so there is no low-battery warning and the mat will not "
            "turn itself off when it runs low. Keep the charger in.",
            "To bring it back: turn the mat off from the red button on the screen, unplug the charger, and turn the "
            "battery board off at its own switch for 30 seconds. Then turn it on and plug the charger in.")

    def say_it_is_lost(self, p) -> None:
        u = self.u = min(self.width() / 1920, self.height() / 900)
        q = QtGui.QPainter(self)
        y, wrap = 40 * u, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)
        for words, size, colour in zip(self.LOST, (46, 36, 36), (p.highlight if p.dark else BRICK, p.ink, p.ink)):
            font = QtGui.QFont(self.font())
            font.setPixelSize(round(size * u))
            font.setBold(size == 46)
            q.setFont(font)
            q.setPen(QtGui.QColor(colour))
            box = QtCore.QRectF((self.width() - 1920 * u) / 2 + 54 * u, y, 1500 * u, 600 * u)
            q.drawText(box, wrap, words)
            y += q.boundingRect(box, wrap, words).height() + 44 * u
        q.end()

    def paintEvent(self, _event) -> None:
        r, p = self.keeper.now, theme.palette()
        if self.keeper.lost:
            return self.say_it_is_lost(p)
        if r is None:
            return
        u = self.u = min(self.width() / 1920, self.height() / 900)
        self.lowest_text = 99.0
        tint = {"green": p.green, "amber": AMBER if not p.dark else "#E3A94F", "brick": BRICK if not p.dark else p.highlight, "soft": p.soft}
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        R, centre = QtCore.QRectF, Qt.AlignmentFlag.AlignHCenter
        q.translate((self.width() - 1920 * u) / 2, 0)
        self.text(q, R(54 * u, 18 * u, 900 * u, 60 * u), "Battery", 42 * u, p.ink, True)

        # How full it is
        low = r.draining and r.percent <= battery.LOW
        colour = QtGui.QColor(tint["brick"] if low else tint["green"])
        body = R(54 * u, 112 * u, 560 * u, 250 * u)
        q.setPen(QtGui.QPen(QtGui.QColor(p.ink), 6 * u)); q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawRoundedRect(body, 34 * u, 34 * u)
        q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(p.ink))
        q.drawRoundedRect(R(body.right() + 9 * u, body.center().y() - 42 * u, 20 * u, 84 * u), 7 * u, 7 * u)
        inside = body.adjusted(16 * u, 16 * u, -16 * u, -16 * u)
        path = QtGui.QPainterPath(); path.addRoundedRect(inside, 20 * u, 20 * u)
        pale = QtGui.QColor(colour); pale.setAlphaF(.32)
        q.save(); q.setClipPath(path); q.fillRect(R(inside.x(), inside.y(), inside.width() * r.percent / 100, inside.height()), pale); q.restore()
        self.text(q, body, f"{r.percent}%", 122 * u, p.ink, True, centre)
        self.text(q, R(54 * u, 384 * u, 600 * u, 50 * u), state(r), 34 * u, p.ink, True)
        left = (f"About {span(r.minutes)} left" if r.draining and r.minutes else
                f"Full in about {span(r.to_full)}" if not r.draining and r.to_full else "")
        self.text(q, R(54 * u, 434 * u, 600 * u, 44 * u), left, 30 * u, p.soft)

        # The four cells
        self.text(q, R(54 * u, 520 * u, 600 * u, 46 * u), "The four cells", 32 * u, p.ink, True)
        said, how = matched(r)
        for i, mv in enumerate(r.cells):
            y = (574 + i * 58) * u
            self.text(q, R(54 * u, y, 40 * u, 46 * u), str(i + 1), 28 * u, p.ink, True)
            bar = R(96 * u, y + 8 * u, 400 * u, 30 * u)
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(p.progress_track)); q.drawRoundedRect(bar, 15 * u, 15 * u)
            full = min(max((mv - 3000) / 1200, .04), 1)
            worst = mv == min(r.cells) and how in ("amber", "brick")
            q.setBrush(QtGui.QColor(tint["brick"] if mv <= battery.CELL_EMPTY else tint[how] if worst else tint["green"]))
            path = QtGui.QPainterPath(); path.addRoundedRect(bar, 15 * u, 15 * u)
            q.save(); q.setClipPath(path); q.drawRect(R(bar.x(), bar.y(), bar.width() * full, bar.height())); q.restore()
            self.text(q, R(516 * u, y, 140 * u, 46 * u), f"{mv / 1000:.3f} V", 28 * u, p.ink, True)
        self.text(q, R(54 * u, 812 * u, 760 * u, 46 * u), said, 28 * u, tint[how], True)

        # The table
        y = 112
        for name, value in lines(r, self.keeper.since, self.pi, time.monotonic()):
            worry = name == "Power reaching the Pi" and value not in ("Good", "Not known")
            self.text(q, R(800 * u, y * u, 440 * u, 72 * u), name, 30 * u, p.soft)
            self.text(q, R(1250 * u, y * u, 616 * u, 72 * u), value, 32 * u, tint["brick"] if worry else p.ink, True)
            q.setPen(QtGui.QPen(QtGui.QColor(p.faint), max(1, 1.5 * u)))
            q.drawLine(QtCore.QPointF(800 * u, (y + 80) * u), QtCore.QPointF(1866 * u, (y + 80) * u))
            y += 88
        q.end()
