"""A town that is different every time, made from one number. No screen.

The town is a chart of square tiles, S metres across. A tile is (column, row); row numbers grow towards you, so the mosque is
at the top and home is at the bottom. Streets join the odd tiles, and houses fill the rest. Every place can always be reached.
"""
import math, random
from collections import deque

S = 5.0                                 # metres across a tile
SIZES = {'small': (4, 4), 'town': (6, 6), 'big': (8, 8)}                 # street corners each way, good deeds
DEEDS = ('branch', 'cat', 'litter', 'salaam', 'oranges', 'tap', 'plant', 'birds')
WAYS = ((0, -1), (1, 0), (0, 1), (-1, 0))
SIZE = 'town'                           # the size every new walk has. The other two are only for walks saved before there were different towns
# What is different from one town to another, besides the pieces it is built of. The streets, the deeds and the way are made in the same way in all of them.
#   high: how high each kind of building stands. tops: how high the trees reach, and what stands on the roofs. things, stalls: what stands in the streets and in the square, with how far from the middle of the tile and how much room each takes
#   often: what is seen more than the rest. shops: the fronts with a counter out in the street. Nothing else stands there, and you walk round them. room: home has a ceiling. gable: the roofs slope, along the street. road: there is a road with a pavement on each side. lamps, posts: how high their lights are
_POT = (1.95, .4)
LOOKS = {
    'east': dict(high={'low': 3.5, 'tall': 6.4, 'garden': 2.1, 'home': 3.5}, tops={'garden': (8.4, 5.4, 4.8, 7.), 'roof': (1.4, 2.2, 1.6, 1.)}, things=dict.fromkeys(('pot', 'pot2', 'bench', 'barrel', 'pots'), _POT), room=False, gable=False, road=False, lamps=(.42, 2.31), posts=3.24, end='arch', cross='arch', home=('hbench', 'pots', 'htree')),
    'england': dict(high={'low': 4.8, 'tall': 6.8, 'garden': 1.95, 'home': 4.8}, tops={'garden': (6.8, 5.2, 5.8, 5.4), 'roof': (3.4, 3.3, 3.4, 3.5)}, things={'pot': _POT, 'pot2': _POT, 'bench': _POT, 'barrel': (1.95, .5), 'pots': _POT, 'bike': (2.12, .3), 'box': (1.85, .6), 'car0': (1.5, .8), 'car1': (1.5, .8), 'car2': (1.5, .8)}, room=True, gable=True, road=True, lamps=(.42, 3.1), posts=3.1, end='arch', cross='cross', home=('hbench', 'htable', 'htree')),
    'pakistan': dict(high={'low': 4., 'tall': 7.2, 'garden': 2.2, 'home': 4.}, tops={'garden': (7.5, 5.8, 7.8, 6.1), 'roof': (1.6, 1.5, 1.2, 1.9)}, things={'pot': _POT, 'pot2': _POT, 'pots': _POT, 'bench': (1.9, .5), 'barrel': (1.95, .5), 'nalka': (1.95, .5), 'moto': (2.1, .35), 'car0': (1.5, .8), 'car1': (1.6, .7), 'car2': (1.6, .7)}, room=True, gable=False, road=False, lamps=(.42, 2.55), posts=3.1, end='arch', cross='cross', home=('hbench', 'htable', 'htree'), shops=('low2', 'low3'), often=('car0', 'car0', 'car1', 'car1', 'car2')),
}
FACE = {(0, 1): 0, (1, 0): 1, (0, -1): 2, (-1, 0): 3}          # which way a front looks
EDGE = .6                               # how close to a wall you can walk
BODY = .3

