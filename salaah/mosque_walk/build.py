"""Turns a town into shapes: every house front, roof and paving stone put in its place, ready for the graphics. No screen.

The pieces come from data/pieces.bin, already turned to face each of the four ways, so they only have to be moved. What is
made is one long list of corners, in chunks: a chunk is left out of the picture when it is behind you or behind a wall.
"""
import json, math, os, random
from array import array
from .qt import ASSETS
from .town import S, WAYS

DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'pieces.json'), encoding='utf-8') as _f: PIECES = json.load(_f)
PARTS, SKY, TEX = PIECES['parts'], PIECES['sky'], PIECES['tex']
with open(os.path.join(DATA, 'pieces.bin'), 'rb') as _f: RAW = _f.read()
TINTS = ((255, 255, 255), (255, 238, 208), (252, 222, 200), (228, 240, 244), (255, 246, 208), (236, 246, 226))     # the colours of the houses
TURN = {(0, 1): 0, (1, 0): 1, (0, -1): 2, (-1, 0): 3}
_kept = {}

def corners(first, n):
    """Some corners of a piece: everything as whole numbers, and x and z apart, because those two change."""
    if first not in _kept: b = RAW[first*28:(first+n)*28]; f = array('f', b); _kept[first] = array('I', b), f[0::7], f[2::7]
    return _kept[first]
def moved(first, n, x, z, tint=None):
    w, xs, zs = corners(first, n); o = array('I', w); o[0::7] = array('I', array('f', [v+x for v in xs]).tobytes()); o[2::7] = array('I', array('f', [v+z for v in zs]).tobytes())
    if tint: r, g, b = tint; seen = {}; o[5::7] = array('I', [seen.get(c) or seen.setdefault(c, (c & 255)*r//255 | ((c >> 8 & 255)*g//255) << 8 | ((c >> 16 & 255)*b//255) << 16 | 0xff000000) for c in o[5::7]])
    return o
def hue(k): return int(255*k[0]) | int(255*k[1]) << 8 | int(255*k[2]) << 16 | 0xff000000
UP = 127 << 8

class Shapes:
    """raw: the corners. chunks: {name: (middle x, middle z, how far it reaches, how high, [(surface, light, see-through, first, how many)])}"""
    def __init__(self, town, sun=None):
        """sun: which way the sun is, as x, y, z, or None for a misty or dark day with no shadows."""
        self.town, self.sun = town, sun; self.bag = {}; self._houses(); self._ground(); self._streets(); self._far(); self._pack()
    def put(self, piece, x, z, r, chunk, tint=None):
        rows = PARTS[piece]
        for tx, lit, blend, first, n in rows[r % len(rows)]: self.bag.setdefault((tx, lit, blend, chunk), []).append(moved(first, n, x, z, tint if tx == 'wall' else None))
    def _houses(self):
        t = self.town; w = t.way
        for q, (kind, v, tint) in t.house.items():
            x, z = t.at(q); col = TINTS[tint if kind != 'home' else 1]; h = t.height(x, z); base = ('b', q[0]//4, q[1]//4); like = 'low' if kind == 'home' else kind
            self.put('yard%d' % v if kind == 'garden' else 'roof_%s%d' % (like, v), x, z, 0, ('y', q))
            for d in WAYS:
                o = (q[0]+d[0], q[1]+d[1]); r = TURN[d]; street = w.get(o) not in (None, 'bridge')
                if street and w[o] == 'home' and q[1] >= t.N: self.put('low_home', x, z, r, ('t', o), col); continue
                front = street and t.busy.get(o) != (-d[0], -d[1]); e = .03 if front else 0.
                if front: self.put('%s%d' % (kind, (v+r) % 4), x, z, r, ('u' if kind == 'tall' else 't', o), col)
                if t.height(*t.at(o)) < h: self.put('side_'+like, x-d[0]*e, z-d[1]*e, r, base, col)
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
        n = 5; e = S/n; stone = {'plaza': 'wfloor', 'home': 'wfloor'}
        for q, kind in w.items():
            if kind == 'bridge': continue
            x, z = t.at(q); f = []; col = []; at = [(i, j) for i in range(n) for j in range(n)]; k = 1/3.
            for i, j in at:
                a, b, c, d = x-S/2+i*e, z-S/2+j*e, x-S/2+(i+1)*e, z-S/2+(j+1)*e
                for u, v in ((a, b), (a, d), (c, d), (a, b), (c, d), (c, b)): f += (u, 0., v, u*k, -v*k, 0., 0.); col.append(shade(u, v))
            o = array('I', array('f', f).tobytes()); o[5::7] = array('I', col); o[6::7] = array('I', [UP])*len(col); self.bag.setdefault((stone.get(kind, 'pave'), 1, 0, ('b', q[0]//4, q[1]//4)), []).append(o)
        z0, z1 = (t.canal-.5)*S, (t.canal+.5)*S; far = 330.; f = []
        for a, b, c, d in ((-far, -far, far, z0), (-far, z1, far, far)):
            for u, v in ((a, b), (a, d), (c, d), (a, b), (c, d), (c, b)): f += (u, -.04, v, u*.25, -v*.25, 0., 0.)
        o = array('I', array('f', f).tobytes()); o[5::7] = array('I', [0xffffffff])*12; o[6::7] = array('I', [UP])*12; self.bag['sand', 1, 0, ('all',)] = [o]
        f = []
        for a, c in ((-far, -(t.N/2+2.6)*S), ((t.N/2+2.6)*S, far)):
            for u, v in ((a, z0-3), (a, z1+3), (c, z1+3), (a, z0-3), (c, z1+3), (c, z0-3)): f += (u, -1.12, v, 0., 0., 0., 0.)
        o = array('I', array('f', f).tobytes()); o[5::7] = array('I', [0xffffffff])*12; o[6::7] = array('I', [UP])*12; self.bag['', 3, 0, ('all',)] = [o]
    def _streets(self):
        t = self.town; r90 = lambda a: round(a/(math.pi/2)) % 4
        for x, z, a in t.arches: self.put('arch', x, z, r90(a), ('t', t.tile(x, z)))
        for x, z, a in t.lamps: self.put('lamp', x, z, r90(a), ('s', t.tile(x+math.sin(a), z+math.cos(a))))
        for kind, x, z, a in t.things: self.put(kind, x, z, r90(a), ('s', t.tile(x, z)))
        for kind, x, z, a in t.home_things: self.put(kind, x, z, r90(a), ('s', t.tile(x, z)))
        if t.square: self.put('fountain', *t.at(t.square), 0, ('t', t.square))
        x, z = t.home_mid; self.put('carpet0', x, z+.6, 0, ('t', t.gate)); gx, gz = t.at(t.gate); self.put('gatewall', gx, gz-S/2, 0, ('t', t.gate)); dx, dz = t.at(t.door)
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
            if name[0] in 'tusy': x, z = self.town.at(name[1]); lo, hi = [x-3.4, -.2, z-3.4], [x+3.4, {'u': 6.6, 'y': 8.8}.get(name[0], 4.8), z+3.4]
            else:
                for _, _, _, a, n in l:
                    for i in range(3): v = f[a*7+i:(a+n)*7:7]; lo[i] = min(lo[i], min(v)); hi[i] = max(hi[i], max(v))
            self.chunks[name] = (lo, hi, l)
        self.bag = None
