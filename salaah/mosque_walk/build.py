"""Turns a town into shapes: every house front, roof and paving stone put in its place, ready for the graphics. No screen.

The pieces come from data/pieces.bin, already turned to face each of the four ways, so they only have to be moved. What is
made is one long list of corners, in chunks: a chunk is left out of the picture when it is behind you or behind a wall.
"""
import json, math, os, random
from array import array
from .qt import ASSETS
from .town import S, WAYS, LOOKS

DATA = os.path.join(ASSETS, 'data')

class Place:
    """The pieces one town is built of, and the surfaces they are painted with. Each town has its own in data/<name>/; the first one, 'east', has them in data/ itself."""
    def __init__(self, name):
        self.name = name; self.folder = DATA if name == 'east' else os.path.join(DATA, name)
        with open(os.path.join(self.folder, 'pieces.json'), encoding='utf-8') as f: d = json.load(f)
        self.parts, self.sky, self.tex, self.kept = d['parts'], d['sky'], d['tex'], {}
        for row in self.parts['inside']: row[:] = [[l[0], 5, *l[2:]] for l in row]                    # the mosque's doors open on warm light, by day too
        with open(os.path.join(self.folder, 'pieces.bin'), 'rb') as f: self.raw = f.read()
        self.look = dict(ground='sand', pave='pave', plaza='wfloor', home='wfloor', tints=TINTS, haze=0., sun=1.); self.look.update(d.get('look', {}))
    def picture(self, name):
        """A surface: the town's own, or the one they share."""
        p = os.path.join(self.folder, name+'.png'); return p if os.path.isfile(p) else os.path.join(DATA, name+'.png')
    def corners(self, first, n):
        """Some corners of a piece: everything as whole numbers, and x and z apart, because those two change."""
        if first not in self.kept: b = self.raw[first*28:(first+n)*28]; f = array('f', b); self.kept[first] = array('I', b), f[0::7], f[2::7]
        return self.kept[first]
_place = None
def place(name):
    """The pieces of this town. Only one town is kept at a time."""
    global _place
    if not _place or _place.name != name: _place = None; _place = Place(name)
    return _place
def places():
    """The towns whose pieces are on this mat, in the order they are offered."""
    return [k for k in LOOKS if os.path.isfile(os.path.join(DATA if k == 'east' else os.path.join(DATA, k), 'pieces.bin'))]
TINTS = ((255, 255, 255), (255, 238, 208), (252, 222, 200), (228, 240, 244), (255, 246, 208), (236, 246, 226))     # the colours of the houses
TURN = {(0, 1): 0, (1, 0): 1, (0, -1): 2, (-1, 0): 3}

