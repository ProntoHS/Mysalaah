"""Draws the mosque, the hall and the small prayer rooms into an ordinary picture. Nothing here is a window.

OpenGL ES 2 (Raspberry Pi 4), on a surface that is never shown, so the app's own screens, boxes and banner are not affected at
all. If anything goes wrong the stage says so once and gives nothing, and the app shows the drawings it has always had.

Metres. The front of the mosque stands at z 0 and faces +z, where you are; the hall is behind it. All the arches of the hall
stand on part of a circle, so any number of them can be read from the place where you stand.
"""
import bisect, functools, json, math, os, random, struct, sys, time
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, c_char, addressof, byref, create_string_buffer, cast
from .qt import ASSETS, Qt, QtCore, QtGui

DATA = os.path.join(ASSETS, 'data')
with open(os.path.join(DATA, 'pieces.json'), encoding='utf-8') as _f: PIECES = json.load(_f)
PARTS, SKYBALL, TEX = PIECES['parts'], PIECES['sky'], PIECES['tex']
RAD = math.pi/180
PITCH = 6.2                             # from one arch of the front to the next
FIVE = 5
ROUND, MIDDLE = 20., -2.                # the circle the hall's arches stand on: how big, and the z of its middle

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
    """Where you are and how you look: a place, a turn, a tilt, how much is seen, and how far the picture is shifted up.
    Shifting, and not tilting, is what keeps the minarets upright, as in a drawing."""
    __slots__ = ('x', 'y', 'z', 'yaw', 'pit', 'wide', 'tall', 'shift')
    def __init__(self, x, y, z, yaw=0., pit=0., wide=.72, tall=.41, shift=0.): self.x, self.y, self.z, self.yaw, self.pit, self.wide, self.tall, self.shift = x, y, z, yaw, pit, wide, tall, shift
def halves(eye, shape):
    """How much is seen to the side and up, as tangents, on a screen of this shape: at least what the eye asks for, both ways."""
    w = max(eye.wide, eye.tall*shape); return w, w/shape

def bays(kinds):
    """The arches of the hall, from left to right: (angle on the circle, size, what it is: 1 the fardh, with gold; 2 the witr, as tall but without the gold; 0 any other)."""
    n = max(1, len(kinds)); p = min(4.4, 22.4/n); step = p/ROUND; return [((i-(n-1)/2)*step, p/4, 1 if k in ('farz', 'fardh', 'fard') else 2 if k in ('witr', 'wajib') else 0) for i, k in enumerate(kinds)]
def bay_at(b, hx, back=0.): a = b[0]; return hx+(ROUND+back)*math.sin(a), MIDDLE-(ROUND+back)*math.cos(a)

COURT = Eye(0., 3.1, 30., wide=.73, tall=.425, shift=.235)
def hall_eye(hx, n=6):
    """Where you stop in the hall: far enough back to see every arch and the crown of the tallest, and no further."""
    p = min(4.4, 22.4/max(1, n)); far = max(16., min(19.4, (n*p/2+1.4)/.715)); return Eye(hx, 2.4, min(-2.6, MIDDLE-ROUND+far), wide=.715, tall=.40, shift=.045)
def front_x(i): return (i-2)*PITCH

def curve(p, u):
    """A smooth line through some places. u runs from 0 at the first to the number of the last."""
    i = min(int(u), len(p)-2); t = u-i; a, b, c, d = p[max(0, i-1)], p[i], p[i+1], p[min(len(p)-1, i+2)]
    return tuple(.5*(2*b[k]+(c[k]-a[k])*t+(2*a[k]-5*b[k]+4*c[k]-d[k])*t*t+(3*b[k]-a[k]-3*c[k]+d[k])*t**3) for k in range(len(b)))
