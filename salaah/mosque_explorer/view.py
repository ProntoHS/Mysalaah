"""The 3D mosque on the big screen: drawing, touch and walking.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt binding the app is using (salaah/qt.py):
loading a second one into the same program is not safe. No other packages are needed.
MosqueView is a window of its own. It knows nothing about the 7" screen or the rest of the app:
it only sends the signals listed in the class, and is told things through its methods.
"""
import json, math, os, struct, time
from array import array
from collections import deque
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
import sys
from importlib import import_module
from ..qt import API, Qt, QtCore, QtGui, Signal as pyqtSignal
from ..looking import LOOK
QRect = QtCore.QRect
QOpenGLWindow = import_module(API + '.QtOpenGL').QOpenGLWindow
QSurfaceFormat, QImage, QPainter, QColor, QFont, QPen = (QtGui.QSurfaceFormat, QtGui.QImage, QtGui.QPainter, QtGui.QColor, QtGui.QFont, QtGui.QPen)

HERE = os.path.dirname(os.path.abspath(__file__))
#: The building and its surfaces. In assets/, where an update carries pictures.
ASSETS = os.path.normpath(os.path.join(HERE, '..', '..', 'assets', 'mosque-explorer'))
DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
ROOMS = WORLD['rooms']; ITEMS = {i['id']: i for i in WORLD['items']}; COUNTED = [i['id'] for i in WORLD['items'] if not i.get('same')]
EYE = 1.4            # eye height in metres
SPEED = 2.5          # walking speed, metres a second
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
WORLD_F = b"""precision mediump float; varying mediump vec2 t; varying lowp vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o; uniform vec3 r; uniform vec3 h; varying mediump vec2 t;
void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""

def mul(a, b):  # column-major 4x4
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]

# ---- where you can walk ----
C, GX, GZ, NX, NZ, R = .2, -14, -14, 153, 210, .3
BLOCKS = WORLD['blocks']; WALLS = [b for b in BLOCKS if b[4]]
def room_at(x, z):
    for k, q in ROOMS.items():
        r = q['r']
        if r[0] <= x <= r[0]+r[2] and r[1] <= z <= r[1]+r[3]: return k
    return ''
def is_carpet(x, z):
    r = room_at(x, z); return r in ('hall', 'library') or (r == 'women' and z < 10.6)
def _grid():
    g = bytearray(NX*NZ)
    for q in ROOMS.values():
        r = q['r']
        for j in range(NZ):
            z = GZ+(j+.5)*C
            if r[1] <= z <= r[1]+r[3]:
                for i in range(NX):
                    if r[0] <= GX+(i+.5)*C <= r[0]+r[2]: g[j*NX+i] = 1
    for b in BLOCKS:
        for j in range(max(0, int((b[1]-R-GZ)/C-.5)), min(NZ, int((b[3]+R-GZ)/C+1))):
            for i in range(max(0, int((b[0]-R-GX)/C-.5)), min(NX, int((b[2]+R-GX)/C+1))):
                if b[0]-R < GX+(i+.5)*C < b[2]+R and b[1]-R < GZ+(j+.5)*C < b[3]+R: g[j*NX+i] = 0
    return g
FREE = _grid()
def cell(x, z): return min(NZ-1, max(0, int((z-GZ)/C)))*NX + min(NX-1, max(0, int((x-GX)/C)))
def centre(k): return GX+(k % NX+.5)*C, GZ+(k//NX+.5)*C
def clear(a, b):
    n = math.ceil(math.dist(a, b)/.1)
    return all(FREE[cell(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n)] for i in range(1, n))
def route(a, b):
    """Way from a to b (or to the nearest spot you can stand on), as a list of corners."""
    s = cell(*a); frm = {s: s}; q = deque([s]); best, bd = s, 1e9
    while q:
        k = q.popleft(); x, z = centre(k); d = (x-b[0])**2+(z-b[1])**2
        if d < bd: bd, best = d, k
        if d < C*C*.51: break
        for o in (1, -1, NX, -NX, NX+1, NX-1, 1-NX, -1-NX):
            n = k+o
            if 0 <= n < NX*NZ and FREE[n] and n not in frm and abs(n % NX-k % NX) < 2: frm[n] = k; q.append(n)
    p = []; k = best
    while k != s: p.append(centre(k)); k = frm[k]
    p.reverse(); out, i = [], 0
    while i < len(p):
        j = len(p)-1
        while j > i and not clear(a, p[j]): j -= 1
        a = p[j]; out.append(a); i = j+1
    return out
def wrap(a): return math.atan2(math.sin(a), math.cos(a))

class MosqueView(QOpenGLWindow):
    itemOpened = pyqtSignal(str)               # walked up to an item: show its card
    itemLeft = pyqtSignal()                    # walked away or changed room: go back to the map
    foundChanged = pyqtSignal(int, int)        # how many found, out of how many
    roomChanged = pyqtSignal(str)              # 'yard', 'entrance', 'wudu', 'women', 'hall' or 'library'
    moved = pyqtSignal(float, float, float)    # x, z, turn: about 10 times a second while moving, for the map
    shoesOff = pyqtSignal()                    # the shoes have just gone on the rack
    closed = pyqtSignal()                      # Close was tapped (the window hides itself first)
    broke = pyqtSignal(str)                    # the graphics could not draw it: give the screens back

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QSurfaceFormat(); f.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.times = [tuple(q[2:]) for q in WORLD['hands']]; s.found = set(); s.shoes = True; s.ready = s.running = s.failed = False
        s.x, _z, s.yaw = ROOMS['yard']['go'][0], 0, 0.; s.z = float(ROOMS['yard']['go'][1]); s.x = float(s.x); s.pit = 0.; s.room = ''
        s.path = []; s.turn = s.item = s.drag = s.card = None; s.manual = False; s.nudge = ('', 0); s.ring = None; s.fade = 0; s.jump = None; s.lab = {}; s.toast = ('', 0); s.sent = (0, 0, 0, 0); s.far = 0
        s.pw, s.ph, s.asp, s.foc = 1920, 1200, 1.6, 1.54; s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.sent = (0, 0, 0, 0); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        """Every visit starts at the gate, looking at the mosque."""
        s = self; g = ROOMS['yard']['go']; s.x, s.z, s.yaw = map(float, g); s.pit = 0.; s.path = []; s.turn = s.item = s.ring = s.jump = s.card = None; s.fade = 0; s.toast = ('', 0); s.nudge = ('', 0)
    def halt(self):
        """Stand still, here and now."""
        self.path = []; self.item = self.ring = self.turn = None
    @property
    def walking(self): return bool(self.path)
    def go_room(self, room):
        """A room was tapped on the map."""
        g = ROOMS[room]['go']
        if self.shoes and is_carpet(g[0], g[1]): return self._need_rack()
        self.jump = g; self.fade = 1.; self.path = []; self.turn = self.item = self.ring = None
    def close_card(self):
        """Back was tapped on the card."""
        self.card = None
    def progress(self): return {'found': sorted(self.found), 'shoes_on': self.shoes}
    def restore(self, p):
        self.found = set(p.get('found', [])) & set(COUNTED); self.shoes = p.get('shoes_on', True); self.foundChanged.emit(len(self.found), len(COUNTED))
    def set_times(self, times):
        """Today's times for the wall clocks: [(hour, minute)] for Fajr, Dhuhr, Asr, Maghrib, Isha, Jumu'ah."""
        self.times = [tuple(t) for t in times]
        if self.ready: self.makeCurrent(); self._sign('clocks'); self.doneCurrent()
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready:
            self.makeCurrent()
            for k in WORLD['labels']: self._sign(k)
            for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
            self.lab = {}; self.doneCurrent()

    # ---- set-up ----
    # AN ERROR IN HERE WOULD TAKE THE WHOLE APP DOWN (salaah/__main__.py, fall_over), and this is
    # the one screen that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False
        print(f'mosque explorer: {why!r}', file=sys.stderr)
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
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c'], [b'm', b's']); s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's'])
        with open(os.path.join(DATA, 'world.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}
        s.tex = {k: s.upload(QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in WORLD['tex'].items() if k not in WORLD['labels']}
        for k in WORLD['labels']: s._sign(k)
        w = QImage(2, 2, QImage.Format.Format_RGBA8888); w.fill(QColor('white')); s.tex[''] = s.upload(w, True); s.ready = True
    def _sign(self, k):
        """Paint the words (and clock hands) onto a board, in the current language."""
        im = QImage(os.path.join(DATA, k+'.png')).convertToFormat(QImage.Format.Format_ARGB32); w, h = WORLD['signsize'][k]; q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); q.scale(im.width()/w, im.height()/h)
        for t, x, y, mw, px, col, num in WORLD['labels'][k]:
            ar = isinstance(t, str); t = t[1:] if ar else self.words['boards'][k][t]; t = num+'. '+t if num else t
            f = QFont(ARABIC_FONT if ar else self.font); f.setWeight(QFont.Weight.DemiBold); f.setPixelSize(int(px)); q.setFont(f)
            while q.fontMetrics().horizontalAdvance(t) > mw and px > 12: px -= 1; f.setPixelSize(int(px)); q.setFont(f)
            q.setPen(QColor(col)); q.drawText(QRect(int(x-mw/2-20), int(y-px), int(mw+40), int(2*px)), Qt.AlignmentFlag.AlignCenter.value, t)
        if k == 'clocks':
            for (x, y, *_), (hh, mm) in zip(WORLD['hands'], self.times):
                for a, l, wd in (((hh % 12+mm/60)*math.pi/6, 34, 9), (mm*math.pi/30, 50, 6)): q.setPen(QPen(QColor('#20463f'), wd, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.drawLine(int(x), int(y), int(x+l*math.sin(a)), int(y-l*math.cos(a)))
        q.end()
        if k in self.tex: self.g.DeleteTextures(1, byref(c_uint(self.tex[k])))
        self.tex[k] = self.upload(im, False)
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
    def tell(self, key, secs=5): self.toast = (key, time.monotonic()+secs)

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    def _frame(self):
        s = self; r = s.devicePixelRatio(); s.pw, s.ph = int(s.width()*r), int(s.height()*r)
        now = time.perf_counter(); dt = min(.1, now-s.last); s.last = now
        if s.running: s.step(dt)
        s.draw()
    def step(self, dt):
        s = self; n = time.monotonic()
        if s.jump:
            s.fade -= dt*4
            if s.fade <= .5: s.x, s.z, s.yaw = map(float, s.jump); s.pit = 0.; s.jump = None; s._leave()
        elif s.fade > 0: s.fade = max(0, s.fade-dt*2)
        if s.path:
            st = SPEED*dt
            while st > 0 and s.path:
                p = s.path[0]; d = math.dist(p, (s.x, s.z))
                if d <= st: s.x, s.z = p; st -= d; s.path.pop(0)
                else: s.x += (p[0]-s.x)/d*st; s.z += (p[1]-s.z)/d*st; st = 0
            if not s.path: s._arrive()
            elif not s.manual and math.dist(s.path[0], (s.x, s.z)) > .4: s.yaw += wrap(math.atan2(s.x-s.path[0][0], s.z-s.path[0][1])-s.yaw)*min(1, dt*2.6); s.pit *= 1-min(1, dt*2)
        elif s.turn:
            k = min(1, dt*5); a = wrap(s.turn[0]-s.yaw); b = s.turn[1]-s.pit; s.yaw += a*k; s.pit += b*k
            if abs(a)+abs(b) < .003: s.turn = None
        q = room_at(s.x, s.z)
        if q and q != s.room: s.room = q; s.roomChanged.emit(q)
        if n-s.sent[3] > .1 and (abs(s.x-s.sent[0])+abs(s.z-s.sent[1])+abs(s.yaw-s.sent[2])) > .01: s.sent = (s.x, s.z, s.yaw, n); s.moved.emit(s.x, s.z, s.yaw)
    def _face(self, at):
        dx, dz = at[0]-self.x, at[2]-self.z; self.turn = (math.atan2(-dx, -dz), max(-1, min(1.25, math.atan2(at[1]-EYE, math.hypot(dx, dz)))))
    def _need_rack(self):
        s = self; s.nudge = ('shoes2' if s.room == 'women' else 'shoes', time.monotonic()+4); s.tell('shoes_yard' if s.room == 'yard' else 'shoes_here')
        if s.room in ('entrance', 'women'): s._face(ITEMS[s.nudge[0]]['at'])
    def _leave(self):
        if self.card: self.card = None; self.itemLeft.emit()
    def _arrive(self):
        s = self; i, s.item, s.ring = s.item, None, None
        if not i: return
        s._face(i['at']); k = i.get('same') or i['id']
        if k == 'shoes' and s.shoes: s.shoes = False; s.tell('shoes_done'); s.shoesOff.emit()
        new = k not in s.found; s.found.add(k); s.card = k; s.itemOpened.emit(k)
        if new:
            s.foundChanged.emit(len(s.found), len(COUNTED))
            if len(s.found) == len(COUNTED): s.tell('all_found', 7)
    def walk_to(self, p, item=None):
        s = self
        if s.shoes and is_carpet(*p): return s._need_rack()
        s.manual = False; s.turn = None; s.item = item; s.path = route((s.x, s.z), p); s.ring = None
        if not item or s.card != (item.get('same') or item['id']): s._leave()
        if not s.path: s._arrive()
        elif not item: s.ring = (s.path[-1], time.monotonic())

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
        for k, x in (('L', -1), ('R', 1)):
            if abs(X-x) < .11 and abs(Y) < .16: s.manual = True; s.turn = ((s.turn[0] if s.turn else s.yaw)-x*math.pi/4, 0); s.path, s.item, s.ring = ([], None, None) if s.item else (s.path, None, s.ring); return
        t = s.lab.get((s.words['close'], px), (0, 160, 60))
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if s.path: return s.halt()                             # a tap while walking means stop
        s.matrix(); best, bd = None, .075
        for q in WORLD['items']:
            v = [q['mark'][0]-s.x, q['mark'][1]-EYE, q['mark'][2]-s.z]; dot = lambda a: sum(a[i]*v[i] for i in range(3)); d = dot(s.fwd)
            if d < .2 or not s.sees(q['mark']): continue
            r = math.hypot((dot(s.right)/d*s.foc/s.asp-X)*s.asp, dot(s.up)/d*s.foc-Y)/2
            if r < bd: best, bd = q, r
        if best: return s.walk_to(best['stand'], best)
        ray = [s.fwd[i]+s.right[i]*X*s.asp/s.foc+s.up[i]*Y/s.foc for i in range(3)]
        if s.room == 'yard' and ray[1] > .1: return            # tapped the sky
        t = -EYE/ray[1] if ray[1] < -.02 else 20; h = math.hypot(ray[0], ray[2]); L = h*t; x, z = s.x, s.z; n = 1
        while n*.1 < L:                                        # stop at the first wall on the way
            a, b = s.x+ray[0]/h*n*.1, s.z+ray[2]/h*n*.1
            if any(q[0] < a < q[2] and q[1] < b < q[3] for q in WALLS): break
            x, z = a, b; n += 1
        s.walk_to((x, z))
    def sees(self, m):
        a, b = (self.x, self.z), (m[0], m[2]); n = int(math.dist(a, b)/.1)
        return not any(q[0] < a[0]+(b[0]-a[0])*i/n < q[2] and q[1] < a[1]+(b[1]-a[1])*i/n < q[3] for i in range(1, n-2) for q in WALLS)
    def matrix(s):
        asp = s.pw/s.ph; f = 1/math.tan(math.radians(33)); n, r = .08, 120; s.asp = asp; s.foc = f
        P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]
        cy, sy, cp, sp = math.cos(s.yaw), math.sin(s.yaw), math.cos(s.pit), math.sin(s.pit)
        s.right = (cy, 0, -sy); s.up = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); e = (s.x, EYE, s.z)
        V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        dot = lambda a: sum(a[i]*e[i] for i in range(3)); V += [-dot(s.right), -dot(s.up), dot(s.fwd), 1]
        return array('f', mul(P, V))
    def draw(s):
        g = s.g; m = s.matrix(); mp = m.buffer_info()[0]; dfb = s.defaultFramebufferObject()
        g.BindFramebuffer(FB, dfb); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(.86, .92, .92, 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.Disable(0x0BE2)
        p, u = s.world; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, mp); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); g.BindBuffer(ARR, s.vb)
        for i in range(3): g.EnableVertexAttribArray(i)
        g.VertexAttribPointer(0, 3, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 12); g.VertexAttribPointer(2, 4, 0x1401, 1, 24, 20)
        for soft in (0, 1):
            if soft: g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.Enable(0x8037); g.PolygonOffset(-1, -1)
            for q in WORLD['groups']:
                if q['blend'] != soft or (q.get('when') == 'mine' and s.shoes) or (q.get('when') == 'water' and s.card != 'taps'): continue
                k = q['k']; g.Disable(0x0B44) if k == 'niche' else (g.Enable(0x0B44), g.CullFace(0x0404 if k in ('dome', 'skydome') else 0x0405))
                g.BindTexture(TEX2D, s.tex[q['tx']]); g.DrawArrays(4, q['first'], q['n'])
        g.Disable(0x8037); g.Disable(0x0B44); g.DisableVertexAttribArray(1); g.DisableVertexAttribArray(2)
        p, u = s.spr; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, mp); g.Uniform1i(u['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, z): g.Uniform3f(u['o'], *o); g.Uniform3f(u['r'], *(v*z for v in s.right)); g.Uniform3f(u['h'], *(v*z for v in s.up)); g.DrawArrays(5, 0, 4)
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        for q in WORLD['glows']: g.Uniform4f(u['k'], 1, .93, .78, q['a']); bill(q['p'], q['s'])
        g.BlendFunc(0x0302, 0x0303); g.Uniform4f(u['k'], 1, 1, 1, 1); w = time.monotonic(); me = (s.x, EYE, s.z)
        for q in sorted(WORLD['items'], key=lambda q: -math.dist(q['mark'], me)):
            o = q['mark']; d = math.dist(o, me); old = (q.get('same') or q['id']) in s.found; z = .3 if old else .4+.05*math.sin(w*2.4+o[2])
            if s.nudge[0] == q['id'] and w < s.nudge[1]: z *= 1.7
            g.BindTexture(TEX2D, s.tex['tick' if old else 'star']); bill(o, z*max(.75, min(1.9, d/4.2)))
        if s.ring:
            (rx, rz), t0 = s.ring; f = (w-t0)/.9 % 1; z = .5+.4*f; g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(u['k'], 1, .93, .7, 1-f*.7); g.Uniform3f(u['o'], rx, .04, rz); g.Uniform3f(u['r'], z, 0, 0); g.Uniform3f(u['h'], 0, 0, -z); g.DrawArrays(5, 0, 4)
        g.Disable(0x0B71); g.DepthMask(1); p, u = s.rect; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.Uniform4f(u['k'], 1, 1, 1, 1)
        px = max(18, s.ph//40)
        def put(t, x, y): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(u['q'], -1+36/s.pw*2 if x < 0 else 1-a-36/s.pw*2 if x > 0 else -a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        top = 1-36/s.ph*2; put(s.text(s.words['close'], px), 1, top)
        if s.room: put(s.text(s.words['rooms'][s.room], px), -1, top)
        g.Uniform4f(u['k'], 1, 1, 1, .8); put(s.text('\u2039', px*2), -1, .08); put(s.text('\u203a', px*2), 1, .08); g.Uniform4f(u['k'], 1, 1, 1, 1)
        if w < s.toast[1]: t = s.text(s.words.get(s.toast[0], s.toast[0]), int(px*1.15)); put(t, 0, -.93+2*t[2]/s.ph)
        if s.fade > 0: g.BindTexture(TEX2D, s.tex['']); g.Uniform4f(u['k'], .99, .97, .92, min(1, 2-2*s.fade if s.jump else 2*s.fade)); g.Uniform4f(u['q'], -1, -1, 2, 2); g.DrawArrays(5, 0, 4)
        g.DisableVertexAttribArray(0)
