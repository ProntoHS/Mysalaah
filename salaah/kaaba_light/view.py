"""Light to the Ka'bah on the big screen: a rooftop under the sky, the mihrab that turns, the beam of light, and the globe.

Written for OpenGL ES 2 (Raspberry Pi 4). It draws with whichever Qt the app is using (qt.py); by itself, PyQt6.
LightView is a window of its own. It knows nothing about the 7" screen or the rest of the app: it only sends the
signals listed in the class, and is told things through its methods. Cities, directions and rules are in game.py.

On the roof, north is +z, east -x, south -z and west +x, and you stand behind the mihrab and turn with it.
The globe is a ball of radius 1 with the North Pole at the top. Only one of the two places is ever drawn.
"""
import json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from importlib import import_module
from .qt import API, ASSETS, Qt, QtCore, QtGui, Signal
from .game import Game, CITIES, KAABA, SPOT_ON, RAD, along, arc, bearing, km, off, point
QOpenGLWindow = import_module(API+'.QtOpenGL').QOpenGLWindow

DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'world.json'), encoding='utf-8') as _f: WORLD = json.load(_f)
SWIPE = 110.                   # degrees turned by one finger stroke right across the screen
NUDGE = 5.                     # degrees for each tap on an arrow button
TAP_SLOP = 16                  # a touch that moves less than this many pixels is a tap, not a drag
LIFT = 2.3                     # seconds on the roof after the light is sent, before the globe
STEPS = 72                     # pieces in each line of light on the globe
FONT = 'Sans Serif'; ARABIC_FONT = 'Noto Naskh Arabic'      # set these to the app's own fonts before opening the window
WRAPPED = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
# The Plough and the North Star: right ascension in hours, declination in degrees
PLOUGH = ((11.062, 61.75), (11.031, 56.38), (11.897, 53.69), (12.257, 57.03), (12.900, 55.96), (13.399, 54.93), (13.792, 49.31)); POLARIS = (2.53, 89.26)
CASSIOPEIA = ((.153, 59.15), (.675, 56.54), (.945, 60.72), (1.430, 60.24), (1.906, 63.67))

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
def on_ball(lat, lon, r=1.): a, b = lat*RAD, lon*RAD; return (r*math.cos(a)*math.cos(b), r*math.sin(a), -r*math.cos(a)*math.sin(b))
def unit(v): n = math.sqrt(sum(q*q for q in v)) or 1.; return tuple(q/n for q in v)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return sum(p*q for p, q in zip(a, b))
def sun_at(lat, hours):
    """Where the sun is this many hours after noon, on a day when day and night are equal: height, and degrees clockwise from north."""
    a, h = lat*RAD, hours*15*RAD; return math.degrees(math.asin(math.cos(a)*math.cos(h))), math.degrees(math.atan2(-math.sin(h), -math.cos(h)*math.sin(a))) % 360

