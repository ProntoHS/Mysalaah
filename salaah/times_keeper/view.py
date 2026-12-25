"""Keeper of the Times on the big screen: the sky, the moving shadows, touch and the five lanterns.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt the app is using (qt.py); by itself, PyQt6.
KeeperView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the
signals listed in the class, and is told things through its methods. The sun is in sky.py and the rules are in game.py.

You stand north of a stick and look south. East is on the left (-x), west on the right (+x), south away from you (-z).
"""
import json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from importlib import import_module
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from .game import Game
from .sky import PRAYERS, STICK, RAD
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow

DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
FAR_BACK, EYE = 15.5, 4.2      # where you stand: metres from the stick, and height
SWIPE = 8.                     # hours in one finger stroke right across the screen
TAP_SLOP = 16                  # a touch that moves less than this many pixels is a tap, not a drag
KEEP_SECS = 95.                # about how long 'Keep the day' takes
SHOW_SECS = 15.                # the whole day going by at the end
SHADOWS = True                 # only for the speed test
FONT = 'Sans Serif'; ARABIC_FONT = 'Noto Naskh Arabic'      # set these to the app's own fonts before opening the window
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
COLOUR = dict(fajr='#4a6fa0', dhuhr='#a86a12', asr='#5c7442', maghrib='#a4563e', isha='#4a4380')
GLASS = dict(fajr=(.62, .80, 1.), dhuhr=(1., .84, .38), asr=(.74, .92, .46), maghrib=(1., .56, .36), isha=(.74, .66, 1.))
ORDER = PRAYERS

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
 CheckFramebufferStatus=(U, U), StencilFunc=(None, U, I, U), StencilOp=(None, U, U, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte))

class GL: pass
TEX2D, ARR, FB, RB = 0x0DE1, 0x8892, 0x8D40, 0x8D41

# Light is worked out for every corner of every shape, each frame, from where the sun is. Things far away fade into the colour of the sky behind them.
WORLD_V = b"""attribute vec3 p; attribute vec2 u; attribute vec4 c; attribute vec3 n; uniform mat4 m; uniform vec3 e, L, S, A, B, H, G; uniform vec2 y; uniform vec4 w;
varying mediump vec2 t; varying lowp vec4 k; varying lowp vec4 f;
void main(){ gl_Position = m*vec4(p,1.0); t = u; vec3 l = mix(B, A, .5*n.y+.5) + S*max(dot(n,L),0.0); k = vec4(c.rgb*mix(pow(l, vec3(.4545)), w.rgb, w.a), c.a);
 vec3 d = p-e; float r = length(d.xz); float g = max(dot(d.xz, y)/max(r,.01)*.5+.5, 0.0); f = vec4(mix(H, G, g*g*g), clamp((r-45.0)/190.0, 0.0, .8)); }"""
WORLD_F = b"""precision mediump float; varying mediump vec2 t; varying lowp vec4 k; varying lowp vec4 f; uniform sampler2D s;
void main(){ vec4 q = texture2D(s,t)*k; gl_FragColor = vec4(mix(q.rgb, f.rgb, f.a), q.a); }"""
SKY_V = b"""attribute vec3 p; uniform mat4 m; uniform vec3 H, G, Z; uniform vec2 y; uniform float h; varying mediump vec3 k;
void main(){ gl_Position = m*vec4(p,1.0); vec3 d = normalize(p); float g = max(dot(normalize(d.xz+vec2(.0001)), y)*.5+.5, 0.0); float v = max(d.y, 0.0);
 k = mix(mix(H, G, g*g*g), Z, 1.0-exp(-v*mix(4.2, h, g*g))); }"""
