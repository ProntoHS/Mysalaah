"""Prayer times, worked out on the device from the sun's position.

Uses the Muslim World League convention unless the family has chosen another (METHODS, 3.47): Fajr when the
sun is 18 degrees below the horizon and Isha at 17 degrees. Asr follows the school — the Hanafi school uses twice the object's shadow,
the others once.

The sums are the standard ones (Julian day, the sun's declination and the equation of time), so
no internet and no service are needed: the same answer every time, anywhere, offline.

Accuracy: within about a minute of published tables for the same method and place. Local mosques
often round or add a couple of minutes, so treat these as a guide, and let the user set their own
if it matters.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

PRAYERS = ["fajr", "dhuhr", "asr", "maghrib", "isha"]

# Muslim World League
FAJR_ANGLE = 18.0
ISHA_ANGLE = 17.0
SUNSET_ANGLE = 0.833     # the sun's edge plus refraction at the horizon

ASR_SHADOW = {"hanafi": 2, "standard": 1}


@dataclass(frozen=True)
class Method:
    """How one body of scholars says Fajr and Isha are to be found.

    fajr, isha   how far below the horizon the sun is, in degrees
    after        Isha is this many minutes after Maghrib instead, and this many in Ramadan
    dhuhr, maghrib  minutes the method itself adds
    seasons      the Moonsighting Committee's own rule for places far from the equator
    """
    fajr: float
    isha: float
    after: tuple[int, int] | None = None
    dhuhr: int = 0
    maghrib: int = 0
    seasons: bool = False


# 3.47. Harry, 27 December 2026: "people use different prayer time calculations". The angles are the published
# ones (praytimes.org, and adhan by Batoul Apps, which these were checked against to the minute:
# tests/test_times.py). Which to follow is for a family and their mosque; "mwl" is what the mat always used.
METHODS = {
    "mwl": Method(18.0, 17.0),                                  # Muslim World League
    "karachi": Method(18.0, 18.0),                              # University of Islamic Sciences, Karachi
    "moonsighting": Method(18.0, 18.0, dhuhr=5, maghrib=3, seasons=True),
    "makkah": Method(18.5, 0.0, after=(90, 120)),               # Umm al-Qura
    "egypt": Method(19.5, 17.5),                                # Egyptian General Authority of Survey
    "isna": Method(15.0, 15.0),                                 # Islamic Society of North America
    "russia": Method(16.0, 15.0),
    "france": Method(12.0, 12.0),
}


@dataclass(frozen=True)
class Place:
    latitude: float
    longitude: float
    name: str = ""


def julian_day(day: date) -> float:
    year, month = day.year, day.month
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    return (math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1))
            + day.day + b - 1524.5)


def sun_position(jd: float) -> tuple[float, float]:
    """The sun's declination and the equation of time, both for noon UTC on that day."""
    d = jd - 2451545.0
    mean_anomaly = (357.529 + 0.98560028 * d) % 360
    mean_longitude = (280.459 + 0.98564736 * d) % 360
    apparent_longitude = (mean_longitude
                          + 1.915 * math.sin(math.radians(mean_anomaly))
                          + 0.020 * math.sin(math.radians(2 * mean_anomaly))) % 360
    obliquity = 23.439 - 0.00000036 * d

    declination = math.degrees(math.asin(
        math.sin(math.radians(obliquity)) * math.sin(math.radians(apparent_longitude))))
    right_ascension = math.degrees(math.atan2(
        math.cos(math.radians(obliquity)) * math.sin(math.radians(apparent_longitude)),
        math.cos(math.radians(apparent_longitude)))) % 360
    equation_of_time = (mean_longitude - right_ascension + 180) % 360 - 180
    return declination, equation_of_time / 15   # in hours


def hour_angle(latitude: float, declination: float, altitude: float) -> float | None:
    """Hours either side of noon at which the sun sits at [altitude] degrees. None in the far
    north or south in summer, when the sun never gets that low."""
    lat, dec = math.radians(latitude), math.radians(declination)
    value = ((math.sin(math.radians(altitude)) - math.sin(lat) * math.sin(dec))
             / (math.cos(lat) * math.cos(dec)))
    if not -1 <= value <= 1:
        return None
    return math.degrees(math.acos(value)) / 15


