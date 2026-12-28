"""Harry's paintings of the mosque, the hall and its arches, in place of the 3D ones (3.50).

He painted the mosque by day, an empty hall and one arch. The night, the fardh and the witr arch, and the lamps alight were made
from those. Here they are put together: the sky for the hour behind the mosque, or as many arches as a prayer has parts along the
wall of the hall. The words, the lamps, the glow and the taps are Arches' own, as before.

Everything is in dots of a picture 1920 by 1080, which is the space under the banner on the mat; Q stretches it to any other.

Glide is the way in. A painting cannot be walked round, so the wall comes towards you, the arch goes by, and what is behind it
opens out. It stands where the eye stood in Walk, and draws itself.

Without the folder `painted`, or in the light and dark line themes, the 3D pages are used.
"""
import math, os, random, sys
from ctypes import c_uint, byref
from .qt import ASSETS, Qt, QtCore, QtGui
QRectF, QPointF, QColor, QImage, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QImage, QtGui.QPainter
FOLDER = os.path.join(ASSETS, 'painted')
W, H = 1920., 1080.
NAMES = ('mosque-day', 'mosque-night', 'front-day', 'front-night', 'sky', 'hall', 'room', 'room-lit', 'frame-plain', 'frame-farz', 'frame-witr', 'pillar')
Mode = QPainter.CompositionMode

# ---- the mosque
FRONT = (427., 693.2, 960., 1225.8, 1490.5)                          # the middle of each arch
HALF = ((0, 744), (7, 751), (13, 756), (19.5, 760.5), (28.5, 766), (38.5, 771), (51.5, 777), (64.5, 784), (74.5, 791), (82.5, 799), (88, 807), (92, 817), (94.5, 827), (95.5, 837), (96, 860), (96.5, 967))      # half an arch's opening, from its point down
STEP = 968.                                                           # the ground it stands on
STRIP = (707., 990.)                                                  # the piece of the front that is also kept twice as big, for the way in
TOWERS = ((205., 192.), (1710., 192.)); LAMPS = 779.
CLOCK = (880., 645., 160., 61.)                                       # the sign with the time, on the band of tiles over the middle arch
# ---- the hall
FLOOR, UNDER, ARCH = 812., 206., (948., 1041., 912.)                  # where the wall stands; the bottom of the band of tiles; the picture of an arch: wide, high, and the arch itself
BOARD = 2.05
FRAME = {'farz': 'frame-farz', 'witr': 'frame-witr'}

# height of the sun: the colour of the sky at the top, in the middle, low down; the same low down in the morning; how much night there is; stars
SKY = ((-18., '#081e38', '#0e3a54', '#32687a', '#32687a', 1., 1.), (-10., '#0e2544', '#1d4a68', '#4c7488', '#5c7090', 1., .8), (-5., '#1d3358', '#4c5a86', '#c08a72', '#a884a0', .85, .25),
 (-1., '#36507e', '#8c7c9a', '#eea066', '#e6a898', .55, 0.), (3., '#5478a6', '#b0a4ae', '#f8c48a', '#f4c8ae', .22, 0.), (9., '#6c98c4', '#a8c0ca', '#f6e0b4', '#f4dcc4', .04, 0.), (22., '#6c9ccc', '#a4c6d2', '#f4e8cc', '#f4e8cc', 0., 0.))

def ease(t): t = max(0., min(1., t)); return t*t*(3-2*t)
def mix(a, b, t): a, b = QColor(a), QColor(b); return QColor(*(round(p+(q-p)*t) for p, q in zip(a.getRgb()[:3], b.getRgb()[:3])))
def sky_at(up, morning):
    """The three colours of the sky with the sun this high, how much of the night there is, and how much of the stars."""
    i = next((i for i in range(1, len(SKY)) if up <= SKY[i][0]), len(SKY)-1); a, b = SKY[i-1], SKY[i]; t = max(0., min(1., (up-a[0])/(b[0]-a[0]))); return mix(a[1], b[1], t), mix(a[2], b[2], t), mix(mix(a[3], b[3], t), mix(a[4], b[4], t), morning), a[5]+(b[5]-a[5])*t, a[6]+(b[6]-a[6])*t
