"""Draws a new geometric pattern for every number it is given.

It is done the way pattern makers have long described it: cover the page with regular shapes that fit together, start two lines
from the middle of every side, and let them run until they meet their neighbours. The angle of the lines makes the pattern.
The colours change slowly across the picture, so that no two pieces of a puzzle look the same.
"""
import math, random
from .qt import Qt, QtCore, QtGui
P, C = QtCore.QPointF, QtGui.QColor

PALETTES = (('#1f5a5a', '#2f8b84', '#f3e6c6', '#d99a2b', '#a4563e', '#23406b'), ('#23406b', '#3f74a8', '#f6eedd', '#e0a83a', '#2f8b84', '#6b3b5c'), ('#6b2f3a', '#a4563e', '#f7ead0', '#e6bf6c', '#1f5a5a', '#c8792f'),
            ('#2b2f5e', '#4a6fa0', '#efe6f2', '#dcab4d', '#7d4a70', '#2f8b84'), ('#24493a', '#5c8a5a', '#f5efd9', '#d99a2b', '#23406b', '#a4563e'), ('#17464f', '#3b8a9a', '#fbf3e0', '#e8b84a', '#8a3f55', '#2b5f8a'))

def ngon(n, cx, cy, side, turn): r = side/(2*math.sin(math.pi/n)); return [(cx+r*math.cos(turn+2*math.pi*k/n), cy+r*math.sin(turn+2*math.pi*k/n)) for k in range(n)]
def tiling(kind, s):
    """The shapes of one repeat, and the two steps that repeat it."""
    a = math.pi
    if kind == 'octagon':
        d = s*(1+math.sqrt(2)); return [ngon(8, 0, 0, s, a/8), ngon(4, d/2, d/2, s, 0)], (d, 0), (0, d)
    if kind == 'dodecagon':
        d = s*(2+math.sqrt(3)); r = d/math.sqrt(3); return [ngon(12, 0, 0, s, a/12), ngon(3, r*math.cos(a/6), r*math.sin(a/6), s, a/6+a), ngon(3, r*math.cos(a/2), r*math.sin(a/2), s, a/2+a)], (d, 0), (d/2, d*math.sqrt(3)/2)
    d = s*(3+math.sqrt(3)); r = d/math.sqrt(3); out = [ngon(12, 0, 0, s, a/12)]                                                      # 'great': twelves, sixes and fours
    for k in range(2): t = a/6+k*a/3; out.append(ngon(6, r*math.cos(t), r*math.sin(t), s, t+a/6))
    for k in range(3): t = k*a/3; out.append(ngon(4, d/2*math.cos(t), d/2*math.sin(t), s, t+a/4))
    return out, (d, 0), (d/2, d*math.sqrt(3)/2)
KINDS = {'octagon': (52, 74), 'dodecagon': (58, 78), 'great': (52, 72)}

def star(poly, angle):
    """The star inside one shape: from the middle of each side a line leans in, and stops where it meets the one from the next side."""
    n = len(poly); mid = [((poly[i][0]+poly[(i+1) % n][0])/2, (poly[i][1]+poly[(i+1) % n][1])/2) for i in range(n)]; out = []
    for i in range(n):
        a, b = poly[i], poly[(i+1) % n]; c = poly[(i+2) % n]; t = angle*math.pi/180; u = math.atan2(b[1]-a[1], b[0]-a[0]); v = math.atan2(b[1]-c[1], b[0]-c[0]); p, q = mid[i], mid[(i+1) % n]
        sign = 1 if (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]) > 0 else -1; d1, d2 = u+sign*t, v-sign*t; den = math.cos(d1)*math.sin(d2)-math.sin(d1)*math.cos(d2)
        if abs(den) < 1e-6: k = 0
        else: k = ((q[0]-p[0])*math.sin(d2)-(q[1]-p[1])*math.cos(d2))/den
        out += [p, (p[0]+k*math.cos(d1), p[1]+k*math.sin(d1))]
    return out
