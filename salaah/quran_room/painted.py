"""Harry's paintings of the Qur'an room, in place of the 3D one (3.50).

He painted the empty bookcase, the stand, an open book, a cover and a back. The red books and the flat pages were made from those. Here
they are put together: 38 backs on the two shelves of a bookcase, each with its number and name, or the thirty juz; the sky for the hour in
the windows; and the stand with the book you are reading open on it. The boards, the taps and the places are QuranRoom's own, as before.

Everything is in dots of a picture 1920 by 1080, which is the space under the banner on the mat; Q stretches it to any other. A bookcase is
exactly that wide, and half a window at each side of it joins the half beside the next.

Move is every movement there is: along the wall, a book to the stand, a volume opening before you. It stands where the eye stood in Glide,
and draws itself out of flat pictures, each laid between four corners. (Seen from in front, a picture on a slant is one between four corners.)

Without the folder `painted`, or in the light and dark line themes, the 3D room is used.
"""
import math, os, random, sys
from .qt import ASSETS, Qt, QtCore, QtGui
from . import stage as S
QRectF, QPointF, QColor, QImage, QPainter, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QImage, QtGui.QPainter, QtGui.QPen
FOLDER = os.path.join(ASSETS, 'painted')
W, H = 1920., 1080.
NAMES = ('room', 'stand', 'book-green', 'book-red', 'cover-green', 'cover-red', 'spine-green', 'spine-red', 'page', 'spread-green', 'spread-red')
CLOTH = {'a': 'green', 'b': 'red'}
Mode = QPainter.CompositionMode

SHELF = (405., 732.); TALL = 293.; LEFT, RIGHT = 132., 1788.           # where the books of each shelf stand, how tall they are, and the row from end to end
STAND = QRectF(572.2, 752.7, 773.5, 405.8)
BOOK = QRectF(672.8, 727.4, 563.6, 241.8)                              # the open book on it
_b = lambda x, y: (960+(x*960/2700-477)*.753, 966+(y*960/2700-425)*.753)
PAGES = tuple(tuple(_b(*p) for p in l) for l in (((636, 308), (1343, 562), (1340, 1127), (383, 828)), ((1343, 562), (2030, 317), (2283, 838), (1340, 1127))))      # its two pages: from the top left, round with the clock
OPEN = QRectF(960-832, 540-520, 1664, 1040); EDGE = 18.                # a juz open before you, with its covers; how far they stand out round the pages
NEAR = 1.20                                                            # how much faster than the wall the stand goes by
HELD = (960., 470., 640., 487.)                                        # a surah's book held up to you: its middle, its height and its width
PANEL = (.474, .50)                                                    # the middle of the front of a cover, without its hinge

# height of the sun: the sky at the top, in the middle, low down; the same low down in the morning; how much night there is; stars. As on the mosque
SKY = ((-18., '#081e38', '#0e3a54', '#32687a', '#32687a', 1., 1.), (-10., '#0e2544', '#1d4a68', '#4c7488', '#5c7090', 1., .8), (-5., '#1d3358', '#4c5a86', '#c08a72', '#a884a0', .85, .25),
 (-1., '#36507e', '#8c7c9a', '#eea066', '#e6a898', .55, 0.), (3., '#5478a6', '#b0a4ae', '#f8c48a', '#f4c8ae', .22, 0.), (9., '#6c98c4', '#a8c0ca', '#f6e0b4', '#f4dcc4', .04, 0.), (22., '#7cb0dc', '#b4d6e4', '#eef0e0', '#eef0e0', 0., 0.))

ease = S.ease
def mix(a, b, t): a, b = QColor(a), QColor(b); return QColor(*(round(p+(q-p)*t) for p, q in zip(a.getRgb()[:3], b.getRgb()[:3])))
def sky_at(up, morning):
    i = next((i for i in range(1, len(SKY)) if up <= SKY[i][0]), len(SKY)-1); a, b = SKY[i-1], SKY[i]; t = max(0., min(1., (up-a[0])/(b[0]-a[0]))); return mix(a[1], b[1], t), mix(a[2], b[2], t), mix(mix(a[3], b[3], t), mix(a[4], b[4], t), morning), a[5]+(b[5]-a[5])*t, a[6]+(b[6]-a[6])*t
