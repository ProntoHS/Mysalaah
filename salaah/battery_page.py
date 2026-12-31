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

import re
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


def span(t, minutes: float) -> str:
    h, m = divmod(int(minutes), 60)
    return t("battery.page.hm", h=h, m=m) if h else t("battery.page.m", m=m)


def state(t, r) -> str:
    """[t] is the mat's own translator: every word on this page is in the language of the mat (3.60)."""
    if not r.plugged:
        return t("battery.page.running")
    if r.draining:
        return t("battery.page.using_more")
    if r.status & 0x40 and r.stage in (2, 3):
        return t("battery.page.fast")
    return t(f"battery.page.stage.{r.stage}") if r.stage in range(1, 7) else t("battery.page.charger_in")


def matched(t, r) -> tuple[str, str]:
    """What the four cells say about each other, and its colour's name."""
    gap, last = max(r.cells) - min(r.cells), r.cells.index(min(r.cells)) + 1
    if r.percent < TOO_LOW_TO_JUDGE:
        return t("battery.page.unjudged", mv=gap), "soft"
    if gap <= CLOSE:
        return t("battery.page.matched", mv=gap), "green"
    if gap <= APART:
        return t("battery.page.little", mv=gap, cell=last), "amber"
    return t("battery.page.behind", cell=last, mv=gap), "brick"


def supply(run=subprocess.run) -> str:
    """The Pi's own word on the power it is getting. It remembers a dip until it is restarted."""
    try:
        said = run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=1).stdout
        bits = int(said.strip().split("=")[1], 16)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return "unknown"
    return "low" if bits & 1 else "dipped" if bits & 0x10000 else "good"


def lines(t, r, since, pi: str, now: float, keep=str) -> list[tuple[str, str, bool]]:
    """The table: a name, a value, and whether it is something to worry about. [since] is when the charger
    came out and the level then, or None. [keep] holds a figure with its unit together, left to right."""
    watts = r.volts * r.current / 1e6
    full = t("battery.page.full_about", mah=keep(f"{round(r.held * 100 / r.percent, -1):.0f}")) if r.percent >= TOO_LOW_TO_JUDGE and r.held \
        else t("battery.page.full_unknown")
    volts, amps, power = r.charger
    key = "taken" if r.plugged and r.draining else "using" if watts < 0 else "going_in"
    flow = f"{abs(watts):.1f} W" + ("" if watts < 0 or not r.plugged else f"  ({r.current / 1000:.2f} A)")
    rows = [(key, keep(flow)),
            ("voltage", keep(f"{r.volts / 1000:.2f} V")),
            ("held", keep(f"{r.held} mAh")),
            ("full", full),
            ("charger", keep(f"{volts / 1000:.1f} V, {power / 1000:.1f} W") if r.plugged else t("battery.page.unplugged")),
            ("pi_power", t(f"battery.page.power.{pi}"))]
    if since and not r.plugged:
        rows.append(("off_for", t("battery.page.off_value", time=span(t, (now - since[0]) / 60), first=since[1], now=r.percent)))
    return [(t(f"battery.page.{k}"), value, k == "pi_power" and pi in ("low", "dipped")) for k, value in rows]


