"""The Bridge of Salaah on the big screen: the bridge, the sea at sunset, the cards to choose from, and touch.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt the app is using (qt.py); by itself, PyQt6.
BridgeView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the
signals listed in the class, and is told things through its methods. The rules are in game.py.

The bridge runs away from you along -z, one stone every STONE metres, and you look at it from its right-hand side,
so the steps of the prayer go from left to right. The deck is at height 0 and the water at -1.6.
"""
import json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from importlib import import_module
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from .game import Game, ACTIONS, RAKAT, steps
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow

DATA = os.path.join(ASSETS, 'data'); FIGURES = os.path.join(ASSETS, 'figures'); RAD = math.pi/180
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
with open(os.path.join(FIGURES, 'sizes.json'), encoding='utf-8') as _f: SIZES = json.load(_f)
STONE, TALL = 2.8, 1.95        # metres from one stone to the next, and the height of the child
SIDE = (8.4, 3.7, 5.4)         # where you look from: metres to the right of the bridge, up, and back
SWIPE = 9.                     # stones in one finger stroke right across the screen
TAP_SLOP = 16                  # a touch that moves less than this many pixels is a tap, not a drag
STEP_SECS = .95                # each step, when the whole prayer is shown at the end
SUNSET = 126.                  # where the sun goes down, in degrees clockwise from behind you
FONT = 'Sans Serif'; ARABIC_FONT = 'Noto Naskh Arabic'      # set these to the app's own fonts before opening the window
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value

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
DOME_V = b"""attribute vec3 p; attribute vec2 u; uniform mat4 m; varying mediump vec2 t; void main(){ gl_Position = m*vec4(p,1.0); t = u; }"""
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

