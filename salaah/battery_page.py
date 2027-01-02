"""The battery page, behind a finger on the battery in the strip: how full it is, the four cells, what the mat is
using, and Normal or Saver.

Harry, 30 December 2026: "a battery monitoring button somewhere in settings ... full details of charge cells level
& health"; and on the 31st, "there's a lot of information that is not relevant for user", so what is held, what a
full charge holds and how long it has been off the charger went, and the cells became batteries with their volts
inside them.

TO TAKE THE PAGE OUT, make SHOWN False: a finger on the battery then says how long is left, in a box.

THE BOARD HAS NO FIGURE FOR HEALTH, so none is made up. Four cells that agree need no words; one that falls behind
the others changes colour, and a line under them says which.
"""
from __future__ import annotations

import re
import subprocess

from . import battery, theme
from .qt import QtCore, QtGui, QtWidgets, Qt

SHOWN = True

BRICK, AMBER = "#B4443A", "#B9791F"
#: Millivolts between the best cell and the worst. Mine, and common practice rather than Waveshare's.
CLOSE, APART = 50, 100
#: Under this the cells spread by themselves, and what a full charge holds cannot be told.
TOO_LOW_TO_JUDGE = 20


#: A figure and its unit, already held together or not.
UNIT = re.compile("\u2066?(\\d+(?:\\.\\d+)?(?:%| ?(?:mV|V|W)(?![A-Za-z])))\u2069?")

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
    """What there is to say about the four cells, if anything, and its colour's name."""
    gap, last = max(r.cells) - min(r.cells), r.cells.index(min(r.cells)) + 1
    if r.percent < TOO_LOW_TO_JUDGE or gap <= CLOSE:
        return "", "green"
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


def lines(t, r, pi: str, keep=str) -> list[tuple[str, str, bool]]:
    """The table: a name, a value, and whether it is something to worry about. [keep] holds a figure with its
    unit together, left to right."""
    watts = r.volts * r.current / 1e6
    volts, amps, power = r.charger
    key = "taken" if r.plugged and r.draining else "using" if watts < 0 else "going_in"
    flow = f"{abs(watts):.1f} W" + ("" if watts < 0 or not r.plugged else f"  ({r.current / 1000:.2f} A)")
    rows = [(key, keep(flow)),
            ("voltage", keep(f"{r.volts / 1000:.2f} V")),
            ("charger", keep(f"{volts / 1000:.1f} V, {power / 1000:.1f} W") if r.plugged else t("battery.page.unplugged")),
            ("pi_power", t(f"battery.page.power.{pi}"))]
    return [(t(f"battery.page.{k}"), value, k == "pi_power" and pi in ("low", "dipped")) for k, value in rows]