class Page(QtWidgets.QWidget):
    """Drawn in one piece, and again at each reading."""

    def __init__(self, keeper):
        super().__init__()
        self.setObjectName("batteryPage")
        self.keeper, self.pi = keeper, "unknown"
        self.lowest_text = 99.0         # the smallest lettering drawn, for the tests
        self.lost_bottom = 0.0          # where the last words end when the board cannot be read

    def showEvent(self, event) -> None:
        self.pi = supply()
        if self.keeper.watch is not None:
            self.keeper.watch.closely = True
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        if self.keeper.watch is not None:
            self.keeper.watch.closely = False
        super().hideEvent(event)

    def face(self) -> str:
        """The mat's own face, but for Urdu the one that joins its letters, as on the games' panels."""
        if self.keeper.win.pack.lang == "ur":
            from .ui import Fonts
            return Fonts.arabic("noto")
        return self.font().family()

    def lettering(self) -> QtGui.QFont:
        font = QtGui.QFont(self.font())
        font.setFamily(self.face())
        return font

    def text(self, q, box, words, size, colour, bold=False, align=Qt.AlignmentFlag.AlignLeft) -> str:
        if self.keeper.win.pack.rtl:            # "45%" must not come out as "%45"
            words = re.sub(r"\d+%(?!\u2069)|\u2066\d+%\u2069", lambda m: "\u2066" + m[0].strip("\u2066\u2069") + "\u2069", words)
        font = self.lettering()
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
        return words

    def say_it_is_lost(self, p) -> None:
        u = self.u = min(self.width() / 1920, self.height() / 900)
        q = QtGui.QPainter(self)
        t = self.keeper.win.t
        q.setLayoutDirection(self.layoutDirection())
        y, wrap = 40 * u, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)
        said = (t("battery.page.lost"), t("battery.page.lost_why"), t("battery.page.lost_how"))
        for words, size, colour in zip(said, (46, 36, 36), (p.highlight if p.dark else BRICK, p.ink, p.ink)):
            font = self.lettering()
            font.setPixelSize(round(size * u))
            font.setBold(size == 46)
            q.setFont(font)
            q.setPen(QtGui.QColor(colour))
            left = 366 if self.keeper.win.pack.rtl else 54
            box = QtCore.QRectF((self.width() - 1920 * u) / 2 + left * u, y, 1500 * u, 600 * u)
            q.drawText(box, wrap, words)
            self.lost_bottom = y + q.boundingRect(box, wrap, words).height()
            y = self.lost_bottom + 44 * u
        q.end()

    def paintEvent(self, _event) -> None:
        r, p = self.keeper.now, theme.palette()
        if self.keeper.lost:
            return self.say_it_is_lost(p)
        if r is None:
            return
        u = self.u = min(self.width() / 1920, self.height() / 900)
        self.lowest_text = 99.0
        t, rtl = self.keeper.win.t, self.keeper.win.pack.rtl
        #: A figure and its unit stay in their own order inside right-to-left words.
        keep = (lambda words: f"\u2066{words}\u2069") if rtl else str
        tint = {"green": p.green, "amber": AMBER if not p.dark else "#E3A94F", "brick": BRICK if not p.dark else p.highlight, "soft": p.soft}
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        centre = Qt.AlignmentFlag.AlignHCenter
        # ARABIC AND URDU: the whole page is mirrored. Every box is given as for left to right and turned
        # over here; "left" in the words' own alignment already means the side they begin on.
        q.setLayoutDirection(self.layoutDirection())
        def R(x, y, w, h):
            return QtCore.QRectF(1920 * u - x - w if rtl else x, y, w, h)
        q.translate((self.width() - 1920 * u) / 2, 0)
        self.text(q, R(54 * u, 18 * u, 900 * u, 60 * u), t("battery.page.title"), 42 * u, p.ink, True)

        # How full it is
        low = r.draining and r.percent <= battery.LOW
        colour = QtGui.QColor(tint["brick"] if low else tint["green"])
        body = R(54 * u, 112 * u, 560 * u, 250 * u)
        q.setPen(QtGui.QPen(QtGui.QColor(p.ink), 6 * u)); q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawRoundedRect(body, 34 * u, 34 * u)
        q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(p.ink))
        nub = body.left() - 29 * u if rtl else body.right() + 9 * u
        q.drawRoundedRect(QtCore.QRectF(nub, body.center().y() - 42 * u, 20 * u, 84 * u), 7 * u, 7 * u)
        inside = body.adjusted(16 * u, 16 * u, -16 * u, -16 * u)
        path = QtGui.QPainterPath(); path.addRoundedRect(inside, 20 * u, 20 * u)
        pale = QtGui.QColor(colour); pale.setAlphaF(.32)
        full = inside.width() * r.percent / 100
        q.save(); q.setClipPath(path); q.fillRect(QtCore.QRectF(inside.right() - full if rtl else inside.x(), inside.y(), full, inside.height()), pale); q.restore()
        self.text(q, body, keep(f"{r.percent}%"), 122 * u, p.ink, True, centre)
        self.text(q, R(54 * u, 384 * u, 600 * u, 50 * u), state(t, r), 34 * u, p.ink, True)
        left = (t("battery.page.left", time=span(t, r.minutes)) if r.draining and r.minutes else
                t("battery.page.to_full", time=span(t, r.to_full)) if not r.draining and r.to_full else "")
        self.text(q, R(54 * u, 434 * u, 600 * u, 44 * u), left, 30 * u, p.soft)

        # The four cells
        self.text(q, R(54 * u, 520 * u, 600 * u, 46 * u), t("battery.page.cells"), 32 * u, p.ink, True)
        said, how = matched(t, r)
        for i, mv in enumerate(r.cells):
            y = (574 + i * 58) * u
            self.text(q, R(54 * u, y, 40 * u, 46 * u), str(i + 1), 28 * u, p.ink, True)
            bar = R(96 * u, y + 8 * u, 400 * u, 30 * u)
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(p.progress_track)); q.drawRoundedRect(bar, 15 * u, 15 * u)
            full = min(max((mv - 3000) / 1200, .04), 1)
            worst = mv == min(r.cells) and how in ("amber", "brick")
            q.setBrush(QtGui.QColor(tint["brick"] if mv <= battery.CELL_EMPTY else tint[how] if worst else tint["green"]))
            path = QtGui.QPainterPath(); path.addRoundedRect(bar, 15 * u, 15 * u)
            q.save(); q.setClipPath(path); q.drawRect(QtCore.QRectF(bar.right() - bar.width() * full if rtl else bar.x(), bar.y(), bar.width() * full, bar.height())); q.restore()
            self.text(q, R(516 * u, y, 140 * u, 46 * u), keep(f"{mv / 1000:.3f} V"), 28 * u, p.ink, True)
        self.text(q, R(54 * u, 812 * u, 760 * u, 46 * u), said, 28 * u, tint[how], True)

        # The table
        y = 112
        for name, value, worry in lines(t, r, self.keeper.since, self.pi, time.monotonic(), keep):
            self.text(q, R(800 * u, y * u, 440 * u, 72 * u), name, 30 * u, p.soft)
            self.text(q, R(1250 * u, y * u, 616 * u, 72 * u), value, 32 * u, tint["brick"] if worry else p.ink, True)
            q.setPen(QtGui.QPen(QtGui.QColor(p.faint), max(1, 1.5 * u)))
            q.drawLine(QtCore.QPointF((54 if rtl else 800) * u, (y + 80) * u), QtCore.QPointF((1120 if rtl else 1866) * u, (y + 80) * u))
            y += 88
        q.end()
