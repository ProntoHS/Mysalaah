"""Harry's paintings of the street, in place of the 3D one (3.51).

He painted the garden and the bedroom, the middle of the house, and the end with the mosque. They have been joined into one long picture, kept
twice, by day and with the lamps lit, with holes where the sky is seen. The sheets, the words, the taps and the 7" are DuaHouse's own, as before.

There are two measures. A dot is a dot of a picture 1920 by 1080, which is the space under the banner on the mat; the page stretches it to any other. A place
in the street is told in steps from the left end of the garden, and the street is HIGH steps high. A view is the piece of the street that fills the page:
(left, top, width), in steps. Going into a place is only that piece growing smaller.

`street-*` is the whole street, in five tiles; `<kind>-*` is one place again, twice as fine, for when you stand before it. The street goes on beyond both ends,
for the places near the ends are seen with room beside them for the cards.

Move is every movement there is. It stands where the eye stood in Glide, and draws itself out of flat pictures, each laid between four corners.
Without the folder `painted`, or in the light and dark line themes, the 3D street is used.
"""
import math, os, random, sys
from .qt import ASSETS, Qt, QtCore, QtGui
from . import stage as S
from .places import KINDS, STOP, STOPS
QRectF, QPointF, QColor, QImage, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QImage, QtGui.QPainter
FOLDER = os.path.join(ASSETS, 'painted')
W, H = 1920., 1080.
Mode = QPainter.CompositionMode
FULL = QRectF(0, 0, W, H)

HIGH = 1449.; WIDE = HIGH*W/H                                          # the street, and how much of it is seen from across the road
LEFT, RIGHT = -950., 8879.                                             # how far it has been painted
TILES = 5; TILE = (RIGHT-LEFT)/TILES; OVER = 2.                         # its tiles, and how far each goes on under the next
HOMES = (0., 2406., 4880.)                                             # the left edge of each of its three parts
SIDE = .22                                                             # how far across the page the middle of a place is when you have gone to it: to the left, with its cards on the right
REACH = .30                                                            # how far to each side of that its finer picture goes, as a part of the page
#: each place: its middle; how wide the view of it is
AT = dict(protection=(407, 1186, 1350), waking=(1181, 820, 1250), sleep=(1370, 1060, 1400), prayer=(1985, 985, 1400), forgiveness=(2232, 1100, 1050), knowledge=(2690, 905, 1560), guidance=(2990, 1035, 1250),
          morning=(2927, 303, 1100), evening=(4501, 303, 1100), food=(3705, 1040, 1550), family=(4370, 1065, 1250), gratitude=(4675, 1000, 1150), worry=(5195, 935, 1500), health=(5370, 748, 900), home=(5850, 925, 1450), travel=(6490, 1090, 1750), mosque=(7160, 640, 2200))
#: where its name is, in dots, before its part of the street
NAMES = dict(protection=(303, 1032), waking=(880, 737), sleep=(1010, 1000), prayer=(1500, 1000), forgiveness=(1663, 712), knowledge=(214, 930), guidance=(440, 1000), morning=(388, 368), food=(968, 1000), evening=(1561, 368), family=(1420, 1000), gratitude=(1690, 934),
             worry=(240, 1000), health=(365, 660), home=(722, 1000), travel=(1212, 1040), mosque=(1651, 984))
#: what a finger may touch: left, top, right, bottom, in steps
TAP = dict(protection=(0, 380, 640, 1449), waking=(985, 640, 1375, 990), sleep=(874, 548, 1690, 1338), prayer=(1726, 548, 2480, 1338), forgiveness=(2095, 900, 2400, 1250), knowledge=(2536, 548, 2822, 1338), guidance=(2822, 548, 3213, 1338), morning=(2590, 20, 3270, 462), evening=(4160, 20, 4840, 462),
           food=(3270, 548, 4103, 1338), family=(4149, 548, 4853, 1338), gratitude=(4570, 760, 4790, 1240), worry=(4905, 548, 5475, 1338), health=(5270, 655, 5475, 860), home=(5521, 548, 6085, 1338), travel=(6095, 800, 6880, 1390), mosque=(6780, 20, 7460, 1338))
TAPS = sorted(KINDS, key=lambda k: (TAP[k][2]-TAP[k][0])*(TAP[k][3]-TAP[k][1]))
LABEL = 58.

