"""The earth, as it is seen from far away: a painted map wrapped round a ball, lit by the sun where the sun really is.

Drawn by the graphics (OpenGL ES 2, Raspberry Pi 4), with everything that lies on it: the lines, the dots and the names. Still, it is drawn on a surface that is never shown and handed over as an
ordinary picture. While it moves it goes straight on to a small window of its own over the page (Glass), and so never leaves the graphics, which is much quicker.
If the graphics cannot do it, get() gives None and the app keeps the page it had.
North is y, and the middle of the map (Greenwich, on the equator) is z. Places are latitude and longitude in degrees."""
import math, os, struct, sys
from array import array
from ctypes import CFUNCTYPE, c_void_p, c_int, c_uint, c_float, c_ubyte, c_char_p, c_ssize_t, byref, create_string_buffer, cast
from .qt import ASSETS, Qt, QtCore, QtGui
RAD = math.pi/180
I, U, F, P = c_int, c_uint, c_float, c_void_p
SIG = dict(Viewport=(None, I, I, I, I), GetError=(U,), GetString=(c_char_p, U), GenBuffers=(None, I, P), BindBuffer=(None, U, U), BufferData=(None, U, c_ssize_t, P, U), GenTextures=(None, I, P), BindTexture=(None, U, U), ActiveTexture=(None, U), TexParameteri=(None, U, U, I),
 TexImage2D=(None, U, I, I, I, I, I, U, U, P), DeleteTextures=(None, I, P), CreateShader=(U, U), ShaderSource=(None, U, I, P, P), CompileShader=(None, U), GetShaderiv=(None, U, U, P), GetShaderInfoLog=(None, U, I, P, P), CreateProgram=(U,), AttachShader=(None, U, U), BindAttribLocation=(None, U, U, c_char_p),
 LinkProgram=(None, U), GetProgramiv=(None, U, U, P), UseProgram=(None, U), GetUniformLocation=(I, U, c_char_p), Uniform1f=(None, I, F), Uniform2f=(None, I, F, F), Uniform3f=(None, I, F, F, F), Uniform4f=(None, I, F, F, F, F), Uniform1i=(None, I, I), EnableVertexAttribArray=(None, U), VertexAttribPointer=(None, U, I, U, c_ubyte, I, P),
 DrawArrays=(None, U, I, I), GenFramebuffers=(None, I, P), BindFramebuffer=(None, U, U), FramebufferTexture2D=(None, U, U, U, U, I), CheckFramebufferStatus=(U, U), ReadPixels=(None, I, I, I, I, U, U, P), PixelStorei=(None, U, I), DeleteFramebuffers=(None, I, P), GetIntegerv=(None, U, P), Enable=(None, U), Disable=(None, U), BlendFunc=(None, U, U), ClearColor=(None, F, F, F, F), Clear=(None, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte), DeleteBuffers=(None, I, P), DisableVertexAttribArray=(None, U))
TEX2D, ARR, FB = 0x0DE1, 0x8892, 0x8D40
# Places on the picture are in dots from its top left. S: how big it is. f: 1 on a window, -1 in a picture for Qt, whose first row is the top one. i: 1 for Qt, which wants the blue first.
BALL_V = b"attribute vec2 p; uniform vec4 r; uniform vec2 S; uniform float f; varying vec2 t; void main(){ t = p; vec2 q = (r.xy+p*r.zw)/S*2.0-1.0; gl_Position = vec4(q.x, -q.y*f, 0.0, 1.0); }"
LINE_V = b"""attribute vec3 a, b; attribute vec4 e; uniform vec4 v; uniform vec4 r; uniform vec2 S; uniform float f, h; uniform vec2 j; varying vec3 d; varying vec3 k;
vec2 tilt(vec3 n){ return vec2(n.x*j.x-n.y*j.y, -n.x*j.y-n.y*j.x); }
vec3 turn(vec3 n){ float X = n.x*v.z-n.z*v.w, Z = n.z*v.z+n.x*v.w; return vec3(X, n.y*v.x-Z*v.y, n.y*v.y+Z*v.x); }
void main(){ vec3 A = turn(a), B = turn(b); vec2 P = r.xy+tilt(A)*r.z, Q = r.xy+tilt(B)*r.z; vec2 g = Q-P; float l = max(length(g), .001); g /= l; float o = h+1.0; vec2 c = mix(P, Q, e.x)+g*(e.x*2.0-1.0)*o+vec2(-g.y, g.x)*e.y*o;
 float w = max(e.w-e.z, .00001); d = vec3(e.y*o, e.x*l+(e.x*2.0-1.0)*o, l); k = vec3(e.z, mix(A.z, B.z, e.x), l/w); c = c/S*2.0-1.0; gl_Position = vec4(c.x, -c.y*f, 0.0, 1.0); }"""
