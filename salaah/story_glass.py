"""The graphics chip draws Story mode's whole-screen picture (story_wide.py), so that the processor need not.

WHY. Drawn by the processor, a picture this big thirty times a second takes about twice the work of the page it
stands on, and the Pi has little to spare while it unpacks the film and plays the voice. The chip does the
stretching, the gliding and the melting for almost nothing.

HOW is the walk through the arches' own way, already proven on the mat (salaah_doors/screen.py, Glass): a window of
its own laid over the app's, which lets touches through. If it cannot be had, nothing is said to anybody and
story_wide.py goes on drawing for itself.

Everything is one shape: a picture, laid on a rectangle, darker or fainter. Qt keeps its pictures blue first, so the
colours are turned round by the chip and not by the processor.
"""
from __future__ import annotations

import struct
import sys
from ctypes import CFUNCTYPE, byref, c_char_p, c_float, c_int, c_ssize_t, c_ubyte, c_uint, c_void_p, cast, create_string_buffer

from .qt import QtCore, QtGui, Qt

I, U, F, P = c_int, c_uint, c_float, c_void_p
SIG = dict(Viewport=(None, I, I, I, I), GetError=(U,), Enable=(None, U), BlendFunc=(None, U, U), ColorMask=(None, c_ubyte, c_ubyte, c_ubyte, c_ubyte),
           GenBuffers=(None, I, P), BindBuffer=(None, U, U), BufferData=(None, U, c_ssize_t, P, U), GenTextures=(None, I, P), DeleteTextures=(None, I, P),
           BindTexture=(None, U, U), TexParameteri=(None, U, U, I), TexImage2D=(None, U, I, I, I, I, I, U, U, P), TexSubImage2D=(None, U, I, I, I, I, I, U, U, P),
           CreateShader=(U, U), ShaderSource=(None, U, I, P, P), CompileShader=(None, U), GetShaderiv=(None, U, U, P), GetShaderInfoLog=(None, U, I, P, P),
           CreateProgram=(U,), AttachShader=(None, U, U), BindAttribLocation=(None, U, U, c_char_p), LinkProgram=(None, U), GetProgramiv=(None, U, U, P), UseProgram=(None, U),
           GetUniformLocation=(I, U, c_char_p), Uniform4f=(None, I, F, F, F, F), Uniform2f=(None, I, F, F), Uniform1i=(None, I, I), EnableVertexAttribArray=(None, U),
           VertexAttribPointer=(None, U, I, U, c_ubyte, I, P), DrawArrays=(None, U, I, I), ReadPixels=(None, I, I, I, I, U, U, P))
TEX, ARRAY, RGBA, BYTES = 0x0DE1, 0x8892, 0x1908, 0x1401
VERTEX = b"""attribute vec2 p; uniform vec4 at; uniform vec4 of; varying vec2 t;
void main(){ gl_Position = vec4(at.xy + p*at.zw, 0.0, 1.0); t = of.xy + p*of.zw; }"""
FRAGMENT = b"""#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 t; uniform sampler2D s; uniform vec2 k; void main(){ vec4 c = texture2D(s, t).bgra; gl_FragColor = vec4(c.rgb*k.x, c.a)*k.y; }"""


class Glass(QtGui.QWindow):
    """The window over the page. Touches go through it to the app; if a desktop will not have that, they are passed on."""

    def __init__(self, over, shape):
        super().__init__(over)
        self.setSurfaceType(QtGui.QSurface.SurfaceType.OpenGLSurface)
        self.setFormat(shape)
        self.setFlags(self.flags() | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
                      | Qt.WindowType.FramelessWindowHint)
        self.to = None              # the Wide it is showing

    def mousePressEvent(self, event) -> None:
        if self.to is not None:
            self.to.mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.to is not None:
            self.to.mouseReleaseEvent(event)


