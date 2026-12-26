"""Wu'du on the big screen: the washing place, the tap, water that follows your finger, and the boy who lifts it to his face.

Written for OpenGL ES 2 (Raspberry Pi 4). WuduView is a window of its own. It knows nothing about the 7" screen or the rest of
the app: it only sends the signals listed in the class, and is told things through its methods. What counts as washed is in
steps.py, and what comes next in course.py. Units are tenths of a metre. You are at +z, up is +y, and the water falls at x 0.
"""
import json, math, os, random, struct, sys, time
from array import array
from collections import deque
from ctypes import byref, c_uint, c_void_p
from importlib import import_module
from .glue import ARR, ELEM, TEX2D, Glue, mul
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from .course import NAMES, Course
from .parts import back, cross, dot, ease, put, unit, Shape
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen

DATA = os.path.join(ASSETS, 'data')
FONT = 'Sans Serif'                                             # the app's own font is given to the guide
SUN = unit((-.42, .70, .58))
SPOUT = 1.36; KNOB = (0., 2.42, -1.1); FLOOR = -2.95            # the mouth of the tap, the middle of its handle, the bottom of the basin
STEP = .13                                                      # a stroke is washed in steps this long
BUDGET = .006                                                   # seconds of each picture that rubbing may use. What is left over waits for the next one

WORLD_V = b"""attribute vec3 p; attribute vec2 u; attribute vec4 c; attribute vec3 n; uniform mat4 m; uniform vec3 L, Y; varying mediump vec2 t; varying lowp vec4 k;
void main(){ gl_Position = m*vec4(p,1.0); t = u; vec3 l = mix(vec3(.34,.33,.33), vec3(.62,.68,.74), .5*dot(n,Y)+.5) + vec3(.62,.54,.42)*max(dot(n,L),0.0); k = vec4(c.rgb*pow(l, vec3(.4545)), c.a); }"""
WORLD_F = b"""precision mediump float; varying mediump vec2 t; varying lowp vec4 k; uniform sampler2D s; uniform vec4 a; void main(){ vec4 c = texture2D(s,t)*k; gl_FragColor = vec4(mix(c.rgb, a.rgb, a.a), c.a); }"""
# The skin. p, n: place and direction, in the shape's own space; n.w: 1 on hair. c: colour, and the shade in the hollows. w: how wet, and whether it is asked for.
# r, o: how the shape is turned, and where it is. e: the eye. f: where the hand is rubbing, and how strongly. g: how much water falls on it. z: seconds, and how strongly dry places glow.
SKIN_V = b"""attribute vec3 p; attribute vec4 n; attribute vec4 c; attribute vec2 w; uniform mat4 m; uniform mat3 r; uniform vec3 o, e; uniform vec4 f; uniform float g;
varying mediump vec3 N, E, P; varying mediump vec4 k; varying mediump vec4 q; varying mediump vec2 y;
void main(){ vec3 a = r*p + o; N = r*n.xyz; E = e-a; P = p; k = c; gl_Position = m*vec4(a,1.0); vec3 d = p-f.xyz; float x = a.x*2.6;
 q = vec4(w.x, n.y*n.y/(n.y*n.y+n.z*n.z+.001), f.w*exp(-dot(d,d)*5.0) + g*exp(-x*x)*clamp(a.y*1.6+1.1, 0.0, 1.0), step(.001, w.y)); y = vec2(a.x, a.y-a.z); }"""
SKIN_F = b"""precision mediump float; varying mediump vec3 N, E, P; varying mediump vec4 k; varying mediump vec4 q; varying mediump vec2 y; uniform vec3 L; uniform vec2 z; uniform sampler2D s;
void main(){ float w = smoothstep(.30, .60, q.x), u = clamp(q.z, 0.0, 1.0); vec3 n = normalize(N), v = normalize(E);
 vec3 d = mix(texture2D(s, P.xy*.95).rgb, texture2D(s, P.xz*.95+.37).rgb, step(.5, q.y)); vec3 a = texture2D(s, vec2(y.x*.9, y.y*.38+z.x*.95)).rgb;
 n = normalize(n + vec3(d.rg-.5, 0.0)*w*(1.0-u)*.85 + vec3(a.rg-.5, 0.0)*u*1.8); vec3 j = normalize(L+v); float l = max(dot(n,L),0.0), i = max(dot(n,j),0.0), b = 1.0-max(dot(n,v),0.0);
 vec3 t = (mix(vec3(.40,.35,.34), vec3(.62,.66,.71), .5*n.y+.5) + vec3(.66,.57,.45)*l)*mix(.50, 1.0, k.a); vec3 c = k.rgb*sqrt(t); c *= mix(vec3(1.0), vec3(.90,.88,.89), w);
 c += w*(pow(i, 60.0)*.55 + pow(i, 7.0)*.07 + b*b*.26 + .02)*vec3(.88,.96,1.0) + u*(a.b*.24 + .10)*vec3(.74,.92,1.0);
 gl_FragColor = vec4(c + (1.0-w)*z.y*q.w*vec3(.25,.12,-.05), 1.0); }"""
