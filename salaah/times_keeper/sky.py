"""Where the sun is, and when each prayer begins. No screen, and no other packages.

A Day is one day in one place. Its hours are ordinary clock hours (13.5 is half past one); after midnight they carry on past 24.
Prayer times can be given by the app, and then they are used as they are, so the game always agrees with the mat.
Without them they are worked out here, the way the app does it: Muslim World League angles (18 and 17 degrees) and Hanafi Asr.
"""
import math
from datetime import date

PRAYERS = ('fajr', 'dhuhr', 'asr', 'maghrib', 'isha')
RAD = math.pi/180
STICK = 1.7                    # height of the stick in metres
HORIZON = -.833                # the sun's middle, in degrees, when its top edge touches the horizon

def sun_of(day):
    """The sun's declination in degrees, and how many minutes a sundial is ahead of the clock, for a date."""
    n = (day-date(2000, 1, 1)).days; g = RAD*(357.529+.98560028*n); q = 280.459+.98564736*n; l = RAD*(q+1.915*math.sin(g)+.02*math.sin(2*g)); e = RAD*23.439
    ra = math.degrees(math.atan2(math.cos(e)*math.sin(l), math.cos(l)))/15; eq = (q/15-ra+12) % 24-12; return math.degrees(math.asin(math.sin(e)*math.sin(l))), eq*60

class Day:
    def __init__(self, lat, declination, noon=12., times=None, asr=2, angles=(18, 17)):
        """asr: 2 for Hanafi (the shadow is twice the stick, added to its noon length), 1 for the other schools.
        times: {'fajr': 6.53, 'dhuhr': 12.2, ...} in hours, from the app. Any that are missing are worked out."""
        s = self; s.lat, s.dec, s.noon, s.factor = lat, max(-23.44, min(23.44, declination)), noon, asr; s.high = 90-abs(s.lat-s.dec)
        up = s._half(HORIZON); s.sunrise, s.sunset = noon-up, noon+up; night = 24-2*up; f, i = s._half(-angles[0], None), s._half(-angles[1], None)
        # where the sky never gets fully dark, share out the night instead: an eighth of it before Isha and after the start of Fajr's light
        s.start = dict(fajr=noon-f if f else s.sunrise-night/3.2, dhuhr=noon+1/30, asr=noon+s._half(s.asr_height), maghrib=s.sunset, isha=noon+i if i else s.sunset+night/3.2)
        if times:
            t = {k: float(times[k]) for k in PRAYERS if times.get(k) is not None}
            if 'isha' in t and t['isha'] < noon: t['isha'] += 24
            if 'fajr' in t and t['fajr'] > noon: t['fajr'] -= 24
            new = dict(s.start, **t); order = [new['fajr'], s.sunrise, new['dhuhr'], new['asr'], new['maghrib'], new['isha']]
            if all(b-a > .02 for a, b in zip(order, order[1:])) and abs(new['maghrib']-s.sunset) < .5 and abs(new['dhuhr']-noon) < .5: s.start = new      # anything odd is ignored
        s.first, s.last = s.start['fajr']-1.2, s.start['isha']+1.3
    @classmethod
    def at(cls, lat, lon, day, offset, times=None, asr=2):
        """A real day. offset: hours the clock is ahead of UTC there that day."""
        dec, eq = sun_of(day); return cls(lat, dec, 12+offset-lon/15-eq/60, times, asr)
    def _half(self, height, never=0.):
        """Hours from noon until the sun is at this height. `never` if it does not get there: or, for the ordinary ones, the nearest it can."""
        a, d, h = self.lat*RAD, self.dec*RAD, height*RAD; c = (math.sin(h)-math.sin(a)*math.sin(d))/max(1e-6, math.cos(a)*math.cos(d))
        if abs(c) > 1 and never is None: return None
        return math.degrees(math.acos(max(-1, min(1, c))))/15
    @property
    def noon_shadow(self): return STICK/math.tan(max(1., self.high)*RAD)
    @property
    def asr_shadow(self): return self.noon_shadow+self.factor*STICK
    @property
    def asr_height(self): return math.degrees(math.atan(1/(self.factor+1/math.tan(max(1., self.high)*RAD))))
    def sun(self, t):
        """Height above the horizon, and direction clockwise from north, both in degrees."""
        a, d, h = self.lat*RAD, self.dec*RAD, (t-self.noon)*15*RAD; up = math.asin(math.sin(a)*math.sin(d)+math.cos(a)*math.cos(d)*math.cos(h))
        return math.degrees(up), math.degrees(math.atan2(-math.cos(d)*math.sin(h), math.sin(d)*math.cos(a)-math.cos(d)*math.cos(h)*math.sin(a))) % 360
    def shadow(self, t): h = self.sun(t)[0]; return STICK/math.tan(h*RAD) if h > .5 else None
    def light(self, t):
        """How far the sky is into the day: the sun's height, but below the horizon it is stretched so that -17 always falls on Fajr and Isha."""
        h = self.sun(t)[0]; am = t < self.noon; edge, dark = (self.sunrise, self.start['fajr']) if am else (self.sunset, self.start['isha'])
        if (t > edge if am else t < edge): return max(h, HORIZON)
        return HORIZON-(17+HORIZON)*abs(t-edge)/max(.1, abs(dark-edge))
    def window(self, t):
        """Which prayer it is time for. 'morning' between sunrise and Dhuhr; 'night' before Fajr."""
        if t < self.start['fajr']: return 'night'
        if t < self.sunrise: return 'fajr'
        if t < self.start['dhuhr']: return 'morning'
        return [p for p in PRAYERS[1:] if t >= self.start[p]][-1]
    def ends(self, p): return self.sunrise if p == 'fajr' else self.last if p == 'isha' else self.start[PRAYERS[PRAYERS.index(p)+1]]
def clock(t): m = round(t*60) % 1440; return '%02d:%02d' % (m//60, m % 60)