class LightView(QOpenGLWindow):
    changed = Signal()                 # something in the game has changed: redraw the 7", save progress
    landed = Signal(str)               # the light has reached the Ka'bah from this city: show its card
    chimed = Signal(str)               # a one-off sound: 'send', 'lamp', 'nope', 'found' or 'done'
    ended = Signal()                   # the game is finished: time for the last page and the azaan
    broke = Signal(str)                # the graphics could not draw it: give the screens back
    closed = Signal()                  # Close was tapped (the window hides itself first)

    def __init__(self, words, font=None):
        """words: the current language, in the shape of strings/en.json"""
        super().__init__(); s = self; s.words = words; s.font = font or FONT
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setStencilBufferSize(8); f.setSamples(0); f.setSwapInterval(1); s.setFormat(f)
        s.game = Game(); s.playing = False; s.ready = s.running = s.failed = False; s.lab = {}; s.cards = {}; s.arcs = {}; s.far = 0; s.clock = 0.; s.way = 180.; s.tilt = 0.; s.spin = 0.; s.begin()
        s.earth_picture = QtGui.QImage(os.path.join(DATA, 'earth.png')); s.pw, s.ph, s.asp = 1920, 1200, 1.6; s.matrix(); s.last = time.perf_counter(); s.frameSwapped.connect(s._next)

    # ---- what the app calls ----
    def start(self):
        """Begin (or carry on) drawing. Call after showFullScreen()."""
        self.running = True; self.last = time.perf_counter(); self.update()
    def stop(self):
        """Stop drawing: uses no processor or graphics time until start()."""
        self.running = False
    def begin(self):
        s = self; s.press = None; s.toast = ('', 0); s.waiting = s.finished = False; s.sent = None; s.at_globe = not s.playing; s.sun_up = -10.; s.tg = 0.; s.beam = None; s.shown = None; s.dark = 0.; s.turning = None; s.bursts = []; s.lit = []; s.spin = 0.; s.look = 0.; s.shake = ['', 9.]
        s.orbit = None; s.deal = s.clock
    def play(self, mode, rnd=random):
        """'light', 'where' or 'sky': a new game. 'on': carry on with the one that was saved."""
        s = self
        if mode != 'on': s.game.new(mode, rnd)
        s.playing = True; s.begin(); s.lit = list(s.game.list[:s.game.at]); s._stand(); s.tell(s.words['go'][s.game.mode], 8); s.changed.emit()
    def menu(self): self.playing = False; self.begin(); self.changed.emit()
    def hint(self): self.game.hint(); self.changed.emit()
    def carry_on(self):
        """'Next' was tapped on the card."""
        s = self
        if not s.waiting: return
        s.waiting = False; s.toast = ('', 0)
        if s.game.done: s._finish(); return
        s.fade(lambda: s._stand()); s.changed.emit()
    def progress(self): return self.game.dump()
    def restore(self, d): ok = self.game.load(d or {}); self.begin(); self.changed.emit(); return ok
    def set_words(self, words, font=None):
        """Change language while open."""
        self.words = words; self.font = font or self.font
        if self.ready: self.makeCurrent(); self._drop(); self.doneCurrent()
        self.lab = {}; self.cards = {}
    def _drop(self):
        for t in list(self.lab.values())+list(self.cards.values()): self.g.DeleteTextures(1, byref(c_uint(t[0])))
        self.lab = {}; self.cards = {}
    def city(self, c): return self.words['cities'][c]['name'] if c != 'home' or not self.words.get('home_name') else self.words['home_name']
    def tell(self, words, secs=5): self.toast = (words, time.monotonic()+secs)

    # ---- the game ----
    def _stand(self):
        """On the roof in the next city."""
        s = self; g = s.game; c = g.target; s.at_globe = False; s.sent = s.beam = None; s.shown = None; s.way = g.start; s.tilt = s.look = 0.; s.turning = None; s.deal = s.clock; s.tg = 0.
        s.lat, s.lon, s.around = g.place(c); r = random.Random(c+str(g.seed)); s.sky_ = {'noon': ('sun', 0.), 'sunrise': ('sun', -5.72), 'sunset': ('sun', 5.72), 'star': ('dark', -14.)}.get(g.sign) or ('dark', r.choice((-3.5, -5., -7.5, -10., -13.))); s.sun_up = sun_at(s.lat, s.sky_[1])[0] if s.sky_[0] == 'sun' else s.sky_[1]
    @property
    def busy(self): return not self.playing or self.at_globe or self.waiting or self.finished or self.sent is not None or self.dark > .02 or self.game.done
    def nudge(self, d): self.turning = [self.way, d, 0.]
    def send(self):
        """'Send the light' was tapped."""
        s = self; g = s.game
        if s.busy or g.mode == 'where': return
        if s.turning: s.way = (s.turning[0]+s.turning[1]) % 360; s.turning = None
        c = g.target; way = s.way; ok, star, d = g.send(way); s._shoot(c, ok, way, d)
    def choose(self, c):
        """In 'Where am I?', a city was tapped."""
        s = self; g = s.game
        if s.busy or g.mode != 'where' or c in g.gone: return
        here = g.target; ok, star = g.choose(c)
        if ok: return s._shoot(here, True, g.way(here), 0.)
        s.shake = [c, 0.]; s.chimed.emit('nope'); s.tell(s.words['not_city'].format(city=s.city(c), point=s.words['points_in'][point(g.way(c))]), 7); s.changed.emit()
    def _shoot(self, c, ok, way, d):
        s = self; here = s.game.place(c); s.sent = 0.; s.toast = ('', 0); s.chimed.emit('send'); s.look = 0. if ok else s.look
        if ok: s.way_to = bearing(here); s.beam = dict(c=c, ok=True, way=s.way_to, far=arc(here), spot=abs(d) <= SPOT_ON)
        else: end = along(here, way, arc(here)); s.way_to = None; s.beam = dict(c=c, ok=False, way=way, far=arc(here), miss=km(end), d=d, end=end)
    def fade(self, do): self.dark = .001; self.then = do
    def _up(self):
        """From the roof to the globe."""
        s = self; s.at_globe = True; s.tg = 0.; s.sent = None; b = s.beam; a = s.game.place(b['c']); mid = along(a, b['way'], b['far']/2)
        if not b['ok']: q = unit([p+r for p, r in zip(on_ball(*mid), on_ball(*along(a, bearing(a), b['far']/2)))]); mid = (math.degrees(math.asin(q[1])), math.degrees(math.atan2(-q[2], q[0])))
        s.orbit = [a[0], a[1], 1.55]; s.goal = [max(-50., min(62., mid[0])), mid[1], 2.15+1.35*min(1., b['far']/2.1)]; s.time = 1.5+1.3*b['far']; s.spin = 0.
    def _arrive(self):
        s = self; b = s.beam; b['done'] = True
        if b['ok']:
            s.lit.append(b['c']); s.waiting = True; s.shown = b['c']; s.bursts.append([on_ball(*KAABA, 1.02), 0.]); w = s.words; s.tell(w['right_city'].format(city=s.city(b['c'])) if s.game.mode == 'where' else w['spot_on' if b['spot'] else 'right'], 8); s.chimed.emit('found' if b['spot'] else 'lamp'); s.landed.emit(b['c']); s.changed.emit()
        else:
            w = s.words; d = b['d']; s.chimed.emit('nope'); s.tell(w['missed'].format(km='{:,}'.format(int(round(b['miss'], -1 if b['miss'] < 1000 else -2))))+' '+w['turn'][('far_' if abs(d) > 60 else '')+('left' if d > 0 else 'right')], 9); s.changed.emit()
    def _finish(self):
        """Every light at once, and the world turning."""
        s = self; s.finished = True; s.beam = None; s.shown = None; s.goal = [18., KAABA[1], 3.1]; s.spin = 0.; s.bursts += [[on_ball(*KAABA, 1.02), -.4*i] for i in range(5)]; s.tell(s.words['end'][s.game.mode], 10); s.chimed.emit('done'); s.ended.emit(); s.changed.emit()

    # ---- every frame ----
    def _next(self):
        if self.running and self.isVisible(): self.update()
    # An error while drawing would take the whole app down, and this is the one part that depends on the graphics driver. So it says it is broken instead.
    def _broke(self, why):
        if self.failed: return
        self.failed = True; self.running = False; print(f'kaaba light: {why!r}', file=sys.stderr); QtCore.QTimer.singleShot(0, lambda: self.broke.emit(str(why)))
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
        s = self; s.clock += dt; s.shake[1] += dt
        for b in s.bursts: b[1] += dt
        s.bursts = [b for b in s.bursts if b[1] < 2.2]
        if s.dark:                                                             # a short fade to the night sky and back, between the roof and the globe
            was = s.dark; s.dark += dt/.45
            if was < 1 <= s.dark: then, s.then = s.then, None; then()
            if s.dark >= 2: s.dark = 0.
        if s.turning:
            q = s.turning; q[2] += dt/.25; s.way = (q[0]+q[1]*ease(q[2])) % 360
            if q[2] >= 1: s.turning = None
        if s.at_globe:
            if not s.playing: s.spin += dt*5; return
            s.tg += dt; k = 1-math.exp(-dt*1.5)
            if s.orbit: s.orbit = [s.orbit[0]+(s.goal[0]-s.orbit[0])*k, s.orbit[1]+off(s.goal[1], s.orbit[1])*k, s.orbit[2]+(s.goal[2]-s.orbit[2])*k]
            if s.finished and not s.press: s.spin += dt*7*ease((s.tg-3)/3) if s.tg > 3 else 0
            b = s.beam
            if b and not b.get('done') and s.tg >= .5+s.time: s._arrive()
            if b and not b['ok'] and b.get('done') and s.tg >= s.time+4.2 and not s.dark: s.fade(s._back)
        elif s.sent is not None:
            s.sent += dt
            if s.way_to is not None: s.way = (s.way+off(s.way_to, s.way)*(1-math.exp(-dt*6))) % 360
            if s.sent > LIFT-.45 and not s.dark: s.fade(s._up)
        elif not s.press and s.game.mode == 'where': s.look *= max(0., 1-dt*1.1)
    def _back(self):
        """After a miss: back on the same roof, facing the same way."""
        s = self; way = s.way; t = s.toast; s._stand(); s.way = way; s.toast = (t[0], time.monotonic()+5); s.changed.emit()

    # ---- touch (Qt turns single touches into mouse events) ----
    def _ndc(self, e): return e.position().x()/self.width()*2-1, 1-e.position().y()/self.height()*2
    def mousePressEvent(self, e): s = self; s.press = (e.position().x(), e.position().y(), s.way, s.tilt, s.look, s.spin); s.far = 0
    def mouseMoveEvent(self, e):
        s = self
        if not s.press: return
        dx, dy = e.position().x()-s.press[0], e.position().y()-s.press[1]; s.far = max(s.far, math.hypot(dx, dy))
        if s.far <= TAP_SLOP: return
        if s.at_globe: s.spin = s.press[5]-dx/s.width()*120; return
        if s.busy: return
        s.turning = None; s.tilt = max(0., min(30., s.press[3]+dy/s.height()*60)) if s.game.sign == 'star' or s.press[3] else s.tilt
        if s.game.mode == 'where': s.look = max(-170., min(170., s.press[4]-dx/s.width()*SWIPE))
        else: s.way = (s.press[2]-dx/s.width()*SWIPE) % 360
    def mouseReleaseEvent(self, e):
        s = self
        if not s.press: return
        s.press = None
        if s.far <= TAP_SLOP and s.ready: s.tap(*s._ndc(e))
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self._close()
    def _close(self): self.stop(); self.hide(); self.closed.emit()
    def _slots(self):
        """The city cards along the bottom: (city, middle x, middle y, width, height), in screen pixels from the middle of the bottom edge."""
        s = self; l = s.game.options() if not s.busy else []; h = s.ph*.25; w = min(h*1.3, s.pw*.96/max(1, len(l))/1.06); return [(a, (i-(len(l)-1)/2)*w*1.06, 18+h/2, w, h) for i, a in enumerate(l)]
    def tap(self, X, Y):
        """X, Y from -1 to 1, up is positive."""
        s = self; px = max(18, s.ph//40); t = s.lab.get((s.words['close'], px, '#20463f'), (0, 160, 60)); x, y = X*s.pw/2, (Y+1)*s.ph/2
        if X > 1-2*(t[1]+70)/s.pw and Y > 1-2*(t[2]+70)/s.ph: return s._close()
        if not s.playing: return s.tell(s.words['hello'], 5)
        if s.waiting: return s.carry_on() if s.tg > s.time+1.2 else None
        if s.busy: return
        for a, cx, cy, w, h in s._slots():
            if abs(x-cx) < w*.53 and abs(y-cy) < h*.55: return s.choose(a)
        if s.game.mode == 'where' or y > s.ph*.18: return
        if X < -.66: s.nudge(-NUDGE if X < -.825 else NUDGE)
        elif X > .42: s.send()

    # ---- set-up ----
    def _build(self):
        s = self; cx = s.context(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = cx.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's']); s.star = s.prog(STAR_V, STAR_F, [b'p'], [b'm', b'z', b'k'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's']); s.rect = s.prog(RECT_V, TINT_F, [b'p'], [b'q', b'k', b's'])
        with open(os.path.join(DATA, 'world.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); s.lab = {}; s.cards = {}; s.arcs = {}
        rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.2*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes()); s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in WORLD['tex'].items()}
        w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True)
        im = QtGui.QImage(64, 4, QtGui.QImage.Format.Format_ARGB32); im.fill(0)
        for x in range(64): d = abs(x-31.5)/31.5; [im.setPixelColor(x, y, QtGui.QColor(255, 255, 255, int(255*min(1, max(0., (1-d))**2.2*.75+(.6 if d < .16 else 0))))) for y in range(4)]
        s.tex['beam'] = s.upload(im, False); s.ready = True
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
    def ribbon(s, a, way, far):
        """A line of light along the shortest path, lying just above the globe. Made once for each line."""
        key = (round(a[0], 3), round(a[1], 3), round(way, 2), round(far, 4))
        if key not in s.arcs:
            if len(s.arcs) > 60: s.arcs = {}
            f = []; lift = min(.10, .05*far)
            for i in range(STEPS+1):
                u = i/STEPS; p = on_ball(*along(a, way, far*u)); q = on_ball(*along(a, way, far*min(1, u+.01)+(.001 if u > .99 else 0))); t = unit([y-x for x, y in zip(p, q)]) if u <= .99 else t; n = cross(p, t); r = 1.006+lift*math.sin(math.pi*u)
                for e in (0, 1): f += [p[j]*r+n[j]*(e-.5) for j in range(3)]+[float(e), u]
            s.arcs[key] = (s.buf(array('f', f).tobytes()), f)
        return s.arcs[key]
    def card(s, c, w, h):
        """One city to choose: a little map with the city and Makkah on it, and its name. Painted once, then kept."""
        w, h = int(w), int(h)
        if (c, w) not in s.cards:
            im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform); C = QtGui.QColor; e = max(3, h//70); th = h*.30
            path = QtGui.QPainterPath(); path.addRoundedRect(QtCore.QRectF(e, e, w-2*e, h-2*e), h*.07, h*.07); q.setClipPath(path); q.fillRect(0, 0, w, h, C('#fdf8ec')); E = s.earth_picture; a = CITIES[c]; box = QtCore.QRectF(0, 0, w, h-th); lat0, lat1, lon0, lon1 = min(a[0], KAABA[0]), max(a[0], KAABA[0]), min(a[1], KAABA[1]), max(a[1], KAABA[1])
            tall = max(28., (lat1-lat0)*1.7, (lon1-lon0)*1.35*box.height()/box.width()); tall = min(tall, 176.); wide = tall*box.width()/box.height(); cy, cx = max(-88+tall/2, min(88-tall/2, (lat0+lat1)/2)), max(-180+wide/2, min(180-wide/2, (lon0+lon1)/2)) if wide < 360 else 0.
            if wide > 360: wide = 360.; tall = wide*box.height()/box.width()
            k = E.width()/360; q.drawImage(box, E, QtCore.QRectF((cx-wide/2+180)*k, (90-cy-tall/2)*k, wide*k, tall*k)); at = lambda p: QtCore.QPointF((p[1]-cx+wide/2)/wide*box.width(), (cy+tall/2-p[0])/tall*box.height())
            for p, col, r in ((KAABA, '#ffd257', .055), (a, '#e8503f', .05)): q.setPen(QtGui.QPen(C('#fffaf0'), max(2, h*.012))); q.setBrush(C(col)); q.drawEllipse(at(p), h*r, h*r)
            q.setClipping(False); q.setPen(QtGui.QPen(C('#d99a2b'), e)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(path); f = QtGui.QFont(s.font); f.setWeight(QtGui.QFont.Weight.DemiBold); px = int(h*.125); r = QtCore.QRect(int(h*.05), int(h-th), int(w-h*.1), int(th-e))
            while px > 9:
                f.setPixelSize(px); q.setFont(f)
                if q.fontMetrics().horizontalAdvance(s.city(c)) <= r.width(): break
                px -= 1
            q.setPen(C('#20463f')); q.drawText(r, Qt.AlignmentFlag.AlignCenter.value, s.city(c)); q.end(); s.cards[c, w] = (s.upload(im, False, False), w, h)
        return s.cards[c, w]

    # ---- drawing ----
    def matrix(s):
        asp = s.pw/s.ph
        if s.at_globe:
            if s.playing and s.orbit: la, lo, d = s.orbit
            else: la, lo, d = 20., 30., 3.0
            c = on_ball(la, lo+s.spin); s.fwd = tuple(-v for v in c); s.right = unit(cross(s.fwd, (0, 1, 0))); s.up = cross(s.right, s.fwd); s.eye = tuple(v*d for v in c); half = 27.; n, r = .05, 20.
        else:
            h = (s.way+s.look)*RAD; up = ease((s.sent or 0.)/LIFT)**2 if s.sent else 0.; star = s.game.sign == 'star'; pit = (15.+s.tilt if star else 5. if s.game.mode != 'sky' or s.sky_[1] else -9.)*(1-up)-34*up; pit *= RAD; f = (-math.sin(h), 0, math.cos(h)); cp, sp = math.cos(pit), math.sin(pit)
            s.fwd = (f[0]*cp, sp, f[2]*cp); s.right = unit(cross(s.fwd, (0, 1, 0))); s.up = cross(s.right, s.fwd); s.eye = (-f[0]*(3.5+16*up), 2.5+34*up, -f[2]*(3.5+16*up)); half = 33.; n, r = .3, 420.
        f = 1/math.tan(half*RAD); s.asp, s.foc = asp, f; P = [f/asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]; V = []
        for c in range(3): V += [s.right[c], s.up[c], -s.fwd[c], 0]
        s.vp = mul(P, V+[-dot(s.eye, s.right), -dot(s.eye, s.up), dot(s.eye, s.fwd), 1]); s.rot = mul(P, V+[0, 0, 0, 1]); return s.vp
    def draw(s):
        g = s.g; vp = s.matrix(); w = s.clock; globe = s.at_globe
        g.BindFramebuffer(FB, s.defaultFramebufferObject()); g.Viewport(0, 0, s.pw, s.ph); g.DepthMask(1); g.ClearColor(.02, .035, .10, 1); g.Clear(0x4500); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0405); g.Disable(0x0BE2)
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(k):
            g.BindBuffer(ARR, s.vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        s.tools = mat, arrays; s.state = ['', None]
        if globe: s._globe(g, vp, w, mat, arrays)
        else: s._roof(g, vp, w, mat, arrays)
        s._glass(g, w)
    def part(s, name, looks, L, at=(0, 0, 0), turn=None, size=1., blend=0):
        """Draw one part of the world: moved to `at`, turned by three directions (its own x, y and z), and made bigger or smaller."""
        g = s.g; mat = s.tools[0]; u = s.world[1]; vp = s.vp; X, Y, Z = turn or ((1, 0, 0), (0, 1, 0), (0, 0, 1)); mat(u['m'], mul(vp, [*(v*size for v in X), 0, *(v*size for v in Y), 0, *(v*size for v in Z), 0, *at, 1])); e = [s.eye[i]-at[i] for i in range(3)]
        g.Uniform3f(u['e'], dot(e, X)/size, dot(e, Y)/size, dot(e, Z)/size); g.Uniform3f(u['L'], dot(L, X), dot(L, Y), dot(L, Z))
        for q in WORLD['parts'][name]:
            if q['blend'] != blend: continue
            if q['lit'] != s.state[1]: s.state[1] = q['lit']; g.Uniform4f(u['w'], *looks[q['lit']])
            g.BindTexture(TEX2D, s.tex[q['tx']]); g.DrawArrays(4, q['first'], q['n'])
    def _sprites(s, g, vp, mat):
        for i in (1, 2, 3): g.DisableVertexAttribArray(i)
        p, q = s.spr; g.UseProgram(p); mat(q['m'], vp); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in s.right)); g.Uniform3f(q['h'], *(v*b for v in s.up)); g.DrawArrays(5, 0, 4)
        def lay(o, r, h): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r); g.Uniform3f(q['h'], *h); g.DrawArrays(5, 0, 4)
        def tint(*k): g.Uniform4f(q['k'], *k)
        return bill, lay, tint
    def _night(s, g, mat, lat, turn, k):
        """The stars, going round the North Star, which stands as high above the north as you are north of the equator."""
        l = lat*RAD; pole = (0, math.sin(l), math.cos(l)); m = (0, math.cos(l), -math.sin(l)); c, d = math.cos(turn), math.sin(turn); A = (d, c*m[1], c*m[2]); B = (-c, d*m[1], d*m[2]); R = [*A, 0, *pole, 0, *B, 0, 0, 0, 0, 1]
        if k > .01: p, u = s.star; g.UseProgram(p); mat(u['m'], mul(s.rot, R)); g.BlendFunc(0x0302, 1); g.Uniform1f(u['k'], k); g.Uniform1f(u['z'], s.ph/700); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(ARR, s.dots); g.VertexAttribPointer(0, 4, 0x1406, 0, 0, None); g.DrawArrays(0, 0, 1100)
        def star(ra, dec): a, e = ra*15*RAD, dec*RAD; v = (math.cos(e)*math.cos(a), math.sin(e), math.cos(e)*math.sin(a)); return tuple(A[i]*v[0]+pole[i]*v[1]+B[i]*v[2] for i in range(3))
        return star
    def _roof(s, g, vp, w, mat, arrays):
        game = s.game; kind, at = s.sky_; up, way = sun_at(s.lat, at) if kind == 'sun' else (at, bearing_of_sunset(s.lat)); light = up; morning = 1. if kind == 'sun' and at < 0 else 0.; L = towards(max(up, -2.), way); c = sky_at(light, morning)
        n = math.hypot(L[0], L[2]) or 1; Y = (L[0]/n, L[2]/n) if up < 80 else (0, -1); sunlit = ease((up+.4)/2.2); night = c['stars']; dusk = ease((3-light)/8); S = tuple(v*sunlit for v in c['S']); k = 1+.28*night; A = tuple(v*k for v in c['A']); B = tuple(A[i]*(.62, .58, .54)[i]+S[i]*.1 for i in range(3)); star_ = game.sign == 'star'
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); arrays(4)
        for q, v in (('S', S), ('A', A), ('B', B), ('H', c['H']), ('G', c['G'])): g.Uniform3f(u[q], *v)
        g.Uniform2f(u['y'], *Y); warm = [.30+.70*dusk, .36+.46*dusk, .42+.06*dusk]; sea = [(c['Z'][i]*.62+c['H'][i]*.30)*(.7, .88, .92)[i] for i in range(3)]; looks = {0: (1, 1, 1, 0), 1: (0, 0, 0, 0), 2: (*warm, 1), 3: (*sea, 1), 4: (*warm, 1)}
        P = lambda name, **k: s.part(name, looks, L, **k); h = s.way*RAD; f = (-math.sin(h), 0, math.cos(h)); turn = ((-f[2], 0, f[0]), (0, 1, 0), (-f[0], 0, -f[2])); a = s.around
        P('roof'); P('mihrab', at=(f[0]*3.5, 0, f[2]*3.5), turn=turn); P('town')
        if game.mode != 'sky' or s.sent: P('rose')
        if game.mode == 'sky': P('stick')
        else: P('mat', at=(f[0]*.7, .02, f[2]*.7), turn=turn)
        P('water') if 's' in a else P('townw')
        for q, name in (('p', 'palms'), ('f', 'firs'), ('h', 'hills'), ('t', 'tall')):
            if q in a: P(name)
        if 't' in a and 's' not in a: P('tallw')
        # the sky, behind everything
        p, q = s.sky; g.UseProgram(p); arrays(1); mat(q['m'], s.rot); g.CullFace(0x0404); g.DepthMask(0)
        for k in 'HGZ': g.Uniform3f(q[k], *c[k])
        g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], c['h']); g.DrawArrays(4, *WORLD['things']['sky']); g.Enable(0x0BE2)
        star = s._night(g, mat, s.lat, (19.3*15)*RAD, night); p, q = s.dome; g.UseProgram(p); arrays(2); g.Uniform1i(q['s'], 0)
        g.BlendFunc(0x0302, 0x0303); tint_ = [min(1, .25*c['Z'][i]+.35*c['H'][i]+.5*c['G'][i]) for i in range(3)]; t = w*.0012; mat(q['m'], mul(s.rot, [math.cos(t), 0, -math.sin(t), 0, 0, 1, 0, 0, math.sin(t), 0, math.cos(t), 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *tint_, (.85-.6*night)*(.25 if star_ else 1)); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, *WORLD['things']['sky']); g.CullFace(0x0405)
        bill, lay, tint = s._sprites(g, vp, mat); g.Disable(0x0B44); LAMP = (1, .80, .46); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); far = lambda v, r=190: tuple(s.eye[i]+v[i]*r for i in range(3))
        if kind == 'sun':
            low = (1-ease(up/12))*1.2; sun = far(towards(up-low, way)); red = ease(up/14); col = (1, .62+.36*red, .28+.56*red); tint(*col, .5); bill(sun, 120); tint(*col, .7); bill(sun, 40); lift = ease(up/8); tint(1, .93+.07*lift, .74+.24*lift, 1); g.BindTexture(TEX2D, s.disc()); g.BlendFunc(0x0302, 0x0303); bill(sun, 13)
            long = min(6.6, 1.42/math.tan(max(up, 1.)*RAD)); g.BindTexture(TEX2D, s.tex['']); tint(.10, .10, .24, .5); d = (-L[0]/n, -L[2]/n); lay((d[0]*long/2, .03, d[1]*long/2), (d[1]*.17, 0, -d[0]*.17), (d[0]*long, 0, d[1]*long)); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            if long < 6.5: tint(1, .80, .30, .7); lay((d[0]*long, .05, d[1]*long), (.5, 0, 0), (0, 0, -.5))
        if star_:                                                              # the Plough, and the star it points to
            pole = far(star(*POLARIS)); t = .85+.15*math.sin(w*2.3); tint(1, .97, .86, .95*t); bill(pole, 11); tint(1, 1, 1, 1); bill(pole, 3.6)
            for q in PLOUGH: tint(.86, .92, 1, .9); bill(far(star(*q)), 7); tint(1, 1, 1, 1); bill(far(star(*q)), 2.4)
            for q in CASSIOPEIA: tint(.86, .92, 1, .55); bill(far(star(*q)), 5); tint(1, 1, 1, .8); bill(far(star(*q)), 1.8)
            if game.clue > 0:
                a1, b1 = star(*PLOUGH[0]), star(*POLARIS)
                for i in range(1, 9): tint(1, .84, .4, .55+.35*math.sin(w*4-i)); bill(far(unit([a1[j]+(b1[j]-a1[j])*i/9 for j in range(3)])), 1.7)
        if dusk > .02: [(tint(*LAMP, .5*dusk), bill((f[0]*3.5+e*f[2]*.86, 2.42, f[2]*3.5-e*f[0]*.86), 1.0)) for e in (-1, 1)]
        if s.sent is not None:                                                  # the light leaves
            t = s.sent; k = ease(t/.35); o = (f[0]*3.5, 1.75, f[2]*3.5); tint(1, .86, .5, .9*k); bill(o, 3.4+.5*math.sin(w*20)); tint(1, 1, .9, k); bill(o, 1.3); long = 260*ease((t-.3)/.8)**2
            if long > .5: g.BindTexture(TEX2D, s.tex['beam']); m = tuple(o[i]+f[i]*long/2 for i in range(3)); side = (f[2], 0, -f[0]); [(tint(*q), lay(m, tuple(v*z for v in r), tuple(v*long for v in f))) for r in (side, (0, 1, 0)) for q, z in (((1, .82, .42, .8), 1.5), ((1, 1, .92, 1), .45))]
        g.BlendFunc(0x0302, 0x0303); tint(1, 1, 1, .95)
        if game.mode != 'sky' or (s.sent or 0) > .3 or (star_ and game.clue > 0):
            for i, a in enumerate(('n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw')):
                if game.mode == 'sky' and not s.sent and a != 'n': continue
                if game.mode == 'sky' and not s.sent: v = star(*POLARIS); t = s.text(s.words['north_star'], 40); o = far(v, 60); o = (o[0], o[1]+3.4, o[2]); z = 2.7
                else: b = i*45*RAD; o = (-math.sin(b)*6.7, 1.5 if i % 2 == 0 else 1.35, math.cos(b)*6.7); t = s.text(s.words['points'][a], 40, '#a4563e' if a == 'n' else '#20463f'); z = .50 if i % 2 == 0 else .34
                v = [o[j]-s.eye[j] for j in range(3)]; d = dot(v, s.fwd)
                if d < 3 or abs(dot(v, s.right))/d*s.foc/s.asp > .93: continue                     # behind you, or cut off by the edge
                g.BindTexture(TEX2D, t[0]); bill(o, z*t[1]/t[2], z)
    def _globe(s, g, vp, w, mat, arrays):
        game = s.game; right, up = s.right, s.up; L = unit([-s.fwd[i]*.75-right[i]*.45+up[i]*.5 for i in range(3)]); g.Enable(0x0BE2); g.DepthMask(0); s._night(g, mat, 40., w*.004+s.spin*.004, .8); bill, lay, tint = s._sprites(g, vp, mat); d = math.sqrt(dot(s.eye, s.eye)); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow']); tint(.30, .66, .74, .55); bill((0, 0, 0), 4.3*d/math.sqrt(d*d-1)); tint(.45, .85, .9, .35); bill((0, 0, 0), 3.2*d/math.sqrt(d*d-1))
        g.Disable(0x0BE2); g.DepthMask(1); p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); arrays(4); looks = {0: (1, 1, 1, 0), 1: (0, 0, 0, 0), 2: (1, 1, 1, 0), 3: (1, 1, 1, 0), 4: (1, .86, .5, 1)}
        for q, v in (('S', (.72, .70, .64)), ('A', (.34, .38, .46)), ('B', (.26, .30, .40)), ('H', (0, 0, 0)), ('G', (0, 0, 0))): g.Uniform3f(u[q], *v)
        g.Uniform2f(u['y'], 0, 1); s.part('earth', looks, L); K = on_ball(*KAABA); e = unit(cross((0, 1, 0), K)); nn = cross(K, e); big = .075 if s.playing else .085; s.part('kaaba', looks, L, at=tuple(v*.999 for v in K), turn=(e, K, tuple(-v for v in nn)), size=big)
        # lines of light
        g.Enable(0x0BE2); g.BlendFunc(0x0302, 1); g.DepthMask(0); g.Disable(0x0B44); p, q = s.dome; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.BindTexture(TEX2D, s.tex['beam']); [g.DisableVertexAttribArray(i) for i in (2, 3)]; g.EnableVertexAttribArray(0); g.EnableVertexAttribArray(1); heads = []
        b = s.beam; shown = list(CITIES) if not s.playing else [c for c in s.lit if not (b and b['c'] == c)]
        def line(a, way, far, part, col, wide):
            vb, f = s.ribbon(a, way, far); n = max(0, min(STEPS, int(math.ceil(part*STEPS))));
            if n < 1: return
            g.BindBuffer(ARR, vb); mat(q['m'], vp); g.VertexAttribPointer(0, 3, 0x1406, 0, 20, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 20, 12)
            for k, z in wide: s._widen(g, vb, f, z); g.Uniform4f(q['k'], *col, k); g.DrawArrays(5, 0, (n+1)*2)
        for i, c in enumerate(shown): a = game.place(c); line(a, bearing(a), arc(a), 1., (1, .80, .40), ((.62 if s.playing else .5, .016),)); heads.append((a, .05, (1, .86, .5), .9))
        if b:
            a = game.place(b['c']); part = ease((s.tg-.5)/s.time)*.5+.5*max(0, min(1, (s.tg-.5)/s.time)); fade = 1. if b['ok'] else max(.35, 1-max(0, s.tg-s.time-1.5)/3)
            line(a, b['way'], b['far'], part, (1, .84, .46) if b['ok'] else (1, .50, .38), ((.75*fade, .05), (1.*fade, .018))); heads.append((a, .09, (1, .55, .42), 1.)); tip = along(a, b['way'], b['far']*part); heads.append((tip, .13 if part < 1 else .09, (1, .95, .8), 1.*fade))
        g.Enable(0x0B44); bill, lay, tint = s._sprites(g, vp, mat); g.BindTexture(TEX2D, s.tex['glow'])
        for a, z, col, k in heads: o = on_ball(a[0], a[1], 1.02); tint(*col, k); bill(o, z); tint(1, 1, 1, k); bill(o, z*.4)
        k = .55+.12*math.sin(w*2.2)+(.35 if s.finished or (b and b['ok'] and b.get('done')) else 0); o = on_ball(*KAABA, 1.05); tint(1, .82, .42, min(1, k)); bill(o, .30+.10*k); g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex['star'])
        for o, t in s.bursts:
            if t < 0: continue
            for i in range(14): a = i*2.4; v = (.10+.05*(i % 3)); tint(1, 1, 1, max(0, 1-t/1.8)); bill(tuple(o[j]+(right[j]*math.cos(a)+up[j]*math.sin(a))*v*t+o[j]*.04*t for j in range(3)), .05*(1-t/2.6))
        g.Disable(0x0B71); tint(1, 1, 1, .95); names = [(KAABA, s.words['makkah'], '#8a5a14')] if s.playing else []
        if b: names.append((game.place(b['c']), s.city(b['c']), '#20463f'))
        elif s.finished: names += [(game.place(c), s.city(c), '#20463f') for c in s.lit]
        for a, t, col in names:
            o = on_ball(a[0], a[1], 1.0); v = [s.eye[i]-o[i] for i in range(3)]
            if dot(o, v) < .12: continue                                       # round the back
            t = s.text(t, 40, col); g.BindTexture(TEX2D, t[0]); z = .030*math.sqrt(dot(v, v)); below = -1 if col != '#20463f' or (b and a[0] < KAABA[0]) else 1; below = -1 if b and a[0] < KAABA[0] and col == '#20463f' else 1 if col == '#20463f' else (1 if b and game.place(b['c'])[0] < KAABA[0] else -1); bill(tuple(o[i]*1.02+up[i]*below*z*(1.35 if col == '#20463f' else 1.9) for i in range(3)), z*t[1]/t[2], z)
        g.Enable(0x0B71)
    def _widen(s, g, vb, f, z):
        """The lines are kept one unit wide; this makes one as wide as it should be drawn. Only when the width changes."""
        s.wide = getattr(s, 'wide', {})
        if s.wide.get((vb, z)) is None:
            o = array('f', f)
            for i in range(0, len(f), 10): 
                for j in range(3): m = (f[i+j]+f[i+5+j])/2; h = (f[i+5+j]-f[i+j])*z/2; o[i+j] = m-h; o[i+5+j] = m+h
            s.wide[vb, z] = s.buf(o.tobytes())
        g.BindBuffer(ARR, s.wide[vb, z]); g.VertexAttribPointer(0, 3, 0x1406, 0, 20, None); g.VertexAttribPointer(1, 2, 0x1406, 0, 20, 12)
    def _glass(s, g, w):
        """Flat on the glass: buttons, cards and words."""
        game = s.game; words = s.words; g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.Disable(0x0B71); g.DepthMask(1); px = max(18, s.ph//40); p, q = s.rect; g.UseProgram(p); g.Uniform1i(q['s'], 0); g.BindBuffer(ARR, s.qb); g.EnableVertexAttribArray(0); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]
        if s.dark: g.BindTexture(TEX2D, s.tex['']); g.Uniform4f(q['k'], .02, .035, .10, s.dark if s.dark < 1 else 2-s.dark); g.Uniform4f(q['q'], -1, -1, 2, 2); g.DrawArrays(5, 0, 4)
        def put(t, x, y, k=1.): g.BindTexture(TEX2D, t[0]); a, b = 2*t[1]/s.pw, 2*t[2]/s.ph; g.Uniform4f(q['k'], 1, 1, 1, k); g.Uniform4f(q['q'], -1+36/s.pw*2 if x == -1 else 1-a-36/s.pw*2 if x == 1 else x-a/2, y-b, a, b); g.DrawArrays(5, 0, 4)
        top = 1-36/s.ph*2; row = lambda t: -1+(s.ph*.085+t[2]/2)*2/s.ph
        if not s.busy:
            c = game.target; come = ease((w-s.deal)/.35)
            put(s.text(words['ask'][game.mode].format(city=s.city(c), point=words['points_in'][point(game.way(c))]), int(px*1.25)), -1, top)
            for a, x, y, cw, ch in s._slots(): t = s.card(a, cw, ch); jig = 14*math.sin(s.shake[1]*34)*max(0, 1-s.shake[1]/.6) if s.shake[0] == a else 0; put(t, (x+jig)*2/s.pw, -1+(y+ch/2-(1-come)*ch*1.2)*2/s.ph, .34 if a in game.gone else 1.)
            if game.mode == 'where': t = s.text('%s  %d°' % (words['points'][point(s.way)], round(s.way) % 360), int(px*1.2)); put(t, 0, -1+(18+s.ph*.25+16+2*0)*2/s.ph+2*t[2]/s.ph)
            else:
                for t, x in ((s.text('\u2039', px*2), -.90), (s.text('\u203a', px*2), -.75)): put(t, x, row(t))
                t = s.text(words['send'], int(px*1.4), '#a4563e'); put(t, .72, row(t), .88+.12*math.sin(w*3))
                if game.mode == 'light': t = s.text('%s  %d°' % (words['points'][point(s.way)], round(s.way) % 360), int(px*1.3)); put(t, 0, row(t))
        put(s.text(words['close'], px), 1, top)
        if time.monotonic() < s.toast[1]: t = s.text(s.toast[0], int(px*1.15)); put(t, *((-1, top-(px*3.4 if not s.busy else 0)*2/s.ph) if s.playing else (0, -1+(60+2*t[2])/s.ph)))
        g.DisableVertexAttribArray(0)
    def disc(s):
        """A plain round disc for the sun."""
        if 'disc' not in s.tex: im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); im.fill(QtGui.QColor(255, 255, 255, 0)); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QtGui.QColor('white')); q.drawEllipse(6, 6, 244, 244); q.end(); s.tex['disc'] = s.upload(im, False)
        return s.tex['disc']
def bearing_of_sunset(lat): return 262. if lat >= 0 else 278.
