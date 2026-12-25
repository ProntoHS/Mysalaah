"""The rules of the game, the cities, and the directions between them, with no screen.

mode 'light': turn the mihrab to face Makkah from ten cities, the nearest first.
mode 'where': a mihrab already faces Makkah. Which of four cities is it in?
mode 'sky':   the direction is given, but there is no compass: find it from the sun, a shadow or the North Star.
"""
import math, random
RAD = math.pi/180; EARTH = 6371.
KAABA = (21.4225, 39.8262)
MODES = ('light', 'where', 'sky'); ROUNDS = dict(light=10, where=6, sky=6)
NEAR_ENOUGH = 15.                       # degrees either side that count as right
SPOT_ON = 4.
POINTS = ('n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw')
SIGNS = ('noon', 'sunrise', 'sunset', 'star')
# where each city is, and what stands around it: t tall buildings, p palms, f fir trees, s the sea, h hills
CITIES = dict(
    madinah=(24.47, 39.61, 'ph'), cairo=(30.04, 31.24, 'p'), baghdad=(33.31, 44.37, 'p'), khartoum=(15.50, 32.56, 'p'), istanbul=(41.01, 28.98, 'sh'), nairobi=(-1.29, 36.82, 'th'), zanzibar=(-6.16, 39.19, 'ps'),
    samarkand=(39.65, 66.96, 'h'), lahore=(31.55, 74.34, 'p'), delhi=(28.61, 77.21, 'p'), sarajevo=(43.86, 18.41, 'fh'), cordoba=(37.88, -4.78, 'h'), fez=(34.03, -5.00, 'ph'), london=(51.51, -.13, 'tf'), dhaka=(23.81, 90.41, 'pt'), timbuktu=(16.77, -3.01, 'p'),
    capetown=(-33.92, 18.42, 'sh'), xian=(34.34, 108.94, 'th'), jakarta=(-6.21, 106.85, 'tps'), tokyo=(35.68, 139.69, 'tf'), newyork=(40.71, -74.01, 'ts'), losangeles=(34.05, -118.24, 'tph'), saopaulo=(-23.55, -46.63, 'tp'), sydney=(-33.87, 151.21, 'ts'))
ROUND_EARTH = ('newyork', 'losangeles')              # one of these is always the last: from here the shortest way surprises people

def bearing(a, b=KAABA):
    """The way to set off from a along the shortest path to b, in degrees clockwise from north."""
    p, r, d = a[0]*RAD, b[0]*RAD, (b[1]-a[1])*RAD
    return math.degrees(math.atan2(math.sin(d)*math.cos(r), math.cos(p)*math.sin(r)-math.sin(p)*math.cos(r)*math.cos(d))) % 360
def arc(a, b=KAABA):
    """How far apart two places are, as an angle at the middle of the Earth, in radians."""
    p, r, d = a[0]*RAD, b[0]*RAD, (b[1]-a[1])*RAD; return math.acos(max(-1., min(1., math.sin(p)*math.sin(r)+math.cos(p)*math.cos(r)*math.cos(d))))
def km(a, b=KAABA): return arc(a, b)*EARTH
def along(a, way, far):
    """Where you come to, setting off from a in a direction and keeping straight on for an angle `far` (radians)."""
    p, w = a[0]*RAD, way*RAD; r = math.asin(math.sin(p)*math.cos(far)+math.cos(p)*math.sin(far)*math.cos(w)); d = math.atan2(math.sin(w)*math.sin(far)*math.cos(p), math.cos(far)-math.sin(p)*math.sin(r))
    return r/RAD, (a[1]+d/RAD+540) % 360-180