class Light:
    """The chip, its one program and the pictures it holds. Made once, the first time it is wanted."""
    one: "Light | None" = None
    failed = False

    @classmethod
    def get(cls) -> "Light | None":
        if cls.one is None and not cls.failed:
            try:
                cls.one = cls()
            except Exception as why:                                    # noqa: BLE001 - whatever it is, the other way is there
                cls.give_up(why)
        return cls.one

    @classmethod
    def give_up(cls, why) -> None:
        one, cls.one, cls.failed = cls.one, None, True
        print(f"story mode: {why!r}; the picture is drawn without the graphics chip", file=sys.stderr)
        if one is not None:
            one.put_away()

    def __init__(self):
        shape = QtGui.QSurfaceFormat()
        shape.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGLES)
        shape.setVersion(2, 0)
        shape.setSamples(0)
        shape.setSwapInterval(0)        # never wait for the screen on the thread that runs the app
        self.nowhere = QtGui.QOffscreenSurface()
        self.nowhere.setFormat(shape)
        self.nowhere.create()
        self.context = QtGui.QOpenGLContext()
        self.context.setFormat(self.nowhere.requestedFormat())
        if not self.nowhere.isValid() or not self.context.create() or not self.context.makeCurrent(self.nowhere):
            raise RuntimeError("no OpenGL ES")
        for name, (gives, *takes) in SIG.items():
            at = self.context.getProcAddress(("gl" + name).encode())
            if not at or not int(at):
                raise RuntimeError(f"gl{name} missing")
            setattr(self, name, CFUNCTYPE(gives, *takes)(int(at)))
        self.program = self.build()
        self.at, self.of, self.k, self.s = (self.GetUniformLocation(self.program, n) for n in (b"at", b"of", b"k", b"s"))
        corners, buffer = struct.pack("8f", 0, 0, 1, 0, 0, 1, 1, 1), c_uint()
        self.GenBuffers(1, byref(buffer))
        self.corners = buffer.value
        self.BindBuffer(ARRAY, self.corners)
        self.BufferData(ARRAY, len(corners), corners, 0x88E4)
        self.held: dict[str, tuple] = {}            # a name: which texture, what is on it, and its size
        self.glass: Glass | None = None
        self.going = QtCore.QTimer()
        self.going.setSingleShot(True)
        self.going.timeout.connect(self.put_away)

    def build(self) -> int:
        program = self.CreateProgram()
        for kind, words in ((0x8B31, VERTEX), (0x8B30, FRAGMENT)):
            shader, ok = self.CreateShader(kind), c_int()
            text = create_string_buffer(words)
            self.ShaderSource(shader, 1, (c_void_p * 1)(cast(text, c_void_p)), None)
            self.CompileShader(shader)
            self.GetShaderiv(shader, 0x8B81, byref(ok))
            if not ok.value:
                log = create_string_buffer(2000)
                self.GetShaderInfoLog(shader, 2000, None, log)
                raise RuntimeError(log.value.decode())
            self.AttachShader(program, shader)
        self.BindAttribLocation(program, 0, b"p")
        self.LinkProgram(program)
        self.GetProgramiv(program, 0x8B82, byref(ok))
        if not ok.value:
            raise RuntimeError("link failed")
        return program

    # ---- the window ----

    def open(self, wide) -> bool:
        """Ask for the window, over the whole of the app's. It is there only once ready() says so."""
        over = wide.window().windowHandle()
        if over is None or not over.isVisible():
            return False
        self.going.stop()
        try:
            if self.glass is not None and self.glass.parent() is not over:
                self.glass = None
        except RuntimeError:                        # it went with a window that has gone
            self.glass = None
        try:
            if self.glass is None:
                self.glass = Glass(over, self.context.format())
            self.glass.to = wide
            self.fit(wide)
            self.glass.show()
        except RuntimeError:                        # the app's window is going at this moment
            self.glass = None
            return False
        return True

    def fit(self, wide) -> None:
        self.glass.setGeometry(QtCore.QRect(wide.mapTo(wide.window(), QtCore.QPoint(0, 0)), wide.size()))

    def ready(self) -> bool:
        try:
            return self.glass is not None and self.glass.isExposed()
        except RuntimeError:
            self.glass = None
            return False

    def close_soon(self) -> None:
        """A moment after the page under it has been painted, so that nothing else is seen between the two."""
        try:
            if self.glass is not None:
                self.glass.to = None
            self.going.start(120)
        except RuntimeError:                        # the whole app is on its way out
            self.glass = None

    def put_away(self) -> None:
        self.going.stop()
        try:
            if self.glass is not None:
                self.glass.to = None
                self.glass.hide()
            if self.held and self.context.makeCurrent(self.nowhere):
                for texture, _key, _size in self.held.values():
                    self.DeleteTextures(1, byref(c_uint(texture)))
        except RuntimeError:
            self.glass = None
        self.held = {}

    # ---- drawing ----

    def texture(self, name: str, key, picture) -> int:
        """[picture]() as a texture, sent to the chip only when [key] is a new one."""
        old = self.held.get(name)
        if old is not None and old[1] == key:
            return old[0]
        image = picture()
        if image.format() not in (QtGui.QImage.Format.Format_RGB32, QtGui.QImage.Format.Format_ARGB32_Premultiplied):
            image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        size, bits = (image.width(), image.height()), image.constBits()
        if hasattr(bits, "setsize"):                # PyQt6 gives an address
            bits.setsize(image.sizeInBytes())
            where = int(bits)
        else:                                       # PySide6, the bytes themselves
            where = cast(c_char_p(bytes(bits)), c_void_p)
        if old is not None and old[2] == size:
            texture = old[0]
            self.BindTexture(TEX, texture)
            self.TexSubImage2D(TEX, 0, 0, 0, *size, RGBA, BYTES, where)
        else:
            if old is not None:
                self.DeleteTextures(1, byref(c_uint(old[0])))
            made = c_uint()
            self.GenTextures(1, byref(made))
            texture = made.value
            self.BindTexture(TEX, texture)
            for what, how in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F)):
                self.TexParameteri(TEX, what, how)
            self.TexImage2D(TEX, 0, RGBA, *size, 0, RGBA, BYTES, where)
        self.held[name] = (texture, key, size)
        return texture

    def draw(self, layers, wide: float, high: float, target=None, keep: bool = False) -> QtGui.QImage | None:
        """[layers], the first at the back: (name, key, picture, where on the screen, which part of the picture, how
        light, how solid). [target] is the window; [keep] gives back what was drawn, for the tests."""
        window = target or self.glass
        if not self.context.makeCurrent(window):
            raise RuntimeError("the graphics went away")
        ratio = window.devicePixelRatio() if window is self.glass else 1.
        across, down = round(wide * ratio), round(high * ratio)
        self.Viewport(0, 0, across, down)
        self.UseProgram(self.program)
        self.Uniform1i(self.s, 0)
        self.BindBuffer(ARRAY, self.corners)
        self.EnableVertexAttribArray(0)
        self.VertexAttribPointer(0, 2, 0x1406, 0, 8, None)
        self.Enable(0x0BE2)
        self.BlendFunc(1, 0x0303)
        for n, (name, key, picture, at, of, light, solid) in enumerate(layers):
            self.BindTexture(TEX, self.texture(name, key, picture))
            self.ColorMask(1, 1, 1, 1 if n == 0 else 0)         # the window stays solid whatever is laid on it
            self.Uniform4f(self.at, 2 * at.x() / wide - 1, 1 - 2 * at.y() / high, 2 * at.width() / wide, -2 * at.height() / high)
            self.Uniform4f(self.of, of.x(), of.y(), of.width(), of.height())
            self.Uniform2f(self.k, light, solid)
            self.DrawArrays(5, 0, 4)
        self.ColorMask(1, 1, 1, 1)
        if self.GetError():
            raise RuntimeError("OpenGL error")
        out = None
        if keep:
            out = QtGui.QImage(across, down, QtGui.QImage.Format.Format_RGBA8888)
            bits = out.bits()
            bits.setsize(out.sizeInBytes())
            self.ReadPixels(0, 0, across, down, RGBA, BYTES, int(bits))
            out = out.mirrored(False, True)
        self.context.swapBuffers(window)
        return out
