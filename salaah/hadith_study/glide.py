"""Moving pictures laid over the app: a jug coming down from the cabinet, a sheet of paper growing until you can read it.

The page underneath has already changed before anything moves, so a glide can be cut short, or never run at all, without leaving anyone
on the wrong page. It draws straight on to a window of its own (Glass). This widget lies under that window with the old page on it, so that
the new page is not seen too soon. If the window cannot be had, the widget shows the pictures itself, which is slower and softer.
"""
import sys, time
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from . import stage as S
from .stage import Stage

class Glass(QtGui.QWindow):
    """A window of its own over the page, for the graphics to draw on directly. Touches go through it to the app."""
    pressed = Signal()
    def __init__(self, over, stage):
        super().__init__(over); self.setSurfaceType(QtGui.QSurface.SurfaceType.OpenGLSurface); self.setFormat(stage.context.format()); self.setFlags(self.flags() | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.FramelessWindowHint)
    def mousePressEvent(self, e): self.pressed.emit()        # only if the desktop does not let touches through
    def size_now(self): r = self.devicePixelRatio(); return int(self.width()*r), int(self.height()*r)

class Pace:
    """How big to draw one kind of glide. level: which of Glide.SIZES. top: one above this was too slow, so it is not tried again. steady: True once it has settled for thirty a second at full size."""
    def __init__(self, level, steady=False): self.level = level; self.top = len(Glide.SIZES)-1; self.steady = steady