def off(a, b): return (a-b+180) % 360-180                 # from b round to a, -180 to 180, to the right is positive
def point(way): return POINTS[int((way+22.5)//45) % 8]
def on_flat_map(a):
    """The way Makkah seems to be on a flat map."""
    return math.degrees(math.atan2(KAABA[1]-a[1], KAABA[0]-a[0])) % 360

class Game:
    def __init__(self): self.home = None; self.clear()
    def clear(self): self.mode = ''; self.list = []; self.at = 0; self.stars = 0; self.slips = 0; self.clue = 0; self.seed = 0; self.gone = []
    def set_home(self, lat, lon):
        """The user's own town: the first place in 'Light the world'. None for no home, or too close to Makkah for the direction to mean much."""
        self.home = (float(lat), float(lon), 'fh') if lat is not None and abs(lat) < 80 and km((lat, lon)) > 60 else None
        if self.home is None and 'home' in self.list: self.clear()
    def place(self, c): return self.home if c == 'home' else CITIES[c]
    def way(self, c): return bearing(self.place(c))
    def new(self, mode, rnd=random):
        self.clear(); self.mode = mode; self.seed = rnd.randrange(1, 10**9); far = lambda c: km(CITIES[c])
        if mode == 'light':
            last = rnd.choice(ROUND_EARTH); pool = [c for c in CITIES if c not in ROUND_EARTH and not (self.home and km(self.home, CITIES[c]) < 300)]; n = 8 if self.home else 9; pool.sort(key=far); k = len(pool)/n
            self.list = (['home'] if self.home else [])+[rnd.choice(pool[round(i*k):round((i+1)*k)]) for i in range(n)]+[last]             # spread from near to far
        elif mode == 'where': self.list = rnd.sample([c for c in CITIES if c != 'madinah'], ROUNDS[mode])
        else: self.list = rnd.sample([c for c, q in CITIES.items() if 25 < q[0] < 45], ROUNDS[mode])
    @property
    def total(self): return len(self.list)
    @property
    def done(self): return bool(self.mode) and self.at >= len(self.list)
    @property
    def target(self): return self.list[self.at] if self.mode and not self.done else None
    def _rnd(self, k=0): return random.Random(self.seed*41+self.at*7+k)
    @property
    def sign(self):
        """In 'sky', what there is to go by. All four come up in every game."""
        r = random.Random(self.seed); l = list(SIGNS)+r.sample(SIGNS, 2); r.shuffle(l); return l[min(self.at, 5)] if self.mode == 'sky' else ''
    @property
    def start(self):
        """Which way the mihrab faces to begin with: never close to right."""
        c = self.target
        if not c: return 180.
        return self.way(c) if self.mode == 'where' else (self.way(c)+self._rnd().choice((-1, 1))*self._rnd(1).uniform(75, 150)) % 360
    def options(self):
        """In 'where', four cities whose qiblas are well apart."""
        if self.mode != 'where' or self.done: return []
        r = self._rnd(2); l = [self.target]; pool = [c for c in CITIES if c != 'madinah']; r.shuffle(pool)
        for gap in (38, 28, 20):
            for c in pool:
                if len(l) < 4 and c not in l and all(abs(off(self.way(c), self.way(q))) > gap for q in l): l.append(c)
        r.shuffle(l); return l
    def _right(self): star = not self.slips; self.stars += star; self.at += 1; self.slips = 0; self.clue = 0; self.gone = []; return star
    def _wrong(self): self.slips += 1; self.hint()
    def send(self, way):
        """The light is sent this way. Returns (right, first try, degrees out: positive is too far to the right)."""
        if self.mode not in ('light', 'sky') or self.done: return False, False, 0.
        d = off(way, self.way(self.target))
        if abs(d) <= NEAR_ENOUGH: return True, self._right(), d
        self._wrong(); return False, False, d
    def choose(self, c):
        """In 'where', a city was chosen."""
        if self.mode != 'where' or self.done or c in self.gone: return False, False
        if c == self.target: return True, self._right()
        self.gone.append(c); self._wrong(); return False, False
    def hint(self): self.clue = min(2, self.clue+1)
    def dump(self): return dict(mode=self.mode, list=self.list, at=self.at, stars=self.stars, slips=self.slips, clue=self.clue, seed=self.seed, gone=self.gone) if self.mode else {}
    def load(self, d):
        """Carry on a saved game. Anything damaged is ignored and leaves no game."""
        self.clear()
        try:
            ok = (d['mode'] in MODES and all(type(d[k]) is int for k in ('at', 'stars', 'slips', 'clue', 'seed')) and len(d['list']) == ROUNDS[d['mode']] == len(set(d['list'])) and all(c in CITIES or (c == 'home' and self.home) for c in d['list'])
                  and 0 <= d['stars'] <= d['at'] <= len(d['list']) and 0 <= d['clue'] <= 2 and d['slips'] >= 0 and all(c in CITIES for c in d['gone']))
        except (KeyError, TypeError): return False
        if not ok: return False
        for k in ('mode', 'at', 'stars', 'slips', 'clue', 'seed'): setattr(self, k, d[k])
        self.list = list(d['list']); self.gone = list(d['gone'])
        if self.target in self.gone: self.clear(); return False
        return True