def asr_altitude(latitude: float, declination: float, shadow: int) -> float:
    """How high the sun sits when a stick's shadow has grown by [shadow] times its length."""
    noon_zenith = abs(latitude - declination)
    return math.degrees(math.atan(1 / (shadow + math.tan(math.radians(noon_zenith)))))


# At Bury's latitude the sun does not get 18 degrees below the horizon between about 14 May and
# 30 July -- it never gets properly dark -- so Fajr and Isha have no moment to be at and the sums
# correctly return nothing. That is honest and useless: the mat would be blank for eleven weeks
# of the year in the place it lives. Every mosque in northern England uses some convention for
# those weeks, and they give noticeably different answers.
#
#   "none"          leave them empty, which is what the mat did before
#   "middle"        never before, or after, the middle of the night
#   "seventh"       never further from sunrise, or sunset, than a seventh of the night
#   "angle"         the same, with the method's own angle as a share of 60
#   "nearest_day"   Aqrab al-Ayyam: use the times from the closest date on which there WAS a
#                   Fajr and an Isha -- so late April's times are held through the summer
#
# Which convention to follow is a question for a teacher, not for arithmetic, so it is a setting
# rather than something decided here. Harry's answer for this mat is Aqrab al-Ayyam.
HIGH_LATITUDE = ("none", "nearest_day", "middle", "seventh", "angle")
# How far to look for a day that had one. Chosen by measuring, not by taste: the furthest any
# day has to reach is 40 days at Bury, 49 at Glasgow, 62 at Lerwick in Shetland -- the furthest
# north anyone in Britain lives -- and 74 at Reykjavik. Ninety covers all of those with room,
# and refuses beyond them: inside the Arctic circle the nearest night can be months away, and a
# time carried three months is not "the nearest day" in any sense worth the name. There, nothing
# is the honest answer and another convention is needed.
NEAREST_LIMIT = 90


def _hours(day: date, place: Place, school: str, utc_offset_hours: float,
           method: Method = METHODS["mwl"]) -> dict[str, float | None]:
    """Each prayer as hours after midnight, before any high-latitude rule is applied."""
    # WHERE THE SUN IS WHEN IT HAPPENS, not where it was at midnight (3.47). It moves enough in a day to
    # matter: with midnight's, Maghrib at Bury came out up to two minutes early in spring, which is when
    # Ramadan falls, and two late in autumn. So each time is found, and then found again from there.
    start = julian_day(day)

    def at(guess: float, wanted) -> float | None:
        """The hour, by this clock, at which [wanted] is so."""
        for _ in range(6):
            declination, eq_time = sun_position(start + (guess - utc_offset_hours) / 24)
            noon = 12 - place.longitude / 15 - eq_time + utc_offset_hours
            gap = wanted(declination)
            if gap is None:
                return None
            guess = noon + gap
        return guess

    def low(angle: float, side: int):
        def wanted(declination: float) -> float | None:
            gap = hour_angle(place.latitude, declination, -angle)
            return None if gap is None else side * gap
        return wanted

    def shadow(declination: float) -> float | None:
        return hour_angle(place.latitude, declination,
                          asr_altitude(place.latitude, declination, ASR_SHADOW.get(school, 2)))

    noon = 12 - place.longitude / 15 + utc_offset_hours
    return {
        "fajr": at(noon - 6, low(method.fajr, -1)),
        "sunrise": at(noon - 6, low(SUNSET_ANGLE, -1)),
        "dhuhr": at(noon, lambda _declination: 0.0),
        "asr": at(noon + 3, shadow),
        "maghrib": at(noon + 6, low(SUNSET_ANGLE, 1)),
        "isha": at(noon + 6, low(method.isha, 1)),
    }


