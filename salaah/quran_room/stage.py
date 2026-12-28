"""Draws the Qur'an room into an ordinary picture, or straight on to a window.

OpenGL ES 2 (Raspberry Pi 4), on a surface that is never shown, so the app's own screens, boxes and banner are not affected at
all. If anything goes wrong the stage says so once and gives nothing, and the app opens its list of surahs as it always has.

The wall stands at z 0 and you stand at +z, looking at it. The floor is y 0. Four bookcases stand along it, PITCH apart: 0, 1 and 2 hold the
114 surahs, 38 each in two rows of nineteen, and 3 holds the thirty juz in two rows of fifteen. Each has its own stand in front of it.
"""
import bisect, functools, json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, c_char, addressof, byref, create_string_buffer, cast
from .qt import ASSETS, Qt, QtCore, QtGui

DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'pieces.json'), encoding='utf-8') as _f: PIECES = json.load(_f)
PARTS, SKYBALL, TEX = PIECES['parts'], PIECES['sky'], PIECES['tex']
RAD = math.pi/180
PITCH = 6.4                             # from the middle of one bookcase to the next
EACH = 38; JUZ = 3                      # surahs to a bookcase; the bookcase with the thirty juz
BOARD = (1.90, .98)                     # the tops of the two boards, the upper one first
WIDE, TALL, DEEP = 4.64, .84, .62       # a row of books from end to end; how tall and how deep they stand
FRONT = .672                            # where their spines come to
MADINAN = frozenset((2, 3, 4, 5, 8, 9, 13, 22, 24, 33, 47, 48, 49, 55, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 76, 98, 99, 110))      # these are red and the rest green, as the app's own list has them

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
 CheckFramebufferStatus=(U, U), DeleteBuffers=(None, I, P), ReadPixels=(None, I, I, I, I, U, U, P), PixelStorei=(None, U, I), DeleteFramebuffers=(None, I, P), DeleteRenderbuffers=(None, I, P), StencilFunc=(None, U, I, U), StencilOp=(None, U, U, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte))

class GL: pass
TEX2D, ARR, FB, RB = 0x0DE1, 0x8892, 0x8D40, 0x8D41

# Light is worked out for every corner of every shape, each frame, from where the sun is. Things far away fade into the colour of the sky behind them.
WORLD_V = b"""attribute vec3 p; attribute vec2 u; attribute vec4 c; attribute vec3 n; uniform mat4 m; uniform vec3 e, L, S, A, B, H, G; uniform vec2 y; uniform vec4 w; uniform vec3 q;
varying mediump vec2 t; varying lowp vec4 k; varying lowp vec4 f;
void main(){ gl_Position = m*vec4(p,1.0); t = u; vec3 l = mix(B, A, .5*n.y+.5) + S*max(dot(n,L),0.0); k = vec4(c.rgb*mix(pow(l, vec3(.4545)), w.rgb, w.a), c.a);
 vec3 d = p-e; float r = length(d.xz); float g = max(dot(d.xz, y)/max(r,.01)*.5+.5, 0.0); f = vec4(mix(H, G, g*g*g), clamp((r-q.x)/q.y, 0.0, q.z)); }"""
WORLD_F = b"""precision mediump float; varying mediump vec2 t; varying lowp vec4 k; varying lowp vec4 f; uniform sampler2D s; uniform vec3 v; uniform float d;
void main(){ vec4 q = texture2D(s,t)*k; vec4 o = vec4(mix(q.rgb, f.rgb, f.a), q.a); gl_FragColor = vec4(mix(o.rgb, vec3(clamp((dot(o.rgb, vec3(.30, .59, .11))-v.y)*v.z*mix(1.0, k.a*2.008, d), 0.0, 1.0)), v.x).bgr, 1.0); }"""
SKY_V = b"""attribute vec3 p; uniform mat4 m; uniform vec3 H, G, Z; uniform vec2 y; uniform float h; varying mediump vec3 k;
void main(){ gl_Position = m*vec4(p,1.0); vec3 d = normalize(p); float g = max(dot(normalize(d.xz+vec2(.0001)), y)*.5+.5, 0.0); float v = max(d.y, 0.0);
 k = mix(mix(H, G, g*g*g), Z, 1.0-exp(-v*mix(4.2, h, g*g))); }"""