def walk_in(i, t, n=6):
    """From the courtyard, through arch i, into the hall. t from 0 to 1."""
    x = front_x(i); e = hall_eye(x, n); u = ease(t); z = COURT.z+(e.z-COURT.z)*u; k = ease((COURT.z-z)/(COURT.z-7.)); q = ease((9.-z)/(9.-e.z)); m = lambda a, b, t: a+(b-a)*t
    return Eye(x*k, m(m(COURT.y, 2.2, k), e.y, q), z, 0., 0., m(COURT.wide, e.wide, u), m(COURT.tall, e.tall, u), m(COURT.shift, e.shift, ease(u*1.15)))
@functools.lru_cache(maxsize=16)
def paced(p):
    """Places along that line, with how far each is from the start, so that it can be walked at an even pace."""
    n = 40*(len(p)-1); l = [curve(p, min(i/40, len(p)-1.0001)) for i in range(n+1)]; far = [0.]
    for a, b in zip(l, l[1:]): far.append(far[-1]+math.dist(a, b))
    return l, far
def walk_on(b, hx, t, n=6):
    """From the hall, through one of its arches, to the prayer mat behind it. t from 0 to 1."""
    e = hall_eye(hx, n); a, s, _ = b; d = (math.sin(a), -math.cos(a)); x, z = bay_at(b, hx); far = 1.5*s; u = ease(t); l, at = paced(((e.x, e.z), (x-d[0]*3.2, z-d[1]*3.2), (x+d[0]*far, z+d[1]*far)))
    go = u*at[-1]; i = min(max(1, bisect.bisect_left(at, go)), len(at)-1); k = (go-at[i-1])/max(1e-9, at[i]-at[i-1]); x, z = blend(l[i-1], l[i], k); q = ease(u*1.25); m = lambda a, b, t: a+(b-a)*t
    return Eye(x, m(e.y, 1.75, ease(u*1.3)), z, -a*q, -.10*ease((u-.6)/.4), e.wide, e.tall, m(e.shift, 0., q))

