"""Build upon Five on the big screen: the 3D world, touch, walking, the basket and the pillars.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt binding the app is using (salaah/qt.py):
loading a second one into the same program is not safe. No other packages are needed.
PillarsView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the
signals listed in the class, and is told things through its methods. The rules of the game are in game.py.
"""
import json, math, os, random, struct, time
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
from .game import Game, PILLARS, PILLAR_OF, EACH, HOLDS

#: The places and their surfaces. In assets/, where an update carries pictures.
ASSETS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets', 'build-upon-five'))
DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
ROOMS = WORLD['rooms']; SPOTS = WORLD['spots']                    # a spot: [place, x, y, z]
EYE = 1.5            # eye height in metres
PACE = 3.6           # walking, metres a second
TAP_SLOP = 16        # a touch that moves less than this many pixels is a tap, not a drag
FONT = 'Sans Serif'  # set this to the app's own font before opening the window
ARABIC_FONT = 'Noto Naskh Arabic'
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
COLOUR = dict(shahadah='#266864', salah='#46648c', zakah='#5c7442', sawm='#7d4a70', hajj='#a4563e')
# from each place, the places that could be in view. The rest are not drawn
SEEN = dict(yard=('yard', 'home', 'market', 'mosque', 'garden', 'camp', 'out'), home=('home', 'yard', 'market', 'out'), market=('market', 'yard', 'home', 'out'), mosque=('mosque', 'yard', 'garden', 'camp', 'out'),
            garden=('garden', 'camp', 'yard', 'mosque', 'out'), camp=('camp', 'garden', 'yard', 'mosque', 'out'))
OUTSIDE = ('yard', 'market', 'garden', 'camp')