class Page(QtWidgets.QWidget):
    """Drawn in one piece, and again at each reading."""

    def __init__(self, keeper):
        super().__init__()
        self.setObjectName("batteryPage")
        self.keeper, self.pi = keeper, "unknown"
        self.lowest_text = 99.0         # the smallest lettering drawn, for the tests
        self.lost_bottom = 0.0          # where the last words end when the board cannot be read
        t = keeper.win.t
        self.modes = QtWidgets.QWidget(self)
        row = keeper.win.pills([(False, t("battery.page.normal")), (True, t("battery.page.saver"))], keeper.win.saver.on,
                               keeper.win.saver.choose)
        row.setContentsMargins(0, 0, 0, 0)
        self.modes.setLayout(row)
        self.square_the_keys()
        self.see_which_is_on()

    def square_the_keys(self) -> None:
        """Normal and Saver as two squares with bigger lettering (3.64). A square is as wide as the longer word
        needs, so the two are the same size in every language."""
        px = self.keeper.win.px
        self.keys = keys = self.modes.findChildren(QtWidgets.QPushButton)
        for key in keys:
            key.setProperty("square", "true")
            key.style().unpolish(key)
            key.ensurePolished()
        side = max([px(150)] + [key.fontMetrics().horizontalAdvance(key.text()) + px(28) for key in keys])
        for key in keys:
            key.setFixedSize(side, side)

    def outlines(self) -> list:
        """The colour each battery on the page is drawn in, the big one first: the battery on the top strip's own
        colours (3.64), except that a cell that is not well keeps its warning."""
        r, p = self.keeper.now, theme.palette()
        brick = p.highlight if p.dark else BRICK
        low = r.draining and r.percent <= battery.LOW
        plain = p.green if not r.draining else p.ink
        how = matched(self.keeper.win.t, r)[1]
        drawn = [brick if low else plain]
        for mv in r.cells:
            worst = mv == min(r.cells) and how in ("amber", "brick")
            drawn.append(brick if mv <= battery.CELL_EMPTY or (worst and how == "brick")
                         else (AMBER if not p.dark else "#E3A94F") if worst else plain)
        return [QtGui.QColor(c) for c in drawn]

    def see_which_is_on(self) -> None:
        """Normal or Saver, which can change by itself while the page is open."""
        for saver, key in zip((False, True), self.modes.findChildren(QtWidgets.QPushButton)):
            key.setChecked(saver == self.keeper.win.saver.on)
        self.modes.setVisible(self.keeper.now is not None and not self.keeper.lost)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        u = min(self.width() / 1920, self.height() / 900)
        self.square_the_keys()          # here, where the page is in the window and wears the mat's own styles
        tall, wide = self.modes.sizeHint().height(), round(700 * u)
        left = 1920 * u - 54 * u - wide if self.keeper.win.pack.rtl else 54 * u
        self.modes.setGeometry(round((self.width() - 1920 * u) / 2 + left), round(694 * u), wide, tall)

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
        if self.keeper.win.pack.rtl:            # "45%" must not come out as "%45", nor "200 mV" as "mV 200"
            words = UNIT.sub(lambda m: "\u2066" + m[1] + "\u2069", words)
        font = self.lettering()
        if not re.search("[\u0600-\u06ff]", words):       # figures alone: the Urdu face drops their point below the line
            font.setFamily(self.font().family())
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

        def standing(box, share, colour):
            """A battery standing up, drawn as the one on the top strip is: outline, cap and a pale fill all in
            [colour]. Its inside is given back."""
            pen = 6 * u if box.width() > 240 * u else 5 * u
            nub = QtCore.QRectF(box.center().x() - box.width() * .2, box.y(), box.width() * .4, box.width() * .08)
            body = QtCore.QRectF(box.x(), nub.bottom() + 5 * u, box.width(), box.bottom() - nub.bottom() - 5 * u)
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(colour); q.drawRoundedRect(nub, 6 * u, 6 * u)
            q.setPen(QtGui.QPen(colour, pen)); q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawRoundedRect(body, box.width() * .13, box.width() * .13)
            inside = body.adjusted(pen * 2, pen * 2, -pen * 2, -pen * 2)
            path = QtGui.QPainterPath(); path.addRoundedRect(inside, box.width() * .08, box.width() * .08)
            pale = QtGui.QColor(colour); pale.setAlphaF(.34)
            high = inside.height() * share
            q.save(); q.setClipPath(path); q.fillRect(QtCore.QRectF(inside.x(), inside.bottom() - high, inside.width(), high), pale); q.restore()
            return inside

        # How full it is
        drawn = self.outlines()
        inside = standing(R(54 * u, 104 * u, 290 * u, 400 * u), r.percent / 100, drawn[0])
        self.text(q, inside, keep(f"{r.percent}%"), 104 * u, p.ink, True, centre)
        self.text(q, R(54 * u, 526 * u, 660 * u, 50 * u), state(t, r), 34 * u, p.ink, True)
        left = (t("battery.page.left", time=span(t, r.minutes)) if r.draining and r.minutes else
                t("battery.page.to_full", time=span(t, r.to_full)) if not r.draining and r.to_full else "")
        self.text(q, R(54 * u, 576 * u, 660 * u, 44 * u), left, 30 * u, p.soft)

        # Normal or Saver: the keys are the mat's own, and stand between these words and those
        said = t("battery.page.saver_does" if self.keeper.win.saver.on else "battery.page.saver_when")
        below = (self.modes.geometry().bottom() + 14 * u) if self.modes.height() else 790 * u
        self.text(q, R(54 * u, below, 700 * u, 44 * u), said, 28 * u, p.soft)

        # The four cells, each with its own volts inside
        self.text(q, R(810 * u, 18 * u, 900 * u, 60 * u), t("battery.page.cells"), 34 * u, p.ink, True)
        said, how = matched(t, r)
        for i, mv in enumerate(r.cells):
            worst = mv == min(r.cells) and how in ("amber", "brick")
            colour = tint["brick"] if mv <= battery.CELL_EMPTY else tint[how] if worst else tint["soft"]
            box = R((810 + i * 288) * u, 104 * u, 190 * u, 270 * u)
            inside = standing(box, min(max((mv - 3000) / 1200, .04), 1), drawn[i + 1])
            self.text(q, inside.adjusted(0, 0, 0, -inside.height() * .22), f"{mv / 1000:.2f}", 60 * u, p.ink, True, centre)
            self.text(q, inside.adjusted(0, inside.height() * .5, 0, 0), "V", 34 * u, p.ink, True, centre)
            self.text(q, QtCore.QRectF(box.x(), box.bottom() + 8 * u, box.width(), 44 * u), str(i + 1), 30 * u, colour if worst else p.soft, True, centre)
        self.text(q, R(810 * u, 434 * u, 1056 * u, 46 * u), said, 30 * u, tint[how], True)

        # The table
        y = 494
        for name, value, worry in lines(t, r, self.pi, keep):
            self.text(q, R(810 * u, y * u, 500 * u, 72 * u), name, 32 * u, p.soft)
            self.text(q, R(1330 * u, y * u, 536 * u, 72 * u), value, 34 * u, tint["brick"] if worry else p.ink, True)
            q.setPen(QtGui.QPen(QtGui.QColor(p.faint), max(1, 1.5 * u)))
            line = R(810 * u, (y + 80) * u, 1056 * u, 0)
            q.drawLine(line.topLeft(), line.topRight())
            y += 88
        q.end()
