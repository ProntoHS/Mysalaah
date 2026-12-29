"""The Walk to the Mosque on the big screen: your home, the streets, the good deeds, the door of the mosque, and the town from above.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt the app is using (qt.py); by itself, PyQt6.
WalkView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the signals
listed in the class, and is told things through its methods. The rules are in game.py, the town in town.py, its shapes in build.py.
"""
import json, math, os, random, sys, time
import struct
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from importlib import import_module
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from ..looking import LOOK
from .game import Game, READY
from .town import S, SIZE, Town
from .build import Shapes, place, places
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow

EYE = 1.5                      # eye height in metres
PACE = 3.3                     # walking, metres a second. Calm: nobody runs to the mosque
REACH = 2.5                    # how close you must be to do something
TAP_SLOP = 16                  # a touch that moves less than this many pixels is a tap, not a drag
CALL = 170.                    # how long the mist lasts, in seconds, when there is no azaan to end it
RAD = math.pi/180
FONT = 'Sans Serif'; ARABIC_FONT = 'Noto Naskh Arabic'      # set these to the app's own fonts before opening the window
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
SUN = {'walk': (40., 322.), 'azaan': (24., 128.)}                       # the height of the sun and which way it is, clockwise from the back of the town
MIST = (.80, .83, .85)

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
 CheckFramebufferStatus=(U, U), DeleteBuffers=(None, I, P), StencilFunc=(None, U, I, U), StencilOp=(None, U, U, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte))

class GL: pass
TEX2D, ARR, FB, RB = 0x0DE1, 0x8892, 0x8D40, 0x8D41

# Light is worked out for every corner of every shape, each frame, from where the sun is, and from the lantern (z). Things far away fade into the colour of the sky behind them.
WORLD_V = b"""attribute vec3 p; attribute vec2 u; attribute vec4 c; attribute vec3 n; uniform mat4 m; uniform vec3 e, L, S, A, B, H, G; uniform vec2 y; uniform vec4 w, z; uniform vec3 q;
varying mediump vec2 t; varying lowp vec4 k; varying lowp vec4 f;
void main(){ gl_Position = m*vec4(p,1.0); t = u; vec3 l = mix(B, A, .5*n.y+.5) + S*max(dot(n,L),0.0); vec3 o = e-p; float a = dot(o,o); l += z.rgb*((.35+.65*max(dot(n,o)*inversesqrt(a+.01),0.0))/(1.0+z.a*a)); k = vec4(c.rgb*mix(pow(l, vec3(.4545)), w.rgb, w.a), c.a);
 vec3 d = p-e; float r = length(d.xz); float g = max(dot(d.xz, y)/max(r,.01)*.5+.5, 0.0); f = vec4(mix(H, G, g*g*g), clamp((r-q.x)/q.y, 0.0, q.z)); }"""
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
def unit(v): n = math.sqrt(sum(q*q for q in v)) or 1.; return tuple(q/n for q in v)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return sum(p*q for p, q in zip(a, b))
def turn_to(a): return math.atan2(math.sin(a), math.cos(a))
def about(a): c, n = math.cos(a), math.sin(a); return ((c, 0, -n), (0, 1, 0), (n, 0, c))       # a turn about the upright, as three directions

