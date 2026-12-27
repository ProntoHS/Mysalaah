"""Where the sun is, and so where each prayer is beginning. Worked out here, with no internet.

The sums are the app's own (salaah/prayer_times.py: Muslim World League, 18 and 17 degrees), so that a town here and a mat that follows it say the same. Other countries have their own ways of
working out Fajr, Isha and Asr, and mosques have their own timetables, so for anywhere but home these are rough, and the page says so."""
import datetime, math
RAD = math.pi/180
PRAYERS = ('fajr', 'dhuhr', 'asr', 'maghrib', 'isha')
UTC = datetime.timezone.utc

def sun(day, hour=0.):
    """The sun on a day: how far north it stands, in degrees, and how far it runs ahead of the clock, in hours."""
    d = day.toordinal()+1721424.5-2451545.+hour/24; m = (357.529+.98560028*d) % 360; l = (280.459+.98564736*d) % 360; a = (l+1.915*math.sin(m*RAD)+.020*math.sin(2*m*RAD)) % 360; o = 23.439-.00000036*d; dec = math.degrees(math.asin(math.sin(o*RAD)*math.sin(a*RAD)))
    r = math.degrees(math.atan2(math.cos(o*RAD)*math.sin(a*RAD), math.cos(a*RAD))) % 360; return dec, ((l-r+180) % 360-180)/15
def over(now):
    """The place that has the sun straight above it."""
    now = now.astimezone(UTC); dec, eq = sun(now.date()); h = now.hour+now.minute/60+now.second/3600; return dec, ((12-eq-h)*15+180) % 360-180
def gap(lat, dec, height):
    """Hours from noon until the sun is this high, or None if it never is."""
    v = (math.sin(height*RAD)-math.sin(lat*RAD)*math.sin(dec*RAD))/(math.cos(lat*RAD)*math.cos(dec*RAD)); return math.degrees(math.acos(v))/15 if -1 <= v <= 1 else None
def after_noon(prayer, lat, dec, shadow=2):
    """Hours after the sun is highest that a prayer begins. Below nought for Fajr."""
    if prayer == 'dhuhr': return 0.
    if prayer == 'asr': return gap(lat, dec, math.degrees(math.atan(1/(shadow+math.tan(abs(lat-dec)*RAD)))) if abs(lat-dec) < 89 else 0.)
    g = gap(lat, dec, dict(fajr=-18., maghrib=-.833, isha=-17., sunrise=-.833)[prayer]); return None if g is None else -g if prayer in ('fajr', 'sunrise') else g
def begins(prayer, lat, lon, day, shadow=2, borrow=False, times=6):
    """Hours after midnight UTC on that day, or None. borrow: where the night never grows dark, take the nearest day on which it does, as the app does."""
    for step in range(91 if borrow else 1):
        for d in ((step,) if not step else (-step, step)):
            on = day+datetime.timedelta(days=d); at = 12-lon/15+dict(fajr=-6., sunrise=-6., asr=3., maghrib=6., isha=6.).get(prayer, 0.)
            for _ in range(times):      # where the sun is when it happens, as the app has it since 3.47
                dec, eq = sun(on, at); g = after_noon(prayer, lat, dec, shadow)
                if g is None: break
                at = 12-lon/15-eq+g
            if g is not None: return at
def line(prayer, now, shadow=2, step=4):
    """The line on the earth along which a prayer is beginning at this moment: [(lat, lon)], from the south."""
    now = now.astimezone(UTC); dec, eq = sun(now.date()); h = now.hour+now.minute/60+now.second/3600; out = []
    for lat in range(-68, 69, step):
        g = after_noon(prayer, lat, dec, shadow)
        if g is not None and abs(g) < 10.4: out.append((lat, ((12-eq+g-h)*15+180) % 360-180))
    return out
