"""Who uses the mat, and for the children two things a parent may see: which prayers are marked as prayed, and how long
they have spent on the mat.

Harry, 2 January 2027: "i want the parents to see 2 main things, if they prayed & how long they have spent accumulative on
their profile ... keep it simple."

IT ALL STAYS ON THE MAT, in settings.json, and nothing in the app sends it anywhere. A prayer that is not marked is not
"missed": the mat only knows what it was told, and there are days when somebody does not pray. So nothing here counts what is
not there, and no screen may say it.

The picture says what kind of account it is. Dad and Mum are adults: their lamps are kept for today only, no time is kept,
and they are not on the parents' page. This file knows nothing about screens: see family_ui.py.
"""
from __future__ import annotations

from datetime import date, timedelta

PRAYERS = ("fajr", "dhuhr", "asr", "maghrib", "isha")
PICTURES = ("dad", "mum", "boy", "girl")
CHILDREN = ("boy", "girl")
#: The ring round a picture, which is how two brothers are told apart.
COLOURS = ("#2F6FB0", "#8A4FB0", "#2F8F83", "#C2497A", "#D9822B", "#B5382E", "#5E8C31", "#7A5C3E")
MOST = 6                # people
NAME_LENGTH = 12
DAYS = 7                # of lamps and of time, today and the six before it
FULL_DAY = 24 * 3600


def _number(value, most: float) -> float:
    """A length of time as it was saved, or none at all if it is not one."""
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= most
    return float(value) if good else 0.


def wipe_the_records(settings) -> None:
    """The lamps and the times go, and the people stay: when the PIN goes, for whoever makes the next one may be a child."""
    kept = getattr(settings, "family", None)
    if isinstance(kept, dict):
        settings.family = {"people": kept.get("people", []), "last": kept.get("last", 0)}