class Town:
    def __init__(self, size, seed, place='east'):
        self.size, self.seed, self.place = size, seed, place; self.look = LOOKS[place]; self.high = self.look['high']; self.n, self.many = SIZES[size]; self.N = N = 2*self.n+1
        for k in range(400):
            self.rnd = random.Random(seed*1009+k)
            if self._streets() and self._deeds(): break
        else: raise RuntimeError('no town')
        self._dress()

    # ---- making it ----
    def _streets(self):
        r, n, N = self.rnd, self.n, self.N; self.start = 2*r.randrange(n)+1; self.end = r.randrange(3, N-3, 2)
        j = n//2-1 if n == 4 else r.choice((n//2-1, n//2)); self.canal = 2*j+2; bridges = set(r.sample(range(n), 2 if n < 8 else 3))
        joined = {(a, b): (a, b) for a in range(n) for b in range(n)}
        def top(q):
            while joined[q] != q: q = joined[q]
            return q
        links = set(); self.square = None
        if n >= 6:
            rows = [b for b in range(n-1) if b != j]; a, b = r.randrange(n-1), r.choice(rows); self.square = (2*a+2, 2*b+2)
            for p, q in (((a, b), (a+1, b)), ((a, b+1), (a+1, b+1)), ((a, b), (a, b+1))): joined[top(p)] = top(q)
        may = [((a, b), (a+1, b)) for a in range(n-1) for b in range(n)]+[((a, b), (a, b+1)) for a in range(n) for b in range(n-1) if b != j or a in bridges]; r.shuffle(may)
        for p, q in may:
            if top(p) != top(q): joined[top(p)] = top(q); links.add((p, q))
        if len({top(q) for q in joined}) > 1: return False
        for p, q in may:                                                         # a few ways round, so that it is a town and not a maze
            if (p, q) not in links and r.random() < (.5 if min(sum(e in l for l in links) for e in (p, q)) < 2 else .10): links.add((p, q))
        w = self.way = {}
        for a in range(n):
            for b in range(n): w[2*a+1, 2*b+1] = 'street'
        for (a, b), (c, d) in links: t = (a+c+1, b+d+1); w[t] = 'bridge' if t[1] == self.canal else 'street'
        if self.square:
            for x in (-1, 0, 1):
                for y in (-1, 0, 1): w[self.square[0]+x, self.square[1]+y] = 'square'
            w[self.square] = 'fountain'
        w[self.end, 0] = 'street'; w[self.start, N-1] = 'street'
        for x in range(-2, 3):
            for y in (-3, -2, -1): w[self.end+x, y] = 'plaza'
        for x in (-1, 0, 1):
            for y in (N, N+1): w[self.start+x, y] = 'home'
        self.gate = (self.start, N); self.door = (self.end, -3); self.dist = self._from(self.door); self.square and self.dist.__setitem__(self.square, 1+min(self.dist[self.square[0]+x, self.square[1]+y] for x, y in WAYS)); self.long = self.dist[self.start, N-1]
        return N*1.25 <= self.long <= N*2.7
    def _from(self, t):
        d = {t: 0}; q = deque([t])
        while q:
            a = q.popleft()
            for b in self.near(a):
                if b not in d: d[b] = d[a]+1; q.append(b)
        return d
    def near(self, t): return [b for b in ((t[0]+x, t[1]+y) for x, y in WAYS) if self.way.get(b, 'fountain') != 'fountain' and (self.way.get(t) != 'home' or self.way[b] == 'home' or t == self.gate) and (self.way[b] != 'home' or self.way.get(t) == 'home' or b == self.gate)]
    def _deeds(self):
        """Some of the good deeds are on the shortest way, and some are up side streets."""
        r = self.rnd; home = self._from((self.start, self.N-1)); extra = {t: home[t]+self.dist[t]-self.long for t in self.dist if t in home}; put = []; kinds = list(DEEDS); r.shuffle(kinds)
        def sides(t): return [d for d in WAYS if (t[0]+d[0], t[1]+d[1]) not in self.way and t[1]+d[1] != self.canal]
        spots = [t for t, k in self.way.items() if k == 'street' and 1 <= t[1] < self.N-2 and sides(t)]; r.shuffle(spots); near = [t for t in spots if extra[t] == 0]; far = sorted((t for t in spots if extra[t] >= 2), key=lambda t: (len(self.near(t)) > 1, extra[t] > 8))
        want = round(self.many*.6)
        for l, n in ((near, want), (far, self.many)):
            for t in l:
                if len(put) >= n: break
                if all(abs(t[0]-q[0])+abs(t[1]-q[1]) >= 3 for q, _ in put): put.append((t, r.choice(sides(t))))
        if len(put) < self.many: return False
        self.deeds = {k: self._place(t, d, 1.6) for k, (t, d) in zip(kinds, put)}; self.busy = {t: d for t, d in put}; return True
    def _place(self, t, d, out): x, z = self.at(t); return x+d[0]*out, z+d[1]*out, math.atan2(-d[0], -d[1])
    def _dress(self):
        """Which kind of house stands where, and the small things in the streets."""
        r = self.rnd; w = self.way; N = self.N; self.house = {}; self.things = []; self.round = []
        around = {(c+x, q+y) for c, q in w for x in (-1, 0, 1) for y in (-1, 0, 1)}-set(w)
        for t in sorted(around | {(c, q) for c in range(N) for q in range(N)}-set(w)):
            if t[1] == self.canal: continue
            if abs(t[0]-self.start) <= 2 and t[1] >= N: k = 'home'
            elif t[1] < 0: k = 'garden' if t[1] > -4 else ''
            else: k = r.choices(('low', 'tall', 'garden'), (40, 18, 42) if any(w.get((t[0]+x, t[1]+y)) for x, y in WAYS) else (50, 20, 30))[0]
            if self.look['room'] and k == 'garden' and any(w.get((t[0]+x, t[1]+y)) == 'home' for x, y in WAYS): k = 'low'             # nothing lower than the room stands against it
            if k: self.house[t] = (k, r.randrange(4), r.randrange(6))
        kinds = tuple(self.look['things'])+self.look.get('often', ()); self.bays = []; self.arches = []; self.lamps = []; self.open = set(w) | {(c, self.canal) for c in range(-2, N+2)}; self._views = {}; self._job = None
        for t, k in sorted(w.items()):
            if k == 'street' and t[1] == 0 and t[0] == self.end: self.arches.append((*self.at(t), 0.)); continue
            if k not in ('street', 'square'): continue
            walls = [d for d in WAYS if (t[0]+d[0], t[1]+d[1]) in self.house and self.busy.get(t) != d]
            for d in walls: r.random() < .30 and self.house[t[0]+d[0], t[1]+d[1]][0] != 'garden' and self.lamps.append(self._place(t, d, S/2))
            if t in self.busy or t[1] == N-1: continue
            if k == 'street' and len(walls) == 2 and (walls[0][0]+walls[1][0], walls[0][1]+walls[1][1]) == (0, 0) and r.random() < .2: self.arches.append((*self.at(t), 0. if walls[0][0] else math.pi/2)); continue
            for d in walls:
                h = self.house[t[0]+d[0], t[1]+d[1]]
                if self.look.get('shops') and '%s%d' % (h[0], (h[1]+FACE[-d[0], -d[1]]) % 4) in self.look['shops']:
                    x, z, a = self._place(t, d, 1.98); self.round += [(x+d[1]*e, z+d[0]*e, .4) for e in (-1.6, -.8, 0., .8, 1.6)]; continue
                if r.random() < (.8 if k == 'square' else .34):
                    if k == 'square' and self.house[t[0]+d[0], t[1]+d[1]][0] != 'garden': kind = r.choice(('stall1', 'stall2', 'stall3')); out, room = 1.7, .8
                    else: kind = r.choice(kinds); out, room = self.look['things'][kind]
                    x, z, a = self._place(t, d, out); self.things.append((kind, x, z, a))
                    if kind[:3] == 'car': self.bays.append((t, d)); self.round += [(x+d[1]*e, z+d[0]*e, room) for e in (-1.15, 0., 1.15)]          # a car is as long as three
                    else: self.round.append((x, z, room))
        self.round += [(x, z, .5) for x, z, _ in self.deeds.values()]
        if self.square: self.round.append((*self.at(self.square), 1.75))
        # home: water to wash with, pegs with a cap and a scarf, and a prayer mat, never in the same places
        hx, hz = self.at((self.start, N)); hz += S/2; spots = [(-6.3, -2.2, math.pi/2), (-6.3, 2.2, math.pi/2), (6.3, -2.2, -math.pi/2), (6.3, 2.2, -math.pi/2), (-3.2, 3.9, math.pi), (3.2, 3.9, math.pi)]; r.shuffle(spots)
        self.home = {k: (hx+x, hz+z, a) for k, (x, z, a) in zip(('wudu', 'cap', 'mat'), spots)}; self.home_mid = hx, hz; self.home_things = [(k, hx+x, hz+z, a) for k, (x, z, a) in zip(self.look['home'], spots[3:])]
        self.round += [(x, z, .55) for x, z, _ in self.home.values()]+[(x, z, .6) for _, x, z, _ in self.home_things]
        self.spots = {}
        for q in self.round:
            for c in range(math.floor((q[0]-q[2]-BODY)/S+self.N/2), math.floor((q[0]+q[2]+BODY)/S+self.N/2)+1):
                for y in range(math.floor((q[1]-q[2]-BODY)/S+.5), math.floor((q[1]+q[2]+BODY)/S+.5)+1): self.spots.setdefault((c, y), []).append(q)

    # ---- finding your way about ----
    def at(self, t): return (t[0]-(self.N-1)/2)*S, t[1]*S
    def tile(self, x, z): return math.floor(x/S+self.N/2), math.floor(z/S+.5)
    def free(self, x, z, shut=False):
        """Can you stand here? shut: the door of your home is still closed."""
        t = self.tile(x, z); w = self.way; k = w.get(t)
        if not k: return False
        if any((x-q[0])**2+(z-q[1])**2 < (q[2]+BODY)**2 for q in self.spots.get(t, ())): return False
        mx, mz = self.at(t); u, v = x-mx, z-mz; e = S/2-(EDGE if k != 'bridge' else .8); i, j = (u > e)-(u < -e), (v > e)-(v < -e)
        def go(a, b):
            o = (t[0]+a, t[1]+b); q = w.get(o)
            if not q: return False
            if (k == 'home') != (q == 'home'): return not shut and a == 0 and abs(u) < .75 and {t, o} == {self.gate, (self.gate[0], self.gate[1]-1)}
            return True
        if i and not go(i, 0) or j and not go(0, j): return False
        return not (i and j) or (t[0]+i, t[1]+j) in w
    def clear(self, a, b, shut=False):
        n = max(1, math.ceil(math.dist(a, b)/.15)); return all(self.free(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n, shut) for i in range(1, n+1))
    def by(self, x, z, shut=False):
        """The closest place to x, z where you can stand, or None."""
        if self.free(x, z, shut): return x, z
        for r in range(1, 14):
            l = [(x+r*.2*math.cos(i*math.pi/8), z+r*.2*math.sin(i*math.pi/8)) for i in range(16)]; l = [p for p in l if self.free(*p, shut)]
            if l: return min(l, key=lambda p: math.dist(p, (x, z)))
    def tiles(self, a, b):
        """The shortest way from tile a to tile b, both included."""
        d = self._from(b); out = [a]
        while a != b:
            l = [t for t in self.near(a) if d.get(t, 1e9) < d.get(a, 1e9)]
            if not l: return out
            a = l[0]; out.append(a)
        return out
    def route(self, a, b, shut=False):
        """The way from a to b, as a list of corners."""
        b = self.by(*b, shut)
        if not b: return []
        if self.clear(a, b, shut): return [b]
        t0, t1 = self.tile(*a), self.tile(*b); l = []
        if shut and (self.way.get(t0) == 'home') != (self.way.get(t1) == 'home'): return []
        for t in self.tiles(t0, t1): x, z = self.at(t); l.append((x, z)); l += [((x+u*S*.32), (z+v*S*.32)) for u, v in WAYS] if self.way[t] == 'home' and len(l) > 99 else []
        l = [p for p in l if self.free(*p, shut)]+[b]; out = []; i = 0
        while i < len(l):
            j = next((j for j in range(len(l)-1, i, -1) if self.clear(a, l[j], shut)), i)
            if j == i and not self.clear(a, l[i], shut):
                if i+1 < len(l): i += 1; continue
                break
            a = l[j]; out.append(a); i = j+1
        return out
    def seen(self, a, b):
        """Is there nothing but street between a and b?"""
        n = max(1, math.ceil(math.dist(a, b)/.5)); return all(self.tile(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n) in self.open for i in range(n))
    def views(self, t):
        """What might be seen from somewhere in tile t: the street tiles, and the houses whose roofs or trees show over the walls."""
        if t not in self._views:
            for _ in self._looking(t): pass
        return self._views[t]
    def think(self, t):
        """A little of the work for the tiles you could walk into next, so that it is ready when you get there. False when there is nothing left to do."""
        if self._job is None:
            todo = next((b for a in (t, *self.near(t)) for b in self.near(a) if b not in self._views), None)
            if not todo: return False
            self._job = self._looking(todo)
        elif next(self._job, 0) == 0: self._job = None
        return True
    def _looking(self, t):
        hit = {t}
        for x in (-1, 1):
            for y in (-1, 1):                                                    # first everything that can be reached without doubling back, then a closer look
                got = {t}; q = [t]
                while q:
                    a = q.pop()
                    for b in ((a[0]+x, a[1]), (a[0], a[1]+y)):
                        if b in self.open and b not in got and abs(b[0]-t[0])+abs(b[1]-t[1]) < 15: got.add(b); q.append(b)
                hit |= got
        P = ((0, 0), (-.45, 0), (.45, 0), (0, -.45), (0, .45)); x, z = self.at(t); streets = {t}
        for b in hit:
            u, v = self.at(b)
            if abs(b[0]-t[0])+abs(b[1]-t[1]) <= 1 or any(self.seen((x+p[0]*S, z+p[1]*S), (u+q[0]*S, v+q[1]*S)) for p in P for q in P): streets.add(b)
            yield 1
        roofs = set(); eyes = [(x+a*S, z+b*S) for a, b in ((-.42, -.42), (.42, -.42), (-.42, .42), (.42, .42), (0, 0))]
        for q, (kind, v, _) in self.house.items():
            u, w = self.at(q); top = self.look['tops']['garden'][v] if kind == 'garden' else self.high[kind]+self.look['tops']['roof'][v]
            if any(self._over(e, (u+a, w), top) for e in eyes for a in (-1.6, 1.6)): roofs.add(q)
            yield 1
        self._views[t] = (streets, roofs)
    def _over(self, a, b, top):
        """Could something this high at b be seen from a, over all the walls between?"""
        d = math.dist(a, b); n = int(d/1.7); lift = (top+.3-1.5)/max(d, .1)
        for i in range(1, n-1):
            k = i*1.7
            if k < d-2.6 and self.height(a[0]+(b[0]-a[0])*k/d, a[1]+(b[1]-a[1])*k/d) > 1.5+lift*k: return False
        return True
    def height(self, x, z): h = self.house.get(self.tile(x, z)); return self.high[h[0]] if h else 0.
