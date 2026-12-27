"""Prayer times: "Which row is the same as your mosque's timetable?" (3.47)

Harry, 27 December 2026: "people use different prayer time calculations". Nobody should have to know what an angle is to be
right about when to pray. So the mat shows one day worked out in every well-known way, a row each, and a family holds their
mosque's timetable beside it and touches the row that is the same. The day can be changed, to look at one in Ramadan.

Where no row is quite the same, each time can be moved a minute at a touch. A CHANGE BELONGS TO THE DAY IT WAS MADE ON AND
CARRIES ON from there (prayer_times.moved), so a whole month is copied by going through it with > and touching only the days on
which the difference changes. A mosque's own timetable, where the mat has one, is a row of its own at the top (timetable.py).

Here too: which Asr, what to do in summer when it never gets dark, the Islamic date, and whether Ramadan and Eid have the home
page. They are all "does the mat agree with our mosque?", which is why they are not five more things in Settings.

One widget that draws itself, on a sheet 1920 wide.
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timedelta

from .homeday import load_words, rightly, say_date
from .prayer_times import METHODS, MOST_MOVED, PRAYERS, moved
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import palette
from .timetable import Mawaqit, Timetable

SHEET = 1920.0
RULES = ("nearest_day", "middle", "seventh", "angle")
R = QtCore.QRectF
MID = Qt.AlignmentFlag.AlignCenter
LEAD = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
TRAIL = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight


def say_day(day: date, lang: str) -> str:
    """"Monday 8 February", in the mat's language. Qt has the names."""
    here = QtCore.QLocale("en" if lang == "ar" else lang)
    name, month = here.dayName(day.isoweekday()), here.monthName(day.month)
    if lang == "zh":
        return f"{day.month}月{day.day}日 {name}"
    said = f"{name} {day.day} {month}"
    return said[:1].upper() + said[1:]