class Family:
    """Reads and writes settings.family. Asked every time rather than copied, so a wipe is seen at once."""

    def __init__(self, settings):
        self.settings = settings
        settings.family = self.tidied(settings.family)

    @staticmethod
    def tidied(saved) -> dict:
        """What was saved, with anything that is not as it should be left out. A mat must start whatever is in the file."""
        saved = saved if isinstance(saved, dict) else {}
        people, seen = [], set()
        for each in saved.get("people") if isinstance(saved.get("people"), list) else []:
            if not isinstance(each, dict) or each.get("picture") not in PICTURES or not isinstance(each.get("id"), str) \
                    or not each["id"] or each["id"] in seen or len(people) >= MOST:
                continue
            seen.add(each["id"])
            colour = each.get("colour")
            people.append({"id": each["id"], "name": str(each.get("name") or "")[:NAME_LENGTH], "picture": each["picture"],
                           "colour": colour if colour in COLOURS else COLOURS[0]})
        out = {"people": people, "last": _last(saved), "prayed": {}, "spent": {}, "total": {}}
        prayed, spent, total = (saved.get(k) if isinstance(saved.get(k), dict) else {} for k in ("prayed", "spent", "total"))
        for who in seen:
            days = prayed.get(who) if isinstance(prayed.get(who), dict) else {}
            out["prayed"][who] = {d: [p for p in PRAYERS if p in l] for d, l in days.items()
                                  if Family.a_day(d) and isinstance(l, list)}
            times = spent.get(who) if isinstance(spent.get(who), dict) else {}
            out["spent"][who] = {d: _number(s, FULL_DAY) for d, s in times.items() if Family.a_day(d)}
            out["total"][who] = _number(total.get(who), 1e9)
        return out

    @staticmethod
    def a_day(text) -> bool:
        try:
            return isinstance(text, str) and date.fromisoformat(text).isoformat() == text
        except ValueError:
            return False

    # ---- who ----
    @property
    def people(self) -> list[dict]:
        return self.settings.family["people"]

    @property
    def children(self) -> list[dict]:
        return [p for p in self.people if self.is_child(p)]

    @property
    def adults(self) -> list[dict]:
        return [p for p in self.people if not self.is_child(p)]

    @staticmethod
    def is_child(person: dict) -> bool:
        return person["picture"] in CHILDREN

    def find(self, who) -> dict | None:
        return next((p for p in self.people if p["id"] == who), None)

    def next_colour(self) -> str:
        used = {p["colour"] for p in self.people}
        return next((c for c in COLOURS if c not in used), COLOURS[0])

    def add(self, name: str, picture: str, colour: str) -> dict | None:
        if len(self.people) >= MOST:
            return None
        # Never a number that was somebody else's, or a new child would be given their lamps.
        top = max([int(p["id"][1:]) for p in self.people if p["id"][1:].isdigit()] + [_last(self.settings.family)])
        self.settings.family["last"] = top + 1
        person = {"id": f"p{top + 1}", "name": name[:NAME_LENGTH], "picture": picture, "colour": colour}
        self.people.append(person)
        return person

    def change(self, who: str, name: str, picture: str, colour: str) -> None:
        person = self.find(who)
        if person is None:
            return
        was_a_child = self.is_child(person)
        person.update(name=name[:NAME_LENGTH], picture=picture, colour=colour)
        if was_a_child and not self.is_child(person):
            self.forget(who)                    # an adult's are not kept

    def remove(self, who: str) -> None:
        self.settings.family["people"] = [p for p in self.people if p["id"] != who]
        self.forget(who)

    def forget(self, who: str) -> None:
        for kind in ("prayed", "spent", "total"):
            self.settings.family.get(kind, {}).pop(who, None)

    # ---- the lamps ----
    def _of(self, kind: str, who: str) -> dict:
        return self.settings.family.setdefault(kind, {}).setdefault(who, {})

    def prayed(self, who: str, day: str) -> set[str]:
        return set(self.settings.family.get("prayed", {}).get(who, {}).get(day, ()))

    def mark(self, who: str, prayer: str, day: str, lit: bool = True) -> None:
        if self.find(who) is None or prayer not in PRAYERS:
            return
        days = self._of("prayed", who)
        now = set(days.get(day, ()))
        now.add(prayer) if lit else now.discard(prayer)
        days[day] = [p for p in PRAYERS if p in now]

    # ---- the time ----
    def spend(self, who: str, seconds: float, day: str) -> None:
        person = self.find(who)
        if person is None or not self.is_child(person) or seconds <= 0:
            return
        days = self._of("spent", who)
        days[day] = min(FULL_DAY, days.get(day, 0.) + seconds)
        totals = self.settings.family.setdefault("total", {})
        totals[who] = totals.get(who, 0.) + seconds

    def spent(self, who: str, days: list[str]) -> float:
        kept = self.settings.family.get("spent", {}).get(who, {})
        return sum(kept.get(day, 0.) for day in days)

    def total(self, who: str) -> float:
        return self.settings.family.get("total", {}).get(who, 0.)

    # ---- the days ----
    @staticmethod
    def week(today: str) -> list[str]:
        """Today and the six days before it."""
        first = date.fromisoformat(today)
        return [(first - timedelta(days=n)).isoformat() for n in range(DAYS)]

    def let_go_of_old_days(self, today: str) -> None:
        """A week for a child and today for an adult. A day that has not come yet is left: the mat has no clock of its own,
        and one that starts behind the time must not throw away what was marked when it was right."""
        oldest = self.week(today)[-1]
        adults = {p["id"] for p in self.adults}
        for kind in ("prayed", "spent"):
            for who, days in self.settings.family.get(kind, {}).items():
                for day in [d for d in days if d < (today if who in adults else oldest)]:
                    del days[day]


def _last(saved: dict) -> int:
    last = saved.get("last")
    return last if isinstance(last, int) and not isinstance(last, bool) and 0 <= last < 1_000_000 else 0