# d: how far to the side, how far along this piece, how long it is, in dots. k: how far along the whole line this piece begins, in radiuses; how near it is to us; dots to a radius, here
LINE_F = b"""
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec3 d; varying vec3 k; uniform float h, i; uniform vec2 g; uniform vec3 c;
void main(){ float x = max(max(-d.y, d.y-d.z), 0.0);
 if (g.x > 0.0) { float m = mod(k.x+d.y/k.z, g.x+g.y)-(g.x+g.y)*.5; x = max(x, max(abs(m)-g.x*.5, 0.0)*k.z); }
 float a = clamp(h+.5-length(vec2(d.x, x)), 0.0, 1.0)*smoothstep(.0, .03, k.y); gl_FragColor = vec4((i > .5 ? c.bgr : c)*a, a); }"""
PIC_V = b"attribute vec2 p; uniform vec4 r; uniform vec2 S; uniform float f; varying vec2 t; void main(){ t = p*.5+.5; vec2 q = (r.xy+t*r.zw)/S*2.0-1.0; gl_Position = vec4(q.x, -q.y*f, 0.0, 1.0); }"
PIC_F = b"precision mediump float; varying vec2 t; uniform sampler2D s; uniform float i; void main(){ vec4 o = texture2D(s, t); gl_FragColor = i > .5 ? o.bgra : o; }"
# t: from the middle of the ball, in radiuses, downwards
BALL_F = b"""
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 t; uniform sampler2D s; uniform float z, l, e, k, i; uniform vec2 c, j; uniform vec3 L, b; uniform vec4 h;
void main(){
 vec2 q = vec2(t.x*j.x-t.y*j.y, -t.y*j.x-t.x*j.y)*z; float r = dot(q, q); float o = sqrt(r); float w = sqrt(max(0.0, 1.0-r));
 vec3 n = vec3(q.x, q.y*c.x+w*c.y, w*c.x-q.y*c.y);
 vec2 u = vec2(fract((atan(n.x, n.z)+l)*.15915494+.5), .5-asin(clamp(n.y, -1.0, 1.0))*.31830989);
 vec3 a = texture2D(s, u).rgb; float d = dot(n, L); float y = smoothstep(-.10, .055, d);
 vec3 colour = mix(a*vec3(.26, .33, .54)+vec3(.022, .038, .10), a*1.10, y)+(vec3(1.0, .66, .30)-a)*exp(-(d+.012)*(d+.012)*900.0)*.36;
 vec3 plain = a*mix(h.x, 1.0, y)+h.y*(1.0-y);
 vec3 f = mix(colour, plain, k)*mix(.70+.30*sqrt(w), 1.0, k*h.w);
 float edge = clamp((1.0-o)/e+.5, 0.0, 1.0); vec3 back = b+h.z*exp(-max(0.0, o-1.0)*62.0)*(vec3(.52, .76, .86)-b);
 vec3 g = mix(back, f, edge); gl_FragColor = vec4(i > .5 ? g.bgr : g, 1.0); }"""
MAPS = dict(colour='earth.jpg', light='earth-light.png', dark='earth-dark.png')
MAPS['night'] = MAPS['colour']