SKY_F = b"""
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying mediump vec3 k; uniform vec3 v; void main(){ float d = fract(dot(gl_FragCoord.xy, vec2(.7548777,.5698403)))-.5; vec4 o = vec4(k+d/160.0, 1.0); gl_FragColor = vec4(mix(o.rgb, vec3(clamp((dot(o.rgb, vec3(.30, .59, .11))-v.y)*v.z, 0.0, 1.0)), v.x).bgr, o.a); }"""
DOME_V = b"""attribute vec3 p; attribute vec2 u; uniform mat4 m; varying mediump vec2 t; void main(){ gl_Position = m*vec4(p,1.0); t = u; }"""
STAR_V = b"""attribute vec4 p; uniform mat4 m; uniform float z; varying lowp float b; void main(){ gl_Position = m*vec4(p.xyz,1.0); gl_PointSize = max(1.5, p.w*z); b = min(1.0, p.w*z/2.2); }"""
STAR_F = b"""precision mediump float; varying lowp float b; uniform float k; uniform vec3 v; void main(){ vec2 d = gl_PointCoord-.5; vec4 o = vec4(1.0, .98, .90, k*b*clamp(1.6-dot(d,d)*7.0, 0.0, 1.0)); gl_FragColor = vec4(mix(o.rgb, vec3(clamp((dot(o.rgb, vec3(.30, .59, .11))-v.y)*v.z, 0.0, 1.0)), v.x).bgr, o.a); }"""
SPR_V = b"""attribute vec2 p; uniform mat4 m; uniform vec3 o; uniform vec3 r; uniform vec3 h; varying mediump vec2 t;
void main(){ gl_Position = m*vec4(o + r*p.x + h*p.y,1.0); t = p+0.5; }"""
RECT_V = b"""attribute vec2 p; uniform vec4 q; varying mediump vec2 t; void main(){ gl_Position = vec4(q.xy + (p+0.5)*q.zw,0.0,1.0); t = p+0.5; }"""
TINT_F = b"""precision mediump float; varying mediump vec2 t; uniform vec4 k; uniform vec3 v; uniform sampler2D s; void main(){ vec4 o = texture2D(s,t)*k; gl_FragColor = vec4(mix(o.rgb, vec3(clamp((dot(o.rgb, vec3(.30, .59, .11))-v.y)*v.z, 0.0, 1.0)), v.x).bgr, o.a); }"""

def mul(a, b):  # column-major 4x4
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]
class GL: pass
TEX2D, ARR, FB, RB = 0x0DE1, 0x8892, 0x8D40, 0x8D41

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
def mul(a, b):
    """One matrix after another. Written out in full: it runs some fifty times a picture."""
    a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, aa, ab, ac, ad, ae, af = a; out = []
    for i in (0, 4, 8, 12): x, y, z, w = b[i:i+4]; out += (a0*x+a4*y+a8*z+ac*w, a1*x+a5*y+a9*z+ad*w, a2*x+a6*y+aa*z+ae*w, a3*x+a7*y+ab*z+af*w)
    return out
def unit(v): n = math.sqrt(sum(q*q for q in v)) or 1.; return tuple(q/n for q in v)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return sum(p*q for p, q in zip(a, b))
def about(a): c, n = math.cos(a), math.sin(a); return ((c, 0, -n), (0, 1, 0), (n, 0, c))       # a turn about the upright, as three directions
def blend(a, b, t): return tuple(p+(q-p)*t for p, q in zip(a, b))

class Eye:
    """Where you are and which way you look. shift: how far the picture is slid down, so that you see lower while upright things stay upright."""
    __slots__ = 'x', 'y', 'z', 'yaw', 'pit', 'wide', 'tall', 'shift'
    def __init__(self, x, y, z, yaw=0., pit=0., wide=.72, tall=.41, shift=0.): self.x, self.y, self.z, self.yaw, self.pit, self.wide, self.tall, self.shift = x, y, z, yaw, pit, wide, tall, shift
def halves(eye, shape):
    """How much is seen to the side and up, as tangents, on a screen of this shape: at least what the eye asks for, both ways."""
    w = max(eye.wide, eye.tall*shape); return w, w/shape

HOME = Eye(0., 1.95, 5.90, wide=.50, tall=.293, shift=-.082)
SHEET = (-2.42, .98, 2.42, 2.78)        # the front of a bookcase that is written on: left, bottom, right, top
LID = .107                              # the lid of a closed volume, in front of its middle
PAGE = (.58, .715)                      # one page of a volume held up to you: from the fold to the edge, and its height
FOLD = .37; REST = (0., .787, 1.55)     # the open book on the stand: how far each side is raised, and where its spine lies
HALF = .70                              # from the spine of a surah's book to its edge

