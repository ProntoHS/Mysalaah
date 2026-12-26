"""What is washed: a shape, how wet each point of it is, and the places it can be seen from. No Qt and no screen.
Units are tenths of a metre. A turn is three columns: a point (x, y, z) of the shape is at x*c0 + y*c1 + z*c2 in the room."""
import json, math, struct
from array import array
WASHED = 150                            # out of 255: a point as wet as this counts as washed
CELL = .16

def turn(yaw=0., roll=0., lean=0., mirror=False):
    """Lean forward, turn round, then roll towards you. mirror: the left one instead of the right."""
    a, b, c, d, e, f = math.cos(yaw), math.sin(yaw), math.cos(roll), math.sin(roll), math.cos(lean), math.sin(lean)
    def go(x, y, z): x, y = x*e-y*f, x*f+y*e; x, z = x*a+z*b, -x*b+z*a; y, z = y*c-z*d, y*d+z*c; return (-x if mirror else x), y, z
    return go(1, 0, 0), go(0, 1, 0), go(0, 0, 1)
def put(m, o, v): x, y, z = v; return tuple(m[0][i]*x+m[1][i]*y+m[2][i]*z+o[i] for i in range(3))
def back(m, o, v): q = [a-b for a, b in zip(v, o)]; return tuple(sum(a*b for a, b in zip(c, q)) for c in m)
def dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def cross(a, b): return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]
def unit(v): n = math.sqrt(dot(v, v)) or 1.; return v[0]/n, v[1]/n, v[2]/n
def mix(a, b, t): return tuple(p+(q-p)*t for p, q in zip(a, b))
def ease(t): t = max(0., min(1., t)); return t*t*(3-2*t)

class Shape:
    """A file made by sculpt.py."""
    def __init__(self, path):
        with open(path, 'rb') as f: raw = f.read()
        n, m, k = struct.unpack_from('<3I', raw); self.n, self.m = n, m; a = 12+k; j = json.loads(raw[12:a]); self.uses, self.hair = j['uses'], j['hair']; self.points = raw[a:a+20*n]; a += 20*n; self.weight = array('f', raw[a:a+4*n]); a += 4*n; self.faces = raw[a:a+6*m]; a += 6*m; self.tail = raw[a:]

