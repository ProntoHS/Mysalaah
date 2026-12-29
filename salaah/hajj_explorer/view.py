"""The 3D walk through Hajj on the big screen: drawing, touch, walking, and the order of the steps.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt binding the app is using (salaah/qt.py):
loading a second one into the same program is not safe. No other packages are needed.
HajjView is a window of its own. It knows nothing about the 7" screen or the rest of the app:
it only sends the signals listed in the class, and is told things through its methods.
"""
import json, math, os, struct, time
from array import array
from heapq import heappush, heappop
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
import sys
from importlib import import_module
from ..qt import API, Qt, QtCore, QtGui, Signal as pyqtSignal
from ..looking import LOOK
QRect = QtCore.QRect
QOpenGLWindow = import_module(API + '.QtOpenGL').QOpenGLWindow
QSurfaceFormat, QImage, QPainter, QColor, QFont = QtGui.QSurfaceFormat, QtGui.QImage, QtGui.QPainter, QtGui.QColor, QtGui.QFont

#: The places and their surfaces. In assets/, where an update carries pictures.
ASSETS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets', 'hajj-explorer'))
DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
ROOMS = WORLD['rooms']; ITEMS = {i['id']: i for i in WORLD['items']}; COUNTED = list(ITEMS)
STEPS = [i['id'] for i in sorted((i for i in WORLD['items'] if i['step'] >= 0), key=lambda i: i['step'])]; LAST = len(STEPS)      # the thirteen steps, in order
EYE = 1.5                              # eye height in metres
PACE, BRISK, FAST = 2.6, 4.5, 6.5      # metres a second: walking about, tawaf and sa'i, between the green lights
REACH = 1.2           # how close to the mark on the ground you must stand to pick up or throw a pebble
TAP_SLOP = 16        # a touch that moves less than this many pixels is a tap, not a drag
FONT = 'Sans Serif'  # set this to the app's own font before opening the window
ARABIC_FONT = 'Noto Naskh Arabic'
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value

I, U, F, P = c_int, c_uint, c_float, c_void_p
SIG = dict(ClearColor=(None, F, F, F, F), Clear=(None, U), Enable=(None, U), Disable=(None, U), CullFace=(None, U), DepthMask=(None, c_ubyte),
 BlendFunc=(None, U, U), PolygonOffset=(None, F, F), Viewport=(None, I, I, I, I), GetError=(U,), GetString=(c_char_p, U),
 GenBuffers=(None, I, P), BindBuffer=(None, U, U), BufferData=(None, U, c_ssize_t, P, U), GenTextures=(None, I, P), BindTexture=(None, U, U),
 ActiveTexture=(None, U), TexParameteri=(None, U, U, I), TexImage2D=(None, U, I, I, I, I, I, U, U, P), GenerateMipmap=(None, U),
 CreateShader=(U, U), ShaderSource=(None, U, I, P, P), CompileShader=(None, U), GetShaderiv=(None, U, U, P), GetShaderInfoLog=(None, U, I, P, P),
 CreateProgram=(U,), AttachShader=(None, U, U), BindAttribLocation=(None, U, U, c_char_p), LinkProgram=(None, U), GetProgramiv=(None, U, U, P), UseProgram=(None, U),
 GetUniformLocation=(I, U, c_char_p), Uniform1f=(None, I, F), Uniform2f=(None, I, F, F), Uniform3f=(None, I, F, F, F), Uniform4f=(None, I, F, F, F, F), Uniform1i=(None, I, I),
 UniformMatrix4fv=(None, I, I, c_ubyte, P), EnableVertexAttribArray=(None, U), DisableVertexAttribArray=(None, U), VertexAttribPointer=(None, U, I, U, c_ubyte, I, P),
 DrawArrays=(None, U, I, I), DeleteTextures=(None, I, P), GenFramebuffers=(None, I, P), BindFramebuffer=(None, U, U), FramebufferTexture2D=(None, U, U, U, U, I),
 GenRenderbuffers=(None, I, P), BindRenderbuffer=(None, U, U), RenderbufferStorage=(None, U, U, I, I), FramebufferRenderbuffer=(None, U, U, U, U),
 CheckFramebufferStatus=(U, U))

class GL: pass
TEX2D, ARR, FB, RB = 0x0DE1, 0x8892, 0x8D40, 0x8D41

