"""Harry's paintings of the study, in place of the 3D one (3.50).

He painted the empty cabinet, the desk and the eighteen things. Here they are put together: each thing in its own arch, the names under them, and
the desk in front with its lamp. The sheets, the words, the taps and the 7" are HadithStudy's own, as before.

Everything is in dots of a picture 1920 by 1080, which is the space under the banner on the mat; Q stretches it to any other. There are two places
to stand, and near says how far you have come from the one to the other: 0, the whole cabinet with the edge of the desk; 1, close up to the desk.

Move is every movement there is. It stands where the eye stood in Glide, and draws itself out of flat pictures, each laid between four corners.

Without the folder `painted`, or in the light and dark line themes, the 3D study is used.
"""
import math, os, sys
from .qt import ASSETS, Qt, QtCore, QtGui
from . import stage as S
from .sayings import HEADINGS
QRectF, QPointF, QColor, QImage, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QImage, QtGui.QPainter
FOLDER = os.path.join(ASSETS, 'painted')
W, H = 1920., 1080.
Mode = QPainter.CompositionMode
FULL = QRectF(0, 0, W, H)

ACROSS = (189., 497., 805.4, 1115.6, 1424., 1730.)                     # the middle of each arch
SILL = (230., 515., 797.); NAME = (261., 547., 832.)                   # what the things stand on in each row; the middle of the band for the names
ROWS = ((14., 288.), (300., 572.), (584., 859.)); CELL = 306.          # each row from top to bottom, and how far from one arch to the next: what a finger may touch
LABEL = 47.                                                            # how high a name is
FIT = dict(faith=.33, prayer=.35, purification=.36, fasting=.42, charity=.42, hajj=.326, knowledge=.42, character=.36, family=.384, community=.42, daily=.42, hereafter=.334, marriage=.42, business=.353, justice=.42, greetings=.388, dress=.372, health=.357)      # how big each thing can be in its arch, clear of the gold
BASE, CLOSE, UP = 859., 1.55, 229.                                     # the ledge of the cabinet; how much bigger the cabinet is from the desk, and how far up its ledge has gone
FLOOR = 94.                                                            # the strip of carpet below the cabinet
DESK = (201.5-950., 214.-355.5, 1497.5, 331.)                            # the picture of the desk, from the middle of its far edge
FLAME = (413., -43.5)                                                  # the flame of its lamp, from there
STAND = (275., 948., .90)                                              # where a thing is set down on the desk, and how big

