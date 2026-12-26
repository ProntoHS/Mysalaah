"""The towns of the world, from the app's own file (assets/content/cities.json, GeoNames, CC BY 4.0), biggest first."""
import datetime, json, unicodedata
from .globe import vector
from .sky import UTC
# What a town is called here, where the file has it otherwise. A blank country is not shown.
CALLED = {('Mecca', 'SA'): 'Makkah', ('Makkah', 'SA'): 'Makkah', ('Medina', 'SA'): 'Madinah', ('Jerusalem', 'IL'): 'Al-Quds', ('Jerusalem', 'PS'): 'Al-Quds', ('East Jerusalem', 'PS'): 'Al-Quds', ('West Jerusalem', 'IL'): 'Al-Quds', ('New York City', 'US'): 'New York'}
NO_COUNTRY = {'Al-Quds'}
# Where most people, or a great many, are Muslim: when a prayer is beginning, these come before a bigger town where few will be praying.
MOST = set('AF AL DZ AZ BH BD BA BN BF TD KM DJ EG GM GN ID IR IQ JO KZ XK KW KG LB LY MY MV ML MR YT MA NE NG OM PK PS QA SA SN SL SO SD SY TJ TN TR TM AE UZ EH YE'.split())
MANY = set('IN GB FR DE ET TZ KE UG CM CI GH TG BJ ER MZ MW RU GE BG MK ME CY SG TH PH LK MU RE SR GY TT FJ CA US ZA NL BE SE AU IL MM LR CF GW'.split())

def fold(s):
    if s.isascii(): return s.translate(BARE).lower().strip()
    return ''.join(c for c in unicodedata.normalize('NFKD', s.replace('ı', 'i').replace('ł', 'l').replace('ø', 'o')) if not unicodedata.combining(c) and c not in "'`’‘ʻʼ-.").lower().strip()
BARE = str.maketrans('', '', "'`-.")
class Town:
    __slots__ = 'name', 'code', 'country', 'lat', 'lon', 'tz', 'v', 'rank', '_zone'
    def __init__(self, name, code, country, lat, lon, tz, rank=0): self.name = CALLED.get((name, code), name); self.code = code; self.country = '' if self.name in NO_COUNTRY else country; self.lat, self.lon, self.tz, self.rank = float(lat), float(lon), tz, rank; self.v = vector(self.lat, self.lon); self._zone = None
    @property
    def key(self): return f'{self.name}|{self.lat:.2f}|{self.lon:.2f}'
    def zone(self):
        if self._zone is None:
            try: from zoneinfo import ZoneInfo; self._zone = ZoneInfo(self.tz)
            except Exception: self._zone = datetime.timezone(datetime.timedelta(hours=round(self.lon/15)))       # no time zones on this mat: go by the sun
        return self._zone
    def clock(self, now): return now.astimezone(self.zone())
    def keep(self): return [self.name, self.code, self.country, self.lat, self.lon, self.tz]

class Towns:
    def __init__(self, path):
        """Missing or broken: no towns, and the page does without them."""
        self.all = []; self.countries = {}; self._folded = []
        try:
            with open(path, encoding='utf-8') as f: d = json.load(f)
            self.countries = d.get('countries') or {}; rows = d.get('cities') or []
        except (OSError, ValueError, AttributeError): return
        self.rows = []
        for r in rows:
            try: self.rows.append((r[0], r[1], float(r[2]), float(r[3]), r[4], r[5] if len(r) > 5 and isinstance(r[5], list) else ()))
            except (IndexError, TypeError, ValueError): continue
        n = {}; keep = []                                                    # those a prayer may be seen to reach: the big ones, and the biggest few of every country
        for i, r in enumerate(self.rows):
            n[r[1]] = n.get(r[1], 0)+1
            if i < 700 or n[r[1]] <= 3: keep.append(i)
        self.all = [self.town(i) for i in keep]
    rows = ()
    def town(self, i): r = self.rows[i]; return Town(r[0], r[1], self.countries.get(r[1], ''), r[2], r[3], r[4], i)
    def prepare(self, n=1500):
        """Get the next n names ready to be looked through. True: there are more. So it can be done a little at a time, while the keyboard is opening."""
        f = self._folded; l = self.rows[len(f):len(f)+n]; f += [(fold(CALLED.get((r[0], r[1]), r[0])), tuple(fold(x) for x in (r[0], *r[5]))) for r in l]; return len(f) < len(self.rows)
    def find(self, typed, most=5):
        """The towns whose name, or another name for them, begins with what was typed. The biggest first."""
        t = fold(typed)
        if not t: return []
        while self.prepare(9999): pass
        out = []; seen = set()
        for own in (True, False):
            for i, (n, o) in enumerate(self._folded):
                if len(out) >= most: return out
                if n.startswith(t) == own and (own or any(x.startswith(t) for x in o)):
                    q = self.town(i); k = q.name, round(q.lat), round(q.lon)
                    if k not in seen: seen.add(k); out.append(q)
        return out
    def at(self, lat, lon, reach=5.):
        """The town a finger meant: the nearest, but a big town is easier to touch than a small one near it. None far out at sea."""
        import math; v = vector(lat, lon); c = max(.05, math.cos(math.radians(lat))); best = None
        for i, r in enumerate(self.rows[:9000]):
            if abs(r[2]-lat) > reach or abs((r[3]-lon+180) % 360-180)*c > reach: continue
            d = math.hypot(r[2]-lat, ((r[3]-lon+180) % 360-180)*c); s = d+(0 if i < 150 else .5 if i < 700 else 1.3 if i < 3000 else 2.)
            if d <= reach and (best is None or s < best[0]): best = s, i
        return self.town(best[1]) if best else None