# His head, his clothes and dry hands fill much of the screen, so they are drawn more simply: the light is worked out at the corners. Hair has strands; skin and cloth have a soft shine where they are damp.
HEAD_V = b"""attribute vec3 p; attribute vec4 n; attribute vec4 c; attribute vec2 w; uniform mat4 m; uniform mat3 r; uniform vec3 o, e; uniform vec3 L; uniform vec2 z; varying mediump vec4 k; varying mediump vec3 q; varying mediump vec2 y;
void main(){ vec3 a = r*p + o, N = r*n.xyz; gl_Position = m*vec4(a,1.0); vec3 v = normalize(e-a); float i = max(dot(N, normalize(L+v)), 0.0), b = 1.0-max(dot(N,v),0.0), d = smoothstep(.30, .60, w.x); vec3 t = (mix(vec3(.40,.35,.34), vec3(.62,.66,.71), .5*N.y+.5) + vec3(.66,.57,.45)*max(dot(N,L),0.0))*mix(.50, 1.0, c.a);
#ifdef HAIR
 k = vec4(c.rgb*sqrt(t)*mix(1.0, .62, d), 1.0); q = vec3(pow(i, 14.0)*.10 + d*b*b*.04, pow(i, 14.0)*.34 + d*(pow(i, 26.0)*.55 + b*b*.10), 0.0); y = vec2(atan(p.z, p.x-.1)*3.4, p.y);
#else
 k = vec4(c.rgb*sqrt(t)*(1.0-.10*d) + d*(pow(i, 12.0)*.24 + b*b*.14 + .02)*vec3(.88,.96,1.0) + (1.0-d)*z.y*step(.001, w.y)*vec3(.25,.12,-.05), 1.0); q = vec3(0.0); y = vec2(0.0);
#endif
}"""
HAIR_F = b"""precision mediump float; varying mediump vec4 k; varying mediump vec3 q; varying mediump vec2 y; uniform sampler2D h;
void main(){ float a = texture2D(h, vec2(y.x, y.y*.28)).r*1.44 + texture2D(h, vec2(y.x*2.7+.3, y.y*.45+.2)).r*1.44 - 1.92; a = clamp(a, 0.0, 1.0); gl_FragColor = vec4(k.rgb*(.62+.75*a) + (q.x+q.y*a)*vec3(.90,.95,1.0), 1.0); }"""
PLAIN_F = b"""precision mediump float; varying mediump vec4 k; void main(){ gl_FragColor = k; }"""
# Falling water: a strip that always faces you. o: the top; r: the way across; l: how long; b: how wide at the top and at the bottom; k: colour; z: how far it has run.
FALL_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o, r; uniform vec3 b; uniform vec2 z; varying mediump vec2 t; varying lowp float a;
void main(){ float d = p.y+.5; vec3 q = o + r*p.x*mix(b.x, b.y, sqrt(d)) - vec3(0.0, d*b.z, 0.0); gl_Position = m*vec4(q,1.0); t = vec2(p.x+.5, z.x - sqrt(d*b.z)*z.y); a = 1.0; }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o, r, h; varying mediump vec2 t; void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""

def col(m): return struct.pack('9f', *m[0], *m[1], *m[2])
def mat(m, o): return [*m[0], 0., *m[1], 0., *m[2], 0., *o, 1.]