def along(case, rtl=False): """Where a bookcase stands. They run to the right, or to the left in Arabic and Urdu."""; return case*PITCH*(-1 if rtl else 1)
def home(at=0., rtl=False): e = HOME; return Eye(along(at, rtl), e.y, e.z, 0., 0., e.wide, e.tall, e.shift)
def row_of(case): return 15 if case == JUZ else 19
def books(case): return 30 if case == JUZ else EACH
def spot_of(case, i, rtl=False):
    """Where book i of a bookcase stands: x, the height of its middle, and how much room it has."""
    n = row_of(case); g = WIDE/n; k = i % n; return along(case, rtl)+((n-1)/2-k if rtl else k-(n-1)/2)*g, BOARD[i//n]+TALL/2, g
def kind_of(case, i): """Which cloth: a, green, or b, red."""; return 'ab'[(i//5) % 2] if case == JUZ else 'ab'[case*EACH+i+1 in MADINAN]
def held(eye):
    """Where an opened volume is held up to you, so that its two pages fill the screen from top to bottom."""
    a, b = halves(eye, 1.7); d = max(PAGE[1]/(2*b*.93), 2*PAGE[0]/(2*a*.97)); return eye.x, eye.y+eye.shift*d, eye.z-d-LID
def volume_at(i, t, rtl=False):
    """A juz on its way from the shelf to you, t from 0 to 1: place, turn, how far its lid is open (0 to pi), and its size. It slides out, comes round to show its front, and opens."""
    x, y, g = spot_of(JUZ, i, rtl); a = ease(t/.30); b = ease((t-.20)/.55); c = ease((t-.52)/.48); X, Y, Z = held(home(JUZ, rtl)); back = FRONT-.13; out = back+.95*a
    x0 = -.29*(1-c)*b*-1                                                         # until it opens, the middle of the closed book is in front of you, not its spine
    k = tuple(p+(1-p)*b for p in (1., TALL/.74, g/.262)); return (x+(X+x0-x)*b, y+(Y-y)*b, out+(Z-out)*b), -math.pi/2*(1-ease((t-.24)/.46)), math.pi*c, k
def surah_at(case, i, t, rtl=False):
    """A surah's book on its way from the shelf to the stand, t from 0 to 1: where its spine is, its turn about the upright, how far it is stood up (0 lying, pi/2 upright),
    how far each cover is raised (pi/2 shut) and how thick it is. It slides out, comes round to show its front, waits there, then goes down to the stand and opens on it."""
    x, y, g = spot_of(case, i, rtl); a = ease(t/.17); b = ease((t-.13)/.24); c = ease((t-.45)/.37); e = home(case, rtl); d = 2.55; up = (e.x+HALF/2, e.y+e.shift*d+.04, e.z-d); X, Y, Z = REST; out = FRONT-.04+.88*a
    p = (x+(up[0]-x)*b, y+(up[1]-y)*b, out+(up[2]-out)*b); w = (e.x+X, Y, Z); arc = .22*math.sin(math.pi*c)
    return (p[0]+(w[0]-p[0])*c, p[1]+(w[1]-p[1])*c+arc, p[2]+(w[2]-p[2])*c), math.pi*(1+.5*b+.5*c), math.pi/2*(1-ease((c-.15)/.85)), math.pi/2-(math.pi/2-FOLD)*ease((t-.50)/.34), 1.25-.25*c
def leaving(case, t, rtl=False):
    """The book that was on the stand, making room: it shuts and goes off to one side. The same five things."""
    a = ease(t/.16); b = ease((t-.10)/.26); X, Y, Z = REST; return (along(case, rtl)+X-(-1 if rtl else 1)*3.9*b, Y+.10*a, Z+.25*b), 0., 0., FOLD+(math.pi/2-FOLD)*a, 1.
def lean_in(t, at=0., rtl=False):
    """From where you stand to over the open book on its stand."""
    u = ease(t); m = lambda a, b, k=u: a+(b-a)*k; e = home(at, rtl); k = ease(t*1.7); mid = REST[1]+.20; y, z = m(e.y, mid+1.24), m(e.z, REST[2]+.40); return Eye(e.x, y, z, 0., math.atan2(mid-.02-y, z-REST[2])*k, m(e.wide, .56), m(e.tall, .33), e.shift*(1-k))      # the book stays in the middle all the way
def fly(case, i, t, start=None, rtl=False):
    """Where you are while a surah's book goes to the stand. start: the bookcase you were at, if it was another one: you go along the wall first. Gives where you are, and how far the book has got."""
    w = .22+.10*abs(case-start) if start is not None and start != case else 0.; at = start+(case-start)*ease(t/w) if w else case; u = max(0., (t-w*.8)/(1-w*.8)) if w else t; k = max(0., (u-.52)/.48); return (lean_in(k, case, rtl) if k > 0 else home(at, rtl)), u
def closer(t, at=0., rtl=False): e = home(at, rtl); u = ease(t); return Eye(e.x, e.y+e.shift*.16*u, e.z-.16*u, 0., 0., e.wide, e.tall, e.shift)

class Look:
    """What there is to see. up: the sun's height in degrees. place: (surah, juz) with the ribbon in it, or None. sheets: what is written on the books, by bookcase: (key, how to paint it).
    out: (bookcase, book, t), one on its way; page: (key, how to paint it, how solid): what is written on the two pages of an open juz; title: (key, how to paint it): on the front of a surah's book."""
    def __init__(self): self.up = 40.; self.morning = 0.; self.body = ('sun', .5); self.theme = 'colour'; self.place = None; self.out = None; self.page = None; self.rtl = False; self.sheets = {}; self.title = None; self.veil = 0.

# puts a finished picture on a window. z: 1 for one of ours (blue first, top row first), 0 for one that came from Qt
LAY_V = b"""attribute vec2 p; uniform vec4 r; uniform mediump float z; varying mediump vec2 t; void main(){ vec2 u = p+.5; t = vec2(u.x, z > .5 ? 1.0-u.y : u.y); gl_Position = vec4(mix(r.xy, r.zw, u), 0.0, 1.0); }"""
LAY_F = b"""precision mediump float; varying mediump vec2 t; uniform float z; uniform float k; uniform sampler2D s; void main(){ vec4 o = texture2D(s, t); gl_FragColor = z > .5 ? vec4(o.bgr, 1.0) : vec4(o.rgb, o.a*k); }"""

class Stage:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The one stage, made the first time it is needed; None if this screen cannot draw it."""
        if cls.one is None and not cls.failed:
            try: cls.one = cls()
            except Exception as why: cls.give_up(why)
        return cls.one
    @classmethod
    def give_up(cls, why): cls.failed = True; cls.one = None; print(f'quran room: {why!r}; using the list', file=sys.stderr)

    def __init__(s):
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setDepthBufferSize(24); f.setSamples(0)
        s.surface = QtGui.QOffscreenSurface(); s.surface.setFormat(f); s.surface.create(); s.context = QtGui.QOpenGLContext(); s.context.setFormat(s.surface.requestedFormat())
        if not s.surface.isValid() or not s.context.create(): raise RuntimeError('no OpenGL ES')
        s.current(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = s.context.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        d = s.context.getProcAddress(b'glDiscardFramebufferEXT') if s.context.hasExtension(b'GL_EXT_discard_framebuffer') else None; d = int(d) if d else 0; s.forget = CFUNCTYPE(None, c_uint, c_int, c_void_p)(d) if d else None      # the depths are not wanted once a picture is drawn: this saves writing them out
        s.world = s.prog(WORLD_V, WORLD_F, [b'p', b'u', b'c', b'n'], [b'm', b's', b'e', b'L', b'S', b'A', b'B', b'H', b'G', b'y', b'w', b'q', b'v', b'd']); s.sky = s.prog(SKY_V, SKY_F, [b'p'], [b'm', b'H', b'G', b'Z', b'y', b'h', b'v']); s.dome = s.prog(DOME_V, TINT_F, [b'p', b'u'], [b'm', b'k', b's', b'v']); s.star = s.prog(STAR_V, STAR_F, [b'p'], [b'm', b'z', b'k', b'v'])
        s.spr = s.prog(SPR_V, TINT_F, [b'p'], [b'm', b'o', b'r', b'h', b'k', b's', b'v'])
        s.lay = s.prog(LAY_V, LAY_F, [b'p'], [b'r', b'z', b'k', b's']); s.last = None
        with open(os.path.join(DATA, 'pieces.bin'), 'rb') as f: s.raw = f.read(); s.vb = s.buf(s.raw)
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.2*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes()); s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in TEX.items()}; w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True)
        for k in ('sun', 'moon'): s.tex[k] = s.upload(s.heavenly(k), False)
        s.words = {}; s.pages = {}; s.sheets = {}; s.shelves = {}; s.frames = {}; s.count = 0; s.spent = [0., 0.]
    def current(s):
        if not s.context.makeCurrent(s.surface): raise RuntimeError('the graphics went away')
    @staticmethod
    def heavenly(kind):
        """The sun, or a new moon."""
        im = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32); c = QtGui.QColor('#ffd98a' if kind == 'sun' else '#f6eccb'); e = QtGui.QColor(c); e.setAlpha(0); im.fill(e); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(Qt.PenStyle.NoPen); q.setBrush(c); p = QtGui.QPainterPath(); p.addEllipse(8, 8, 240, 240)
        if kind == 'moon': b = QtGui.QPainterPath(); b.addEllipse(62, -8, 222, 222); p = p.subtracted(b)
        q.drawPath(p); q.end(); return im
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
    def word(s, key, picture):
        """A picture of some words: the front of a book. The last few are kept. picture() paints it."""
        if key not in s.words:
            if len(s.words) > 2: [s.g.DeleteTextures(1, byref(c_uint(v[0]))) for v in s.words.values()]; s.words = {}
            im = picture(); s.words[key] = (s.upload(im, False), im.width()/im.height())
        return s.words[key]
    def page(s, key, picture):
        """What is written on an open volume. A big picture, so only the last two are kept, and it is made before the volume moves: see QuranRoom.ahead."""
        if key not in s.pages:
            while len(s.pages) > 1: s.g.DeleteTextures(1, byref(c_uint(s.pages.pop(next(iter(s.pages))))))
            s.pages[key] = s.upload(picture(), False, False)
        return s.pages[key]
    def sheet(s, it, case, gone, rtl):
        """What is written on the books of one bookcase, as one picture. gone: the book that is out, whose words are left off."""
        key = (it[0], gone)
        if key not in s.sheets:
            for k in [k for k in s.sheets if k[1] is not None or len(s.sheets) > 7]: s.g.DeleteTextures(1, byref(c_uint(s.sheets.pop(k))))
            im = it[1]()
            if gone is not None: x, y, w = spot_of(case, gone, rtl); l, b, r, t = SHEET; k = im.width()/(r-l); im = QtGui.QImage(im); q = QtGui.QPainter(im); q.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Clear); q.fillRect(QtCore.QRectF((x-along(case, rtl)-w/2-l)*k, (t-y-TALL/2)*k, w*k, TALL*k), Qt.GlobalColor.black); q.end()
            s.sheets[key] = s.upload(im, False, False)
        return s.sheets[key]
    def shelf(s, case, rtl):
        """All the books of one bookcase as one shape: far quicker than one by one. They are in order, so that one can be left out. Gives it, and how many corners a book has."""
        if (case, rtl) not in s.shelves:
            out = []
            for i in range(books(case)):
                first, n = PARTS['shut'+kind_of(case, i)][0][0][3:5]; f = array('f', s.raw[first*28:(first+n)*28]); w = array('I', s.raw[first*28:(first+n)*28]); x, y, g_ = spot_of(case, i, rtl); x -= 0.; wide = g_*.985
                for k, (at, by) in enumerate(((x, wide), (y, TALL), (FRONT-.056, DEEP))): w[k::7] = array('I', array('f', [v*by+at for v in f[k::7]]).tobytes())
                out.append(w.tobytes())
            s.shelves[case, rtl] = s.buf(b''.join(out)), n
        return s.shelves[case, rtl]
    def frame(s, w, h):
        """Somewhere to draw a picture of this size. Two are kept: the still one, and the smaller one for walking."""
        if (w, h) in s.frames: return s.frames[w, h]
        g = s.g
        while len(s.frames) >= 3: f, t, d = s.frames.pop(next(iter(s.frames))); g.DeleteFramebuffers(1, byref(c_uint(f))); g.DeleteTextures(1, byref(c_uint(t))); g.DeleteRenderbuffers(1, byref(c_uint(d)))
        f, t, d = c_uint(), c_uint(), c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t); g.TexImage2D(TEX2D, 0, 0x1908, w, h, 0, 0x1908, 0x1401, None); [g.TexParameteri(TEX2D, a, b) for a, b in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F))]
        g.GenRenderbuffers(1, byref(d)); g.BindRenderbuffer(RB, d); g.GenFramebuffers(1, byref(f)); g.BindFramebuffer(FB, f); g.FramebufferTexture2D(FB, 0x8CE0, TEX2D, t, 0)
        for deep in (0x81A6, 0x81A5):                                            # 24 bits of depth, or 16 if that is all there is
            g.RenderbufferStorage(RB, deep, w, h); g.FramebufferRenderbuffer(FB, 0x8D00, RB, d)
            if g.CheckFramebufferStatus(FB) == 0x8CD5: break
        else: raise RuntimeError('cannot draw into a picture')
        s.frames[w, h] = (f.value, t.value, d.value); return s.frames[w, h]
    def picture(s, eye, look, w, h, smooth=1):
        """One picture, w by h. smooth: how many to lay over each other, each a part of a dot aside, so that edges come out clean."""
        w, h = max(16, int(w)), max(16, int(h)); out = None
        try:
            s.current(); f = s.frame(w, h); J = ((0, 0),) if smooth < 2 else ((-.375, -.125), (.125, -.375), (.375, .125), (-.125, .375))
            for n, j in enumerate(J):
                t0 = time.perf_counter(); s.g.BindFramebuffer(FB, f[0]); s.g.Viewport(0, 0, w, h); s.draw(eye, look, w, h, j); s.g.PixelStorei(0x0D05, 4); im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32); p = im.bits(); at = int(p) if hasattr(p, 'setsize') else addressof(c_char.from_buffer(p)); t1 = time.perf_counter(); s.g.ReadPixels(0, 0, w, h, 0x1908, 0x1401, at); s.spent = [t1-t0, time.perf_counter()-t1]
                if out is None: out = im
                else: q = QtGui.QPainter(out); q.setOpacity(1/(n+1)); q.drawImage(0, 0, im); q.end()
            if s.g.GetError(): raise RuntimeError('OpenGL error')
            return out
        except Exception as why: Stage.give_up(why); return None

    def show(s, window, eye, look, w, h, k, over=()):
        """One picture straight on to a window w by h, drawn at k of that size and stretched. It never leaves the graphics, so it is several times quicker than picture().
        eye None: the last one again. over: (texture, part of the height it covers from the top, how solid) laid on it. False if it could not be done."""
        try:
            if not s.context.makeCurrent(window): return False
            g = s.g
            if eye is not None: a, b = max(16, int(w*k)), max(16, int(h*k)); s.last = f = s.frame(a, b); g.BindFramebuffer(FB, f[0]); g.Viewport(0, 0, a, b); s.draw(eye, look, a, b)
            s.forget and eye is not None and s.forget(FB, 1, byref(c_uint(0x8D00))); g.BindFramebuffer(FB, s.context.defaultFramebufferObject()); g.Viewport(0, 0, int(w), int(h)); [g.Disable(c) for c in (0x0B71, 0x0B44, 0x0BE2)]; g.DepthMask(0); p, q = s.lay; g.UseProgram(p); g.Uniform1i(q['s'], 0); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
            g.Uniform4f(q['r'], -1, -1, 1, 1); g.Uniform1f(q['z'], 1); g.BindTexture(TEX2D, s.last[1]); g.DrawArrays(5, 0, 4); g.Enable(0x0BE2); g.BlendFunc(0x0302, 0x0303); g.ColorMask(1, 1, 1, 0); g.Uniform1f(q['z'], 0)      # the window stays solid whatever is laid on it
            for t, part, solid in over: g.Uniform4f(q['r'], -1, 1-2*part, 1, 1); g.Uniform1f(q['k'], solid); g.BindTexture(TEX2D, t); g.DrawArrays(5, 0, 4)
            g.ColorMask(1, 1, 1, 1); g.DepthMask(1)
            if g.GetError(): raise RuntimeError('OpenGL error')
            s.context.swapBuffers(window); return True
        except Exception as why: Stage.give_up(why); return False
    def hold(s, im):
        """A Qt picture as a texture, for show(). Give it back with drop()."""
        s.current(); return s.upload(im, False, False)
    def drop(s, t): s.current(); s.g.DeleteTextures(1, byref(c_uint(t)))

    # ---- where things come out on the picture ----
    @staticmethod
    def spot(eye, x, y, z, w, h):
        """A place in the world, in dots from the top left of a picture this size; None if it is behind you."""
        cy, sy, cp, sp = math.cos(eye.yaw), math.sin(eye.yaw), math.cos(eye.pit), math.sin(eye.pit); d = (x-eye.x, y-eye.y, z-eye.z); f = dot((-sy*cp, sp, -cy*cp), d)
        if f < .05: return None
        a, b = halves(eye, w/h); return (1+dot((cy, 0, -sy), d)/f/a)*w/2, (1-(dot((sy*sp, cp, cy*sp), d)/f-eye.shift)/b)*h/2

    # ---- drawing ----
    def draw(s, eye, look, w, h, jog=(0, 0)):
        if hasattr(eye, 'draw'): return eye.draw(s, look, w, h, jog)                  # painted: see Move in painted.py
        g = s.g; asp = w/h; a, b = halves(eye, asp); n, r = .25, 420.; cy, sy, cp, sp = math.cos(eye.yaw), math.sin(eye.yaw), math.cos(eye.pit), math.sin(eye.pit); R, T, F_ = (cy, 0., -sy), (sy*sp, cp, cy*sp), (-sy*cp, sp, -cy*cp); s.right, s.top, s.fwd, s.at = R, T, F_, (eye.x, eye.y, eye.z)
        P = [1/a, 0, 0, 0, 0, -1/b, 0, 0, 2*jog[0]/w, -eye.shift/b*-1*-1+2*jog[1]/h, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]; P[9] = -eye.shift/b+2*jog[1]/h      # upside down on purpose: the first row of a Qt picture is the top one
        V = []
        for c in range(3): V += [R[c], T[c], -F_[c], 0]
        s.vp = mul(P, V+[-dot(s.at, R), -dot(s.at, T), dot(s.at, F_), 1]); s.rot = mul(P, V+[0, 0, 0, 1])
        inside = True; plain = look.theme not in ('colour', 'night'); up = look.up if not plain else 42. if look.theme == 'light' else -20.; day = look.theme == 'light' if plain else up > -1; morning = look.morning if not plain else 0.
        sky = dict(sky_at(up, morning)); side = (look.body[1]-.5)*2; L = unit((side*.9, .85, .75)) if not plain else unit((-.5, .8, .75)); Y = unit((side*1.1, 0, -1)); Y = (Y[0], Y[2]); night = sky['stars']; dusk = ease((3-up)/8); lit = ease((up+3.)/7)
        if plain: sky.update({k: (1., 1., 1.) if day else (0., 0., 0.) for k in 'HGZ'}); night = 0. if day else 1.
        tone = (0., 0., 1.) if not plain else (1., .02, 1.10) if day else (1., .03, 1.05); own = (0., 0., 1.); grey = own if not plain else (1., 0., .72 if look.theme == 'light' else 1.)      # own: as it is painted
        Sun = tuple(v*lit for v in ((.62, .52, .40) if up > 12 else sky['S'])); A = tuple(v*(1+.45*night) for v in sky['A']); B = tuple(A[i]*(.66, .61, .56)[i]+Sun[i]*.12 for i in range(3))
        g.DepthMask(1); g.ClearColor(sky['H'][2], sky['H'][1], sky['H'][0], 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0404); g.Disable(0x0BE2); s.count = 0
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(k, b=None):
            g.BindBuffer(ARR, b or s.vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); arrays(4); g.Uniform3f(u['v'], *tone); g.Uniform2f(u['y'], *Y); g.Uniform3f(u['q'], 60., 260., .55 if not plain else .0)
        for k, v in (('H', sky['H']), ('G', sky['G'])): g.Uniform3f(u[k], *v)
        glass = blend((.40, .56, .70), (.98, .80, .46), dusk) if not plain else (.35,)*3 if day else (.75,)*3; pane = blend(sky['H'], (1, 1, 1), .25) if not plain else (1., 1., 1.) if day else (.12,)*3
        last = {}; tex = [None]; ha, hb = a, b; ka, kb = math.hypot(1, a), math.hypot(1, b)+abs(eye.shift)
        def set3(k, *v):
            if last.get(k) != v: last[k] = v; g.Uniform3f(u[k], *v)
        looks = {0: (0, 0, 0, 0), 1: (0, 0, 0, 0), 2: (*glass, 1), 3: (.52, .50, .46, 1), 4: (1, .88, .56, 1) if not plain else (1, 1, 1, 1)}; state = [None, None, None]; LAMPS = ((.70, .63, .55), (.47, .41, .36), (.42, .36, .27)); LIN = unit((.25, .72, .65))
        def light(indoors, k=1.):
            """Daylight, or the light of the lamps."""
            if state[2] == (indoors, k): return
            state[2] = indoors, k; q = LAMPS if indoors else (A, B, Sun); state[1] = LIN if indoors else L
            for n_, v in zip('ABS', q): set3(n_, v[0]*k, v[1]*k, v[2]*k)
        def part(name, x=0., y=0., z=0., turn=((1, 0, 0), (0, 1, 0), (0, 0, 1)), size=(1., 1., 1.), window=None):
            rows, ball = PARTS[name]; X, Y_, Z = turn; sx, sy_, sz = size; ex, ey, ez = s.at; bx, by, bz, br = ball; bx *= sx; by *= sy_; bz *= sz; br *= max(size)
            dx, dy, dz = x+X[0]*bx+Y_[0]*by+Z[0]*bz-ex, y+X[1]*bx+Y_[1]*by+Z[1]*bz-ey, z+X[2]*bx+Y_[2]*by+Z[2]*bz-ez; f_ = dx*F_[0]+dy*F_[1]+dz*F_[2]                  # a ball round it: is any of it in the picture?
            if f_ < -br or abs(dx*R[0]+dy*R[1]+dz*R[2])-f_*ha > br*ka or abs(dx*T[0]+dy*T[1]+dz*T[2]-f_*eye.shift)-f_*hb > br*kb: return
            mat(u['m'], mul(s.vp, (X[0]*sx, X[1]*sx, X[2]*sx, 0, Y_[0]*sy_, Y_[1]*sy_, Y_[2]*sy_, 0, Z[0]*sz, Z[1]*sz, Z[2]*sz, 0, x, y, z, 1))); e = (ex-x, ey-y, ez-z); D = state[1]; g.Uniform3f(u['e'], dot(e, X)/sx, dot(e, Y_)/sy_, dot(e, Z)/sz); set3('L', dot(D, X), dot(D, Y_), dot(D, Z))
            for tx, l, _, first, n_ in rows:
                k = looks[l] if l != 2 or window is None else (*window, 1)
                if k != state[0]: state[0] = k; g.Uniform4f(u['w'], *k)
                if tx != tex[0]: tex[0] = tx; g.BindTexture(TEX2D, s.tex[tx])
                g.DrawArrays(4, first, n_); s.count += n_//3
        near = ease((26.-eye.z)/24.); dark = (1. if inside else ease((29.8-eye.z)/11.)) if plain and not day else 0.; g.Uniform1f(u['d'], dark)      # in the dark theme: how far each material keeps its own darkness (the last byte of its colour)
        out = look.out; juz = out and out[0] == JUZ; dim = 1.-.42*(ease((out[2]-.15)/.5) if juz else 0.); light(True, dim); lit_ = not day if plain else dusk > .3; rtl = look.rtl; way = -1 if rtl else 1; mine = lambda x: abs(x-eye.x) < PITCH*1.02
        stands = [n for n in range(4) if mine(along(n, rtl))]; place = look.place; box = place and ((place[0]-1)//EACH, (place[0]-1) % EACH)
        def book(kind, pose, ribbon=False):
            """A surah's book, however far open. Gives the way its front cover lies."""
            o, yaw, tilt, fold, thick = pose; c, n = math.cos(yaw), math.sin(yaw); C, N = math.cos(tilt), math.sin(tilt); A_ = (c, 0., -n); B_ = (n*N, C, c*N); C_ = (n*C, -N, c*C); k = .088*thick*math.sin(fold); turns = {}
            for side_, e_ in (('r', 1), ('l', -1)):
                f, h_ = math.cos(fold), math.sin(fold)*e_; tx_ = tuple(A_[i]*f+B_[i]*h_ for i in range(3)); ty_ = tuple(B_[i]*f-A_[i]*h_ for i in range(3)); at_ = tuple(o[i]+A_[i]*k*e_ for i in range(3)); turns[side_] = at_, (tx_, ty_, C_); part('half'+kind+side_, *at_, turns[side_][1], (1., thick, 1.))
            if fold > .75: part('back'+kind, *(o[i]+B_[i]*.014 for i in range(3)), (A_, B_, C_), (thick, 1.25, 1.))      # a little way in under the covers, so that there is no gap
            if ribbon: part('rib', o[0]+B_[0]*.088, o[1]+B_[1]*.088, o[2]+B_[2]*.088, (A_, B_, C_))
            return turns['r']
        cover = None
        if juz: (vx, vy, vz), yaw, lid, big = volume_at(out[1], out[2], rtl); kind_ = kind_of(*out[:2]); turn = about(yaw); Zv = turn[2]; light(True, 1.); part('vol'+kind_, vx, vy, vz, turn, big); hx, hz = vx+Zv[0]*LID*big[2], vz+Zv[2]*LID*big[2]; part('lid'+kind_, hx, vy, hz, about(yaw+lid), (big[0], big[1], 1.))
        if juz and lid > .08: part('leaf', hx+Zv[0]*.002, vy, hz+Zv[2]*.002, turn); q_ = about(yaw+lid+math.pi); part('leaf', hx+q_[0][0]*.58+q_[2][0]*.003, vy, hz+q_[0][2]*.58+q_[2][2]*.003, q_)
        if out and not juz: pose = surah_at(*out, rtl); cover = (*book(kind_of(*out[:2]), pose), pose[3])
        light(True, dim)
        for n in stands:
            x = along(n, rtl); part('stand', x)
            if place:                                                            # the book you are reading lies open on the stand
                if out and not juz and out[0] == n: out[2] < .40 and book(kind_of(*box), leaving(n, out[2], rtl), True)
                else: book(kind_of(*box), ((x+REST[0], REST[1], REST[2]), 0., 0., FOLD, 1.), True)
        for n in stands:
            b_, count = s.shelf(n, rtl); k = looks[0]; state[0] = k; g.Uniform4f(u['w'], *k); tex[0] = ''; g.BindTexture(TEX2D, s.tex['']); arrays(4, b_); mat(u['m'], s.vp); g.Uniform3f(u['e'], *s.at); set3('L', *state[1])
            i_ = out[1] if out and out[0] == n else None; runs = ((0, i_), (i_+1, books(n))) if i_ is not None else ((0, books(n)),)
            for a_, z_ in runs:
                if z_ > a_: g.DrawArrays(4, a_*count, (z_-a_)*count); s.count += (z_-a_)*count//3
        arrays(4)
        if place:
            for n, i in (box, (JUZ, place[1]-1)):
                if n in stands and not (out and out[:2] == (n, i)): x, y, _ = spot_of(n, i, rtl); part('tail', x, y-TALL/2, .735)
        for n in stands: part('case', along(n, rtl))
        for n in range(-1, 5):
            x = along(n, rtl)
            if mine(x): part('wall', x)
            x += PITCH/2
            if mine(x): part('win', x, window=pane)
        lamps_ = [x for x in (along(n, rtl)+e_*2.62 for n in stands for e_ in (-1, 1)) if mine(x)]
        for x in lamps_: part('lamp1' if lit_ else 'lamp0', x, 2.62, .62, size=(.62,)*3)
        g.Enable(0x0BE2); g.DepthMask(0); g.Disable(0x0B44); p, q = s.spr; g.UseProgram(p); mat(q['m'], s.vp); g.Uniform1i(q['s'], 0); g.Uniform3f(q['v'], *grey); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in R)); g.Uniform3f(q['h'], *(v*b for v in T)); g.DrawArrays(5, 0, 4)
        def lay(o, r_, h_): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r_); g.Uniform3f(q['h'], *h_); g.DrawArrays(5, 0, 4)
        def tint(*k): g.Uniform4f(q['k'], *k)
        warm = (1., .80, .44) if not plain else (1., 1., 1.)
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        if lit_: tint(*warm, .50*dim); [bill((x, 2.70, .72), 1.2) for x in lamps_]; tint(*warm, (.13 if not plain else .06)*dim); [bill((along(n, rtl), 1.7, 1.0), 5.2, 3.2) for n in stands]
        g.BlendFunc(0x0302, 0x0303); tint(1, 1, 1, 1); g.Uniform3f(q['v'], *own)
        def words(it, *where):
            t, r_ = s.word(*it); g.BindTexture(TEX2D, t); lay(*where)
        for n in stands:                                                         # what is written on the books
            if n in look.sheets:
                l_, b_, r_, t_ = SHEET; x = along(n, rtl); tint(dim, dim, dim, 1); i = out[1] if out and out[0] == n else None; g.BindTexture(TEX2D, s.sheet(look.sheets[n], n, i, rtl)); lay((x+(l_+r_)/2, (b_+t_)/2, FRONT+.010), ((r_-l_)*.994, 0, 0), (0, t_-b_, 0))      # a little narrower, to lie on the middle of each round spine as it is seen
        if cover and look.title and cover[2] > .8: (o, (a_, b_, c_), _) = cover; tint(1, 1, 1, 1); words(look.title, tuple(o[i]+a_[i]*.35-b_[i]*.006 for i in range(3)), tuple(-v*.52 for v in a_), tuple(-v*.66 for v in c_))
        if juz and look.page and look.page[2] > 0: tint(1, 1, 1, look.page[2]); g.BindTexture(TEX2D, s.page(*look.page[:2])); lay((hx+Zv[0]*.006, vy, hz+Zv[2]*.006), tuple(v*2*PAGE[0] for v in turn[0]), (0, PAGE[1], 0))
        g.DepthMask(1)
        if look.veil > 0: g.Disable(0x0B71); g.BindTexture(TEX2D, s.tex['']); tint(*s.shine(look), look.veil); lay(tuple(s.at[i]+F_[i] for i in range(3)), tuple(v*4 for v in R), tuple(v*4 for v in T))
    @staticmethod
    def shine(look): return {'colour': (1., .93, .76), 'night': (1., .93, .76), 'light': (1., 1., 1.)}.get(look.theme, (.10, .10, .10))