class Glide(QtWidgets.QWidget):
    finished = Signal()
    SIZES = (.4, .5, .6, .75, 1.)       # how big a picture to draw while moving, as a part of full size
    FINE = 2                            # the smallest that still looks sharp enough to be worth sixty a second
    direct = True                       # False: never use a window of its own
    WAIT = .6                           # seconds to wait for that window
    missed = 0                          # how many times running it did not come
    paces = {}                          # by kind; kept from one glide to the next

    def __init__(self, parent):
        super().__init__(parent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.plan = None; self.image = None; self.t = 0.; self.solid = 1.; self.frames = []; self.glass = None; self.straight = self.way = False; self.held = {}; self.leaving = None; self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.tick); self.hide()
    @property
    def running(self): return self.plan is not None
    @property
    def pace(self): return Glide.paces.setdefault(self.plan['kind'] if self.plan else self.kind, Pace(4, True))      # full size at thirty a second, as measured on the mat
    kind = ''
    def start(self, plan):
        """plan: kind; secs; where(t) -> (eye, look); area, in the parent; still: the page you leave; ready(): called before the new page is looked at; melt: seconds to blend into it."""
        self.stop(quiet=True)
        if not plan or Stage.get() is None: return self.finished.emit()
        self.plan = plan; self.kind = plan['kind']; self.image = None; self.t = 0.; self.solid = 1.; self.frames = []; self.began = None; self.before = None; self.leaving = None; self.asked = time.monotonic(); self.tries = 0; self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True); self.setGeometry(plan['area']); self.show(); self.raise_(); self.straight = self.open_glass(); self.timer.start(1 if self.straight else 5); self.update()
    def open_glass(self):
        """The window to draw on, laid exactly over the page. False if there cannot be one."""
        top = self.window(); over = top.windowHandle()
        if not Glide.direct or over is None or not over.isVisible(): return False
        try:
            if self.glass is None or self.glass.parent() is not over: self.glass = Glass(over, Stage.get()); self.glass.pressed.connect(lambda: self.running and self.stop())
            self.glass.setGeometry(QtCore.QRect(self.mapTo(top, QtCore.QPoint(0, 0)), self.size())); self.glass.show(); self.update(); return True
        except (RuntimeError, AttributeError) as why: print(f'hadith study: {why!r}; moving the slower way', file=sys.stderr); self.glass = None; return False
    def shut_glass(self):
        st = Stage.get() if self.held else None
        if st: [st.drop(t) for t, *_ in self.held.values()]
        self.held = {}; self.straight = False
        try: self.glass is not None and self.glass.hide()
        except RuntimeError: self.glass = None
    def stop(self, quiet=False):
        was = self.running; self.timer.stop(); over = self.plan and self.plan.get('drop'); self.plan = self.image = None; self.hide(); direct = self.way = self.straight
        if direct and was and self.parentWidget() is not None: self.parentWidget().repaint(self.geometry())       # the page is there before the window over it goes
        self.shut_glass()
        if over: over()
        if was and len(self.frames) > 6: self.settle(direct)
        if not quiet: self.finished.emit()
    def settle(self, direct=False):
        """How big to draw the next one. frames: seconds of work for each picture, or, on the window, seconds from one to the next.
        On the window: the biggest size that keeps to sixty a second; if even FINE of full size cannot, thirty, and then at full size. Smaller than that only if thirty is too much."""
        l = sorted(self.frames[2:]); W = self.pace
        if not direct:
            m = l[len(l)//2]
            if m > .040 and W.level > 0: W.top = W.level = W.level-1
            elif m < .018 and W.level < W.top: W.level += 1
            return
        m = l[int(len(l)*.8)]
        if m < .0205:
            if not W.steady and W.level < W.top: W.level += 1
        elif W.steady or m > .038:
            if m > .038 and W.level > 0: W.level -= 1; W.top = W.level; W.steady = True
        elif W.level > self.FINE: W.level -= 1; W.top = W.level
        else: W.steady = True; W.level = len(self.SIZES)-1
    def tick(self):
        if not self.running: return
        try: self.on_glass(time.monotonic()) if self.straight else self.on_page(time.monotonic())
        except Exception as why:                                                      # an error in a timer would close the whole app. The right page is already underneath, so just end the glide
            print(f'hadith study: {why!r}; the glide was cut short', file=sys.stderr)
            if self.straight: Glide.direct = False
            self.stop()
    def on_page(self, now):
        """The slower way: one picture, painted by this widget."""
        if self.began is None: self.began = now
        t = (now-self.began)/self.plan['secs']; melt = self.plan['melt']
        if t >= 1:
            k = (t-1)*self.plan['secs']/melt
            if k >= 1: return self.stop()
            if self.solid == 1.: self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False); self.plan['ready']()
            self.solid = 1-k; return self.update()
        z = time.perf_counter(); k = self.SIZES[self.pace.level]*self.devicePixelRatioF(); eye, look = self.plan['where'](t); im = Stage.get() and Stage.get().picture(eye, look, self.width()*k, self.height()*k)
        if im is None: return self.stop()                                             # the graphics have gone: the right page is already underneath
        self.image = im; self.t = t; self.repaint(); self.frames.append(time.perf_counter()-z)
    def on_glass(self, now):
        """One picture, straight on to the window."""
        st = Stage.get(); P = self.plan
        if st is None: return self.stop()
        try: seen = self.glass.isExposed()
        except RuntimeError: self.glass = None; seen = False
        if not seen:
            # Under Wayland a new window joins the page only when the page itself is next drawn, and one that waits too long for the screen is told it is not seen. So ask for that, and wait.
            self.update()
            if now-self.asked > self.WAIT:
                if self.began is None: self.shut_glass(); Glide.missed += 1; Glide.direct = Glide.missed < 3; self.timer.start(5); return      # no window came: the slower way this time; after three times, for good
                return self.stop()
            return
        self.asked = now; w, h = self.glass.size_now(); size = self.SIZES[self.pace.level]
        if self.began is None:                                                        # stand still until the window is really on the screen, and only then set off
            if 'old' not in self.held: self.held['old'] = (st.hold(P['still'].toImage()), 1.)
            if not st.show(self.glass, *P['where'](0.), w, h, size, [(*self.held['old'], 1.)]): return self.stop()
            self.tries += 1
            if self.glass.isExposed() and (self.tries > 1 or time.monotonic()-now < .08): self.began = time.monotonic(); Glide.missed = 0
            return
        t = (now-self.began)/P['secs']
        if t < 1:
            self.t = t; eye, look = P['where'](t); over = [(*self.held['old'], 1-S.ease(t/.14))] if t < .14 else []      # the page you leave, with its words, melts away as you set off
        else:
            self.t = 1.; eye = look = None
            if self.leaving is None:                                                  # stood still: draw the last one, take a picture of the page underneath, and melt into it
                eye, look = P['where'](1.); P['ready'](); self.hide(); self.held['page'] = (st.hold(self.parentWidget().grab(self.geometry()).toImage()), 1.); self.leaving = now = time.monotonic()
            k = (now-self.leaving)/P['melt']
            if k >= 1.15: return self.stop()                                          # a moment longer, for the page to be painted
            over = [(*self.held['page'], S.ease(k))]
        if not st.show(self.glass, eye, look, w, h, size, over): return self.stop()
        z = time.perf_counter()
        if t < 1:
            if self.before is not None: self.frames.append(z-self.before)
            self.before = z
    def paintEvent(self, _):
        if not self.running: return
        q = QtGui.QPainter(self); q.setOpacity(self.solid)
        if self.image is not None: q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.drawImage(self.rect(), self.image)
        else: q.drawPixmap(0, 0, self.plan['still'])
        q.end()