# height of the sun: the colour of the sky at the top, in the middle, low down; the same low down in the morning; how much night there is; stars. (The same as over the mosque of the prayers.)
SKY = ((-18., '#081e38', '#0e3a54', '#32687a', '#32687a', 1., 1.), (-10., '#0e2544', '#1d4a68', '#4c7488', '#5c7090', 1., .8), (-5., '#1d3358', '#4c5a86', '#c08a72', '#a884a0', .85, .25),
 (-1., '#36507e', '#8c7c9a', '#eea066', '#e6a898', .55, 0.), (3., '#5478a6', '#b0a4ae', '#f8c48a', '#f4c8ae', .22, 0.), (9., '#6c98c4', '#a8c0ca', '#f6e0b4', '#f4dcc4', .04, 0.), (22., '#6c9ccc', '#a4c6d2', '#f4e8cc', '#f4e8cc', 0., 0.))

ease = S.ease
def mix(a, b, t): a, b = QColor(a), QColor(b); return QColor(*(round(p+(q-p)*t) for p, q in zip(a.getRgb()[:3], b.getRgb()[:3])))
def sky_at(up, morning):
    """The three colours of the sky with the sun this high, how much of the night there is, and how much of the stars."""
    i = next((i for i in range(1, len(SKY)) if up <= SKY[i][0]), len(SKY)-1); a, b = SKY[i-1], SKY[i]; t = max(0., min(1., (up-a[0])/(b[0]-a[0]))); return mix(a[1], b[1], t), mix(a[2], b[2], t), mix(mix(a[3], b[3], t), mix(a[4], b[4], t), morning), a[5]+(b[5]-a[5])*t, a[6]+(b[6]-a[6])*t
def dark(look): return round(sky_at(look.up, look.morning)[3]*8)/8     # how far the lamps have taken over, in eighths
def view_of(kind, rtl=False):
    """The piece of the street you see when you have gone to a place."""
    x, y, w = AT[kind]; h = w*H/W; return x-w*(1-SIDE if rtl else SIDE), max(0., min(HIGH-h, y-h*.53)), w
def home(stop): return HOMES[stop], 0., WIDE
def across(v, box):
    """A piece of the street, (left, top, right, bottom), in dots of the page when this is the view."""
    k = W/v[2]; return QRectF((box[0]-v[0])*k, (box[1]-v[1])*k, (box[2]-box[0])*k, (box[3]-box[1])*k)
def tile(i): return LEFT+i*TILE, 0., LEFT+(i+1)*TILE+(OVER if i < TILES-1 else 0.), HIGH
def fine(kind, rtl=False): x, y, w = view_of(kind, rtl); c = AT[kind][0]; a, b = AT[kind][0]-REACH*w, AT[kind][0]+REACH*w; return max(LEFT, a), y, min(RIGHT, b), y+w*H/W
def between(a, b, t, bump=0.):
    """On the way from one view to another. Going in, what you go to stays where it is on the page; from place to place, you step back a little on the way."""
    e = ease(t); w = a[2]*(b[2]/a[2])**e
    k = (w-a[2])/(b[2]-a[2]) if abs(b[2]-a[2]) > 200 and not bump else e
    x, y = (p+(q-p)*k for p, q in zip(a[:2], b[:2])); f = 1+bump*math.sin(math.pi*e); g = min(f, WIDE/w); c, m = x+w/2, y+w*H/W/2; w *= g; h = w*H/W; return c-w/2, max(0., min(HIGH-h, m-h/2)), w