def slot(case, i, rtl=False):
    """Where book i of a bookcase stands."""
    n = S.row_of(case); g = (RIGHT-LEFT)/n; k = i % n; return QRectF(RIGHT-(k+1)*g if rtl else LEFT+k*g, SHELF[i//n]-TALL, g, TALL)
def dusk(look): return round(ease((5-look.up)/11)*8)/8

class Painted:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The paintings; None if they are not all there."""
        if cls.one is None and not cls.failed:
            if all(os.path.isfile(os.path.join(FOLDER, n+'.webp')) for n in NAMES): cls.one = cls()
            else: cls.failed = True; print(f"quran room: the paintings are not all in {FOLDER}; the 3D room is used", file=sys.stderr)
        return cls.one
    @classmethod
    def give_up(cls, why): cls.one, cls.failed = None, True; print(f'quran room: {why!r}; the 3D room is used', file=sys.stderr)
    def __init__(s): s.art = {}; s.backs = {}; s.stands = {}
    def image(s, name):
        if name not in s.art:
            im = QImage(os.path.join(FOLDER, name+'.webp'))
            if im.isNull(): raise RuntimeError(f'painted/{name}.webp cannot be read')
            s.art[name] = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        return s.art[name]
    def rest(s):
        """Let go of the two biggest pictures, which are only wanted for a juz. The others, some twenty megabytes, are kept, so that a book sets off at once."""
        for n in ('spread-green', 'spread-red'): s.art.pop(n, None)
    @staticmethod
    def blank(w, h): im = QImage(max(1, round(w)), max(1, round(h)), QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); return im
    @staticmethod
    def pen(im): q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing); return q
    @staticmethod
    def small(im, w, h): return im.scaled(max(1, round(w)), max(1, round(h)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    # ---- the books on the shelf ----
    def back(s, case, i, w, h):
        """The back of a book with nothing written on it, w dots by h. The painted one is taller for its width: the plain cloth in it is shortened, and the round label is moved but never squashed."""
        kind = CLOTH[S.kind_of(case, i)]; k = (kind, case == S.JUZ, w, h)
        if k not in s.backs:
            if len(s.backs) > 11: s.backs = {}
            im = s.image('spine-'+kind); iw, ih = im.width(), im.height(); f = w/iw; out = s.blank(w, h); q = s.pen(out); top, foot = 96, 104
            q.drawImage(QRectF(0, top*f-1, w, h-(top+foot)*f+2), im, QRectF(0, 312, iw, ih-312-foot)); q.drawImage(QRectF(0, 0, w, top*f), im, QRectF(0, 0, iw, top)); q.drawImage(QRectF(0, h-foot*f, w, foot*f), im, QRectF(0, ih-foot, iw, foot))
            d, cy = s.label(case, w, h); p = QtGui.QPainterPath(); p.addEllipse(QPointF(w/2, cy), d/2, d/2); q.setClipPath(p); r = 166*f/2*(d/(166*f)); q.drawImage(QRectF(w/2-r, cy-r, 2*r, 2*r), im, QRectF(iw/2-83, 216.5-83, 166, 166)); q.end(); s.backs[k] = out
        return s.backs[k]
    @staticmethod
    def label(case, w, h): return (w*.70, h*.46) if case == S.JUZ else (w*.69, h*.118+w*.345)      # how big the round label is, and how far down its middle
    def letters(s, q, r, case, i, p, surah, rtl):
        """What is written on a back that stands at r: the number, and for a surah its name, from the top down. p: the Pen of the room."""
        d, cy = s.label(case, r.width(), r.height()); c = QPointF(r.center().x(), r.y()+cy); text = str(i+1 if case == S.JUZ else surah.number); p.line(QRectF(c.x()-d*.40, c.y()-d/2, d*.80, d), text, d*(.56 if len(text) < 3 else .46), '#173f3b')
        if case == S.JUZ: return
        a, z = c.y()+d/2+r.height()*.022, r.bottom()-r.height()*.118; n = z-a; g = r.width(); q.save(); q.translate(r.center().x(), (a+z)/2); q.rotate(90); p.line(QRectF(-n/2, -g*.40, n, g*.78), surah.arabic if rtl else surah.name, g*(.62 if rtl else .47), '#fff3d2', arabic=rtl); q.restore()
    def ribbon(s, q, x, y, wide, long):
        """The end of a ribbon, hanging."""
        p = QtGui.QPolygonF([QPointF(x-wide/2, y), QPointF(x+wide/2, y), QPointF(x+wide/2, y+long), QPointF(x, y+long-wide*.55), QPointF(x-wide/2, y+long)]); g = QtGui.QLinearGradient(x-wide/2, 0, x+wide/2, 0); g.setColorAt(0, QColor('#a93f28')); g.setColorAt(.45, QColor('#cc5b3c')); g.setColorAt(1, QColor('#a23a25')); q.setBrush(g); q.setPen(QPen(QColor('#4a1a10'), 1.6)); q.drawPolygon(p)

    # ---- the wall ----
    def glass(s, q, look, side):
        """The sky, in the half window at one side of a bookcase."""
        top, mid, low, _, stars = sky_at(look.up, look.morning); x = -1. if side < 0 else W-55; g = QtGui.QLinearGradient(0, 60, 0, 660); [g.setColorAt(a, c) for a, c in ((0, top), (.5, mid), (1, low))]; q.fillRect(QRectF(x, 60, 56, 600), g)
        if stars > 0:
            r = random.Random(5+side); q.setPen(Qt.PenStyle.NoPen)
            for _ in range(9): c = QColor('#f2f6ff'); c.setAlphaF(stars*r.uniform(.4, 1.)); q.setBrush(c); a = r.uniform(.8, 1.7); q.drawEllipse(QPointF(x+r.uniform(4, 50), 90+470*r.random()**1.4), a, a)
    @staticmethod
    def lamplight(q, look, r=None):
        """In the evening the room is lit from the middle, and the corners are dim."""
        n = dusk(look)
        if n <= 0: return
        g = QtGui.QRadialGradient(QPointF(960, 500), 1180)
        for at, colour, k in ((0, '#40200a', .05), (.42, '#3a1c0a', .17), (1, '#140c16', .44)): c = QColor(colour); c.setAlphaF(k*n); g.setColorAt(at, c)
        q.setCompositionMode(Mode.CompositionMode_SourceAtop); q.fillRect(r or QRectF(0, 0, W, H), g); q.setCompositionMode(Mode.CompositionMode_SourceOver)      # only on what is there: what is clear stays clear, and soft edges stay soft
    def wall(s, look, case, w, h, pen=None, surahs=None, box=None):
        """A bookcase with its books, w dots by h, without the stand. pen(q): a Pen of the room; None: with nothing in it. box: only this piece of it."""
        out = s.blank(w, h) if box is None else s.blank(box.width()*w/W, box.height()*h/H); q = s.pen(out); kx, ky = w/W, h/H; q.scale(kx, ky)
        if box is not None: q.translate(-box.left(), -box.top())
        q.drawImage(QRectF(0, 0, W, H), s.image('room'))
        if pen is not None:
            p = pen(q); shade = QColor(8, 20, 18)
            for i in range(S.books(case)):
                r = slot(case, i, look.rtl); im = s.back(case, i, round((r.width()-.5)*kx), round(r.height()*ky)); q.drawImage(QRectF(r.x()+.25, r.y(), im.width()/kx, im.height()/ky), im)
            for y, deep in ((SHELF[0]-325, 62), (SHELF[1]-306, 40)):    # the board above throws a little shade on them
                g = QtGui.QLinearGradient(0, y, 0, y+deep); a = QColor(shade); a.setAlpha(120); g.setColorAt(0, a); a.setAlpha(0); g.setColorAt(1, a); q.fillRect(QRectF(LEFT, y, RIGHT-LEFT, deep), g)
            for i in range(S.books(case)): n = case*S.EACH+i+1; s.letters(q, slot(case, i, look.rtl), case, i, p, None if case == S.JUZ else surahs[n], look.rtl)
            if look.place:
                n = look.place[1]-1 if case == S.JUZ else look.place[0]-1-case*S.EACH
                if 0 <= n < S.books(case): r = slot(case, n, look.rtl); s.ribbon(q, r.center().x(), r.bottom()-5, 15, 36)
        s.lamplight(q, look)
        q.end()
        if box is not None and box.left() > 60 and box.right() < W-60: return out
        # the sky goes behind the frames of the windows: laid on last, with the frames cut out of it
        full = s.image('room'); q = s.pen(out); q.scale(kx, ky)
        for side in (-1, 1):
            x = 0. if side < 0 else W-56; im = s.blank(56*kx, 620*ky); p = s.pen(im); p.scale(kx, ky); p.translate(-x, -50); s.glass(p, look, side); p.setCompositionMode(Mode.CompositionMode_DestinationOut); p.drawImage(QRectF(0, 0, W, H), full); p.end(); q.setCompositionMode(Mode.CompositionMode_SourceOver); q.drawImage(QRectF(x, 50, im.width()/kx, im.height()/ky), im)
        q.end(); return out
    # ---- the stand ----
    def stand(s, look, w, h):
        """The stand, and the book you are reading open on it: a picture w by h, clear where the room is."""
        kind = CLOTH[S.kind_of((look.place[0]-1)//S.EACH, (look.place[0]-1) % S.EACH)] if look.place else None; k = (kind, dusk(look), w, h)
        if k not in s.stands: s.stands = {}; out = s.blank(w, h); q = s.pen(out); q.scale(w/W, h/H); s.on_carpet(q); im = s.image('stand'); q.drawImage(STAND, s.small(im, STAND.width()*w/W, STAND.height()*h/H)); kind and s.reading(q, kind, w/W, h/H); q.end(); s.stands[k] = s.lit(out, look); s.rest()
        return s.stands[k]
    @staticmethod
    def on_carpet(q):
        q.save(); q.translate(960, 1010); q.scale(470, 95); g = QtGui.QRadialGradient(0, 0, 1); [g.setColorAt(a, QColor(4, 22, 20, c)) for a, c in ((0, 170), (.72, 130), (1, 0))]; q.fillRect(QRectF(-1, -1, 2, 2), g); q.restore()
    def reading(s, q, kind, kx=1., ky=1.):
        q.drawImage(BOOK, s.small(s.image('book-'+kind), BOOK.width()*kx, BOOK.height()*ky)); (a, b), (c, d) = PAGES[0][1], PAGES[0][2]; p = QtGui.QPolygonF([QPointF(a-3, b-1), QPointF(a+3, b-1), QPointF(c+5, d+1), QPointF(c-5, d+1)]); q.setPen(QPen(QColor('#4a1a10'), 1.2)); q.setBrush(QColor('#bf4f33')); q.drawPolygon(p); s.ribbon(q, c, d, 11, 46)
    @classmethod
    def lit(cls, im, look, where=None):
        """A picture in the light of the evening. where: the place it has in the room."""
        if dusk(look) <= 0: return im
        out = QImage(im); q = QPainter(out); r = where or QRectF(0, 0, W, H); q.scale(im.width()/r.width(), im.height()/r.height()); q.translate(-r.left(), -r.top()); cls.lamplight(q, look, r); q.end(); return out

QUAD_V = b"""attribute vec2 p; uniform vec3 a, b, c; uniform vec4 z; varying mediump vec2 t;
void main(){ vec2 u = p+.5; vec3 q = a*u.x+b*u.y+c; vec2 v = mix(z.xy, z.zw, u); t = vec2(v.x, 1.0-v.y); gl_Position = vec4(q.xy, 0.0, q.z); }"""
QUAD_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ vec4 o = texture2D(s, t); gl_FragColor = vec4(o.bgr*k.rgb, o.a)*k.a; }"""

def corners(r): return ((r.left(), r.top()), (r.right(), r.top()), (r.right(), r.bottom()), (r.left(), r.bottom()))
def lerp(a, b, t): return tuple((p[0]+(q[0]-p[0])*t, p[1]+(q[1]-p[1])*t) for p, q in zip(a, b))
def through(c):
    """The way from a flat picture to one between these four corners: three numbers each for across, for down and for where it begins."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = c; dx, dy = x0-x1+x2-x3, y0-y1+y2-y3; ax, ay, bx, by = x1-x2, y1-y2, x3-x2, y3-y2; d = ax*by-bx*ay
    g, h = ((dx*by-bx*dy)/d, (ax*dy-dx*ay)/d) if abs(d) > 1e-6 else (0., 0.); return (x1-x0+g*x1, y1-y0+g*y1, g), (x3-x0+h*x3, y3-y0+h*y3, h), (x0, y0, 1.)
def carried(points, a, b):
    """Where these points come when the picture they are in is moved so that corners a lie at corners b."""
    (a0, a1, a2), (b0, b1, b2), (c0, c1, _) = through(a); m = (b1-c1*b2, c0*b2-b0, b0*c1-c0*b1, c1*a2-a1, a0-c0*a2, a1*c0-a0*c1, a1*b2-b1*a2, b0*a2-a0*b2, a0*b1-b0*a1); u_, v_, w_ = through(b); out = []
    for x, y in points: u, v, w = (m[k]*x+m[k+1]*y+m[k+2] for k in (0, 3, 6)); X, Y, Z = (u_[k]*u+v_[k]*v+w_[k]*w for k in (0, 1, 2)); out.append((X/Z, Y/Z))
    return tuple(out)
def grown(c, k):
    """A page's cover: its corners a little further out."""
    mx, my = sum(p[0] for p in c)/4, sum(p[1] for p in c)/4; return tuple((mx+(x-mx)*k, my+(y-my)*k) for x, y in c)

class Move:
    """One movement, from 0 to 1. Glide asks it for each picture in place of an eye.
    kind: 'along' from bookcase a to b; 'book' i of bookcase b to the stand, by way of a; 'stand', the book that is on it already; 'volume' n of the thirty juz; 'near', a step nearer."""
    def __init__(s, room, kind, look, a, b=None, i=None, surah=None, n=None, page=None, back=False, there=None):
        s.room, s.kind, s.look, s.a, s.b, s.i, s.surah, s.n, s.page, s.back = room, kind, look, a, a if b is None else b, i, surah, n, page, back; s.there = there; s.t = 0.; s.held = None; s.stage = None; s.way = -1 if look.rtl else 1
        s.seen = range(min(s.a, s.b), max(s.a, s.b)+1); s.done = False
    def at(s, t): s.t = t; return s
    # ---- what it is made of: painted once, just before it sets off
    def layers(s):
        P = Painted.get(); l = s.look; w, h = round(W), round(H); out = {f'wall{n}': (s.room.wall_picture(n), False) for n in s.seen}; full = QRectF(0, 0, W, H)
        im = P.blank(W, STAND.bottom()-660); q = P.pen(im); q.translate(0, -660); P.on_carpet(q); q.drawImage(STAND, P.small(P.image('stand'), STAND.width(), STAND.height())); q.end(); out['stand'] = P.lit(im, l, QRectF(0, 660, W, STAND.bottom()-660)), False
        lit = lambda n: P.lit(P.image(n), l, BOOK)
        if l.place: im = P.blank(BOOK.width()*2, (BOOK.height()+60)*2); q = P.pen(im); q.scale(2, 2); q.translate(-BOOK.left(), -BOOK.top()); P.reading(q, CLOTH[S.kind_of(*divmod(l.place[0]-1, S.EACH))], 2, 2); q.end(); out['mine'] = P.lit(im, l, BOOK.adjusted(0, 0, 0, 60)), True
        kind = None
        if s.kind == 'book': kind = CLOTH[S.kind_of(s.b, s.i)]; r = slot(s.b, s.i, l.rtl); case, i = s.b, s.i
        elif s.n: kind = CLOTH[S.kind_of(S.JUZ, s.n-1)]; r = slot(S.JUZ, s.n-1, l.rtl); case, i = S.JUZ, s.n-1
        if kind:
            s.slot = r; s.gap = r.adjusted(-.5, -6, .5, 42); out['gap'] = P.wall(l, case, W, H, box=s.gap), False; k = 2 if s.kind == 'book' else 2.4; im = QImage(P.back(case, i, round(r.width()*k), round(TALL*k))); q = P.pen(im); P.letters(q, QRectF(im.rect()), case, i, s.room.pen(q), None if case == S.JUZ else s.room.surahs[case*S.EACH+i+1], l.rtl); q.end(); out['back'] = im, True
            im = QImage(P.image('cover-'+kind)); q = P.pen(im)
            if s.surah: t = s.room.front(s.surah); cw, ch = im.width(), im.height(); wide = cw*.86; high = wide*t.height()/t.width(); q.drawImage(QRectF(cw*PANEL[0]-wide/2, ch*PANEL[1]-high/2, wide, high), t)
            else: p = s.room.pen(q); p.rtl = l.rtl; p.line(QRectF(im.width()*PANEL[0]-230, im.height()*PANEL[1]-70, 460, 140), s.room.words['juz'].format(n=s.n), 92, '#f0cf7a')
            q.end(); out['cover'] = im, True
            im = P.blank(64, 64); q = P.pen(im); q.scale(32, 32); q.translate(1, 1); g = QtGui.QRadialGradient(0, 0, 1); [g.setColorAt(x, QColor(6, 14, 12, a)) for x, a in ((0, 150), (.6, 110), (1, 0))]; q.fillRect(QRectF(-1, -1, 2, 2), g); q.end(); out['shade'] = im, False
        if s.kind == 'book': out['open'] = lit('book-'+kind), True
        if s.kind == 'stand' and l.place: out['open'] = lit('book-'+CLOTH[S.kind_of(*divmod(l.place[0]-1, S.EACH))]), True
        if s.kind in ('book', 'stand'): out['page'] = s.soft(P.image('page'), 2), True
        if s.n: out['spread'] = s.soft(P.image('spread-'+kind), 3), True
        if s.page: out['words'] = s.page[1](), False
        P.rest(); return out
    @staticmethod
    def soft(im, sides):
        """A clear line round a picture, so that its edges come out smooth when it is on a slant. sides 2: not on the right, where a page meets the next."""
        im = QImage(im); q = QPainter(im); q.setCompositionMode(Mode.CompositionMode_Clear); w, h = im.width(), im.height(); [q.fillRect(QRectF(*r), QColor('black')) for r in ((0, 0, w, 2), (0, h-2, w, 2), (0, 0, 2, h), (w-2, 0, 2, h))[:2 if sides == 0 else 3 if sides == 2 else 4]]; q.end(); return im
    # ---- where each of them is at this moment: [(name, four corners, how solid, how light, which part of it)], from the back to the front
    def places(s):
        s.list = []; t = s.t; getattr(s, '_'+s.kind)(t); return s.list
    def put(s, name, c, solid=1., light=1., part=(0., 0., 1., 1.)):
        if solid > .002: s.list.append((name, c, solid, light, part))
    def room_at(s, pos, z=1., rise=0., light=1., book=1., slide=0.):
        """The wall and the stands, from bookcase pos of the row. z: how much nearer; rise: how far up they have gone by then."""
        cx, cy = 960., 850.; s.go = lambda c: tuple((cx+(x-cx)*z, cy-rise+(y-cy)*z) for x, y in c)
        for n in s.seen:
            x = (n-pos)*s.way*W
            if abs(x) < W: s.put(f'wall{n}', s.go(corners(QRectF(x, 0, W, H))), 1., light)
            if 'gap' in s.held and n == (S.JUZ if s.n else s.b) and s.t > 0 and abs(x) < W: s.put('gap', s.go(corners(s.gap.translated(x, 0))), 1., light)
        for n in s.seen:
            x = (n-pos)*s.way*W*NEAR
            if abs(x) < W*1.1:
                s.put('stand', s.go(corners(QRectF(x, 660, W, STAND.bottom()-660))), 1., light)
                if 'mine' in s.held and book > 0: s.put('mine', s.go(corners(BOOK.adjusted(0, 0, 0, 60).translated(x+slide, 0))), book, light)
    def _along(s, t): s.room_at(s.a+(s.b-s.a)*ease(t))
    def pages(s, k):
        """From over the stand until the two blank pages fill the screen."""
        fill = 980.; e = ease(k); flat = (corners(QRectF(960-fill, -70, fill, 1220)), corners(QRectF(960, -70, fill, 1220)))
        two = [lerp(s.go(c), f, e) for c, f in zip(PAGES, flat)]; s.bound(two)
        for c, part in zip(two, ((0., 0., 1., 1.), (1., 0., 0., 1.))): s.put('page', c, ease(k/.22), 1., part)
    def bound(s, two, solid=1.):
        """The painted open book, each half carried along with its page: so its covers and the edges of its leaves stay where they belong."""
        mid = (960-BOOK.left())/BOOK.width()
        for i, c in enumerate(two): x0, x1 = ((BOOK.left(), 960.), (960., BOOK.right()))[i]; s.put('open', carried(((x0, BOOK.top()), (x1, BOOK.top()), (x1, BOOK.bottom()), (x0, BOOK.bottom())), PAGES[i], c), solid, 1., ((0., 0., mid, 1.), (mid, 0., 1., 1.))[i])
    @staticmethod
    def lean(k): e = ease(k); return dict(z=1+1.75*e, rise=290*e)
    def _stand(s, t): k = ease(t*.5)*2 if t < .5 else t; k = max(0., (t-.06)/.94); s.room_at(s.a, **s.lean(k)); s.pages(k)
    def _near(s, t):
        e = ease(t); s.room_at(s.a, z=1+.05*e, rise=0, light=.58 if s.n else 1.)
        if s.n: c = lambda r: tuple((960+(x-960)*(1+.16*e), 540+(y-540)*(1+.16*e)) for x, y in corners(r)); s.put('spread', c(OPEN)); s.put('words', c(s.room.painted_spread()))
    def box(s, mid, high, thick, wide, turn, solid=1.):
        """A shut book: its middle on the screen, its size, and how far it has turned: 0 with its back to you, 1 with its front."""
        phi = -math.pi/2*(1-turn); c, n = math.cos(phi), math.sin(phi); far = high*3.4
        def on(x, y, z): X, Z = x*c+z*n, -x*n+z*c; k = far/(far-Z+(wide/2 if turn < 1 else 0)*(1-turn)+thick/2*turn); return mid[0]+X*k, mid[1]+y*k
        a, b, d = wide/2, high/2, thick/2; front = (on(-a, -b, d), on(a, -b, d), on(a, b, d), on(-a, b, d)); back = (on(a, -b, d), on(a, -b, -d), on(a, b, -d), on(a, b, d))
        s.put('shade', corners(QRectF(mid[0]-(wide*c+thick*-n)*.66, mid[1]-high*.56, (wide*c+thick*-n)*1.36, high*1.20)), .9*solid)
        if back[1][0]-back[0][0] > .3: s.put('back', back, 1., .62+.38*-n)
        if front[1][0]-front[0][0] > .3: s.put('cover', front, 1., .66+.34*c)
    def lid(s, left, right, turn, tex):
        """The front of a book turning over on its back, which is on its right. left, right: where its two halves lie when it is open. turn: 0 shut, 1 open. tex(side, corners, light): draws the inside."""
        a = math.pi*turn; c, n = math.cos(a), math.sin(a); top, foot = left[1], left[2]; high = math.hypot(foot[0]-top[0], foot[1]-top[1])
        if c >= 0: o = left[0], left[3]
        else: o = right[1], right[2]
        k = abs(c); x0, x1 = top[0]+(o[0][0]-top[0])*k, foot[0]+(o[1][0]-foot[0])*k; y0, y1 = top[1]+(o[0][1]-top[1])*k-high*.13*n, foot[1]+(o[1][1]-foot[1])*k+high*.10*n
        if k < .012: return
        if c >= 0: s.put('cover', ((x0, y0), top, foot, (x1, y1)), 1., .70+.30*c)
        else: tex(1, (top, (x0, y0), (x1, y1), foot), .72+.28*k)
    def _book(s, t):
        w = .22+.10*abs(s.b-s.a) if s.a != s.b else 0.; pos = s.a+(s.b-s.a)*ease(t/w) if w else s.b; u = max(0., (t-w*.8)/(1-w*.8)) if w else t; k = max(0., (u-.72)/.28); off = ease((u-.02)/.30)
        s.room_at(pos, **s.lean(k), book=1-ease((u-.12)/.20), slide=-s.way*900*off)
        if u <= 0: return
        r = s.slot; cx, cy, hh, ww = HELD; a, b = ease(u/.16), ease((u-.12)/.26); z = ease((u-.47)/.22); e = ease((u-.50)/.25); shut = ww/hh*TALL
        x = r.center().x()+(s.b-pos)*s.way*W; y = r.center().y(); g = 1+.22*a; high = TALL*g+(hh-TALL*g)*b; mx = 960+(x-960)*(1+.10*a); my = 470+(y-470)*(1+.10*a)
        if z <= 0: return s.box((mx+(cx-mx)*b, my+(cy-my)*b), high, r.width()*g*(1-b)+hh*.11*b, shut*high/TALL, .96*b+.04*ease((u-.38)/.09))
        m = .030*hh; whole = QRectF(cx-ww/2, cy-hh/2, ww, hh); leaf = whole.adjusted(m, m, 0, -m); flat = corners(leaf), corners(QRectF(whole.right(), leaf.top(), leaf.width(), leaf.height())); two = [lerp(f, s.go(c), e) for f, c in zip(flat, PAGES)]
        part = ((0., 0., 1., 1.), (1., 0., 0., 1.)); tone = lambda: 1.
        def side(i, c, light): s.put('cover', grown(c, 1+.06*(1-e)+.02), 1., light, (.1, .1, .3, .2)); s.put('page', c, 1., light, part[i])
        s.put('shade', grown(lerp(two[0], (two[0][0], two[1][1], two[1][2], two[0][3]), z), 1.22), .8*(1-e))
        done = ease((e-.45)/.40) if z >= 1 else 0.
        if done < 1: side(0, two[0], 1.); s.lid(grown(two[0], 1.0) if z > .5 else tuple(two[0]), two[1], z, side)
        s.bound(two, done if k <= 0 else 0.)
        if k > 0: s.pages(k)
    def _volume(s, t):
        t = 1-t if s.back else t; s.room_at(S.JUZ, light=1-.42*ease((t-.15)/.5)); s.t = t
        r = s.slot; a, b, c = ease(t/.28), ease((t-.18)/.42), ease((t-.56)/.34)
        if t <= 0: return
        hh = 760.; ww = hh*.79; shut = ww/hh*TALL; g = 1+.22*a; high = TALL*g+(hh-TALL*g)*b; x, y = r.center().x(), r.center().y(); mx = 960+(x-960)*(1+.10*a); my = 470+(y-470)*(1+.10*a)
        if c <= 0: return s.box((mx+(960-mx)*b, my+(540-my)*b), high, r.width()*g*(1-b)+hh*.11*b, shut*high/TALL, b)
        whole = QRectF(960-ww/2, 540-hh/2, ww, hh); l, q = QRectF(OPEN.left(), OPEN.top(), OPEN.width()/2, OPEN.height()), QRectF(960, OPEN.top(), OPEN.width()/2, OPEN.height()); two = lerp(corners(whole), corners(l), c), lerp(corners(whole.translated(ww, 0)), corners(q), c)
        part = ((0., 0., .5, 1.), (.5, 0., 1., 1.)); s.put('spread', two[0], 1., 1., part[0]); s.lid(grown(two[0], 1.012*(1-c)+c), two[1], c, lambda i, k, light: s.put('spread', k, 1., light, part[i])); s.put('words', corners(s.room.painted_spread()), ease((t-.88)/.12) if 'words' in s.held else 0.)
    # ---- on the graphics
    def hold(s, st):
        if s.held is not None: return
        l = s.layers(); s.stage = st; s.held = {}
        if getattr(st, 'four', None) is None: st.four = st.prog(QUAD_V, QUAD_F, [b'p'], [b'a', b'b', b'c', b'z', b'k', b's'])
        for n, (im, mip) in l.items():
            im = im.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied); im.reinterpretAsFormat(QImage.Format.Format_RGBA8888); s.held[n] = st.upload(im, False, mip)       # with its edges already weighed, so that they stay clean
    def draw(s, st, look, w, h, jog=(0, 0)):
        s.hold(st); g = st.g; [g.Disable(c) for c in (0x0B71, 0x0B44, 0x0B90)]; g.DepthMask(0); g.ColorMask(1, 1, 1, 1); g.ClearColor(.12, .24, .30, 1.); g.Clear(0x4000); g.Enable(0x0BE2); g.BlendFunc(1, 0x0303); p, u = st.four; g.UseProgram(p); g.ActiveTexture(0x84C0); g.Uniform1i(u['s'], 0); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(0x8892, st.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        for n, c, solid, light, part in s.places():
            xs, ys = [p[0] for p in c], [p[1] for p in c]
            if n not in s.held or max(xs) <= 0 or min(xs) >= W or max(ys) <= 0 or min(ys) >= H: continue
            for k, v in zip('abc', through([(2*x/W-1+2*jog[0]/w, 2*y/H-1+2*jog[1]/h) for x, y in c])): g.Uniform3f(u[k], *v)
            g.Uniform4f(u['z'], *part); g.Uniform4f(u['k'], light, light, light, min(1., solid)); g.BindTexture(0x0DE1, s.held[n]); g.DrawArrays(5, 0, 4)
        g.DepthMask(1)
    def drop(s):
        if s.held and s.stage is not None:
            try: [s.stage.drop(t) for t in s.held.values()]
            except Exception as why: print(f'quran room: {why!r}; letting the pictures go', file=sys.stderr)
        s.held = None
