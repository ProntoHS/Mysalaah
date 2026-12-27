"""The mosque's own timetable (3.47).

Some mosques follow no published method: at Bury on 25 December one began Fajr 41 minutes after the Muslim World League's
sums and Isha 57 minutes before. Only their own timetable says when they pray. The mat keeps ONE, in ~/.salaah, where no
update touches it, and uses it in place of the sums on every day it has.

IT IS CHECKED AGAINST THE SUN before it is believed. A timetable for another town, with the clocks an hour out, or typed
wrongly, does not agree with the sunset here, and people break their fast by it. A day that does not pass is left out,
and the sums are used for that day.

Where one can come from:

    a file      ~/.salaah/mosque-times.csv   date,fajr,sunrise,dhuhr,asr,maghrib,isha
    MAWAQIT     thousands of mosques keep their times there

MAWAQIT IS NOT ASKED ANYTHING UNTIL MAWAQIT HAS SAID YES. Their own page says, in so many words, that their service may
not be used outside their apps without their authorisation. So the mat has no key and no address of theirs that it would use by
itself: `Mawaqit.load()` gives None until ~/.salaah/mawaqit.json is there, and that file is for the day their written permission
comes. Until then nothing here goes on the internet and the button is not shown. Please do not "just try it".
"""
from __future__ import annotations

import csv
import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path

from .prayer_times import Place, times_for

HOME = Path.home() / ".salaah"
KEPT, SHEET, KEY = "mosque-times.json", "mosque-times.csv", "mawaqit.json"
NAMES = ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")
#: How far a mosque's times may be from the sun's before it is thought to be a mistake, in minutes.
NEAR = {"sunrise": 20, "dhuhr": 45, "maghrib": 15}
MOST = 4 * 1024 * 1024          # bytes: a year with its jama'ah times is well under one


def clock(text) -> time | None:
    """"05:24", "5.24" or "5:24 am" as a time."""
    said = str(text or "").strip().lower().replace(".", ":")
    late = said.endswith("pm")
    said = said.removesuffix("am").removesuffix("pm").strip()
    try:
        hour, minute = (int(n) for n in said.split(":")[:2])
        if late and hour < 12:
            hour += 12
        return time(hour, minute)
    except ValueError:
        return None


def apart(a: time, b: time) -> int:
    """Minutes between two times of day, the short way round."""
    gap = abs((a.hour * 60 + a.minute) - (b.hour * 60 + b.minute))
    return min(gap, 1440 - gap)


def wrong(times: dict, sun: dict) -> str:
    """Why a day cannot be believed, or "" if it can. [sun]: the sums for that day and place."""
    if any(times.get(n) is None for n in NAMES if n != "sunrise"):
        return "missing"
    for name, most in NEAR.items():
        if times.get(name) is not None and sun.get(name) is not None and apart(times[name], sun[name]) > most:
            return name
    order = [times[n] for n in NAMES[:5] if times.get(n) is not None]
    if any(a >= b for a, b in zip(order, order[1:])):
        return "order"
    # After Maghrib: later that evening, or after midnight in a northern summer.
    if not (times["isha"] > times["maghrib"] or times["isha"] < times["fajr"]):
        return "order"
    return ""


@dataclass
class Timetable:
    """name: the mosque's. days: {"2027-02-08": {"fajr": time, ...}}."""
    name: str = ""
    source: str = ""                              # "file", "mawaqit"
    days: dict = field(default_factory=dict)
    uuid: str = ""
    left_out: int = 0                             # days that did not agree with the sun

    def for_day(self, day: date) -> dict | None:
        return self.days.get(day.isoformat())

    @property
    def until(self) -> str:
        return max(self.days, default="")

    def believe(self, days: dict, place: Place) -> "Timetable":
        """Take the days that agree with the sun here."""
        for day, times in days.items():
            sun = times_for(day, place, "hanafi")
            if wrong(times, sun):
                self.left_out += 1
                continue
            if times.get("sunrise") is None:
                times["sunrise"] = sun["sunrise"]
            self.days[day.isoformat()] = {n: times[n] for n in NAMES}
        return self

    # ---- kept on the mat ----
    def keep(self, home: Path = HOME) -> None:
        home.mkdir(parents=True, exist_ok=True)
        said = {"name": self.name, "source": self.source, "uuid": self.uuid, "left_out": self.left_out,
                "days": {d: [t[n].strftime("%H:%M") for n in NAMES] for d, t in self.days.items()}}
        spare = home / (KEPT + ".tmp")
        spare.write_text(json.dumps(said), encoding="utf-8")
        os.replace(spare, home / KEPT)

    @staticmethod
    def kept(home: Path = HOME) -> "Timetable | None":
        try:
            said = json.loads((home / KEPT).read_text(encoding="utf-8"))
            days = {}
            for day, row in said["days"].items():
                date.fromisoformat(day)
                times = [clock(t) for t in row]
                if len(times) == 6 and None not in times:
                    days[day] = dict(zip(NAMES, times))
            table = Timetable(str(said.get("name", "")), str(said.get("source", "")), days,
                              str(said.get("uuid", "")), int(said.get("left_out", 0)))
            return table if days else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    @staticmethod
    def forget(home: Path = HOME) -> None:
        (home / KEPT).unlink(missing_ok=True)


