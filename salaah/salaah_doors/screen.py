"""The salaah pages: the mosque with an arch for each prayer, and the hall with an arch for each part of a prayer.

Arches answers to the same calls as the app's MosqueScreen, so it goes where that one goes. It is an ordinary widget that
shows one still picture. The picture is drawn again only when something in it has changed: the sky, the lamps, the words, the
theme or the size. Between times only a soft glow moves.

Walk is the walk through an arch. Like the app's ZoomVeil it is a picture laid over the top: the screen underneath has already
changed before it starts, so it can be cut short, or never run at all, without leaving anyone on the wrong page.
"""
import copy, math, sys, time
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from .. import saver
from . import stage as S
from .stage import Stage, Look
from .painted import Painted, Glide, CLOCK, W as WIDE, H as HIGH
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
PRAYERS = ('fajr', 'dhuhr', 'asr', 'maghrib', 'isha')
GREEN = '#1e9e57'                       # the prayer whose time it is, as in the banner
MID = Qt.AlignmentFlag.AlignCenter

def height_of_sun(sun_up, through):
    """The app says whether the sun is up, and how far through the day or the night it is. This is roughly how high that puts it, in degrees, and whether the day is coming and not going."""
    t = max(0., min(1., through)); return (max(.4, 56*math.sin(math.pi*t)), t < .5) if sun_up else (-.4-34*math.sin(math.pi*t), t > .5)

def lettering(face, px):
    f = QtGui.QFont(face) if face else QtGui.QFont(); f.setWeight(QtGui.QFont.Weight.Bold); f.setPixelSize(max(6, int(px))); return f
def fits(face, lines, wide, high):
    """The biggest size at which every one of these words fits, so that a row of boards is all one size."""
    px = high
    for t in lines:
        if t: r = QtGui.QFontMetricsF(lettering(face, 100)).boundingRect(t); px = min(px, wide*100/max(1., r.width()), high*100/max(1., r.height()))
    return px
def board(w, h, words, face, sizes, theme, due=False, next_=False):
    """A board with one or two lines on it. The one whose time it is now is green."""
    im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32); im.fill(QColor(20, 40, 38, 0)); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); m = h*.035; r = h*.17; plain = theme not in ('colour', 'night'); light = theme == 'light'
    back = QColor(GREEN if due else '#1d4f4b' if not plain else '#ffffff' if light else '#000000'); rim = QColor('#e2b04f' if not plain else '#000000' if light else '#ffffff'); ink = QColor('#fffaf0' if due or not plain else '#000000' if light else '#ffffff')
    q.setPen(QPen(rim, h*(.055 if next_ else .035))); q.setBrush(back); q.drawRoundedRect(QRectF(m, m, w-2*m, h-2*m), r, r)
    if not plain: c = QColor('#f4dca0'); c.setAlpha(120); q.setPen(QPen(c, max(1., h*.008))); q.setBrush(Qt.BrushStyle.NoBrush); e = h*.075; q.drawRoundedRect(QRectF(e, e, w-2*e, h-2*e), r*.7, r*.7)
    number, name = words
    q.setPen(ink)
    if number: q.setFont(lettering(face, sizes[0])); q.drawText(QRectF(0, h*.07, w, h*.46), MID, number); q.setFont(lettering(face, sizes[1])); q.drawText(QRectF(0, h*.50, w, h*.40), MID, name)
    else: q.setFont(lettering(face, sizes[1])); q.drawText(QRectF(0, 0, w, h), MID, name)
    q.end(); return im