class GL: pass
class Globe:
    one = None; failed = False
    @classmethod
    def get(cls):
        """The one globe, made the first time it is needed; None if this screen cannot draw it."""
        if cls.one is None and not cls.failed:
            try: cls.one = cls()
            except Exception as why: cls.give_up(why)
        return cls.one
    @classmethod
    def give_up(cls, why): cls.failed = True; cls.one = None; print(f'our world: {why!r}; not available', file=sys.stderr)
    def __init__(s):
        f = QtGui.QSurfaceFormat(); f.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES); f.setVersion(2, 0); f.setSamples(0); s.surface = QtGui.QOffscreenSurface(); s.surface.setFormat(f); s.surface.create(); s.context = QtGui.QOpenGLContext(); s.context.setFormat(s.surface.requestedFormat())
        if not s.surface.isValid() or not s.context.create(): raise RuntimeError('no OpenGL ES')
        s.current(); g = s.g = GL()
        for n, (res, *args) in SIG.items():
            a = s.context.getProcAddress(('gl'+n).encode()); a = int(a) if a else 0
            if not a: raise RuntimeError('gl'+n+' missing')
            setattr(g, n, CFUNCTYPE(res, *args)(a))
        s.ball = s.prog(BALL_V, BALL_F, (b'p',), 'szleckLbhirSfj'); s.line = s.prog(LINE_V, LINE_F, (b'a', b'b', b'e'), 'vrSfhigcj'); s.pic = s.prog(PIC_V, PIC_F, (b'p',), 'rSfsi')
        b = c_uint(); g.GenBuffers(1, byref(b)); g.BindBuffer(ARR, b); g.BufferData(ARR, 32, struct.pack('8f', -1, -1, 1, -1, -1, 1, 1, 1), 0x88E4); s.quad = b.value; s.maps = {}; s.frames = {}; s.words = {}; s.lines = {}; big = c_int(); g.GetIntegerv(0x0D33, byref(big)); s.most = max(1024, big.value)
    def prog(s, v, f, attrs, unis):
        g = s.g; p = g.CreateProgram()
        for kind, src in ((0x8B31, v), (0x8B30, f)):
            h = g.CreateShader(kind); b = create_string_buffer(src); arr = (c_void_p*1)(cast(b, c_void_p)); g.ShaderSource(h, 1, arr, None); g.CompileShader(h); ok = c_int(); g.GetShaderiv(h, 0x8B81, byref(ok))
            if not ok.value: log = create_string_buffer(2000); g.GetShaderInfoLog(h, 2000, None, log); raise RuntimeError(log.value.decode())
            g.AttachShader(p, h)
        for i, a in enumerate(attrs): g.BindAttribLocation(p, i, a)
        g.LinkProgram(p); ok = c_int(); g.GetProgramiv(p, 0x8B82, byref(ok))
        if not ok.value: raise RuntimeError('link failed')
        return p, {n: g.GetUniformLocation(p, n.encode()) for n in unis}
    def current(s):
        if not s.context.makeCurrent(s.surface): raise RuntimeError('the graphics went away')
    def map(s, theme):
        if theme not in s.maps:
            g = s.g; im = QtGui.QImage(os.path.join(ASSETS, 'data', MAPS[theme]))
            if im.isNull(): raise RuntimeError('the map is missing from the data folder')
            if im.width() > s.most: im = im.scaledToWidth(s.most, QtCore.Qt.TransformationMode.SmoothTransformation)
            [g.DeleteTextures(1, byref(c_uint(v))) for v in s.maps.values()]; s.maps = {theme: s.upload(im.convertToFormat(QtGui.QImage.Format.Format_RGBA8888))}      # one at a time: each is 18 MB
        return s.maps[theme]
    def upload(s, im):
        g = s.g; p = im.constBits(); p.setsize(im.sizeInBytes()) if hasattr(p, 'setsize') else None; t = c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t); g.PixelStorei(0x0CF5, 4); g.TexImage2D(TEX2D, 0, 0x1908, im.width(), im.height(), 0, 0x1908, 0x1401, bytes(p)); [g.TexParameteri(TEX2D, a, b) for a, b in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F))]; return t.value
    def frame(s, w, h):
        """Somewhere to draw a picture of this size: (it, its texture)."""
        if (w, h) not in s.frames:
            g = s.g
            while len(s.frames) >= 4: f, t = s.frames.pop(next(iter(s.frames))); g.DeleteFramebuffers(1, byref(c_uint(f))); g.DeleteTextures(1, byref(c_uint(t)))
            f, t = c_uint(), c_uint(); g.GenTextures(1, byref(t)); g.BindTexture(TEX2D, t); g.TexImage2D(TEX2D, 0, 0x1908, w, h, 0, 0x1908, 0x1401, None); [g.TexParameteri(TEX2D, a, b) for a, b in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F))]; g.GenFramebuffers(1, byref(f)); g.BindFramebuffer(FB, f); g.FramebufferTexture2D(FB, 0x8CE0, TEX2D, t, 0)
            if g.CheckFramebufferStatus(FB) != 0x8CD5: raise RuntimeError('cannot draw into a picture')
            s.frames[w, h] = f.value, t.value
        return s.frames[w, h]
    def _strip(s, key, ways):
        """Lines over the ground, handed to the graphics once: (what, how many corners). ways: lists of places on the ball."""
        if key not in s.lines:
            g = s.g
            while len(s.lines) >= 12: g.DeleteBuffers(1, byref(c_uint(s.lines.pop(next(iter(s.lines)))[0])))
            out = array('f'); n = 0
            for way in ways:
                at = 0.
                for a, b in zip(way, way[1:]):
                    to = at+math.dist(a, b); n += 6
                    for x, y in ((0., -1.), (1., -1.), (0., 1.), (0., 1.), (1., -1.), (1., 1.)): out.extend((*a, *b, x, y, at, to))
                    at = to
            v = c_uint(); g.GenBuffers(1, byref(v)); g.BindBuffer(ARR, v); g.BufferData(ARR, len(out)*4, out.tobytes(), 0x88E4); s.lines[key] = v.value, n
        return s.lines[key]
    def _pic(s, tex, x, y, w, h): g = s.g; g.BindTexture(TEX2D, tex); g.Uniform4f(s.pic[1]['r'], x, y, w, h); g.DrawArrays(5, 0, 4)
    def _ball(s, c, x, y, R, w, h, f, i):
        g = s.g; p, u = s.ball; m = s.map(c.theme); g.UseProgram(p); g.BindTexture(TEX2D, m); g.Uniform1i(u['s'], 0); g.Uniform1f(u['z'], c.margin); g.Uniform1f(u['e'], 1/R); g.Uniform1f(u['l'], (c.lon % 360)*RAD); g.Uniform2f(u['c'], math.cos(c.lat*RAD), math.sin(c.lat*RAD)); g.Uniform2f(u['j'], math.cos(c.roll*RAD), math.sin(c.roll*RAD)); g.Uniform4f(u['r'], x, y, R*c.margin, R*c.margin); g.Uniform2f(u['S'], w, h); g.Uniform1f(u['f'], f); g.Uniform1f(u['i'], i)
        a, b = c.sun[0]*RAD, (c.sun[1]-c.lon)*RAD; g.Uniform3f(u['L'], math.cos(a)*math.sin(b), math.sin(a), math.cos(a)*math.cos(b)); g.Uniform3f(u['b'], *c.back); g.Uniform1f(u['k'], 0. if c.theme in ('colour', 'night') else 1.); g.Uniform4f(u['h'], *dict(colour=(1., 0., .55, 0.), night=(1., 0., .55, 0.), light=(.70, 0., 0., 1.), dark=(.55, 0., 0., 1.))[c.theme])
        g.BindBuffer(ARR, s.quad); s._arrays(1); g.VertexAttribPointer(0, 2, 0x1406, 0, 0, None); g.DrawArrays(5, 0, 4)
    def _arrays(s, n): [(s.g.EnableVertexAttribArray if i < n else s.g.DisableVertexAttribArray)(i) for i in range(3)]
    def _draw(s, target, c, size, qt):
        """The whole picture. size: how finely the ball itself is drawn; what lies on it is always drawn whole."""
        g = s.g; f, i = (-1., 1.) if qt else (1., 0.); w, h = c.w, c.h; g.Disable(0x0BE2); g.ActiveTexture(0x84C0); g.ColorMask(1, 1, 1, 1); small = None
        if len(s.words) > 90: [g.DeleteTextures(1, byref(c_uint(t))) for t, *_ in s.words.values()]; s.words = {}
        near = 2*c.R*c.margin > 1.3*max(w, h)          # so close that most of the ball is off the picture: only what is on it is drawn smaller
        if size < 1 and near: n, m = max(32, int(w*size)), max(32, int(h*size)); small = s.frame(n, m); g.BindFramebuffer(FB, small[0]); g.Viewport(0, 0, n, m); g.ClearColor(*c.back, 1.); g.Clear(0x4000); s._ball(c, c.x*n/w, c.y*n/w, c.R*n/w, n, m, -1., 0.)
        elif size < 1: n = max(32, int(2*c.R*c.margin*size)); small = s.frame(n, n); g.BindFramebuffer(FB, small[0]); g.Viewport(0, 0, n, n); s._ball(c, n/2, n/2, n/2/c.margin, n, n, -1., 0.)
        g.BindFramebuffer(FB, target); g.Viewport(0, 0, w, h); b = c.back; g.ClearColor(*(b[::-1] if qt else b), 1.); g.Clear(0x4000)
        if small is None: s._ball(c, c.x, c.y, c.R, w, h, f, i)
        g.Enable(0x0BE2); g.BlendFunc(1, 0x0303); g.ColorMask(1, 1, 1, 0); p, u = s.pic                      # the window stays solid whatever is laid on it
        def pics(): g.UseProgram(p); g.Uniform1i(u['s'], 0); g.Uniform2f(u['S'], w, h); g.Uniform1f(u['f'], f); g.Uniform1f(u['i'], i); g.BindBuffer(ARR, s.quad); s._arrays(1); g.VertexAttribPointer(0, 2, 0x1406, 0, 0, None)
        if small: pics(); k = c.R*c.margin; s._pic(small[1], *((0, 0, w, h) if near else (c.x-k, c.y-k, 2*k, 2*k)))
        if c.lines:
            strips = [s._strip(k, ways) for k, ways, *_ in c.lines]; q, z = s.line; g.UseProgram(q); g.Uniform4f(z['v'], math.cos(c.lat*RAD), math.sin(c.lat*RAD), math.cos(c.lon*RAD), math.sin(c.lon*RAD)); g.Uniform4f(z['r'], c.x, c.y, c.R, 0.); g.Uniform2f(z['j'], math.cos(c.roll*RAD), math.sin(c.roll*RAD)); g.Uniform2f(z['S'], w, h); g.Uniform1f(z['f'], f); g.Uniform1f(z['i'], i); s._arrays(3)
            for (v, n), (_, _, wide, colour, edge, over, dash) in zip(strips, c.lines):
                g.BindBuffer(ARR, v); [g.VertexAttribPointer(j, m, 0x1406, 0, 40, o or None) for j, m, o in ((0, 3, 0), (1, 3, 12), (2, 4, 24))]; g.Uniform2f(z['g'], *(dash or (0., 0.)))
                for hw, col in (((wide+over)/2, edge), (wide/2, colour)): g.Uniform1f(z['h'], hw); g.Uniform3f(z['c'], *col); g.DrawArrays(4, 0, n)
        pics()
        for key, make, x, y, *more in c.sprites:
            if key not in s.words: im = make(); s.words[key] = s.upload(im.convertToFormat(QtGui.QImage.Format.Format_RGBA8888_Premultiplied)), im.width(), im.height()
            t, a, b = s.words[key]
            if more: a *= more[0]; b *= more[0]
            s._pic(t, round(x-a/2), round(y-b/2), a, b)
        g.ColorMask(1, 1, 1, 1); g.Disable(0x0BE2)
        if g.GetError(): raise RuntimeError('OpenGL error')
    def picture(s, c, size=1.):
        """The scene as an ordinary picture. None if it could not be done, and then it is not tried again."""
        try:
            s.current(); f = s.frame(c.w, c.h)[0]; s._draw(f, c, size, True); im = QtGui.QImage(c.w, c.h, QtGui.QImage.Format.Format_RGB32); s.g.PixelStorei(0x0D05, 4); p = im.bits(); s.g.ReadPixels(0, 0, c.w, c.h, 0x1908, 0x1401, int(p))
            if s.g.GetError(): raise RuntimeError('OpenGL error')
            return im
        except Exception as why: Globe.give_up(why); return None
    def show(s, window, c, size=1.):
        """The scene straight on to a window. False if it could not be done; the other way is still there."""
        try:
            if not s.context.makeCurrent(window): return False
            s._draw(s.context.defaultFramebufferObject(), c, size, False); s.context.swapBuffers(window); return True
        except Exception as why: print(f'our world: {why!r}; moving the slower way', file=sys.stderr); return False