def from_sheet(path: Path, place: Place) -> Timetable:
    """A spreadsheet saved as CSV. The first row names the columns; the date is 2027-02-08 or 08/02/2027."""
    days = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row = {str(k or "").strip().lower(): v for k, v in row.items()}
            said = str(row.get("date") or "").strip()
            for form in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    day = datetime.strptime(said, form).date()
                    break
                except ValueError:
                    continue
            else:
                continue
            days[day] = {n: clock(row.get(n)) for n in NAMES}
    name = path.with_suffix(".txt")
    said = name.read_text(encoding="utf-8").strip().splitlines()[:1] if name.is_file() else []
    return Timetable(said[0][:60] if said else "", "file").believe(days, place)


def look_for_a_sheet(place: Place, home: Path = HOME) -> Timetable | None:
    """A new mosque-times.csv is read once, and renamed so that it is not read again."""
    sheet = home / SHEET
    if not sheet.is_file():
        return None
    try:
        table = from_sheet(sheet, place)
    except (OSError, ValueError, csv.Error):
        table = None
    try:
        os.replace(sheet, sheet.with_suffix(".csv.read" if table and table.days else ".csv.not-understood"))
    except OSError:
        return None
    if table is None or not table.days:
        return None
    table.keep(home)
    return table


class Mawaqit:
    """See the top: this does nothing at all until their permission is on the mat."""

    def __init__(self, base: str, token: str = "", opener=None):
        self.base, self.token, self.opener = base.rstrip("/"), token, opener or self._open

    @staticmethod
    def load(home: Path = HOME) -> "Mawaqit | None":
        try:
            said = json.loads((home / KEY).read_text(encoding="utf-8"))
            base = str(said["base"])
            return Mawaqit(base, str(said.get("token", ""))) if base.startswith("https://") else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def _open(request):
        return urllib.request.urlopen(request, timeout=20)

    def _ask(self, path: str, **query):
        from . import __version__
        url = f"{self.base}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        head = {"Accept": "application/json", "User-Agent": f"MySalaah/{__version__}"}
        if self.token:
            head["Api-Access-Token"] = self.token
        with self.opener(urllib.request.Request(url, headers=head)) as answer:
            data = answer.read(MOST + 1)
        if len(data) > MOST:
            raise ValueError("too long")
        return json.loads(data)

    def near(self, place: Place) -> list[tuple[str, str, str]]:
        """(uuid, name, address) of the mosques round here, nearest first."""
        found = self._ask("/2.0/mosque/search", lat=round(place.latitude, 2), lon=round(place.longitude, 2))
        return [(str(m["uuid"]), str(m.get("label") or m.get("name") or ""), str(m.get("localisation") or ""))
                for m in found if m.get("uuid") and m.get("type", "MOSQUE") in ("MOSQUE", "MUSALLA")][:8]

    def year(self, uuid: str, name: str, place: Place, year: int) -> Timetable:
        """A mosque's whole year. Seven times a day means that Imsak is given first."""
        said = self._ask(f"/2.0/mosque/{urllib.parse.quote(uuid, safe='')}/prayer-times")
        days = {}
        for month, rows in enumerate(said["calendar"], 1):
            for number, row in rows.items():
                try:
                    day = date(year, month, int(number))
                except ValueError:
                    continue
                days[day] = dict(zip(NAMES, (clock(t) for t in row[-6:])))
        return Timetable(name, "mawaqit", uuid=uuid).believe(days, place)