ease = S.ease
def sizes(near): return .775+.66*near, 1015.-186.*near                 # how big the desk is, and where its far edge
def desk_rect(near): k, y = sizes(near); return QRectF(960+DESK[0]*k, y+DESK[1]*k, DESK[2]*k, DESK[3]*k)
def flame(near): k, y = sizes(near); return QPointF(960+FLAME[0]*k, y+FLAME[1]*k)
def seen(near, x, y): z = 1+(CLOSE-1)*near; return 960+(x-960)*z, BASE-UP*near+(y-BASE)*z          # where a place on the cabinet is on the screen
def back(near, r): z = 1+(CLOSE-1)*near; return QRectF(960+(r.left()-960)/z, BASE+(r.top()-BASE+UP*near)/z, r.width()/z, r.height()/z)
def column(i, rtl=False): c = i % 6; return 5-c if rtl else c
def cell(i, rtl=False): t, b = ROWS[i//6]; return QRectF(ACROSS[column(i, rtl)]-CELL/2, t, CELL, b-t)
def dusk(look): return round(ease((5-look.up)/11)*8)/8

class Painted:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The paintings; None if they are not all there."""
        if cls.one is None and not cls.failed:
            if all(os.path.isfile(os.path.join(FOLDER, n+'.webp')) for n in ('cabinet', 'desk', 'floor', *HEADINGS)): cls.one = cls()
            else: cls.failed = True; print(f'hadith study: the paintings are not all in {FOLDER}; the 3D study is used', file=sys.stderr)
        return cls.one
    @classmethod
    def give_up(cls, why): cls.one, cls.failed = None, True; print(f'hadith study: {why!r}; the 3D study is used', file=sys.stderr)
    def __init__(s): s.art = {}; s.bases = {}; s.little = {}
    def image(s, name):
        if name not in s.art:
            im = QImage(os.path.join(FOLDER, name+'.webp'))
            if im.isNull(): raise RuntimeError(f'painted/{name}.webp cannot be read')
            s.art[name] = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        return s.art[name]
    def rest(s):
        """Let go of the big picture of the cabinet, and of the things as big as they are on the desk."""
        s.art = {n: v for n, v in s.art.items() if n == 'desk'}
    @staticmethod
    def blank(w, h): im = QImage(max(1, round(w)), max(1, round(h)), QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); return im
    @staticmethod
    def pen(im): q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform); return q
    @staticmethod
    def small(im, w, h): return im.scaled(max(1, round(w)), max(1, round(h)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    @staticmethod
    def shade(q, x, y, rx, ry, alpha):
        """The soft shadow under something that stands."""
        q.save(); q.translate(x, y); q.scale(rx, ry); g = QtGui.QRadialGradient(0, 0, 1); [g.setColorAt(a, QColor(8, 18, 16, int(alpha*k))) for a, k in ((0, 255), (.55, 190), (1, 0))]; q.fillRect(QRectF(-1, -1, 2, 2), g); q.restore()
    @staticmethod
    def lift(q, x, y, a, b, more):
        """A soft light on the back of the arch, so that something green stands out from it too."""
        rx, ry = min(132., a*.5+34), min(b*.62+26, 118.); c = QColor('#f3e3b0'); q.save(); q.setClipRect(QRectF(x-131, y-190, 262, 190)); q.translate(x, y-b*.46); q.scale(rx, ry); g = QtGui.QRadialGradient(0, 0, 1)
        for at, k in ((0, 1.), (.55, .82), (.8, .36), (1, 0.)): c.setAlphaF((.62 if more else .34)*k); g.setColorAt(at, c)
        q.fillRect(QRectF(-1, -1, 2, 2), g); q.restore()
    @staticmethod
    def evening(q, look, r, near=0.):
        """In the evening the light comes from the lamp, and the far corners are dim. Only on what is there already."""
        n = dusk(look)
        if n <= 0: return
        f = flame(near); g = QtGui.QRadialGradient(QPointF(f.x()-190, f.y()-260), 1500)
        for at, colour, k in ((0, '#40200a', .04), (.40, '#3a1c0a', .22), (1, '#140c16', .56)): c = QColor(colour); c.setAlphaF(k*n); g.setColorAt(at, c)
        q.setCompositionMode(Mode.CompositionMode_SourceAtop); q.fillRect(r, g); q.setCompositionMode(Mode.CompositionMode_SourceOver)
    @staticmethod
    def glow(q, look, near):
        """The light round the lamp."""
        n = dusk(look); f = flame(near); k = sizes(near)[0]; q.setCompositionMode(Mode.CompositionMode_Plus)
        for r, a in ((105*k, .24+.24*n), (430*k, .05+.17*n)):
            g = QtGui.QRadialGradient(f, r); c = QColor('#ffb347')
            for at, v in ((0, 1.), (.25, .55), (.6, .16), (1, 0.)): c.setAlphaF(a*v); g.setColorAt(at, c)
            q.fillRect(QRectF(f.x()-r, f.y()-r, 2*r, 2*r), g)
        q.setCompositionMode(Mode.CompositionMode_SourceOver)

    # ---- the cabinet ----
    def base(s, w, h, part):
        """The empty cabinet and the strip of carpet below it: this part of it, w dots by h."""
        k = (w, h, part.x(), part.y())
        if k not in s.bases:
            if len(s.bases) > 1: s.bases = {}
            out = s.blank(w, h); q = s.pen(out); q.scale(w/part.width(), h/part.height()); q.translate(-part.left(), -part.top()); im = s.image('cabinet'); f = im.width()/W; r = part.intersected(FULL); q.drawImage(r, im, QRectF(r.x()*f, r.y()*f, r.width()*f, r.height()*f))
            if part.bottom() > H: q.drawImage(QRectF(0, H-1, W, FLOOR+1), s.image('floor'))
            q.end(); s.bases[k] = out; s.rest()
        return s.bases[k]
    def thing(s, name, scale):
        """One of the things, this many times as big as it was painted."""
        k = (name, round(scale, 4))
        if k not in s.little:
            if len(s.little) > 60: s.little = {}
            im = s.image(name); s.little[k] = s.small(im, im.width()*scale, im.height()*scale)
        return s.little[k]
    def cabinet(s, look, w, h, part=FULL, without=None):
        """The cabinet with its things and their names. without: the one that has been taken."""
        out = QImage(s.base(w, h, part)); q = s.pen(out); kx, ky = w/part.width(), h/part.height(); q.scale(kx, ky); q.translate(-part.left(), -part.top())
        for i, name in enumerate(HEADINGS):
            x, y = ACROSS[column(i, look.rtl)], SILL[i//6]; box = cell(i, look.rtl)
            if not box.intersects(part): continue
            im = s.thing(name, FIT[name]*kx); a, b = im.width()/kx, im.height()/ky; s.lift(q, x, y, a, b, name == 'prayer')
            if i != without: s.shade(q, x, y-1, a*.56, 9, .55); q.drawImage(QRectF(x-a/2, y-b, a, b), im)
        s.evening(q, look, part)
        for i, (key, paint) in look.labels.items():
            if cell(i, look.rtl).intersects(part): im = paint(); a = LABEL*im.width()/im.height(); q.drawImage(QRectF(ACROSS[column(i, look.rtl)]-a/2, NAME[i//6]-LABEL/2, a, LABEL), s.small(im, a*kx, LABEL*ky))
        q.end(); return out
    def desk(s, look, w, near):
        """The desk with its lamp, w dots wide, in the light of the hour."""
        im = s.image('desk'); r = desk_rect(near); out = s.small(im, w, w*im.height()/im.width())
        if dusk(look) > 0: q = QPainter(out); q.scale(out.width()/r.width(), out.height()/r.height()); q.translate(-r.left(), -r.top()); s.evening(q, look, r, near); q.end()
        return out
    def scene(s, look, w, h, taken=None):
        """Where you stand, w dots by h: the whole cabinet; or, if something has been taken, the desk, without the thing itself."""
        near = 0. if taken is None else 1.; out = s.cabinet(look, w, h, back(near, FULL), taken); q = s.pen(out); q.scale(w/W, h/H); r = desk_rect(near); s.edge(q, s.behind(near)); q.drawImage(r, s.desk(look, r.width()*w/W, near)); s.glow(q, look, near); q.end(); return out
    @staticmethod
    def edge(q, r):
        """The cabinet is a little darker just behind the desk."""
        g = QtGui.QLinearGradient(0, r.top(), 0, r.bottom()); g.setColorAt(0, QColor(10, 8, 4, 0)); g.setColorAt(1, QColor(10, 8, 4, 105)); q.fillRect(r, g)
    @staticmethod
    def behind(near): k, y = sizes(near); return QRectF(960-587*k, y-46, 1174*k, 46)
    def set_down(s, look, name, w, h):
        """What has been taken, standing on the desk: a picture, and where it goes."""
        x, y, k = STAND; im = s.thing(name, k*w/W); a, b = im.width()*W/w, im.height()*H/h; r = QRectF(x-a/2-20, y-b, a+40, b+26); out = s.blank(r.width()*w/W, r.height()*h/H); q = s.pen(out); q.scale(w/W, h/H); q.translate(-r.left(), -r.top()); s.shade(q, x, y-3, a*.55, 24, .62); q.drawImage(QRectF(x-a/2, y-b, a, b), im); q.end(); return out, r

QUAD_V = b"""attribute vec2 p; uniform vec4 r; uniform vec2 a, b; varying mediump vec2 t; void main(){ vec2 u = p+.5; t = vec2(u.x, 1.0-u.y); gl_Position = vec4(r.xy+a*p.x+b*p.y, 0.0, 1.0); }"""
QUAD_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ vec4 o = texture2D(s, t); gl_FragColor = vec4(o.bgr*k.rgb, o.a)*k.a; }"""
def between(a, b, t): return QRectF(a.x()+(b.x()-a.x())*t, a.y()+(b.y()-a.y())*t, a.width()+(b.width()-a.width())*t, a.height()+(b.height()-a.height())*t)

class Move:
    """One movement, from 0 to 1. Glide asks it for each picture in place of an eye.
    kind: 'desk', heading i goes to the desk and its sheets fan out, or all of it backwards; 'sheet', one grows until it can be read, or goes back; 'turn', to the one beside it."""
    def __init__(s, room, kind, look, taken=None, cards=(), one=None, leafs=(), way=1, back_=False, dim=0.):
        """cards: [(key, paint, box)], the sheets on the desk. one: the sheet that grows, (key, paint, box), and leafs its own page; or the two pages of a turn. Boxes are in dots of the room."""
        s.room, s.kind, s.look, s.taken, s.cards, s.one, s.leafs, s.way, s.back, s.dim = room, kind, look, taken, list(cards), one, list(leafs), way, back_, dim; s.t = 0.; s.held = None; s.stage = None
    def at(s, t): s.t = t; return s
    # ---- what it is made of: painted once, just before it sets off
    def layers(s):
        P = Painted.get(); l = s.look; w, h = int(W), int(H); out = {}; i = s.taken
        if s.kind == 'desk':
            name = HEADINGS[i]; out['wall'] = P.cabinet(l, w, h, QRectF(0, 0, W, H), i), False; r = desk_rect(1.); out['desk'] = P.desk(l, min(r.width(), P.image('desk').width()), 0.), True; out['floor'] = P.image('floor'), False; im = P.image(name); s.size = im.width(), im.height(); out['thing'] = im, True
            im = P.blank(W/4, H/4); q = P.pen(im); q.scale(.25, .25); f, k = flame(0.), sizes(0.)[0]; q.translate(960-f.x(), 540-f.y()); P.glow(q, l, 0.); q.end(); out['glow'] = im, False
            im = P.blank(8, 48); q = P.pen(im); P.edge(q, QRectF(im.rect())); q.end(); out['edge'] = im, False
            im = P.blank(128, 24); q = P.pen(im); P.shade(q, 64, 12, 64, 12, .62); q.end(); out['shade'] = im, False
        else:
            out['scene'] = P.scene(l, w, h, i), False
            if i is not None: im, s.down = P.set_down(l, HEADINGS[i], w, h); out['thing'] = im, False
        for n, (key, paint, _) in enumerate(s.cards): out[f'card{n}'] = paint(), False
        if s.one: out['one'] = s.one[1](), True
        for n, (key, paint) in enumerate(s.leafs): out[f'leaf{n}'] = paint(), True
        im = P.blank(2, 2); im.fill(QColor('black')); out['dark'] = im, False; P.rest(); return out
    # ---- where each of them is at this moment: [(name, rectangle, how solid, how light, how far turned)], from the back to the front
    def places(s): s.list = []; getattr(s, '_'+s.kind)(1-s.t if s.back and s.kind == 'desk' else s.t); return s.list
    def put(s, name, r, solid=1., light=1., turn=0.):
        if abs(solid) > .002: s.list.append((name, r, solid, light, turn))
    def wide(s, r): kx, ky = W/max(1, s.room.width()), H/max(1, s.room.height()); return QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky)
    def _desk(s, t):
        e = ease((t-.06)/.74); z = 1+(CLOSE-1)*e; light = 1-.52*.55*ease((t-.30)/.6); x0, y0 = seen(e, 0, 0); name = HEADINGS[s.taken]
        s.put('wall', QRectF(x0, y0, W*z, H*z), 1., light); s.put('floor', QRectF(x0, y0+H*z-1, W*z, FLOOR*z+1), 1., light); s.put('edge', Painted.behind(e)); s.put('desk', desk_rect(e), 1., light)
        f = flame(e); k = sizes(e)[0]/sizes(0.)[0]; s.put('glow', QRectF(f.x()-W/2*k, f.y()-H/2*k, W*k, H*k), -light)
        # the thing: out of its arch, over and down on to the desk
        u = max(0., min(1., t/.78)); a, b = ease(u/.30), ease((u-.16)/.84); x, y = ACROSS[column(s.taken, s.look.rtl)], SILL[s.taken//6]; px, py = seen(e, x, y); big = FIT[name]*z*(1+.14*a); size = big+(STAND[2]-big)*b; X, Y = px+(STAND[0]-px)*b, py+(STAND[1]-py)*b-105*math.sin(math.pi*b)*(.35+.65*b)+8*a*(1-b); w, h = s.size[0]*size, s.size[1]*size
        s.put('shade', QRectF(X-w*.56, (STAND[1]-3 if b > .5 else py)-(24 if b > .5 else 9), w*1.12, 48 if b > .5 else 18), ease((b-.72)/.28) if b > .5 else 1-ease(a*2)); s.put('thing', QRectF(X-w/2, Y-h, w, h), 1., 1., .085*math.sin(2*math.pi*b))
        many = len(s.cards); sx, sy = seen(e, x, y-80)
        for i, (_, _, box) in enumerate(s.cards):
            v = ease((t-.34-.24*i/max(1, many-1))/.40)
            if v > 0: r = s.wide(box); c = r.center(); k = .12+.88*v; cx, cy = sx+(c.x()-sx)*v, sy+(c.y()-sy)*v-115*math.sin(math.pi*v); s.put(f'card{i}', QRectF(cx-r.width()*k/2, cy-r.height()*k/2, r.width()*k, r.height()*k), min(1., v*5))
    def behind(s, dim):
        s.put('scene', FULL); s.put('dark', FULL, .52*dim)
        if s.taken is not None: s.put('thing', s.down)
        for i, (_, _, box) in enumerate(s.cards): s.put(f'card{i}', s.wide(box))
    def _sheet(s, t):
        u = ease(1-t if s.back else t); r = between(s.wide(s.one[2]), s.wide(s.room.leaf_box()), u); k = ease((u-.01)/.12); s.behind(s.dim+(1-s.dim)*u)
        if k < 1: s.put('one', r)
        s.put('leaf0', r, k)
    def _turn(s, t): r = s.wide(s.room.leaf_box()); u = ease(t); far = r.width()*1.12*s.way; s.behind(1.); s.put('leaf1', r.translated(far*(1-u), 0)); s.put('leaf0', r.translated(-far*u, 0))
    # ---- on the graphics
    def hold(s, st):
        if s.held is not None: return
        l = s.layers(); s.stage = st; s.held = {}
        if getattr(st, 'flat', None) is None: st.flat = st.prog(QUAD_V, QUAD_F, [b'p'], [b'r', b'a', b'b', b'k', b's'])
        for n, (im, mip) in l.items():
            im = im.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied); im.reinterpretAsFormat(QImage.Format.Format_RGBA8888); s.held[n] = st.upload(im, False, mip)       # with its edges already weighed, so that they stay clean
    def draw(s, st, look, w, h, jog=(0, 0)):
        s.hold(st); g = st.g; [g.Disable(c) for c in (0x0B71, 0x0B44, 0x0B90)]; g.DepthMask(0); g.ColorMask(1, 1, 1, 1); g.ClearColor(.12, .24, .30, 1.); g.Clear(0x4000); g.Enable(0x0BE2); p, u = st.flat; g.UseProgram(p); g.ActiveTexture(0x84C0); g.Uniform1i(u['s'], 0); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(0x8892, st.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        for n, r, solid, light, turn in s.places():
            if r.right() <= 0 or r.left() >= W or r.bottom() <= 0 or r.top() >= H: continue
            c = r.center(); C, N = math.cos(turn), math.sin(turn); a, b = r.width(), r.height(); g.BlendFunc(1, 1 if solid < 0 else 0x0303)      # less than nothing: light, which is added
            g.Uniform4f(u['r'], 2*c.x()/W-1+2*jog[0]/w, 2*c.y()/H-1+2*jog[1]/h, 0, 0); g.Uniform2f(u['a'], 2*a*C/W, 2*a*N/H); g.Uniform2f(u['b'], -2*b*N/W, 2*b*C/H); g.Uniform4f(u['k'], light, light, light, min(1., abs(solid))); g.BindTexture(0x0DE1, s.held[n]); g.DrawArrays(5, 0, 4)
        g.DepthMask(1)
    def drop(s):
        if s.held and s.stage is not None:
            try: [s.stage.drop(t) for t in s.held.values()]
            except Exception as why: print(f'hadith study: {why!r}; letting the pictures go', file=sys.stderr)
        s.held = None
