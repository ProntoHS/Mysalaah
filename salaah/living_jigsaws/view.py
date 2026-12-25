"""Living Jigsaws on the big screen: the table, the pieces, the moving scenes they are cut from, and touch.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt the app is using (qt.py); by itself, PyQt6.
JigsawView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the
signals listed in the class, and is told things through its methods. The rules of the puzzle are in game.py.

Each frame the scene is drawn once into a picture that is kept in the graphics memory, and every piece shows its own part of it.
When the puzzle is finished the scene fills the screen and the camera moves off through it.
"""
import json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from importlib import import_module
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from .game import Game, SCENES, WIDE, ALIKE
from . import pattern
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow

DATA = os.path.join(ASSETS, 'data'); RAD = math.pi/180
with open(os.path.join(DATA, 'scenes.json'), encoding='utf-8') as _f: _J = json.load(_f)
WORLDS, TEX = _J['scenes'], _J['tex']
with open(os.path.join(DATA, 'alike.json'), encoding='utf-8') as _f: ALIKE.update(json.load(_f))
PICTURE = (1280, 800)          # the size the scene is drawn at while it is a puzzle
MARGIN = .30                   # room round a piece for its tabs, as a part of its shorter side
TAP_SLOP = 16                  # a touch that moves less than this many pixels is a tap, not a drag
SEGMENT = 9.                   # seconds from one place to the next when the picture has come alive
FONT = 'Sans Serif'; ARABIC_FONT = 'Noto Naskh Arabic'      # set these to the app's own fonts before opening the window
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
KAABA = (21.4225, 39.8262)
CITIES = ((53.6, -2.3), (30.04, 31.24), (15.5, 32.56), (41.01, 28.98), (-1.29, 36.82), (39.65, 66.96), (31.55, 74.34), (23.81, 90.41), (16.77, -3.01), (34.03, -5.), (-33.92, 18.42), (-6.21, 106.85), (43.86, 18.41), (40.71, -74.01), (55.75, 49.1))

# Each scene: where you look from (x, y, z, turn to the left, up, half the height of the view in degrees), how high the sun is and where (degrees clockwise from north, +z),
# where the camera goes when it comes alive (from here, looking at there), and what moves in it.
B = 2.8                        # one stone of the bridge
SCENE = dict(
    haram=dict(eye=(16.5, 8, 23.6, .61, -.15, 30), up=33, way=302, birds=(0, 21, 0, 17), path=[((4, 4, 28), (0, 6, 0)), ((-18, 7, 23), (0, 6, 0)), ((-2, 15, 29), (0, 5, 0))]),
    mosque=dict(eye=(-5.6, 5.4, 27.7, -.27, -.05, 32), up=36, way=35, birds=(6, 13, 12, 15), jet=(0, 1.75, 20.4), path=[((0, 3.2, 27.2), (0, 5, 12)), ((10, 5, 26.6), (0, 4.6, 12)), ((1, 9, 27.6), (0, 4, 10))]),
    harbour=dict(eye=(9, 4.4, -7, .42, -.01, 33), up=5.5, way=184, birds=(8, 12, -22, 16), water=-1.5, boats=[('boatblue', 26, -36, .5, 1.1, 1.0), ('boatclay', 40, -14, 1.9, 1., .7), ('boatteal', 13, -46, .2, 1.3, 1.2), ('boatclay', 66, -50, -.4, 1.6, .8)], path=[((9, 5, 7), (-10, 5, -22)), ((10, 7.5, -12), (-20, 6, -20)), ((-5, 3.4, 7), (4, 5, -30))]),
    arafah=dict(eye=(186, 7.5, 2, -.18, -.06, 30), up=13, way=88, birds=(196, 17, -20, 20), path=[((205, 6, -2), (189, 6, -26)), ((197, 13, 10), (192, 3, -22)), ((180, 6, 1), (196, 6, -26))]),
    bridge=dict(eye=(8.6, 4.1, -4.2, .80, -.12, 28), up=8, way=126, birds=(-16, 10, -24, 14), water=-1.5, boats=[('boatblue', -18, -14, .5, 1.2, 1.0), ('boatclay', -36, -34, 1.9, 1.4, .7), ('boatteal', -24, -52, .2, 1.2, 1.1), ('boatclay', -62, -26, -.4, 1.7, .9)], path=[((8.6, 4.8, -20), (-3, 2, -34)), ((3.4, 4.4, -25), (0, 5, -56)), ((11, 7.5, -12), (-6, 1, -34))]),
    earth=dict(eye=(0, 0, 0, 0, 0, 27), up=0, way=0, path=[]),
    dome=dict(eye=(0, 2.6, 21, 0, .02, 29), up=24, way=52, birds=(0, 13, 0, 15), path=[((15, 5, 15), (0, 1.8, 0)), ((21, 2, 0), (0, 2, 0)), ((15, 9, -15), (0, .5, 0)), ((0, 4, -21), (0, 1.8, 0)), ((-15, 1.4, -15), (0, 2.4, 0)), ((-21, 6, 0), (0, 1.2, 0)), ((-15, 3, 15), (0, 1.8, 0))]))
PLACES = dict(bridge=[('stone', 0, -i*B) for i in range(15)]+[('arch', 0, .5*B), ('arch', 0, -6.5*B), ('pav', 0, -13*B), ('Q', 0, .5*B), ('I', 0, -14.5*B)])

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
 CheckFramebufferStatus=(U, U), Scissor=(None, I, I, I, I), DeleteBuffers=(None, I, P), StencilFunc=(None, U, I, U), StencilOp=(None, U, U, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte))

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
STAR_V = b"""attribute vec4 p; uniform mat4 m; uniform float z; varying lowp float b; void main(){ gl_Position = m*vec4(p.xyz,1.0); gl_PointSize = max(1.5, p.w*z); b = min(1.0, p.w*z/2.2); }"""
STAR_F = b"""precision mediump float; varying lowp float b; uniform float k; void main(){ vec2 d = gl_PointCoord-.5; gl_FragColor = vec4(1.0, .98, .90, k*b*clamp(1.6-dot(d,d)*7.0, 0.0, 1.0)); }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o; uniform vec3 r; uniform vec3 h; varying mediump vec2 t;
void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform sampler2D s; void main(){ gl_FragColor = texture2D(s,t)*k; }"""

def mul(a, b):  # column-major 4x4
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]
# A piece: its part of the picture (t), cut out and given an edge by the drawing of its shape (a). Grey in that drawing leaves the picture alone; lighter and darker are the edge.
PIECE_V = b"""attribute vec4 p; attribute vec2 a; uniform vec4 o; varying mediump vec2 t; varying mediump vec2 m; void main(){ gl_Position = vec4(p.xy*o.zw + o.xy, 0.0, 1.0); t = p.zw; m = a; }"""
PIECE_F = b"""precision mediump float; varying mediump vec2 t; varying mediump vec2 m; uniform sampler2D s; uniform sampler2D c; uniform vec4 k; uniform vec2 e;
void main(){ vec4 q = texture2D(c, m); vec3 v = texture2D(s, t).rgb + (q.r-.502)*1.25*e.x; gl_FragColor = vec4(mix(v, k.rgb, k.a), q.a*e.y); }"""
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
def on_ball(lat, lon, r=1.): a, b = lat*RAD, lon*RAD; return (r*math.cos(a)*math.cos(b), r*math.sin(a), -r*math.cos(a)*math.sin(b))
def unit(v): n = math.sqrt(sum(q*q for q in v)) or 1.; return tuple(q/n for q in v)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return sum(p*q for p, q in zip(a, b))