def nearest_day_with(day: date, place: Place, school: str, utc_offset_hours: float,
                     which: str, method: Method = METHODS["mwl"]) -> tuple[float, date] | None:
    """The closest date either side of `day` on which `which` has a time, and that time.

    The borrowed time is worked out with the TARGET day's offset from UTC, not the borrowed
    day's. Otherwise a time carried across the start or end of British Summer Time would arrive
    an hour out -- which would not show up at Bury, where the gap sits in the middle of summer,
    but would further north where the gap is wider.
    """
    for step in range(1, NEAREST_LIMIT + 1):
        for other in (day - timedelta(days=step), day + timedelta(days=step)):
            value = _hours(other, place, school, utc_offset_hours, method)[which]
            if value is not None:
                return value, other
    return None


def _along(days: int, stops: tuple) -> float:
    """A value between the stops, which are 91, 46, 46, 46, 46 and 91 days apart."""
    a, b, c, d = stops
    for start, length, one, two in ((0, 91, a, b), (91, 46, b, c), (137, 46, c, d),
                                    (183, 46, d, c), (229, 46, c, b)):
        if days < start + length:
            return one + (two - one) * (days - start) / length
    return b + (a - b) * (days - 275) / 91


def seasons(day: date, latitude: float) -> tuple[float, float]:
    """The Moonsighting Committee's most minutes from Fajr to sunrise, and from sunset to Isha,
    by how long it is since the winter solstice (the summer one south of the equator)."""
    leap = day.year % 4 == 0 and (day.year % 100 != 0 or day.year % 400 == 0)
    whole, of_year = (366 if leap else 365), day.timetuple().tm_yday
    if latitude >= 0:
        since = of_year + 10
        since -= whole if since >= whole else 0
    else:
        since = of_year - (173 if leap else 172)
        since += whole if since < 0 else 0
    far = abs(latitude) / 55
    return (_along(since, tuple(75 + n * far for n in (28.65, 19.44, 32.74, 48.10))),
            _along(since, tuple(75 + n * far for n in (25.60, 2.05, -9.21, 6.14))))


def _keep_to_the_night(hours: dict, day: date, place: Place, school: str, offset: float,
                       method: Method, rule: str) -> None:
    """Fajr no earlier, and Isha no later, than the rule's share of the night."""
    sunrise, sunset = hours["sunrise"], hours["maghrib"]
    if sunrise is None or sunset is None:
        return
    after = _hours(day + timedelta(days=1), place, school, offset, method)["sunrise"]
    night = (after if after is not None else sunrise) + 24 - sunset
    if method.seasons:
        morning, evening = (n / 60 for n in seasons(day, place.latitude))
        if place.latitude >= 55:
            hours["fajr"], hours["isha"] = sunrise - night / 7, sunset + night / 7
    else:
        share = {"middle": (1 / 2, 1 / 2), "seventh": (1 / 7, 1 / 7),
                 "angle": (method.fajr / 60, method.isha / 60)}.get(rule)
        if share is None:
            return
        morning, evening = share[0] * night, share[1] * night
    if hours["fajr"] is None or hours["fajr"] < sunrise - morning:
        hours["fajr"] = sunrise - morning
    if method.after is None and (hours["isha"] is None or hours["isha"] > sunset + evening):
        hours["isha"] = sunset + evening


#: The most a family can move a prayer: further than this is a slip of the finger.
MOST_MOVED = 120


def moved(changes: dict | None, prayer: str, day: date) -> int:
    """How many minutes this prayer is moved on this day.

    A change is kept with the day it was made for, and carries on until the next one. So copying
    a mosque's timetable is a touch only on the days where the difference changes."""
    minutes = 0
    for since, by in sorted((changes or {}).get(prayer, [])):
        if since > day.isoformat():
            break
        minutes = by
    return max(-MOST_MOVED, min(MOST_MOVED, int(minutes)))