WORLD_V = b"""attribute vec3 p; attribute vec2 u; attribute vec4 c; uniform mat4 m; varying mediump vec2 t; varying lowp vec4 k;
void main(){ gl_Position = m*vec4(p,1.0); t = u; k = c; }"""
WORLD_F = b"""precision mediump float; varying mediump vec2 t; varying lowp vec4 k; uniform sampler2D s; uniform vec4 n; void main(){ gl_FragColor = texture2D(s,t)*k*n; }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o; uniform vec3 r; uniform vec3 h; varying mediump vec2 t;
void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""

def mul(a, b):  # column-major 4x4
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]

# ---- where you can walk ----
C, GX, GZ, NX, NZ, R = .4, -30, -34, 626, 301, .35
BLOCKS = WORLD['blocks']; WALLS = [b for b in BLOCKS if b[4]]
def zone_of(room): return ROOMS[room]['z']      # which part of the world a place is in; only that part is ever drawn
def time_of(room, at):
    """0 day, 1 sunset or dawn, 2 night. `at` is the number of steps finished."""
    if room == 'camp': return int(at >= 3)
    if room == 'arafah': return int(at >= 4)
    if room == 'muz': return 1 if at >= 6 else 2
    return int(at >= 12) if room in ('mataf', 'hall', 'masa') else 0
PEBBLES = ('pick', 'rami', 'rami3')
def shown(i, at, on=''): return i.get('from', 0) <= at < i.get('until', 99) and not (on in PEBBLES and i.get('on') in PEBBLES)      # while pebbles are thrown, its number would be in the way
def room_at(x, z):
    for k, q in ROOMS.items():
        r = q['r']
        if r[0] <= x <= r[0]+r[2] and r[1] <= z <= r[1]+r[3]: return k
    return ''
def _grid():
    g = bytearray(NX*NZ); span = lambda lo, hi, o, n: range(max(0, math.ceil((lo-o)/C-.5)), min(n, math.floor((hi-o)/C-.5)+1))
    for q in ROOMS.values():
        r = q['r']; xs = span(r[0], r[0]+r[2], GX, NX)
        for j in span(r[1], r[1]+r[3], GZ, NZ): g[j*NX+xs.start:j*NX+xs.stop] = b'\1'*len(xs)
    for b in BLOCKS:
        xs = span(b[0]-R+1e-6, b[2]+R-1e-6, GX, NX)
        for j in span(b[1]-R+1e-6, b[3]+R-1e-6, GZ, NZ): g[j*NX+xs.start:j*NX+xs.stop] = bytes(len(xs))
    return g
FREE = _grid()
def cell(x, z): return min(NZ-1, max(0, int((z-GZ)/C)))*NX + min(NX-1, max(0, int((x-GX)/C)))
def centre(k): return GX+(k % NX+.5)*C, GZ+(k//NX+.5)*C
def clear(a, b):
    n = math.ceil(math.dist(a, b)/.15)
    return all(FREE[cell(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n)] for i in range(1, n))
def near_free(p):
    """The closest spot in the same place that you can stand on, or None."""
    r = room_at(*p); k = cell(*p); i, j = k % NX, k//NX
    for n in range(1, 30):
        c = [centre(z*NX+x) for z in range(max(0, j-n), min(NZ, j+n+1)) for x in (range(max(0, i-n), min(NX, i+n+1)) if abs(z-j) == n else (i-n, i+n)) if 0 <= x < NX and FREE[z*NX+x]]
        c = [q for q in c if room_at(*q) == r]
        if c: return min(c, key=lambda q: math.dist(q, p))
def route(a, b):
    """Way from a to b (or to the nearest spot found that you can stand on), as a list of corners. A* search."""
    a = (a[0], a[1]); b = (b[0], b[1])
    if not FREE[cell(*b)]: b = near_free(b) or b
    if FREE[cell(*b)] and clear(a, b): return [b]
    s, goal = cell(*a), cell(*b); gx, gz = goal % NX, goal//NX; far = lambda k: math.hypot(k % NX-gx, k//NX-gz)
    frm, cost, heap, best, bd = {s: s}, {s: 0.}, [(far(s), s)], s, far(s); shut = set()
    while heap:
        k = heappop(heap)[1]
        if k in shut: continue
        shut.add(k); d = far(k)
        if d < bd: bd, best = d, k
        if k == goal or len(shut) > 24000: break
        for o, w in ((1, 1), (-1, 1), (NX, 1), (-NX, 1), (NX+1, 1.414), (NX-1, 1.414), (1-NX, 1.414), (-1-NX, 1.414)):
            n = k+o
            if 0 <= n < NX*NZ and FREE[n] and n not in shut and abs(n % NX-k % NX) < 2:
                c = cost[k]+w
                if c < cost.get(n, 1e9): cost[n] = c; frm[n] = k; heappush(heap, (c+far(n)*1.6, n))
    p = []; k = best
    while k != s: p.append(centre(k)); k = frm[k]
    p.reverse(); out, i = [], 0
    while i < len(p):
        j = len(p)-1
        while j > i and not clear(a, p[j]): j -= 1
        a = p[j]; out.append(a); i = j+1
    if out and best == goal: out[-1] = b
    return out
def wrap(a): return math.atan2(math.sin(a), math.cos(a))

# ---- the two long walks. p counts circuits (or lengths) from 0 to 7 ----
def tawaf_at(p):
    """Round the Ka'bah and the Hijr, keeping them on the left, from the Black Stone corner."""
    f = math.radians(50)-2*math.pi*p; return 11.5*math.cos(f), -3+13.5*math.sin(f)