class Painted:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The paintings; None if they are not all there."""
        if cls.one is None and not cls.failed:
            if all(os.path.isfile(os.path.join(FOLDER, n+'.webp')) for n in ('sky', *(f'{k}-{d}' for d in ('day', 'night') for k in (*(f'street{i}' for i in range(TILES)), *KINDS)))): cls.one = cls()
            else: cls.failed = True; print(f'dua house: the paintings are not all in {FOLDER}; the 3D street is used', file=sys.stderr)
        return cls.one
    @classmethod
    def give_up(cls, why): cls.one, cls.failed = None, True; print(f'dua house: {why!r}; the 3D street is used', file=sys.stderr)
    def __init__(s): s.lit = {}; s.clouds = None; r = random.Random(11); s.stars = [(r.uniform(0, W), r.uniform(0, 760), .7+1.5*r.random()**4, r.uniform(.35, 1.)) for _ in range(230)]
    @staticmethod
    def image(name):
        im = QImage(os.path.join(FOLDER, name+'.webp'))
        if im.isNull(): raise RuntimeError(f'painted/{name}.webp cannot be read')
        return im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    def at_this_hour(s, name, look):
        """A piece of the street in the light of the hour. The last few are kept: the three tiles before you, and what you are likely to go to and come from."""
        k = name, dark(look)
        if k not in s.lit:
            while len(s.lit) >= 6: s.lit.pop(next(iter(s.lit)))
            n = k[1]
            if n >= 1: im = s.image(name+'-night')
            else:
                im = s.image(name+'-day')
                if n > 0: q = QPainter(im); q.setCompositionMode(Mode.CompositionMode_SourceAtop); q.setOpacity(n); q.drawImage(0, 0, s.image(name+'-night')); q.end()
            s.lit[k] = im
        else: s.lit[k] = s.lit.pop(k)                                   # the last to be let go
        return s.lit[k]
    @staticmethod
    def blank(w, h): im = QImage(max(1, round(w)), max(1, round(h)), QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); return im
    @staticmethod
    def pen(im): q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform); return q
    @staticmethod
    def glow(q, x, y, rx, ry, colour, alpha):
        q.save(); q.translate(x, y); q.scale(rx, ry); g = QtGui.QRadialGradient(0, 0, 1); c = QColor(colour)
        for at, k in ((0, 1.), (.25, .62), (.55, .2), (1, 0)): c.setAlphaF(max(0., min(1., alpha*k))); g.setColorAt(at, c)
        q.fillRect(QRectF(-1, -1, 2, 2), g); q.restore()
    def sky(s, look, w, h):
        """The whole sky. It is so far off that it stays where it is while the street goes by."""
        out = s.blank(w, h); q = s.pen(out); q.scale(w/W, h/H); top, mid, low, night, stars = sky_at(look.up, look.morning); g = QtGui.QLinearGradient(0, 0, 0, 800); [g.setColorAt(a, c) for a, c in ((0, top), (.48, mid), (.94, low))]; q.fillRect(FULL, g)
        if s.clouds is None: s.clouds = s.image('sky')
        q.setOpacity(.95-.55*night); q.drawImage(FULL, s.clouds); q.setOpacity(1.); q.setPen(Qt.PenStyle.NoPen)
        if stars > 0:
            for x, y, r, k in s.stars: c = QColor('#f2f6ff'); c.setAlphaF(k*stars*(1-.7*y/760)); q.setBrush(c); q.drawEllipse(QPointF(x, y), r, r)
        kind, along = look.body; x = 300+1320*along; y = 520-468*math.sin(math.pi*max(0., min(1., along)))**.8
        if kind == 'sun': late = ease((14-look.up)/14); s.glow(q, x, y, 230+120*late, 230+60*late, mix('#fff3cf', '#ffc27a', late), .75); q.setPen(Qt.PenStyle.NoPen); q.setBrush(mix('#fff1c4', '#ffd08a', late)); q.drawEllipse(QPointF(x, y), 34, 34)
        elif night > .3: s.glow(q, x, y, 130, 130, '#dfe9f4', .30*night); a = QtGui.QPainterPath(); a.addEllipse(QPointF(x, y), 32, 32); b = QtGui.QPainterPath(); b.addEllipse(QPointF(x+15, y-6), 28.5, 28.5); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#f6eccb')); q.drawPath(a.subtracted(b))
        q.end(); return out
    def scene(s, look, w, h, kind=None, stop=0):
        """The still picture, w dots by h: a part of the street with its names, or one place."""
        v = view_of(kind, look.rtl) if kind else home(stop); out = s.sky(look, w, h); q = s.pen(out); q.scale(w/W, h/H)
        for i in seen(v): s.lay(q, across(v, tile(i)), s.at_this_hour(f'street{i}', look))
        if kind: s.lay(q, across(v, fine(kind, look.rtl)), s.faded(s.at_this_hour(kind, look)))
        else:
            for k in STOPS[stop]: im = look.labels[k][1](); r = name_box(k, im.width()/im.height(), look.low); q.drawImage(r, im.scaled(max(1, round(r.width()*w/W)), max(1, round(r.height()*h/H)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
        q.end(); return out
    @staticmethod
    def lay(q, r, im):
        """Only the part of it that is on the page, which is far quicker when it is much bigger."""
        p = r.intersected(FULL.adjusted(-4, -4, 4, 4))
        if p.isEmpty(): return
        a, b = im.width()/r.width(), im.height()/r.height(); q.drawImage(p, im, QRectF((p.x()-r.x())*a, (p.y()-r.y())*b, p.width()*a, p.height()*b))
    @staticmethod
    def faded(im):
        """With its two sides melting away, so that it does not show where it ends."""
        out = QImage(im); q = QPainter(out); q.setCompositionMode(Mode.CompositionMode_DestinationIn); g = QtGui.QLinearGradient(0, 0, out.width(), 0); c = QColor('black'); [(c.setAlphaF(k), g.setColorAt(a, c)) for a, k in ((0, 0.), (.07, 1.), (.93, 1.), (1, 0.))]; q.fillRect(out.rect(), g); q.end(); return out
def seen(*views): return [i for i in range(TILES) if any(tile(i)[0] < v[0]+v[2] and tile(i)[2] > v[0] for v in views)]
def name_box(kind, shape, low=False):
    """Where a name is, in dots. shape: its width to its height. low: the board with the du'a for now lies on the road (there is no 7"), so the lowest names make room for it."""
    x, y = NAMES[kind]; y = y if not low or y < 900 else 870. if y < 960 else 938.; w = LABEL*shape; return QRectF(x-w/2, y-LABEL/2, w, LABEL)