def times_for(day: date, place: Place, school: str = "hanafi",
              utc_offset_hours: float | None = None,
              high_latitude: str = "nearest_day", method: str = "mwl",
              changes: dict | None = None, ramadan: bool = False) -> dict[str, time | None]:
    """Each prayer's start, in local clock time.

    Where the sun never reaches the angle, the high-latitude rule decides what to show: nothing,
    the nearest day that did have one, or a share of the night.

    MAGHRIB IS ROUNDED UP AND NEVER DOWN (3.47): people break their fast by it, and to the nearest minute
    was up to half a minute before the sun had set. The others go to the nearest, as they always have.
    """
    if utc_offset_hours is None:
        utc_offset_hours = local_utc_offset(day)
    way = METHODS.get(method, METHODS["mwl"])
    hours = _hours(day, place, school, utc_offset_hours, way)
    if way.after is not None:
        hours["isha"] = (None if hours["maghrib"] is None
                         else hours["maghrib"] + way.after[1 if ramadan else 0] / 60)
    if way.seasons or high_latitude in ("middle", "seventh", "angle"):
        _keep_to_the_night(hours, day, place, school, utc_offset_hours, way, high_latitude)
    if high_latitude == "nearest_day" and not way.seasons:
        for which in ("fajr", "isha"):
            if hours[which] is None:
                found = nearest_day_with(day, place, school, utc_offset_hours, which, way)
                if found is not None:
                    hours[which] = found[0]
    added = {"dhuhr": way.dhuhr, "maghrib": way.maghrib}
    return {name: _clock(value, added.get(name, 0) + moved(changes, name, day), name == "maghrib")
            for name, value in hours.items()}


def _clock(hours: float | None, more: int = 0, up: bool = False) -> time | None:
    if hours is None:
        return None
    whole = math.ceil(hours * 60 - 1e-6) if up else round(hours * 60)
    minutes = (whole + more) % (24 * 60)
    return time(minutes // 60, minutes % 60)


def local_utc_offset(day: date) -> float:
    """The machine's own offset from UTC on that day, so British Summer Time is handled."""
    moment = datetime.combine(day, time(12, 0)).astimezone()
    offset = moment.utcoffset() or timedelta(0)
    return offset.total_seconds() / 3600


# Each prayer may be prayed from its own time until the next thing starts. Fajr ends at sunrise,
# and after sunrise there is no prayer to be praying until Dhuhr.
WINDOW_ENDS = {"fajr": "sunrise", "dhuhr": "asr", "asr": "maghrib", "maghrib": "isha", "isha": "fajr"}


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def current_prayer(now: datetime, times: dict[str, time | None]) -> str | None:
    """Which prayer may be prayed right now, or None between sunrise and Dhuhr, when none may.

    Isha runs through the night until Fajr. A prayer whose time cannot be worked out at this
    latitude (far north in summer) has no window.
    """
    minute = _minutes(now.time())
    for prayer, ends_at in WINDOW_ENDS.items():
        start, end = times.get(prayer), times.get(ends_at)
        if start is None or end is None:
            continue
        begins, finishes = _minutes(start), _minutes(end)
        if begins < finishes:
            if begins <= minute < finishes:
                return prayer
        elif minute >= begins or minute < finishes:   # runs past midnight
            return prayer
    return None


def next_prayer(now: datetime, times: dict[str, time | None]) -> str | None:
    for name in PRAYERS:
        if times.get(name) is not None and times[name] > now.time():
            return name
    return "fajr" if times.get("fajr") is not None else None


def day_fraction(now: datetime, times: dict[str, time | None]) -> tuple[bool, float]:
    """Whether the sun is up, and how far through the day (or the night) we are, 0 to 1.

    Used to place the sun or the moon in the sky behind the mosque.
    """
    sunrise, sunset = times.get("sunrise"), times.get("maghrib")
    minute = _minutes(now.time())
    if sunrise is None or sunset is None:
        return (True, 0.5) if sunrise is not None else (False, 0.5)
    up, down = _minutes(sunrise), _minutes(sunset)
    if up <= minute < down:
        return True, (minute - up) / max(1, down - up)
    night = (24 * 60 - down) + up
    since = (minute - down) if minute >= down else (24 * 60 - down + minute)
    return False, since / max(1, night)