def mix(a, b, t): return C(*(int(p+(q-p)*max(0., min(1., t))) for p, q in zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))

def draw(seed, wide=1600, high=1000):
    """The picture for this number, as a QImage."""
    r = random.Random(seed); kind = r.choice(list(KINDS)); lo, hi = KINDS[kind]; angle = r.uniform(lo, hi); shapes = {'octagon': 104, 'dodecagon': 66, 'great': 58}; s = shapes[kind]*r.uniform(.85, 1.15)*wide/1600; one, two = r.sample(range(len(PALETTES)), 2); A, B = ([C(v) for v in PALETTES[k]] for k in (one, two)); lean = r.uniform(.2, 1.3); ox, oy = r.uniform(0, 200), r.uniform(0, 200); sun = (r.uniform(.2, .8)*wide, r.uniform(.2, .8)*high)
    im = QtGui.QImage(wide, high, QtGui.QImage.Format.Format_RGB32); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); polys, U, V = tiling(kind, s); far = math.hypot(wide, high); q.fillRect(im.rect(), A[0])
    def tone(k, x, y):
        t = (x*math.cos(lean)+y*math.sin(lean))/(wide*math.cos(lean)+high*math.sin(lean)); c = mix(A[k], B[k], t*1.15-.07); d = math.hypot(x-sun[0], y-sun[1])/far; return c.lighter(int(118-46*d)) if d < .39 else c.darker(int(100+40*(d-.39)))
    cells = []; reach = int(far/min(math.hypot(*U), math.hypot(*V)))+3
    for i in range(-reach, reach+1):
        for j in range(-reach, reach+1):
            dx, dy = ox+wide/2+i*U[0]+j*V[0], oy+high/2+i*U[1]+j*V[1]
            if -3*s*4 < dx < wide+12*s and -12*s < dy < high+12*s: cells += [(k, [(x+dx, y+dy) for x, y in p]) for k, p in enumerate(polys)]
    path = lambda l: QtGui.QPolygonF([P(*v) for v in l]); none = Qt.PenStyle.NoPen; strands = []
    for k, p in cells:
        cx, cy = sum(v[0] for v in p)/len(p), sum(v[1] for v in p)/len(p); back = tone(0 if len(p) > 4 else 5, cx, cy); q.setPen(QtGui.QPen(back, 1.5)); q.setBrush(back); q.drawPolygon(path(p)); w = star(p, angle); q.setPen(none); q.setBrush(tone(1 if len(p) >= 6 else 4, cx, cy)); q.drawPolygon(path(w)); strands.append(w)
        if len(p) >= 6:                                                       # a smaller star in the middle, and a flower of gold
            n = len(p) if len(p) > 6 else 12; R = min(math.hypot(x-cx, y-cy) for x, y in w); q.setBrush(tone(2, cx, cy)); turn = math.atan2(w[1][1]-cy, w[1][0]-cx); q.drawPolygon(path([(cx+(R*.86 if m % 2 == 0 else R*.52)*math.cos(turn+m*math.pi/n), cy+(R*.86 if m % 2 == 0 else R*.52)*math.sin(turn+m*math.pi/n)) for m in range(2*n)])); q.setBrush(tone(4 if r.random() < .5 else 3, cx, cy)); q.drawPolygon(path([(cx+(R*.44 if m % 2 == 0 else R*.27)*math.cos(turn+m*math.pi/n), cy+(R*.44 if m % 2 == 0 else R*.27)*math.sin(turn+m*math.pi/n)) for m in range(2*n)]))
    q.setBrush(Qt.BrushStyle.NoBrush)
    for z, k in ((s*.20, 0), (s*.135, 2), (s*.045, 3)):                          # the lines themselves: dark edge, cream ribbon, gold thread
        for w in strands: cx, cy = w[0]; c = tone(k, cx, cy); c = c.darker(150) if k == 0 else c; q.setPen(QtGui.QPen(c, z, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.MiterJoin)); q.drawPolygon(path(w))
    q.end(); return im