def engraved(text, face, theme):
    """The time across the dome: words with no board, and a dark edge so they can be read on gold and on green."""
    f = lettering(face, 200); p = QtGui.QPainterPath(); p.addText(0, 0, f, text); b = p.boundingRect().adjusted(-14, -14, 14, 14); im = QtGui.QImage(max(8, int(b.width())), max(8, int(b.height())), QtGui.QImage.Format.Format_ARGB32); c = QColor('#12302e'); c.setAlpha(0); im.fill(c); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.translate(-b.left(), -b.top()); q.setPen(QPen(QColor(18, 48, 46, 200) if theme in ('colour', 'night') else QColor(0, 0, 0, 230), 18, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(p); q.fillPath(p, QColor('#fffaf0')); q.end(); return im

class Arches(QtWidgets.QWidget):
    """The mosque, or the hall of one prayer. A tap on an arch sends its name: 'fajr' and so on, or '1', '2', '3' from the left."""
    chosen = Signal(str)
    own_names = False                   # the app writes the words, in the language the mat is set to
    own_sky = True
    paintings = True                    # False: the 3D pages, as they were before 3.50

    def __init__(self, kinds=None, theme='colour', clock_font='', parent=None):
        """kinds: None for the mosque; for a hall, the kind of each part of the prayer from left to right, as the school's file has them: 'sunnah', 'farz', 'nafl' or 'witr'.
        theme: 'colour', 'light' or 'dark', or something to call that says which."""
        super().__init__(parent); self.kinds = None if kinds is None else tuple(kinds); self._theme = theme; self.clock_font = clock_font; self.look = Look(); self.look.hall = self.kinds or ('sunnah', 'farz', 'sunnah', 'farz', 'sunnah'); self.look.idle = True
        self.names = PRAYERS if kinds is None else tuple(str(i+1) for i in range(len(self.kinds))); self.labels = {}; self.label_face = ''; self.lit = None; self.done = frozenset(); self.time_text = ''; self.still = None; self.key = None; self.made = 0; self.door = 2; self.down = None
        self.flutter = QtCore.QTimer(self); self.flutter.setInterval(160); self.flutter.timeout.connect(self._breathe); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_sky(True, .5)

    # ---- the same calls as MosqueScreen ----
    @property
    def ready(self): return Stage.get() is not None and (self.kinds is None or 0 < len(self.kinds) <= 8)
    @property
    def arches(self): return list(self.names)
    def set_dome(self, text):
        """The time on the dome; in a hall, the name of the prayer over the arches."""
        if text != self.time_text: self.time_text = text; self.update()
    set_time = set_dome
    def set_labels(self, labels, face=''):
        """{'dhuhr': ('', 'Dhuhr')} on the mosque, {'1': ('4', 'Sunnah')} in a hall. face: the font for these words."""
        if (labels, face) != (self.labels, self.label_face): self.labels, self.label_face = dict(labels), face; self.update()
    def set_lit(self, prayer):
        """The prayer whose time it is. None: no prayer is due, and the tops of the minarets glow."""
        if prayer != self.lit: self.lit = prayer; self.update()
    def set_sky(self, sun_up, through): self.look.up, m = height_of_sun(sun_up, through); self.look.morning = 1. if m else 0.; self.look.body = ('sun' if sun_up else 'moon', max(0., min(1., through))); self.update()
    def follow_theme(self): self.update()
    def arch_centre(self, name): r = self.box(name); return r.center().toPoint() if r else None
    def arch_at(self, point):
        p = QPointF(point); return next((n for n in self.names if (r := self.box(n)) and r.contains(p)), None)
    # ---- new ----
    def set_done(self, done):
        """The parts of this prayer already prayed today, counted from 0. Their lamps are lit, and the next one glows."""
        d = frozenset(int(i) for i in done)
        if d != self.done: self.done = d; self.update()
    def walk(self, name, over):
        """What Walk needs to walk through this arch: ask for it before the screen changes. over: the widget the walk is laid on."""
        if name not in self.names or not self.ready or self.width() < 16 or not self.isVisible(): return None
        self.dress(); i = self.names.index(name); return dict(look=copy.copy(self.look), i=i, hall=self.kinds is not None, kinds=self.kinds, painted=self.painted is not None, sign=self.sign(), still=self.grab(), area=QtCore.QRect(self.mapTo(over, QtCore.QPoint(0, 0)), self.size()), wide=self.devicePixelRatioF())
    def came_through(self, i): self.door = i if 0 <= i < S.FIVE else 2

    # ---- the picture ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in ('colour', 'night', 'light', 'dark') else 'colour'
    @property
    def painted(self):
        """Harry's paintings, where they are there and the theme has colours; None: the 3D ones."""
        return Painted.get() if self.paintings and self.theme in ('colour', 'night') else None
    @property
    def eye(self): return S.COURT if self.kinds is None else S.hall_eye(self.look.hx, len(self.kinds))
    @property
    def coming(self):
        """The next part to pray: the first whose lamp is not lit. None once they all are."""
        return None if self.kinds is None else next((i for i in range(len(self.kinds)) if i not in self.done), None)
    def dress(self):
        """Put the words and the lamps into the look."""
        l = self.look; theme = l.theme = self.theme; f = self.label_face; said = [self.labels.get(n, ('', '')) for n in self.names]; l.hx = 0. if self.kinds is None else S.front_x(self.door)
        if self.kinds is None:
            l.lit = PRAYERS.index(self.lit) if self.lit in PRAYERS else None; z = (0, fits(f, [b for _, b in said], 470, 148)); l.names = {i: (('name', t, f, z, theme, i == l.lit), lambda t=t, i=i, z=z: board(560, 214, t, f, z, theme, due=i == l.lit)) for i, t in enumerate(said) if t[1]}; l.signs = {}
        else:
            z = (fits(f, [a for a, _ in said], 300, 140), fits(f, [b for _, b in said], 510, 100)); l.done = self.done; l.next = self.coming; l.signs = {i: (('sign', t, f, z, theme, i == l.next), lambda t=t, i=i, z=z: board(600, int(600/S.BOARD), t, f, z, theme, next_=i == l.next)) for i, t in enumerate(said) if t[1]}
    def what(self): l = self.look; return (self.painted is not None, self.width(), self.height(), self.devicePixelRatioF(), l.theme, l.lit, round(l.up*2), l.morning, l.body[0], round(l.body[1], 2), tuple(sorted(l.done)), l.hx, tuple(k for k, _ in l.names.values()), tuple(k for k, _ in l.signs.values()))
    def prepare(self):
        """Draw the still picture if anything in it has changed. True if there is one to show."""
        if not self.ready or self.width() < 16 or self.height() < 16: return self.still is not None
        self.dress(); k = self.what()
        if k != self.key:
            r = self.devicePixelRatioF(); im = self.painting(round(self.width()*r), round(self.height()*r)) or Stage.get().picture(self.eye, self.look, self.width()*r, self.height()*r, 4)
            if im is None: return self.still is not None
            im.setDevicePixelRatio(r); self.still = QtGui.QPixmap.fromImage(im); self.key = k; self.made += 1
        return True
    def painting(self, w, h):
        p = self.painted
        if p is None: return None
        try: return p.picture(self, w, h)
        except Exception as why: print(f'salaah doors: {why!r}; the 3D pages are used', file=sys.stderr); Painted.one, Painted.failed = None, True; return None
    def box(self, name):
        """Where an arch is on the widget, with its board."""
        if name not in self.names or self.width() < 16: return None
        i = self.names.index(name); w, h = self.width(), self.height(); p = self.painted
        if p is not None: r = p.box(self, i); return QRectF(r.left()*w/WIDE, r.top()*h/HIGH, r.width()*w/WIDE, r.height()*h/HIGH)
        e = self.eye
        if self.kinds is None: x = S.front_x(i); l = [(x-2.9, 0., 0.), (x+2.9, 5.9, 0.)]
        else:
            b = S.bays(self.kinds)[i]; a, s, gold = b; hx = S.front_x(self.door); x, z = S.bay_at(b, hx); c, n = math.cos(a)*1.95*s, math.sin(a)*1.95*s; l = [(x-c, 0., z-n), (x+c, (7.4 if gold else 5.9)*s, z+n), (x-c, (7.4 if gold else 5.9)*s, z-n), (x+c, 0., z+n)]
        p = [Stage.spot(e, *q, w, h) for q in l]
        if None in p: return None
        xs, ys = [q[0] for q in p], [q[1] for q in p]; return QRectF(min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys))
    def title(self, q, w, h, k=1.):
        """The prayer's name at the top of its hall."""
        if not self.time_text or self.kinds is None: return
        px = h*.052; f = lettering(self.label_face or self.clock_font, px); wide = QtGui.QFontMetricsF(f).horizontalAdvance(self.time_text)+px*2.2; r = QRectF((w-wide)/2, h*.022, wide, px*1.75); t = self.theme; q.save(); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setOpacity(k); q.setPen(QPen(QColor('#e2b04f' if t in ('colour', 'night') else '#000000' if t == 'light' else '#ffffff'), px*.075)); q.setBrush(QColor('#1d4f4b' if t in ('colour', 'night') else '#ffffff' if t == 'light' else '#000000')); q.drawRoundedRect(r, px*.45, px*.45); q.setPen(QColor('#fffaf0' if t != 'light' else '#000000')); q.setFont(f); q.drawText(r, MID, self.time_text); q.restore()
    def sign(self):
        """The time on a small board like the ones in the arches, for the painted mosque, whose dome is left as it was painted. None: there is none."""
        if not self.time_text or self.kinds is not None or self.painted is None: return None
        key = (self.time_text, self.clock_font, self.theme, 'sign')
        if getattr(self, '_sign', (None,))[0] != key: self._sign = (key, board(480, 183, ('', self.time_text), self.clock_font, (0, 132), self.theme))
        return self._sign[1]
    def clock(self, q, w, h):
        """The time: on its sign, or on the dome of the 3D mosque. It is laid on the still picture, so that a new minute does not mean a new picture."""
        if not self.time_text or self.kinds is not None: return
        sign = self.sign()
        if sign is not None: x, y, a, b = CLOCK; r = QRectF(x*w/WIDE, y*h/HIGH, a*w/WIDE, b*h/HIGH); q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.drawImage(r, sign.scaled(max(1, round(r.width())), max(1, round(r.height())), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)); return
        key = (self.time_text, self.clock_font, self.theme)
        if getattr(self, '_clock', (None,))[0] != key: self._clock = (key, engraved(*key))
        im = self._clock[1]; x, y, z, a, b = S.TIME; p, r = Stage.spot(self.eye, x-a, y+b, z, w, h), Stage.spot(self.eye, x+a, y-b, z, w, h)
        if p and r: k = min((r[0]-p[0])/im.width(), (r[1]-p[1])/im.height()); u, v = im.width()*k, im.height()*k; q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.drawImage(QRectF((p[0]+r[0]-u)/2, (p[1]+r[1]-v)/2, u, v), im)
    def glow_box(self):
        """The one part of the picture that moves while it is still: the arch that is due, or next."""
        n = self.lit if self.kinds is None else None if self.coming is None else self.names[self.coming]; r = self.box(n) if n else None; return r and r.adjusted(-r.width()*.10, -r.height()*.06, r.width()*.10, r.height()*.04)
    def _breathe(self):
        r = self.glow_box()
        if r and self.still is not None: self.update(r.toAlignedRect())
    def live(self): self.flutter.stop() if saver.still else self.flutter.start()
    def showEvent(self, e): super().showEvent(e); self.live()
    def hideEvent(self, e): super().hideEvent(e); self.flutter.stop()
    def paintEvent(self, e):
        q = QtGui.QPainter(self); w, h = self.width(), self.height()
        if not self.prepare(): q.fillRect(self.rect(), QColor({'colour': '#fdf8ec', 'light': '#ffffff'}.get(self.theme, '#000000'))); q.end(); return
        q.setClipRect(e.rect()); q.drawPixmap(0, 0, self.still); self.clock(q, w, h); self.title(q, w, h); r = self.glow_box()
        if r and r.intersects(QRectF(e.rect())):
            k = .5+.5*math.sin(0. if saver.still else time.monotonic()*1.7); c = QColor('#ffd36b' if self.theme in ('colour', 'night') else GREEN if self.kinds is None else '#000000' if self.theme == 'light' else '#ffffff'); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setBrush(Qt.BrushStyle.NoBrush); b = r.adjusted(r.width()*.07, r.height()*.04, -r.width()*.07, -r.height()*.03)
            for i in range(5): c.setAlpha(int((16+44*k)*(1-i/5))); q.setPen(QPen(c, 3+i*5)); q.drawRoundedRect(b, 22, 22)
        q.end()
    def mousePressEvent(self, e):
        n = self.arch_at(e.position())
        if n: self.chosen.emit(n)

class Glass(QtGui.QWindow):
    """A window of its own over the page, for the graphics to draw on directly. Touches go through it to the app."""
    def __init__(self, over, stage):
        super().__init__(over); self.setSurfaceType(QtGui.QSurface.SurfaceType.OpenGLSurface); self.setFormat(stage.context.format()); self.setFlags(self.flags() | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.FramelessWindowHint)
    pressed = Signal()
    def mousePressEvent(self, e): self.pressed.emit()        # only if the desktop does not let touches through
    def size_now(self): r = self.devicePixelRatio(); return int(self.width()*r), int(self.height()*r)

class Pace:
    """How big to draw a walk. level: which of Walk.SIZES. top: one above this was too slow, so it is not tried again. steady: True once it has settled for thirty a second at full size."""
    def __init__(self, level, steady=False): self.level = level; self.top = len(Walk.SIZES)-1; self.steady = steady

class Walk(QtWidgets.QWidget):
    """The walk through an arch, laid over the screens. It stands where the app's ZoomVeil stands, and has the same start, stop, running and finished.

    It draws straight on to a window of its own (Glass). This widget lies underneath it with the old page on it, so that the new page is not
    seen too soon. If the window cannot be had, the widget shows the walk itself, picture by picture, which is slower and softer.
    """
    finished = Signal()
    IN, ON, FADE, MEET = 2.3, 2.0, .45, .2     # seconds: into the mosque, on to the mat, thinning away to the first page of the prayer, and into the still picture of the hall
    SIZES = (.4, .5, .6, .75, 1.)       # how big a picture to draw while moving, as a part of full size
    FINE = 2                            # the smallest that still looks sharp enough to be worth sixty a second
    direct = True                       # False: never use a window of its own
    WAIT = .6                           # seconds to wait for that window
    missed = 0                          # how many times running it did not come

    def __init__(self, parent):
        super().__init__(parent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.plan = None; self.image = None; self.to = None; self.t = 0.; self.solid = 1.; self.frames = []; self.glass = None; self.straight = self.way = False; self.held = {}; self.leaving = None; self.hall = False; self.glide = None; self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.tick); self.hide()
    @property
    def pace(self): return Walk.on if self.hall else Walk.into
    @property
    def running(self): return self.plan is not None
    def start(self, plan, to=None):
        """plan: from Arches.walk, taken before the screen changed. to: the Arches it leads to, if it leads to one."""
        self.stop(quiet=True)
        if not plan or Stage.get() is None: return self.finished.emit()
        l = self.look = plan['look']; self.to = to if to is not None and getattr(to, 'kinds', None) else None; self.hall = plan['hall']; i = plan['i']; self.shape = plan['wide']
        if self.hall: self.kinds = l.hall; self.bay = S.bays(self.kinds)[i]; self.secs = self.ON
        else:
            self.secs = self.IN; l.door = i; self.kinds = l.hall
            if self.to: self.to.came_through(i); self.to.dress(); q = self.to.look; self.inside = copy.copy(q); self.inside.up, self.inside.morning, self.inside.body, self.inside.theme = l.up, l.morning, l.body, l.theme
            else: self.inside = copy.copy(l); self.inside.hx = S.front_x(i)
        self.glide = Glide(plan, self.to) if plan.get('painted') and Painted.get() is not None and (self.to is None or self.to.painted is not None) else None
        self.plan = plan; self.image = None; self.i = i; self.t = 0.; self.solid = 1.; self.frames = []; self.began = None; self.before = None; self.leaving = None; self.asked = time.monotonic(); self.tries = 0; self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True); self.setGeometry(plan['area']); self.show(); self.raise_(); self.straight = self.open_glass(); self.timer.start(1 if self.straight else 5); self.update()
    def open_glass(self):
        """The window to draw on, laid exactly over the page. False if there cannot be one."""
        top = self.window(); over = top.windowHandle()
        if not Walk.direct or over is None or not over.isVisible(): return False
        try:
            if self.glass is None or self.glass.parent() is not over: self.glass = Glass(over, Stage.get()); self.glass.pressed.connect(lambda: self.running and self.stop())
            self.glass.setGeometry(QtCore.QRect(self.mapTo(top, QtCore.QPoint(0, 0)), self.size())); self.glass.show(); self.update(); return True
        except (RuntimeError, AttributeError) as why: print(f'salaah doors: {why!r}; the walk goes the slower way', file=sys.stderr); self.glass = None; return False
    def shut_glass(self):
        st = Stage.get() if self.held else None
        if st: [st.drop(t) for t, *_ in self.held.values()]
        self.held = {}; self.straight = False
        try: self.glass is not None and self.glass.hide()
        except RuntimeError: self.glass = None
    def stop(self, quiet=False):
        was = self.running; self.timer.stop(); self.plan = self.image = None
        if was and self.to is not None: self.to.update()
        self.to = None; self.hide(); direct = self.way = self.straight
        if direct and was and self.parentWidget() is not None: self.parentWidget().repaint(self.geometry())       # the page is there before the window over it goes
        self.shut_glass()
        if self.glide is not None: self.glide.drop(); self.glide = None
        if was and len(self.frames) > 6: self.settle(direct)
        if not quiet: self.finished.emit()
    def settle(self, direct=False):
        """How big to draw the next walk. frames: seconds of work for each picture, or, on the window, seconds from one to the next.

        The screen shows sixty pictures a second, or thirty if each takes only a little too long, and nothing in between. So on the window: the biggest size that keeps to
        sixty; if even FINE of full size cannot, thirty it is, and then at full size, for a smaller picture would be softer and no smoother. Smaller than that only if thirty is too much."""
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
    def where(self, t):
        """The eye and the look at this point of the walk, from 0 to 1."""
        if self.glide is not None: return self.glide.at(t), self.look
        if self.hall: return S.walk_on(self.bay, self.look.hx, t, len(self.kinds)), self.look
        n = len(self.to.kinds) if self.to else len(self.kinds); e = S.walk_in(self.i, t, n)
        if e.z >= -.3: return e, self.look
        end = S.hall_eye(0., n).z; self.inside.veil = max(0., 1-(-.3-e.z)/max(1.2, min(4.5, (-.3-end)*.8)))**1.3; return e, self.inside
    def title_in(self): return min(1., max(0., (self.t-.82)/.16)) if self.to is not None else 0.
    def tick(self):
        if not self.running: return
        try: self.step()
        except Exception as why:                                                      # an error in a timer would close the whole app. The right page is already underneath, so just end the walk
            print(f'salaah doors: {why!r}; the walk was cut short', file=sys.stderr)
            if self.straight: Walk.direct = False
            self.stop()
    def step(self):
        now = time.monotonic()
        if self.straight: return self.on_glass(now)
        if self.began is None: self.began = now
        t = (now-self.began)/self.secs
        if t >= 1 and (not self.hall or t >= 1+self.FADE/self.secs):
            if self.to is not None: self.to.prepare()                                 # the still picture is ready before the moving one goes
            return self.stop()
        if t > 1:
            if self.solid == 1.: self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
            self.solid = max(0., 1-(t-1)*self.secs/self.FADE); return self.update()
        z = time.perf_counter(); k = self.SIZES[self.pace.level]*self.shape; eye, look = self.where(t); im = Stage.get() and Stage.get().picture(eye, look, self.width()*k, self.height()*k)
        if im is None: return self.stop()                                             # the graphics have gone: the right page is already underneath
        self.image = im; self.t = t; self.repaint(); self.frames.append(time.perf_counter()-z)
    def on_glass(self, now):
        """One picture, straight on to the window."""
        st = Stage.get()
        if st is None: return self.stop()
        try: seen = self.glass.isExposed()
        except RuntimeError: self.glass = None; seen = False
        if not seen:
            # Under Wayland a new window joins the page only when the page itself is next drawn, and one that waits too long for the screen is told it is not seen. So ask for that, and wait.
            self.update()
            if now-self.asked > self.WAIT:
                if self.began is None: self.shut_glass(); Walk.missed += 1; Walk.direct = Walk.missed < 3; self.timer.start(5); return      # no window came: the slower way for this walk; after three times, for good
                return self.stop()
            return
        self.asked = now; w, h = self.glass.size_now()
        if self.began is None:                                                        # stand still until the window is really on the screen, and only then set off
            if self.to is not None and 'title' not in self.held: self.held['title'] = (st.hold(self.sheet(w, h)), .16)
            if 'old' not in self.held and self.plan['still'] is not None: self.held['old'] = (st.hold(self.plan['still'].toImage()), 1.)
            if not st.show(self.glass, *self.where(0.), w, h, self.SIZES[self.pace.level], [(*self.held['old'], 1.)] if 'old' in self.held else []): return self.stop()
            self.tries += 1
            if self.glass.isExposed() and (self.tries > 1 or time.monotonic()-now < .08): self.began = time.monotonic(); Walk.missed = 0
            return
        t = (now-self.began)/self.secs; over = []
        if t < 1:
            self.t = t; eye, look = self.where(t)
            if 'old' in self.held and t < .12: over = [(*self.held['old'], 1-S.ease(t/.12))]       # the page you leave, with the time on its dome, melts away as you set off
            if 'title' in self.held and self.title_in() > 0: over = [(*self.held['title'], self.title_in())]
        else:
            self.t = 1.; eye = None; look = None
            if self.leaving is None:                                                  # stood still: draw the last one, take a picture of the page underneath, and melt into it
                eye, look = self.where(1.)
                if self.to is not None: self.to.prepare()
                self.hide(); self.held['page'] = (st.hold(self.parentWidget().grab(self.geometry()).toImage()), 1.); self.leaving = now = time.monotonic()
            k = (now-self.leaving)/(self.FADE if self.hall else self.MEET)
            if k >= 1.15: return self.stop()                                          # a moment longer, for the page to be painted
            over = ([(*self.held['title'], 1.)] if 'title' in self.held else [])+[(*self.held['page'], S.ease(k))]
        if not st.show(self.glass, eye, look, w, h, self.SIZES[self.pace.level], over): return self.stop()
        z = time.perf_counter()
        if t < 1:
            if self.before is not None: self.frames.append(z-self.before)
            self.before = z
    def sheet(self, w, h):
        """The name of the prayer, as it hangs at the top of the hall, on a clear strip."""
        im = QtGui.QImage(w, max(8, int(h*.16)), QtGui.QImage.Format.Format_ARGB32); c = QColor('#1d4f4b'); c.setAlpha(0); im.fill(c); q = QtGui.QPainter(im); self.to.title(q, w, h); q.end(); return im
    def paintEvent(self, _):
        if not self.running: return
        q = QtGui.QPainter(self); q.setOpacity(self.solid)
        if self.image is not None: q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.drawImage(self.rect(), self.image)
        elif self.plan['still'] is not None: q.drawPixmap(0, 0, self.plan['still'])
        if self.t > .82 and self.image is not None and self.to is not None: self.to.title(q, self.width(), self.height(), self.title_in())
        q.end()

# Where each walk begins, as measured on the mat: into the mosque at full size and thirty a second; on to the prayer mat, a lighter picture, at sixty. They are kept from one walk to the next.
Walk.into, Walk.on = Pace(4, True), Pace(3)
