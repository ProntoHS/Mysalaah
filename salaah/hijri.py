"""The Islamic date, worked out on the mat (3.47).

The months are the Umm al-Qura calendar's, 1447 to 1500 (to 2077), as published: one bit a month, set for thirty days. They were written
out with the hijridate package (MIT) and are checked against it in tests/test_ramadan.py; the mat does not need it.

A CALENDAR IS NOT A SIGHTING. A mosque may begin a month a day later than this, or two. So a family can move the date a
day or two for good, and when a grown-up says that Ramadan, Eid or Dhul Hijjah has begun, that is the day it began.

The Islamic day begins at Maghrib: on(day) is the date of the DAYLIGHT of that day, and at(now, maghrib) adds the evening.
"""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, time, timedelta

FIRST = 1447
BEGINS = date(2025, 6, 26)                # 1 Muharram 1447
LONG = """
baa 5b5 2b6 a56 d2a e95 72a 755 35a 95d 49b a4d d26 d53 5aa aad 4b6 a57
527 a95 b4a b55 36c 9ae 4b6 a96 b4a da5 5d2 5d9 2dc 96d 4ad 655 6d2 b69
374 9b6 4d7 2ab 54b 6a5 752 b69 56b 2ad 94d c95 d4a ea5 6ca ad5 556 c97
""".split()
STARTS = [BEGINS]
for _year in LONG:
    for _bit in range(11, -1, -1):
        STARTS.append(STARTS[-1] + timedelta(days=30 if int(_year, 16) >> _bit & 1 else 29))

RAMADAN, SHAWWAL, HIJJAH = 9, 10, 12
SHIFTS = (-2, -1, 0, 1, 2)


def key(year: int, month: int) -> str:
    return f"{year}-{month:02d}"


class Calendar:
    """shift: days the family has moved it. seen: the months a grown-up has told it of, {"1448-09": "2027-02-09"}.
    later: months that had not begun when asked, and the day they may begin instead."""

    def __init__(self, shift: int = 0, seen: dict | None = None, later: dict | None = None):
        self.shift = max(-2, min(2, int(shift or 0)))
        self.seen = {}
        for name, day in {**(later or {}), **(seen or {})}.items():
            try:
                self.seen[str(name)] = date.fromisoformat(day)
            except (TypeError, ValueError):
                continue

    def start(self, year: int, month: int) -> date | None:
        """The first day of a month: as it was seen; or as calculated, no fewer than 29 days and no more than 30 after
        the month before it if that one was seen."""
        told = self.seen.get(key(year, month))
        if told is not None:
            return told
        n = (year - FIRST) * 12 + month - 1
        if not 0 <= n < len(STARTS):
            return None
        day = STARTS[n] + timedelta(days=self.shift)
        before = self.seen.get(key(year, month - 1) if month > 1 else key(year - 1, 12))
        if before is not None:
            day = max(before + timedelta(days=29), min(before + timedelta(days=30), day))
        return day

    def on(self, day: date) -> tuple[int, int, int] | None:
        """Year, month and day of the daylight of [day]. None outside the table."""
        n = bisect_right(STARTS, day) - 1
        if n >= len(STARTS) - 1:
            return None
        for m in range(n + 2, n - 3, -1):
            if not 0 <= m < len(STARTS) - 1:
                continue
            year, month = FIRST + m // 12, m % 12 + 1
            begins = self.start(year, month)
            if begins is not None and begins <= day:
                return year, month, min(30, (day - begins).days + 1)
        return None

    def at(self, now: datetime, maghrib: time | None) -> tuple[int, int, int] | None:
        """The Islamic date at this moment: from Maghrib it is tomorrow's."""
        return self.on(now.date() + timedelta(days=1 if maghrib is not None and now.time() >= maghrib else 0))