SKY_F = b"""
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying mediump vec3 k; void main(){ float d = fract(dot(gl_FragCoord.xy, vec2(.7548777,.5698403)))-.5; gl_FragColor = vec4(k+d/160.0, 1.0); }"""
FLAT_V = b"""attribute vec3 p; uniform mat4 m; void main(){ gl_Position = m*vec4(p,1.0); }"""
FLAT_F = b"""precision mediump float; uniform vec4 k; void main(){ gl_FragColor = k; }"""
DOME_V = b"""attribute vec3 p; attribute vec2 u; uniform mat4 m; varying mediump vec2 t; void main(){ gl_Position = m*vec4(p,1.0); t = u; }"""
STAR_V = b"""attribute vec4 p; uniform mat4 m; uniform float z; varying lowp float b; void main(){ gl_Position = m*vec4(p.xyz,1.0); gl_PointSize = max(1.5, p.w*z); b = min(1.0, p.w*z/2.2); }"""
STAR_F = b"""precision mediump float; varying lowp float b; uniform float k; void main(){ vec2 d = gl_PointCoord-.5; gl_FragColor = vec4(1.0, .98, .90, k*b*clamp(1.6-dot(d,d)*7.0, 0.0, 1.0)); }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o; uniform vec3 r; uniform vec3 h; varying mediump vec2 t;
void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""

def mul(a, b):  # column-major 4x4
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]
class GL: pass
TEX2D, ARR, FB = 0x0DE1, 0x8892, 0x8D40

# The colours of the sky against the sun's height in degrees. Below the horizon the heights come from Day.light(), so -17 is always Fajr or Isha.
# Each row: height; top of the sky; edge of the sky; edge of the sky on the sun's side, morning, then evening; light from the sky; light from the sun; stars; how high the glow reaches (big = low)
SKY = [(-24, (.020, .035, .11), (.040, .065, .17), (.040, .065, .17), (.040, .065, .17), (.17, .21, .38), (0, 0, 0), 1., 5.),
       (-17.6, (.022, .040, .12), (.045, .075, .19), (.06, .10, .24), (.050, .075, .19), (.18, .22, .39), (0, 0, 0), 1., 5.2),
       (-16.2, (.028, .055, .15), (.055, .095, .23), (.66, .76, .90), (.17, .14, .27), (.19, .23, .41), (0, 0, 0), .9, 5.2),
       (-12, (.045, .085, .22), (.10, .16, .33), (.74, .78, .86), (.52, .28, .31), (.24, .28, .46), (0, 0, 0), .7, 6.5),
       (-6, (.14, .24, .47), (.31, .37, .56), (.98, .72, .52), (.95, .46, .26), (.37, .39, .54), (0, 0, 0), .22, 6.),
       (-1.2, (.29, .45, .70), (.63, .61, .70), (1., .78, .50), (1., .60, .28), (.50, .49, .56), (0, 0, 0), 0., 4.6),
       (.5, (.33, .52, .77), (.72, .69, .73), (1., .82, .55), (1., .66, .34), (.52, .51, .57), (.42, .22, .08), 0., 4.2),
       (6, (.35, .59, .86), (.82, .84, .84), (1., .88, .66), (1., .82, .54), (.52, .53, .58), (.62, .42, .22), 0., 3.8),
       (16, (.33, .62, .91), (.80, .89, .94), (.95, .92, .82), (.97, .90, .74), (.50, .54, .61), (.66, .53, .38), 0., 3.8),
       (40, (.27, .58, .90), (.77, .89, .96), (.84, .92, .95), (.85, .92, .94), (.50, .55, .62), (.66, .58, .47), 0., 4.),
       (91, (.25, .56, .89), (.76, .88, .96), (.80, .90, .96), (.80, .90, .96), (.50, .55, .62), (.66, .60, .50), 0., 4.)]
def sky_at(h, morning):
    """The row for this height, mixed from the two nearest."""
    i = next((i for i in range(1, len(SKY)) if h <= SKY[i][0]), len(SKY)-1); a, b = SKY[i-1], SKY[i]; t = max(0., min(1., (h-a[0])/(b[0]-a[0]))); mix = lambda x, y: tuple(p+(q-p)*t for p, q in zip(x, y)); k = 3 if morning > .5 else 4
    side = mix(a[3], b[3]), mix(a[4], b[4]); return dict(Z=mix(a[1], b[1]), H=mix(a[2], b[2]), G=tuple(side[1][i]+(side[0][i]-side[1][i])*morning for i in range(3)), A=mix(a[5], b[5]), S=mix(a[6], b[6]), stars=a[7]+(b[7]-a[7])*t, h=a[8]+(b[8]-a[8])*t)
def towards(up, way): u, w = up*RAD, way*RAD; return -math.sin(w)*math.cos(u), math.sin(u), math.cos(w)*math.cos(u)
def ease(t): t = max(0., min(1., t)); return t*t*(3-2*t)
def wrap(a): return (a+180) % 360-180
def mul(a, b): return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]

class KeeperView(QOpenGLWindow):
    changed = Signal()                 # something in the game has changed: redraw the 7", save progress
    cardOpened = Signal(str, str)      # show a card: ('fact', prayer) or ('end', '')
    cardClosed = Signal()              # go back to the question
    chimed = Signal(str)               # a one-off sound: 'lamp', 'nope' or 'found'
    dayDone = Signal()                 # the whole day has gone by: time for the azaan
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped (the window hides itself first)

    def __init__(self, words, font=None, asr=2):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setStencilBufferSize(8); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game(asr); s.playing = False; s.ready = s.running = s.failed = False; s.lab = {}; s.tray = None; s.far = 0; s.clock = 0.; s.t = 12.; s.view = None; s.begin()
        s.pw, s.ph, s.asp, s.slot = 1920, 1200, 1.6, 126; s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        s = self; s.press = s.slide = s.card = s.review = None; s.waiting = s.finished = s.sounded = False; s.toast = ('', 0); s.later = []; s.bursts = []; s.turned = 0.; s.shake = ['', 9.]; s.speed = 0.
        s.glow = {p: float(s.playing and p in s.game.lit) for p in PRAYERS}
    def play(self, mode, rnd=random):
        """'set', 'read' or 'keep': a new game. 'on': carry on with the one that was saved."""
        s = self
        if mode != 'on': s.game.new(mode, rnd)
        s.playing = True; s.begin(); s.view = None; s._ask(True); s.tell(s.words['go'][s.game.mode], 8); s.changed.emit()
    def menu(self): self.playing = False; self.begin(); self.changed.emit()
    def carry_on(self):
        """Back was tapped on the card: on to the next one."""
        s = self; s.card = None; s.toast = ('', 0)
        if not s.waiting: return
        s.waiting = False
        if s.game.done: return s._show_day()
        if s.game.mode == 'read': s.game.pick_day()
        s._ask(); s.changed.emit()
    def hint(self): self.game.hint(); self.changed.emit()
    def progress(self): return self.game.dump()
    def restore(self, d): ok = self.game.load(d or {}); self.begin(); self.changed.emit(); return ok
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready:
            self.makeCurrent()
            for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
            self.lab = {}; self.tray = None; self.doneCurrent()
    def name(self, p): return self.words['prayers'][p]['name']
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)

    # ---- the game ----
    def _ask(self, first=False):
        """Set the sky for the next question."""
        s = self; g = s.game; d = g.day; s.turned = 0.
        if g.mode == 'keep':
            if first: i = g.at; s.t = d.start['fajr']-.8 if not i else min(d.start[g.list[i]]-.6, max(d.start[g.list[i-1]]+.25, d.start[g.list[i]]-1.6)) if not g.done else d.last
        elif g.mode == 'read': s._go(g.moment, 0 if first else 2.2)
        elif first: s.t = d.noon-3.4 if g.target != 'fajr' else d.noon+2.5
    def _go(self, t, secs):
        """Let the sun travel to a time by itself."""
        s = self
        if secs <= 0: s.t = t; s.slide = None
        else: s.slide = [s.t, t, 0., secs]
    def _after(self, secs, do): self.later.append((self.clock+secs, do))
    def _lit(self, p, star, words):
        s = self; s.chimed.emit('found' if star else 'lamp'); s.tell(words, 6); s.bursts.append([p, 0.]); s.waiting = True; s.card = ('fact', p); s.cardOpened.emit('fact', p); s.changed.emit()
    def call(self):
        """'Call the prayer' was tapped, or the minaret."""
        s = self; g = s.game
        if not s.playing or s.waiting or s.review is not None or s.slide or g.mode == 'read' or g.done: return
        p = g.target; t = s.t; early = g.mode == 'keep' and t < g.day.start[p]-.07; ok, star, now = g.call(t)
        if ok: s._lit(p, star, s.words['star' if star else 'right'].format(prayer=s.name(p))); return
        s.chimed.emit('nope'); s.tell(s.words['not_yet'] if early and now not in ('night', 'morning') else s.words['now'][now], 5); s.changed.emit()
    def choose(self, p):
        """A lantern was tapped in 'Read the sky'."""
        s = self; g = s.game
        if not s.playing or s.waiting or s.review is not None or s.slide or g.mode != 'read' or g.done: return
        ok, star = g.answer(p)
        if ok: s._lit(p, star, s.words['right_read'].format(prayer=s.name(p))); return
        s.shake = [p, 0.]; s.chimed.emit('nope'); s.tell(s.words['not_that'], 5); s.changed.emit()
    def _show_day(self):
        """All done: watch the whole day go by, with the lanterns lighting in order."""
        s = self; s.review = 0.; s.glow = dict.fromkeys(PRAYERS, 0.); s.turned = 0.; s.tell(s.words['watch'], 4); s.rung = []
        if s.game.mode != 'keep': s.t = s.game.day.first
    def _day_going_by(self, dt):
        s = self; d = s.game.day; s.review += dt; u = min(1., s.review/SHOW_SECS); a, b = d.first+.2, d.start['isha']+.5; s.t = a+(b-a)*u
        for p in PRAYERS:
            if p not in s.rung and s.t >= d.start[p]: s.rung.append(p); s.bursts.append([p, 0.]); s.chimed.emit('lamp'); s.tell(s.name(p), 2.2)
        if u >= 1: s.review = None; s.finished = True; s.card = ('end', ''); s.cardOpened.emit('end', ''); s.tell(s.words['end'][s.game.mode], 10); s.bursts += [[p, -.25*i] for i, p in enumerate(PRAYERS)]; s.changed.emit(); s._after(2.2, s.dayDone.emit)

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'times keeper: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
    def initializeGL(self):
        try: self._build()
        except Exception as why: self._broke(why)
    def paintGL(self):
        if self.failed or not self.ready: return
        try: self._frame()
        except Exception as why: self._broke(why)
    def _frame(self):
        s = self; r = s.devicePixelRatio(); size = int(s.width()*r), int(s.height()*r)
        if size != (s.pw, s.ph) or not s.tray: s.pw, s.ph = size; s.slot = s.ph*.105; s._tray()
        now = time.perf_counter(); dt = min(.1, now-s.last); s.last = now
        if s.running: s.step(dt)
        s.draw()
    def step(self, dt):
        s = self; g = s.game; s.clock += dt; d = g.day
        for q in [q for q in s.later if q[0] <= s.clock]: s.later.remove(q); q[1]()
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 1.5]; s.shake[1] += dt
        if not s.playing: u = (s.clock/34) % 1; s.t = d.first+(d.last-d.first)*u                      # behind the menu the day goes round and round
        elif s.review is not None: s._day_going_by(dt)
        elif s.slide:
            q = s.slide; q[2] += dt/q[3]; s.t = q[0]+(q[1]-q[0])*ease(q[2])
            if q[2] >= 1: s.slide = None
        elif g.mode == 'keep' and not s.waiting and not g.done:
            gap = d.start[g.target]-s.t; s.t = min(d.last, s.t+dt*(d.start['isha']-d.start['fajr'])/KEEP_SECS*(1+1.6*ease((gap-.8)/.8)))
            if g.missed(s.t): p = g.target; g.slip(); s.chimed.emit('nope'); s.tell(s.words['missed'].format(prayer=s.name(p)), 6); s._go(d.start[p]-.5, 2.); s.changed.emit()
        lit = s.rung if s.review is not None else PRAYERS if s.finished else g.lit if s.playing else [p for p in PRAYERS if s.t >= d.start[p]]
        for p in PRAYERS: want = float(p in lit); s.glow[p] += max(-dt*2, min(dt*2, want-s.glow[p]))
        if not s.press: s.turned *= max(0., 1-dt*1.2) if g.mode != 'read' or not s.playing else 1.
        s._aim(dt)
    def _aim(self, dt):
        """Turn to keep the sun in view, and look up when it is high or down when its shadow is long."""
        s = self; up, way = s.game.day.sun(s.t); off = wrap(way-180); round_ = math.copysign(max(0., abs(off)-33.), off) if up > -30 else 0.
        half = 33+max(0., min(17., (up-20)*.4)); pit = max(-16., min(17., up+7-half)) if up > 0 else -16+min(14., -up*1.5)
        want = [round_, half, pit] if not s.finished else [-14., 36., 3.]        # at the end, look at the mosque and its five lanterns
        if s.view is None: s.view = want
        else:
            k = 1-math.exp(-dt*3.5); s.view = [a+(wrap(b-a) if i == 0 else b-a)*k for i, (a, b) in enumerate(zip(s.view, want))]
    # ---- touch (Qt turns single touches into mouse events) ----
    def _ndc(self, e): return e.position().x()/self.width()*2-1, 1-e.position().y()/self.height()*2
    def mousePressEvent(self, e): s = self; X, Y = s._ndc(e); s.press = (e.position().x(), e.position().y(), s.t, s.turned, s.ready and s._under(X, Y) is not None); s.far = 0
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        dx, dy = e.position().x()-s.press[0], e.position().y()-s.press[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far <= TAP_SLOP or s.press[4] or not s.playing or s.slide or s.review is not None: return
        if s.game.mode == 'set' and not s.waiting: s.t = max(s.game.day.first, min(s.game.day.last, s.press[2]+dx/s.width()*SWIPE))
        else: s.turned = max(-100., min(100., s.press[3]-dx/s.width()*80))
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        s.press = None
        if s.far <= TAP_SLOP and s.ready: s.tap(*s._ndc(e))
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def _under(self, X, Y):
        """What is under the finger along the bottom and top of the screen: a prayer's name, 'call', 'less', 'more', 'close', or None."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60))
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return 'close'
        if not s.playing or s.finished or s.review is not None: return None
        x, y = X*s.pw/2, (Y+1)*s.ph/2
        if y < 20+s.tray[2]+12:
            for i, p in enumerate(ORDER):
                if abs(x-(i-2)*s.slot*1.2) < s.slot*.6: return p
            if s.game.mode != 'read' and x > s.tray[1]/2: return 'call'
            if s.game.mode == 'set' and x < -s.tray[1]/2: return 'less' if x < -s.tray[1]/2-(s.pw-s.tray[1])/4 else 'more'
        return None
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; k = s._under(X, Y)
        if k == 'close': return s._close()
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.waiting: s.cardClosed.emit(); return s.carry_on()              # a tap anywhere goes on to the next one
        if s.finished or s.review is not None or s.slide: return
        if k in ('less', 'more') and not s.slide: return s._go(max(s.game.day.first, min(s.game.day.last, s.t+(.17 if k == 'more' else -.17))), .25)
        if k == 'call': return s.call()
        if k: return s.choose(k)
        s.matrix(); x, z = WORLD['minaret']                                      # the minaret itself can be tapped too
        for y in (3, 8, 13, 17):
            v = [x-s.eye[0], y-s.eye[1], z-s.eye[2]]; f = sum(v[i]*s.fwd[i] for i in range(3))
            if f > 1 and abs(sum(v[i]*s.right[i] for i in range(3))/f*s.foc/s.asp-X)*s.asp < .16 and abs(sum(v[i]*s.up[i] for i in range(3))/f*s.foc-Y) < .16: return s.call()

    # ---- set-up ----
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h'])
        s.flat = s.prog(FLAT_V, FLAT_F, [b'p'], [b'm', b'k']); s.star = s.prog(STAR_V, STAR_F, [b'p'], [b'm', b'z', b'k']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's'])
        with open(os.path.join(DATA, 'world.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}
        rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.6*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes())
        s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in WORLD['tex'].items()}
        w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True); s.tray = None; s.ready = True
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
        g = s.g; im = im.convertToFormat(QtGui.QImage.Format.Format_RGBA8888).mirrored(); t = c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t)
        p = im.constBits()
        if hasattr(p, 'setsize'): p.setsize(im.sizeInBytes())     # PyQt6; PySide6 hands over the whole thing
        raw = bytes(p); g.TexImage2D(TEX2D, 0, 0x1908, im.width(), im.height(), 0, 0x1908, 0x1401, raw)
        if mip: g.GenerateMipmap(TEX2D)
        for a, b in ((0x2801, 0x2703 if mip else 0x2601), (0x2800, 0x2601), (0x2802, 0x2901 if rep else 0x812F), (0x2803, 0x2901 if rep else 0x812F)): g.TexParameteri(TEX2D, a, b)
        return t.value
    def text(self, t, px, col='#20463f', wide=0):
        if (t, px, col) not in self.lab:
            if len(self.lab) > 40:
                for v in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(v[0])))
                self.lab = {}
            f = QtGui.QFont(self.font); f.setPixelSize(px); f.setWeight(QtGui.QFont.Weight.DemiBold); im = QtGui.QImage(4, 4, QtGui.QImage.Format.Format_ARGB32); q = QtGui.QPainter(im); q.setFont(f); mw = int(wide or self.pw*.62)
            b = q.fontMetrics().boundingRect(QtCore.QRect(0, 0, mw, 2000), WRAPPED, t); q.end(); w, h = b.width()+px*2, b.height()+px
            im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(col)); r = min(h/2, px); q.drawRoundedRect(0, 0, w, h, r, r)
            q.setPen(QtGui.QColor('#fdf8ec')); q.setFont(f); q.drawText(QtCore.QRect(px//2, 0, w-px, h), WRAPPED, t); q.end(); self.lab[t, px, col] = (self.upload(im, False, False), w, h)
        return self.lab[t, px, col]
    def _tray(s):
        """The shelf of five lanterns along the bottom of the screen, painted once for this size of window."""
        k = s.slot; w, h = int(k*6.2), int(k*1.52); im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); C = QtGui.QColor; q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(C(22, 48, 44, 218)); q.drawRoundedRect(0, 0, w, h, k*.24, k*.24); q.setBrush(C('#dcab4d')); q.drawRoundedRect(int(k*.18), int(k*1.075), int(w-k*.36), max(3, int(k*.035)), 2, 2)
        f = QtGui.QFont(s.font); f.setWeight(QtGui.QFont.Weight.DemiBold)
        for i, p in enumerate(ORDER):
            px = int(k*.25); f.setPixelSize(px); q.setFont(f)
            while q.fontMetrics().horizontalAdvance(s.name(p)) > k*1.1 and px > 9: px -= 1; f.setPixelSize(px); q.setFont(f)
            q.setPen(C('#fdf8ec')); q.drawText(QtCore.QRect(int(w/2+(i-2)*k*1.2-k*.6), int(k*1.1), int(k*1.2), int(k*.38)), Qt.AlignmentFlag.AlignCenter.value, s.name(p))
        q.end()
        if s.tray: s.g.DeleteTextures(1, byref(c_uint(s.tray[0])))
        s.tray = (s.upload(im, False, False), w, h)

    # ---- drawing ----
    def matrix(s):
        a, half, pit = s.view or [0, 33, -5]; a = (a+s.turned)*RAD; pit *= RAD; asp = s.pw/s.ph; f = 1/math.tan(half*RAD); n, r = .3, 420; s.asp, s.foc = asp, f; P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]
        yaw = -a; o = (s.view[0] if s.view else 0)*RAD; cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pit), math.sin(pit)
        s.eye = (-math.sin(o)*FAR_BACK, EYE, math.cos(o)*FAR_BACK); s.right = (cy, 0, -sy); s.up = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        d = lambda q: sum(q[i]*s.eye[i] for i in range(3)); s.vp = mul(P, V+[-d(s.right), -d(s.up), d(s.fwd), 1]); s.rot = mul(P, V+[0, 0, 0, 1]); return s.vp
    def draw(s):
        g = s.g; vp = s.matrix(); day = s.game.day; T = s.t; up, way = day.sun(T); L = towards(up, way); c = sky_at(day.light(T), ease((day.noon-T)/1.5+.5)); w = s.clock
        n = math.hypot(L[0], L[2]) or 1; Y = (L[0]/n, L[2]/n); sunlit = ease((up+.4)/2.2); night = c['stars']; dusk = ease((3-day.light(T))/8); S = tuple(v*sunlit for v in c['S']); A = c['A']; B = tuple(A[i]*(.62, .56, .48)[i]+S[i]*.1 for i in range(3))
        g.BindFramebuffer(FB, s.defaultFramebufferObject()); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(*c['H'], 1); g.Clear(0x4500); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2)
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(k):
            g.BindBuffer(ARR, s.vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        # the town, the courtyard and the sea
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); mat(u['m'], vp); arrays(4)
        for k, v in (('e', s.eye), ('L', L), ('S', S), ('A', A), ('B', B), ('H', c['H']), ('G', c['G'])): g.Uniform3f(u[k], *v)
        g.Uniform2f(u['y'], *Y); warm = [.30+.70*dusk, .36+.46*dusk, .42+.06*dusk]; sea = [c['Z'][i]*.62+c['H'][i]*.30 for i in range(3)]
        look = {0: (1, 1, 1, 0), 1: (0, 0, 0, 0), 2: (*warm, 1), 3: (*sea, 1)}
        def world(blend):
            now = None
            for q in WORLD['world']:
                if q['blend'] != blend: continue
                if q['lit'] != now: now = q['lit']; g.Uniform4f(u['w'], *look[now])
                g.BindTexture(TEX2D, s.tex[q['tx']]); g.DrawArrays(4, q['first'], q['n'])
        world(0); g.Uniform4f(u['w'], 0, 0, 0, 0); g.BindTexture(TEX2D, s.tex['']); g.DrawArrays(4, *WORLD['things']['stick'])
        # shadows: everything that stands up is pressed flat onto the ground, away from the sun. The stencil keeps overlapping shadows from doubling
        dark = ease((up-.4)/4.5)
        if dark > .02 and SHADOWS:
            y = max(L[1], .02); a, b, h = L[0]/y, L[2]/y, .05; F = [1, 0, 0, 0, -a, 0, -b, 0, 0, 0, 1, 0, a*h, h, b*h, 1]; p, u2 = s.flat; g.UseProgram(p); arrays(1); mat(u2['m'], mul(vp, F)); g.Uniform4f(u2['k'], .10, .10, .24, .46*dark)
            g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.DepthMask(0); g.Enable(0x0B90); g.StencilFunc(0x0202, 1, 255); g.StencilFunc(0x0205, 1, 255); g.StencilOp(0x1E00, 0x1E00, 0x1E01); g.Disable(0x0B44)
            g.DrawArrays(4, *WORLD['things']['S']); mat(u2['m'], mul(vp, mul(F, [2.2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2.2, 0, 0, 0, 0, 1]))); g.DrawArrays(4, *WORLD['things']['stick'])      # the stick's own shadow is drawn a little wider, to be easy to see
            g.Enable(0x0B44); g.Disable(0x0B90); g.DepthMask(1); g.Disable(0x0BE2)
        # the sky, behind everything
        p, q = s.sky; g.UseProgram(p); arrays(1); mat(q['m'], s.rot); g.CullFace(0x0404); g.DepthMask(0)
        for k in 'HGZ': g.Uniform3f(q[k], *c[k])
        g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], c['h']); g.DrawArrays(4, *WORLD['things']['sky']); g.Enable(0x0BE2); p, q = s.dome; g.UseProgram(p); arrays(2); g.Uniform1i(q['s'], 0)
        if night > .02:                                                    # the stars go round the pole as the night goes on
            t = -(T-day.noon)*15*RAD; l = (90-day.lat)*RAD; ct, st, cl, sl = math.cos(t), math.sin(t), math.cos(l), math.sin(l); R = [cl*0+ct, sl*st, -cl*st, 0, st*0, cl, sl, 0, st, -sl*ct, cl*ct, 0, 0, 0, 0, 1]
            p, u = s.star; g.UseProgram(p); mat(u['m'], mul(s.rot, R)); g.BlendFunc(0x0302, 1); g.Uniform1f(u['k'], night); g.Uniform1f(u['z'], s.ph/700); g.DisableVertexAttribArray(1); g.BindBuffer(ARR, s.dots); g.VertexAttribPointer(0, 4, 0x1406, 0, 0, None); g.DrawArrays(0, 0, 1100); g.UseProgram(s.dome[0]); arrays(2)
        g.BlendFunc(0x0302, 0x0303); tint = [min(1, .25*c['Z'][i]+.35*c['H'][i]+.5*c['G'][i]) for i in range(3)]; t = w*.0012; mat(q['m'], mul(s.rot, [math.cos(t), 0, -math.sin(t), 0, 0, 1, 0, 0, math.sin(t), 0, math.cos(t), 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *tint, .85-.6*night); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, *WORLD['things']['sky']); g.CullFace(0x0405)
        # glows and signs
        for i in (1, 2, 3): g.DisableVertexAttribArray(i)
        p, q = s.spr; g.UseProgram(p); mat(q['m'], vp); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in s.right)); g.Uniform3f(q['h'], *(v*b for v in s.up)); g.DrawArrays(5, 0, 4)
        def lay(o, r, h): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r); g.Uniform3f(q['h'], *h); g.DrawArrays(5, 0, 4)
        g.BindTexture(TEX2D, s.tex['ring']); ring = max(.12, 1-dusk*.9)                                    # the noon ring and the Asr ring, on the ground round the stick
        for size, col in ((day.noon_shadow, (.27, .41, .60, .85*ring)), (day.asr_shadow, (.80, .55, .12, ring))): g.Uniform4f(q['k'], *col); d = 2*size/.98; lay((0, .06, 0), (d, 0, 0), (0, 0, -d))
        low = (1-ease(up/12))*2.6; D = towards(up-low, way); sun = tuple(s.eye[i]+D[i]*190 for i in range(3)); hot = ease((up+3.2)/3); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])       # the sun is drawn bigger than life, so it is lowered a little near the horizon: its last edge goes under at sunset
        red = ease(up/14); col = (1, .62+.36*red, .28+.56*red)
        if hot > 0:
            high = ease(up/20); g.Uniform4f(q['k'], *col, hot*(.55-.25*high)); bill(sun, 120); g.Uniform4f(q['k'], *col, hot*(.8-.3*high)*ease((up+1)/1.1)); bill(sun, 40)      # the bright middle goes with the sun itself
            if up > -.9: g.BlendFunc(0x0302, 0x0303); lift = ease(up/8); g.Uniform4f(q['k'], 1, .93+.07*lift, .74+.24*lift, 1); g.BindTexture(TEX2D, s.disc()); bill(sun, 13); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            if Y[1] < .3 or Y[0] > .3: m = 118; g.Uniform4f(q['k'], *col, .5*hot*(1-.6*ease(up/30))); lay((s.eye[0]+Y[0]*m, -1.5, s.eye[2]+Y[1]*m), (-Y[1]*20, 0, Y[0]*20), (Y[0]*170, 0, Y[1]*170))       # its path on the sea
            top = 1-60/s.ph*2; v = [D[i] for i in range(3)]; f = sum(v[i]*s.fwd[i] for i in range(3)); e = sum(v[i]*s.up[i] for i in range(3))/max(f, .05)*s.foc
            if e > 1.02 and f > 0: o = [s.eye[i]+(s.fwd[i]+s.right[i]*sum(v[j]*s.right[j] for j in range(3))/f+s.up[i]*top/s.foc)*20 for i in range(3)]; g.Disable(0x0B71); g.Uniform4f(q['k'], 1, .9, .5, .9); bill(o, 5); g.Enable(0x0B71)       # too high to see: a glow at the top edge points to it
        for x, y, z, a in WORLD['lamps']:
            if dusk > .02: g.Uniform4f(q['k'], 1, .80, .46, .62*dusk); bill((x, y, z), a)
        for p, o in zip(PRAYERS, WORLD['five']):
            if s.glow[p] > .01: k = GLASS[p]; g.Uniform4f(q['k'], *k, .95*s.glow[p]); bill(o, 3.1+.15*math.sin(w*2+o[1])); g.Uniform4f(q['k'], 1, 1, .92, .9*s.glow[p]); bill(o, .9)
        tip = day.shadow(T)
        if tip and tip < 13 and sunlit > .3: g.Uniform4f(q['k'], 1, .80, .30, .75*sunlit); lay((-L[0]/n*tip, .08, -L[2]/n*tip), (.85, 0, 0), (0, 0, -.85))       # the tip of the shadow
        g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex['star'])
        for p, t in s.bursts:
            if t < 0: continue
            o = WORLD['five'][PRAYERS.index(p)]
            for i in range(14): a = i*2.4; v = 1.7+.8*(i % 3); g.Uniform4f(q['k'], 1, 1, 1, max(0, 1-t/1.4)); bill((o[0]+math.cos(a)*v*t, o[1]+(1.8+.4*(i % 4))*t-1.7*t*t, o[2]+.6+math.sin(a)*v*t*.5), .85*(1-t/2))
        g.Uniform4f(q['k'], 1, 1, 1, .92)
        for k, x, z in (('e', -1, 0), ('s', 0, -1), ('w', 1, 0), ('n', 0, 1)):
            v = [x*13.4-s.eye[0], .8-s.eye[1], z*13.4-s.eye[2]]; f = sum(v[i]*s.fwd[i] for i in range(3))
            if f < 7 or abs(sum(v[i]*s.right[i] for i in range(3)))/f*s.foc/s.asp > .9: continue            # behind you, or cut off by the edge
            t = s.text(s.words['way'][k], 40); g.BindTexture(TEX2D, t[0]); bill((x*13.4, .8, z*13.4), 1.25*t[1]/t[2], 1.25)
        # flat on the glass: the lanterns, buttons and words
        g.Disable(0x0B71); g.DepthMask(1); px = max(18, s.ph//40); p, q = s.rect
        def flat(): g.UseProgram(p); g.Uniform1i(q['s'], 0); g.Uniform4f(q['k'], 1, 1, 1, 1); g.BindBuffer(ARR, s.qb); g.EnableVertexAttribArray(0); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def put(t, x, y, k=1.): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(q['k'], 1, 1, 1, k); g.Uniform4f(q['q'], -1+36/s.pw*2 if x == -1 else 1-a-36/s.pw*2 if x == 1 else x-a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        flat(); top = 1-36/s.ph*2; asking = s.playing and s.review is None and not s.finished; mode = s.game.mode
        if s.playing:
            foot = -1+(40+2*s.tray[2])/s.ph; put(s.tray, 0, foot)
            if asking and not s.waiting:
                mid = (s.tray[1]/2+(s.pw-s.tray[1])/4)*2/s.pw; line = -1+(20+s.tray[2]*.5)*2/s.ph
                if mode != 'read': t = s.text(s.words['call'], int(px*1.4), '#a4563e', (s.pw-s.tray[1])/2-90); put(t, mid, line+t[2]/s.ph)
                if mode == 'set':
                    for t, x in ((s.text('\u2039', px*2), -mid-.075), (s.text('\u203a', px*2), -mid+.075)): put(t, x, line+t[2]/s.ph)
                want = s.words['ask'][mode].format(prayer=s.name(s.game.target)) if s.game.target else ''
                if want: put(s.text(want, int(px*1.25)), -1, top)     # at the side, so the noon sun is not behind it
            g.Clear(0x100); g.Enable(0x0B71); g.Disable(0x0BE2); pr, uw = s.world; g.UseProgram(pr); arrays(4); g.BindTexture(TEX2D, s.tex['']); f = 4.; o = [f*s.ph/s.pw, 0, 0, 0, 0, f, 0, 0, 0, 0, -.1, 0, 0, 0, 0, 1]      # the lanterns, drawn straight on
            for k, v in (('e', (0, 0, 0)), ('L', (.35, .55, .75)), ('S', (.62, .56, .46)), ('A', (.56, .58, .62)), ('B', (.36, .33, .30))): g.Uniform3f(uw[k], *v)
            for i, z in enumerate(ORDER):
                size = s.slot*1.02*2/s.ph/.74/f; hit = s.waiting and s.card and s.card[1] == z; jig = .25*math.sin(s.shake[1]*32)*max(0, 1-s.shake[1]/.6) if s.shake[0] == z else .06*math.sin(w*2.2) if hit else 0; a = .39+w*.5 if hit else .39; ca, sa, cj, sj = math.cos(a)*size, math.sin(a)*size, math.cos(jig), math.sin(jig)
                M = [ca*cj, ca*sj, -sa, 0, -sj*size, cj*size, 0, 0, sa*cj, sa*sj, ca, 0, (i-2)*s.slot*1.2*2/s.ph/f, (-1+(20+s.slot*.46)*2/s.ph)/f, 0, 1]; M[13] = (-1+(20+s.tray[2]-s.slot*1.075)*2/s.ph)/f; mat(uw['m'], mul(o, M))
                k = s.glow[z]; g.Uniform4f(uw['w'], *(.28*(1-k)+v*k for v in GLASS[z]), 1); g.DrawArrays(4, *WORLD['things']['flame']); g.Uniform4f(uw['w'], 0, 0, 0, 0); g.DrawArrays(4, *WORLD['things']['lantern'])
            g.Disable(0x0B71); g.Enable(0x0BE2)
            for i in (1, 2, 3): g.DisableVertexAttribArray(i)
            flat(); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            for i, z in enumerate(ORDER):
                now = asking and not s.waiting and mode != 'read' and z == s.game.target; k = s.glow[z]*.5 if not now else .38+.2*math.sin(w*3.5)
                if k > .01: a = s.slot*(2. if s.glow[z] > .5 else 1.7); g.Uniform4f(q['k'], *(GLASS[z] if not now else (1, .82, .4)), k); g.Uniform4f(q['q'], ((i-2)*s.slot*1.2-a/2)*2/s.pw, -1+(20+s.tray[2]-s.slot*.62-a/2)*2/s.ph, a*2/s.pw, a*2/s.ph); g.DrawArrays(5, 0, 4)
            g.BlendFunc(0x0302, 0x0303)
        put(s.text(s.words['close'], px), 1, top)
        if time.monotonic() < s.toast[1]: t = s.text(s.toast[0], int(px*1.15)); put(t, *((-1, top-(px*3.4)*2/s.ph) if s.playing else (0, -1+(60+2*t[2])/s.ph)))      # under the question, clear of the stick and its shadow
        g.DisableVertexAttribArray(0)
    def disc(s):
        """A plain round disc for the sun."""
        if 'disc' not in s.tex: im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor('white')); q.drawEllipse(6, 6, 244, 244); q.end(); s.tex['disc'] = s.upload(im, False)
        return s.tex['disc']