def moved(place, first, n, x, z, tint=None):
    w, xs, zs = place.corners(first, n); o = array('I', w); o[0::7] = array('I', array('f', [v+x for v in xs]).tobytes()); o[2::7] = array('I', array('f', [v+z for v in zs]).tobytes())
    if tint: r, g, b = tint; seen = {}; o[5::7] = array('I', [seen.get(c) or seen.setdefault(c, (c & 255)*r//255 | ((c >> 8 & 255)*g//255) << 8 | ((c >> 16 & 255)*b//255) << 16 | 0xff000000) for c in o[5::7]])
    return o
def hue(k): return int(255*k[0]) | int(255*k[1]) << 8 | int(255*k[2]) << 16 | 0xff000000
UP = 127 << 8

class Shapes:
    """raw: the corners. chunks: {name: (middle x, middle z, how far it reaches, how high, [(surface, light, see-through, first, how many)])}"""
    def __init__(self, town, sun=None):
        """sun: which way the sun is, as x, y, z, or None for a misty or dark day with no shadows."""
        self.town, self.sun = town, sun; self.place = place(town.place); self.bag = {}; self._houses(); self._ground(); self._streets(); self._far(); self._pack()
    def put(self, piece, x, z, r, chunk, tint=None):
        rows = self.place.parts[piece]
        for tx, lit, blend, first, n in rows[r % len(rows)]: self.bag.setdefault((tx, lit, blend, chunk), []).append(moved(self.place, first, n, x, z, tint if tx == 'wall' else None))
    def _houses(self):
        t = self.town; w = t.way
        tints = self.place.look['tints']; room, gable = t.look['room'], t.look['gable']
        plain = {(t.tile(x, z), (round(math.sin(a)), round(math.cos(a)))) for x, z, a in (t.home['wudu'], t.home['cap'])}            # the walls that something stands against
        for q, (kind, v, tint) in t.house.items():
            x, z = t.at(q); col = tints[tint if kind != 'home' else 1]; h = t.height(x, z); base = ('b', q[0]//4, q[1]//4); like = 'low' if kind == 'home' else kind
            along = 0 if not gable or w.get((q[0], q[1]-1)) or w.get((q[0], q[1]+1)) or not (w.get((q[0]-1, q[1])) or w.get((q[0]+1, q[1]))) else 1          # which way the ridge runs: along the street
            self.put('yard%d' % v if kind == 'garden' else 'roof_%s%d' % (like, v), x, z, along if kind != 'garden' else 0, ('y', q), col if gable else None)
            if kind == 'garden' and 'lawn' in self.place.parts: self.put('lawn', x, z, 0, ('y', q))
            for d in WAYS:
                o = (q[0]+d[0], q[1]+d[1]); r = TURN[d]; street = w.get(o) not in (None, 'bridge')
                if room and w.get(o) == 'home': self.put('room4' if (o, d) in plain else 'room%d' % ((o[0]+o[1]*2+r) % 4), x, z, r, ('t', o)); continue
                if street and w[o] == 'home' and q[1] >= t.N: self.put('low_home', x, z, r, ('t', o), col); continue
                front = street and t.busy.get(o) != (-d[0], -d[1]); e = .03 if front else 0.
                if front: self.put('%s%d' % (kind, (v+r) % 4), x, z, r, ('u' if kind == 'tall' else 't', o), col)
                if t.height(*t.at(o)) < h and not (room and w.get(o) == 'home'): self.put('side_'+like, x-d[0]*e, z-d[1]*e, r, base, col)
        for c in range(-3, t.N+3):
            q = (c, t.canal); x, z = t.at(q); base = ('b', c//4, t.canal//4); self.put('water', x, z, 0, base); over = w.get(q) == 'bridge'
            if over: self.put('bridge', x, z, 0, base)
            for d in ((0, 1), (0, -1)):
                self.put('quay', x, z, TURN[d], base)
                if not over and w.get((c, q[1]+d[1])): self.put('rail', x, z, TURN[d], base)
    def lit(self, x, z):
        """Does the sun reach the ground here?"""
        a, b, c = self.sun
        for i in range(1, 15):
            k = i*.62
            if self.town.height(x+a*k, z+c*k) > b*k+.05: return 0.
            if b*k > 6.5: break
        return 1.
    def _ground(self):
        t = self.town; w = t.way; seen = {}; dark = (.60, .64, .76)
        def shade(x, z):
            k = (round(x, 2), round(z, 2))
            if k not in seen:
                e = min(1., .80+.2*sum(w.get(t.tile(x+a*.9, z+b*.9)) is not None or t.tile(x+a*.9, z+b*.9)[1] == t.canal for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))/4+.0)
                s = 1. if not self.sun else sum(self.lit(x+a, z+b) for a, b in ((.3, .3), (-.3, .3), (.3, -.3), (-.3, -.3)))/4
                seen[k] = hue([e*(q+(1-q)*s) for q in dark])
            return seen[k]
        look = self.place.look; stone = {'plaza': look['plaza'], 'home': look['home']}; k = 1/3.
        if t.look['road']: self._road(shade, stone); return self._around(look['ground'])
        n = 5; e = S/n
        for q, kind in w.items():
            if kind == 'bridge': continue
            x, z = t.at(q); f = []; col = []
            for i in range(n):
                for j in range(n):
                    a, b, c, d = x-S/2+i*e, z-S/2+j*e, x-S/2+(i+1)*e, z-S/2+(j+1)*e
                    for u, v in ((a, b), (a, d), (c, d), (a, b), (c, d), (c, b)): f += (u, 0., v, u*k, -v*k, 0., 0.); col.append(shade(u, v))
            self._lay(stone.get(kind, look['pave']), ('t', q) if kind == 'home' and t.look['room'] else ('b', q[0]//4, q[1]//4), f, col)
        self._around(look['ground'])
    def _lay(self, surface, chunk, f, col=None, up=UP):
        """Loose corners: where, and where on the surface. col: how light each one is."""
        o = array('I', array('f', f).tobytes()); n = len(o)//7; o[5::7] = array('I', col or [0xffffffff]*n); o[6::7] = array('I', up if type(up) is list else [up]*n); self.bag.setdefault((surface, 1, 0, chunk), []).append(o)
    def _road(self, shade, stone):
        """A road down the middle of every street, six centimetres lower than the pavements beside it. Where a car is parked, the road goes up to the wall."""
        t = self.town; w = t.way; cut = (-2.5, -1.25, -.45, .45, 1.25, 2.5); low = -.06; bays = set(t.bays); k = 1/3.; g = 1/2.4
        out = lambda i: -1 if i == 0 else 1 if i == 4 else 0
        def path(q, i, j):
            """Is this part of the tile pavement?"""
            if w[q] != 'street': return True
            a, b = out(i), out(j); shut = lambda d: w.get((q[0]+d[0], q[1]+d[1])) in (None, 'home') and (q, d) not in bays
            if a and shut((a, 0)) or b and shut((0, b)): return True
            if a and b: return not w.get((q[0]+a, q[1]+b)) and not ((q, (a, 0)) in bays or (q, (0, b)) in bays)
            return False
        for q, kind in w.items():
            if kind == 'bridge': continue
            x, z = t.at(q); inside = kind == 'home'; chunk = ('t', q) if inside else ('b', q[0]//4, q[1]//4); lay = {}
            for i in range(5):
                for j in range(5):
                    a, b, c, d = x+cut[i], z+cut[j], x+cut[i+1], z+cut[j+1]; p = path(q, i, j); surface = stone.get(kind, 'flag' if p else 'tarmac'); y = 0. if p else low; m = g if surface == 'flag' else k; f, col = lay.setdefault(surface, ([], []))
                    for u, v in ((a, b), (a, d), (c, d), (a, b), (c, d), (c, b)): f += (u, y, v, u*m, -v*m, 0., 0.); col.append(0xffffffff if inside else shade(u, v))
            for surface, (f, col) in lay.items(): self._lay(surface, chunk, f, col)
            if kind != 'street': continue
            f, up, y_, yu = [], [], [], []                                        # the kerbs, and two yellow lines beside them
            for i in range(5):
                for j in range(5):
                    if path(q, i, j): continue
                    for a, b in WAYS:
                        n = (i+a, j+b); o = (q[0]+a, q[1]+b)
                        if 0 <= n[0] < 5 and 0 <= n[1] < 5: high = path(q, *n)
                        else: high = w.get(o) in ('square', 'plaza', 'bridge') or w.get(o) == 'street' and path(o, n[0] % 5, n[1] % 5)
                        if not high: continue
                        end = not (0 <= n[0] < 5 and 0 <= n[1] < 5) and w.get(o) != 'street'          # the end of the road, not its side
                        if a: u = x+(cut[i+1] if a > 0 else cut[i]); p, r = (u, z+cut[j]), (u, z+cut[j+1])
                        else: v = z+(cut[j+1] if b > 0 else cut[j]); p, r = (x+cut[i], v), (x+cut[i+1], v)
                        if a < 0 or b > 0: p, r = r, p
                        nn = (-a*127 & 255) | (-b*127 & 255) << 16
                        for u, y, v, s_ in ((*p[:1], low, p[1], 0.), (*r[:1], low, r[1], 1.), (*r[:1], .005, r[1], 1.), (*p[:1], low, p[1], 0.), (*r[:1], .005, r[1], 1.), (*p[:1], .005, p[1], 0.)): f += (u, y, v, s_, y, 0., 0.); up.append(nn)
                        for e0, e1 in () if end else ((.10, .17), (.25, .32)):
                            P0, P1, P2, P3 = (p[0]-a*e0, p[1]-b*e0), (r[0]-a*e0, r[1]-b*e0), (r[0]-a*e1, r[1]-b*e1), (p[0]-a*e1, p[1]-b*e1); area = (P1[0]-P0[0])*(P2[1]-P0[1])-(P1[1]-P0[1])*(P2[0]-P0[0]); l = (P0, P1, P2, P0, P2, P3) if area < 0 else (P0, P2, P1, P0, P3, P2)
                            for u, v in l: y_ += (u, low+.006, v, 0., 0., 0., 0.); yu.append(shade(u, v))
            if f: self._lay('', chunk, f, [0xff000000 | 0xb9c4cc]*(len(f)//7), up)
            if y_: self._lay('', chunk, y_, [0xff000000 | (c & 255)*235//255 | (c >> 8 & 255)*190//255 << 8 | (c >> 16 & 255)*80//255 << 16 for c in yu])
    def _around(self, ground):
        t = self.town
        z0, z1 = (t.canal-.5)*S, (t.canal+.5)*S; far = 330.; f = []
        parts = [(-far, -far, far, z0), (-far, z1, far, far)]; low = -.04
        if t.place != 'east':                                                    # below the road, and in smaller parts, so that the grass near by is not as pale as the hills
            low = -.1; xs = (-far, -160., -90., -50., -20., 20., 50., 90., 160., far); parts = [(xs[i], l[j], xs[i+1], l[j+1]) for l in ((-far, -160., -90., -50., -20., z0), (z1, z1+20., z1+50., z1+90., z1+160., far)) for i in range(9) for j in range(5)]
        for a, b, c, d in parts:
            for u, v in ((a, b), (a, d), (c, d), (a, b), (c, d), (c, b)): f += (u, low, v, u*.25, -v*.25, 0., 0.)
        n = len(f)//7
        o = array('I', array('f', f).tobytes()); o[5::7] = array('I', [0xffffffff])*n; o[6::7] = array('I', [UP])*n; self.bag[ground, 1, 0, ('all',)] = [o]
        f = []
        for a, c in ((-far, -(t.N/2+2.6)*S), ((t.N/2+2.6)*S, far)):
            for u, v in ((a, z0-3), (a, z1+3), (c, z1+3), (a, z0-3), (c, z1+3), (c, z0-3)): f += (u, -1.12, v, 0., 0., 0., 0.)
        o = array('I', array('f', f).tobytes()); o[5::7] = array('I', [0xffffffff])*12; o[6::7] = array('I', [UP])*12; self.bag['', 3, 0, ('all',)] = [o]
    def _streets(self):
        t = self.town; r90 = lambda a: round(a/(math.pi/2)) % 4
        for x, z, a in t.arches: q = t.tile(x, z); self.put(t.look['end' if q[1] == 0 else 'cross'], x, z, r90(a), ('t', q))
        for x, z, a in t.lamps: self.put('lamp', x, z, r90(a), ('s', t.tile(x+math.sin(a), z+math.cos(a))))
        for kind, x, z, a in t.things: self.put(kind, x, z, r90(a), ('s', t.tile(x, z)))
        for kind, x, z, a in t.home_things: self.put(kind, x, z, r90(a), ('s', t.tile(x, z)))
        if t.square: self.put('fountain', *t.at(t.square), 0, ('t', t.square))
        x, z = t.home_mid; self.put('carpet0', x, z+.6, 0, ('t', t.gate)); gx, gz = t.at(t.gate); self.put('gatewall', gx, gz-S/2, 0, ('t', t.gate)); dx, dz = t.at(t.door)
        if t.look['room']:
            for q, k in t.way.items(): k == 'home' and self.put('ceiling', *t.at(q), 0, ('t', q))
            self.put('rose', x, z, 0, ('t', t.gate)); self.put('homeroof', x, z, 0, ('b', t.gate[0]//4, t.gate[1]//4))
        self.posts = [(dx+a, dz+b) for a in (-9.5, 9.5) for b in (1.5, 9.)]
        for q in self.posts: self.put('post', *q, 0, ('t', t.tile(*q)))
    def _far(self):
        t = self.town; r = random.Random(t.seed); dx, dz = t.at(t.door); mx, mz = 0., (t.N-3)*S/2; R = t.N*S*.72+12
        for i in range(22):
            a = i*2*math.pi/22+r.random()*.2; k = R+r.random()*22; x, z = mx+k*math.sin(a), mz+k*math.cos(a)
            if abs(z-t.canal*S) > 9 and not (abs(x-dx) < 19 and z < dz+14): self.put('yard%d' % r.choice((0, 0, 3, 1)), x, z, 0, ('b', int(x//20)+100, int(z//20)+100))
    def _pack(self):
        raw = array('I'); chunks = {}
        for (tx, lit, blend, chunk) in sorted(self.bag, key=lambda k: (k[2], k[1], k[0], str(k[3]))):
            first = len(raw)//7
            for o in self.bag[tx, lit, blend, chunk]: raw.extend(o)
            chunks.setdefault(chunk, []).append((tx, lit, blend, first, len(raw)//7-first))
        self.raw = raw; self.chunks = {}; f = memoryview(raw).cast('B').cast('f')
        for name, l in chunks.items():
            lo = [1e9]*3; hi = [-1e9]*3
            if name[0] in 'tusy': x, z = self.town.at(name[1]); lo, hi = [x-3.4, -.2, z-3.4], [x+3.4, {'u': 7., 'y': 10.6}.get(name[0], 5.2), z+3.4]
            else:
                for _, _, _, a, n in l:
                    for i in range(3): v = f[a*7+i:(a+n)*7:7]; lo[i] = min(lo[i], min(v)); hi[i] = max(hi[i], max(v))
            self.chunks[name] = (lo, hi, l)
        self.bag = None