class BridgeView(QOpenGLWindow):
    changed = Signal()                 # something in the game has changed: redraw the 7", save progress
    found = Signal(str, str, str)      # 'find': the mistake was found: its kind, the step, the other step
    chimed = Signal(str)               # a one-off sound: 'stone', 'nope', 'found', 'lamp' or 'done'
    ended = Signal()                   # the whole prayer has been shown: time for the last page
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped (the window hides itself first)

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setStencilBufferSize(8); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game(); s.who = 'boy'; s.playing = False; s.ready = s.running = s.failed = False; s.lab = {}; s.cards = {}; s.figs = {}; s.far = 0; s.clock = 0.; s.cam = 0.; s.up_ = 14.; s.fin = s.dip = 0.; s.begin()
        s.pw, s.ph, s.asp = 1920, 1200, 1.6; s.matrix(); s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        s = self; s.press = None; s.review = None; s.finished = s.waiting = False; s.toast = ('', 0); s.later = []; s.bursts = []; s.wrong = None; s.mend = None; s.look = 0.; s.shown = -1; s.deal = s.clock; s.fin = 0.
        s.seq = list(s.game.bridge) if s.playing else steps(s.game.n); s.t0 = {}; s.walk = -.4; s.count = len(s.seq) if not s.playing or s.game.mode == 'find' else s.game.laid
    def play(self, mode, n=2, rnd=random):
        """'build', 'find' or 'memory': a new game of n rakaat. 'on': carry on with the one that was saved."""
        s = self
        if mode != 'on': s.game.new(mode, n, rnd)
        s.playing = True; s.begin(); s.cam = s._aim(); s.tell(s.words['go'][s.game.mode], 7); s.changed.emit()
    def menu(self): self.playing = False; self.begin(); self.changed.emit()
    def hint(self): self.game.hint(); self.changed.emit()
    def carry_on(self):
        """'Next' was tapped after finding a mistake."""
        s = self
        if not s.waiting: return
        s.waiting = False; s.mend = None; s.toast = ('', 0)
        if s.game.done: s.seq = list(s.game.good); s.count = len(s.seq); s._show(); return
        s.seq = list(s.game.bridge); s.count = len(s.seq); s.walk = -.4; s.changed.emit()
    def progress(self): return dict(self.game.dump(), who=self.who)
    def restore(self, d):
        d = d if isinstance(d, dict) else {}; self.who = d.get('who') if d.get('who') in SIZES else 'boy'; ok = self.game.load(d); self.begin(); self.changed.emit(); return ok
    def set_who(self, who): self.who = who if who in SIZES else 'boy'; self._forget(); self.changed.emit()
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font; self._forget()
    def _forget(self):
        if self.ready:
            self.makeCurrent()
            for t in list(self.lab.values())+list(self.cards.values()): self.g.DeleteTextures(1, byref(c_uint(t[0])))
            self.doneCurrent()
        self.lab = {}; self.cards = {}
    def name(self, a): return self.words['steps'][a]['name']
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)

    # ---- the game ----
    def _after(self, secs, do): self.later.append((self.clock+secs, do))
    @property
    def busy(self): return not self.playing or self.review is not None or self.finished or self.waiting
    def lay(self, card):
        """A card was tapped."""
        s = self; g = s.game
        if s.busy or g.done or g.mode == 'find' or card in g.gone: return
        was = g.laid; ok, star = g.lay(card)
        if not ok: s.wrong = [card, 0.]; s.chimed.emit('nope'); s.tell(s.words['not_that_memory' if g.mode == 'memory' else 'not_that'], 5); s.changed.emit(); return
        s.look = 0.; s.wrong = None
        for k, i in enumerate(range(was, g.laid)): s.t0[i] = s.clock+k*.26; s._after(k*.26+.42, lambda i=i: (s.chimed.emit('stone'), s.bursts.append([(0, .3, -i*STONE), 0., 1])))
        wait = (g.laid-was-1)*.26+.7
        s.count = g.laid; s.deal = s.clock+.35; s.tell(s.words['right'].format(step=s.name(card)), 3); s.changed.emit()
        for r in range(1, g.n+1):
            last = max(i for i, q in enumerate(g.good) if q[1] == r and q[0] in RAKAT)
            if was <= last < g.laid: s._after(wait, lambda r=r: (s.chimed.emit('lamp'), s.bursts.append([(0, 2.6, -s._gate(r)*STONE), 0., 2])))
        if g.done: s._after(wait+.9, s._show)
    def point(self, i):
        """In 'Find the mistake', stone i was tapped."""
        s = self; g = s.game
        if s.busy or g.target != 'find': return
        kind, _, ok_, what = g.fault; bad = g.fault[1]; ok, star = g.point(i)
        if not ok: s.wrong = [i, 0.]; s.chimed.emit('nope'); s.tell(s.words['too_soon' if i < min(ok_) else 'too_far'], 5); s.changed.emit(); return
        at = next(k for k in range(len(bad)) if k >= len(g.good) or bad[k] != g.good[k]); s.waiting = True; s.mend = [kind, at, 0., bad]; s.seq = list(g.good); s.count = len(s.seq); s.wrong = None; s.walk = at-.3
        s.chimed.emit('found'); s._after(.7, lambda: s.chimed.emit('stone')); s.bursts.append([(0, 1.2, -at*STONE), 0., 2]); s.tell(s.words['found'], 6); s.changed.emit(); s.found.emit(kind, what[0], what[-1])
    def _show(self):
        """All done: walk the bridge from end to end, one step of the prayer at a time."""
        s = self; s.review = -1.6; s.shown = -1; s.look = 0.; s.tell(s.words['watch'], 3); s.changed.emit()
    def _showing(self, dt):
        s = self; s.review += dt/STEP_SECS; i = int(math.floor(s.review))
        if i != s.shown and 0 <= i < len(s.seq): s.shown = i; a, r = s.seq[i]; s.tell(s.name(a)+('' if a in ('takbir', 'salam') else '  ·  '+s.words['rakat'].format(n=r)), 3); s.chimed.emit('stone'); s.changed.emit()
        if s.review > len(s.seq)+.3: s.review = None; s.finished = True; s.shown = len(s.seq); s.tell(s.words['end'][s.game.mode], 10); s.chimed.emit('done'); s.bursts += [[(x, y, z-(len(s.seq)-.5)*STONE), -.3*k, 3] for k, (x, y, z) in enumerate(WORLD['tops']+[[0, 12, -19]])]; s.ended.emit(); s.changed.emit()
    def _gate(self, r):
        """Which stone the gateway of rakat r stands in front of."""
        return next((i for i, q in enumerate(self.seq) if q[1] == r), 0)-.5
    def _place(self, i):
        """How far along the bridge step i is, while a mended bridge closes up or makes room."""
        if not self.mend: return i
        kind, at, t, _ = self.mend; k = 1-ease(t/.8); return i+k*((-1 if i > at else 0) if kind == 'missing' else (1 if i >= at else 0) if kind == 'extra' else (1 if i == at else -1 if i == at+1 else 0))

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'salaah bridge: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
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
    def _drop(self):
        for t in list(self.lab.values())+list(self.cards.values()): self.g.DeleteTextures(1, byref(c_uint(t[0])))
        self.lab = {}; self.cards = {}
    def _aim(self):
        """Which stone to look at."""
        s = self; n = len(s.seq)
        if s.finished: return n+1.
        if s.review is not None: return max(-.6, min(n-.6, s.review-.2))
        if not s.playing: return (n-1)*(.5-.5*math.cos(s.clock/13))
        down = s.count-sum(1 for t in s.t0.values() if t > s.clock)                # not past the ones that are still to rise
        return max(-.8, min(n, s.walk if s.game.mode == 'find' else down-.75+s.look))
    def _sun(self):
        """How high the sun should be, in degrees. It goes down as the bridge grows, and has just set at the end."""
        s = self; g = s.game
        if s.finished: return -4.6
        if s.review is not None: return 5.-7.5*max(0., s.review/len(s.seq))
        return 15.-10.*(g.at/max(1, g.total)) if s.playing else 9.
    def step(self, dt):
        s = self; s.clock += dt
        for q in [q for q in s.later if q[0] <= s.clock]: s.later.remove(q); q[1]()
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 1.8]
        if s.wrong: s.wrong[1] += dt; s.wrong = s.wrong if s.wrong[1] < 1.5 else None
        if s.mend: s.mend[2] += dt
        if s.review is not None: s._showing(dt)
        if not s.press: s.look *= max(0., 1-dt*.9) if abs(s.look) < 30 else 1.
        k = 1-math.exp(-dt*(3.2 if s.review is None else 5)); s.cam += (s._aim()-s.cam)*k; s.up_ += (s._sun()-s.up_)*(1-math.exp(-dt*.9)); s.dip += (float(s.playing and s.game.mode != 'find' and not s.finished and s.review is None)-s.dip)*(1-math.exp(-dt*2.5)); s.fin += (float(s.finished)-s.fin)*(1-math.exp(-dt*1.1))

    # ---- touch (Qt turns single touches into mouse events) ----
    def _ndc(self, e): return e.position().x()/self.width()*2-1, 1-e.position().y()/self.height()*2
    def mousePressEvent(self, e): s = self; s.press = (e.position().x(), e.position().y(), s.walk, s.look); s.far = 0
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        dx, dy = e.position().x()-s.press[0], e.position().y()-s.press[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far <= TAP_SLOP or s.busy: return
        d = -dx/s.width()*SWIPE
        if s.game.mode == 'find': s.walk = max(-.8, min(len(s.seq)-.4, s.press[2]+d))
        else: s.look = max(-s.count-.2, min(2., s.press[3]+d))
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        s.press = None
        if s.far <= TAP_SLOP and s.ready: s.tap(*s._ndc(e))
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def _slots(self):
        """The cards along the bottom: (name, middle x, middle y, width, height), in screen pixels from the middle of the bottom edge."""
        s = self; l = s.game.options() if not s.busy else []; h = s.ph*.27; w = min(h*.86, s.pw*.96/max(1, len(l))/1.08); return [(a, (i-(len(l)-1)/2)*w*1.08, 18+h/2, w, h) for i, a in enumerate(l)]
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60)); x, y = X*s.pw/2, (Y+1)*s.ph/2
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.waiting: return s.carry_on() if s.mend[2] > .8 else None
        if s.busy: return
        for a, cx, cy, w, h in s._slots():
            if abs(x-cx) < w*.54 and abs(y-cy) < h*.55: return s.lay(a)
        if s.game.mode != 'find': return
        if y < s.ph*.16 and abs(X) > .72: s.walk = max(-.8, min(len(s.seq)-.4, s.walk+math.copysign(2., X))); return
        i = s.under(X, Y)
        if i is not None: s.point(i)
    def under(self, X, Y):
        """Which stone is under the finger."""
        s = self; s.matrix(); best = None
        for i in range(len(s.seq)):
            w, h = SIZES[s.who][s.seq[i][0]]; a = s.screen((0, h*TALL/2, -i*STONE))
            if not a: continue
            x, y, z = a; wide = max(.55, w*TALL*.5)*s.foc/z/s.asp; tall = max(.6, h*TALL*.62)*s.foc/z; d = max(abs(X-x)/wide, abs(Y-y)/tall)
            if d < 1 and (best is None or d < best[0]): best = (d, i)
        return best and best[1]
    def screen(s, p):
        v = [p[i]-s.eye[i] for i in range(3)]; f = sum(v[i]*s.fwd[i] for i in range(3))
        return (sum(v[i]*s.right[i] for i in range(3))/f*s.foc/s.asp, sum(v[i]*s.up[i] for i in range(3))/f*s.foc, f) if f > .5 else None

    # ---- set-up ----
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's'])
        with open(os.path.join(DATA, 'world.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}; s.cards = {}; s.figs = {}
        s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in WORLD['tex'].items()}
        w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True); s.ready = True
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
    def figure(s, a):
        if (s.who, a) not in s.figs: s.figs[s.who, a] = s.upload(QtGui.QImage(os.path.join(FIGURES, s.who, a+'.png')), False)
        return s.figs[s.who, a]
    def card(s, a, w, h):
        """One card to choose: the picture and its name. Painted once, then kept."""
        w, h = int(w), int(h)
        if (a, w) not in s.cards:
            im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform); C = QtGui.QColor; e = max(3, h//70)
            q.setPen(QtGui.QPen(C('#d99a2b'), e)); q.setBrush(C('#fdf8ec')); q.drawRoundedRect(QtCore.QRectF(e/2, e/2, w-e, h-e), h*.08, h*.08); pic = QtGui.QImage(os.path.join(FIGURES, s.who, a+'.png')); th = h*.27; bw, bh = w-h*.12, h-th-h*.07; k = min(bw/pic.width(), bh/pic.height()); pw, ph = pic.width()*k, pic.height()*k
            q.drawImage(QtCore.QRectF((w-pw)/2, h*.045+(bh-ph)/2, pw, ph), pic); f = QtGui.QFont(s.font); f.setWeight(QtGui.QFont.Weight.DemiBold); px = int(h*.095); box = QtCore.QRect(int(h*.05), int(h-th-h*.01), int(w-h*.1), int(th-h*.02))
            while px > 9:
                f.setPixelSize(px); q.setFont(f); b = q.fontMetrics().boundingRect(box, WRAPPED, s.name(a))
                if b.width() <= box.width() and b.height() <= box.height(): break
                px -= 1
            q.setPen(C('#20463f')); q.drawText(box, WRAPPED, s.name(a)); q.end(); s.cards[a, w] = (s.upload(im, False, False), w, h)
        return s.cards[a, w]

    # ---- drawing ----
    def matrix(s):
        k = ease(s.fin); n = len(s.seq); z = -s.cam*STONE; j = s.dip; a = (SIDE[0]+.9*j, SIDE[1]+1.5*j, z+SIDE[2]+.9*j); b = (13.5, 5.2, -(n-1.5)*STONE+9); s.eye = tuple(a[i]+(b[i]-a[i])*k for i in range(3))
        yaw = (47.+(25.-47.)*k)*RAD; q = -9.-12.*j; pit = (q+(5.-q)*k)*RAD; asp = s.pw/s.ph; f = 1/math.tan((27.+3*k)*RAD); q, r = .3, 420; s.asp, s.foc = asp, f; P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+q)/(q-r), -1, 0, 0, 2*r*q/(q-r), 0]
        cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pit), math.sin(pit); s.right = (cy, 0, -sy); s.up = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        d = lambda q: sum(q[i]*s.eye[i] for i in range(3)); s.vp = mul(P, V+[-d(s.right), -d(s.up), d(s.fwd), 1]); s.rot = mul(P, V+[0, 0, 0, 1]); return s.vp
    def draw(s):
        g = s.g; vp = s.matrix(); up = s.up_; L = towards(up, SUNSET); c = sky_at(up, 0.); w = s.clock; game = s.game; n = len(s.seq); find = s.playing and game.mode == 'find'
        r_ = math.hypot(L[0], L[2]) or 1; Y = (L[0]/r_, L[2]/r_); sunlit = ease((up+.4)/2.2); dusk = ease((3-up)/7); S = tuple(v*sunlit for v in c['S']); A = tuple(v*1.12 for v in c['A']); B = tuple(A[i]*(.62, .60, .58)[i]+S[i]*.1 for i in range(3))
        g.BindFramebuffer(FB, s.defaultFramebufferObject()); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(*c['H'], 1); g.Clear(0x4500); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2)
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(k):
            g.BindBuffer(ARR, s.vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); arrays(4)
        for k, v in (('L', L), ('S', S), ('A', A), ('B', B), ('H', c['H']), ('G', c['G'])): g.Uniform3f(u[k], *v)
        g.Uniform2f(u['y'], *Y); warm = [.30+.70*dusk, .36+.46*dusk, .42+.06*dusk]; sea = [(c['Z'][i]*.62+c['H'][i]*.30)*(.62, .84, .88)[i] for i in range(3)]; state = ['', None]
        looks = {0: (1, 1, 1, 0), 1: (0, 0, 0, 0), 2: (*warm, 1), 3: (*sea, 1), 4: (*warm, 1), 5: (1., .86, .52, 1)}
        def part(name, x=0., y=0., z=0., blend=0, lit=False):
            m = list(vp)
            for i in range(4): m[12+i] = vp[i]*x+vp[4+i]*y+vp[8+i]*z+vp[12+i]
            mat(u['m'], m); g.Uniform3f(u['e'], s.eye[0]-x, s.eye[1]-y, s.eye[2]-z)
            for q in WORLD['parts'][name]:
                if q['blend'] != blend: continue
                l = 5 if lit and q['lit'] == 4 else q['lit']
                if l != state[1]: state[1] = l; g.Uniform4f(u['w'], *looks[l])
                if q['tx'] != state[0] or state[0] == '': state[0] = q['tx']; g.BindTexture(TEX2D, s.tex[q['tx']])
                g.DrawArrays(4, q['first'], q['n'])
        end = -(max(s._place(n-1), 0)+.5)*STONE if s.mend else -(n-.5)*STONE; near, far = int(s.cam)-4, n
        part('W'); part('Q', 0, 0, STONE*.5); part('I', 0, 0, end)
        stones = []                                                                   # (how far along, height, what to stand on it, how solid)
        for i in range(n):
            if i < near: continue
            t = 9. if i not in s.t0 else (w-s.t0[i])/.55
            if i >= s.count: part('pier', 0, 0, -i*STONE); continue
            if s.mend and i == s.mend[1] and s.mend[0] == 'missing': t = (s.mend[2]-.35)/.55
            rise = 1-(1-max(0., min(1., t)))**3; stones.append((s._place(i), -3.4*(1-rise), s.seq[i][0], 1.))
        if s.mend and s.mend[0] == 'extra' and s.mend[2] < 1.: a = s.mend[2]; stones.append((s.mend[1], -4*a*a, s.mend[3][s.mend[1]][0], max(0., 1-a*1.4)))
        if s.wrong and not find and s.playing: t = s.wrong[1]; h = -3.4*(1-ease(t/.45)*(1-ease((t-.85)/.6))*.86); stones.append((s.count, h, s.wrong[0] if s.wrong[0] != 'rakat' else 'qiyam', .85))
        for z, y, a, k in stones: part('stone', 0, y, -z*STONE)
        gates = []
        for r in range(1, (s.seq[-1][1] if n else 0)+1):
            i = s._gate(r); full = not s.playing or s.finished or s.review is not None or game.rakat_done(r)
            if s.playing and game.mode == 'memory' and i > s.count and s.review is None and not s.finished: continue            # it would give the answer away
            z = -(s._place(math.ceil(i))-.5)*STONE; gates.append((r, z, full)); part('arch', 0, 0, z, lit=full)
        pavs = [(s._place(i), y) for i, y in ((round(q[0]), q[1]) for q in stones if q[2] == 'tashahhud' and q[3] == 1.)]
        for z, y in pavs: part('pav', 0, y*2.2, -z*STONE, lit=True)
        # the sky, behind everything
        p, q = s.sky; g.UseProgram(p); arrays(1); mat(q['m'], s.rot); g.CullFace(0x0404); g.DepthMask(0)
        for k in 'HGZ': g.Uniform3f(q[k], *c[k])
        g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], c['h']); g.DrawArrays(4, *WORLD['things']['sky']); g.Enable(0x0BE2); p, q = s.dome; g.UseProgram(p); arrays(2); g.Uniform1i(q['s'], 0)
        g.BlendFunc(0x0302, 0x0303); tint = [min(1, .25*c['Z'][i]+.35*c['H'][i]+.5*c['G'][i]) for i in range(3)]; t = w*.0012; mat(q['m'], mul(s.rot, [math.cos(t), 0, -math.sin(t), 0, 0, 1, 0, 0, math.sin(t), 0, math.cos(t), 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *tint, .85); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, *WORLD['things']['sky']); g.CullFace(0x0405)
        # ripples on the water, two layers sliding over each other
        g.BindTexture(TEX2D, s.tex['ripple']); lightest = [min(1, c['G'][i]*.6+c['H'][i]*.5) for i in range(3)]
        for vx, vz, k in ((.42, .16, .34), (-.25, .33, .22)): m = list(vp); x, z = (w*vx) % 14, round(-s.cam*STONE/14)*14+(w*vz) % 14; m[12:16] = [vp[i]*x+vp[4+i]*-1.52+vp[8+i]*z+vp[12+i] for i in range(4)]; mat(q['m'], m); g.Uniform4f(q['k'], *lightest, k); g.DrawArrays(4, *WORLD['things']['ripple'])
        # glows, figures and signs
        for i in (1, 2, 3): g.DisableVertexAttribArray(i)
        p, q = s.spr; g.UseProgram(p); mat(q['m'], vp); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in s.right)); g.Uniform3f(q['h'], *(v*b for v in s.up)); g.DrawArrays(5, 0, 4)
        def lay(o, r, h): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r); g.Uniform3f(q['h'], *h); g.DrawArrays(5, 0, 4)
        def glow(o, a, col, k): g.Uniform4f(q['k'], *col, k); bill(o, a)
        LAMP = (1, .80, .46); low = (1-ease(up/12))*2.6; T = towards(up-low, SUNSET); sun = tuple(s.eye[i]+T[i]*190 for i in range(3)); hot = ease((up+3.2)/3); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); red = ease(up/14); col = (1, .62+.36*red, .28+.56*red)
        if hot > 0:
            g.Uniform4f(q['k'], *col, hot*.42); bill(sun, 120); g.Uniform4f(q['k'], *col, hot*.72*ease((up+1)/1.1)); bill(sun, 40)
            if up > -.9: lift = ease(up/8); g.Uniform4f(q['k'], 1, .93+.07*lift, .74+.24*lift, 1); g.BindTexture(TEX2D, s.disc()); g.BlendFunc(0x0302, 0x0303); bill(sun, 13); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            m = 118; g.Uniform4f(q['k'], *col, .5*hot); lay((s.eye[0]+Y[0]*m, -1.5, s.eye[2]+Y[1]*m), (-Y[1]*20, 0, Y[0]*20), (Y[0]*170, 0, Y[1]*170))       # its path on the sea
        # the child on each stone, the furthest first
        g.BlendFunc(0x0302, 0x0303); shade = [min(1, .62+.30*A[i]/A[2]*.9+.35*S[i]) for i in range(3)]; flatright = (s.right[0], 0, s.right[2]); size = SIZES[s.who]; now = s.review if s.review is not None else None
        for z, y, a, k in sorted(stones, key=lambda q: -q[0]):
            i = round(z); W_, H_ = (v*TALL for v in size[a]); pop = 1.
            if s.playing and i in s.t0 and s.t0[i] <= w: t = (w-s.t0[i]-.25)/.4; pop = max(0., min(1., t))*(1+.35*max(0., 1-t)*math.sin(min(1., max(0, t))*3.14))
            if pop <= 0: continue
            on = now is not None and s.shown == i
            if on: g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); glow((0, H_*.5, -z*STONE), 4.2, (1, .86, .5), .8); g.BlendFunc(0x0302, 0x0303); pop *= 1.10
            if y > -.6: g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(q['k'], .16, .12, .16, .42*k*pop); lay((-.1, .06, -z*STONE), (flatright[0]*W_*1.3, 0, flatright[2]*W_*1.3), (.5, 0, -.9))
            dim = .55 if now is not None and i > s.shown else 1.; g.BindTexture(TEX2D, s.figure(a)); g.Uniform4f(q['k'], *(v*(.75+.25*dim) for v in shade), k); jig = .12*math.sin(s.wrong[1]*30)*max(0, 1-s.wrong[1]/.6) if find and s.wrong and s.wrong[0] == i else 0
            lay((jig, y+H_*pop/2+.05, -z*STONE+.1), tuple(v*W_*pop for v in flatright), (0, H_*pop, 0))
        # where the next stone goes
        if s.playing and not s.busy and not find and not game.done and not s.wrong:
            g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); k = .5+.25*math.sin(w*3.2)
            for i in range(s.count, s.count+(6 if game.target == 'rakat' and False else 1)): glow((0, -.2, -i*STONE), 3.4, (1, .84, .45), k); glow((0, .1, -i*STONE), 1.2, (1, .95, .8), k)
        # lamps
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        for r, z, full in gates:
            if full: [glow((e*1.2, 2.54, z), 1.9, LAMP, .5+.35*dusk) for e in (-1, 1)]
        for z, y in pavs: [glow((e*1.5, 2.62+y*2.2, -z*STONE), 1.5, LAMP, .4+.35*dusk) for e in (-1, 1)]
        if dusk > .02:
            for x, y, z, a in WORLD['lamps']: glow((x, y, z+end), a, LAMP, .62*dusk)
        if s.fin > .02:
            for x, y, z in WORLD['tops']: glow((x, y, z+end+.8), 7.5, (1, .86, .5), .9*s.fin)
            glow((0, 3.4, end-12.6), 9, (1, .80, .42), .5*s.fin); glow((0, 9.5, end-13), 22, (1, .78, .42), .30*s.fin)
        g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex['star'])
        for o, t, big in s.bursts:
            if t < 0: continue
            for i in range(12): a = i*2.4; v = (1.3+.7*(i % 3))*big*.8; g.Uniform4f(q['k'], 1, 1, 1, max(0, 1-t/1.5)); bill((o[0]+math.cos(a)*v*t, o[1]+(1.8+.4*(i % 4))*t*big*.7-1.5*t*t, o[2]+math.sin(a)*v*t), .5*big**.5*(1-t/2.2))
        g.Uniform4f(q['k'], 1, 1, 1, .95)
        for r, z, full in gates:
            if z < s.eye[2]-3: t = s.text(s.words['rakat'].format(n=r), 40); g.BindTexture(TEX2D, t[0]); bill((0, 3.62, z), .5*t[1]/t[2], .5)
        # flat on the glass: the cards, buttons and words
        g.Disable(0x0B71); g.DepthMask(1); px = max(18, s.ph//40); p, q = s.rect; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.Uniform4f(q['k'], 1, 1, 1, 1)
        def put(t, x, y, k=1.): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(q['k'], 1, 1, 1, k); g.Uniform4f(q['q'], -1+36/s.pw*2 if x == -1 else 1-a-36/s.pw*2 if x == 1 else x-a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        top = 1-36/s.ph*2; come = ease((w-s.deal)/.35)
        if come > 0:
            for i, (a, x, y, cw, ch) in enumerate(s._slots()):
                t = s.card(a, cw, ch); jig = 14*math.sin(s.wrong[1]*34)*max(0, 1-s.wrong[1]/.6) if s.wrong and s.wrong[0] == a else 0; put(t, (x+jig)*2/s.pw, -1+(y+ch/2-(1-come)*ch*1.2)*2/s.ph, .34 if a in game.gone else 1.)
        if s.playing and not s.busy and not game.done: put(s.text(s.words['ask'][game.mode], int(px*1.25)), -1, top)
        if find and not s.busy: [put(t, x, -1+(24+2*t[2])/s.ph) for t, x in ((s.text('\u2039', px*2), -.86), (s.text('\u203a', px*2), .86))]
        put(s.text(s.words['close'], px), 1, top)
        if time.monotonic() < s.toast[1]: t = s.text(s.toast[0], int(px*1.15)); put(t, *((-1, top-(px*3.4)*2/s.ph) if s.playing else (0, -1+(60+2*t[2])/s.ph)))
        g.DisableVertexAttribArray(0)
    def disc(s):
        """A plain round disc for the sun."""
        if 'disc' not in s.tex: im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor('white')); q.drawEllipse(6, 6, 244, 244); q.end(); s.tex['disc'] = s.upload(im, False)
        return s.tex['disc']