class WalkView(QOpenGLWindow):
    changed = Signal()                 # something in the game has changed: redraw the 7", save progress
    moved = Signal()                   # you have walked or turned: about 8 times a second, for the map
    cardOpened = Signal(str)           # show the card for one of READY or DEEDS
    called = Signal(bool)              # time for the azaan. True: all of it, False: the first line
    chimed = Signal(str)               # a one-off sound: 'pick', 'water', 'done', 'gate', 'nope', 'found' or 'end'
    ended = Signal()                   # through the door of the mosque: time for the last page
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped (the window hides itself first)

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game(); s.playing = False; s.ready = s.running = s.failed = False; s.lab = {}; s.far = 0; s.clock = 0.; s.shown = None; s.shapes = None; s.feet = None; s.idle = None; s.place = 'east'; s.pieces = None; s.said_at = 0.; s.said = None; s.begin()
        s.pw, s.ph, s.asp, s.foc = 1920, 1200, 1.6, 1.54; s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        """Where things stand on the screen at the start of a walk, or behind the menu."""
        s = self; g = s.game; s.path = []; s.turn = s.goal = s.ring = s.press = None; s.toast = ('', 0); s.manual = False; s.bursts = []; s.final = None; s.asking = False; s.going_in = None; s.fade = 0.; s.pit = 0.; s.bob = 0.; s.lead = None; s.wide = 1. if g.ready and s.playing else 0.; s.changing = {}; s.mdoor = 0.; s.seen_key = None; s.over = False; s.end_told = False
        s.mist = 1. if s.playing and g.mode == 'azaan' and g.left > 4 and not g.arrived else 0.; s.misty = s.mist > 0; s.call_left = CALL if s.misty else 0.; s.hear = 0.; s.x, s.z, s.yaw = g.x, g.z, g.yaw; s.up = -13.; s.next_tile = None
    def play(self, mode, where='east', rnd=random):
        """'walk', 'azaan' or 'fajr', and the town: a new walk. 'on': carry on with the one that was saved."""
        s = self
        if mode != 'on': s.game.new(mode, where, rnd)
        s.place = s.game.place
        s.playing = True; s.begin(); s.fade = 1.; g = s.game; s.tell(s.words['go_out'][g.mode] if g.out else s.words['go_home'], 9)
        if g.out and s.misty: s.called.emit(True)
        s.changed.emit()
    def show_place(self, where):
        """The town behind the menu."""
        if where in places() and where != self.place: self.place = where; self.update()
    def menu(self): self.playing = False; self.begin(); self.changed.emit()
    def halt(self): self.path = []; self.goal = self.ring = self.turn = None
    @property
    def walking(self): return bool(self.path)
    @property
    def town(self):
        """The town on the screen: the one you are walking in, or the one behind the menu."""
        if self.playing and self.game.town: return self.game.town
        if not self.idle or self.idle.place != self.place: self.idle = Town('small', 11, self.place)
        return self.idle
    def help(self):
        """'Show me' was tapped: look towards what is missing at home, or light the way for a while."""
        s = self; g = s.game; t = g.town
        if not s.playing or s.final is not None or s.asking or s.going_in is not None: return
        if not g.ready: k = min((k for k in READY if k not in g.taken), key=lambda k: math.dist(t.home[k][:2], (s.x, s.z))); s.halt(); s._face(t.home[k][0], .9, t.home[k][1]); g.helps += 1; s.tell(s.words['find'][k], 5)
        else:
            l = t.tiles(t.tile(s.x, s.z), t.door)[:7]; g.helps += 1; p = [t.at(q) for q in l]; p = [q for q in p if math.dist(q, (s.x, s.z)) > 1.5] or p[-1:]; s.lead = [p, 9.]; s.halt(); s._face(p[0][0], 1.2, p[0][1]) if len(p) < 2 or not t.clear((s.x, s.z), p[1]) else s._face(p[1][0], 1.2, p[1][1]); s.tell(s.words['this_way'], 5)
        s.changed.emit()
    def walk_to(self, x, z):
        """A place was tapped on the map."""
        s = self
        if s._free_to_go(): s.manual = False; s.turn = s.goal = None; s.path = s.town.route((s.x, s.z), (x, z), not s.game.ready); s.ring = (s.path[-1], s.clock) if s.path else None
    def azaan_over(self):
        """The azaan has finished, so the mist lifts."""
        if self.misty and self.game.out: self.call_left = min(self.call_left, .01)
    def progress(self): return self.game.dump()
    def restore(self, d):
        g = self.game; ok = g.load(d or {})
        if g.place not in places(): g.clear(); g.place = 'east'; ok = False            # a town that is not on this mat
        self.place = g.place; self.begin(); self.changed.emit(); return ok
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready: self.makeCurrent(); self._drop(); self.doneCurrent()
        self.lab = {}
    def _drop(self):
        for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
        self.lab = {}
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)

    # ---- the walk ----
    def _free_to_go(self): return self.playing and self.final is None and not self.asking and self.going_in is None and self.fade < .6
    def _face(self, x, y, z): dx, dz = x-self.x, z-self.z; self.turn = (math.atan2(-dx, -dz), max(-.7, min(.9, math.atan2(y-EYE, math.hypot(dx, dz)+.01))))
    def things(self):
        """What there is to do: (name, x, height to aim at, z, which way it faces)."""
        g = self.game; t = g.town
        if not (self.playing and t): return []
        if not g.ready: return [(k, *t.home[k][:1], {'wudu': 1., 'cap': 1.5, 'mat': .7}[k], *t.home[k][1:]) for k in READY if k not in g.taken]
        return [(k, x, {'salaam': 1., 'tap': .9, 'plant': .8}.get(k, .35), z, a) for k, (x, z, a) in t.deeds.items() if k not in g.done] if g.out else []
    def _act(self, k):
        s = self; g = s.game; t = g.town; s.halt()
        if k == 'door': return s._ask()
        x, z, a = (t.home if k in READY else t.deeds)[k]; s._face(x, .8, z)
        if k in READY:
            last = g.take(k); s.chimed.emit('water' if k == 'wudu' else 'pick'); s.bursts.append([(x, 1.2, z), 0., 1.]); s.cardOpened.emit(k)
            if last: s.wide = .001; s.tell(s.words['door_open'], 8); s.chimed.emit('gate')
            else: s.tell(s.words['took'][k], 5)
        elif g.do(k): s.changing[k] = 0.; s.chimed.emit('water' if k in ('cat', 'plant') else 'done'); s.bursts.append([(x, 1., z), 0., 1.]); s.tell(s.words.get('in_town', {}).get(t.place, {}).get(k, {}).get('did') or s.words['deeds'][k]['did'], 6); s.cardOpened.emit(k)
        s.changed.emit()
    def _go(self, k, x, z, a):
        """Walk up to something and do it, or do it at once from here."""
        s = self; s.manual = False; s.turn = None; q = (x+math.sin(a)*1.25, z+math.cos(a)*1.25); s.goal = k; s.path = s.town.route((s.x, s.z), q, not s.game.ready); s.ring = None
        if not s.path: s._act(k)
    def _ask(self):
        s = self
        if not s.asking: dx, dz = s.town.at(s.town.door); s.halt(); s._face(dx, 1.9, dz-S/2); s.asking = True; s.tell(s.words['which_foot'], 60); s.changed.emit()
    def foot(self, right):
        """At the door: which foot goes in first?"""
        s = self
        if not s.asking: return
        if not right: s.chimed.emit('nope'); s.tell(s.words['other_foot'], 60); return
        s.asking = False; s.going_in = 0.; s.toast = ('', 0); s.tell(s.words['bismillah'], 5); s.chimed.emit('gate'); s.game.arrive(); s.changed.emit()
    def _look(self):
        """What the azaan sounds like from here: louder when you face the way to go, and louder as you come near."""
        s = self; g = s.game; t = g.town; q = t.tile(s.x, s.z)
        if s.next_tile is None or s.next_tile[0] != q: l = t.tiles(q, t.door) if q in t.dist else [q]; s.next_tile = (q, t.at(l[min(2, len(l)-1)]) if len(l) > 1 else t.at(t.door))
        x, z = s.next_tile[1]; a = turn_to(math.atan2(s.x-x, s.z-z)-s.yaw); aim = ((1+math.cos(a))/2)**2.4; return (.10+.90*aim)*(.5+.5*g.share)

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'mosque walk: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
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
        s = self; g = s.game; s.clock += dt
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 1.6]
        for k in list(s.changing):
            s.changing[k] += dt
            if s.changing[k] > .7: del s.changing[k]
        if s.final is not None: return s._finale(dt)
        s.fade = max(0., s.fade-dt*1.4)
        if not s.playing: return
        if 0 < s.wide < 1: s.wide = min(1., s.wide+dt/1.6)
        if s.lead:
            s.lead[1] -= dt
            if s.lead[1] <= 0: s.lead = None
        x, z = s.x, s.z
        if s.going_in is not None:
            s._enter(dt)
            if s.final is not None: return
        elif s.path:
            s._move(dt)
            if s.path and not s.manual and math.dist(s.path[0], (s.x, s.z)) > .4: p = s.path[0]; s.yaw += turn_to(math.atan2(s.x-p[0], s.z-p[1])-s.yaw)*min(1, dt*3); s.pit += -s.pit*min(1, dt*2)
            if not s.path: k, s.goal, s.ring = s.goal, None, None; k and s._act(k)
        if s.turn and not s.path:
            k = min(1, dt*5); a = turn_to(s.turn[0]-s.yaw); b = s.turn[1]-s.pit; s.yaw += a*k; s.pit += b*k
            if abs(a)+abs(b) < .003: s.turn = None
        gone = math.dist((x, z), (s.x, s.z)); s.bob = s.bob+gone if gone else s.bob
        if s.going_in is None:
            what = g.move(s.x, s.z, s.yaw); t0 = time.perf_counter()
            while time.perf_counter()-t0 < .002 and s.town.think(g.last): pass
            if what == 'out': s.tell(s.words['go_out'][g.mode], 9); g.mode != 'fajr' and s.called.emit(g.mode == 'azaan'); s.changed.emit()
            elif what: s.changed.emit()
            if s.misty and g.out:
                s.call_left -= dt; s.hear = s._look()
                if s.call_left <= 0 or g.left <= 3: s.misty = False; s.tell(s.words['mist_lifts'], 6); s.changed.emit()
            if g.out and not s.asking and not s.goal and s.town.way.get(g.last) == 'plaza': dx, dz = s.town.at(s.town.door); (abs(s.x-dx) < 2.2 and s.z < dz+.6) and s._ask()
        if not s.misty: s.mist = max(0., s.mist-dt/6)
        if s.clock-s.said_at > .12:
            now = (round(s.x, 1), round(s.z, 1), round(s.yaw, 2), round(s.hear, 1))
            if now != s.said: s.said = now; s.said_at = s.clock; s.moved.emit()
    def _move(self, dt):
        s = self; go = dt*PACE
        while go > 0 and s.path:
            p = s.path[0]; d = math.dist(p, (s.x, s.z))
            if d <= go: s.x, s.z = p; go -= d; s.path.pop(0)
            else: s.x += (p[0]-s.x)/d*go; s.z += (p[1]-s.z)/d*go; go = 0
    def _enter(self, dt):
        """The doors open, and you go in."""
        s = self; dx, dz = s.town.at(s.town.door); s.going_in += dt; t = s.going_in; s.mdoor = ease(t/1.6); s.turn = None; s.yaw += turn_to(-s.yaw)*min(1, dt*4); s.pit += (.04-s.pit)*min(1, dt*3)
        if t > 1.1: k = min(1, dt*1.1); s.x += (dx-s.x)*min(1, dt*3); s.z = max(dz-S/2-.6, s.z-dt*1.7)
        if t > 2.6: s.fade = min(1., (t-2.6)/.9)
        if t > 3.6: s.going_in = None; s.final = 0.; s.fade = 1.; s.seen_key = None; s._prints(True)
    def _finale(self, dt):
        s = self; s.final += dt; s.fade = max(0., 1-s.final/1.2); s.mist = max(0., s.mist-dt/3)
        if s.final > 1.5 and not s.over: s.over = True; s.chimed.emit('end')
        if s.final > 7.5 and not s.end_told: s.end_told = True; s.tell(s.words['end'][s.game.mode], 14); s.ended.emit(); s.changed.emit()

    # ---- touch (Qt turns single touches into mouse events) ----
    def _ndc(self, e): return e.position().x()/self.width()*2-1, 1-e.position().y()/self.height()*2
    def mousePressEvent(self, e): self.press = (e.position().x(), e.position().y(), self.yaw, self.pit); self.far = 0
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        dx, dy = e.position().x()-s.press[0], e.position().y()-s.press[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far > TAP_SLOP and s._free_to_go(): k = LOOK.way*3.4/s.width(); s.turn = None; s.manual = True; s.yaw = s.press[2]+dx*k; s.pit = max(-1.0, min(1.2, s.press[3]+dy*k))
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        s.press = None
        if s.far <= TAP_SLOP and s.ready: s.tap(*s._ndc(e))
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def ray(s, X, Y): return [s.fwd[i]+s.right[i]*X*s.asp/s.foc+s.top[i]*Y/s.foc for i in range(3)]
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60)); g = s.game
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.asking: return s.foot(X > 0) if abs(X) < .75 and Y < .35 else None
        if not s._free_to_go(): return
        for x in (-1, 1):
            if abs(X-x) < .13 and abs(Y+.76) < .17:
                s.manual = True; s.turn = ((s.turn[0] if s.turn else s.yaw)-x*math.pi/4, 0.)
                if s.goal: s.path, s.goal, s.ring = [], None, None
                return
        if s.path: return s.halt()                             # a tap while walking means stop
        s.matrix(); best, bd = None, .09; W = s.town
        for k, x, y, z, a in s.things():
            v = (x-s.x, y-s.eye[1], z-s.z); d = dot(s.fwd, v)
            if d < .2 or d > 26 or not W.seen((s.x, s.z), (x, z)): continue
            r = math.hypot((dot(s.right, v)/d*s.foc/s.asp-X)*s.asp, dot(s.top, v)/d*s.foc-Y)/2-.55*s.foc/2/d
            if r < bd: best, bd = (k, x, z, a), r
        if best:
            if math.dist((s.x, s.z), best[1:3]) < REACH: return s._act(best[0])
            return s._go(*best)
        r = s.ray(X, Y); dx, dz = W.at(W.door)
        if g.out and W.way.get(W.tile(s.x, s.z)) in ('plaza', 'street') and s.z < dz+30 and r[2] < -.05:                       # the door of the mosque
            k = (dz-S/2-s.z)/r[2]; hx, hy = s.x+r[0]*k, s.eye[1]+r[1]*k
            if abs(hx-dx) < 2.4 and .2 < hy < 5.8 and W.seen((s.x, s.z), (dx, dz)): return s._go('door', dx, dz-.9, 0.)
        if r[1] > .12: return                                  # tapped the sky
        far = -s.eye[1]/r[1] if r[1] < -.02 else 42; h = math.hypot(r[0], r[2]) or 1; L = min(44, h*far); x, z = s.x, s.z; n = 1
        while n*.25 < L:                                       # stop at the first wall on the way
            a, b = s.x+r[0]/h*n*.25, s.z+r[2]/h*n*.25
            if W.tile(a, b) not in W.way or (not g.ready and W.way[W.tile(a, b)] != 'home'): break
            x, z = a, b; n += 1
        s.manual = False; s.turn = s.goal = None; s.path = W.route((s.x, s.z), (x, z), not g.ready); s.ring = (s.path[-1], s.clock) if s.path else None

    # ---- set-up ----
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w', b'z', b'q']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's']); s.star = s.prog(STAR_V, STAR_F, [b'p'], [b'm', b'z', b'k'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's']); s.vb = None; s.tv = None; s.shown = None; s.feet = None; s.pieces = None
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}; rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.2*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes()); s.tex = {}; s._settle()
        w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True); s.tex['foot'] = s.upload(s.sole(128), False); s.ready = True
    def _settle(s):
        """Put the pieces and the surfaces of this town on the graphics card, and take away those of the last one."""
        p = place(s.town.place)
        if s.pieces is p: return
        g = s.g; old = s.pieces; new = {k: s.upload(QtGui.QImage(p.picture(k)), rep) for k, rep in p.tex.items()}
        if old:
            g.DeleteBuffers(1, byref(c_uint(s.vb))); [g.DeleteTextures(1, byref(c_uint(s.tex.pop(k)))) for k in old.tex if k in s.tex]
        s.tex.update(new); s.vb = s.buf(p.raw); s.pieces = p; s.shown = None
    @staticmethod
    def sole(n, col='#ffffff'):
        """A left footprint: a bare foot, toes at the top."""
        im = QtGui.QImage(n, n, QtGui.QImage.Format.Format_ARGB32); c = QtGui.QColor(col); c.setAlpha(0); im.fill(c); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(col)); k = n/100; q.scale(k, k); P = QtCore.QPointF
        p = QtGui.QPainterPath(P(50, 96)); p.cubicTo(30, 96, 34, 74, 34, 66); p.cubicTo(34, 54, 24, 48, 26, 36); p.cubicTo(28, 25, 46, 22, 60, 25); p.cubicTo(76, 28, 74, 44, 70, 54); p.cubicTo(66, 64, 68, 72, 67, 80); p.cubicTo(66, 92, 60, 96, 50, 96); q.drawPath(p)
        for x, y, r in ((66, 14, 8.5), (51, 11, 6.4), (39, 13, 5.6), (30, 19, 5), (23, 27, 4.4)): q.drawEllipse(P(x, y), r, r*1.15)
        q.end(); return im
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
    def disc(s):
        """A plain round disc for the sun."""
        if 'disc' not in s.tex: im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor('white')); q.drawEllipse(6, 6, 244, 244); q.end(); s.tex['disc'] = s.upload(im, False)
        return s.tex['disc']
    def _town(s):
        """Make sure the shapes on the graphics card are those of the town we are in."""
        t = s.town; key = (t.place, t.size, t.seed, s.game.mode if s.playing else 'walk')
        if s.shown == key: return
        s._settle()
        mode = key[3]; s.sun_up, s.sun_way = SUN.get(mode, (0., 100.)); sun = towards(s.sun_up, s.sun_way) if mode == 'walk' else None; s.shapes = Shapes(t, sun); g = s.g
        if s.tv: g.DeleteBuffers(1, byref(c_uint(s.tv)))
        s.tv = s.buf(s.shapes.raw.tobytes()); s.shapes.raw = None; s.shown = key; s.seen_key = None; s.last = time.perf_counter()
        r = random.Random(t.seed); out, high = t.look['lamps']; s.lamps = [(x+math.sin(a)*out, high, z+math.cos(a)*out) for x, z, a in t.lamps]+[(x, t.look['posts'], z) for x, z in s.shapes.posts]; x, z = t.at(t.door); s.tower = (x+13.4, z-S/2-1.5); s.mosque = (x, z-S/2)
    def _prints(s, big=False):
        """All the footprints, as one shape. big: as they are seen from above the town."""
        l = s.game.trail; f = array('f'); w = 1.5 if big else .17
        for i, (x, z) in enumerate(l):
            a, b = l[max(0, i-1)], l[min(len(l)-1, i+1)]; dx, dz = b[0]-a[0], b[1]-a[1]; n = math.hypot(dx, dz) or 1; dx, dz = dx/n, dz/n; e = 1 if i % 2 else -1; off = .13 if not big else .55; x, z = x-dz*e*off, z+dx*e*off; u = (0., 1.) if e < 0 else (1., 0.); y = .03 if not big else .5
            q = [(x+dz*w-dx*w, y, z-dx*w-dz*w, u[0], 0.), (x-dz*w-dx*w, y, z+dx*w-dz*w, u[1], 0.), (x-dz*w+dx*w, y, z+dx*w+dz*w, u[1], 1.), (x+dz*w+dx*w, y, z-dx*w+dz*w, u[0], 1.)]
            for j in (0, 1, 2, 0, 2, 3): f.extend(q[j])
        if s.feet: s.g.DeleteBuffers(1, byref(c_uint(s.feet[0])))
        s.feet = (s.buf(f.tobytes()) if l else 0, len(l), big)

    # ---- drawing ----
    def matrix(s):
        asp = s.pw/s.ph; t = s.town; E = t.N*S; half = 33.
        if not s.playing or s.final is not None:                                   # above the town
            u = s.final if s.final is not None else 60.; mid = (0., 0., (t.N-3.5)*S/2); a = (.30*math.sin(s.clock*.07) if not s.playing else .10*math.sin(u*.16)); k = 1.-.10*ease(u/9); d = (E*.90+27)*k; s.eye = (mid[0]+d*.86*math.sin(a), d*.76, mid[2]+d*.86*math.cos(a)); s.fwd = unit([m-e for m, e in zip((mid[0], 0, mid[2]-1), s.eye)]); s.right = unit(cross(s.fwd, (0, 1, 0))); s.top = cross(s.right, s.fwd); n, r = 2., 480.
        else:
            cy, sy, cp, sp = math.cos(s.yaw), math.sin(s.yaw), math.cos(s.pit), math.sin(s.pit); s.right = (cy, 0., -sy); s.top = (sy*sp, cp, cy*sp); s.fwd = (-sy*cp, sp, -cy*cp); s.eye = (s.x, EYE+.028*math.sin(s.bob*2*math.pi/1.44), s.z); n, r = .12, 420.
        f = 1/math.tan(half*RAD); s.asp, s.foc = asp, f; P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]; V = []
        for c in range(3): V += [s.right[c], s.top[c], -s.fwd[c], 0]
        s.vp = mul(P, V+[-dot(s.eye, s.right), -dot(s.eye, s.top), dot(s.eye, s.fwd), 1]); s.rot = mul(P, V+[0, 0, 0, 1]); return s.vp
    def _inside(s, lo, hi, planes=None): return all(sum(p[i]*(hi[i] if p[i] > 0 else lo[i]) for i in range(3)) > d for p, d in planes or s.planes)
    def _visible(s):
        """The parts of the town in view from here, worked out again only when you move or turn: (surface, light, first, how many)."""
        above = not s.playing or s.final is not None; key = (above, *(round(v, 2) for v in s.eye), *(round(v, 3) for v in s.fwd), s.asp, s.mist > .5, s.wide > 0)
        if key != s.seen_key:
            s.seen_key = key; a, b = s.foc/s.asp, s.foc; pl = [[s.fwd[i]+k*v[i]*m for i in range(3)] for v, m in ((s.right, a), (s.top, b)) for k in (1, -1)]; s.planes = [(p, dot(p, s.eye)) for p in pl]; t = s.town; q = t.tile(s.eye[0], s.eye[2]); see, tops = (None, None) if above else t.views(q) if q in t.way else (set(t.way), set(t.house)); reach = 34 if s.mist > .5 else 400; l = []; s.sight = see
            room, slot = None, ()                                                # in a room: with the door shut or out of view there is nothing else to draw, and otherwise only what is seen through the doorway
            if not above and t.look['room'] and t.way.get(q) == 'home':
                x, z = t.at(t.gate); z -= S/2; room = {k for k, w in t.way.items() if w == 'home'}
                if s.wide and s._inside((x-1.2, 0., z-.6), (x+1.2, 3.6, z+.6)):
                    ex, ez = s.eye[0], s.eye[2]; slot = [(p, dot(p, s.eye)) for p in ((ez-z, 0., x-1.-ex), (z-ez, 0., ex-x-1.))] if ez-z > .5 else [((0., 1., 0.), -99.)]
            for name, (lo, hi, parts) in s.shapes.chunks.items():
                if room and (name[0] not in ('t', 's') or name[1] not in room) and not (slot and (name[0] == 'all' or s._inside(lo, hi, slot))): continue
                d = math.dist(((lo[0]+hi[0])/2, (lo[2]+hi[2])/2), (s.eye[0], s.eye[2]))-(hi[0]-lo[0]+hi[2]-lo[2])/3
                if name[0] in 'ts' and (above or name[1] not in see) or name[0] == 's' and d > 27 or name[0] == 'y' and not above and name[1] not in tops or name[0] == 'u' and (above or name[1] not in see and d > 30) or name[0] != 'all' and d > reach: continue
                if name[0] == 'all' or s._inside(lo, hi): l += parts
            l.sort(key=lambda p: (p[1], p[0])); s.seen = l
        return s.seen
    def draw(s):
        s._town(); g = s.g; vp = s.matrix(); w = s.clock; game = s.game; mode = game.mode if s.playing else 'walk'; t = s.town; above = not s.playing or s.final is not None
        if s.playing and s.final is None and game.steps and (not s.feet or s.feet[1] != game.steps or s.feet[2]): s._prints()
        if s.playing and mode == 'fajr': up, way = -13.+10.4*game.share if s.final is None else -2.6+2.2*ease((s.final-2)/7), 200.; s.up = up if s.final is not None else s.up+(up-s.up)*.04; up = s.up
        else: up, way = s.sun_up, s.sun_way; s.up = up
        L = towards(max(up, -2.), way); c = dict(sky_at(up, 1. if mode != 'walk' else 0.)); m = ease(s.mist)
        haze = s.pieces.look['haze']                                             # how soft and cloudy the sky of this town is
        if haze: gray = sum(c['Z'])/3; pale = lambda v, to, q: tuple(a+(b-a)*haze*q for a, b in zip(v, to)); c['Z'] = pale(c['Z'], (gray*.98, gray*1.08, gray*1.2), .8); c['H'] = pale(c['H'], [sum(c['H'])/3]*3, .45)
        for k in 'HGZ': c[k] = tuple(a+(b-a)*m*(.97 if k != 'Z' else .9) for a, b in zip(c[k], MIST))
        n = math.hypot(L[0], L[2]) or 1; Y = (L[0]/n, L[2]/n); night = c['stars']*(1-m); dusk = ease((3-up)/8); lit = ease((up+.4)/2.2)*(1-.85*m); Sun = tuple(v*lit*s.pieces.look['sun'] for v in c['S']); dim = 1. if mode != 'fajr' or above or not s.playing else .34+.66*ease((up+13.)/11); A = tuple((v*(1+.3*night*(dim > .99))+.10*m)*dim for v in c['A']); B = tuple(A[i]*(.66, .61, .56)[i]+Sun[i]*.12 for i in range(3)); glow = max(dusk, 0.)
        g.BindFramebuffer(FB, s.defaultFramebufferObject()); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(.02, .035, .10, 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2)
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(vb, k):
            g.BindBuffer(ARR, vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0)
        for k, v in (('S', Sun), ('A', A), ('B', B), ('H', c['H']), ('G', c['G'])): g.Uniform3f(u[k], *v)
        lamp = (0., 0., 0., 1.) if mode != 'fajr' or above or not game.out else tuple(v*max(0., min(1., (-up-1.)/7)) for v in (1.75, 1.18, .62))+(.055,)
        g.Uniform2f(u['y'], *Y); g.Uniform4f(u['z'], *lamp); g.Uniform3f(u['q'], *((45., 240., .8) if m <= 0 else (45+(4-45)*m, 240+(20-240)*m, .8+.2*m)) if not above else (150., 500., .6)); warm = [.32+.68*dusk, .38+.44*dusk, .44+.04*dusk]; sea = [(c['Z'][i]*.55+c['H'][i]*.30)*(.70, .92, .95)[i] for i in range(3)]; looks = {0: (0, 0, 0, 0) if dusk < .1 else (*(1-.45*dusk*(1-night*.2) for _ in range(3)), .0), 1: (0, 0, 0, 0), 2: (*warm, 1), 3: (*sea, 1), 4: (1, .86, .52, 1) if glow > .3 else (.86, .82, .70, 1), 5: (1, .90, .62, 1)}
        # the town, which stands where it was built
        arrays(s.tv, 4); mat(u['m'], vp); g.Uniform3f(u['e'], *s.eye); g.Uniform3f(u['L'], *L); now = tx = None; s.count = 0
        for q in s._visible():
            if q[1] != now: now = q[1]; g.Uniform4f(u['w'], *looks[now])
            if q[0] != tx: tx = q[0]; g.BindTexture(TEX2D, s.tex[tx])
            g.DrawArrays(4, q[3], q[4]); s.count += q[4]//3
        # everything that moves or changes
        arrays(s.vb, 4); state = [None]
        def part(name, x, y, z, turn=((1, 0, 0), (0, 1, 0), (0, 0, 1)), size=1.):
            X, Y_, Z = turn; at = (x, y, z); mat(u['m'], mul(vp, [*(v*size for v in X), 0, *(v*size for v in Y_), 0, *(v*size for v in Z), 0, *at, 1])); e = [s.eye[i]-at[i] for i in range(3)]; g.Uniform3f(u['e'], dot(e, X)/size, dot(e, Y_)/size, dot(e, Z)/size); g.Uniform3f(u['L'], dot(L, X), dot(L, Y_), dot(L, Z))
            for tx, lit, blend, first, n in s.pieces.parts[name][0]:
                if lit != state[0]: state[0] = lit; g.Uniform4f(u['w'], *looks[lit])
                g.BindTexture(TEX2D, s.tex[tx]); g.DrawArrays(4, first, n); s.count += n//3
        near = lambda x, z, r, d=60: math.dist((x, z), (s.eye[0], s.eye[2])) < d and s._inside((x-r, 0, z-r), (x+r, 3, z+r))
        x, z = s.mosque
        if above or m < .5 or math.dist((x, z), (s.x, s.z)) < 45:
            if s._inside((x-15, 0, z-22), (x+15, 18, z)): part('mosque', x, 0, z); part('inside', x, 0, z+.13) if s.mdoor > 0 or above else None; q = 1.35*s.mdoor; part('mdoorL', x-1.8, 0, z+.2, about(q)); part('mdoorR', x+1.8, 0, z+.2, about(-q))
        if m < .7: part('minaret', s.tower[0], 0, s.tower[1])
        if m < .5: part('far', 0, 0, t.N*S/2)
        gx, gz = t.at(t.gate); gz -= S/2; q = 1.75*ease(s.wide) if s.playing else 0.
        if near(gx, gz, 2) or above: part('leafL', gx-.95, 0, gz, about(q)); part('leafR', gx+.95, 0, gz, about(-q))
        if s.playing or above:
            for k, (x, z, a) in t.home.items():
                if near(x, z, 1, 24) or above: part(k+('1' if s.playing and k in game.taken else '0'), x, 0, z, about(a))
            for k, (x, z, a) in t.deeds.items():
                if near(x, z, 1.5, 55) and (above or s.sight is None or t.tile(x, z) in s.sight):
                    done = s.playing and k in game.done; j = s.changing.get(k); part(k+('1' if done else '0'), x, 0, z, about(a), 1. if j is None else .82+.18*ease(j/.5))
        # the sky, behind everything
        p, q = s.sky; g.UseProgram(p); arrays(s.vb, 1); mat(q['m'], s.rot); g.CullFace(0x0404); g.DepthMask(0)
        for k in 'HGZ': g.Uniform3f(q[k], *c[k])
        g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], c['h']); g.DrawArrays(4, *s.pieces.sky); g.Enable(0x0BE2)
        if night > .01: p, q = s.star; g.UseProgram(p); a = w*.004; ca, sa = math.cos(a), math.sin(a); mat(q['m'], mul(s.rot, [ca, .5*sa, .866*sa, 0, 0, .866, -.5, 0, -sa, .5*ca, .866*ca, 0, 0, 0, 0, 1])); g.BlendFunc(0x0302, 1); g.Uniform1f(q['k'], night); g.Uniform1f(q['z'], s.ph/700); g.BindBuffer(ARR, s.dots); g.VertexAttribPointer(0, 4, 0x1406, 0, 0, None); g.DrawArrays(0, 0, 1100)
        if m < .9: p, q = s.dome; g.UseProgram(p); arrays(s.vb, 2); g.Uniform1i(q['s'], 0); g.BlendFunc(0x0302, 0x0303); k = [min(1, .25*c['Z'][i]+.35*c['H'][i]+.5*c['G'][i]) for i in range(3)]; a = w*.0012; mat(q['m'], mul(s.rot, [math.cos(a), 0, -math.sin(a), 0, 0, 1, 0, 0, math.sin(a), 0, math.cos(a), 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *k, (.85-.6*night)*(1-m)); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, *s.pieces.sky)
        g.CullFace(0x0405); g.Disable(0x0B44)
        # footprints
        if s.feet and s.feet[1] and s.playing and s.feet[2] == above:
            p, q = s.dome; g.UseProgram(p); g.BindBuffer(ARR, s.feet[0]); [g.DisableVertexAttribArray(i) for i in (2, 3)]; g.EnableVertexAttribArray(0); g.EnableVertexAttribArray(1); g.VertexAttribPointer(0, 3, 0x1406, 0, 20, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 20, 12); g.Uniform1i(q['s'], 0); mat(q['m'], vp); g.BindTexture(TEX2D, s.tex['foot'])
            if above: many = int(s.feet[1]*min(1., max(0., (s.final-1.6)/5.4))); g.Disable(0x0B71); g.BlendFunc(0x0302, 0x0303); g.Uniform4f(q['k'], 1, .80, .22, 1.); g.DrawArrays(4, 0, many*6); g.BlendFunc(0x0302, 1); g.Uniform4f(q['k'], 1, .85, .45, .35+.2*math.sin(w*2.4)); g.DrawArrays(4, 0, many*6); g.Enable(0x0B71)
            else: g.Enable(0x8037); g.PolygonOffset(-1, -2); g.BlendFunc(0x0302, 0x0303); g.Uniform4f(q['k'], 1, .78, .28, .85); g.DrawArrays(4, 0, s.feet[1]*6); g.Disable(0x8037)
        s._lights(g, vp, w, mat, c, L, m, night, glow, above, up)
        if mode == 'fajr' and s.playing and s.final is None and game.out and s.fade < .5: s._lantern(g, mat, arrays, u, part, looks, state, w)
        s._glass(g, w)
    def _lights(s, g, vp, w, mat, c, L, m, night, glow, above, up):
        """Glows, sparkles, birds, water: flat pictures that always face you."""
        game = s.game; t = s.town
        for i in (1, 2, 3): g.DisableVertexAttribArray(i)
        g.EnableVertexAttribArray(0); p, q = s.spr; g.UseProgram(p); mat(q['m'], vp); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in s.right)); g.Uniform3f(q['h'], *(v*b for v in s.top)); g.DrawArrays(5, 0, 4)
        def lay(o, r, h): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r); g.Uniform3f(q['h'], *h); g.DrawArrays(5, 0, 4)
        def tint(*k): g.Uniform4f(q['k'], *k)
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); far = lambda r: tuple(s.eye[i]+L[i]*r for i in range(3))
        if up > -1 and m < .95 and not above: sun = far(190); tint(1, .93, .74, .55*(1-m)); bill(sun, 110); tint(1, .98, .88, 1-m); g.BindTexture(TEX2D, s.disc()); g.BlendFunc(0x0302, 0x0303); bill(sun, 13); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        elif m > .05 and not above: tint(1, .97, .88, .22*m); bill(far(150), 150)
        if glow > .05:
            tint(1, .78, .42, .62*glow)
            for o in s.lamps:
                if above or math.dist(o, s.eye) < 60 and (s.sight is None or t.tile(o[0], o[2]) in s.sight): bill(o, 2.2 if not above else 5.)
        x, z = s.tower
        if m < .6: tint(1, .86, .5, (.35+.5*glow+.12*math.sin(w*1.7))*(1-m)); bill((x, 29.6, z), 9 if not above else 14)
        if s.playing and not above:
            for k, x, y, z, a in s.things():                                     # a soft light on whatever can be done
                d = math.dist((x, z), (s.x, s.z))
                if d < (30 if k in READY else 20) and (s.sight is None or t.tile(x, z) in s.sight): b = .5+.5*math.sin(w*2.6+x); tint(1, .80, .30, (.40+.22*b)*min(1, max(0, 1.3-d/24))); lay((x+math.sin(a)*.35, .045, z+math.cos(a)*.35), (2.7+.3*b, 0, 0), (0, 0, -(2.7+.3*b))); tint(1, .9, .55, .16+.10*b); bill((x, y+.1, z), 1.9)
            if s.lead:
                l, left = s.lead; on = min(1., left)
                for i in range(len(l)-1):
                    for j in range(4): u = (j+w*1.6 % 1)/4; a, b = l[i], l[i+1]; h = max(0., 1-abs(((i+u)/max(1, len(l)-1)-(w*.45 % 1.3))*2.2)); tint(1, .84, .34, on*(.35+.6*h)); bill((a[0]+(b[0]-a[0])*u, .55+.12*math.sin(w*3+i+j), a[1]+(b[1]-a[1])*u), .55+.4*h)
        if s.final is not None and s.final > 6.6: x, z = s.mosque; k = ease((s.final-6.6)/1.5); tint(1, .86, .45, k*(.55+.12*math.sin(w*2))); bill((x, 7, z-4), 46); tint(1, .95, .75, k*.7); bill((x, 3, z+1), 12)
        g.BlendFunc(0x0302, 0x0303)
        if t.square and (above or t.square in s.sight if s.sight is not None else True):
            x, z = t.at(t.square); g.BindTexture(TEX2D, s.tex['glow'])
            for i in range(18): u = (i/18+w*.7) % 1; a = i*2.4; tint(.93, .98, 1, .75*(1-u*.6)); bill((x+math.cos(a)*.6*u, 1.65+1.5*u-2.1*u*u, z+math.sin(a)*.6*u), .13)
        if s.ring and not above: (rx, rz), t0 = s.ring; f = (w-t0)/.9 % 1; k = .5+.4*f; g.BindTexture(TEX2D, s.tex['glow']); tint(.88, .56, .16, 1-f*.7); lay((rx, .05, rz), (k*2, 0, 0), (0, 0, -k*2))
        g.BindTexture(TEX2D, s.tex['star'])
        for at, a, big in s.bursts:
            for i in range(14): b = i*2.4; v = (1.0+.45*(i % 3))*big; tint(1, 1, 1, max(0, 1-a/1.5)); bill((at[0]+math.cos(b)*v*a*.8, at[1]+(1.3+.3*(i % 4))*a-1.3*a*a, at[2]+math.sin(b)*v*a*.8), .24*big*(1-a/2.2))
        if up > -4 and m < .4:                                                   # a few birds, going round the minaret
            g.BindTexture(TEX2D, s.tex['']); x, z = s.tower
            for i in range(7): a = w*.21+i*.23+(1.9 if i > 3 else 0); r = 15+2.2*(i % 3); flap = math.sin(w*7+i*1.9); tint(.20, .22, .27, .8*(1-m)); o = (x+math.cos(a)*r, 27+1.6*math.sin(w*.5+i)+i % 3, z+math.sin(a)*r); [lay(tuple(o[j]+e*s.right[j]*.42 for j in range(3)), tuple(v*.8+e*s.top[j]*.5*flap for j, v in enumerate(s.right)), tuple(v*.13 for v in s.top)) for e in (-1, 1)]
    def _lantern(s, g, mat, arrays, u, part, looks, state, w):
        """The lantern in your hand, swinging a little as you walk."""
        g.Clear(0x100); g.DepthMask(1); g.Enable(0x0B71); g.Disable(0x0BE2); g.Enable(0x0B44); g.UseProgram(s.world[0]); g.BindBuffer(ARR, s.vb); arrays(s.vb, 4); state[0] = None; g.DepthMask(1); g.Clear(0x100)
        a = .07*math.sin(s.bob*2*math.pi/1.44)+.03*math.sin(w*1.3); X, Y = .62, -.42; D = .95; o = [s.eye[i]+s.fwd[i]*D+s.right[i]*X*D*s.asp/s.foc+s.top[i]*Y*D/s.foc for i in range(3)]; c, n = math.cos(a), math.sin(a); r, t, b = s.right, s.top, [-v for v in s.fwd]
        g.Uniform4f(u['z'], .9, .7, .4, .4); part('lantern', *o, (tuple(r[i]*c+t[i]*n for i in range(3)), tuple(t[i]*c-r[i]*n for i in range(3)), tuple(b)), .72); g.DepthMask(0); g.Disable(0x0B44); g.Enable(0x0BE2); g.BlendFunc(0x0302, 1); p, q = s.spr; g.UseProgram(p); mat(q['m'], s.vp); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None); g.BindTexture(TEX2D, s.tex['glow']); g.Uniform4f(q['k'], 1, .76, .36, .5+.05*math.sin(w*9)); h = [o[i]-t[i]*.18 for i in range(3)]; g.Uniform3f(q['o'], *h); g.Uniform3f(q['r'], *(v*.62 for v in r)); g.Uniform3f(q['h'], *(v*.62 for v in t)); g.DrawArrays(5, 0, 4)
    def _glass(s, g, w):
        """Flat on the glass: buttons and words."""
        game = s.game; words = s.words; g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.Disable(0x0B71); g.DepthMask(1); px = max(18, s.ph//40); p, q = s.rect; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.EnableVertexAttribArray(0); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]
        def quad(t, x, y, a, b, *k): g.BindTexture(TEX2D, t); g.Uniform4f(q['k'], *k); g.Uniform4f(q['q'], x, y, a, b); g.DrawArrays(5, 0, 4)
        def put(t, x, y, k=1.): a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; quad(t[0], -1+36/s.pw*2 if x == -1 else 1-a-36/s.pw*2 if x == 1 else x-a/2, y-b, a, b, 1, 1, 1, k)
        if s.fade > 0: quad(s.tex[''], -1, -1, 2, 2, *((1., .95, .82) if s.going_in is not None or s.final is not None else (.06, .09, .12)), min(1, s.fade*1.3))
        top = 1-36/s.ph*2
        if s.playing and s._free_to_go():
            for t, x in (('\u2039', -1), ('\u203a', 1)): put(s.text(t, px*2), x, -.68, .8)
            put(s.text(words['ready'].format(n=len(game.taken), total=3) if not game.ready else words['count'].format(n=len(game.done), total=game.many), int(px*1.1)), -1, top)
            if s.misty and game.out: s._waves(quad, px)
        if s.asking:                                                             # two feet to choose from
            h = .62; a = h*s.ph/s.pw
            for e in (-1, 1): b = 1+.04*math.sin(w*3+e); t = s._foot_card(e > 0); quad(t[0], e*.27-a*b/2, -.42-h*b/2+.1, a*b, h*b, 1, 1, 1, 1)
        put(s.text(words['close'], px), 1, top)
        if time.monotonic() < s.toast[1]: t = s.text(s.toast[0], int(px*1.2)); put(t, 0, -1+(60+2*t[2])/s.ph)
        g.DisableVertexAttribArray(0)
    def _waves(s, quad, px):
        """How loud the azaan is from here, for anyone who cannot hear it: bars that light up."""
        n = 9; on = s.hear*n; a, gap = px*.5, px*.42; wide = n*a+(n-1)*gap
        for i in range(n): h = px*(1.1+1.9*math.sin(math.pi*(i+.5)/n)); k = max(0., min(1., on-abs(i-(n-1)/2)*2+.0)) if on > 0 else 0.; h *= 1+.14*math.sin(s.clock*7+i*1.3)*k; quad(s.tex[''], (-wide/2+i*(a+gap))*2/s.pw, 1-(px*3.4+h/2)*2/s.ph, a*2/s.pw, h*2/s.ph, *((1., .80, .28, .95) if k > .02 else (1., 1., 1., .45)))
    def _foot_card(s, right):
        key = ('foot', s.ph, right)
        if key not in s.lab:
            n = max(64, int(s.ph*.31)); im = QtGui.QImage(n, n, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.setPen(QtGui.QPen(QtGui.QColor('#d99a2b'), n*.02)); q.setBrush(QtGui.QColor(253, 248, 236, 236)); q.drawRoundedRect(QtCore.QRectF(n*.02, n*.02, n*.96, n*.96), n*.12, n*.12); f = s.sole(256, '#266864'); f = f if not right else f.mirrored(True, False); q.drawImage(QtCore.QRectF(n*.17, n*.05, n*.66, n*.66), f)
            t = s.words['right' if right else 'left']; o = QtGui.QFont(s.font); o.setWeight(QtGui.QFont.Weight.DemiBold); z = int(n*.13)
            while z > 9:
                o.setPixelSize(z); q.setFont(o)
                if q.fontMetrics().horizontalAdvance(t) < n*.86: break
                z -= 1
            q.setPen(QtGui.QColor('#20463f')); q.drawText(QtCore.QRect(0, int(n*.72), n, int(n*.22)), Qt.AlignmentFlag.AlignCenter.value, t); q.end(); s.lab[key] = (s.upload(im, False, False), n, n)
        return s.lab[key]