class JigsawView(QOpenGLWindow):
    changed = Signal()                 # something in the puzzle has changed: redraw the 7", save progress
    quarterDone = Signal(int)          # a quarter of the picture is finished: 0 to 3
    chimed = Signal(str)               # a one-off sound: 'lift', 'click', 'join', 'turn', 'lamp' or 'done'
    ended = Signal()                   # the picture has come alive: time for the last page
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped (the window hides itself first)

    def __init__(self, words, font=None, paintings=()):
        """words: the current language, in the shape of strings/en.json. paintings: files of still pictures that can be puzzles too"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT; s.paintings = [str(p) for p in paintings]
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setStencilBufferSize(8); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game(); s.playing = False; s.ready = s.running = s.failed = False; s.lab = {}; s.far = 0; s.clock = 0.; s.pw, s.ph = 1920, 1200; s.cut = s.table = None; s.buffers = {}; s.loaded = {}; s.still = None; s.half = False; s.slow = 0.; s.begin(); s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        s = self; s.press = s.held = s.chosen = s.where = None; s.toast = ('', 0); s.slide = 0.; s.anim = {}; s.flash = {}; s.dirty = True; s.over = None; s.alive = s.told = False; s.tl = 0.; s.peek = [0., 0.]; s.top_ = []; s.u = 0.; s.bursts = []; s.had = len(s.game.quarters)
    def play(self, mode, picture='', size=24, turned=False, rnd=random):
        """'living', 'pattern' or 'day', with a scene from game.SCENES or 'painting:0' and so on. 'on': carry on with the one that was saved."""
        s = self
        if mode != 'on': s.game.new(mode, picture, size, turned, rnd)
        s.playing = True; s.begin(); s.cut = None; s.still = None; s.u = s._time_of_day(); s.tell(s.words['go_turned' if s.game.turned else 'go'], 9); s.changed.emit()
    def menu(self): self.playing = False; self.begin(); self.cut = None; self.changed.emit()
    def progress(self): return self.game.dump()
    def restore(self, d): ok = self.game.load(d or {}, len(self.paintings)); self.begin(); self.changed.emit(); return ok
    def edges_first(self, on): self.game.only_edges = on; self.slide = 0.; self.changed.emit()
    def help(self):
        """Show where a piece goes: the chosen one, or the next on the shelf."""
        s = self; g = s.game
        if not s.playing or s.over is not None or g.done: return
        i = s.chosen if s.chosen is not None and g.pieces[s.chosen].at != 'f' else (g.on_shelf[0] if g.on_shelf else next(k for k, p in enumerate(g.pieces) if p.at == 'l'))
        g.help(i); s.chosen = i; s.where = [i, 0.]; s._show(i); s.tell(s.words['here_turned' if g.pieces[i].rot else 'here'], 5); s.changed.emit()
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready: self.makeCurrent(); self._drop(); self.doneCurrent()
        self.lab = {}
    def _drop(self):
        for t in self.lab.values(): self.g.DeleteTextures(1, byref(c_uint(t[0])))
        self.lab = {}
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)
    @property
    def sun_up(self): n = self.scene; return 10. if n in ('', 'earth') else self.sunlight(n)[0]
    @property
    def scene(self):
        """Which scene is being drawn, or '' for a still picture."""
        g = self.game
        if not self.playing: return SCENES[int(self.clock/16) % len(SCENES)]
        if g.mode == 'pattern': return 'dome' if self.alive else ''
        return '' if g.picture.startswith('painting:') else g.picture

    # ---- where things are, in screen pixels from the top left ----
    def _board(self): h = min(self.ph*.70, self.pw*.72/WIDE); return (self.pw-h*WIDE)/2, self.ph*.028, h
    def _shelf(self): x, y, h = self._board(); return y+h+self.ph*.032
    def _to_board(self, X, Y): x, y, h = self._board(); return (X-x)/h, (Y-y)/h
    def _half(self):
        """Half the width and height of a piece with room for its tabs, on the board's own scale."""
        g = self.game; m = MARGIN*min(g.cw, g.ch); return g.cw/2+m, g.ch/2+m
    def _row(self):
        """How big pieces are on the shelf, how far apart, and where the row begins and ends."""
        hw, hh = self._half(); h = self._board()[2]; tall = self.ph-self._shelf(); z = min(1., tall*.93/(2*max(hw, hh)*h)); return z, 2*hw*h*z*.88, self.pw*.135, self.pw*.865
    def _on_row(self, k): z, step, a, b = self._row(); return a+step*(k+.5)-self.slide, self._shelf()+(self.ph-self._shelf())*.50
    def _most(self): z, step, a, b = self._row(); return max(0., step*len(self.game.on_shelf)-(b-a))
    def _show(self, i):
        """Slide the shelf until this piece can be seen."""
        l = self.game.on_shelf
        if i in l: z, step, a, b = self._row(); self.slide = max(0., min(self._most(), step*(l.index(i)+.5)-(b-a)/2))
    def _seen(self, i):
        """Where piece i is drawn now, in pixels, and how big."""
        s = self; g = s.game; p = g.pieces[i]; bx, by, h = s._board()
        if p.at == 's': l = g.on_shelf; x, y = s._on_row(l.index(i)) if i in l else (-999., 0.); z = s._row()[0]
        else: x, y, z = bx+p.x*h, by+p.y*h, 1.
        if i in s.anim:
            a = s.anim[i]; k = ease(a[3]/.24); x, y, z = a[0]+(x-a[0])*k, a[1]+(y-a[1])*k, a[2]+(z-a[2])*k
        return x, y, z

    # ---- the puzzle ----
    def _start_from(self, i): self.anim[i] = [*self._seen(i), 0.]
    def _result(self, i, what):
        """A piece has been let go."""
        s = self; g = s.game; s.dirty = True
        if what == 'fixed':
            s.chosen = None; s.chimed.emit('click'); s.where = None
            for k, p in enumerate(g.pieces):
                if p.at == 'f' and k not in s.had_fixed: s.flash[k] = 0.
            q = g.quarters
            if len(q) > s.had and not g.done:
                s.chimed.emit('lamp'); [s.quarterDone.emit(k) for k in q if k not in s.quarters_]
            s.had = len(q)
            if g.done: s.over = 0.; s.toast = ('', 0); s.chimed.emit('done'); [s.quarterDone.emit(k) for k in q if k not in s.quarters_]
        elif what == 'joined': s.chosen = None; s.chimed.emit('join'); [s.flash.__setitem__(k, 0.) for k in g.group(i)]
        else: s.chimed.emit('lift')
        s.changed.emit()
    def _note(self): self.had_fixed = {k for k, p in enumerate(self.game.pieces) if p.at == 'f'}; self.quarters_ = self.game.quarters
    def _raise(self, i):
        """Loose pieces: the last one touched lies on top."""
        l = self.game.group(i); self.top_ = [k for k in self.top_ if k not in l]+l
    def _find(self, X, Y):
        """The piece under the finger: loose ones first, the top one of them, then the shelf."""
        s = self; g = s.game; h = s._board()[2]; loose = [k for k in s.top_ if g.pieces[k].at == 'l']; loose = [k for k, p in enumerate(g.pieces) if p.at == 'l' and k not in loose]+loose
        for i in reversed(loose):
            x, y, z = s._seen(i); w, t = (g.cw, g.ch) if g.pieces[i].rot % 2 == 0 else (g.ch, g.cw); least = s.ph*.022
            if abs(X-x) < max(least, w*h*.54) and abs(Y-y) < max(least, t*h*.54): return i
        z, step, a, b = s._row()
        if Y > s._shelf() and a < X < b:
            k = int((X-a+s.slide)//step); l = g.on_shelf
            if 0 <= k < len(l): return l[k]
        return None
    def _grab(self, i, X, Y):
        s = self; g = s.game; s._start_from(i); s._note(); off_shelf = g.pieces[i].at == 's'; g.lift(i); x, y = s._to_board(X, Y); p = g.pieces[i]
        if off_shelf: g.move(i, x, y-.05); s.grip = (0., -.05)
        else: a, b = s._to_board(*(s.press or (X, Y))[:2]); s.grip = (p.x-a, p.y-b); g.move(i, x+s.grip[0], y+s.grip[1])       # held where the finger first touched it
        s.held = i; s.chosen = i; s._raise(i); s.chimed.emit('lift'); s.dirty = True; s.slide = min(s.slide, s._most())
    def step(self, dt):
        s = self; g = s.game; s.clock += dt
        for d in (s.anim, s.flash):
            for k in list(d):
                if d is s.anim: d[k][3] += dt; end = d[k][3] > .26
                else: d[k] += dt; end = d[k] > .7
                if end: del d[k]; s.dirty = True
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 2]
        if s.where: s.where[1] += dt; s.where = s.where if s.where[1] < 4.5 else None
        s.u += (s._time_of_day()-s.u)*(1-math.exp(-dt*.8))
        if s.over is not None:
            s.over += dt
            if s.over > 3.1 and not s.told: s.told = True; s.tell(s.words['end_still' if g.picture.startswith('painting:') else 'end'], 9); s.ended.emit(); s.changed.emit()
            if s.over > (5.4 if g.mode == 'pattern' else 3.1): s.alive = True
            if s.alive: s.tl += dt
            if s.alive and not s.press: s.peek = [v*max(0., 1-dt*.5) for v in s.peek]
    def _time_of_day(self):
        """0 at first light, 1 when it is dark. It goes on with the puzzle."""
        g = self.game; return .5 if g.mode != 'day' or not g.size else .03+.94*g.fixed/g.size

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'living jigsaws: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
    def initializeGL(self):
        try: self._build()
        except Exception as why: self._broke(why)
    def paintGL(self):
        if self.failed or not self.ready: return
        try: self._frame()
        except Exception as why: self._broke(why)
    def _frame(self):
        s = self; r = s.devicePixelRatio(); size = int(s.width()*r), int(s.height()*r)
        if size != (s.pw, s.ph): s.pw, s.ph = size; s._drop(); s.table = None; s.dirty = True
        now = time.perf_counter(); dt = min(.1, now-s.last); s.slow += (dt-s.slow)*.04; s.last = now
        if s.running: s.step(dt)
        s.draw()

    # ---- touch (Qt turns single touches into mouse events) ----
    def _px(self, e): return e.position().x()/self.width()*self.pw, e.position().y()/self.height()*self.ph
    def mousePressEvent(self, e):
        s = self; X, Y = s._px(e); s.far = 0.; s.press = [X, Y, s.slide, None, '', *s.peek]
        if s.playing and s.over is None and not s._button(X, Y):
            i = s._find(X, Y); s.press[3] = i
            if i is None and Y > s._shelf(): s.press[4] = 'slide'
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        X, Y = s._px(e); q = s.press; dx, dy = X-q[0], Y-q[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far <= TAP_SLOP: return
        if s.alive: s.peek = [max(-1.2, min(1.2, q[5]+dx/s.pw*1.6)), max(-.4, min(.5, q[6]+dy/s.ph*.9))]; return
        if s.over is not None or not s.playing: return
        if s.held is None and q[4] != 'slide' and q[3] is not None:
            if s.game.pieces[q[3]].at == 's' and abs(dx) > abs(dy)*1.5 and Y > s._shelf(): q[4] = 'slide'       # along the shelf slides it; up and away lifts the piece
            else: s._grab(q[3], X, Y)
        if q[4] == 'slide' and q[3] is not None and Y < s._shelf(): q[4] = ''; s._grab(q[3], X, Y)       # it left the shelf at a slant: that is lifting after all
        if q[4] == 'slide': s.slide = max(0., min(s._most(), q[2]-dx))
        elif s.held is not None: x, y = s._to_board(X, Y); s.game.move(s.held, x+s.grip[0], y+s.grip[1])
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        X, Y = s._px(e); s.press = None
        if s.held is not None:
            i, s.held = s.held, None; g = s.game
            if Y > s._shelf() and len(g.group(i)) == 1:
                s._start_from(i); z, step, a, b = s._row(); full = g.only_edges; g.put_back(i, None if full else int((X-a+s.slide)//step)); s.dirty = True; s.chosen = None; s.chimed.emit('lift'); s.changed.emit(); return
            s._start_from(i) if len(g.group(i)) == 1 else None; s._result(i, g.drop(i)); return
        if s.far <= TAP_SLOP and s.ready: s.tap(X, Y)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def _button(self, X, Y):
        """Which button is there: 'close', 'less', 'more', 'edges', 'turn', or ''."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60))
        if X > s.pw-t[1]-70 and Y < t[2]+70: return 'close'
        if not s.playing or s.over is not None: return ''
        top = s._shelf(); a, b = s._row()[2:]
        if Y > top:
            if X < a: return 'less' if Y < top+(s.ph-top)*.55 else 'edges'
            if X > b: return 'more' if Y < top+(s.ph-top)*.55 or not s.game.turned else 'turn'
        return ''
    def tap(self, X, Y):
        """X, Y in pixels from the top left."""
        s = self; g = s.game; k = s._button(X, Y)
        if k == 'close': return s._close()
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.over is not None: return
        z, step, a, b = s._row()
        if k in ('less', 'more'): s.slide = max(0., min(s._most(), s.slide+(b-a)*.8*(1 if k == 'more' else -1))); return
        if k == 'edges': return s.edges_first(not g.only_edges)
        if k == 'turn': return s.turn()
        i = s._find(X, Y); c = s.chosen
        if c is not None and g.pieces[c].at != 'f' and g.pieces[c].rot == 0 and Y < s._shelf():         # its own space may lie under the piece itself, or under another
            x, y = s._to_board(X, Y); hx, hy = g.home(c)
            if abs(x-hx) < g.cw*.5 and abs(y-hy) < g.ch*.5 and ((s.where and s.where[0] == c) or (i == c and not g.turned)): i = None
        if i is not None:
            if i == s.chosen: return s.turn() if g.turned else setattr(s, 'chosen', None)
            s.chosen = i; s.chimed.emit('lift'); s.changed.emit(); return
        if s.chosen is not None and Y < s._shelf():
            i = s.chosen; s._start_from(i); s._note(); x, y = s._to_board(X, Y); what = g.place(i, x, y); s._raise(i); s.slide = min(s.slide, s._most()); s._result(i, what)
            if not what: s.chosen = None
    def turn(self):
        s = self
        if s.chosen is None: return s.tell(s.words['choose_first'], 4)
        if s.game.turn(s.chosen):
            s.chimed.emit('turn')
            if s.game.pieces[s.chosen].at == 'l': s._note(); what = s.game.drop(s.chosen, .2); what and s._result(s.chosen, what)
            s.changed.emit()

    # ---- set-up ----
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's']); s.star = s.prog(STAR_V, STAR_F, [b'p'], [b'm', b'z', b'k'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's']); s.piece = s.prog(PIECE_V, PIECE_F, [b'p', b'a'], [b'o', b's', b'c', b'k', b'e'])
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}; s.buffers = {}; s.loaded = {}; s.tex = {}; s.cut = s.table = s.still = None; s.lines = None
        rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.2*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes()); f = []; n, m = 24, 14                                          # a ball round everything, for the sky and the clouds
        for j in range(m):
            for i in range(n):
                c = lambda i, j: [195*math.sin(math.pi*j/m)*-math.cos(2*math.pi*i/n), 195*math.cos(math.pi*j/m), 195*math.sin(math.pi*j/m)*math.sin(2*math.pi*i/n), i/n, 1-j/m]
                for v in ((i, j), (i, j+1), (i+1, j+1), (i, j), (i+1, j+1), (i+1, j)): f += c(*v)
        s.ball = (s.buf(array('f', f).tobytes()), len(f)//5); f = []
        for x, z in ((-1, -1), (-1, 1), (1, 1), (-1, -1), (1, 1), (1, -1)): f += [x*210, 0, z*210, x*15, z*15]
        s.pond = s.buf(array('f', f).tobytes()); w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True)
        im = QtGui.QImage(128, 64, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor(38, 44, 58)); p = QtGui.QPainterPath(); p.moveTo(64, 44); p.quadTo(44, 6, 4, 16); p.quadTo(40, 22, 60, 56); p.quadTo(64, 60, 68, 56); p.quadTo(88, 22, 124, 16); p.quadTo(84, 6, 64, 44); q.drawPath(p); q.end(); s.tex['bird'] = s.upload(im, False)
        im = QtGui.QImage(64, 4, QtGui.QImage.Format.Format_ARGB32); im.fill(0)
        for x in range(64): d = abs(x-31.5)/31.5; [im.setPixelColor(x, y, QtGui.QColor(255, 255, 255, int(255*min(1, max(0., (1-d))**2.2*.75+(.6 if d < .16 else 0))))) for y in range(4)]
        s.tex['beam'] = s.upload(im, False)
        t = c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t); g.TexImage2D(TEX2D, 0, 0x1908, *PICTURE, 0, 0x1908, 0x1401, None); [g.TexParameteri(TEX2D, a, b) for a, b in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F))]; s.picture = t.value
        f = c_uint(); g.GenFramebuffers(1, byref(f)); g.BindFramebuffer(FB, f); g.FramebufferTexture2D(FB, 0x8CE0, TEX2D, t, 0); r = c_uint(); g.GenRenderbuffers(1, byref(r)); g.BindRenderbuffer(0x8D41, r); g.RenderbufferStorage(0x8D41, 0x81A5, *PICTURE); g.FramebufferRenderbuffer(FB, 0x8D00, 0x8D41, r); ok = g.CheckFramebufferStatus(FB)
        if ok != 0x8CD5: raise RuntimeError('no room for the picture: %x' % ok)
        s.frame_ = f.value; s.painted = ''; s.ready = True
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
    def load(s, name):
        """A scene's shapes and surfaces, the first time it is needed. Only two are kept, to save memory."""
        if name not in s.loaded:
            for old in list(s.loaded)[:-1]: s.g.DeleteBuffers(1, byref(c_uint(s.loaded.pop(old))))
            with open(os.path.join(DATA, name+'.bin'), 'rb') as f: s.loaded[name] = s.buf(f.read())
            for k in {q['tx'] for l in WORLDS[name]['parts'].values() for q in l} | {'glow', 'star', 'clouds', 'ripple'}:
                if k and k not in s.tex: s.tex[k] = s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), TEX[k])
        return s.loaded[name]
    def outline(s, i, ox, oy, k):
        """The shape of piece i, drawn round ox, oy at k pixels to the board's height."""
        g = s.game; w, h = g.cw*k, g.ch*k; least = min(w, h)*.25; P = QtGui.QPainterPath(); c = ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)); P.moveTo(ox+c[0][0], oy+c[0][1])
        for n, t in enumerate(g.tabs(i)):
            a, b = c[n], c[(n+1) % 4]; L = math.hypot(b[0]-a[0], b[1]-a[1]); ux, uy = (b[0]-a[0])/L, (b[1]-a[1])/L
            if t == 0: P.lineTo(ox+b[0], oy+b[1]); continue
            d, m, z = t[0], t[1]*L, least*t[2]; at = lambda u, v: QtCore.QPointF(ox+a[0]+ux*u+uy*v*d, oy+a[1]+uy*u-ux*v*d)
            P.cubicTo(at(m*.45, 0), at(m-.75*z, -.10*z), at(m-.42*z, 0)); P.cubicTo(at(m-.22*z, .06*z), at(m-.22*z, .18*z), at(m-.33*z, .38*z)); P.cubicTo(at(m-.62*z, .86*z), at(m-.26*z, 1.06*z), at(m, 1.06*z)); P.cubicTo(at(m+.26*z, 1.06*z), at(m+.62*z, .86*z), at(m+.33*z, .38*z)); P.cubicTo(at(m+.22*z, .18*z), at(m+.22*z, .06*z), at(m+.42*z, 0)); P.cubicTo(at(m+.75*z, -.10*z), at(L-(L-m)*.45, 0), at(L, 0))
        P.closeSubpath(); return P
    def _cut(s):
        """Draw the shape of every piece on one sheet, with a light and a dark edge."""
        g = s.game; hw, hh = s._half(); tw = 2048//g.cols; k = tw/(2*hw); th = int(2*hh*k); W, H = 2048, 2048 if th*g.rows > 1024 else 1024; im = QtGui.QImage(W, H, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(128, 128, 128, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); C = QtGui.QColor; e = min(g.cw, g.ch)*k; none = Qt.PenStyle.NoPen; pen = lambda c, w: QtGui.QPen(c, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        for i, p in enumerate(g.pieces):
            P = s.outline(i, p.c*tw+tw/2, p.r*th+th/2, k); q.setClipping(False); q.setPen(none); q.setBrush(C(128, 128, 128)); q.drawPath(P); q.setClipPath(P); q.setBrush(Qt.BrushStyle.NoBrush)
            for c, w, d in ((C(255, 255, 255, 80), .085, .030), (C(0, 0, 0, 80), .085, -.030), (C(255, 255, 255, 120), .04, .014), (C(0, 0, 0, 120), .04, -.014)): q.setPen(pen(c, e*w)); q.drawPath(P.translated(e*d, e*d))
            q.setPen(pen(C(0, 0, 0, 120), max(1.4, e*.010))); q.drawPath(P)
        q.end()
        if s.cut: s.g.DeleteTextures(1, byref(c_uint(s.cut[0])))
        s.cut = (s.upload(im, False), tw/W, th/H, tw, th); s.dirty = True
    def _table(s):
        """The wooden table, the frame for the board and the shelf, painted once for this size of window."""
        W, H = s.pw//2, s.ph//2; im = QtGui.QImage(W, H, QtGui.QImage.Format.Format_RGB32); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform); C = QtGui.QColor; wood = QtGui.QImage(os.path.join(DATA, 'wood.png')).scaled(H//2, H//2, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        for x in range(0, W, H//2):
            for y in range(0, H, H//2): q.drawImage(x, y, wood)
        g = QtGui.QRadialGradient(W/2, H*.42, W*.72); g.setColorAt(0, C(30, 14, 4, 40)); g.setColorAt(1, C(20, 8, 2, 190)); q.fillRect(0, 0, W, H, g); x, y, h = (v/2 for v in s._board()); w = h*WIDE; q.setPen(Qt.PenStyle.NoPen)
        for d, c in ((15, C(0, 0, 0, 70)), (11, C('#1f4a45')), (6, C('#d9a441')), (4, C('#143a36'))): q.setBrush(c); q.drawRoundedRect(QtCore.QRectF(x-d, y-d, w+2*d, h+2*d), d*.7, d*.7)
        q.setBrush(C('#efe3c8')); q.drawRect(QtCore.QRectF(x, y, w, h)); t = s._shelf()/2; q.setBrush(C(12, 34, 31, 205)); q.drawRect(QtCore.QRectF(0, t, W, H-t)); q.setBrush(C('#d9a441')); q.drawRect(QtCore.QRectF(0, t, W, 2)); q.end()
        if s.table: s.g.DeleteTextures(1, byref(c_uint(s.table)))
        s.table = s.upload(im, False, False)
    def still_picture(s):
        """The picture of a puzzle that does not move: a pattern or a painting."""
        g = s.game
        if g.mode == 'pattern': return pattern.draw(g.seed)
        im = QtGui.QImage(s.paintings[int(g.picture[9:])])
        if im.isNull(): raise RuntimeError('the painting could not be read')
        w, h = im.width(), im.height(); a, b = (int(h*WIDE), h) if w > h*WIDE else (w, int(w/WIDE)); return im.copy((w-a)//2, (h-b)//2, a, b).scaled(1600, 1000, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    # ---- drawing the scene ----
    def look(s, eye, fwd, half, asp, near=.3, far=420.):
        s.eye = tuple(eye); s.fwd = unit(fwd); s.right = unit(cross(s.fwd, (0, 1, 0))); s.up = cross(s.right, s.fwd); f = 1/math.tan(half*RAD); s.asp, s.foc = asp, f; P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (far+near)/(near-far), -1, 0, 0, 2*far*near/(near-far), 0]; V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        s.vp = mul(P, V+[-dot(s.eye, s.right), -dot(s.eye, s.up), dot(s.eye, s.fwd), 1]); s.rot = mul(P, V+[0, 0, 0, 1])
    def camera(s, name, asp):
        """Where to look from: the picture's own place, or somewhere along the way once it is alive."""
        q = SCENE[name]
        if name == 'earth':
            t = s.tl; la, lo, d = 24.+10*math.sin(t*.11), 28.+(52*math.sin(t*.13) if s.alive else 0)-s.peek[0]*60, 2.34+(.3*(1-math.cos(min(t, 12)*math.pi/12)) if s.alive else 0); c = on_ball(la, lo); return s.look([v*d for v in c], [-v for v in c], 27., asp, .05, 20.)
        x, y, z, yaw, pit, half = q['eye']; f = (-math.sin(yaw)*math.cos(pit), math.sin(pit), -math.cos(yaw)*math.cos(pit)); a = ((x, y, z), tuple(p+v*24 for p, v in zip((x, y, z), f)))
        if s.alive and q['path']:
            l = [a]+q['path']; t = s.tl/SEGMENT; t = t-.5+.5*math.exp(-2*t) if t < 6 else t-.5; n = len(l); i = int(t); u = t-i; p = [l[(i+k) % n] for k in (-1, 0, 1, 2)]
            curve = lambda e, j: .5*((2*p[1][e][j])+(p[2][e][j]-p[0][e][j])*u+(2*p[0][e][j]-5*p[1][e][j]+4*p[2][e][j]-p[3][e][j])*u*u+(3*p[1][e][j]-p[0][e][j]-3*p[2][e][j]+p[3][e][j])*u**3); eye = [curve(0, j) for j in range(3)]; to = [curve(1, j) for j in range(3)]; f = unit([b-a for a, b in zip(eye, to)])
            yaw = math.atan2(-f[0], -f[2])+s.peek[0]; pit = max(-.9, min(.9, math.asin(f[1])+s.peek[1])); f = (-math.sin(yaw)*math.cos(pit), math.sin(pit), -math.cos(yaw)*math.cos(pit)); return s.look(eye, f, half, asp)
        s.look(a[0], f, half, asp)
    def sunlight(s, name):
        """How high the sun is, where, and whether it is morning."""
        q = SCENE[name]
        if s.playing and s.game.mode == 'day': u = s.u; x, y, z, yaw = q['eye'][:4]; return 56*math.sin(math.pi*(u*1.18-.07)), (180-yaw/RAD+(u-.5)*170) % 360, ease((.5-u)*5+.5)
        return q['up'], q['way'], 0.
    def paint(s, name, target, w, h):
        """Draw one scene into the picture or onto the screen."""
        g = s.g; g.BindFramebuffer(FB, target); g.Viewport(0, 0, w, h); s.load(name); s.camera(name, w/h); g.DepthMask(1); g.ClearColor(.02, .035, .10, 1); g.Clear(0x4500); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2); s.tall = h
        (s._globe if name == 'earth' else s._place)(name)
    def mat(s, u, m): m = array('f', m); s.g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
    def part(s, name, part, looks, L, at=(0, 0, 0), turn=None, size=1., blend=0):
        """Draw one part of the scene: moved to `at`, turned by three directions (its own x, y and z), and made bigger or smaller."""
        g = s.g; u = s.world[1]; X, Y, Z = turn or ((1, 0, 0), (0, 1, 0), (0, 0, 1)); s.mat(u['m'], mul(s.vp, [*(v*size for v in X), 0, *(v*size for v in Y), 0, *(v*size for v in Z), 0, *at, 1])); e = [s.eye[i]-at[i] for i in range(3)]
        g.Uniform3f(u['e'], dot(e, X)/size, dot(e, Y)/size, dot(e, Z)/size); g.Uniform3f(u['L'], dot(L, X), dot(L, Y), dot(L, Z))
        for q in WORLDS[name]['parts'].get(part, ()):
            if q['blend'] != blend: continue
            if q['lit'] != s.lit: s.lit = q['lit']; g.Uniform4f(u['w'], *looks[q['lit']])
            g.BindTexture(TEX2D, s.still if part == 'dome' and s.still else s.tex[q['tx']]); g.DrawArrays(4, q['first'], q['n'])
    def shapes(s, vb):
        g = s.g; g.BindBuffer(ARR, vb); [g.EnableVertexAttribArray(i) for i in range(4)]; g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12); g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
    def flat5(s, vb): g = s.g; g.BindBuffer(ARR, vb); g.EnableVertexAttribArray(0); g.EnableVertexAttribArray(1); [g.DisableVertexAttribArray(i) for i in (2, 3)]; g.VertexAttribPointer(0, 3, 0x1406, 0, 20, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 20, 12)
    def sprites(s):
        g = s.g; [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); p, q = s.spr; g.UseProgram(p); s.mat(q['m'], s.vp); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def lay(o, r, h): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r); g.Uniform3f(q['h'], *h); g.DrawArrays(5, 0, 4)
        def bill(o, a, b=None): b = a if b is None else b; lay(o, [v*a for v in s.right], [v*b for v in s.up])
        return bill, lay, lambda *k: g.Uniform4f(q['k'], *k)
    def night(s, k, turn=0., tilt=.7):
        g = s.g
        if k < .01: return
        a, b = math.cos(turn), math.sin(turn); c, d = math.cos(tilt), math.sin(tilt); p, u = s.star; g.UseProgram(p); s.mat(u['m'], mul(s.rot, [a, b*c, b*d, 0, -b, a*c, a*d, 0, 0, -d, c, 0, 0, 0, 0, 1])); g.BlendFunc(0x0302, 1); g.Uniform1f(u['k'], k); g.Uniform1f(u['z'], s.tall/700); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(ARR, s.dots); g.VertexAttribPointer(0, 4, 0x1406, 0, 0, None); g.DrawArrays(0, 0, 1100)
    def _place(s, name):
        g = s.g; Q = SCENE[name]; w = s.clock; up, way, morning = s.sunlight(name); L = towards(max(up, -3.), way); c = sky_at(up, morning); n = math.hypot(L[0], L[2]) or 1; Y = (L[0]/n, L[2]/n); sunlit = ease((up+.4)/2.2); night = c['stars']; dusk = ease((4-up)/7); S = tuple(v*sunlit for v in c['S']); k = 1.10+.25*night; A = tuple(v*k for v in c['A']); Bk = tuple(A[i]*(.66, .62, .58)[i]+S[i]*.1 for i in range(3))
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); s.shapes(s.loaded[name]); s.lit = None
        for q, v in (('S', S), ('A', A), ('B', Bk), ('H', c['H']), ('G', c['G'])): g.Uniform3f(u[q], *v)
        g.Uniform2f(u['y'], *Y); warm = [.30+.70*dusk, .36+.46*dusk, .42+.06*dusk]; sea = [(c['Z'][i]*.62+c['H'][i]*.30)*(.64, .85, .89)[i] for i in range(3)]; looks = {0: (1, 1, 1, 0) if night < .2 else (.55, .58, .72, .6), 1: (0, 0, 0, 0), 2: (*warm, 1), 3: (*sea, 1), 4: (1, .86, .52, 1) if dusk > .3 else (*warm, 1)}; lamps = []
        if name in PLACES:
            for k, x, z in PLACES[name]:
                s.part(name, k, looks, L, (x, 0, z))
                if k == 'arch': lamps += [(e*1.2, 2.54, z, 1.9) for e in (-1, 1)]
                elif k == 'pav': lamps += [(e*1.5, 2.62, z, 1.5) for e in (-1, 1)]
                elif k == 'I': lamps += [(a, b, d+z, r) for a, b, d, r in WORLDS[name]['lamps']]
        else: lamps = WORLDS[name]['lamps']
        for k in ('W', 'dome'):
            if k in WORLDS[name]['parts']: s.part(name, k, looks, L)
        for k, x, z, turn, size, pace in Q.get('boats', ()):                       # each boat sails slowly to and fro, and rocks
            a = turn+.25*math.sin(w*.05*pace+x); r = .05*math.sin(w*.9*pace+z); go = 9*math.sin(w*.055*pace+z); C, D = math.cos(a), math.sin(a); X = (C, 0, -D); Z0 = (D, 0, C); up_ = (0, math.cos(r), 0); Yd = unit((Z0[0]*math.sin(r), math.cos(r), Z0[2]*math.sin(r))); s.part(name, k, looks, L, (x+C*go, -.1+.1*math.sin(w*.8+x), z-D*go), (X, Yd, cross(X, Yd)), size)
        # the sky, behind everything
        p, q = s.sky; g.UseProgram(p); s.flat5(s.ball[0]); s.mat(q['m'], s.rot); g.Disable(0x0B44); g.DepthMask(0)
        for k in 'HGZ': g.Uniform3f(q[k], *c[k])
        g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], c['h']); g.DrawArrays(4, 0, s.ball[1]); g.Enable(0x0BE2); s.night(night, w*.004)
        p, q = s.dome; g.UseProgram(p); s.flat5(s.ball[0]); g.Uniform1i(q['s'], 0); g.BlendFunc(0x0302, 0x0303); tint = [min(1, .25*c['Z'][i]+.35*c['H'][i]+.5*c['G'][i]) for i in range(3)]; t = w*.006+1.2; s.mat(q['m'], mul(s.rot, [math.cos(t), 0, -math.sin(t), 0, 0, 1, 0, 0, math.sin(t), 0, math.cos(t), 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *tint, .9-.6*night); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, 0, s.ball[1])
        if 'water' in Q:                                                          # ripples, two layers sliding over each other
            s.flat5(s.pond); g.BindTexture(TEX2D, s.tex['ripple']); light = [min(1, c['G'][i]*.6+c['H'][i]*.5) for i in range(3)]
            for vx, vz, k in ((.7, .3, .36), (-.45, .55, .24)): s.mat(q['m'], mul(s.vp, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, (w*vx) % 14, Q['water'], -28+(w*vz) % 14, 1])); g.Uniform4f(q['k'], *light, k); g.DrawArrays(4, 0, 6)
        g.Enable(0x0B44); p, u = s.world; g.UseProgram(p); s.shapes(s.loaded[name]); s.lit = None; s.part(name, 'W', looks, L, blend=1); g.Disable(0x0B44)
        bill, lay, tint = s.sprites(); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); low = (1-ease(up/12))*2.; T = towards(up-low, way); sun = tuple(s.eye[i]+T[i]*190 for i in range(3)); hot = ease((up+3.2)/3); red = ease(up/14); col = (1, .62+.36*red, .28+.56*red)
        if hot > 0:
            tint(*col, hot*.45); bill(sun, 120); tint(*col, hot*.7*ease((up+1)/1.1)); bill(sun, 40)
            if up > -.9: lift = ease(up/8); tint(1, .93+.07*lift, .74+.24*lift, 1); g.BindTexture(TEX2D, s.disc()); g.BlendFunc(0x0302, 0x0303); bill(sun, 13); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            if 'water' in Q: m = 118; tint(*col, .5*hot*(1-.6*ease(up/30))); lay((s.eye[0]+Y[0]*m, Q['water']+.02, s.eye[2]+Y[1]*m), (-Y[1]*20, 0, Y[0]*20), (Y[0]*170, 0, Y[1]*170))
        if dusk > .02:
            for i, (x, y, z, a) in enumerate(lamps): tint(1, .80, .46, (.62+.10*math.sin(w*9+i*2.1)*math.sin(w*5.3+i))*dusk); bill((x, y, z), max(a, 1.6)*(1+.04*math.sin(w*7+i)))
        if 'jet' in Q:                                                           # the fountain
            x, y, z = Q['jet']; g.BlendFunc(0x0302, 0x0303); day = min(1, .55+.6*sunlit)
            for i in range(46): a = i*2.4; t = (w*.9+i/46*1.15*7) % 1.15; v = .42+.16*(i % 3); tint(.86*day, .96*day, day, .85*(1-t/1.3)); bill((x+math.cos(a)*v*t, y+2.0*t-2.9*t*t, z+math.sin(a)*v*t), .13)
        if 'birds' in Q and night < .5:
            x, y, z, r = Q['birds']; g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex['bird'])
            for i in range(9): a = w*.16+(0 if i < 5 else 2.6)+[0, .10, -.10, .2, -.2, 0, .11, -.11, .22][i]; e = r*(1+[0, .07, .09, .16, .17, 0, .06, .08, .15][i]); flap = math.sin(w*7.5+i*1.7)*(.4+.6*max(0, math.sin(w*.6+i*.4))); tint(1, 1, 1, .8*(1-night)); bill((x+math.cos(a)*e, y+.8*math.sin(w*.5+i)+(i % 3)*.5, z+math.sin(a)*e), 1.35, .62*(.55+.75*flap) if abs(.55+.75*flap) > .12 else .08)
        s.finale(bill, tint); g.Disable(0x0B71)
    def finale(s, bill, tint): pass
    def _globe(s, name):
        g = s.g; w = s.clock; day = s.playing and s.game.mode == 'day'; u_ = s.u if not s.alive else (s.u+s.tl*.02) % 1; a = (u_-.5)*2*math.pi*.8 if day else .55+.25*math.sin(w*.12); L = unit([-s.fwd[i]*math.cos(a)+s.right[i]*math.sin(a)+s.up[i]*.35 for i in range(3)]); g.Enable(0x0BE2); g.DepthMask(0); s.night(1.25, w*.006); bill, lay, tint = s.sprites(); d = math.sqrt(dot(s.eye, s.eye)); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); tint(.30, .66, .74, .55); bill((0, 0, 0), 4.3*d/math.sqrt(d*d-1)); tint(.45, .85, .9, .35); bill((0, 0, 0), 3.2*d/math.sqrt(d*d-1))
        g.Disable(0x0BE2); g.DepthMask(1); p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); s.shapes(s.loaded[name]); s.lit = None; looks = {0: (1, 1, 1, 0), 1: (0, 0, 0, 0), 2: (1, 1, 1, 0), 3: (1, 1, 1, 0), 4: (1, 1, 1, 0)}
        for q, v in (('S', (.86, .82, .74)), ('A', (.24, .28, .38) if day else (.34, .38, .46)), ('B', (.18, .22, .32) if day else (.26, .30, .40)), ('H', (0, 0, 0)), ('G', (0, 0, 0))): g.Uniform3f(u[q], *v)
        g.Uniform2f(u['y'], 0, 1); s.part(name, 'earth', looks, L); K = on_ball(*KAABA); e = unit(cross((0, 1, 0), K)); n = cross(K, e); s.part(name, 'kaaba', looks, L, tuple(v*.999 for v in K), (e, K, tuple(-v for v in n)), .085)
        if not s.lines:                                                           # lines of light from towns all over the world, once
            f = []; runs = []
            for c in CITIES:
                A = on_ball(*c); om = math.acos(max(-1, min(1, dot(A, K)))); runs.append((c, om, len(f)//5)); at = lambda t: tuple((A[i]*math.sin((1-t)*om)+K[i]*math.sin(t*om))/math.sin(om) for i in range(3)); lift = min(.1, .05*om)
                for i in range(49): t = i/48; p0, p1 = at(max(0, t-.01)), at(min(1, t+.01)); q = at(t); side = unit(cross(q, [b-a for a, b in zip(p0, p1)])); r = 1.006+lift*math.sin(math.pi*t); f += [q[j]*r-side[j]*.008 for j in range(3)]+[0, t]+[q[j]*r+side[j]*.008 for j in range(3)]+[1, t]
            s.lines = s.buf(array('f', f).tobytes()), runs
        g.Enable(0x0BE2); g.BlendFunc(0x0302, 1); g.DepthMask(0); g.Disable(0x0B44); p, q = s.dome; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.BindTexture(TEX2D, s.tex['beam']); s.flat5(s.lines[0]); s.mat(q['m'], s.vp); g.Uniform4f(q['k'], 1, .80, .40, .6)
        for c, om, first in s.lines[1]: g.DrawArrays(5, first, 98)
        g.Enable(0x0B44); bill, lay, tint = s.sprites(); g.Disable(0x0B44); g.BindTexture(TEX2D, s.tex['glow'])
        for k, (c, om, first) in enumerate(s.lines[1]):
            A = on_ball(*c); tint(1, .86, .5, .9); bill([v*1.02 for v in A], .06); t = (w*.16+k*.37) % 1; lift = min(.1, .05*om); r = 1.01+lift*math.sin(math.pi*t); P = [(A[i]*math.sin((1-t)*om)+K[i]*math.sin(t*om))/math.sin(om)*r for i in range(3)]; tint(1, .95, .8, math.sin(math.pi*t)); bill(P, .075)      # a little light running along each
        tint(1, .82, .42, .6+.12*math.sin(w*2.2)); bill([v*1.05 for v in K], .36); g.Disable(0x0B71)

    # ---- drawing the table and the pieces ----
    def _quads(s, l, grow=1., dx=0., dy=0.):
        """Corners for these pieces: where they are on the screen, their part of the picture, and their shape."""
        g = s.game; hw, hh = s._half(); h = s._board()[2]; cw, ch = s.cut[1], s.cut[2]; f = []; W, H = 2/s.pw, 2/s.ph; z0 = h*grow; rows = g.rows
        for i in l:
            p = g.pieces[i]; x, y, z = s._seen(i); z *= z0; hx, hy = g.home(i); q = []
            for a, b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                u, v = Game._spin(a*hw, b*hh, p.rot); q.append(((x+dx+u*z)*W-1, 1-(y+dy+v*z)*H, (hx+a*hw)/WIDE, 1-(hy+b*hh), (p.c+(a+1)/2)*cw, 1-(p.r+(b+1)/2)*ch))
            for k in (0, 1, 2, 2, 1, 3): f += q[k]
        return array('f', f)
    def draw(s):
        g = s.g; w = s.clock; name = s.scene; game = s.game; g.ActiveTexture(0x84C0)
        if not s.playing or (s.alive and name):                                     # behind the menu, and at the end, the scene fills the screen
            s.paint(name, s.defaultFramebufferObject(), s.pw, s.ph)
            if s.alive and game.mode == 'pattern' and s.tl < .8: g.Disable(0x0B71); g.Disable(0x0B44); g.DepthMask(1); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); s._flat(); q = s.rect[1]; g.BindTexture(TEX2D, s.tex['']); g.Uniform4f(q['k'], .02, .035, .10, 1-ease(s.tl/.8)); g.Uniform4f(q['q'], -1, -1, 2, 2); g.DrawArrays(5, 0, 4)       # out of the dark and into the light
            s._glass(); return
        if s.cut is None: s._cut()
        if s.table is None: s._table()
        if name:
            s.odd = not getattr(s, 'odd', False); s.half = s.slow > (.026 if not s.half else .021)                      # on a slow day the scene moves at half the speed of the pieces, and touch stays quick
            if not (s.half and s.odd) or s.painted != name: s.paint(name, s.frame_, *PICTURE); s.painted = name
            picture = s.picture
        else:
            if not s.still:
                s.still = s.upload(s.still_picture().scaled(2048, 1024, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation), True); [g.TexParameteri(TEX2D, k, 0x8370) for k in (0x2802, 0x2803)]       # mirrored where it repeats, so that it has no seam on the dome
            picture = s.still
        g.BindFramebuffer(FB, s.defaultFramebufferObject()); g.Viewport(0, 0, s.pw, s.ph); g.Disable(0x0B71); g.Disable(0x0B44); g.DepthMask(1); g.Clear(0x4500); g.Disable(0x0BE2); s._flat(); q = s.rect[1]
        def quad(t, x, y, a, b, *k): g.BindTexture(TEX2D, t); g.Uniform4f(q['k'], *(k or (1, 1, 1, 1))); g.Uniform4f(q['q'], x*2/s.pw-1, 1-(y+b)*2/s.ph, a*2/s.pw, b*2/s.ph); g.DrawArrays(5, 0, 4)
        quad(s.table, 0, 0, s.pw, s.ph); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); bx, by, h = s._board()
        if s.over is not None:                                                    # finished: the joins melt away and the picture grows
            k = ease((s.over-1.5)/1.5); full = max(s.pw/WIDE, s.ph); H = h+(full-h)*k; W = H*WIDE; X, Y = bx+((s.pw-full*WIDE)/2-bx)*k, by+((s.ph-full)/2-by)*k; quad(picture, X, Y, W, H)
            if s.over < 1.5: s._pieces(picture, 'fixed', [i for i in range(game.size)], edge=1-ease(s.over/1.4), light=.35*math.sin(math.pi*min(1, s.over/1.4)))
            if game.mode == 'pattern' and s.over > 4.6: s._flat(); quad(s.tex[''], 0, 0, s.pw, s.ph, .02, .035, .10, ease((s.over-4.6)/.7))
            s._glass(); return
        quad(picture, bx, by, h*WIDE, h, 1, 1, 1, .11 if game.size > 24 else .17)
        if s.where and s.where[0] is not None:
            i = s.where[0]; x, y = game.home(i); k = .55+.45*math.sin(s.where[1]*6); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.glow_()); quad(s.glow_(), bx+x*h-game.cw*h*1.1, by+y*h-game.ch*h*1.1, game.cw*h*2.2, game.ch*h*2.2, 1, .76, .25, k); g.BlendFunc(0x0302, 0x0303)
        fixed = [i for i, p in enumerate(game.pieces) if p.at == 'f' and i not in s.anim]; s._pieces(picture, 'fixed', fixed)
        g_ = game.group(s.held) if s.held is not None else []; loose = [i for i, p in enumerate(game.pieces) if p.at == 'l' and i not in s.top_]+[i for i in s.top_ if game.pieces[i].at == 'l']; loose = [i for i in loose if i not in g_]+[i for i in s.anim if game.pieces[i].at == 'f']
        if loose: s._pieces(picture, 'loose', loose, shadow=7)
        z, step, a, b = s._row(); g.Enable(0x0C11); g.Scissor(int(a), 0, int(b-a), int(s.ph-s._shelf())-2); row = [i for i in game.on_shelf if i not in s.anim and a-step < s._seen(i)[0] < b+step]; row and s._pieces(picture, 'row', row, shadow=5); g.Disable(0x0C11)
        flying = [i for i in s.anim if game.pieces[i].at == 's']; flying and s._pieces(picture, 'fly', flying, shadow=7)
        if s.flash:
            for i, t in s.flash.items(): s._pieces(picture, 'one', [i], tint=(1, .95, .75, .55*(1-t/.7)))
        if g_: s._pieces(picture, 'held', g_, shadow=16, grow=1.035 if len(g_) == 1 else 1.)
        s._glass()
    def glow_(s):
        if 'glow' not in s.tex: s.tex['glow'] = s.upload(QtGui.QImage(os.path.join(DATA, 'glow.png')), False)
        return s.tex['glow']
    def _flat(s): g = s.g; p, q = s.rect; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.EnableVertexAttribArray(0); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]
    def _pieces(s, picture, name, l, shadow=0, grow=1., edge=1., tint=None, light=0.):
        """Draw some pieces together. The ones already in place are only worked out again when something has changed."""
        g = s.g
        if name not in s.buffers: b = c_uint(); g.GenBuffers(1, byref(b)); s.buffers[name] = [b.value, 0]
        b = s.buffers[name]; g.BindBuffer(ARR, b[0])
        if name != 'fixed' or s.dirty:
            f = s._quads(l, grow) if l else array('f'); b[1] = len(f)//6
            if b[1]: g.BufferData(ARR, len(f)*4, f.tobytes(), 0x88E8)
            if name == 'fixed': s.dirty = False
        if not b[1]: s._flat(); return
        p, q = s.piece; g.UseProgram(p); g.EnableVertexAttribArray(0); g.EnableVertexAttribArray(1); [g.DisableVertexAttribArray(i) for i in (2, 3)]; g.VertexAttribPointer(0, 4, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 16); g.Uniform1i(q['s'], 0); g.Uniform1i(q['c'], 1); g.ActiveTexture(0x84C1); g.BindTexture(TEX2D, s.cut[0]); g.ActiveTexture(0x84C0); g.BindTexture(TEX2D, picture)
        for d, k in ((shadow, .20), (shadow*.6, .24)) if shadow else (): g.Uniform4f(q['o'], d*2/s.pw, -d*2.4/s.ph, 1, 1); g.Uniform4f(q['k'], 0, 0, 0, 1); g.Uniform2f(q['e'], 0, k); g.DrawArrays(4, 0, b[1])
        if s.chosen in l and name in ('loose', 'row', 'fly') and s.chosen not in s.anim:
            f = s._quads([s.chosen], grow*1.10); c = s.buffers.setdefault('glow', [None, 0])
            if c[0] is None: n = c_uint(); g.GenBuffers(1, byref(n)); c[0] = n.value
            g.BindBuffer(ARR, c[0]); g.BufferData(ARR, len(f)*4, f.tobytes(), 0x88E8); g.VertexAttribPointer(0, 4, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 16); g.Uniform4f(q['o'], 0, 0, 1, 1); g.Uniform4f(q['k'], 1, .80, .28, 1); g.Uniform2f(q['e'], 0, .75+.25*math.sin(s.clock*5)); g.DrawArrays(4, 0, 6); g.BindBuffer(ARR, b[0]); g.VertexAttribPointer(0, 4, 0x1406, 0, 24, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 24, 16)
        g.Uniform4f(q['o'], 0, 0, 1, 1); g.Uniform4f(q['k'], *(tint or (1, 1, 1, light))); g.Uniform2f(q['e'], edge, 1); g.DrawArrays(4, 0, b[1]); s._flat()
    def _glass(s):
        """Flat on the glass: buttons and words."""
        g = s.g; game = s.game; words = s.words; g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.Disable(0x0B71); g.Disable(0x0B44); g.DepthMask(1); px = max(18, s.ph//40); s._flat(); q = s.rect[1]
        def put(t, x, y, k=1.): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(q['k'], 1, 1, 1, k); g.Uniform4f(q['q'], -1+36/s.pw*2 if x == -1 else 1-a-36/s.pw*2 if x == 1 else x-a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        top = 1-36/s.ph*2; put(s.text(words['close'], px), 1, top)
        if s.playing and s.over is None:
            t0 = s._shelf(); tall = s.ph-t0; a, b = s._row()[2:]; row = lambda t, v: 1-(t0+tall*v-t[2]/2)*2/s.ph; mid = a/s.pw-1; n = '%d / %d' % (game.fixed, game.size); put(s.text(n, int(px*1.2)), -1, top)
            t = s.text('\u2039', px*2); put(t, mid, row(t, .30), 1. if s.slide > 1 else .35); t = s.text('\u203a', px*2); put(t, -mid, row(t, .30), 1. if s.slide < s._most()-1 else .35)
            t = s.text(words['edges'], int(px*.95), '#a4563e' if game.only_edges else '#20463f', int(a*.8)); put(t, mid, row(t, .76))
            if game.turned: t = s.text(words['turn'], int(px*.95), '#a4563e', int(a*.8)); put(t, -mid, row(t, .76), 1. if s.chosen is not None else .45)
        if time.monotonic() < s.toast[1]:
            t = s.text(s.toast[0], int(px*1.15))
            if s.playing and s.over is None: put(t, 0, 1-(s._shelf()-t[2]-px*.6)*2/s.ph)
            else: put(t, 0, -1+(60+2*t[2])/s.ph)
        g.DisableVertexAttribArray(0)
    def disc(s):
        """A plain round disc for the sun."""
        if 'disc' not in s.tex: im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor('white')); q.drawEllipse(6, 6, 244, 244); q.end(); s.tex['disc'] = s.upload(im, False)
        return s.tex['disc']