class TimesScreen(QtWidgets.QWidget):
    changed = Signal()              # a setting was changed: the window works everything out again
    found = Signal(object)          # from the thread that asked: a list of mosques, a Timetable, or None

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.day = date.today()
        self.words = load_words(window.assets, window.settings.lang)
        self.taps: list[tuple[R, object]] = []
        self.near: list | None = None       # mosques to choose from, while they are
        self.note = ""
        self.found.connect(self._found)
        self.setObjectName("timesScreen")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch(1)
        foot = QtWidgets.QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        self.right = QtWidgets.QPushButton()
        self.right.setObjectName("updateButton")
        self.right.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.right.clicked.connect(self.these_are_right)
        self.leave = QtWidgets.QPushButton()
        self.leave.setObjectName("updateButton")
        self.leave.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        foot.addWidget(self.right)
        foot.addStretch(1)
        foot.addWidget(self.leave)
        outer.addLayout(foot)
        self.retitle()

    # ---- what the window asks of it ----
    def retitle(self) -> None:
        self.words = load_words(self.win.assets, self.win.settings.lang)
        self.right.setText(self.words["right"].upper())
        self.leave.setText(self.win.t("corner.back").upper())
        self.update()

    def redraw(self) -> None:
        self.day, self.near, self.note = date.today(), None, ""
        self.retitle()

    @property
    def rtl(self) -> bool:
        return self.win.settings.lang == "ur"

    # ---- what can be done ----
    def _set(self, **fields) -> None:
        for name, value in fields.items():
            setattr(self.win.settings, name, value)
        self.changed.emit()
        self.update()

    def turn(self, by: int) -> None:
        self.day += timedelta(days=by)
        self.update()

    def choose(self, method: str) -> None:
        """A row was touched. What had been moved was moved from the old row, so it goes."""
        fields = {"times_method": method, "mosque_times": False}
        if method != self.win.settings.times_method:
            fields["times_moved"] = {}
        self._set(**fields)

    def choose_mosque(self) -> None:
        self._set(mosque_times=True)

    def move(self, prayer: str, by: int) -> None:
        """From this day on, until the next change."""
        times = self.win.prayer_times(datetime(self.day.year, self.day.month, self.day.day, 12))
        if times.get(prayer) is None:
            return
        kept = {k: [list(x) for x in v] for k, v in self.win.settings.times_moved.items()}
        now = moved(kept, prayer, self.day) + by
        if abs(now) > MOST_MOVED or not self._keeps_order(times, prayer, by):
            return
        here = self.day.isoformat()
        row = [x for x in kept.get(prayer, []) if x[0] != here]
        # The days after this one keep their own difference from it only if they were given one.
        row = sorted(row + [[here, now]])
        tidy = []
        for since, minutes in row:                          # a change to what it already was is no change
            if minutes != (tidy[-1][1] if tidy else 0):
                tidy.append([since, minutes])
        kept[prayer] = tidy
        self._set(times_moved={k: v for k, v in kept.items() if v})

    @staticmethod
    def _keeps_order(times: dict, prayer: str, by: int) -> bool:
        """One prayer is never moved past the next."""
        names = ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")
        n = names.index(prayer)
        minutes = lambda name: times[name].hour * 60 + times[name].minute                   # noqa: E731
        mine = minutes(prayer) + by
        if prayer != "isha" and not 0 <= mine < 1440:
            return False
        if n > 0 and times.get(names[n - 1]) and prayer != "isha" and mine <= minutes(names[n - 1]):
            return False
        if n < 4 and times.get(names[n + 1]) and mine >= minutes(names[n + 1]):
            return False
        if prayer == "maghrib" and times.get("isha") and minutes("isha") > minutes("maghrib") and mine >= minutes("isha"):
            return False
        if prayer == "isha" and times.get("maghrib") and minutes("isha") > minutes("maghrib") and mine <= minutes("maghrib"):
            return False
        return True

    def undo(self) -> None:
        self._set(times_moved={})

    def set_asr(self, which: str) -> None:
        self._set(asr=which)

    def set_rule(self, rule: str) -> None:
        self._set(high_latitude=rule)

    def move_the_date(self, by: int) -> None:
        self._set(hijri_shift=max(-2, min(2, self.win.settings.hijri_shift + by)))

    def set_special(self, yes: bool) -> None:
        self._set(special_days=yes)

    def these_are_right(self) -> None:
        self.win.settings.times_checked = date.today().isoformat()
        self.changed.emit()
        self.leave.click()

    # ---- the mosque's own timetable. Nothing here runs without MAWAQIT's permission on the mat ----
    def look_for_mosques(self) -> None:
        self._in_the_background(lambda source: source.near(self.win.place))

    def take(self, mosque: tuple) -> None:
        year, place = date.today().year, self.win.place
        self._in_the_background(lambda source: source.year(mosque[0], mosque[1], place, year))

    def _in_the_background(self, ask) -> None:
        source = Mawaqit.load()
        if source is None or self.note == "looking":
            return
        self.note = "looking"
        self.update()

        def work():
            try:
                got = ask(source)
            except Exception:                               # noqa: BLE001 - whatever it was, it is "no answer"
                got = None
            try:
                self.found.emit(got)
            except RuntimeError:                            # the page has gone
                pass
        threading.Thread(target=work, daemon=True).start()

    def _found(self, got) -> None:
        self.note = ""
        if isinstance(got, list):
            self.near, self.note = got or None, "" if got else "none_near"
        elif isinstance(got, Timetable) and got.days:
            got.keep()
            self.near = None
            self.win.timetable = got
            self._set(mosque_times=True)
        else:
            self.note = "no_answer"
        self.update()

    # ---- drawing ----
    @property
    def k(self) -> float:
        return self.width() / SHEET

    @property
    def tall(self) -> float:
        """How much of the sheet there is above the two buttons at the foot."""
        return (self.height() - self.leave.height()) / max(.1, self.k)

    def _put(self, box: R) -> R:
        """A box on the sheet as it is on the glass: the page is the other way round in Urdu."""
        k, over = self.k, (self.width() - SHEET * self.k) / 2
        x = SHEET - box.right() if self.rtl else box.x()
        return R(over + x * k, box.y() * k, box.width() * k, box.height() * k)

    def _say(self, p, box, text, px, colour, where=MID, bold=False) -> None:
        box, px, text = self._put(box), px * self.k, rightly(text)
        font = QtGui.QFont(Fonts.for_panel(text))
        font.setBold(bold)
        while px > 10:
            font.setPixelSize(int(px))
            if QtGui.QFontMetricsF(font).horizontalAdvance(text) <= box.width():
                break
            px -= 1
        p.setFont(font)
        p.setPen(QtGui.QColor(colour))
        if self.rtl and where is not MID:
            where = TRAIL if where == LEAD else LEAD
        p.drawText(box, int(where | Qt.TextFlag.TextDontClip), text)

    def _box(self, p, box, fill=None, line=None, r=14) -> None:
        p.setPen(QtGui.QPen(QtGui.QColor(line), 2.4 * self.k) if line else Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(fill) if fill else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(self._put(box), r * self.k, r * self.k)

    def _button(self, p, box, text, then, on=False, px=27) -> None:
        look = palette()
        self._box(p, box, look.ink if on else None, look.ink)
        self._say(p, box.adjusted(10, 0, -10, 0), text, px, look.paper if on else look.ink, bold=on)
        self.taps.append((self._put(box.adjusted(-5, -7, 5, 7)), then))

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        for hint in (QtGui.QPainter.RenderHint.Antialiasing, QtGui.QPainter.RenderHint.TextAntialiasing):
            p.setRenderHint(hint)
        self.taps = []
        (self._mosques if self.near else self._table)(p)
        p.end()

    def _heading(self, p, title) -> None:
        look, words = palette(), self.words
        self._say(p, R(40, 14, 640, 62), title, 46, look.ink, LEAD, True)
        self._button(p, R(1140, 16, 78, 60), "›" if self.rtl else "‹", lambda: self.turn(-1), px=40)
        self._say(p, R(1226, 16, 560, 60), say_day(self.day, self.win.settings.lang), 32, look.ink, MID, True)
        self._button(p, R(1794, 16, 78, 60), "‹" if self.rtl else "›", lambda: self.turn(1), px=40)
        self._say(p, R(40, 78, 1840, 40), words[self.note] if self.note else words["ask"], 27, look.soft, LEAD)

    COLUMNS = {name: 640 + 250 * n for n, name in enumerate(PRAYERS)}

    def _row(self, p, y, high, name, times, on, then) -> None:
        look = palette()
        box = R(40, y, 1840, high)
        self._box(p, box, look.ink if on else None, look.ink if on else look.faint, 10)
        colour = look.paper if on else look.ink
        self._say(p, R(66, y, 560, high), ("✓  " if on else "") + name, 28, colour, LEAD, on)
        for prayer, x in self.COLUMNS.items():
            at = (times or {}).get(prayer)
            self._say(p, R(x, y, 240, high), at.strftime("%H:%M") if at else "—", 30, colour, MID, on)
        self.taps.append((self._put(box), then))

    def _table(self, p) -> None:
        win, look, words = self.win, palette(), self.words
        settings, table = win.settings, win.timetable
        self._heading(p, words["title"])
        for prayer, x in self.COLUMNS.items():
            self._say(p, R(x, 120, 240, 34), win.t(f"prayer.{prayer}"), 26, look.soft, MID, True)
        source = Mawaqit.load() is not None
        extra = 1 if table is not None or source else 0
        high = max(40.0, min(64.0, (self.tall - 412) / (len(METHODS) + extra) - 5))
        y, step = 158, high + 5
        using = table is not None and settings.mosque_times
        if table is not None:
            name = table.name or words["mosque"]
            self._row(p, y, high, name, table.for_day(self.day), using, self.choose_mosque)
            y += step
        elif source:
            self._button(p, R(40, y, 1840, high), words["find"], self.look_for_mosques)
            y += step
        for key in METHODS:
            self._row(p, y, high, words["way_" + key], win.sums_for(self.day, key), not using and key == settings.times_method,
                      lambda key=key: self.choose(key))
            y += step
        # The mat's own times, and a minute either way.
        y += 6
        times = win.prayer_times(datetime(self.day.year, self.day.month, self.day.day, 12))
        own = using and table.for_day(self.day) is not None
        self._say(p, R(66, y + 6, 560, 56), words["your_mat"], 34, look.ink, LEAD, True)
        if settings.times_moved and not using:
            self._button(p, R(66, y + 64, 420, 48), words["undo"], self.undo, px=24)
        for prayer, x in self.COLUMNS.items():
            at = times.get(prayer)
            self._say(p, R(x, y, 240, 56), at.strftime("%H:%M") if at else "—", 42, look.ink, MID, True)
            if own or at is None:
                continue
            by = moved(settings.times_moved, prayer, self.day)
            self._button(p, R(x + 14, y + 60, 68, 52), "−", lambda n=prayer: self.move(n, -1), px=38)
            self._button(p, R(x + 158, y + 60, 68, 52), "+", lambda n=prayer: self.move(n, 1), px=36)
            if by:
                self._say(p, R(x + 84, y + 60, 72, 52), f"{by:+d}".replace("-", "−"), 26, look.soft)
        y += 116
        said = words["until"].format(date=say_day(date.fromisoformat(table.until), settings.lang)) if own else words["carry"]
        self._say(p, R(66, y, 1788, 34), said, 24, look.soft, LEAD)
        self._choices(p, y + 40)

    def _choices(self, p, y) -> None:
        look, words, settings = palette(), self.words, self.win.settings
        shadow = settings.asr or self.win.school.id
        self._say(p, R(40, y, 440, 32), words["asr"], 24, look.soft, LEAD, True)
        self._button(p, R(40, y + 34, 200, 52), words["asr_early"], lambda: self.set_asr("standard"), shadow == "standard", 24)
        self._button(p, R(248, y + 34, 232, 52), words["asr_late"], lambda: self.set_asr("hanafi"), shadow != "standard", 24)
        self._say(p, R(516, y, 760, 32), words["summer"], 24, look.soft, LEAD, True)
        if not METHODS.get(settings.times_method, METHODS["mwl"]).seasons:      # that one has a rule of its own
            x = 516
            for rule, wide in zip(RULES, (166, 206, 230, 140)):
                self._button(p, R(x, y + 34, wide, 52), words[rule], lambda rule=rule: self.set_rule(rule),
                             settings.high_latitude == rule, 22)
                x += wide + 7
        else:
            self._say(p, R(516, y + 34, 760, 52), words["way_moonsighting"], 24, look.ink, LEAD)
        self._say(p, R(1312, y, 330, 32), words["date"], 24, look.soft, LEAD, True)
        self._button(p, R(1312, y + 34, 52, 52), "−", lambda: self.move_the_date(-1), px=32)
        hijri = self.win.special.calendar.at(datetime.now(), self.win.prayer_times().get("maghrib"))
        self._say(p, R(1366, y + 34, 222, 52), say_date(words, hijri) if hijri else "—", 23, look.ink, MID, True)
        self._button(p, R(1590, y + 34, 52, 52), "+", lambda: self.move_the_date(1), px=30)
        self._say(p, R(1674, y, 206, 32), words["special"], 24, look.soft, LEAD, True)
        yes = settings.special_days
        self._button(p, R(1674, y + 34, 206, 52), words["on" if yes else "off"], lambda: self.set_special(not yes), yes, 24)

    def _mosques(self, p) -> None:
        look = palette()
        self._heading(p, self.words["find"])
        for n, mosque in enumerate(self.near[:8]):
            box = R(40, 140 + n * 82, 1840, 74)
            self._box(p, box, None, look.ink, 12)
            self._say(p, R(70, box.y(), 760, 74), mosque[1], 30, look.ink, LEAD, True)
            self._say(p, R(850, box.y(), 1000, 74), mosque[2], 24, look.soft, LEAD)
            self.taps.append((self._put(box), lambda mosque=mosque: self.take(mosque)))

    def mouseReleaseEvent(self, event):
        at = event.position()
        for box, then in reversed(self.taps):
            if box.contains(at):
                self.win.stir()
                then()
                return