def sai_at(p):
    """Safa (0, 2, 4, 6) to Marwa (1, 3, 5, 7)."""
    q = p % 2; return 42., 36.4-62.4*(q if q <= 1 else 2-q)
WALK = {'tawaf': (tawaf_at, 'mataf', 48, (5.2, 1.6, 6.1)), 'wada': (tawaf_at, 'mataf', 48, (5.2, 1.6, 6.1)), 'sai': (sai_at, 'masa', 40, (0, 4, 0))}      # path, room, points a lap, where to face at the end
# ---- pebbles: where the seven lie, and where each pillar (small, middle, big) is thrown at from ----
PICK, PIL = WORLD['pick'], WORLD['pil']
HOME = {'tawaf': 'mataf', 'wada': 'mataf', 'sai': 'masa', 'pick': 'muz', 'rami': 'jam', 'rami3': 'jam'}
MOST = {i['on']: i['max'] for i in WORLD['items'] if 'on' in i}
OUTSIDE = ('hotel', 'camp', 'arafah', 'muz', 'farm', 'mataf')

class HajjView(QOpenGLWindow):
    itemOpened = pyqtSignal(str)               # walked up to an item: show its card
    itemLeft = pyqtSignal()                    # walked away or changed place: go back to the map
    changed = pyqtSignal()                     # the step, the lap or what has been found has changed: redraw the 7", save progress
    chimed = pyqtSignal(str)                   # 'found', 'finished' or 'pebble': a small sound to play
    roomChanged = pyqtSignal(str)              # one of the ten names in ROOMS
    moved = pyqtSignal(float, float, float)    # x, z, turn: about 10 times a second while moving, for the map
    closed = pyqtSignal()                      # Close was tapped (the window hides itself first)
    broke = pyqtSignal(str)                    # the graphics could not draw it: give the screens back

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QSurfaceFormat(); f.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.at = 0          # steps finished, 0 to 13; also the number of the step to do next
        s.on = ''         # the long step under way: 'tawaf', 'sai', 'wada' (farewell tawaf), 'pick', 'rami' or 'rami3'
        s.lap = 0.        # circuits, lengths or pebbles done so far, 0 to 7 (0 to 21 for 'rami3')
        s.found = set(); s.ready = s.running = s.failed = False; s.zone = 'm'; s.far = 0; s.lab = {}; s.sent = (0, 0, 0, 0); s.drag = None; s.sun = [1., 0., 0.]; s.begin()
        s.pw, s.ph, s.asp, s.foc = 1920, 1200, 1.6, 1.54; s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.sent = (0, 0, 0, 0); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        """Every visit starts at the place of the next step: Makkah, for someone new."""
        s = self; s.path = []; s.turn = s.item = s.ring = s.jump = s.card = s.fly = None; s.fade = 0; s.toast = ('', 0); s.nudge = ('', 0); s.manual = False; s.bus = s.after = ''
        s._put(ITEMS[STEPS[s.at]]['room'] if s.at < LAST else 'mataf')
    def halt(self):
        """Stand still, here and now."""
        self.path = []; self.item = self.ring = self.turn = None
    @property
    def walking(self): return bool(self.path)
    def go_room(self, room, say=''):
        """A place was tapped on the map."""
        if ROOMS[room]['need'] > self.at: return self._first()
        self.jump = room; self.after = say; self.fade = 1.; self.path = []; self.bus = ''; self.turn = self.item = self.ring = self.fly = None
    def go_next(self):
        """The 'next step' box was tapped: go to where it happens, or start again once Hajj is complete."""
        if self.at == LAST: self.at = 0; self.on = ''; self.lap = 0.; self.changed.emit(); self.go_room('hotel')
        else: self.go_room(ITEMS[STEPS[self.at]]['room'])
    def restart(self):
        """Start again was tapped, and Yes: everything as it is for someone new, from wherever you are."""
        s = self; s._leave(); s.at, s.on, s.lap, s.found = 0, '', 0., set(); s.begin(); s.fade = .5; s.tell(s.words['hint'], 8); s.changed.emit()
    def skip(self):
        """Straight to the last circuit or length."""
        s = self
        if s.on not in WALK or s.lap >= 6: return
        path, room, _, face = WALK[s.on]; s.halt(); s.jump = None; s._put(room); s._leave(); s.x, s.z = path(6); s.lap = 6.; s._face(face); s.fade = .5; s.tell(s.words['last'], 6); s.changed.emit()
    def close_card(self):
        """Back was tapped on the card."""
        self.card = None; self._travel()
    @property
    def pillar(self): return 2 if self.on == 'rami' else min(2, int(self.lap//7))
    def progress(self): return {'found': sorted(self.found), 'step': self.at, 'walk': self.on, 'lap': round(self.lap, 3)}
    def restore(self, p):
        s = self; s.found = set(p.get('found', [])) & set(COUNTED); s.at = max(0, min(LAST, int(p.get('step', 0)))); s.on = ITEMS[STEPS[s.at]].get('on', '') if p.get('walk') and s.at < LAST else ''
        s.lap = max(0., min(MOST[s.on]-.01, float(p.get('lap', 0)))) if s.on else 0.
        if s.on not in WALK: s.lap = float(int(s.lap))
        s.begin(); s.changed.emit()
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready:
            self.makeCurrent()
            for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
            self.lab = {}; self.doneCurrent()
    def is_done(self, q): return q['id'] in self.found and not q['step'] >= self.at

    # ---- set-up ----
    # AN ERROR IN HERE WOULD TAKE THE WHOLE APP DOWN (salaah/__main__.py, fall_over), and this is
    # a screen that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False
        print(f'hajj explorer: {why!r}', file=sys.stderr)
        QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
    def initializeGL(self):
        try: self._build()
        except Exception as why: self._broke(why)
    def paintGL(self):
        if self.failed or not self.ready: return
        try: self._frame()
        except Exception as why: self._broke(why)
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c'], [b'm', b's', b'n']); s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's'])
        with open(os.path.join(DATA, 'world.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}
        s.tex = {k: s.upload(QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in WORLD['tex'].items()}
        w = QImage(2, 2, QImage.Format.Format_RGBA8888); w.fill(QColor('white')); s.tex[''] = s.upload(w, True); s.ready = True
    def prog(s, v, f, attrs, unis):
        g = s.g; p = g.CreateProgram()
        for kind, src in ((0x8B31, v), (0x8B30, f)):
            h = g.CreateShader(kind); b = create_string_buffer(src); arr = (c_void_p*1)(cast(b, c_void_p)); g.ShaderSource(h, 1, arr, None); g.CompileShader(h)
            ok = c_int(); g.GetShaderiv(h, 0x8B81, byref(ok))
            if not ok.value: log = create_string_buffer(2000); g.GetShaderInfoLog(h, 2000, None, log); raise RuntimeError(log.value.decode())
            g.AttachShader(p, h)
        for i, a in enumerate(attrs): g.BindAttribLocation(p, i, a)
        g.LinkProgram(p); ok = c_int(); g.GetProgramiv(p, 0x8B82, byref(ok))
        if not ok.value: raise RuntimeError('link failed')
        return p, {u.decode(): g.GetUniformLocation(p, u) for u in unis}
    def buf(s, raw):
        b = c_uint(); s.g.GenBuffers(1, byref(b)); s.g.BindBuffer(ARR, b); s.g.BufferData(ARR, len(raw), raw, 0x88E4); return b.value
    def upload(s, im, rep, mip=True):
        if im.isNull(): raise RuntimeError('picture missing from data folder')
        g = s.g; im = im.convertToFormat(QImage.Format.Format_RGBA8888).mirrored(); t = c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t)
        p = im.constBits()
        if hasattr(p, 'setsize'): p.setsize(im.sizeInBytes())     # PyQt6; PySide6 hands over the whole thing
        raw = bytes(p); g.TexImage2D(TEX2D, 0, 0x1908, im.width(), im.height(), 0, 0x1908, 0x1401, raw)
        if mip: g.GenerateMipmap(TEX2D)
        for a, b in ((0x2801, 0x2703 if mip else 0x2601), (0x2800, 0x2601), (0x2802, 0x2901 if rep else 0x812F), (0x2803, 0x2901 if rep else 0x812F)): g.TexParameteri(TEX2D, a, b)
        return t.value
    def text(self, t, px):
        if (t, px) not in self.lab:
            if len(self.lab) > 40:
                for v in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(v[0])))
                self.lab = {}
            f = QFont(self.font); f.setPixelSize(px); f.setWeight(QFont.Weight.DemiBold); im = QImage(4, 4, QImage.Format.Format_ARGB32); q = QPainter(im); q.setFont(f); mw = int(self.pw*.7)
            b = q.fontMetrics().boundingRect(QRect(0, 0, mw, 2000), WRAPPED, t); q.end(); w, h = b.width()+px*2, b.height()+px
            im = QImage(w, h, QImage.Format.Format_ARGB32); im.fill(0); q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#20463f')); r = min(h/2, px); q.drawRoundedRect(0, 0, w, h, r, r)
            q.setPen(QColor('#fdf8ec')); q.setFont(f); q.drawText(QRect(px//2, 0, w-px, h), WRAPPED, t); q.end(); self.lab[t, px] = (self.upload(im, False, False), w, h)
        return self.lab[t, px]
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    def _frame(self):
        s = self; r = s.devicePixelRatio(); s.pw, s.ph = int(s.width()*r), int(s.height()*r)
        now = time.perf_counter(); dt = min(.1, now-s.last); s.last = now
        if s.running: s.step(dt)
        s.draw()
    def _put(self, room):
        self.x, self.z, self.yaw = map(float, ROOMS[room]['go']); self.pit = 0.; self.room = getattr(self, 'room', ''); self.zone = zone_of(room); t = time_of(room, self.at); self.sun = [float(i == t) for i in range(3)]
    def step(self, dt):
        s = self; n = time.monotonic()
        if s.jump:
            s.fade -= dt*4
            if s.fade <= .5: s._put(s.jump); s.jump = None; s._leave(); s.after and s.tell(s.after, 6); s.after = ''
        elif s.fade > 0: s.fade = max(0, s.fade-dt*2)
        if s.path:
            s._move(dt)
            if not s.path: s._arrive()
            elif not s.manual and math.dist(s.path[0][:2], (s.x, s.z)) > .4:
                p = s.path[0]; lean = .7 if len(p) > 2 and s.on != 'sai' else 0; s.yaw += wrap(math.atan2(s.x-p[0], s.z-p[1])+lean-s.yaw)*min(1, dt*2.6); s.pit += ((.14 if lean else 0)-s.pit)*min(1, dt*2)
        elif s.turn:
            k = min(1, dt*4); a = wrap(s.turn[0]-s.yaw); b = s.turn[1]-s.pit; s.yaw += a*k; s.pit += b*k
            if abs(a)+abs(b) < .003: s.turn = None
        if s.fly:
            s.fly[3] += dt/s.fly[4]
            if s.fly[3] >= 1: s._landed()
        t = time_of(room_at(s.x, s.z) or s.room or 'hotel', s.at)          # the light changes slowly, over about seven seconds
        if s.sun[t] < 1: rest = 1-s.sun[t]; k = min(rest, dt/7); s.sun = [q+k if i == t else q*(rest-k)/rest for i, q in enumerate(s.sun)]
        q = room_at(s.x, s.z)
        if q and q != s.room: s.room = q; s.zone = zone_of(q); s.roomChanged.emit(q)
        if n-s.sent[3] > .1 and (abs(s.x-s.sent[0])+abs(s.z-s.sent[1])+abs(s.yaw-s.sent[2])) > .01: s.sent = (s.x, s.z, s.yaw, n); s.moved.emit(s.x, s.z, s.yaw)
    def _move(self, dt):
        s = self
        while dt > 0 and s.path:
            p = s.path[0]; d = math.dist(p[:2], (s.x, s.z)); v = PACE if len(p) < 3 else FAST if s.on == 'sai' and 5 < s.z < 18 else BRISK
            if d <= dt*v: s.x, s.z = p[:2]; dt -= d/v; s.path.pop(0); s.lap = p[2] if len(p) > 2 else s.lap
            else: s.x += (p[0]-s.x)/d*dt*v; s.z += (p[1]-s.z)/d*dt*v; dt = 0
    def _face(self, at):
        dx, dz = at[0]-self.x, at[2]-self.z; self.turn = (math.atan2(-dx, -dz), max(-1, min(1.2, math.atan2(at[1]-EYE, math.hypot(dx, dz)))))
    def _first(self):
        """Something was tried too early: say which step comes first, and make its number swell."""
        s = self
        if s.at >= LAST: return
        k = STEPS[s.at]; s.nudge = (k, time.monotonic()+4); s.tell(s.words['first'].format(step=s.words['steps'][s.at]))
        if ITEMS[k]['room'] == s.room and not s.on: s._face(ITEMS[k]['at'])
    def _travel(self):
        """After the last step in one place: on to the next."""
        to, self.bus = self.bus, ''
        if to: self.go_room(to, self.words['days'][self.at]+'. '+self.words['arrive'][to]); return True
    def _leave(self):
        if self.card: self.card = None; self.itemLeft.emit()
    def _done(self, k):
        """Step (or long step) k is finished."""
        s = self; s.at += 1; s.on = ''; s.lap = 0.; s.chimed.emit('finished' if s.at == LAST else 'found'); to = ITEMS[STEPS[s.at]]['room'] if s.at < LAST else s.room
        if zone_of(to) != s.zone: s.bus = to
        if k in s.words['done']: s.tell(s.words['done'][k], 7)
        s.changed.emit()
    def _arrive(self):
        s = self; i, s.item, s.ring = s.item, None, None
        if i: return s._open(i)
        if s.on in ('rami', 'rami3') and s.room == 'jam': s._face(PIL[s.pillar]['at'])
        n = round(s.lap)
        if s.on in WALK and n > 0 and abs(s.lap-n) < 1e-6 and room_at(s.x, s.z) == HOME[s.on]:
            k, s.lap = s.on, float(n); s._face(WALK[k][3])
            if n == 7: s._done(k)
            else: s.chimed.emit('found'); s.tell(s.words['sai_lap' if k == 'sai' else 'tawaf_lap'].format(n=n), 7); s.changed.emit()
    def _open(self, i):
        s = self; k = i['id']; new = k not in s.found; s._face(i['at']); s.found.add(k); s.card = k; s.itemOpened.emit(k)
        if i['step'] != s.at:
            if new: s.chimed.emit('found')
            return s.changed.emit()
        if 'on' in i:                                          # the long ones: the step is done when the last circuit, length or pebble is
            if s.on != i['on']: s.on, s.lap = i['on'], 0.
            s.chimed.emit('found'); s.tell(s.words['begin'][s.on], 7); return s.changed.emit()
        s._done(k)
    def toss(self):
        """One tap: one pebble, up from the ground or away to the pillar."""
        s = self; hand = (s.x, EYE-.35, s.z)
        if s.fly: return
        i = ITEMS['pebbles']; to = i['stand'] if s.on == 'pick' else PIL[s.pillar]['stand']; s._leave()
        if math.dist(to, (s.x, s.z)) > REACH:
            if s.on == 'pick': return s.walk_to(to, i)
            s.manual = False; s.turn = s.item = s.ring = None; s.path = route((s.x, s.z), to)
            return
        n = int(s.lap)
        if s.on == 'pick': s.fly = [(PICK[n][0], .1, PICK[n][1]), hand, .5, 0., .52]
        else: a = PIL[s.pillar]['at']; q = n % 7; s.fly = [(hand[0]+.25, hand[1]+.1, hand[2]-.3), (a[0]+(q*3 % 7-3)*.5, 2.6+q*5 % 7*.22, a[2]+.06), .9, 0., .62]      # from, to, height of the arc, how far (0 to 1), seconds
    def _landed(self):
        s = self; s.fly = None
        if s.on not in ('pick', 'rami', 'rami3'): return
        s.lap += 1; n = int(s.lap); k = s.on; q = (n-1) % 7+1
        if n == MOST[k]: return s._done(k)
        s.chimed.emit('pebble')
        if q == 7:                                             # after the small and the middle pillar: face the Qiblah and make dua
            s.manual = False; s.turn = (math.pi/2, .1); s.tell(s.words['small_done' if n == 7 else 'middle_done'], 9)
        else: s.tell(s.words['pick_one' if k == 'pick' else 'throw_one'].format(n=q), 2.5)
        s.changed.emit()
    def walk_to(self, p, item=None):
        s = self; r = room_at(*p)
        if (r and ROOMS[r]['need'] > s.at) or (item and item['step'] > s.at): return s._first()
        s.manual = False; s.turn = None; s.item = item; s.path = route((s.x, s.z), p); s.ring = None
        if not item or s.card != item['id']: s._leave()
        if not s.path: s._arrive()
        elif not item: s.ring = (s.path[-1][:2], time.monotonic())
    def walk_lap(self):
        """One tap walks to the end of this circuit or length, from wherever you stopped."""
        s = self; path, _, n, _ = WALK[s.on]; a = path(s.lap); s.manual = False; s.turn = s.item = s.ring = None; s._leave()
        s.path = route((s.x, s.z), a) if math.dist(a, (s.x, s.z)) > 1 else []; k = math.floor(s.lap*n+1e-6)+1; s.path += [(*path(j/n), j/n) for j in range(k, (math.floor(s.lap+1e-6)+1)*n+1)]

    # ---- touch (Qt turns single touches into mouse events) ----
    def mousePressEvent(self, e): self.drag = (e.position().x(), e.position().y(), self.yaw, self.pit); self.far = 0
    def mouseMoveEvent(self, e):
        s = self
        if not s.drag: return
        dx, dy = e.position().x()-s.drag[0], e.position().y()-s.drag[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far > TAP_SLOP: k = LOOK.way*3.4/s.width(); s.turn = None; s.manual = True; s.yaw = s.drag[2]+dx*k; s.pit = max(-1.1, min(1.3, s.drag[3]+dy*k))
    def mouseReleaseEvent(self, e):
        s = self
        if not s.drag: return
        s.drag = None
        if s.far <= TAP_SLOP and s.ready and not s.jump: s.tap(e.position().x()/s.width()*2-1, 1-e.position().y()/s.height()*2)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; px = max(18, s.ph//40)
        for x in (-1, 1):
            if abs(X-x) < .11 and abs(Y) < .16:
                s.manual = True; s.turn = ((s.turn[0] if s.turn else s.yaw)-x*math.pi/4, 0)
                if s.item: s.path, s.item, s.ring = [], None, None
                return
        t = s.lab.get((s.words['close'], px), (0, 160, 60))
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if s.fly: return
        if s.path: return s.halt()                             # a tap while walking means stop
        s.matrix(); best, bd = None, .075
        for q in WORLD['items']:
            if zone_of(q['room']) != s.zone or not shown(q, s.at, s.on): continue
            v = [q['mark'][0]-s.x, q['mark'][1]-EYE, q['mark'][2]-s.z]; dot = lambda a: sum(a[i]*v[i] for i in range(3)); d = dot(s.fwd)
            if d < .2 or not s.sees(q['mark']): continue
            r = math.hypot((dot(s.right)/d*s.foc/s.asp-X)*s.asp, dot(s.up)/d*s.foc-Y)/2
            if r < bd: best, bd = q, r
        if best: return s.walk_to(best['stand'], best)
        if s.on and s.room == HOME[s.on]: return s.walk_lap() if s.on in WALK else s.toss()
        if s.bus: s._leave(); s._travel(); return
        ray = [s.fwd[i]+s.right[i]*X*s.asp/s.foc+s.up[i]*Y/s.foc for i in range(3)]
        if s.room in OUTSIDE and ray[1] > .1: return            # tapped the sky
        t = -EYE/ray[1] if ray[1] < -.02 else 40; h = math.hypot(ray[0], ray[2]); L = h*t; x, z = s.x, s.z; n = 1
        while n*.15 < L:                                       # stop at the first wall on the way
            a, b = s.x+ray[0]/h*n*.15, s.z+ray[2]/h*n*.15
            if any(q[0] < a < q[2] and q[1] < b < q[3] for q in WALLS): break
            if zone_of(room_at(a, b) or 'hotel') == s.zone and room_at(a, b): x, z = a, b      # never outside the place, or into another
            n += 1
        s.walk_to((x, z))
    def sees(self, m):
        a, b = (self.x, self.z), (m[0], m[2]); n = int(math.dist(a, b)/.15)
        return not any(q[0] < a[0]+(b[0]-a[0])*i/n < q[2] and q[1] < a[1]+(b[1]-a[1])*i/n < q[3] for i in range(1, n-2) for q in WALLS)
    def matrix(s):
        asp = s.pw/s.ph; f = 1/math.tan(math.radians(33)); n, r = .1, 260; s.asp = asp; s.foc = f
        P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]
        cy, sy, cp, sp = math.cos(s.yaw), math.sin(s.yaw), math.cos(s.pit), math.sin(s.pit)
        s.right = (cy, 0, -sy); s.up = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); e = (s.x, EYE, s.z)
        V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        dot = lambda a: sum(a[i]*e[i] for i in range(3)); V += [-dot(s.right), -dot(s.up), dot(s.fwd), 1]
        s.skym = array('f', mul(P, V[:12]+[0, 0, 0, 1])); return array('f', mul(P, V))
    def draw(s):
        g = s.g; m = s.matrix(); mp = m.buffer_info()[0]; dfb = s.defaultFramebufferObject()
        g.BindFramebuffer(FB, dfb); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(.86, .92, .92, 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.Disable(0x0BE2)
        p, u = s.world; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, mp); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); g.BindBuffer(ARR, s.vb)
        for i in range(3): g.EnableVertexAttribArray(i)
        g.VertexAttribPointer(0, 3, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 12); g.VertexAttribPointer(2, 4, 0x1401, 1, 24, 20)
        now = None; tint = [sum(WORLD['tint'][i][j]*s.sun[i] for i in range(3)) for j in range(3)]
        for soft in (0, 1):
            if soft: s._sky(u, mp); now = None
            if soft: g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.Enable(0x8037); g.PolygonOffset(-1, -1)
            for q in WORLD['groups']:
                if q['blend'] != soft or q['z'] != s.zone or (q.get('when') and q['when'] != s.card): continue
                k = q['k']; g.Disable(0x0B44) if k == 'niche' else g.Enable(0x0B44)
                g.BindTexture(TEX2D, s.tex[q['tx']])
                if now != q['lit']: now = q['lit']; g.Uniform4f(u['n'], *(tint if now else (1, 1, 1)), 1)
                g.DrawArrays(4, q['first'], q['n'])
        g.Disable(0x8037); g.Disable(0x0B44); g.DisableVertexAttribArray(1); g.DisableVertexAttribArray(2)
        p, u = s.spr; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, mp); g.Uniform1i(u['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, z): g.Uniform3f(u['o'], *o); g.Uniform3f(u['r'], *(v*z for v in s.right)); g.Uniform3f(u['h'], *(v*z for v in s.up)); g.DrawArrays(5, 0, 4)
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        lamps = .08*s.sun[0]+.6*s.sun[1]+s.sun[2]
        for q in WORLD['glows']:
            if q['z'] == s.zone: g.Uniform4f(u['k'], *q['c'], q['a']*(lamps if q['lamp'] else 1)); bill(q['p'], q['s'])
        g.BlendFunc(0x0302, 0x0303); g.Uniform4f(u['k'], 1, 1, 1, 1); w = time.monotonic(); me = (s.x, EYE, s.z)
        for q in sorted((q for q in WORLD['items'] if zone_of(q['room']) == s.zone and shown(q, s.at, s.on)), key=lambda q: -math.dist(q['mark'], me)):
            o = q['mark']; d = math.dist(o, me); old = s.is_done(q); now = q['step'] == s.at; z = .3 if old else .54+.08*math.sin(w*3) if now else .38+.04*math.sin(w*2.4+o[2])
            if s.nudge[0] == q['id'] and w < s.nudge[1]: z *= 1.6
            g.BindTexture(TEX2D, s.tex['tick' if old else 'n%d' % (q['step']+1) if q['step'] >= 0 else 'star']); bill(o, z*max(.75, min(3.4, d/4.4)))
        g.BindTexture(TEX2D, s.tex['pebble'])
        for i in range(int(s.lap)+(1 if s.fly else 0), 7) if s.on == 'pick' and s.zone == 'z' else (): bill((PICK[i][0], .1, PICK[i][1]), .24)
        if s.fly: a, b, h, f, _ = s.fly; bill([a[i]+(b[i]-a[i])*f+(h*4*f*(1-f) if i == 1 else 0) for i in range(3)], .16)
        if s.ring:
            (rx, rz), t0 = s.ring; f = (w-t0)/.9 % 1; z = .5+.4*f; g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(u['k'], .88, .56, .16, 1-f*.7); g.Uniform3f(u['o'], rx, .04, rz); g.Uniform3f(u['r'], z, 0, 0); g.Uniform3f(u['h'], 0, 0, -z); g.DrawArrays(5, 0, 4)
        g.Disable(0x0B71); g.DepthMask(1); p, u = s.rect; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.Uniform4f(u['k'], 1, 1, 1, 1)
        px = max(18, s.ph//40)
        def put(t, x, y): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(u['q'], -1+36/s.pw*2 if x < 0 else 1-a-36/s.pw*2 if x > 0 else -a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        top = 1-36/s.ph*2; put(s.text(s.words['close'], px), 1, top)
        if s.room: put(s.text(s.words['rooms'][s.room], px), -1, top)
        g.Uniform4f(u['k'], 1, 1, 1, .8); put(s.text('\u2039', px*2), -1, .08); put(s.text('\u203a', px*2), 1, .08); g.Uniform4f(u['k'], 1, 1, 1, 1)
        if w < s.toast[1]: t = s.text(s.toast[0], int(px*1.15)); put(t, 0, -.93+2*t[2]/s.ph)
        if s.fade > 0: g.BindTexture(TEX2D, s.tex['']); g.Uniform4f(u['k'], .99, .97, .92, min(1, 2-2*s.fade if s.jump else 2*s.fade)); g.Uniform4f(u['q'], -1, -1, 2, 2); g.DrawArrays(5, 0, 4)
        g.DisableVertexAttribArray(0)
    def _sky(s, u, mp):
        """Behind everything already drawn. Two skies are drawn while one fades into the other."""
        g = s.g; first, n = WORLD['sky']; g.UniformMatrix4fv(u['m'], 1, 0, s.skym.buffer_info()[0]); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.CullFace(0x0404); left = 1.; over = []
        for i in (2, 1, 0):
            if left > .002 and (s.sun[i] > .002 or i == 0): over.append((i, min(1., s.sun[i]/left) if i else 1.)); left -= s.sun[i]
            if over and over[-1][1] > .998: break
        for i, a in reversed(over): g.BindTexture(TEX2D, s.tex['sky%d' % i]); g.Uniform4f(u['n'], 1, 1, 1, a); g.DrawArrays(4, first, n)
        g.CullFace(0x0405); g.UniformMatrix4fv(u['m'], 1, 0, mp)
