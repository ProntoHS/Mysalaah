"""The rules of the jigsaw, with no screen.

The board is 1.6 wide and 1 high, with 0,0 at its top left. A piece is on the shelf ('s'), lying loose on the table ('l'),
or in its place ('f'). Loose pieces that belong side by side join up and then move as one.
"""
import math, random

WIDE = 1.6
SIZES = {12: (4, 3), 24: (6, 4), 48: (8, 6), 96: (12, 8)}
MODES = ('living', 'pattern', 'day')
SCENES = ('haram', 'mosque', 'harbour', 'arafah', 'bridge', 'earth')
ALIKE = {}                              # {scene: {size: pairs of pieces that show nearly the same picture}}, filled in by view.py
DIFFERS = .09                           # two of those must have different knobs, or a knob this much further along
NEAR = .34                              # how close counts, as a part of a piece
EDGE = (-.32, 1.92, -.10, 1.06)         # how far onto the table a loose piece may lie: left, right, top, bottom

class Piece:
    __slots__ = ('c', 'r', 'at', 'x', 'y', 'rot', 'g')
    def __init__(self, c, r): self.c, self.r, self.at, self.x, self.y, self.rot, self.g = c, r, 's', 0., 0., 0, -1

class Game:
    def __init__(self): self.clear()
    def clear(self): self.mode = ''; self.picture = ''; self.size = 0; self.turned = False; self.seed = 0; self.pieces = []; self.shelf = []; self.helps = 0; self.cols, self.rows = 4, 3; self.only_edges = False
    def new(self, mode, picture, size=24, turned=False, rnd=random):
        """picture: one of SCENES, 'painting:<number>', or '' for a new pattern."""
        self.clear(); self.mode, self.picture, self.size, self.turned = mode, picture, size, bool(turned); self._cut(); self._choose_a_cut(rnd); self.shelf = list(range(size)); rnd.shuffle(self.shelf)
        if turned:
            for p in self.pieces: p.rot = rnd.randrange(4)
    def _cut(self): self.cols, self.rows = SIZES[self.size]; self.pieces = [Piece(c, r) for r in range(self.rows) for c in range(self.cols)]
    def _choose_a_cut(self, rnd):
        """A new cut every time, but one where pieces that look alike (plain sky, sand) can be told apart by their shape."""
        best = None
        for _ in range(300 if self._pairs else 1):
            self.seed = rnd.randrange(1, 10**9); n = self.twins()
            if best is None or n < best[0]: best = n, self.seed
            if not n: break
        self.seed = best[1]
    @property
    def _pairs(self): return ALIKE.get(self.picture, {}).get(str(self.size), ())
    def twins(self):
        """How many of the look-alike pairs also have nearly the same shape."""
        t = {i: self.tabs(i) for i in {i for q in self._pairs for i in q}}
        def same(a, b): return all((x == 0) == (y == 0) and (x == 0 or (x[0] == y[0] and abs(x[1]-y[1]) < DIFFERS)) for x, y in zip(a, b))
        return sum(any(same(t[i][k:]+t[i][:k], t[j]) for k in (range(4) if self.turned else (0,))) for i, j in self._pairs)
    @property
    def cw(self): return WIDE/self.cols
    @property
    def ch(self): return 1./self.rows
    def home(self, i): p = self.pieces[i]; return (p.c+.5)*self.cw, (p.r+.5)*self.ch
    def is_edge(self, i): p = self.pieces[i]; return p.c in (0, self.cols-1) or p.r in (0, self.rows-1)
    @property
    def on_shelf(self):
        """What the shelf shows: every piece still on it, or only the edges while there are any."""
        l = [i for i in self.shelf if self.is_edge(i)] if self.only_edges else []; return l or self.shelf
    @property
    def fixed(self): return sum(p.at == 'f' for p in self.pieces)
    @property
    def done(self): return bool(self.mode) and self.fixed == self.size
    def quarter(self, i): p = self.pieces[i]; return (2*p.c >= self.cols)+2*(2*p.r >= self.rows)
    @property
    def quarters(self):
        """Which quarters of the picture are finished: 0 and 1 along the top, 2 and 3 along the bottom."""
        return [q for q in range(4) if self.pieces and all(p.at == 'f' for i, p in enumerate(self.pieces) if self.quarter(i) == q)]
    def group(self, i): p = self.pieces[i]; return [i] if p.g < 0 else [k for k, q in enumerate(self.pieces) if q.g == p.g and q.at == 'l']
    def tabs(self, i):
        """The four sides of piece i, top, right, bottom, left: 0 for a straight edge, or (out or in, how far along, how big). Neighbours always match."""
        p = self.pieces[i]
        def side(kind, c, r): q = random.Random((self.seed*4+kind)*10007+c*101+r); return (q.choice((-1, 1)), q.uniform(.38, .62), q.uniform(.9, 1.08))
        def far(t): return (-t[0], 1-t[1], t[2])
        return (0 if p.r == 0 else far(side(0, p.c, p.r-1)), 0 if p.c == self.cols-1 else side(1, p.c, p.r), 0 if p.r == self.rows-1 else side(0, p.c, p.r), 0 if p.c == 0 else far(side(1, p.c-1, p.r)))
    # ---- moving pieces ----
    def lift(self, i):
        """Take a piece off the shelf, or pick up a loose one with everything joined to it. False if it is already in place."""
        p = self.pieces[i]
        if p.at == 'f': return False
        if p.at == 's': self.shelf.remove(i); p.at = 'l'; p.g = -1
        return True
    def put_back(self, i, where=None):
        """Back onto the shelf. Only a piece on its own can go back."""
        p = self.pieces[i]
        if p.at != 'l' or len(self.group(i)) > 1: return False
        p.at = 's'; p.g = -1; self.shelf.insert(len(self.shelf) if where is None else max(0, min(len(self.shelf), where)), i); return True
    def move(self, i, x, y):
        """Move a loose piece, and what is joined to it, so that its middle is at x, y."""
        p = self.pieces[i]; dx, dy = x-p.x, y-p.y
        for k in self.group(i): q = self.pieces[k]; q.x += dx; q.y += dy
    def turn(self, i):
        """A quarter turn clockwise."""
        p = self.pieces[i]
        if p.at == 'f' or not self.turned: return False
        if p.at == 's': p.rot = (p.rot+1) % 4; return True
        l = self.group(i); cx, cy = p.x, p.y
        for k in l: q = self.pieces[k]; q.rot = (q.rot+1) % 4; q.x, q.y = cx-(q.y-cy), cy+(q.x-cx)
        return True
    @staticmethod
    def _spin(x, y, rot):
        for _ in range(rot): x, y = -y, x
        return x, y
    def drop(self, i, near=NEAR):
        """Let go. Returns 'fixed' if it went into place, 'joined' if it met its neighbours on the table, or ''."""
        l = self.group(i); p = self.pieces[i]; tol = near*min(self.cw, self.ch)
        if p.rot == 0 and math.hypot(p.x-self.home(i)[0], p.y-self.home(i)[1]) < tol: self._fix(l); return 'fixed'
        joined = False
        for k in list(l):
            q = self.pieces[k]; hx, hy = self.home(k)
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                c, r = q.c+dc, q.r+dr
                if not (0 <= c < self.cols and 0 <= r < self.rows): continue
                n = r*self.cols+c; o = self.pieces[n]
                if o.at != 'l' or n in l or o.rot != q.rot: continue
                ax, ay = self._spin(-dc*self.cw, -dr*self.ch, q.rot); ex, ey = o.x+ax-q.x, o.y+ay-q.y
                if math.hypot(ex, ey) < tol:
                    self.move(i, p.x+ex, p.y+ey); g = max([q.g, o.g, *(z.g for z in self.pieces)])+1
                    for z in l+self.group(n): self.pieces[z].g = g
                    l = self.group(i); joined = True
        if not joined: self._keep_on_table(i)
        return 'joined' if joined else ''
    def _keep_on_table(self, i):
        l = [self.pieces[k] for k in self.group(i)]; p = self.pieces[i]; dx = max(EDGE[0]-min(q.x for q in l), min(0, EDGE[1]-max(q.x for q in l))) if min(q.x for q in l) < EDGE[0] or max(q.x for q in l) > EDGE[1] else 0; dy = max(EDGE[2]-min(q.y for q in l), min(0, EDGE[3]-max(q.y for q in l))) if min(q.y for q in l) < EDGE[2] or max(q.y for q in l) > EDGE[3] else 0
        if dx or dy: self.move(i, p.x+dx, p.y+dy)
    def _fix(self, l):
        for k in l: q = self.pieces[k]; q.at = 'f'; q.g = -1; q.rot = 0; q.x, q.y = self.home(k)
    def place(self, i, x, y):
        """Tapping a piece and then a place: anywhere in the right space is near enough."""
        p = self.pieces[i]
        if not self.lift(i): return ''
        self.move(i, x, y); hx, hy = self.home(i)
        if p.rot == 0 and abs(x-hx) < self.cw*.5 and abs(y-hy) < self.ch*.5: self._fix(self.group(i)); return 'fixed'
        return self.drop(i)
    def help(self, i): self.helps += 1; return self.home(i)
    # ---- saving ----
    def dump(self):
        return dict(mode=self.mode, picture=self.picture, size=self.size, turned=self.turned, seed=self.seed, helps=self.helps, edges=self.only_edges, shelf=list(self.shelf), pieces=[[p.at, round(p.x, 4), round(p.y, 4), p.rot, p.g] for p in self.pieces]) if self.mode else {}
    def load(self, d, paintings=0):
        """Carry on a saved puzzle. Anything damaged is ignored and leaves no puzzle."""
        self.clear()
        try:
            pic = d['picture']; ok = d['mode'] in MODES and d['size'] in SIZES and type(d['seed']) is int and type(d['helps']) is int and d['helps'] >= 0 and len(d['pieces']) == d['size'] and (pic in SCENES if d['mode'] == 'day' else pic == '' if d['mode'] == 'pattern' else pic in SCENES or (pic.startswith('painting:') and 0 <= int(pic[9:]) < paintings))
            if not ok: return False
            self.mode, self.picture, self.size, self.turned, self.seed, self.helps, self.only_edges = d['mode'], pic, d['size'], bool(d['turned']), d['seed'], d['helps'], bool(d['edges']); self._cut()
            for p, (at, x, y, rot, g) in zip(self.pieces, d['pieces']):
                if at not in 'slf' or len(at) != 1 or rot not in (0, 1, 2, 3) or not (-2 < float(x) < 4 and -2 < float(y) < 4): raise ValueError
                p.at, p.x, p.y, p.rot, p.g = at, float(x), float(y), rot, int(g)
            self.shelf = [int(i) for i in d['shelf']]
            if sorted(self.shelf) != [i for i, p in enumerate(self.pieces) if p.at == 's']: raise ValueError
            for i, p in enumerate(self.pieces):
                if p.at == 'f': p.x, p.y = self.home(i); p.rot = 0; p.g = -1
        except (KeyError, TypeError, ValueError, AttributeError): self.clear(); return False
        return True