QUAD_V = b"""attribute vec2 p; uniform vec4 r; varying highp vec2 t; void main(){ vec2 u = p+.5; t = vec2(u.x, 1.0-u.y); gl_Position = vec4(r.xy+r.zw*p, 0.0, 1.0); }"""
QUAD_F = b"""precision highp float; varying highp vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ vec4 o = texture2D(s, t); gl_FragColor = vec4(o.bgr*k.rgb, o.a)*k.a; }"""

class Move:
    """One movement, from 0 to 1. Glide asks it for each picture in place of an eye.
    kind: 'in', from one view to another, with the cards of the place you leave going back into it and those of the one you come to coming out; 'along', from one part of the street to the next;
    'sheet', a card grows until it can be read, or goes back; 'turn', to the one beside it."""
    def __init__(s, room, kind, look, a=None, b=None, out=(), into=(), one=None, leafs=(), way=1, back_=False, dim=0.):
        """a, b: where you were and where you come to: a kind, or a number for a part of the street. (For the last two movements: a, where you are.) out, into: [(key, paint, box)], cards. one: the card that grows, (key, paint, box), and leafs its own page; or the two pages of a turn."""
        s.room, s.kind, s.look, s.a, s.b, s.out, s.into, s.one, s.leafs, s.way, s.back, s.dim = room, kind, look, a, b, list(out), list(into), one, list(leafs), way, back_, dim; s.t = 0.; s.held = None; s.stage = None
    def at(s, t): s.t = t; return s
    def view(s, w): return view_of(w, s.look.rtl) if isinstance(w, str) else home(w)
    def ends(s): return [w for w in (s.a, s.b) if w is not None]
    # ---- what it is made of: painted once, just before it sets off
    def layers(s):
        P = Painted.get(); l = s.look; w, h = int(W), int(H); out = {}
        if s.kind in ('in', 'along'):
            out['sky'] = P.sky(l, w/2, h/2), False; va, vb = s.view(s.a), s.view(s.b); lo, hi = min(va[0], vb[0]), max(va[0]+va[2], vb[0]+vb[2])
            for i in seen((lo, 0., hi-lo)): out[f'street{i}'] = P.at_this_hour(f'street{i}', l), False
            for p in s.ends():
                if isinstance(p, str): out['fine '+p] = P.faded(P.at_this_hour(p, l)), True
                else:
                    for k in STOPS[p]: out['name '+k] = l.labels[k][1](), True
        else: out['scene'] = P.scene(l, w, h, *((s.a, 0) if isinstance(s.a, str) else (None, s.a))), False
        for n, (key, paint, _) in enumerate(s.out): out[f'out{n}'] = paint(), False
        for n, (key, paint, _) in enumerate(s.into): out[f'into{n}'] = paint(), False
        if s.one: out['one'] = s.one[1](), True
        for n, (key, paint) in enumerate(s.leafs): out[f'leaf{n}'] = paint(), True
        im = P.blank(2, 2); im.fill(QColor('black')); out['dark'] = im, False; return out
    # ---- where each of them is at this moment: [(name, rectangle, how solid)], from the back to the front
    def places(s): s.list = []; getattr(s, '_'+s.kind)(s.t); return s.list
    def put(s, name, r, solid=1.):
        if solid > .002: s.list.append((name, r, solid))
    def wide(s, r): kx, ky = W/max(1, s.room.width()), H/max(1, s.room.height()); return QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky)
    def street(s, v, names):
        s.put('sky', FULL); [s.put(f'street{i}', across(v, tile(i))) for i in seen(v)]
        for p in s.ends():
            if isinstance(p, str): s.put('fine '+p, across(v, fine(p, s.look.rtl)), ease((1.75-v[2]/AT[p][2])/.6))
            else:
                k = WIDE/v[2]
                for n in STOPS[p]: key, (im, _) = 'name '+n, s.shape['name '+n]; r = name_box(n, im, s.look.low); s.put(key, QRectF((r.x()/W*WIDE+HOMES[p]-v[0])*W/v[2], (r.y()/H*HIGH-v[1])*W/v[2], r.width()*k, r.height()*k), names[p])
    def _in(s, t):
        """The cards of the one go back into it, you go, and the cards of the other come out."""
        a, b = s.view(s.a), s.view(s.b); far = isinstance(s.a, str) and isinstance(s.b, str); v = between(a, b, t, .55 if far else 0.); s.street(v, {p: 1-ease(t/.45) if p == s.a else ease((t-.6)/.4) for p in s.ends()})
        for name, l, kind, u in (('out', s.out, s.a, 1-t/.30), ('into', s.into, s.b, (t-.58)/.42)):
            if u <= 0 or not l: continue
            x, y, _ = AT[kind]; k = W/v[2]; px, py = (x-v[0])*k, (y-v[1])*k; n = len(l)
            for i, (_, _, box) in enumerate(l):
                e = ease(u*1.5-.5*i/max(1, n-1))
                if e > .01: r = s.wide(box); c = r.center(); g = .10+.90*e; cx, cy = px+(c.x()-px)*(.25+.75*e), py+(c.y()-py)*(.25+.75*e); s.put(f'{name}{i}', QRectF(cx-r.width()*g/2, cy-r.height()*g/2, r.width()*g, r.height()*g), min(1., e*3))
    def _along(s, t): s.street(between(s.view(s.a), s.view(s.b), t), {s.a: 1-ease(t/.30), s.b: ease((t-.70)/.30)})
    def behind(s, dim, cards=1.): s.put('scene', FULL); s.put('dark', FULL, DIM*dim); [s.put(f'out{i}', s.wide(box), cards) for i, (_, _, box) in enumerate(s.out)]
    def _sheet(s, t):
        u = ease(1-t if s.back else t); a, b = s.wide(s.one[2]), s.wide(s.room.leaf_box()); r = QRectF(*(p+(q-p)*u for p, q in zip(a.getRect(), b.getRect()))); k = ease((u-.01)/.12); s.behind(s.dim+(1-s.dim)*u, 1-ease((u-.55)/.35))
        if k < 1: s.put('one', r)
        s.put('leaf0', r, k)
    def _turn(s, t): r = s.wide(s.room.leaf_box()); u = ease(t); far = r.width()*1.12*s.way; s.behind(1.); s.put('leaf1', r.translated(far*(1-u), 0)); s.put('leaf0', r.translated(-far*u, 0))
    # ---- on the graphics
    def hold(s, st):
        if s.held is not None: return
        l = s.layers(); s.stage = st; s.held = {}; s.shape = {n: (im.width()/im.height(), 0) for n, (im, _) in l.items()}
        if getattr(st, 'flat', None) is None: st.flat = st.prog(QUAD_V, QUAD_F, [b'p'], [b'r', b'k', b's'])
        for n in list(l):
            im, mip = l.pop(n); im = im.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied); im.reinterpretAsFormat(QImage.Format.Format_RGBA8888); s.held[n] = st.upload(im, False, mip)       # with its edges already weighed, so that they stay clean
    def draw(s, st, look, w, h, jog=(0, 0)):
        s.hold(st); g = st.g; [g.Disable(c) for c in (0x0B71, 0x0B44, 0x0B90)]; g.DepthMask(0); g.ColorMask(1, 1, 1, 1); g.ClearColor(.12, .24, .30, 1.); g.Clear(0x4000); g.Enable(0x0BE2); g.BlendFunc(1, 0x0303); p, u = st.flat; g.UseProgram(p); g.ActiveTexture(0x84C0); g.Uniform1i(u['s'], 0); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(0x8892, st.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        for n, r, solid in s.places():
            if r.right() <= 0 or r.left() >= W or r.bottom() <= 0 or r.top() >= H: continue
            c = r.center(); g.Uniform4f(u['r'], 2*c.x()/W-1+2*jog[0]/w, 2*c.y()/H-1+2*jog[1]/h, 2*r.width()/W, 2*r.height()/H); g.Uniform4f(u['k'], 1., 1., 1., min(1., solid)); g.BindTexture(0x0DE1, s.held[n]); g.DrawArrays(5, 0, 4)
        g.DepthMask(1)
    def drop(s):
        if s.held and s.stage is not None:
            try: [s.stage.drop(t) for t in s.held.values()]
            except Exception as why: print(f'dua house: {why!r}; letting the pictures go', file=sys.stderr)
        s.held = None
DIM = .50                                                              # how dark it is behind a du'a