def opening(i):
    p = QtGui.QPainterPath(QPointF(FRONT[i], HALF[0][1])); [p.lineTo(FRONT[i]+x, y) for x, y in HALF[1:]]; [p.lineTo(FRONT[i]-x, y) for x, y in HALF[:0:-1]]; p.closeSubpath(); return p
def front_box(i): return QRectF(FRONT[i]-114, 720, 228, 250)
def front_board(i): return QRectF(FRONT[i]-88, 818, 176, 176/560*214)
def bays(kinds):
    """For each part of a prayer from left to right: the middle of its arch, how wide the picture of the arch is, how wide its share of the wall is."""
    w = [1.16 if k in FRAME else 1. for k in kinds]; b = min(420., 1850./sum(w)); x = W/2-sum(w)*b/2; out = []
    for v in w: out.append((x+v*b/2, v*b*.75*ARCH[0]/ARCH[2], v*b)); x += v*b
    return out
def arch_rect(bay):
    """Where the picture of an arch goes. Where there are many, and so narrow ones, they are a little taller for their width."""
    x, w, _ = bay; h = w*ARCH[1]/ARCH[0]*min(1.2, max(1., 1+(345-w)/600)); return QRectF(x-w/2, FLOOR-h, w, h)
def sign_rect(bay):
    """The board over an arch, clear of the band of tiles above it."""
    a = arch_rect(bay); w = min(320., bay[2]*.86); h = min(w/BOARD, a.top()+w*.03-UNDER-14); return QRectF(bay[0]-h*BOARD/2, a.top()+w*.03-10-h, h*BOARD, h)

