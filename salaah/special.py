"""Ramadan, the two Eids and the first ten days of Dhul Hijjah: what the mat knows about today (3.47).

Harry, 27 December 2026: "maybe during islamic holidays & ramadan it activates & shows as the home page instead of the
animated mysalaah logo". It comes on by itself, by the calendar in hijri.py, and a grown-up is asked on the 7" when each
begins, because mosques can be a day apart. With nobody there to ask, the calendar is followed.

It says what day it is and when Suhoor ends and Iftar is. IT NEVER ASKS WHETHER ANYBODY IS FASTING: children, the ill, the
old, travellers and mothers may not be, and that is between them and Allah. Nothing is counted, kept or missed.

No Qt in here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .hijri import FIRST, HIJJAH, RAMADAN, SHAWWAL, Calendar, key

ASKED = {RAMADAN: "ramadan", SHAWWAL: "eid", HIJJAH: "hijjah"}
IFTAR_FOR = 45                  # minutes after Maghrib that it says it is time to break the fast
SUHOOR_FROM = 180               # minutes before Fajr that it counts down; before that it says the time
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Now:
    """What the home page has to say. hijri: (year, month, day)."""
    hijri: tuple[int, int, int]
    kind: str = ""              # "", "ramadan", "eid_fitr", "hijjah", "arafah", "eid_adha"
    count: str = ""             # "", "iftar" (minutes to go), "breaking" (now), "suhoor" (minutes), "suhoor_at" (when)
    minutes: int = 0
    at: time | None = None      # the Maghrib or the Fajr it is about
    taraweeh: bool = False      # after Isha, until Fajr


class Special:
    """Reads and writes the settings; [times] is the window's prayer_times, by datetime."""

    def __init__(self, settings, times):
        self.settings, self.times = settings, times

    @property
    def calendar(self) -> Calendar:
        return Calendar(self.settings.hijri_shift, self.settings.hijri_seen, self.settings.hijri_later)

    def _at(self, day: date, prayer: str) -> time | None:
        return self.times(datetime.combine(day, time(12))).get(prayer)

    def hijri(self, now: datetime) -> tuple[int, int, int] | None:
        return self.calendar.at(now, self._at(now.date(), "maghrib"))

    def _waiting(self, now: datetime, here: tuple, sunset: time | None) -> tuple:
        """While "Is it Eid?" is on the 7" and nobody has said, it is not Eid on the 16" yet. Until midnight; after that
        the calendar is followed, so that a mat nobody answers is right in the morning."""
        asked = self.question(now)
        if asked is None or sunset is None or now.time() < sunset or here[1:] != (asked[2], 1):
            return here
        year, month, day = self.calendar.on(now.date())
        return (year, month, min(30, day + 1)) if month == RAMADAN else (year, month, day)

    # ---- asking ----
    def _window(self, year: int, month: int) -> tuple[date, bool] | None:
        """The evening the question is first asked, and whether "not yet" can be said more than once."""
        calendar = self.calendar
        if month == SHAWWAL:                       # after the 29th fast, whatever the calendar says
            began = calendar.start(year, RAMADAN)
            return None if began is None else (began + 28 * DAY, False)
        begins = calendar.start(year, month)
        if begins is None:
            return None
        return begins - DAY, True

    def question(self, now: datetime) -> tuple[str, int, int] | None:
        """(which, year, month) of the question to ask now, or None."""
        if not self.settings.special_days:
            return None
        here = self.calendar.on(now.date())
        if here is None:
            return None
        for year in (here[0], here[0] + 1):
            for month, which in ASKED.items():
                if key(year, month) in self.settings.hijri_seen:
                    continue
                window = self._window(year, month)
                if window is None:
                    continue
                evening = window[0]
                if evening not in (now.date(), now.date() - DAY):
                    continue
                sunset, next_one = self._at(evening, "maghrib"), self._at(evening + DAY, "maghrib")
                if sunset is None or next_one is None:
                    continue
                if datetime.combine(evening, sunset) <= now < datetime.combine(evening + DAY, next_one):
                    return which, year, month
        return None

    def answer(self, now: datetime, yes: bool) -> bool:
        """A grown-up has said. True if there was a question."""
        asked = self.question(now)
        if asked is None:
            return False
        _which, year, month = asked
        name = key(year, month)
        evening, again = self._window(year, month)
        settings = self.settings
        if yes:
            settings.hijri_seen = {**settings.hijri_seen, name: (evening + DAY).isoformat()}
        elif not again or name in settings.hijri_later:
            # Ramadan has never more than thirty days; and nothing is put off more than twice.
            settings.hijri_seen = {**settings.hijri_seen, name: (evening + 2 * DAY).isoformat()}
        else:
            settings.hijri_later = {**settings.hijri_later, name: (evening + 2 * DAY).isoformat()}
        self.tidy(now)
        return True

    def tidy(self, now: datetime) -> None:
        """Last year's answers are let go."""
        oldest = (self.calendar.on(now.date()) or (FIRST, 1, 1))[0] - 1
        for name in ("hijri_seen", "hijri_later"):
            kept = {k: v for k, v in getattr(self.settings, name).items()
                    if k[:4].isdigit() and int(k[:4]) >= oldest}
            setattr(self.settings, name, kept)

    # ---- today ----
    def now(self, now: datetime) -> Now | None:
        calendar = self.calendar
        sunset, dawn = self._at(now.date(), "maghrib"), self._at(now.date(), "fajr")
        here = calendar.at(now, sunset)
        if here is None:
            return None
        if not self.settings.special_days:
            return Now(here)
        here = self._waiting(now, here, sunset)
        _year, month, day = here
        kind = {RAMADAN: "ramadan", SHAWWAL: "eid_fitr" if day == 1 else "",
                HIJJAH: "hijjah" if day < 9 else "arafah" if day == 9 else "eid_adha" if day <= 13 else ""}.get(month, "")
        minute = now.hour * 60 + now.minute
        after = lambda t: minute - (t.hour * 60 + t.minute)                                    # noqa: E731
        today = calendar.on(now.date())                     # the daylight of this day, whatever the hour
        if sunset is not None and 0 <= after(sunset) < IFTAR_FOR and today is not None and today[1] == RAMADAN:
            return Now(here, kind or "ramadan", "breaking", 0, sunset)
        if kind != "ramadan":
            return Now(here, kind)
        isha = self._at(now.date(), "isha")
        if sunset is not None and after(sunset) >= 0:       # the evening: tomorrow is a fast
            tomorrow = self._at(now.date() + DAY, "fajr")
            late = isha is not None and (after(isha) >= 0 if isha >= sunset else False)
            return self._until_dawn(here, now, now.date() + DAY, tomorrow, late)
        if dawn is not None and after(dawn) < 0:            # past midnight
            late = isha is None or isha > sunset or after(isha) >= 0
            return self._until_dawn(here, now, now.date(), dawn, late)
        if sunset is None:
            return Now(here, kind)
        return Now(here, kind, "iftar", -after(sunset), sunset)

    def _until_dawn(self, here, now, day, dawn, late) -> Now:
        if dawn is None:
            return Now(here, "ramadan", taraweeh=late)
        left = int((datetime.combine(day, dawn) - now.replace(second=0, microsecond=0)).total_seconds() // 60)
        count = "suhoor" if left <= SUHOOR_FROM else "suhoor_at"
        return Now(here, "ramadan", count, left, dawn, late)