class Look:
    """Everything about the picture that is not a place: the sky, the theme, the lamps and the words."""
    def __init__(self): self.up = 40.; self.morning = 0.; self.body = ('sun', .5); self.theme = 'colour'; self.lit = None; self.idle = False; self.hall = (); self.hx = 0.; self.done = (); self.next = None; self.signs = {}; self.names = {}; self.dome = ''; self.time = None; self.veil = 0.; self.door = None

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
    def give_up(cls, why): cls.failed = True; cls.one = None; print(f'salaah doors: {why!r}; using the drawings', file=sys.stderr)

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
        with open(os.path.join(DATA, 'pieces.bin'), 'rb') as f: s.vb = s.buf(f.read())
        s.qb = s.buf(struct.pack('8f', -.5, -.5, .5, -.5, -.5, .5, .5, .5)); rnd = random.Random(7); dots = []
        for i in range(1100): y = rnd.uniform(-1, 1); a = rnd.uniform(0, 2*math.pi); q = math.sqrt(1-y*y); dots += [195*q*math.cos(a), 195*y, 195*q*math.sin(a), .7+2.2*rnd.random()**5]
        s.dots = s.buf(array('f', dots).tobytes()); s.tex = {k: s.upload(QtGui.QImage(os.path.join(DATA, k+'.png')), rep) for k, rep in TEX.items()}; w = QtGui.QImage(2, 2, QtGui.QImage.Format.Format_RGBA8888); w.fill(QtGui.QColor('white')); s.tex[''] = s.upload(w, True)
        for k in ('sun', 'moon'): s.tex[k] = s.upload(s.heavenly(k), False)
        s.words = {}; s.frames = {}; s.count = 0; s.spent = [0., 0.]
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
        """A picture of some words, kept until the words change. picture() paints it."""
        if key not in s.words:
            if len(s.words) > 60: [s.g.DeleteTextures(1, byref(c_uint(v[0]))) for v in s.words.values()]; s.words = {}
            im = picture(); s.words[key] = (s.upload(im, False), im.width()/im.height())
        return s.words[key]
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
                t0 = time.perf_counter(); s.g.BindFramebuffer(FB, f[0]); s.g.Viewport(0, 0, w, h); (eye.draw(s, look, w, h, j) if hasattr(eye, 'draw') else s.draw(eye, look, w, h, j)); s.g.PixelStorei(0x0D05, 4); im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32); p = im.bits(); at = int(p) if hasattr(p, 'setsize') else addressof(c_char.from_buffer(p)); t1 = time.perf_counter(); s.g.ReadPixels(0, 0, w, h, 0x1908, 0x1401, at); s.spent = [t1-t0, time.perf_counter()-t1]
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
            if eye is not None: a, b = max(16, int(w*k)), max(16, int(h*k)); s.last = f = s.frame(a, b); g.BindFramebuffer(FB, f[0]); g.Viewport(0, 0, a, b); (eye.draw(s, look, a, b) if hasattr(eye, 'draw') else s.draw(eye, look, a, b))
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
        g = s.g; asp = w/h; a, b = halves(eye, asp); n, r = .25, 420.; cy, sy, cp, sp = math.cos(eye.yaw), math.sin(eye.yaw), math.cos(eye.pit), math.sin(eye.pit); R, T, F_ = (cy, 0., -sy), (sy*sp, cp, cy*sp), (-sy*cp, sp, -cy*cp); s.right, s.top, s.fwd, s.at = R, T, F_, (eye.x, eye.y, eye.z)
        P = [1/a, 0, 0, 0, 0, -1/b, 0, 0, 2*jog[0]/w, -eye.shift/b*-1*-1+2*jog[1]/h, (r+n)/(n-r), -1, 0, 0, 2*r*n/(n-r), 0]; P[9] = -eye.shift/b+2*jog[1]/h      # upside down on purpose: the first row of a Qt picture is the top one
        V = []
        for c in range(3): V += [R[c], T[c], -F_[c], 0]
        s.vp = mul(P, V+[-dot(s.at, R), -dot(s.at, T), dot(s.at, F_), 1]); s.rot = mul(P, V+[0, 0, 0, 1])
        inside = eye.z < -.3; plain = look.theme not in ('colour', 'night'); up = look.up if not plain else 42. if look.theme == 'light' else -20.; day = look.theme == 'light' if plain else up > -1; morning = look.morning if not plain else 0.
        sky = dict(sky_at(up, morning)); kind, along = look.body; side = (along-.5)*2; L = unit((side*.9, .85, .75)) if not plain else unit((-.5, .8, .75)); Y = unit((side*1.1, 0, -1)); Y = (Y[0], Y[2]); night = sky['stars']; dusk = ease((3-up)/8); lit = ease((up+3.)/7)
        if plain: sky.update({k: (1., 1., 1.) if day else (0., 0., 0.) for k in 'HGZ'}); night = 0. if day else 1.
        tone = (0., 0., 1.) if not plain else (1., .02, 1.10) if day else (1., .03, 1.05); own = (0., 0., 1.); grey = own if not plain else (1., 0., .72 if look.theme == 'light' else 1.)      # own: as it is painted
        Sun = tuple(v*lit for v in ((.62, .52, .40) if up > 12 else sky['S'])); A = tuple(v*(1+.45*night) for v in sky['A']); B = tuple(A[i]*(.66, .61, .56)[i]+Sun[i]*.12 for i in range(3))
        g.DepthMask(1); g.ClearColor(sky['H'][2], sky['H'][1], sky['H'][0], 1); g.Clear(0x4100); g.Enable(0x0B71); g.Enable(0x0B44); g.CullFace(0x0404); g.Disable(0x0BE2); s.count = 0
        def mat(u, m): m = array('f', m); g.UniformMatrix4fv(u, 1, 0, m.buffer_info()[0])      # the array must live until the call is over
        def arrays(k):
            g.BindBuffer(ARR, s.vb)
            for i in range(4): (g.EnableVertexAttribArray if i < k else g.DisableVertexAttribArray)(i)
            g.VertexAttribPointer(0, 3, 0x1406, 0, 28, None)
            if k > 1: g.VertexAttribPointer(1, 2, 0x1406, 0, 28, 12)
            if k > 2: g.VertexAttribPointer(2, 4, 0x1401, 1, 28, 20); g.VertexAttribPointer(3, 3, 0x1400, 1, 28, 24)
        p, u = s.world; g.UseProgram(p); g.Uniform1i(u['s'], 0); g.ActiveTexture(0x84C0); arrays(4); g.Uniform3f(u['v'], *tone); g.Uniform2f(u['y'], *Y); g.Uniform3f(u['q'], 60., 260., .55 if not plain else .0)
        for k, v in (('H', sky['H']), ('G', sky['G'])): g.Uniform3f(u[k], *v)
        glass = blend((.40, .56, .70), (.98, .80, .46), dusk) if not plain else (.35,)*3 if day else (.75,)*3; pane = blend(sky['H'], (1, 1, 1), .25) if not plain else (1., 1., 1.) if day else (.12,)*3
        last = {}; tex = [None]; far_ = '' if inside else '~'; ha, hb = a, b; ka, kb = math.hypot(1, a), math.hypot(1, b)+abs(eye.shift)      # ~: the hall as it is seen from the courtyard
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
            dx, dy, dz = x+X[0]*bx+Z[0]*bz-ex, y+by-ey, z+X[2]*bx+Z[2]*bz-ez; f_ = dx*F_[0]+dy*F_[1]+dz*F_[2]                  # a ball round it: is any of it in the picture? (every turn is about the upright)
            if f_ < -br or abs(dx*R[0]+dy*R[1]+dz*R[2])-f_*ha > br*ka or abs(dx*T[0]+dy*T[1]+dz*T[2]-f_*eye.shift)-f_*hb > br*kb: return
            mat(u['m'], mul(s.vp, (X[0]*sx, X[1]*sx, X[2]*sx, 0, Y_[0]*sy_, Y_[1]*sy_, Y_[2]*sy_, 0, Z[0]*sz, Z[1]*sz, Z[2]*sz, 0, x, y, z, 1))); e = (ex-x, ey-y, ez-z); D = state[1]; g.Uniform3f(u['e'], dot(e, X)/sx, dot(e, Y_)/sy_, dot(e, Z)/sz); set3('L', dot(D, X), dot(D, Y_), dot(D, Z))
            for tx, l, _, first, n_ in rows:
                k = looks[l] if l != 2 or window is None else (*window, 1)
                if k != state[0]: state[0] = k; g.Uniform4f(u['w'], *k)
                if tx != tex[0]: tex[0] = tx; g.BindTexture(TEX2D, s.tex[tx])
                g.DrawArrays(4, first, n_); s.count += n_//3
        near = ease((26.-eye.z)/24.); dark = (1. if inside else ease((29.8-eye.z)/11.)) if plain and not day else 0.; g.Uniform1f(u['d'], dark)      # in the dark theme: how far each material keeps its own darkness (the last byte of its colour)
        if not inside: light(False); part('front'); part('top'); part('yard')
        # the hall and its rooms. From the courtyard they are dim, and get brighter as you come near
        dim = .46+.54*near; hx = look.hx if inside else 0.; list_ = bays(look.hall) if look.hall else []; light(True, dim); part('hall'+far_, hx, window=pane); part('hall2'+far_, hx, window=pane)
        ang = [q[0] for q in list_] or [0.]; size = list_[0][1] if list_ else 1.; step = size*4/ROUND
        def stand(name, a, back=0., sc=None, y=0.): part(name+far_, hx+(ROUND+back)*math.sin(a), y, MIDDLE-(ROUND+back)*math.cos(a), about(-a), sc or (size,)*3, pane)
        # nearest first, so that what they hide is not painted for nothing; and those in the same light together
        for i, (ang_, z_, gold) in enumerate(list_):
            stand(('bay', 'bayF', 'bayW')[gold], ang_); top = (7.05 if gold else 6.2)*size; stand('lamp1' if i in look.done else 'lamp0', ang_, 1.15*size, (size*1.25,)*3, 3.05*size)
            if top < 8.5: stand('over', ang_, 0., (size, 8.6-top, size), top)
        for i in range(len(list_)+1): stand('col', ang[0]-step/2+i*step, -.12)
        k = 1
        while list_ and (e := abs(ang[0])+k*step) < 1.25:
            for m_ in (-1, 1): stand('arc', m_*e); stand('over', m_*e, 0., (size, 8.6-6.2*size, size), 6.2*size)
            k += 1
        for lit_ in (False, True):
            for i, (ang_, z_, gold) in enumerate(list_):
                if (i in look.done) == lit_: light(True, dim*(1.02 if lit_ else .80)); stand('room', ang_); stand('mat', ang_, 5.3*size)
        if not inside:                                                           # a lamp in every arch of the front
            for i in range(FIVE): light(True, .9); part('lamp1~' if i == look.lit else 'lamp0~', front_x(i), 4.25, -.5, size=(1.5,)*3)
            p, q = s.sky; g.UseProgram(p); arrays(1); mat(q['m'], s.rot); g.CullFace(0x0405); g.DepthMask(0); g.Uniform3f(q['v'], *own)
            for k in 'HGZ': g.Uniform3f(q[k], *sky[k])
            g.Uniform2f(q['y'], *Y); g.Uniform1f(q['h'], sky['h']); g.DrawArrays(4, *SKYBALL); g.Enable(0x0BE2)
            if night > .01: p, q = s.star; g.UseProgram(p); mat(q['m'], s.rot); g.Uniform3f(q['v'], *grey); g.BlendFunc(0x0302, 1); g.Uniform1f(q['k'], night); g.Uniform1f(q['z'], h/600); g.BindBuffer(ARR, s.dots); g.VertexAttribPointer(0, 4, 0x1406, 0, 0, None); g.DrawArrays(0, 0, 1100)
            if not plain: p, q = s.dome; g.UseProgram(p); arrays(2); g.Uniform1i(q['s'], 0); g.Uniform3f(q['v'], *own); g.BlendFunc(0x0302, 0x0303); k = [min(1, .25*sky['Z'][i]+.35*sky['H'][i]+.5*sky['G'][i]) for i in range(3)]; c, n_ = math.cos(1.1), math.sin(1.1); mat(q['m'], mul(s.rot, [c, 0, -n_, 0, 0, 1, 0, 0, n_, 0, c, 0, 0, 0, 0, 1])); g.Uniform4f(q['k'], *k, .8-.6*night); g.BindTexture(TEX2D, s.tex['clouds']); g.DrawArrays(4, *SKYBALL)
            g.CullFace(0x0404)
        g.Enable(0x0BE2); g.DepthMask(0); g.Disable(0x0B44); p, q = s.spr; g.UseProgram(p); mat(q['m'], s.vp); g.Uniform1i(q['s'], 0); g.Uniform3f(q['v'], *grey); [g.DisableVertexAttribArray(i) for i in (1, 2, 3)]; g.EnableVertexAttribArray(0); g.BindBuffer(ARR, s.qb); g.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        def bill(o, a, b=None): b = a if b is None else b; g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *(v*a for v in R)); g.Uniform3f(q['h'], *(v*b for v in T)); g.DrawArrays(5, 0, 4)
        def lay(o, r_, h_): g.Uniform3f(q['o'], *o); g.Uniform3f(q['r'], *r_); g.Uniform3f(q['h'], *h_); g.DrawArrays(5, 0, 4)
        def tint(*k): g.Uniform4f(q['k'], *k)
        warm = (1., .80, .44) if not plain else (1., 1., 1.)
        if not inside:
            D = 185.; o = (s.at[0]+D*side*.80, s.at[1]+D*(.13+.44*math.sin(math.pi*along)), s.at[2]-D); g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            if kind == 'sun': red = ease(up/14); tint(1, .66+.30*red, .34+.46*red, .34 if not plain else .0); bill(o, 84)
            else: tint(.95, .93, .80, .22); bill(o, 60)
            g.BlendFunc(0x0302, 0x0303); g.BindTexture(TEX2D, s.tex[kind]); tint(1, 1, 1, 1); bill(o, 13 if kind == 'sun' else 14)
            g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
            soft_ = 1.-.85*dark      # in the dark theme the lamp over the door does not dazzle as you come up to it
            if look.lit is not None: x = front_x(look.lit); tint(*warm, .75*soft_ if not (plain and day) else .0); bill((x, 4.4, -.3), 6.2); tint(*warm, .34*soft_ if not (plain and day) else 0.); bill((x, 2.2, .3), 7.5)
            if look.lit is None and look.idle: tint(1, .76, .20, .95); [bill((e*19, 19.1, -.9), 6.5) for e in (-1, 1)]
            if dusk > .05 and not (plain and day): tint(*warm, .6*dusk); [bill((e*16.6, 3.44, z_), 3.4) for e in (-1, 1) for z_ in (2.6, 9, 15.4)]; [bill((e*19, 19.1, -.6), 4.4) for e in (-1, 1)]
        g.BlendFunc(0x0302, 1); g.BindTexture(TEX2D, s.tex['glow'])
        for i, (a, z_, gold) in enumerate(list_):
            if i in look.done: x, z = bay_at((a,), hx, 1.05*size); tint(*warm, .62*dim*(1.-.75*dark*ease((11.-math.hypot(x-eye.x, z-eye.z))/8.))); bill((x, 3.2*size, z), 3.6*size)
        if inside and not (plain and day): tint(*warm, .26 if not plain else .07); bill((hx, 6.9, -10.8), 11, 5)
        # words, on boards. They are the only things that keep their colours in the plain themes
        g.BlendFunc(0x0302, 0x0303); tint(1, 1, 1, 1); g.Uniform3f(q['v'], *own)
        if not inside:
            for i, (key, paint) in look.names.items():
                k = min(1., max(0., (eye.z-4.)/6.)) if eye.z < 10 else 1.
                if k > 0: t, r_ = s.word(key, paint); g.BindTexture(TEX2D, t); tint(1, 1, 1, k); lay((front_x(i), 2.8, .12), (4.1, 0, 0), (0, 4.1/r_, 0))
            if look.time: t, r_ = s.word(*look.time); g.BindTexture(TEX2D, t); wide, high = TIME[3]*2, TIME[3]*2/r_; k = min(1., TIME[4]*2/high); tint(1, 1, 1, 1); lay(TIME[:3], (wide*k, 0, 0), (0, high*k, 0))
        if inside or near > .05:
            for i, (key, paint) in look.signs.items():
                if i >= len(list_): continue
                a, z_, gold = list_[i]; t, r_ = s.word(key, paint); g.BindTexture(TEX2D, t); x, z = bay_at((a,), hx, -.10); c, n_ = math.cos(a), math.sin(a); y = SIGN[1 if gold else 0]*size; wide = 3.3*size; tint(1, 1, 1, 1 if inside else ease((14-eye.z)/12.)); lay((x, y, z), (wide*c, 0, wide*n_), (0, wide/r_, 0))
        if not inside and look.door is not None:                                 # you walk into the light: it fills the arch you chose, and thins away on the other side
            k = ease((9.-eye.z)/6.5)
            if k > 0: g.BindTexture(TEX2D, s.tex['']); tint(*s.shine(look), k); lay((front_x(look.door), 2.9, -1.05), (5., 0, 0), (0, 6.4, 0))
        g.DepthMask(1)
        if look.veil > 0: g.Disable(0x0B71); g.BindTexture(TEX2D, s.tex['']); tint(*s.shine(look), look.veil); lay(tuple(s.at[i]+F_[i] for i in range(3)), tuple(v*4 for v in R), tuple(v*4 for v in T))
    @staticmethod
    def shine(look): return {'colour': (1., .93, .76), 'night': (1., .93, .76), 'light': (1., 1., 1.)}.get(look.theme, (.10, .10, .10))
TIME = (0., 13.35, -3.6, 3.8, 1.4)     # the time on the dome: where its middle is, and half its width and height at most
SIGN = (4.72, 5.45)                     # how high the middle of a board is over an arch 4 m wide: a plain one, and the fardh
BOARD = 2.05                            # the shape of a board in the hall, wide to high