I, U, F, P = c_int, c_uint, c_float, c_void_p
SIG = dict(ClearColor=(None, F, F, F, F), Clear=(None, U), Enable=(None, U), Disable=(None, U), CullFace=(None, U), DepthMask=(None, c_ubyte),
 BlendFunc=(None, U, U), DepthFunc=(None, U), PolygonOffset=(None, F, F), Viewport=(None, I, I, I, I), GetError=(U,), GetString=(c_char_p, U),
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
C, GX, GZ, NX, NZ, R = .4, -32.4, -30.4, 162, 155, .35
BLOCKS = WORLD['blocks']; WALLS = [b for b in BLOCKS if b[4]]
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

# ---- the five pillars, in a horseshoe that opens to the south ----
BASE, DRUM = .5, 1.6                    # height of the foot, and of each of the three drums
TOP = BASE+DRUM*EACH+.84                # where the dome rests
PIL = {}
for _p, (_x, _z) in zip(PILLARS, WORLD['pillars']):
    _d = math.hypot(-_x, 6-_z); PIL[_p] = dict(x=_x, z=_z, dx=-_x/_d, dz=(6-_z)/_d, turn=math.atan2(-_x, 6-_z), stand=(_x-_x/_d*3.4, _z+(6-_z)/_d*3.4))
def shelf(p, level): q = PIL[p]; return q['x']+q['dx']*.95, BASE+DRUM*level+.315, q['z']+q['dz']*.95
CHEST = WORLD['chest']; CHEST_STAND = (CHEST[0]-2.2, CHEST[1]-1.4)
def blocked(a, b, skip=0): n = int(math.dist(a, b)/.15); return any(q[0] < a[0]+(b[0]-a[0])*i/n < q[2] and q[1] < a[1]+(b[1]-a[1])*i/n < q[3] for i in range(1, n-skip) for q in WALLS)
def _stand(s):
    """Where to stand to pick something up from spot s: about 1.3 m away, nearest to the way in, with nothing between."""
    room, x, _, z = s; go = ROOMS[room]['go']; best = None
    i, j, n = int((x-GX)/C), int((z-GZ)/C), 7
    for k in (b*NX+a for b in range(max(0, j-n), min(NZ, j+n+1)) for a in range(max(0, i-n), min(NX, i+n+1))):
        if not FREE[k]: continue
        q = centre(k); d = math.dist(q, (x, z))
        if 1.1 <= d <= 2.3 and room_at(*q) == room and not blocked(q, (x, z), 3):
            c = abs(d-1.4)*2+math.dist(q, go[:2])*.12
            if best is None or c < best[0]: best = c, q
    return best[1]
STANDS = [_stand(s) for s in SPOTS]
def ease(t): t = max(0., min(1., t)); return t*t*(3-2*t)
def turned(x, y, z, a, sx, sy=None, sz=None):
    """A model matrix: scale, turn by a about the upright, then move."""
    c, n = math.cos(a), math.sin(a); sy = sx if sy is None else sy; sz = sx if sz is None else sz; return [c*sx, 0, -n*sx, 0, 0, sy, 0, 0, n*sz, 0, c*sz, 0, x, y, z, 1]

class PillarsView(QOpenGLWindow):
    changed = pyqtSignal()                     # something in the game has changed: redraw the 7", save progress
    cardOpened = pyqtSignal(str, str)          # show a card: ('item', id), ('fact', id), ('pillar', id), ('chest', '') or ('end', '')
    cardClosed = pyqtSignal()                  # go back to the map
    chimed = pyqtSignal(str)                   # a one-off sound: 'pick', 'place', 'nope', 'found' or 'dome'
    domeLanded = pyqtSignal()                  # the building is finished: time for the azaan
    roomChanged = pyqtSignal(str)
    moved = pyqtSignal(float, float, float)    # x, z, turn: about 10 times a second while moving, for the map
    closed = pyqtSignal()                      # Close was tapped (the window hides itself first)
    broke = pyqtSignal(str)                    # the graphics could not draw it: give the screens back

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QSurfaceFormat(); f.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game([q[0] for q in SPOTS]); s.playing = False
        s.ready = s.running = s.failed = False; s.lab = {}; s.far = 0; s.sent = (0, 0, 0, 0); s.sun = [1., 0., 0.]; s.clock = 0.; s.seen_key = None; s.begin()
        s.pw, s.ph, s.asp, s.foc = 1920, 1200, 1.6, 1.54; s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.sent = (0, 0, 0, 0); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        """Stand in the courtyard, facing the pillars, with nothing going on."""
        s = self; s.path = []; s.turn = s.goal = s.ring = s.jump = s.card = s.chosen = s.press = s.carry = s.fly = None; s.fade = 0.; s.toast = ('', 0); s.manual = False; s.later = []; s.bursts = []
        s.final = None; s.built = s.game.done; s.dome = TOP; s.eye = EYE; s.lift = {}
        s.room = 'yard'; s._put('yard'); s.sun = [0., 1., 0.] if s.built else [1., 0., 0.]
    def play(self, mode, rnd=random):
        """'easy' or 'hard': a new game. 'on': carry on with the one that was saved."""
        if mode != 'on': self.game.new(mode, rnd)
        self.playing = True; self.begin(); self.tell(self.words['go_'+self.game.mode], 9); self.changed.emit()
    def menu(self): self.playing = False; self.begin(); self.changed.emit()
    def halt(self):
        """Stand still, here and now."""
        self.path = []; self.goal = self.ring = self.turn = None
    @property
    def walking(self): return bool(self.path)
    def go_room(self, room):
        """A place was tapped on the map."""
        if self.final is None and not self.fly: self.jump = room; self.fade = 1.; self.path = []; self.turn = self.goal = self.ring = None
    def close_card(self):
        """Back was tapped on the card."""
        self.card = None; self.chosen = None
    def hint(self, i): self.game.hint(i); self.changed.emit()
    def another(self): self.game.another(); self.changed.emit()
    def progress(self): return self.game.dump()
    def restore(self, d): ok = self.game.load(d or {}); self.begin(); self.changed.emit(); return ok
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready:
            self.makeCurrent()
            for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
            self.lab = {}; self.doneCurrent()
    def name(self, i): return self.words['items'][i]['title'] if i in self.words['items'] else self.words['pillars'][i]['name']

    # ---- set-up ----
    # AN ERROR IN HERE WOULD TAKE THE WHOLE APP DOWN (salaah/__main__.py, fall_over), and this is
    # a screen that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False
        print(f'build upon five: {why!r}', file=sys.stderr)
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
        w = QImage(2, 2, QImage.Format.Format_RGBA8888); w.fill(QColor('white')); s.tex[''] = s.upload(w, True); s.tray = None; s.ready = True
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
    def text(self, t, px, col='#20463f'):
        if (t, px, col) not in self.lab:
            if len(self.lab) > 40:
                for v in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(v[0])))
                self.lab = {}
            f = QFont(self.font); f.setPixelSize(px); f.setWeight(QFont.Weight.DemiBold); im = QImage(4, 4, QImage.Format.Format_ARGB32); q = QPainter(im); q.setFont(f); mw = int(self.pw*.62)
            b = q.fontMetrics().boundingRect(QRect(0, 0, mw, 2000), WRAPPED, t); q.end(); w, h = b.width()+px*2, b.height()+px
            im = QImage(w, h, QImage.Format.Format_ARGB32); im.fill(0); q = QPainter(im); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(col)); r = min(h/2, px); q.drawRoundedRect(0, 0, w, h, r, r)
            q.setPen(QColor('#fdf8ec')); q.setFont(f); q.drawText(QRect(px//2, 0, w-px, h), WRAPPED, t); q.end(); self.lab[t, px, col] = (self.upload(im, False, False), w, h)
        return self.lab[t, px, col]
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)
    def _tray(s):
        """The basket along the bottom of the screen, painted once for this size of window."""
        k = s.slot; w, h = int(k*5.75), int(k*1.2); im = QImage(w, h, QImage.Format.Format_ARGB32); im.fill(0); q = QPainter(im); q.setRenderHint(QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor('#6b4424')); q.drawRoundedRect(0, 0, w, h, k*.24, k*.24); m = k*.05; n = int(w/(k*.17)); a, b = (w-2*m)/n, (h-2*m)/5
        for j in range(5):
            for i in range(n): q.setBrush(QColor('#c08a4e' if (i+j) % 2 else '#a8743c')); q.drawRoundedRect(int(m+i*a)+1, int(m+j*b)+1, int(a)-1, int(b)-1, 5, 5)
        q.setBrush(QColor(60, 34, 14, 105)); q.drawRoundedRect(int(m*2.2), int(m*2.2), int(w-m*4.4), int(h-m*4.4), k*.17, k*.17)
        for i in range(HOLDS): q.setBrush(QColor(253, 248, 236, 62)); c = w/2+(i-2)*k*1.09; q.drawEllipse(int(c-k*.45), int(h/2-k*.45), int(k*.9), int(k*.9))
        q.end(); s.tray = (s.upload(im, False, False), w, h)
        o = QImage(int(k*1.06), int(k*1.06), QImage.Format.Format_ARGB32); o.fill(0); q = QPainter(o); q.setRenderHint(QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#f0a820')); q.drawEllipse(1, 1, o.width()-2, o.width()-2); q.setBrush(QColor('#fdf8ec')); e = int(k*.07); q.drawEllipse(e, e, o.width()-2*e, o.width()-2*e); q.end(); s.mark = (s.upload(o, False, False), o.width(), o.height())

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    def _frame(self):
        s = self; r = s.devicePixelRatio(); size = int(s.width()*r), int(s.height()*r)
        if size != (s.pw, s.ph) or not s.tray: s.pw, s.ph = size; s.slot = s.ph*.125; s._tray()
        now = time.perf_counter(); dt = min(.1, now-s.last); s.last = now
        if s.running: s.step(dt)
        s.draw()
    def _put(self, room): self.x, self.z, self.yaw = map(float, ROOMS[room]['go']); self.pit = .06 if room == 'yard' else 0.
    def step(self, dt):
        s = self; n = time.monotonic(); s.clock += dt
        if s.final is not None: s._finale(dt)
        elif s.jump:
            s.fade -= dt*4
            if s.fade <= .5: s._put(s.jump); s.jump = None; s._leave()
        elif s.fade > 0: s.fade = max(0, s.fade-dt*2)
        if not s.playing and s.final is None: s.yaw = .3*math.sin(s.clock*.22)
        if s.path:
            s._move(dt)
            if not s.path: s._arrive()
            elif not s.manual and math.dist(s.path[0], (s.x, s.z)) > .4: p = s.path[0]; s.yaw += wrap(math.atan2(s.x-p[0], s.z-p[1])-s.yaw)*min(1, dt*3); s.pit += -s.pit*min(1, dt*2)
        elif s.turn:
            k = min(1, dt*5); a = wrap(s.turn[0]-s.yaw); b = s.turn[1]-s.pit; s.yaw += a*k; s.pit += b*k
            if abs(a)+abs(b) < .003: s.turn = None
        for k in list(s.lift): s.lift[k] = min(1., s.lift[k]+dt/.9)
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 1.5]
        if s.fly:
            s.fly['t'] += dt/s.fly['secs']
            if s.fly['t'] >= 1: f, s.fly = s.fly, None; f['then']()
        for q in [q for q in s.later if q[0] <= s.clock]: s.later.remove(q); q[1]()
        t = 1 if s.built else 0
        if s.sun[t] < 1: rest = 1-s.sun[t]; k = min(rest, dt/5); s.sun = [q+k if i == t else q*(rest-k)/rest for i, q in enumerate(s.sun)]
        if s.final is None:
            q = room_at(s.x, s.z)
            if q and q != s.room: s.room = q; s.roomChanged.emit(q)
            if n-s.sent[3] > .1 and (abs(s.x-s.sent[0])+abs(s.z-s.sent[1])+abs(s.yaw-s.sent[2])) > .01: s.sent = (s.x, s.z, s.yaw, n); s.moved.emit(s.x, s.z, s.yaw)
    def _move(self, dt):
        s = self
        while dt > 0 and s.path:
            p = s.path[0]; d = math.dist(p, (s.x, s.z))
            if d <= dt*PACE: s.x, s.z = p; dt -= d/PACE; s.path.pop(0)
            else: s.x += (p[0]-s.x)/d*dt*PACE; s.z += (p[1]-s.z)/d*dt*PACE; dt = 0
    def _face(self, at):
        dx, dz = at[0]-self.x, at[2]-self.z; self.turn = (math.atan2(-dx, -dz), max(-1, min(1.2, math.atan2(at[1]-EYE, math.hypot(dx, dz)))))
    def _after(self, secs, do): self.later.append((self.clock+secs, do))
    def _show(self, kind, i=''): self.card = (kind, i); self.cardOpened.emit(kind, i)
    def _leave(self):
        """Put the card away and let go of anything chosen."""
        self.chosen = None
        if self.card: self.card = None; self.cardClosed.emit()
    def _arrive(self):
        s = self; g, s.goal, s.ring = s.goal, None, None
        if not g: return
        if g[0] == 'item': s._pick(g[1])
        elif g[0] == 'pillar': s._at_pillar(g[1])
        else: s._at_chest()
    def _go(self, to, goal):
        """Walk to a place to do something there; or do it at once if it is close enough already."""
        s = self; s.manual = False; s.turn = None; s.goal = goal; s.path = route((s.x, s.z), to); s.ring = None
        if not s.path: s._arrive()

    # ---- the game ----
    def _pick(self, i):
        s = self
        if i not in s.game.where: return
        k = s.game.where[i]; _, x, y, z = SPOTS[k]; s._face((x, y+.2, z)); r = s.game.pick(i)
        if r == 'full': s.chimed.emit('nope'); return s.tell(s.words['full'], 6)
        if r == 'no':
            s.chimed.emit('nope'); a = s.game.asking
            return s.tell(s.words['not_this'].format(pillar=s.name(PILLAR_OF[a])) if a else s.words['bring'], 6)
        n = s.game.basket.index(i); s.chimed.emit('pick'); s.fly = dict(id=i, a=lambda: ((x, y+.05, z), 1.35, 0), b=lambda: s._slot(n), t=0., secs=.55, arc=.35, then=lambda: s._picked(i)); s.changed.emit()
    def _picked(self, i):
        s = self; g = s.game; full = len(g.held) == HOLDS
        s.tell(s.words['bring'] if g.mode == 'easy' and not g.left_to_find else s.words['full'] if full else s.words['got'].format(item=s.name(i)), 7 if full else 3.5)
        if s.card: s._leave()
    def choose(self, i):
        """Something in the basket was tapped: hold it ready, and show its hint."""
        s = self
        if s.chosen == i: return s._leave()
        s.chosen = i; s._show('item', i)
        if s.room == 'yard': s.tell(s.words['choose'], 4)
    def _to_pillar(self, p):
        s = self; q = PIL[p]
        if s.room == 'yard' and math.dist((s.x, s.z), (q['x'], q['z'])) < 9: s.halt(); return s._at_pillar(p)
        s._go(q['stand'], ('pillar', p))
    def _at_pillar(self, p):
        s = self; q = PIL[p]; g = s.game; i = s.chosen; n = len(g.placed[p]); s._face((q['x'], min(3.4, 1.4+n*.8), q['z']))
        if not i:
            s._show('pillar', p); s.chosen = None
            if s.playing and not g.done: s.tell(s.words['choose_first' if g.held else 'empty'], 4)
            return
        if n == EACH and not g.fits(i, p): s.chimed.emit('nope'); return s.tell(s.words['pillar_full'].format(pillar=s.name(p)), 4)
        slot = g.basket.index(i); rnd = g.round; own = g.place(i, p)
        if not own:                                                       # there, and back again
            y = min(n, EACH-1)
            def back(): s.chimed.emit('nope'); s.tell(s.words['wrong'], 6); s.fly = dict(id=i, a=lambda: (shelf(p, y), .95, q['turn']), b=lambda: s._slot(slot), t=0., secs=.6, arc=.5, then=lambda: None); s._show('item', i); s.chosen = i; s.changed.emit()
            s.fly = dict(id=i, a=lambda: s._slot(slot), b=lambda: (shelf(p, y), .95, q['turn']), t=0., secs=.55, arc=.5, then=back); return
        o = PIL[own]; level = len(g.placed[own])-1; s.chosen = None; s.lift[own, level] = 0.
        if own != p: s._face((o['x'], 1.4+level*.8, o['z']))
        def landed():
            s.chimed.emit('place'); s.bursts.append([shelf(own, level), 0.]); s._show('fact', i)
            s.tell(s.words['also'].format(a=s.name(p), b=s.name(own)) if own != p else s.words['right'].format(pillar=s.name(own)), 5)
            if level == EACH-1: s.lift[own, 'crown'] = 0.; s._after(1.3, lambda: (s.chimed.emit('found'), s.tell(s.words['pillar_done'].format(pillar=s.name(own)), 5), s.bursts.append([(o['x'], BASE+DRUM*EACH+.6, o['z']), 0.])))
            if g.done: s._after(3.4, s._begin_finale)
            elif g.round != rnd: s._after(3, lambda: s.tell(s.words['next_round'], 6))
        s.fly = dict(id=i, a=lambda: s._slot(slot), b=lambda: (shelf(own, level), .95, o['turn']), t=0., secs=.95, arc=.8, then=landed); s.changed.emit()
    def _at_chest(self):
        s = self; i = s.chosen; s._face((CHEST[0], .8, CHEST[1]))
        if not i: return s._show('chest')
        slot = s.game.basket.index(i); ok = s.game.bin(i); end = (CHEST[0], .7, CHEST[1])
        def landed():
            if ok: s.chimed.emit('place'); s.bursts.append([(CHEST[0], 1.3, CHEST[1]), 0.]); s.tell(s.words['none'], 5); s._show('fact', i)
            else: s.chimed.emit('nope'); s.tell(s.words['not_none'], 6); s.fly = dict(id=i, a=lambda: (end, .8, 0), b=lambda: s._slot(slot), t=0., secs=.6, arc=.6, then=lambda: None); s._show('item', i); s.chosen = i
            s.changed.emit()
        s.chosen = None; s.fly = dict(id=i, a=lambda: s._slot(slot), b=lambda: (end, .8, 0), t=0., secs=.7, arc=.8, then=landed)

    # ---- the building is finished: the dome comes down ----
    def _begin_finale(self):
        s = self; s.halt(); s._leave(); s.final = 0.; s.toast = ('', 0); s.dome = 34.
    def _finale(self, dt):
        s = self; was = s.final; s.final += dt; t = s.final
        if t < .6: s.fade = max(.5, 1-t); s.jump = 'yard'; return
        if was < .6: s.jump = None; s.built = True
        s.fade = max(0, .5-(t-.6)); u = ease((t-.6)/9); s.x, s.z, s.eye = 0., 41-6*u, 11.5-2.5*u; s.yaw = 0.; s.pit = .02+.02*u
        k = min(1, max(0, (t-1.2)/5)); s.dome = TOP+(34-TOP)*(1-k)**2*(1+k*.4)
        if k >= 1 and (was-1.2)/5 < 1: s.chimed.emit('dome'); s.tell(s.words['end'], 12); s.bursts += [[(q['x'], TOP+.4, q['z']), 0.] for q in PIL.values()]+[[(0, TOP+10, 0), 0.]]; s._show('end'); s.changed.emit(); s._after(3.2, s.domeLanded.emit)
    def _end_finale(self): self.final = None; self.eye = EYE; self.dome = TOP; self.fade = .5; self._put('yard'); self.room = 'yard'; self.tell(self.words['tap_on'], 4)

    # ---- touch (Qt turns single touches into mouse events) ----
    def _ndc(self, e): return e.position().x()/self.width()*2-1, 1-e.position().y()/self.height()*2
    def _in_slot(self, X, Y):
        """Which place in the basket is under the finger, if any."""
        s = self; k = s.slot; x, y = X*s.pw/2, (Y+1)*s.ph/2-14-k*.6
        for i in range(HOLDS):
            if abs(x-(i-2)*k*1.09) < k*.54 and abs(y) < k*.6: return i
    def _in_tray(self, X, Y): return abs(X*self.pw/2) < self.slot*2.9 and (Y+1)*self.ph/2 < 14+self.slot*1.2
    def mousePressEvent(self, e):
        s = self; X, Y = s._ndc(e); s.press = (e.position().x(), e.position().y(), s.yaw, s.pit); s.far = 0; s.finger = X, Y; k = s._in_slot(X, Y) if s.playing and s.ready and s.final is None else None
        s.held_slot = k if k is not None and s.game.basket[k] and not s.fly else None; s.on_tray = s.playing and s.ready and s.final is None and s._in_tray(X, Y)
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        dx, dy = e.position().x()-s.press[0], e.position().y()-s.press[1]; s.far = max(s.far, math.hypot(dx, dy)); s.finger = s._ndc(e)
        if s.far <= TAP_SLOP: return
        if s.held_slot is not None:
            if not s.carry: s.carry = s.game.basket[s.held_slot]; s.halt()
        elif not s.on_tray and s.final is None and s.playing: k = LOOK.way*3.4/s.width(); s.turn = None; s.manual = True; s.yaw = s.press[2]+dx*k; s.pit = max(-1.1, min(1.3, s.press[3]+dy*k))
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        s.press = None; X, Y = s._ndc(e); i, s.carry = s.carry, None
        if i: return s._drop(i, X, Y)
        if s.far <= TAP_SLOP and s.ready and not s.jump: s.tap(X, Y)
    def _drop(self, i, X, Y):
        """Something was dragged out of the basket and let go."""
        s = self; s.matrix(); s.chosen = i; p = None if s._in_tray(X, Y) else s._what(X, Y)
        if p and p[0] == 'pillar': s._to_pillar(p[1])
        elif p and p[0] == 'chest': s._to_chest()
        else: s._show('item', i)
    def _to_chest(self): s = self; s._at_chest() if s.room == 'yard' and math.dist((s.x, s.z), CHEST) < 6 else s._go(CHEST_STAND, ('chest',))
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def ray(s, X, Y): return [s.fwd[i]+s.right[i]*X*s.asp/s.foc+s.up[i]*Y/s.foc for i in range(3)]
    def _what(self, X, Y):
        """The pillar or chest under this point of the screen, if it can be seen from here."""
        s = self; r = s.ray(X, Y); h = r[0]**2+r[2]**2; best = None
        if h < 1e-6: return
        for p, q, wide, high in [(('pillar', k), (v['x'], v['z']), 1.35, 3.2+DRUM*len(s.game.placed[k])*.75) for k, v in PIL.items()]+[(('chest',), CHEST, 1., 1.7)]:
            dx, dz = q[0]-s.x, q[1]-s.z; t = (dx*r[0]+dz*r[2])/h
            if t <= 0 or math.hypot(dx-r[0]*t, dz-r[2]*t) > wide or not -.4 < s.eye+r[1]*t < high: continue
            if (best is None or t < best[0]) and not blocked((s.x, s.z), q): best = t, p
        return best and best[1]
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60))
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if s.final is not None: return s._end_finale() if s.final > 8 else None
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.fly or s.game.done and s.later: return
        k = s._in_slot(X, Y)
        if s._in_tray(X, Y):
            if k is not None and s.game.basket[k]: s.choose(s.game.basket[k])
            return
        for x in (-1, 1):
            if abs(X-x) < .13 and abs(Y+.76) < .17:
                s.manual = True; s.turn = ((s.turn[0] if s.turn else s.yaw)-x*math.pi/4, 0)
                if s.goal: s.path, s.goal, s.ring = [], None, None
                return
        if s.path: return s.halt()                             # a tap while walking means stop
        s.matrix(); best, bd = None, .08
        for i, n in s.game.where.items():
            q = SPOTS[n]; m = (q[1], q[2]+.28, q[3])
            if q[0] not in SEEN[s.room]: continue
            v = [m[0]-s.x, m[1]-s.eye, m[2]-s.z]; dot = lambda a: sum(a[j]*v[j] for j in range(3)); d = dot(s.fwd)
            if d < .2: continue
            r = math.hypot((dot(s.right)/d*s.foc/s.asp-X)*s.asp, dot(s.up)/d*s.foc-Y)/2-.12/d
            if r < bd and not blocked((s.x, s.z), (m[0], m[2]), 3): best, bd = i, r
        if best:
            q = SPOTS[s.game.where[best]]; s._leave()
            if math.dist((s.x, s.z), (q[1], q[3])) < 2.4: s.halt(); return s._pick(best)
            return s._go(STANDS[s.game.where[best]], ('item', best))
        p = s._what(X, Y)
        if p: return s._to_pillar(p[1]) if p[0] == 'pillar' else s._to_chest()
        r = s.ray(X, Y)
        if s.room in OUTSIDE and r[1] > .1: return            # tapped the sky
        t = -EYE/r[1] if r[1] < -.02 else 40; h = math.hypot(r[0], r[2]); L = h*t; x, z = s.x, s.z; n = 1
        while n*.15 < L:                                       # stop at the first wall on the way
            a, b = s.x+r[0]/h*n*.15, s.z+r[2]/h*n*.15
            if any(q[0] < a < q[2] and q[1] < b < q[3] for q in WALLS): break
            if room_at(a, b): x, z = a, b
            n += 1
        s.manual = False; s.turn = s.goal = None; s.path = route((s.x, s.z), (x, z)); s.ring = (s.path[-1], time.monotonic()) if s.path else None
        if s.card and s.card[0] != 'item': s._leave()

    # ---- drawing ----
    def matrix(s):
        asp = s.pw/s.ph; f = 1/math.tan(math.radians(33)); n, r = .1, 260; s.asp = asp; s.foc = f
        P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]
        cy, sy, cp, sp = math.cos(s.yaw), math.sin(s.yaw), math.cos(s.pit), math.sin(s.pit)
        s.right = (cy, 0, -sy); s.up = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); e = (s.x, s.eye, s.z)
        V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        dot = lambda a: sum(a[i]*e[i] for i in range(3)); V += [-dot(s.right), -dot(s.up), dot(s.fwd), 1]
        s.vp = mul(P, V); s.skym = array('f', mul(P, V[:12]+[0, 0, 0, 1])); return array('f', s.vp)
    def _visible(s):
        """The parts of the world in view from here. Worked out again only when you move or turn."""
        key = s.x, s.z, s.eye, s.yaw, s.pit, s.asp, s.room
        if key != s.seen_key:
            s.seen_key = key; e = (s.x, s.eye, s.z); a, b = s.foc/s.asp, s.foc; rooms = SEEN[s.room] if s.final is None else tuple(ROOMS)+('out',)
            planes = [[s.fwd[i]+k*v[i]*m for i in range(3)] for v, m in ((s.right, a), (s.up, b)) for k in (1, -1)]+[list(s.fwd)]; planes = [(p, sum(p[i]*e[i] for i in range(3))) for p in planes]
            s.seen = [q for q in WORLD['world'] if q['z'] in rooms and all(sum(p[i]*q['box'][i+3 if p[i] > 0 else i] for i in range(3)) > d for p, d in planes)]
        return s.seen
    def _slot(s, k):
        """Where place k in the basket is, as a point in the world just in front of the eye. It fits whatever is in it."""
        return s._before((k-2)*s.slot*1.09/(s.pw/2), -1+(14+s.slot*.6)*2/s.ph, .84)
    def _before(s, X, Y, size, D=1.5): return tuple(e+s.fwd[i]*D+s.right[i]*X*D*s.asp/s.foc+s.up[i]*Y*D/s.foc for i, e in enumerate((s.x, s.eye, s.z))), -size*s.slot*2/s.ph*D/s.foc, 0        # minus: a size to fit, not a scale
    def _thing(s, u, name, m, tint):
        g = s.g; a = array('f', mul(s.vp, m)); g.UniformMatrix4fv(u['m'], 1, 0, a.buffer_info()[0])
        for q in WORLD['things'][name]: g.BindTexture(TEX2D, s.tex[q['tx']]); g.Uniform4f(u['n'], *(tint if q['lit'] else (1, 1, 1)), 1); g.DrawArrays(4, q['first'], q['n'])
    def _hand(s, name, pos, size, spin):
        """A thing held up in front of you, upright on the screen, in the basket or on its way."""
        h, w = WORLD['size'][name]; k = -size/max(h, w) if size < 0 else size; c, n = math.cos(spin), math.sin(spin); R, U, B = s.right, s.up, [-v for v in s.fwd]; lift = -h*k/2 if size < 0 else 0
        x = [(R[i]*c-B[i]*n)*k for i in range(3)]; z = [(R[i]*n+B[i]*c)*k for i in range(3)]; return [*x, 0, *(U[i]*k for i in range(3)), 0, *z, 0, *(pos[i]+U[i]*lift for i in range(3)), 1]
    def draw(s):
        g = s.g; m = s.matrix(); mp = m.buffer_info()[0]; dfb = s.defaultFramebufferObject(); G = s.game; w = s.clock
        g.BindFramebuffer(FB, dfb); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(.86, .92, .92, 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2)
        def solid():
            p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); g.BindBuffer(ARR, s.vb)
            for i in range(3): g.EnableVertexAttribArray(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 12); g.VertexAttribPointer(2, 4, 0x1401, 1, 24, 20); return u
        tint = [sum(WORLD['tint'][i][j]*s.sun[i] for i in range(3)) for j in range(3)]; seen = s._visible(); u = solid(); rooms = SEEN[s.room] if s.final is None else tuple(ROOMS)
        for soft in (0, 1):
            now = None; g.UniformMatrix4fv(u['m'], 1, 0, mp)
            if soft:
                g.Disable(0x0B44)                                                # the things, the pillars and the dome
                if 'yard' in rooms:
                    for k, p in enumerate(PILLARS):
                        q = PIL[p]; n = len(G.placed[p])
                        for l in range(n): s._thing(u, 'drum%d' % k, turned(q['x'], BASE+DRUM*l, q['z'], q['turn'], 1, max(.02, ease(s.lift.get((p, l), 1)))), tint)
                        if n == EACH and ((p, 'crown') in s.lift or (p, EACH-1) not in s.lift): t = max(.02, ease(s.lift.get((p, 'crown'), 1))); s._thing(u, 'crown', turned(q['x'], BASE+DRUM*EACH, q['z'], q['turn'], .6+.4*t, t), tint)
                        for l, i in enumerate(G.placed[p]):
                            if not (s.fly and s.fly['id'] == i): s._thing(u, i, turned(*shelf(p, l), q['turn'], .95), tint)
                    if s.built: s._thing(u, 'dome', turned(0, s.dome, 0, 0, 1), tint)
                for i, k in G.where.items():
                    q = SPOTS[k]; d = math.dist((q[1], q[3]), (s.x, s.z))
                    if q[0] in rooms and (d < 2 or (q[1]-s.x)*s.fwd[0]+(q[3]-s.z)*s.fwd[2] > 0) and s.playing: s._thing(u, i, turned(q[1], q[2]+.05+.035*math.sin(w*2+k), q[3], w*.7+k, 1.35), tint)
                g.Enable(0x0B44); g.UniformMatrix4fv(u['m'], 1, 0, mp); s._sky(u, mp); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.Enable(0x8037); g.PolygonOffset(-1, -1)
            for q in seen:
                if q['blend'] != soft: continue
                g.BindTexture(TEX2D, s.tex[q['tx']])
                if now != q['lit']: now = q['lit']; g.Uniform4f(u['n'], *(tint if now else (1, 1, 1)), 1)
                g.DrawArrays(4, q['first'], q['n'])
        g.Disable(0x8037); g.Disable(0x0B44); g.DisableVertexAttribArray(1); g.DisableVertexAttribArray(2)
        p, u = s.spr; g.UseProgram(p); g.UniformMatrix4fv(u['m'], 1, 0, mp); g.Uniform1i(u['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(u['o'], *o); g.Uniform3f(u['r'], *(v*a for v in s.right)); g.Uniform3f(u['h'], *(v*b for v in s.up)); g.DrawArrays(5, 0, 4)
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); lamps = .05*s.sun[0]+.75*s.sun[1]+s.sun[2]
        for x, y, z, fire in WORLD['lamps']: g.Uniform4f(u['k'], 1, .72 if fire else .85, .35 if fire else .55, .45+.12*math.sin(w*11)*math.sin(w*7) if fire else .5*lamps); bill((x, y, z), 2.6)
        for i, k in G.where.items() if s.playing else ():
            q = SPOTS[k]
            if q[0] in rooms: g.Uniform4f(u['k'], 1, .86, .45, .42+.14*math.sin(w*3+k)); bill((q[1], q[2]+.32, q[3]), 1.15)
        g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex['star'])
        for at, t in s.bursts:
            for i in range(14): a = i*2.4; v = 1.1+.5*(i % 3); g.Uniform4f(u['k'], 1, 1, 1, max(0, 1-t/1.4)); bill((at[0]+math.cos(a)*v*t, at[1]+.5+(1.6+.35*(i % 4))*t-1.5*t*t, at[2]+math.sin(a)*v*t), .3*(1-t/2)*(3 if at[1] > TOP+5 else 1))
        if 'yard' in rooms and s.final is None:
            g.Uniform4f(u['k'], 1, 1, 1, 1)
            for p in PILLARS:                                                    # each pillar's name, floating above it
                q = PIL[p]; n = len(G.placed[p]); t = s.text(s.name(p), 46, COLOUR[p]); g.BindTexture(TEX2D, t[0]); h = .62; d = math.dist((q['x'], q['z']), (s.x, s.z))
                if not blocked((s.x, s.z), (q['x'], q['z'])): bill((q['x']+q['dx']*1.75*(n == EACH), BASE+DRUM*n+(.75 if n < EACH else -.02), q['z']+q['dz']*1.75*(n == EACH)), h*t[1]/t[2], h)
            if G.mode == 'hard' and not blocked((s.x, s.z), CHEST): t = s.text(s.words['chest'], 46, '#6b4424'); g.BindTexture(TEX2D, t[0]); bill((CHEST[0], 1.75, CHEST[1]), .5*t[1]/t[2], .5)
        if s.ring:
            (rx, rz), t0 = s.ring; f = (time.monotonic()-t0)/.9 % 1; z = .5+.4*f; g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(u['k'], .88, .56, .16, 1-f*.7); g.Uniform3f(u['o'], rx, .04, rz); g.Uniform3f(u['r'], z, 0, 0); g.Uniform3f(u['h'], 0, 0, -z); g.DrawArrays(5, 0, 4)
        # flat on the glass: the basket, buttons and words
        g.Disable(0x0B71); g.DepthMask(1); p, u = s.rect; px = max(18, s.ph//40)
        def flat(): g.UseProgram(p); g.Uniform1i(u['s'], 0); g.Uniform4f(u['k'], 1, 1, 1, 1); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def put(t, x, y): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(u['q'], -1+36/s.pw*2 if x < 0 else 1-a-36/s.pw*2 if x > 0 else -a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        flat(); hands = []; tray = s.playing and s.final is None and (not G.done or bool(s.fly))
        if tray:
            put(s.tray, 0, -1+28/s.ph+2*s.tray[2]/s.ph); away = s.fly['id'] if s.fly else None
            if s.chosen and s.chosen in G.basket and not s.carry: k = G.basket.index(s.chosen); a, b = 2*s.mark[1]/s.pw, 2*s.mark[2]/s.ph; g.BindTexture(TEX2D, s.mark[0]); g.Uniform4f(u['q'], (k-2)*s.slot*1.09/(s.pw/2)-a/2, -1+(14+s.slot*.6)*2/s.ph-b/2, a, b); g.DrawArrays(5, 0, 4)
            for k, i in enumerate(G.basket):
                if i and i != away and i != s.carry: pos, size, _ = s._slot(k); hands.append((i, pos, size*(1.1 if i == s.chosen else 1), .5*math.sin(w*1.3+k) if i != s.chosen else w*1.6))
            if s.carry: pos, size, _ = s._before(*s.finger, 1.35); hands.append((s.carry, pos, size, .4*math.sin(w*2)))
        if s.fly:                                                             # from the world to the basket, or back again
            f = s.fly; t = ease(f['t']); (a, sa, ta), (b, sb, tb) = f['a'](), f['b'](); fit = max(WORLD['size'][f['id']]); half = WORLD['size'][f['id']][0]/2; ka, kb = (-sa/fit if sa < 0 else sa), (-sb/fit if sb < 0 else sb); k = ka+(kb-ka)*t
            a = [a[i]-(s.up[i]*half*ka if sa < 0 else 0) for i in range(3)]; b = [b[i]-(s.up[i]*half*kb if sb < 0 else 0) for i in range(3)]; pos = [a[i]+(b[i]-a[i])*t+(f['arc']*4*t*(1-t) if i == 1 else 0) for i in range(3)]; flying = turned(*pos, tb+(1-t)*5 if sb > 0 else t*5, k)
        if hands or s.fly:
            g.Clear(0x100); g.Enable(0x0B71); g.Disable(0x0BE2); g.DisableVertexAttribArray(0); q = solid(); bright = [min(1, v*1.0+.12) for v in tint]
            for i, pos, size, spin in hands: s._thing(q, i, s._hand(i, pos, size, spin), bright)
            if s.fly: s._thing(q, f['id'], flying, tint)
            g.Disable(0x0B71); g.Enable(0x0BE2); g.DisableVertexAttribArray(1); g.DisableVertexAttribArray(2); flat()
        top = 1-36/s.ph*2; put(s.text(s.words['close'], px), 1, top)
        if s.playing and s.final is None:
            put(s.text(s.words['rooms'][s.room], px), -1, top); g.Uniform4f(u['k'], 1, 1, 1, .8); put(s.text('\u2039', px*2), -1, -.68); put(s.text('\u203a', px*2), 1, -.68); g.Uniform4f(u['k'], 1, 1, 1, 1)
        if time.monotonic() < s.toast[1]: t = s.text(s.toast[0], int(px*1.15)); put(t, 0, -1+((28+s.tray[2]*2+24 if tray else 60)+2*t[2])/s.ph)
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
