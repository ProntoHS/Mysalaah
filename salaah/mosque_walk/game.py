"""The rules of the walk, with no screen. The town itself is made in town.py.

First three things at home, then the door opens and you walk to the mosque. Good deeds are found on the way. There is no
clock. What is remembered at the end, for each town, is how many good deeds you did, and how few wrong turnings you took. Going up a side
street to do a good deed is never a wrong turning.
"""
import math, random
from .town import Town, SIZE, SIZES, LOOKS, DEEDS, S

MODES = ('walk', 'azaan', 'fajr')
READY = ('wudu', 'cap', 'mat')
STRIDE = .72                            # metres between footprints
KEEP = 3                                # how many walks each board remembers

class Game:
    def __init__(self): self.best = {}; self.clear()
    def clear(self):
        self.mode = ''; self.size = SIZE; self.place = getattr(self, 'place', 'east'); self.town = None; self.taken = []; self.out = False; self.done = []; self.wrong = 0; self.lost = None; self.helps = 0; self.arrived = False; self.trail = []; self.walked = {}; self.x = self.z = self.yaw = 0.; self.part = 0.; self.last = None; self.rank = None
    def new(self, mode, place='east', rnd=random, size=SIZE):
        self.clear(); self.mode, self.place, self.size = mode, place, size; self.town = Town(size, rnd.randrange(1, 10**8), place); self.x, z = self.town.home_mid; self.z = z+1.; self.yaw = 0.; self.last = self.town.tile(self.x, self.z)
    # ---- where things stand ----
    @property
    def ready(self): return len(self.taken) == len(READY)
    @property
    def many(self): return self.town.many if self.town else 0
    @property
    def left(self): return self.town.dist.get(self.last, self.town.long) if self.town else 0
    @property
    def share(self): """How much of the way is behind you, 0 to 1."""; return max(0., min(1., 1-self.left/self.town.long)) if self.town else 0.
    @property
    def steps(self): return len(self.trail)
    # ---- what you do ----
    def take(self, k):
        """One of the three things at home. True when it is the last."""
        if k in READY and k not in self.taken: self.taken.append(k); return self.ready
        return False
    def do(self, k):
        """A good deed."""
        if not self.out or k in self.done or k not in self.town.deeds: return False
        self.done.append(k)
        if self.lost: self.lost = None; self.wrong -= 1                      # it was not a wrong turning after all
        return True
    def move(self, x, z, yaw):
        """You are here now. Returns 'out' as you leave home, 'new' when you come into a street for the first time, or ''."""
        s = self; d = math.dist((x, z), (s.x, s.z)); s.yaw = yaw; t = s.town.tile(x, z); w = s.town.way; said = ''
        if s.out and w.get(t) != 'home':
            s.part += d
            while s.part >= STRIDE: s.part -= STRIDE; s.trail.append((round(x, 1), round(z, 1)))
        s.x, s.z = x, z
        if t == s.last or t not in w: return ''
        a, s.last = s.last, t
        if not s.out and w[t] != 'home': s.out = True; said = 'out'
        elif t not in s.walked: said = 'new'
        s.walked[t] = 1; da, db = s.town.dist.get(a), s.town.dist.get(t)
        if s.lost and db <= s.lost: s.lost = None                                # back where it went wrong
        elif not s.lost and da is not None and db > da and w[t] in ('street', 'bridge') and a in s.walked and len(s.town.near(a)) > 2: s.lost = da; s.wrong += 1
        return said
    def arrive(self):
        """Through the door. Returns the place on the board, from 0, or None."""
        s = self
        if s.arrived: return None
        s.arrived = True; me = [len(s.done), s.wrong, '']; l = s.board(); l.append(me); l.sort(key=lambda q: (-q[0], q[1], q is me)); at = next(i for i, q in enumerate(l) if q is me); del l[KEEP:]; s.rank = at if at < KEEP else None; return s.rank
    def board(self, mode=None, place=None):
        """The best walks of this kind in this town."""
        return self.best.setdefault(f'{mode or self.mode}-{place or self.place}', [])
    def sign(self, name):
        """Three letters beside the walk that has just been put on the board."""
        if self.arrived and self.rank is not None: self.board()[self.rank][2] = ''.join(c for c in name.upper() if 'A' <= c <= 'Z')[:3]
    # ---- saving ----
    def dump(self):
        s = self; d = dict(best={k: [list(q) for q in v] for k, v in s.best.items() if v}, place=s.place)
        if s.town: d['walk'] = dict(mode=s.mode, place=s.place, size=s.size, seed=s.town.seed, taken=list(s.taken), out=s.out, done=list(s.done), wrong=s.wrong, lost=s.lost, helps=s.helps, arrived=s.arrived, at=[round(s.x, 2), round(s.z, 2), round(s.yaw, 2)], walked=[list(t) for t in s.walked], trail=[v for p in s.trail for v in p])
        return d
    def load(self, d):
        """Carry on with a saved walk. Anything damaged is ignored: a bad walk leaves no walk, a bad board an empty one."""
        s = self; s.clear(); s.best = {}; d = d if isinstance(d, dict) else {}
        try:
            for k, l in (d.get('best') or {}).items():
                m, z = k.split('-')
                if z == SIZE: k = f'{m}-east'; z = 'east'                    # from before there were different towns. The boards of the small and the big town are let go
                if m in MODES and z in LOOKS: s.best[k] = [[int(a), int(b), str(c)[:3]] for a, b, c in l][:KEEP]
        except (TypeError, ValueError, AttributeError): s.best = {}
        if d.get('place') in LOOKS: s.place = d['place']
        try:
            w = d['walk']; num = lambda v: type(v) in (int, float) and math.isfinite(v)
            where = w.get('place', 'east')
            if w['mode'] not in MODES or where not in LOOKS or w['size'] not in SIZES or type(w['seed']) is not int or not 0 < w['seed'] < 10**8 or w['arrived'] is not False: raise ValueError
            t = Town(w['size'], w['seed'], where); x, z, yaw = w['at']; trail = w['trail']; walked = {(int(a), int(b)): 1 for a, b in w['walked']}
            if not (num(x) and num(z) and num(yaw) and all(map(num, trail)) and len(trail) % 2 == 0 and len(trail) < 40000 and set(walked) <= set(t.way) and set(w['taken']) <= set(READY) and set(w['done']) <= set(t.deeds) and type(w['wrong']) is int and w['wrong'] >= 0 and type(w['helps']) is int and (w['lost'] is None or num(w['lost']))): raise ValueError
            if len(set(w['taken'])) != len(w['taken']) or len(set(w['done'])) != len(w['done']) or not t.free(x, z) or (w['out'] and len(w['taken']) < 3) or (not w['out'] and t.way[t.tile(x, z)] != 'home'): raise ValueError
            s.mode, s.place, s.size, s.town, s.taken, s.out, s.done, s.wrong, s.lost, s.helps = w['mode'], where, w['size'], t, list(w['taken']), bool(w['out']), list(w['done']), w['wrong'], w['lost'], w['helps']; s.x, s.z, s.yaw = float(x), float(z), float(yaw); s.walked = walked; s.trail = list(zip(trail[::2], trail[1::2])); s.last = t.tile(x, z); return True
        except (KeyError, TypeError, ValueError, AttributeError, RuntimeError): best = s.best; s.clear(); s.best = best; return False