class Skin(Shape):
    def __init__(self, path):
        super().__init__(path); self.at = []; self.out = []; self.grid = {}; self.wet = bytearray(self.n); self.fresh = True; self.known = {}
        for i, (x, y, z, a, b, c, _) in enumerate(struct.iter_unpack('<3f4b4x', self.points)): self.at.append((x, y, z)); self.out.append((a/127, b/127, c/127)); self.grid.setdefault((int(x//CELL), int(y//CELL), int(z//CELL)), []).append(i)
        self.lo = [min(p[k] for p in self.at)-.12 for k in range(3)]; self.hi = [max(p[k] for p in self.at)+.12 for k in range(3)]; self.use(next(iter(self.uses)))
    def use(self, name):
        """Which wash this shape is for now: the arm and the hand are one shape, and so are the face, the head and the ears."""
        n = self.n
        if name not in self.known:
            u = self.uses[name]; k = list(self.uses).index(name)*3*n; zone = self.tail[k:k+n]; bits = array('H', self.tail[k+n:k+3*n]); P = range(len(u['poses'])); seen = {b: tuple(p for p in P if b >> p & 1) for b in set(bits)}; sees = [seen[b] for b in bits]; all_ = [0.]*u['zones']; count = [0.]*len(P); show = [[] for _ in P]
            for v in range(n):
                if zone[v] < 255:
                    all_[zone[v]] += self.weight[v]
                    for p in sees[v]: count[p] += self.weight[v]; show[p].append(v)
            self.known[name] = zone, sees, all_, count, [tuple(q) for q in u['poses']], u['lean'], show, bytes(1 if z < 255 else 0 for z in zone)
        self.zone, self.sees, self.all, self.count, self.poses, self.lean, self.show, self.asked = self.known[name]; self.name = name; self.total = sum(self.all); self.dry()
    def clear(self): self.wet = bytearray(self.n); self.dry()
    def dry(self, left=0):
        """Dry again, or only damp, where it is to be washed."""
        w, z = self.wet, self.zone; self.wet = bytearray(left if z[v] < 255 else w[v] for v in range(self.n)); self.done = [0.]*len(self.all); self.left = list(self.count); self.fresh = True
    def _wash(self, v, w):
        old = self.wet[v]
        if w <= old: return False
        self.wet[v] = w; self.fresh = True
        if not w >= WASHED > old or self.zone[v] == 255: return False
        a = self.weight[v]; self.done[self.zone[v]] += a
        for p in self.sees[v]: self.left[p] -= a
        return True
    def rub(self, p, side, r, deep=-.45):
        """A wet finger on the point p. side: which way the skin faces there, so that the other side of the hand does not get wet through it. True if anything new was washed."""
        c = CELL; x, y, z = p; a, b, e = side; r2 = r*r; news = False; at, out, grid = self.at, self.out, self.grid
        for i in range(int((x-r)//c), int((x+r)//c)+1):
            for j in range(int((y-r)//c), int((y+r)//c)+1):
                for k in range(int((z-r)//c), int((z+r)//c)+1):
                    for v in grid.get((i, j, k), ()):
                        q = at[v]; d = (q[0]-x)**2+(q[1]-y)**2+(q[2]-z)**2
                        if d < r2 and dot(out[v], side) >= deep and self._wash(v, min(255, int(460*(1-math.sqrt(d)/r)))): news = True
        return news
    def wash(self, vs, w=230):
        for v in vs: self._wash(v, w)
    def fill(self): self.wash([v for v in range(self.n) if self.zone[v] < 255])
    @property
    def share(self): return sum(self.done)/self.total
    def shares(self): return [d/a if a else 1. for d, a in zip(self.done, self.all)]
    @property
    def washed(self): a, b = (.84, .65) if self.name == 'ears' else (.945, .85); return self.share >= a and min(self.shares()) >= b       # the ears are only wiped
    def pose(self, yaw, roll):
        """The nearest of the places to see it from."""
        P = self.poses; return min(range(len(P)), key=lambda i: abs(P[i][0]-yaw)+abs(math.remainder(P[i][1]-roll, 2*math.pi)))
    def dryness(self, p): return self.left[p]/self.count[p]
    def driest(self, yaw, roll):
        """Which place shows the most dry skin. Of two alike, the nearer."""
        P = self.poses; return max(range(len(P)), key=lambda i: self.left[i]*(1-.06*(abs(P[i][0]-yaw)+abs(math.remainder(P[i][1]-roll, 2*math.pi)))))
    def find(self, o, d, reach=.0081):
        """Where a line of sight meets the skin: (place, which way it faces), or None. Both in the shape's own space; d is of length 1."""
        a, b = 0., 1e9
        for k in range(3):
            if abs(d[k]) < 1e-9:
                if not self.lo[k] < o[k] < self.hi[k]: return None
                continue
            u, v = (self.lo[k]-o[k])/d[k], (self.hi[k]-o[k])/d[k]; a = max(a, min(u, v)); b = min(b, max(u, v))
        t0 = None; t = a
        while t <= b and (t0 is None or t <= t0+.14):
            x, y, z = o[0]+d[0]*t, o[1]+d[1]*t, o[2]+d[2]*t
            for v in self.grid.get((int(x//CELL), int(y//CELL), int(z//CELL)), ()):
                q = self.at[v]; n = self.out[v]; g, h, i = q[0]-o[0], q[1]-o[1], q[2]-o[2]; s = g*d[0]+h*d[1]+i*d[2]; e = g*g+h*h+i*i-s*s
                if e < reach and dot(n, d) < .05 and (t0 is None or s+e*4 < best): best = s+e*4; t0 = t if t0 is None else t0; hit = v; far = s
            t += .05
        return None if t0 is None else (tuple(o[i]+d[i]*far for i in range(3)), self.out[hit])
