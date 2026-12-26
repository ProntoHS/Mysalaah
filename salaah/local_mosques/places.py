"""The mosques in the app's own file, and what may honestly be said about how far they are.

The mat knows only the middle of your postcode area, not your house. Half the time that is within half a mile of the truth, and
nine times in ten within a mile and a quarter. So nothing here is said more finely than "a mile or less"."""
import json, math
MILE = 1.609344
MOST = 25                               # five pages of five
FAR = 150.                              # miles: beyond this the mat is not where the list is
RINGS = (1, 2, 3, 5, 10, 15, 20, 30, 40, 50, 75, 100, 150)

def miles(la1, lo1, la2, lo2):
    a, b = math.radians(la1), math.radians(la2); h = math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(lo2-lo1)/2)**2; return 2*6371/MILE*math.asin(math.sqrt(h))
def bearing(la1, lo1, la2, lo2):
    """Which way it lies, in turns of a clock: 0 is north, and a quarter of the way round is east. In radians."""
    a, b, d = math.radians(la1), math.radians(la2), math.radians(lo2-lo1); return math.atan2(math.sin(d)*math.cos(b), math.cos(a)*math.sin(b)-math.sin(a)*math.cos(b)*math.cos(d)) % (2*math.pi)
def rough(d):
    """The number of miles to say. 0 means a mile or less."""
    return 0 if d < 1 else max(1, round(d)) if d < 22.5 else 5*round(d/5)

class Place:
    def __init__(self, p):
        g = lambda k: ' '.join(str(p.get(k) or '').split()); self.name, self.street, self.town, self.postcode, self.phone = map(g, ('name', 'street', 'town', 'postcode', 'phone')); self.lat, self.lon = float(p['lat']), float(p['lon'])
        self.key = self.name+'|'+self.postcode                               # the file's own numbers may change when it is made again; a name and a postcode do not
        self.look = sum(map(ord, self.key)) % 3                              # which of the three little mosques stands for it. It says nothing about the real one
    @property
    def address(self): return ', '.join(x for x in (self.street, self.town, self.postcode.replace(' ', '\u00a0')) if x)
    @property
    def way(self): return f'https://www.google.com/maps/dir/?api=1&destination={self.lat:.5f},{self.lon:.5f}'
    @property
    def ring(self):
        n = ''.join(c for c in self.phone if c.isdigit()); return 'tel:+44'+n[1:] if len(n) in (10, 11) and n[0] == '0' else ''

class Places:
    def __init__(self, path):
        """path: the app's assets/content/local/places.json. Missing or broken: no places, and the page says so."""
        self.all = []
        try:
            with open(path, encoding='utf-8') as f: rows = json.load(f).get('places') or []
        except (OSError, ValueError, AttributeError): return
        for p in rows:
            try: q = Place(p)
            except (KeyError, TypeError, ValueError, AttributeError): continue
            if q.name: self.all.append(q)
        self.by = {q.key: q for q in self.all}
    by = {}
    def near(self, lat, lon, most=MOST):
        """[(miles, place)], the nearest first. However far the nearest is, it is there, unless the mat is not in this country at all."""
        if lat is None or lon is None: return []
        l = sorted(((miles(lat, lon, p.lat, p.lon), p.key, p) for p in self.all), key=lambda t: t[:2])[:most]; return [(d, p) for d, _, p in l if d <= FAR]

def ring_for(d): return next((r for r in RINGS if d <= r), RINGS[-1])

def spread(items, rx, ry, wide, high, clear, edge, keep=()):
    """Where each stands on the picture, from the middle of it. items: [(miles, bearing)]. rx, ry: the ring, which is a circle lying on the ground and so looks flatter.
    The way each one lies is as near true as there is room for. How far is true to the ring, but the near ones are drawn a little further out, so that there is room for them. Then any that stand on one another are moved
    apart, as little as will do. wide, high: the room each needs. clear: the room kept round your own house. edge: (left, top, right, bottom) of where they may stand. keep: points to stay clear of."""
    ring = ring_for(max((d for d, _ in items), default=1)); want = []
    for i, (d, b) in enumerate(items): r = max(.40, min(1.12, (d/ring)**.6)); want.append((rx*r*math.sin(b), -ry*r*math.cos(b)))
    at = [list(p) for p in want]; n = len(at)
    for turn in range(400):
        moved = 0.
        for i in range(n):
            for j in range(i):
                dx, dy = (at[i][0]-at[j][0])/wide, (at[i][1]-at[j][1])/high; d = math.hypot(dx, dy)
                if d < 1.:
                    if d < 1e-6: a = 2.4*(i+1); dx, dy, d, g = math.sin(a), math.cos(a), 1., .5
                    else: g = (1.-d)/2
                    k = g/d*1.02; at[i][0] += dx*k*wide; at[i][1] += dy*k*high; at[j][0] -= dx*k*wide; at[j][1] -= dy*k*high; moved = max(moved, g)
        for i in range(n):
            x, y = at[i]; d = math.hypot(x/clear[0], y/clear[1])
            if d < 1.: x, y = (x/d, y/d) if d > 1e-6 else (0., -clear[1]); moved = max(moved, 1-d)
            for a, b in keep:
                u, v = (x-a)/(wide*.86), (y-b)/(high*.86); d = math.hypot(u, v)
                if 1e-6 < d < 1.: x, y = a+u/d*wide*.86, b+v/d*high*.86; moved = max(moved, 1-d)
            at[i] = [max(edge[0], min(edge[2], x)), max(edge[1], min(edge[3], y))]
        if moved < .004: break
    return [tuple(p) for p in at], ring