class Scene:
    """What there is to draw, in dots. x, y, R: the middle of the ball, and its radius. sun: the place it stands over. margin: how far the glow round the ball reaches, in radiuses.
    lines: [(key, lists of places, width, colour, edge, how much wider the edge is, (dash, space) in radiuses, or None)]. sprites: [(key, how to paint it, middle x, y)], the last on top. The key says when it must be made again."""
    def __init__(c, w, h, x, y, R, lat, lon, sun, theme='colour', back='#fdf8ec', margin=1.06, roll=0.): c.roll = roll; c.w, c.h, c.x, c.y, c.R, c.lat, c.lon, c.sun, c.theme, c.margin = w, h, x, y, R, lat, lon, sun, theme, margin; c.back = rgb(back); c.lines = []; c.sprites = []
def rgb(name): q = QtGui.QColor(name); return q.redF(), q.greenF(), q.blueF()

class Glass(QtGui.QWindow):
    """A window of its own over the page, for the graphics to draw on directly. Touches go through it to the app."""
    def __init__(self, over, globe): super().__init__(over); self.setSurfaceType(QtGui.QSurface.SurfaceType.OpenGLSurface); self.setFormat(globe.context.format()); self.setFlags(self.flags() | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.FramelessWindowHint)

# ---- places on the ball, without the graphics ----
def vector(lat, lon): a, b = lat*RAD, lon*RAD; return math.cos(a)*math.sin(b), math.sin(a), math.cos(a)*math.cos(b)
def place(v): return math.degrees(math.asin(max(-1., min(1., v[1])))), math.degrees(math.atan2(v[0], v[2]))
def along(a, b, t):
    """Part of the way from one to the other, by the shortest way over the ground. a, b: vectors."""
    d = max(-1., min(1., sum(p*q for p, q in zip(a, b))))
    if d < -.99999: b = b[0]+.01, b[1]+.02, b[2]-.01; n = math.sqrt(sum(q*q for q in b)); b = tuple(q/n for q in b); d = max(-1., min(1., sum(p*q for p, q in zip(a, b))))      # the very other side of the earth: every way is as short, so take one
    w = math.acos(d)
    if w < 1e-6: return a
    p, q = math.sin((1-t)*w)/math.sin(w), math.sin(t*w)/math.sin(w); return tuple(p*x+q*y for x, y in zip(a, b))
class View:
    """Which way the ball is turned: the place that faces us, and how far north has been tilted to the left, in degrees."""
    def __init__(self, lat, lon, roll=0.): self.roll = roll; self.p, self.q = math.cos(roll*RAD), math.sin(roll*RAD); self.lat, self.lon = lat, lon; self.c, self.n = math.cos(lat*RAD), math.sin(lat*RAD); self.cl, self.sl = math.cos(lon*RAD), math.sin(lon*RAD)
    def see(self, v):
        """(right, up, near) in radiuses from the middle. near below 0: round the back."""
        x, y, z = v; X, Z = x*self.cl-z*self.sl, z*self.cl+x*self.sl; Y = y*self.c-Z*self.n; return X*self.p-Y*self.q, X*self.q+Y*self.p, y*self.n+Z*self.c
    def under(self, x, y):
        """The place under a spot on the ball, or None beside it."""
        r = x*x+y*y
        if r >= 1: return None
        x, y = x*self.p+y*self.q, y*self.p-x*self.q; w = math.sqrt(1-r); Y, Z = y*self.c+w*self.n, w*self.c-y*self.n; return place((x*self.cl+Z*self.sl, Y, Z*self.cl-x*self.sl))