class Painted:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The paintings; None if they are not all there."""
        if cls.one is None and not cls.failed:
            if all(os.path.isfile(os.path.join(FOLDER, n+'.webp')) for n in NAMES): cls.one = cls()
            else: cls.failed = True; print(f'salaah doors: the paintings are not all in {FOLDER}; the 3D pages are used', file=sys.stderr)
        return cls.one
    def __init__(s): s.art = {}; s.made = {}; r = random.Random(11); s.stars = [(r.uniform(0, W), r.uniform(0, 640)**1., .7+1.5*r.random()**4, r.uniform(.35, 1.)) for _ in range(190)]
    def image(s, name):
        if name not in s.art:
            im = QImage(os.path.join(FOLDER, name+'.webp'))
            if im.isNull(): raise RuntimeError(f'painted/{name}.webp cannot be read')
            s.art[name] = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        return s.art[name]
    def rest(s):
        """Let go of the big pictures that are only wanted now and then: five to eight megabytes each."""
        for n in ('front-day', 'front-night', 'room', 'room-lit', 'frame-plain', 'frame-farz', 'frame-witr'): s.art.pop(n, None)
    @staticmethod
    def blank(w, h): im = QImage(max(1, round(w)), max(1, round(h)), QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); return im
    @staticmethod
    def pen(im): q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform); return q
    @classmethod
    def shaded(cls, im, colour):
        """The same picture in this light, with its edges as they were."""
        out = QImage(im); q = QPainter(out); q.setCompositionMode(Mode.CompositionMode_Multiply); q.fillRect(out.rect(), QColor(colour)); q.setCompositionMode(Mode.CompositionMode_DestinationIn); q.drawImage(0, 0, im); q.end(); return out
    @staticmethod
    def glow(q, x, y, rx, ry, colour, alpha):
        q.save(); q.translate(x, y); q.scale(rx, ry); g = QtGui.QRadialGradient(0, 0, 1); c = QColor(colour)
        for at, k in ((0, 1.), (.25, .62), (.55, .2), (1, 0)): c.setAlphaF(max(0., min(1., alpha*k))); g.setColorAt(at, c)
        q.fillRect(QRectF(-1, -1, 2, 2), g); q.restore()

    # ---- the mosque ----
    def sky(s, q, look):
        top, mid, low, night, stars = sky_at(look.up, look.morning); g = QtGui.QLinearGradient(0, 0, 0, 800); [g.setColorAt(a, c) for a, c in ((0, top), (.48, mid), (.94, low))]; q.fillRect(QRectF(0, 0, W, H), g)
        q.setOpacity(.95-.55*night); q.drawImage(QRectF(0, 0, W, H), s.image('sky')); q.setOpacity(1.)
        if stars > 0:
            q.setPen(Qt.PenStyle.NoPen)
            for x, y, r, k in s.stars: c = QColor('#f2f6ff'); c.setAlphaF(k*stars*(1-.7*y/640)); q.setBrush(c); q.drawEllipse(QPointF(x, y), r, r)
        kind, along = look.body; x = 300+1320*along; y = 640-540*math.sin(math.pi*max(0., min(1., along)))**.8
        if kind == 'sun': low_ = ease((14-look.up)/14); s.glow(q, x, y, 230+120*low_, 230+60*low_, mix('#fff3cf', '#ffc27a', low_), .75); q.setPen(Qt.PenStyle.NoPen); q.setBrush(mix('#fff1c4', '#ffd08a', low_)); q.drawEllipse(QPointF(x, y), 38, 38)
        elif night > .3:
            s.glow(q, x, y, 130, 130, '#dfe9f4', .30*night); a = QtGui.QPainterPath(); a.addEllipse(QPointF(x, y), 36, 36); b = QtGui.QPainterPath(); b.addEllipse(QPointF(x+17, y-7), 32, 32); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#f6eccb')); q.drawPath(a.subtracted(b))
    def light(s, look):
        """The colour the daylight gives the stones."""
        up = look.up; warm = ease((11-up)/9)*ease((up+7)/6); return mix('#ffffff', '#f6d2b4' if look.morning < .5 else '#f3d3c6', warm*.9)
    def building(s, q, look, day, night, r):
        """The front of the mosque, or a piece of it, for the hour. r: where it goes."""
        n = sky_at(look.up, look.morning)[3]; c = s.light(look); im = s.image(day); q.drawImage(r, im if c == QColor('#ffffff') else s.shaded(im, c))
        if n > 0: q.setOpacity(n); q.drawImage(r, s.image(night)); q.setOpacity(1.)
    def front(s, look, w, h, sky=True):
        out = s.blank(w, h); q = s.pen(out); q.scale(w/W, h/H); sky and s.sky(q, look); full = QRectF(0, 0, W, H); s.building(q, look, 'mosque-day', 'mosque-night', full); night = sky_at(look.up, look.morning)[3]
        if look.lit is not None:                                       # the lamp is lit in the arch whose time it is
            q.save(); q.setClipPath(opening(look.lit)); q.setOpacity(.92); q.drawImage(full, s.image('mosque-night')); q.restore(); s.glow(q, FRONT[look.lit], LAMPS, 86, 70, '#ffbe5e', .5)
        else:                                                          # no prayer is due: the tops of the minarets are lit
            for x, y in TOWERS: q.save(); p = QtGui.QPainterPath(); p.addRect(QRectF(x-62, y-46, 124, 74)); q.setClipPath(p); q.setOpacity(.9); q.drawImage(full, s.image('mosque-night')); q.restore(); s.glow(q, x, y, 120, 105, '#ffc868', .55)
        s.boards(q, look.names, front_board, w/W, h/H)
        q.end(); return out
    @staticmethod
    def boards(q, boards, where, kx, ky):
        for i, (_, paint) in boards.items(): r = where(i); im = paint().scaled(max(1, round(r.width()*kx)), max(1, round(r.height()*ky)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); q.drawImage(r, im)

    # ---- the hall ----
    @staticmethod
    def dusk(look): return ease((5-look.up)/10)
    def piece(s, kind, lit, look, w, h):
        """One arch with the room behind it, w dots by h."""
        n = round(s.dusk(look)*8)/8; k = (kind if kind in FRAME else '', lit, n, w, h)
        if k not in s.made:
            if len(s.made) > 14: s.made = {}
            small = lambda im: im.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); out = s.blank(w, h); q = QPainter(out); q.drawImage(0, 0, small(s.room(lit, look))); q.drawImage(0, 0, small(s.frame(kind, look))); q.end(); s.made[k] = out
        return s.made[k]
    def room(s, lit, look): n = s.dusk(look); im = s.image('room-lit' if lit else 'room'); return im if n <= 0 else s.shaded(im, mix('#ffffff', '#f0e6da' if lit else '#a39aa0', n))
    def frame(s, kind, look): n = s.dusk(look); im = s.image(FRAME.get(kind, 'frame-plain')); return im if n <= 0 else s.shaded(im, mix('#ffffff', '#cdbcae', n))
    def pillar(s, q, x, wide):
        im = s.image('pillar'); k = wide/im.width(); cap, base = 52, 64; h = im.height(); y0, y1 = UNDER-3, FLOOR+7; q.drawImage(QRectF(x-wide/2, y0+cap*k-1, wide, y1-y0-(cap+base)*k+2), im, QRectF(0, cap+4, im.width(), h-cap-base-8)); q.drawImage(QRectF(x-wide/2, y0, wide, cap*k), im, QRectF(0, 0, im.width(), cap)); q.drawImage(QRectF(x-wide/2, y1-base*k, wide, base*k), im, QRectF(0, h-base, im.width(), base))
    def hall(s, look, kinds, w, h):
        out = s.blank(w, h); q = s.pen(out); q.scale(w/W, h/H); q.drawImage(QRectF(0, 0, W, H), s.image('hall')); b = bays(kinds); wide = max(24., min(44., b[0][2]*.12)); edges = [x-v/2 for x, _, v in b]+[b[-1][0]+b[-1][2]/2]
        for x, a, _ in b:                                              # each arch rests on the carpet
            g = QtGui.QLinearGradient(0, FLOOR, 0, FLOOR+34); g.setColorAt(0, QColor(6, 26, 28, 130)); g.setColorAt(1, QColor(6, 26, 28, 0)); q.fillRect(QRectF(x-a*.49, FLOOR, a*.98, 34), g)
        [s.pillar(q, x, wide) for x in edges]; n = s.dusk(look)
        if n > 0: q.setCompositionMode(Mode.CompositionMode_Multiply); q.fillRect(QRectF(0, 0, W, H), mix('#ffffff', '#c6b3a0', n)); q.setCompositionMode(Mode.CompositionMode_SourceOver)
        for i, v in enumerate(b):
            r = arch_rect(v); lit = i in look.done
            if lit: s.glow(q, v[0], r.center().y(), v[2]*.62, r.height()*.75, '#ffcf80', .30+.22*n)
            q.drawImage(r, s.piece(kinds[i], lit, look, max(8, round(r.width()*w/W)), max(8, round(r.height()*h/H))))
            if lit: s.glow(q, v[0], FLOOR+36, v[2]*.40, 46, '#ffc878', .20+.16*n)
        s.boards(q, look.signs, lambda i: sign_rect(b[i]), w/W, h/H)
        q.end(); s.rest(); return out

    # ---- for Arches ----
    def picture(s, a, w, h): return s.front(a.look, w, h) if a.kinds is None else s.hall(a.look, a.kinds, w, h)
    def box(s, a, i): return front_box(i) if a.kinds is None else arch_rect(bays(a.kinds)[i]).united(sign_rect(bays(a.kinds)[i]))

QUAD_V = b"""attribute vec2 p; uniform vec4 r; varying mediump vec2 t; void main(){ vec2 u = p+.5; t = vec2(u.x, 1.0-u.y); gl_Position = vec4(mix(r.xy, r.zw, u), 0.0, 1.0); }"""
QUAD_F = b"""precision mediump float; varying mediump vec2 t; uniform float k; uniform sampler2D s; void main(){ vec4 o = texture2D(s, t); gl_FragColor = o.bgra*k; }"""

class Glide:
    """The way through one arch, from 0 to 1. Walk asks it for each picture in place of an eye."""
    END = .93                                                          # how far you go, the front of the mosque being 1 away: by then its arch is wider than the screen
    SMALL = .28                                                        # how big the hall looks from outside
    FAR = .90/(1-SMALL)                                                # and so how far away it is: it fills the screen just as the arch goes by
    MORE = 430                                                         # dots of ceiling above it and of carpet below it, for an arch is taller than a screen
    def __init__(s, plan, to=None):
        s.plan, s.to, s.t, s.held, s.stage = plan, to, 0., None, None; s.i = plan['i']; s.inside = plan['hall']; s.look = plan['look']
    def at(s, t): s.t = t; return s
    # ---- what it is made of: painted once, just before it sets off
    def layers(s):
        P = Painted.get(); l = s.look
        if s.inside:
            kinds = s.plan['kinds']; b = bays(kinds)[s.i]; r = arch_rect(b); wall = P.hall(l, kinds, int(W), int(H)); q = P.pen(wall); q.setCompositionMode(Mode.CompositionMode_DestinationOut); q.drawImage(r, P.piece(kinds[s.i], False, l, max(8, round(r.width())), max(8, round(r.height())))); q.end(); lit = s.i in l.done
            s.focus = QPointF(b[0], r.bottom()-r.height()*.44); return [('room', P.room(lit, l), r, True), ('wall', wall, QRectF(0, 0, W, H), False), ('frame', P.frame(kinds[s.i], l), r, True)]
        i = s.i; hole = opening(i); full = QRectF(0, 0, W, H); sky = QImage(int(W), int(H), QImage.Format.Format_ARGB32_Premultiplied); q = P.pen(sky); P.sky(q, l); q.end()
        base = P.front(l, int(W), int(H), sky=False); q = P.pen(base); sign = s.plan.get('sign'); sign is not None and q.drawImage(QRectF(*CLOCK), sign); q.setCompositionMode(Mode.CompositionMode_DestinationOut); q.fillPath(hole, QColor('black')); q.end()
        a = QRectF(FRONT[i]-150, STRIP[0], 300, STRIP[1]-STRIP[0]); n = 2; near = P.blank(a.width()*n, a.height()*n); q = P.pen(near); q.scale(n, n); q.translate(-a.left(), -a.top()); P.building(q, l, 'front-day', 'front-night', QRectF(0, STRIP[0], W, STRIP[1]-STRIP[0])); q.end(); within = QImage(near)
        if l.lit == i: q = P.pen(within); q.scale(n, n); q.translate(-a.left(), -a.top()); q.setOpacity(.92); q.drawImage(QRectF(0, STRIP[0], W, STRIP[1]-STRIP[0]), P.image('front-night')); q.end()
        for im, mode in ((near, Mode.CompositionMode_DestinationOut), (within, Mode.CompositionMode_DestinationIn)): q = P.pen(im); q.scale(n, n); q.translate(-a.left(), -a.top()); q.setCompositionMode(mode); q.fillPath(hole, QColor('black')) if mode == Mode.CompositionMode_DestinationOut else s.only(q, hole, a); q.end()
        P.rest(); s.focus = QPointF(FRONT[i], 872); kinds = s.to.kinds if s.to is not None else ('sunnah', 'farz', 'sunnah'); hall = s.to.still.toImage() if s.to is not None and s.to.prepare() else P.hall(l, kinds, int(W), int(H))
        m = s.MORE; hall = hall.scaled(int(W), int(H), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); tall = P.blank(W, H+2*m); q = QPainter(tall); q.drawImage(QRectF(0, 0, W, m+2), hall, QRectF(0, 2, W, 8)); low = hall.copy(0, int(H-240), int(W), 240); up = low.mirrored(False, True); q.drawImage(0, int(H+m), up); q.drawImage(0, int(H+m+240), low); q.drawImage(0, m, hall); q.end(); hall = tall
        return [('sky', sky, full, False), ('hall', hall, full, False), ('within', within, a, False), ('base', base, full, False), ('near', near, a, True)]
    @staticmethod
    def only(q, hole, a):
        """Keep what is in the opening."""
        im = Painted.blank(a.width()*2, a.height()*2); p = Painted.pen(im); p.scale(2, 2); p.translate(-a.left(), -a.top()); p.fillPath(hole, QColor('black')); p.end(); q.drawImage(a, im)
    # ---- where each of them is at this moment
    @staticmethod
    def aim(f, x, y, k):
        """Where the place you are making for is on the screen, k times its size; never so far over that the edge of the painting shows."""
        return QPointF(min(f.x()*k, max(W-(W-f.x())*k, x)), min(f.y()*k, max(H-(H-f.y())*k, y)))
    def places(s):
        """[(name, rectangle, how solid)], from the back to the front."""
        t = s.t; f = s.focus
        if s.inside:
            z = .905*ease(t)**1.12; k = 1/(1-z); c = s.aim(f, f.x()+(W/2-f.x())*ease(t*1.15), f.y()+(H*.50-f.y())*ease(t*1.15), k); near = lambda r, m=1.: QRectF(c.x()+(r.left()-f.x())*k*m, c.y()+(r.top()-f.y())*k*m, r.width()*k*m, r.height()*k*m); return [('room', near(s.rects['room'], 1-.045*ease(z/.6)), 1.), ('wall', near(s.rects['wall']), 1.), ('frame', near(s.rects['frame']), 1.)]
        z = s.END*ease(t); u = ease(t*1.05); out = [('sky', QRectF(-W*.06*z, -H*.10*z, W*(1+.12*z), H*(1+.12*z)), 1.)]; big = min(1., s.FAR*s.SMALL/(s.FAR-z)); v = max(u, (big-s.SMALL)/(1-s.SMALL)); cx, cy = f.x()+(W/2-f.x())*v, 920+(640-920)*v; out.append(('hall', QRectF(cx-W/2*big, cy-(640+s.MORE)*big, W*big, (H+2*s.MORE)*big), ease(z/.10)))
        k = 1/(1-z); c = s.aim(f, f.x()+(W/2-f.x())*u, f.y()+(600-f.y())*u, k); near = lambda r: QRectF(c.x()+(r.left()-f.x())*k, c.y()+(r.top()-f.y())*k, r.width()*k, r.height()*k); fade = 1-ease((z-.06)/.42)
        if fade > 0: out.append(('within', near(s.rects['within']), fade))
        out += [('base', near(s.rects['base']), 1.), ('near', near(s.rects['near']), 1.)]
        return out
    # ---- on the graphics
    def hold(s, st):
        if s.held is not None: return
        l = s.layers(); s.rects = {n: r for n, _, r, _ in l}; s.stage = st; s.held = {}
        if getattr(st, 'quad', None) is None: st.quad = st.prog(QUAD_V, QUAD_F, [b'p'], [b'r', b'k', b's'])
        for n, im, _, mip in l:
            im = im.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied); im.reinterpretAsFormat(QImage.Format.Format_RGBA8888); s.held[n] = st.upload(im, False, mip)       # with its edges already weighed, so that they stay clean
    def draw(s, st, look, w, h, jog=(0, 0)):
        s.hold(st); g = st.g; [g.Disable(c) for c in (0x0B71, 0x0B44, 0x0B90)]; g.DepthMask(0); g.ColorMask(1, 1, 1, 1); g.Enable(0x0BE2); g.BlendFunc(1, 0x0303); p, u = st.quad; g.UseProgram(p); g.ActiveTexture(0x84C0); g.Uniform1i(u['s'], 0); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(0x8892, st.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        for n, r, k in s.places(): g.Uniform4f(u['r'], 2*r.left()/W-1, 2*r.top()/H-1, 2*r.right()/W-1, 2*r.bottom()/H-1); g.Uniform1f(u['k'], k); g.BindTexture(0x0DE1, s.held[n]); g.DrawArrays(5, 0, 4)
        g.DepthMask(1)
    def drop(s):
        if s.held and s.stage is not None:
            try: [s.stage.drop(t) for t in s.held.values()]
            except Exception as why: print(f'salaah doors: {why!r}; letting the pictures go', file=sys.stderr)
        s.held = None