class WuduView(Glue, QOpenGLWindow):
    changed = Signal()                 # the step has moved on, or the tap was turned: redraw the 7"
    washed = Signal(str, int)          # 'arms', 4: this part of this step has been done
    finished = Signal()                # all of it is done and the tap is off
    chimed = Signal(str)               # a one-off sound: 'done'
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped
    pray = Signal()                    # 'Go to prayer' was tapped

    ways = ('learn', 'own', 'basin')     # the ways offered on the first screen. The app leaves 'basin' out
    def __init__(self, words, font=None, arabic_font=None, samples=0):
        super().__init__(); s = self; s.words = words; s.font = font or FONT; s.arabic = arabic_font or s.font
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(samples); f.setSwapInterval(1); s.setFormat(f)
        s.course = Course(DATA, s._told); s.ready = s.running = s.failed = False; s.lab = {}; s.tex = {}; s.pw, s.ph = 1920, 1200; s.can_close = True; s.look(s.course.cam); s.begin()
        s.last = time.perf_counter(); s.frameSwapped.connect(s._next)
    def _told(self, what, *more):
        if what == 'news': self.changed.emit()
        elif what == 'sound': self.chimed.emit(*more)
        elif what == 'washed': self.washed.emit(*more)
        elif what == 'finished': self.finished.emit()

    # ---- what the app calls ----
    def start(self): self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self): self.running = False
    def begin(self):
        s = self; s.course.menu(); s.knob = 0.; s.clock = 0.; s.queue = deque(); s.hands = {}; s.drops = []; s.rings = []; s.line = None; s.line_at = 0.; s.rnd = random.Random(3); s.shade = 0.; s.look(s.course.cam); s.changed.emit()
    def play(self, mode, only=None): self.course.play(mode, only); self.queue.clear(); self.hands = {}
    def set_words(self, words, font=None):
        self.words = words; self.font = font or self.font
        if self.ready: self.makeCurrent(); self._drop(); self.doneCurrent()
        self.lab = {}
    def levels(self):
        """How loud the water is, for sound.py."""
        c = self.course; return dict(tap=c.flow if self.running else 0., rub=min(1., c.step.rubbing) if self.running and c.phase == 'play' else 0.)
    def _drop(self):
        for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
        self.lab = {}

    # ---- where you stand, and what is under a finger ----
    def look(self, cam):
        s = self; s.eye, s.aim, s.wide = cam; s.ahead = unit(tuple(b-a for a, b in zip(s.eye, s.aim))); s.right = unit(cross(s.ahead, (0, 1, 0))); s.over = cross(s.right, s.ahead); s.deep = math.dist(s.eye, s.aim)
    def sight(self, x, y):
        """The line of sight through a point of the window."""
        w, h = max(1, self.width()), max(1, self.height()); a = (2*x/w-1)*self.wide*w/h/self.deep; b = (1-2*y/h)*self.wide/self.deep; return unit(tuple(self.ahead[i]+self.right[i]*a+self.over[i]*b for i in range(3)))
    def on_screen(self, v):
        """Where a place in the room is in the window."""
        q = tuple(a-b for a, b in zip(v, self.eye)); d = self.deep/(self.wide*dot(q, self.ahead)); w, h = self.width(), self.height(); return (dot(q, self.right)*d*h/w+1)*w/2, (1-dot(q, self.over)*d)*h/2
    def spots(self):
        """What can be tapped: name, and a box in the window."""
        s = self; c = s.course; w, h = s.width(), s.height(); u = h/1200; l = []
        if s.can_close: l += [('close', QRectF(w-120*u, 24*u, 96*u, 96*u))]
        if c.phase == 'menu': l += [(k, QRectF(w/2+(i-len(s.ways)/2)*600*u+20*u, 520*u, 560*u, 330*u)) for i, k in enumerate(s.ways)]
        elif c.phase == 'end': l += [('pray', QRectF(w/2-480*u, 930*u, 460*u, 120*u)), ('menu', QRectF(w/2+20*u, 930*u, 460*u, 120*u))]
        elif c.phase in ('play', 'shut'):
            if c.needs_tap or c.water and c.cam[2] > 1.9: x, y = s.on_screen(KNOB); l += [('tap', QRectF(x-150*u, y-120*u, 300*u, 330*u))]
            r = getattr(c.step, 'rub', c.step)
            if c.phase == 'play' and c.showing is None and hasattr(r, 'goal') and r and getattr(r, 'skin', None) and r.phase == 'rub': l += [('turn', QRectF(w-200*u, h-210*u, 160*u, 160*u))]
        return l

    # ---- fingers ----
    def _down(self, k, x, y):
        s = self; c = s.course
        for name, r in s.spots():
            if r.contains(x, y):
                s.hands[k] = [False, x, y]
                if name == 'close': s.closed.emit()
                elif name == 'pray': s.pray.emit()
                elif name == 'menu': s.begin()
                elif name == 'turn': c.step.turned()
                elif name == 'tap': c.touched(); c.tap()
                else: s.play(name)
                return
        if c.touched(): s.queue.clear()
        s.hands[k] = [c.phase == 'play' and c.showing is None and c.move == 0, x, y]
        if s.hands[k][0]: c.step.press(k, s.eye, s.sight(x, y))
    def _move(self, k, x, y):
        s = self; a = s.hands.get(k)
        if not a: return
        far = math.hypot(x-a[1], y-a[2])
        if a[0] and far >= 2:
            u = s.height()/(2*s.wide); n = min(12, max(1, math.ceil(far/(STEP*u)))) if s.course.step.kind != 'wipe' else 1
            for i in range(n): s.queue.append((k, a[1]+(x-a[1])*(i+1)/n, a[2]+(y-a[2])*(i+1)/n, ((x-a[1])/n/u, (a[2]-y)/n/u)))
        if far >= 2: a[1], a[2] = x, y
    def _up(self, k):
        if self.hands.pop(k, None): self.queue.append((k, None, None, None))
    def touchEvent(self, e):
        """Several fingers can rub at once. If this Qt hands over touches in a way that is not understood, they come as a mouse instead, one finger at a time."""
        if self.one_finger: return e.ignore()
        try:
            if e.type() == QtCore.QEvent.Type.TouchCancel: self.hands = {}; return e.accept()
            for p in e.points():
                q = self.mapFromGlobal(p.globalPosition()); st = p.state().name
                if 'Pressed' in st: self._down(p.id(), q.x(), q.y())
                elif 'Released' in st: self._up(p.id())
                elif 'Updated' in st or 'Moved' in st: self._move(p.id(), q.x(), q.y())
            e.accept()
        except Exception as why: self.one_finger = True; self.hands = {}; print(f'wudu guide: one finger only, {why!r}', file=sys.stderr); e.ignore()
    one_finger = False
    def mousePressEvent(self, e): self._down(-1, e.position().x(), e.position().y())
    def mouseMoveEvent(self, e): self._move(-1, e.position().x(), e.position().y())
    def mouseReleaseEvent(self, e): self._up(-1)

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'wudu guide: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
    def initializeGL(self):
        try: self._build()
        except Exception as why: self._broke(why)
    def paintGL(self):
        if self.failed or not self.ready: return
        try: self._frame()
        except Exception as why: self._broke(why)
    def _frame(self):
        s = self; r = s.devicePixelRatio(); size = int(s.width()*r), int(s.height()*r)
        if size != (s.pw, s.ph): s.pw, s.ph = size; s._drop()
        now = time.perf_counter(); dt = min(.1, now-s.last); s.last = now
        if s.running: s.step(dt)
        s.draw()
    def step(self, dt):
        s = self; c = s.course; s.clock += dt; t = time.perf_counter()
        while s.queue:
            k, x, y, by = s.queue.popleft()
            if c.phase != 'play' or c.move or c.showing: continue
            c.step.lift(k) if x is None else c.step.drag(k, s.eye, s.sight(x, y), by)
            if time.perf_counter()-t > BUDGET: break
        c.update(dt); s.knob += ((1.9 if c.water else 0.)-s.knob)*min(1., dt*7); k = min(1., dt*3.2); e, a, w = c.cam; go = lambda p, q: tuple(i+(j-i)*k for i, j in zip(p, q)); s.look((go(s.eye, e), go(s.aim, a), s.wide+(w-s.wide)*k)); s._falling(dt)
    def _falling(self, dt):
        """Drops that fall, and the rings where water meets the basin."""
        s = self; R = s.rnd; c = s.course; st = c.step; on = c.phase == 'play'
        if c.flow > .9 and R.random() < dt*9: s.rings.append([R.uniform(-.22, .22), R.uniform(-.12, .12), 0.])
        many = 40 if getattr(st, 'phase', '') in ('spit', 'blow') else 16 if st.rubbing > .2 else 5
        if on and len(s.drops) < 24 and R.random() < dt*many:
            q = st.drip(R)
            if q: s.drops.append([*q, 0.])
        for d in s.drops: d[3] += 9.8*4*dt; d[1] -= d[3]*dt
        for d in s.drops:
            if d[1] < FLOOR and d[2] < 1.6: s.rings.append([d[0], d[2], .15])
        s.drops = [d for d in s.drops if d[1] >= FLOOR]
        for r in s.rings: r[2] += dt*1.7
        s.rings = [r for r in s.rings if r[2] < 1][-24:]

    # ---- drawing ----
    def _build(self):
        s = self; g = s.connect_gl(); U = lambda *a: [x.encode() for x in a]; un = U('m', 'r', 'o', 'e', 'f', 'g', 'L', 'z', 's', 'h')
        s.world = s.prog(WORLD_V, WORLD_F, U('p', 'u', 'c', 'n'), U('m', 'L', 'Y', 's', 'a')); s.bare = s.prog(SKIN_V, SKIN_F, U('p', 'n', 'c', 'w'), un); s.plain = s.prog(HEAD_V, PLAIN_F, U('p', 'n', 'c', 'w'), un); s.hairy = s.prog(b'#define HAIR\n'+HEAD_V, HAIR_F, U('p', 'n', 'c', 'w'), un); s.fall = s.prog(FALL_V, TINT_F, U('p'), U('m', 'o', 'r', 'b', 'z', 'k', 's')); s.spr = s.prog(SPR_V, TINT_F, U('p'), U('m', 'o', 'r', 'h', 'k', 's')); s.rect = s.prog(RECT_V, TINT_F, U('p'), U('q', 'k', 's'))
        with open(os.path.join(DATA, 'pieces.json'), encoding='utf-8') as f: j = json.load(f)
        with open(os.path.join(DATA, 'pieces.bin'), 'rb') as f: raw = f.read(j['sky'][0]*28)
        s.parts = {k: v[0] for k, v in j['parts'].items()}; s.vb = s.buf(raw); s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.mesh = {}
        for n in ('arm', 'foot', 'head', 'cup', 'body'):
            k = s.course.skins.get(n) or Shape(os.path.join(DATA, n+'.bin')); b = c_uint(); g.GenBuffers(1, byref(b)); g.BindBuffer(ELEM, b); g.BufferData(ELEM, len(k.faces), k.faces, 0x88E4); s.mesh[n] = s.buf(k.points), s.buf(bytes(2*k.n)), b.value, k.m*3, k.hair*3; k.fresh = True
        g.BindBuffer(ELEM, 0); s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in {**{k: j['tex'][k] for v in s.parts.values() for k, *_ in v if k}, 'drops': True, 'fall': True, 'hair': True, 'glow': False}.items()}
        w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QColor('white')); s.tex[''] = s.upload(w, True); s.tex['ring'] = s.upload(s._ring(), False); s.tex['pool'] = s.upload(s._pool(), False); s.lab = {}; s.ready = True
    @staticmethod
    def _ring():
        im = QtGui.QImage(128, 128, QtGui.QImage.Format.Format_ARGB32); im.fill(QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for w, a in ((14, 60), (8, 110), (4, 200)): q.setPen(QPen(QColor(255, 255, 255, a), w)); q.drawEllipse(12, 12, 104, 104)
        q.end(); return im
    @staticmethod
    def _pool():
        """Water held in a hand, from above."""
        im = QtGui.QImage(128, 128, QtGui.QImage.Format.Format_ARGB32); im.fill(QColor(200, 230, 240, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(QPen(QColor(235, 248, 252, 210), 5)); g = QtGui.QLinearGradient(0, 0, 90, 128); g.setColorAt(0, QColor(236, 248, 252, 225)); g.setColorAt(.5, QColor(160, 208, 224, 190)); g.setColorAt(1, QColor(120, 180, 204, 205)); q.setBrush(g); q.drawEllipse(5, 5, 118, 118); q.setPen(QPen(QColor(255, 255, 255, 230), 6, cap=Qt.PenCapStyle.RoundCap)); q.drawArc(26, 24, 70, 70, 100*16, 60*16); q.end(); return im
    def picture(self, key, w, h, paint):
        """A little picture made with QPainter, kept until the words or the size change."""
        if key not in self.lab:
            if len(self.lab) > 60: self._drop()
            im = QtGui.QImage(max(1, int(w)), max(1, int(h)), QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); paint(q); q.end(); self.lab[key] = (self.upload(im, False, False), im.width(), im.height())
        return self.lab[key]
    def draw(self):
        s = self; g = s.g; c = s.course; asp = s.pw/max(1, s.ph); f = s.deep/s.wide; n, z = 1., 30.; view = [k for i in range(3) for k in (s.right[i], s.over[i], -s.ahead[i], 0.)]+[-dot(s.right, s.eye), -dot(s.over, s.eye), dot(s.ahead, s.eye), 1.]
        m = mul([f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (z+n)/(n-z), -1, 0, 0, 2*z*n/(n-z), 0], view); M = lambda a: struct.pack('16f', *a); items = c.step.draw() if c.phase == 'play' else []
        g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.Disable(0x0BE2); g.Enable(0x0B71); g.DepthFunc(0x0203); g.Enable(0x0B44); g.CullFace(0x0405); g.FrontFace(0x0901); g.ClearColor(.93, .88, .78, 1.); g.Clear(0x4100); g.BindBuffer(ELEM, 0); g.ActiveTexture(0x84C1); g.BindTexture(TEX2D, s.tex['hair']); g.ActiveTexture(0x84C0); g.BindTexture(TEX2D, s.tex['drops'])
        # people first: they hide a good part of the room, which then need not be drawn there
        for i in range(4): g.EnableVertexAttribArray(i)
        for i in items:
            if i['mesh'] not in s.mesh: continue
            pb, wb, eb, count, hair = s.mesh[i['mesh']]; k = i['skin']; g.BindBuffer(ARR, pb); g.VertexAttribPointer(0, 3, 0x1406, 0, 20, c_void_p(0)); g.VertexAttribPointer(1, 4, 0x1400, 1, 20, c_void_p(12)); g.VertexAttribPointer(2, 4, 0x1401, 1, 20, c_void_p(16)); g.BindBuffer(ARR, wb)
            if k is not None and k.fresh: b = bytearray(2*k.n); b[0::2] = k.wet; b[1::2] = k.asked; g.BufferSubData(ARR, 0, 2*k.n, bytes(b)); k.fresh = False
            g.VertexAttribPointer(3, 2, 0x1401, 1, 2, None); g.FrontFace(0x0900 if i['flip'] else 0x0901); g.BindBuffer(ELEM, eb); wet = k is not None and i['mesh'] != 'head'
            for (p, u), first, n in ((s.hairy, 0, hair), (s.bare if wet else s.plain, hair, count-hair)):
                if not n: continue
                g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, M(m)); g.UniformMatrix3fv(u['r'], 1, 0, col(i['m'])); g.Uniform3f(u['o'], *i['o']); g.Uniform3f(u['e'], *s.eye); g.Uniform3f(u['L'], *SUN); g.Uniform1i(u['s'], 0); g.Uniform1i(u['h'], 1); g.Uniform2f(u['z'], s.clock % 40, i['glow']*(.72+.28*math.sin(s.clock*3.4)))
                if wet: g.Uniform4f(u['f'], *c.step.at, min(1., c.step.rubbing)*.9); g.Uniform1f(u['g'], c.flow if c.step.land() else 0.)
                g.DrawElements(4, n, 0x1403, c_void_p(first*2))
        g.BindBuffer(ELEM, 0)
        # the sleeves, the tap, its handle and the room
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.BindBuffer(ARR, s.vb); one = (1, 0, 0), (0, 1, 0), (0, 0, 1)
        for i, (k, t, y, a) in enumerate(((3, 0x1406, 0, 0), (2, 0x1406, 0, 12), (4, 0x1401, 1, 20), (3, 0x1400, 1, 24))): g.VertexAttribPointer(i, k, t, y, 28, c_void_p(a))
        a, b = math.cos(s.knob), math.sin(s.knob)
        for name, r, o, flip in [(i['mesh'], i['m'], i['o'], i['flip']) for i in items if i['mesh'] in ('sleeve', 'upper', 'ball')]+([('tap', one, (0, 0, 0), False), ('knob', ((a, 0, -b), (0, 1, 0), (b, 0, a)), KNOB, False)] if s.wide > 1.2 else [])+[('room', one, (0, 0, 0), False)]:
            q = tuple(unit(x) for x in r); g.FrontFace(0x0900 if flip else 0x0901); g.UniformMatrix4fv(u['m'], 1, 0, M(m if r is one and not any(o) else mul(m, mat(r, o)))); g.Uniform3f(u['L'], *back(q, (0, 0, 0), SUN)); g.Uniform3f(u['Y'], *back(q, (0, 0, 0), (0, 1, 0)))
            g.Disable(0x0B44) if name == 'sleeve' else g.Enable(0x0B44)
            for t, _, _, first, count in s.parts[name]: g.Uniform4f(u['a'], .84, .85, .80, .30 if t else 0.); g.BindTexture(TEX2D, s.tex[t]); g.DrawArrays(4, first, count)       # the tiles are a little pale, so that the skin and the water stand out
        for i in (1, 2, 3): g.DisableVertexAttribArray(i)
        # what you can see through
        g.FrontFace(0x0901); g.Disable(0x0B44); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None); s._water(m, M, items); s._words()
        g.DisableVertexAttribArray(0); g.DepthMask(1); g.Disable(0x0BE2); g.BindBuffer(ARR, 0); g.UseProgram(0)
    def _water(self, m, M, items):
        s = self; g = s.g; c = s.course; st = c.step; play = c.phase == 'play'; land = st.land() if play else None
        p, u = s.spr; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, M(m)); g.Uniform1i(u['s'], 0)
        def sprite(o, r, h): g.Uniform3f(u['o'], *o); g.Uniform3f(u['r'], *r); g.Uniform3f(u['h'], *h); g.DrawArrays(5, 0, 4)
        if play and st.kind == 'rub' and st.water: g.Uniform4f(u['k'], .16, .12, .10, .34); g.BindTexture(TEX2D, s.tex['glow']); o = st.place()[1]; sprite((o[0]-(-.6 if st.left else .6), FLOOR+.02, 0.), (7.4 if st.wrap else 3.6, 0, 0), (0, 0, 2.6))        # a shadow in the basin
        for i in items:
            if i['mesh'] == 'pool': a, b = i['size']; g.Uniform4f(u['k'], 1, 1, 1, .92); g.BindTexture(TEX2D, s.tex['pool']); sprite(i['o'], tuple(x*2*a for x in i['m'][0]), tuple(x*2*b for x in i['m'][2]))
        g.BindTexture(TEX2D, s.tex['ring'])
        for x, z, t in s.rings: r = .15+.9*t; g.Uniform4f(u['k'], 1, 1, 1, .55*(1-t)); sprite((x, FLOOR+.04, z), (r, 0, 0), (0, 0, r))
        g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(u['k'], .88, .95, 1, .85)
        for x, y, z, v in s.drops: sprite((x, y, z), (.075, 0, 0), (0, .10+min(.22, v*.02), 0))
        if c.flow > 0:
            top, under, z = land or (FLOOR, None, 0.); p, u2 = s.fall; g.UseProgram(p); g.UniformMatrix4fv(u2['m'], 1, 0, M(m)); g.Uniform1i(u2['s'], 0); g.BindTexture(TEX2D, s.tex['fall']); g.Uniform3f(u2['r'], *s.right); k = ease(c.flow)
            def fall(y, long, a, b, alpha, z=0., tint=(.93, .98, 1.)): g.Uniform3f(u2['o'], 0, y, z); g.Uniform3f(u2['b'], a, b, long); g.Uniform2f(u2['z'], s.clock*1.9 % 1, .9); g.Uniform4f(u2['k'], *tint, alpha); g.DrawArrays(5, 0, 4)
            fall(SPOUT, (SPOUT-top+.02)*k if c.water else SPOUT-top+.02, .36*(.55+.45*k), .27*k, k)
            if under is not None and c.flow > .8: fall(under+.05, under-FLOOR, .42, .17, .85*(c.flow-.8)*5, z, (.70, .84, .90))
            if c.flow > .8 and land: p, u = s.spr; g.UseProgram(p); g.BindTexture(TEX2D, s.tex['glow']); r = .62+.07*math.sin(s.clock*23); g.Uniform4f(u['k'], .95, .99, 1, .50); sprite((0, top+.03, .12), (r, 0, 0), (0, r*.36, 0))       # white water where it lands

    # ---- words and buttons, laid over the picture ----
    def put_at(self, t, x, y, a=1.):
        g = self.g; u = self.rect[1]; im, c, d = t; g.Uniform4f(u['q'], 2*x/self.pw-1, 1-2*(y+d)/self.ph, 2*c/self.pw, 2*d/self.ph); g.Uniform4f(u['k'], 1, 1, 1, a); g.BindTexture(TEX2D, im); g.DrawArrays(5, 0, 4)
    def _circle(self, x, y, z, k):
        """A soft ring round a point of the window."""
        s = self; g = s.g; u = s.rect[1]; r = s.devicePixelRatio(); g.BindTexture(TEX2D, s.tex['ring']); g.Uniform4f(u['q'], 2*(x*r-z/2)/s.pw-1, 1-2*(y*r+z/2)/s.ph, 2*z/s.pw, 2*z/s.ph); g.Uniform4f(u['k'], *k); g.DrawArrays(5, 0, 4)
    def _words(self):
        s = self; g = s.g; c = s.course; st = c.step; W = s.words; h = s.ph/1200; g.Disable(0x0B71); p, u = s.rect; g.UseProgram(p); g.Uniform1i(u['s'], 0); r = s.devicePixelRatio(); spots = {k: QRectF(q.x()*r, q.y()*r, q.width()*r, q.height()*r) for k, q in s.spots()}; big = c.showing == 'basin'
        if c.phase == 'play': s.put_at(s.picture(s.top_key(), 660*h, 190*h, s._top), 40*h, 32*h)
        if c.phase == 'menu': s.put_at(s.picture('menu', 1500*h, 230*h, s._title), (s.pw-1500*h)/2, 230*h)
        if c.phase == 'end': s.put_at(s.picture('end', 1500*h, 820*h, s._end), (s.pw-1500*h)/2, 70*h)
        t = c.words(); t = W[t] if t and c.phase not in ('menu', 'end') else ''; t = t.replace('{step}', W['names'][NAMES.index(c.names[min(len(c.over), len(c.names)-1)])]) if '{step}' in t else t        # the line that says what to do. It changes softly
        if t != s.line: s.line = t; s.line_at = s.clock
        if t: im = s.text(t, int((70 if big else 46)*h), '#1f5f5a', wide=int(s.pw*(.84 if big else .68))); s.put_at(im, (s.pw-im[1])/2, s.ph-(50 if big else 70)*h-im[2], ease((s.clock-s.line_at)/.35))
        if c.needs_tap and not c.showing: s._circle(*s.on_screen(KNOB), 250*h*(1+.06*math.sin(s.clock*4)), (1, .86, .45, .95))
        if c.phase == 'play' and not c.move:
            w = getattr(st, 'wants', None); w = w if w and not c.needs_tap else None
            if w and not c.showing: s._circle(*s.on_screen(w), 260*h*(1+.07*math.sin(s.clock*4)), (1, .86, .45, .95))
            if c.showing and st.ring: s._circle(*s.on_screen(st.ring), 180*h, (1, 1, 1, .95))
            if st.kind == 'wipe' and st.phase in ('back', 'forward') and not c.showing: m, o = st.boy.place(); t = (s.clock*.45) % 1; t = t if st.phase == 'back' else 1-t; s._circle(*s.on_screen(put(m, o, st.on_head(t, .2))), 120*h, (1, .86, .45, .95*math.sin(math.pi*((s.clock*.45) % 1))))        # it shows which way
        for k, q in spots.items():
            if k in ('turn', 'close'): s.put_at(s.picture(k, q.width(), q.height(), lambda p: getattr(s, '_'+k)(p, q.width())), q.x(), q.y())
            elif k in ('learn', 'own', 'basin', 'pray') or k == 'menu': s.put_at(s.picture('b_'+k, q.width(), q.height(), lambda p: s._button(p, q.width(), q.height(), k)), q.x(), q.y())
        g.Enable(0x0B71)
    def write(self, q, r, t, px, colour, bold=True, wrap=False, arabic=False):
        """Words in a box, made smaller if they would not fit."""
        flag = Qt.AlignmentFlag.AlignCenter.value | (Qt.TextFlag.TextWordWrap.value if wrap else 0)
        while True:
            f = QtGui.QFont(self.arabic if arabic else self.font); f.setWeight(QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Medium); f.setPixelSize(px); b = QtGui.QFontMetricsF(f).boundingRect(QRectF(0, 0, r.width(), 9999), flag, t)
            if px < 12 or b.width() <= r.width() and b.height() <= r.height(): break
            px -= 2
        q.setFont(f); q.setPen(QColor(colour)); q.drawText(r, flag, t)
    def _card(self, q, w, h, fill='#fdf8ec'): q.setPen(QPen(QColor('#d9b46a'), 4)); q.setBrush(QColor(fill)); q.drawRoundedRect(QRectF(3, 3, w-6, h-6), 34, 34)
    def _title(self, q): h = self.ph/1200; q.scale(h, h); self._card(q, 1500, 230); self.write(q, QRectF(40, 20, 1420, 100), self.words['title'], 84, '#20463f'); self.write(q, QRectF(40, 126, 1420, 70), self.words['choose_way'], 46, '#7a5a20')
    def _button(self, q, w, h, k):
        W = self.words; u = self.ph/1200
        if k in ('pray', 'menu'): self._card(q, w, h, '#1e9e57' if k == 'pray' else '#fdf8ec'); return self.write(q, QRectF(20, 8, w-40, h-16), W[k], int(50*u), '#ffffff' if k == 'pray' else '#20463f')
        self._card(q, w, h, '#1f5f5a'); self.write(q, QRectF(24*u, 40*u, w-48*u, 110*u), W[k], int(62*u), '#fdf8ec'); self.write(q, QRectF(36*u, 160*u, w-72*u, 130*u), W[k+'_line'], int(38*u), '#f1deb0', bold=False, wrap=True)
    def _end(self, q):
        h = self.ph/1200; W = self.words; q.scale(h, h); self._card(q, 1500, 820); self.write(q, QRectF(40, 24, 1420, 90), W['ready'], 66, '#20463f'); self.write(q, QRectF(40, 116, 1420, 60), W['end_title'], 42, '#7a5a20'); self.write(q, QRectF(60, 184, 1380, 300), W['end_ar'], 74, '#20463f', wrap=True, arabic=True)
        self.write(q, QRectF(80, 494, 1340, 130), W['end_say'], 42, '#7a5a20', wrap=True, bold=False); self.write(q, QRectF(80, 630, 1340, 160), W['end_means'], 44, '#20463f', wrap=True, bold=False)
    def top_key(self):
        """What the card at the top left says: the drops of this side that are full, and how full the next one is, in tenths."""
        c = self.course; st = c.step; r = getattr(st, 'rub', None) or st; share = 0
        if st.kind == 'rub' or getattr(st, 'rub', None): share = r.skin.share/.945 if r.phase == 'rub' else 0
        elif st.kind == 'wipe': share = {'back': st.along*.5, 'forward': 1-.5*st.along}.get(st.phase, 0)
        n = st.count-st.side*st.times; hide = c.showing in ('demo', 'full'); return 'top', c.name, st.side, st.times, n, 0 if hide or n >= st.times else int(10*max(0., min(1., share)))
    def _top(self, q):
        """Which step it is, and a drop for each time."""
        s = self; h = s.ph/1200; W = s.words; _, name, side, times, n, part = s.top_key(); q.scale(h, h); s._card(q, 660, 190); i = NAMES.index(name); t = W.get(name+('_left' if side else '_right')) or W['names'][i]
        s.write(q, QRectF(24, 16, 350, 86), t, 52, '#20463f'); s.write(q, QRectF(24, 100, 350, 60), W['of'].format(n=i+1)+('  ·  '+W['once'] if times == 1 else ''), 34, '#7a5a20')
        for k in range(times):
            full = 10 if k < n else part if k == n else 0; x = 440+k*84+(84 if times == 1 else 0); y = 98; p = QtGui.QPainterPath(QPointF(x, y-58)); p.cubicTo(x+8, y-30, x+34, y-8, x+34, y+16); p.cubicTo(x+34, y+58, x-34, y+58, x-34, y+16); p.cubicTo(x-34, y-8, x-8, y-30, x, y-58)
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#e4eef0')); q.drawPath(p); q.save(); q.setClipPath(p); q.setBrush(QColor('#2f8fb3')); q.drawRect(QRectF(x-40, y+50-110*full/10, 80, 112)); q.restore(); q.setPen(QPen(QColor('#1f5f7a'), 4)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(p)
    def _turn(self, q, n):
        q.scale(n/160, n/160); q.setPen(QPen(QColor('#d9b46a'), 5)); q.setBrush(QColor('#fdf8ec')); q.drawEllipse(QRectF(4, 4, 152, 152)); c = QColor('#1f5f5a'); pen = QPen(c, 10); pen.setCapStyle(Qt.PenCapStyle.RoundCap); q.setPen(pen); q.setBrush(Qt.BrushStyle.NoBrush); q.drawArc(QRectF(44, 44, 72, 72), 50*16, 280*16)
        q.setPen(Qt.PenStyle.NoPen); q.setBrush(c); a = math.radians(50); x, y = 80+36*math.cos(a), 80-36*math.sin(a); q.drawPolygon(QtGui.QPolygonF([QPointF(x+20, y+14), QPointF(x-18, y+8), QPointF(x+12, y-22)]))
    def _close(self, q, n):
        q.scale(n/96, n/96); q.setPen(QPen(QColor('#d9b46a'), 4)); q.setBrush(QColor('#fdf8ec')); q.drawEllipse(QRectF(3, 3, 90, 90)); p = QPen(QColor('#8a3b26'), 9); p.setCapStyle(Qt.PenCapStyle.RoundCap); q.setPen(p); q.drawLine(34, 34, 62, 62); q.drawLine(62, 34, 34, 62)
