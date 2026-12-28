"""Mosques near you: a picture map with your house in the middle, and beside it the card of the one you touched, with a code that shows a phone the way.

An ordinary widget, drawn again only when something in it has changed. Laid out on a sheet 1920 wide and scaled to whatever size it is given.
With a 7" beside it (side=True) every button that is on the 7" is left off here: the picture is wider, and the card has the address and a larger code, which are only here.
It never makes a sound, never uses the internet, and never says anything about a mosque that is not in the directory, except what you typed in yourself.
"""
import datetime, json, math, os, time, re
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .places import bearing, ring_for, rough, spread
from .qr import code
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter; LEFT = AL.AlignLeft
RTL = ('ar', 'ur')
WIDE, HIGH = 1920., 1040.               # the least the page is laid out for
FIVE = 5
EARLY, LATE, STEP = 11*60+30, 16*60, 5  # the times a Jumu'ah can be set to, in minutes after midnight, and how far one touch goes
FIRST = 13*60+15
C = dict(colour=dict(bg='#fdf8ec', ink='#20463f', soft='#8a5f1e', faint='#6f6249', line='#266864', gold='#d99a2b', paper='#fffdf6', box='#f3e6c6', button='#266864', on='#fdf8ec', go='#1e9e57', goon='#ffffff', dot='#266864', doton='#fdf8ec', pick='#d99a2b', pickon='#20463f', glow='#ffc64a', ring='#266864', pale='#e4f1e4', red='#b4453a'),
         light=dict(bg='#ffffff', ink='#000000', soft='#333333', faint='#444444', line='#000000', gold='#000000', paper='#ffffff', box='#eeeeee', button='#ffffff', on='#000000', go='#000000', goon='#ffffff', dot='#ffffff', doton='#000000', pick='#000000', pickon='#ffffff', glow='#000000', ring='#000000', pale='#eeeeee', red='#000000'),
         dark=dict(bg='#000000', ink='#ffffff', soft='#dddddd', faint='#c4c4c4', line='#ffffff', gold='#ffffff', paper='#0c0c0c', box='#262626', button='#000000', on='#ffffff', go='#ffffff', goon='#000000', dot='#000000', doton='#ffffff', pick='#ffffff', pickon='#000000', glow='#ffffff', ring='#ffffff', pale='#262626', red='#ffffff'))
C['night'] = dict(C['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', faint='#8a7a5c', line='#8a6a3a', paper='#15110c', box='#1b1611', pick='#266864', pickon='#fdf8ec', pale='#262019', red='#e0705a')

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: return {**en, **({} if lang == 'en' else read(lang))}
    except (OSError, ValueError): return en

_WIDE = re.compile('[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]')
class Pen:
    """Words, as big as they fit."""
    def __init__(self, q, face, rtl): self.q, self.face, self.rtl = q, face, rtl
    def font(self, px, bold=True): f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(max(5, int(px))); f.setWeight(QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Medium); return f
    def wide(self, text, px, bold=True): return QtGui.QFontMetricsF(self.font(px, bold)).horizontalAdvance(text)
    def _to(self, align, rtl, wrap):
        """The side is the side you see. Qt means the beginning and the end of the line by left and right, so in a line that runs from the right they change places."""
        if rtl and align & AL.AlignLeft: align = (align & ~AL.AlignLeft) | AL.AlignRight
        elif rtl and align & AL.AlignRight: align = (align & ~AL.AlignRight) | AL.AlignLeft
        o = QtGui.QTextOption(align); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap if wrap else QtGui.QTextOption.WrapMode.NoWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); return o
    def line(self, box, text, px, colour, align=MID, bold=True, rtl=None):
        """One line, made smaller if it is too wide."""
        w = self.wide(text, px, bold); px = px*.975*box.width()/w if w > box.width() else px; self.q.setFont(self.font(px, bold)); self.q.setPen(QColor(colour)); self.q.drawText(box, text, self._to(align | AL.AlignVCenter, self.rtl if rtl is None else rtl, False))
    def fit(self, w, h, text, px, bold=True, least=14):
        """The size at which it goes in, and how high it then is."""
        px = int(px); W = Qt.TextFlag.TextWordWrap.value; longest = max(_WIDE.sub(' ', text).split() or [''], key=len)      # Chinese breaks between any two characters
        while True:
            m = QtGui.QFontMetricsF(self.font(px, bold)); r = m.boundingRect(QRectF(0, 0, w, 99999), W, text)
            if r.height() <= h and m.horizontalAdvance(longest) <= w or px <= least: return px, r.height()
            px -= 1
    def text(self, box, text, px, colour, align=MID, bold=True, rtl=None):
        px, h = self.fit(box.width(), box.height(), text, px, bold); self.q.setFont(self.font(px, bold)); self.q.setPen(QColor(colour)); self.q.drawText(box, text, self._to(align, self.rtl if rtl is None else rtl, True)); return h

def star(q, c, r, fill, edge, full=True):
    p = QtGui.QPolygonF([QPointF(c.x()+math.sin(i*math.pi/5)*r*(1 if i % 2 == 0 else .44), c.y()-math.cos(i*math.pi/5)*r*(1 if i % 2 == 0 else .44)) for i in range(10)]); n = QPen(QColor(edge), max(2., r*.13)); n.setJoinStyle(Qt.PenJoinStyle.RoundJoin); q.setPen(n); q.setBrush(QColor(fill) if full else Qt.BrushStyle.NoBrush); q.drawPolygon(p)
def badge(q, p, c, r, text, back, ink):
    q.setPen(QPen(QColor(ink), max(2., r*.13))); q.setBrush(QColor(back)); q.drawEllipse(c, r, r); p.line(QRectF(c.x()-r, c.y()-r, r*2, r*2), text, r*1.15, ink, rtl=False)
def clock(m): return f'{m//60}:{m % 60:02d}'

class LocalMosques(QtWidgets.QWidget):
    looked = Signal(object)             # the mosque whose card is open, by its key, or None: for the 7"
    changed = Signal()                  # something to keep has changed: save state()
    told = Signal()                     # anything at all has changed: for the 7"
    left = Signal()                     # Close was tapped
    own_sky = True

    def __init__(self, places, lang='en', theme='colour', font='', ask=None, close=True, side=False, parent=None):
        """places: see places.py. theme: 'colour', 'light' or 'dark', or something that says which when it is called.
        ask(then): called before our mosque or its time is changed. Ask for the grown-up's PIN if there is one, and call then() if it is right. None: anybody may. close: a Close button on the 7". side: there is a 7", with our Panel on it: nothing that is there is here too."""
        super().__init__(parent); self.places = places; self._theme = theme; self.ask = ask; self.close_button = close; self.beside = side; self.lat = self.lon = None; self.ours = None; self.times = {}; self.found = []; self.page = 0; self.key = None; self.want = 'way'; self.editing = None; self.up = True; self.pix = {}; self.codes = {}; self.stand = {}; self.held = None
        self.now = datetime.datetime.now; self.grown = {}; self.beat = QtCore.QTimer(self); self.beat.setInterval(33); self.beat.timeout.connect(self._grow); self.setMinimumSize(320, 180); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_language(lang, font)
    # ---- what the app calls ----
    def set_place(self, lat, lon):
        """The middle of the postcode area the mat lives in, or None, None."""
        self.lat, self.lon = lat, lon; self.found = self.places.near(lat, lon); self.page = 0; self.key = None; self.editing = None; self._stand(); self.key = self.shown[0][2].key if self.shown else None; self.grown = {self.key: 1.} if self.key else {}; self.tell()
    def set_language(self, lang, font=''): self.lang = lang; self.words = load_words(lang); self.rtl = lang in RTL; self.face = font; self.tell()
    def set_sky(self, sun_up, through=.5): self.up = bool(sun_up); self.update()
    def follow_theme(self): self.tell()
    def state(self): return dict(ours=self.ours, times={k: dict(v) for k, v in self.times.items()})
    def restore(self, s):
        """What state() gave. Anything that makes no sense is left out."""
        s = s if isinstance(s, dict) else {}; o = s.get('ours'); self.ours = o if isinstance(o, str) and o else None; self.times = {}; t = s.get('times')
        for k, v in (t.items() if isinstance(t, dict) else ()):
            if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get('at'), int) and not isinstance(v['at'], bool) and EARLY <= v['at'] <= LATE: self.times[k] = dict(at=v['at'], set=str(v.get('set', '')))
        self.set_place(self.lat, self.lon)
    def go_back(self):
        """One step back. False: there was none, so the app may leave."""
        if self.editing is not None: self.editing = None; self.tell(); return True
        if self.page: self.turn(-self.page); return True
        return False
    def hush(self, on=True): pass       # it never makes a sound
    # ---- what is there ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in C else 'colour'
    @property
    def empty(self): return not self.shown
    @property
    def list(self):
        """[(number, miles, place)]: ours first, then the nearest first."""
        o = self.places.by.get(self.ours); l = [(d, p) for d, p in self.found if p is not o]
        if o and self.found:
            from .places import miles
            l.insert(0, (miles(self.lat, self.lon, o.lat, o.lon), o))
        return [(i+1, d, p) for i, (d, p) in enumerate(l)][:25]
    @property
    def shown(self): return self.list[self.page*FIVE:(self.page+1)*FIVE]
    @property
    def pages(self): return max(1, math.ceil(len(self.list)/FIVE))
    @property
    def place(self): return self.places.by.get(self.key)
    def number(self, key): return next((n for n, _, p in self.list if p.key == key), 0)
    def how_far(self, d):
        n = rough(d); w = self.words; return w['near'] if n == 0 else w['one'] if n == 1 else w['far'].format(n=n)
    def miles_to(self, key): return next((d for _, d, p in self.list if p.key == key), 0.)
    @property
    def friday(self): return self.now().weekday() == 4
    def time_of(self, key): t = self.times.get(key); return t['at'] if t else None
    def doubt(self, key):
        """Whether to ask if the time is still right: the clocks have changed since it was typed, or it is more than half a year old."""
        t = self.times.get(key)
        if not t: return False
        try: d = datetime.date.fromisoformat(t['set'])
        except ValueError: return True
        n = self.now(); summer = lambda x: time.localtime(time.mktime((x.year, x.month, x.day, 12, 0, 0, 0, 0, -1))).tm_isdst > 0; return summer(d) != summer(n) or not -2 <= (n.date()-d).days <= 190
    # ---- what a tap does ----
    def pick(self, key):
        if key == self.key or key not in self.places.by: return
        self.key = key; self.editing = None; self.want = 'way' if not self.places.by[key].ring else self.want; self.beat.start(); self.tell()
    def turn(self, by):
        p = max(0, min(self.pages-1, self.page+by))
        if p != self.page: self.page = p; self.editing = None; self._stand(); self.key = self.shown[0][2].key; self.grown = {self.key: 1.}; self.tell()
    def _asked(self, then): self.ask(then) if self.ask else then()
    def star(self):
        """Make the open one ours, or not ours any more."""
        k = self.key
        def then():
            self.ours = None if self.ours == k else k; self.page = 0; self.editing = None; self._stand()
            if k not in [p.key for _, _, p in self.shown]: self.page = next((i for i in range(self.pages) if any(p.key == k for _, _, p in self.list[i*FIVE:(i+1)*FIVE])), 0); self._stand()
            self.key = k if self.number(k) else self.shown[0][2].key if self.shown else None; self.grown = {self.key: 1.}; self.changed.emit(); self.tell()
        if k: self._asked(then)
    def edit(self):
        if self.key and self.key == self.ours: self._asked(lambda: (setattr(self, 'editing', self.time_of(self.key) or FIRST), self.tell()))
    def step(self, by):
        if self.editing is not None: self.editing = max(EARLY, min(LATE, self.editing+by*STEP)); self.tell()
    def _keep(self, at): self.times[self.key] = dict(at=at, set=self.now().date().isoformat()); self.editing = None; self.changed.emit(); self.tell()
    def do(self, h):
        """A tap on either screen."""
        a, *b = h
        if a == 'pick': self.pick(*b)
        elif a == 'turn': self.turn(*b)
        elif a == 'star': self.star()
        elif a == 'want': self.want = b[0]; self.tell()
        elif a == 'edit': self.edit()
        elif a == 'step': self.step(*b)
        elif a == 'done' and self.editing is not None: self._keep(self.editing)
        elif a == 'still' and self.time_of(self.key) is not None: self._asked(lambda: self._keep(self.time_of(self.key)))
        elif a == 'remove': self.times.pop(self.key, None); self.editing = None; self.changed.emit(); self.tell()
        elif a == 'close': self.left.emit()
    def tell(self): self.looked.emit(self.key); self.told.emit(); self.update()
    # ---- where things are ----
    @property
    def fit(self): f = min(self.width()/WIDE, self.height()/HIGH); return f, self.width()/f, self.height()/f
    def side(self, r): return QRectF(self.fit[1]-r.right(), r.y(), r.width(), r.height()) if self.rtl else r
    @property
    def card_wide(self): return 610 if self.beside else 738
    @property
    def map_box(self): _, w, h = self.fit; return self.side(QRectF(30, 24, w-60-self.card_wide-22, h-48))
    @property
    def card_box(self): _, w, h = self.fit; return self.side(QRectF(w-30-self.card_wide, 24, self.card_wide, h-48))
    @property
    def ring(self): m = self.map_box; return m.width()*.40, m.height()*.345
    def _stand(self):
        """Where the five stand, from the middle of the picture. If ours is much further than the rest, it stands at the edge, on its own side."""
        l = self.shown; m = self.map_box; rx, ry = self.ring; self.stand = {}; self.ring_miles = 1
        if not l: return
        ds = [d for _, d, _ in l]; rest = sorted(ds)[:-1]
        if len(ds) > 1 and self.page == 0 and l[0][2].key == self.ours and ds[0] == max(ds) and ds[0] > 1.6*ring_for(rest[-1]): far = ring_for(rest[-1])*1.25; ds[0] = far; cap = ring_for(rest[-1])
        else: cap = None
        items = [(d, bearing(self.lat, self.lon, p.lat, p.lon)) for (_, _, p), d in zip(l, ds)]; e = (-m.width()/2+112, -m.height()/2+150, m.width()/2-112, m.height()/2-196); keep = [(m.width()/2-74, -m.height()/2+74)]      # the compass
        at, r = spread(items, rx, ry, 214, 196, (196, 214), e, keep)
        if cap: at, r = spread([(min(d, cap), b) for d, b in items], rx, ry, 214, 196, (196, 214), e, keep); r = cap
        self.stand = {p.key: at[i] for i, (_, _, p) in enumerate(l)}; self.ring_miles = r
    def resizeEvent(self, e): super().resizeEvent(e); self.pix = {}; self._stand()
    def foot(self, key): c = self.map_box.center(); x, y = self.stand[key]; return QPointF(c.x()+x, c.y()+y+18)      # the middle of its pavement
    def sprite_box(self, key, k): p = self.foot(key); s = 252*(1+.24*k); return QRectF(p.x()-s*.5, p.y()-s*.60, s, s)
    def touch_box(self, key): p = self.foot(key); return QRectF(p.x()-100, p.y()-112, 200, 200)
    def _clear_spot(self, w, h):
        """Where on the ring its name can stand without hiding a mosque: at the foot if there is room."""
        o = self.map_box.center(); rx, ry = self.ring; best = None
        for turn in (0, 20, -20, 40, -40, 60, -60, 80, -80, 100, -100, 125, -125, 150, -150, 180):
            a = math.radians(turn); r = QRectF(o.x()+rx*math.sin(a)-w/2, o.y()+ry*math.cos(a)-h/2, w, h); r.moveLeft(max(self.map_box.x()+14, min(self.map_box.right()-14-w, r.x()))); over = sum((lambda i: i.width()*i.height())(r.adjusted(-6, -6, 6, 6).intersected(self.touch_box(k).adjusted(0, -50, 0, 10))) for k in self.stand)
            if best is None or over < best[0]-1: best = over, r
            if not over: break
        return best[1]
    def _grow(self):
        busy = False
        for k in {*self.grown, self.key}-{None}:
            v = self.grown.get(k, 0.); w = min(1., v+.2) if k == self.key else max(0., v-.2); busy |= w != v
            if w: self.grown[k] = w
            else: self.grown.pop(k, None)
            if k in self.stand: f = self.fit[0]; r = self.sprite_box(k, 1.).adjusted(-40, -30, 40, 60); self.update(QRectF(r.x()*f, r.y()*f, r.width()*f, r.height()*f).toAlignedRect())
        if not busy: self.beat.stop()
    # ---- pictures ----
    def _art(self, name, w, h=None):
        """A picture of ours, made ready once at the size it is shown."""
        r = self.devicePixelRatioF()*self.fit[0]; k = name, round(w*r), round((h or 0)*r)
        if k not in self.pix:
            im = QtGui.QImage(os.path.join(ASSETS, 'data', name)); S = Qt.TransformationMode.SmoothTransformation
            if h: im = im.scaled(k[1], k[2], Qt.AspectRatioMode.KeepAspectRatioByExpanding, S); im = im.copy((im.width()-k[1])//2, (im.height()-k[2])//2, k[1], k[2])
            else: im = im.scaledToWidth(k[1], S)
            self.pix[k] = QtGui.QPixmap.fromImage(im)
        return self.pix[k]
    @property
    def dress(self): return self.theme if self.theme not in ('colour', 'night') else 'day' if self.up and self.theme != 'night' else 'night'
    def _button(self, q, r, text, what, px=30, back=None, ink=None, sign=None, on=False):
        c = self.c; colour = self.theme in ('colour', 'night'); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(back or c['button'])); q.drawRoundedRect(r, 16, 16); i = ink or c['on']; self.p.line(r.adjusted(9, 0, -9, 0), text, px, i)
        if what: self.spots.append((QRectF(r), what))
    def paintEvent(self, e):
        c = self.c = C[self.theme]; q = QtGui.QPainter(self); q.setClipRect(e.rect()); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.fillRect(self.rect(), QColor(c['bg'])); f, w, h = self.fit; q.scale(f, f); self.p = Pen(q, self.face, self.rtl); self.spots = []
        if self.empty: r = QRectF(w*.2, h*.3, w*.6, h*.4); q.setPen(QPen(QColor(c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(r, 22, 22); self.p.text(r.adjusted(60, 40, -60, -40), self.words['no_place' if self.lat is None or self.lon is None else 'none'], 46, c['ink']); q.end(); return
        self._map(q, c); self._card(q, c) if not self.map_box.contains(QRectF(e.rect().x()/f, e.rect().y()/f, e.rect().width()/f, e.rect().height()/f)) else self._card_spots(); q.end()
    def _card_spots(self): self.spots += getattr(self, 'card_spots', [])
    def _map(self, q, c):
        m = self.map_box; w = self.words; p = self.p; rx, ry = self.ring; o = m.center(); d = self.dress; dark = d in ('night', 'dark'); path = QtGui.QPainterPath(); path.addRoundedRect(m, 22, 22); q.save(); q.setClipPath(path, Qt.ClipOperation.IntersectClip); q.drawPixmap(m, self._art(f'land-{d}.jpg', m.width(), m.height()), QRectF(0, 0, *(lambda x: (x.width(), x.height()))(self._art(f'land-{d}.jpg', m.width(), m.height()))))
        line = '#fdf8ec' if d == 'night' else c['ring']; plate, ink = ('#16343a', '#fdf8ec') if d == 'night' else (c['dot'], c['doton'])
        n = QPen(QColor(line), 4); n.setDashPattern([5, 3.4]); q.setPen(n); q.setBrush(Qt.BrushStyle.NoBrush); q.drawEllipse(o, rx, ry)
        def plaque(r, text, px): q.setPen(QPen(QColor(ink), 2.5)); q.setBrush(QColor(plate)); q.drawRoundedRect(r, r.height()/2, r.height()/2); p.line(r.adjusted(18, 0, -18, 0), text, px, ink)
        t = w['ring_one'] if self.ring_miles == 1 else w['ring'].format(n=self.ring_miles); k = p.wide(t, 28)+50; self.ring_plate = self._clear_spot(k, 48)
        # the ones further up the picture are further away from you who are looking, so they are drawn first
        order = sorted(self.stand, key=lambda k: self.stand[k][1])
        late = []
        for k in order:
            g = self.grown.get(k, 0.); g = g*g*(3-2*g); r = self.sprite_box(k, g); a = self.foot(k)
            if g: z = QtGui.QRadialGradient(a, 190); col = QColor(c['glow']); col.setAlphaF((.85 if self.theme in ('colour', 'night') else .55 if self.theme == 'dark' else .34)*g); z.setColorAt(0, col); z.setColorAt(.45, col); e = QColor(col); e.setAlphaF(0); z.setColorAt(1, e); q.save(); q.translate(a); q.scale(1, .74); q.translate(-a); q.setPen(Qt.PenStyle.NoPen); q.setBrush(z); q.drawEllipse(a, 190, 190); q.restore()
            x = self._art(f'mosque{self.places.by[k].look}-{d}.png', 252*1.24 if g else 252); q.drawPixmap(r, x, QRectF(x.rect())); on = k == self.key; b = QPointF(a.x(), a.y()+58*(1+.24*g)); late.append((k, on, b, g)); self.spots.insert(0, (self.touch_box(k), ('pick', k)))
        plaque(self.ring_plate, t, 28); k = p.wide(w['you'], 28)+44; plaque(QRectF(o.x()-k/2, o.y()+58, k, 46), w['you'], 28)
        for k, on, b, g in late:                                             # the numbers last, so that nothing stands in front of one
            badge(q, p, b, 27+4*g, str(self.number(k)), c['pick'] if on else plate, c['pickon'] if on else ink)
            if k == self.ours: star(q, QPointF(b.x()+50+5*g, b.y()), 24, '#ffc64a' if self.theme in ('colour', 'night') else c['paper'], '#5a3d10' if self.theme in ('colour', 'night') else c['ink'])
        a = QPointF(m.right()-74, m.y()+74); q.setPen(QPen(QColor(ink), 3)); q.setBrush(QColor(plate)); q.drawEllipse(a, 50, 50); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#e06a5a' if self.theme in ('colour', 'night') else ink)); q.drawPolygon(QtGui.QPolygonF([QPointF(a.x(), a.y()-42), QPointF(a.x()-13, a.y()-12), QPointF(a.x()+13, a.y()-12)])); p.line(QRectF(a.x()-34, a.y()-10, 68, 44), w['north'], 32, ink)
        k = min(m.width()-640, p.wide(w['picture'], 25)+44); plaque(QRectF(o.x()-k/2, m.bottom()-79, k, 46), w['picture'], 25)
        for r, what, key, live in ((QRectF(m.x()+22, m.bottom()-90, 268, 68), ('turn', -1), 'nearer', self.page > 0), (QRectF(m.right()-290, m.bottom()-90, 268, 68), ('turn', 1), 'further', self.page < self.pages-1)):
            if live and not self.beside: self._button(q, r, w[key], what, 30, plate, ink)
        q.restore(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(m, 22, 22)
    def _code(self, text):
        """The picture of a code: black on white in every theme, with the white edge that a phone needs round it."""
        if text not in self.codes:
            m = code(text); n = len(m); im = QtGui.QImage(n+8, n+8, QtGui.QImage.Format.Format_RGB32); im.fill(QColor('#ffffff'))
            for y, row in enumerate(m):
                for x, on in enumerate(row):
                    if on: im.setPixelColor(x+4, y+4, QColor('#000000'))
            if len(self.codes) > 60: self.codes = {}
            self.codes[text] = im
        return self.codes[text]
    def _card(self, q, c):
        if self.beside: return self._slim(q, c)
        w = self.words; p = self.p; b = self.card_box; x = self.place; mine = self.key == self.ours; first = len(self.spots); q.setPen(QPen(QColor(c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(b, 22, 22); L, W = b.x()+36, b.width()-72; al = AL.AlignRight if self.rtl else LEFT
        def mir(r): return QRectF(2*b.center().x()-r.right(), r.y(), r.width(), r.height()) if self.rtl else r
        y = b.y()+30; r = mir(QRectF(L, y, 62, 62)); badge(q, p, r.center(), 30, str(self.number(self.key)), c['pick'], c['pickon'])
        t = w['ours'] if mine else w['make_ours']; k = min(W-80, p.wide(t, 30)+112); r = mir(QRectF(L+80, y, k, 62)); q.setPen(QPen(QColor(c['gold']), 3)); q.setBrush(QColor(c['box'] if mine else c['paper'])); q.drawRoundedRect(r, 31, 31); s = mir(QRectF(L+80+16, y+6, 50, 50)); star(q, s.center(), 21, '#e8a72f' if self.theme in ('colour', 'night') else c['ink'], '#7a5412' if self.theme in ('colour', 'night') else c['ink'], mine); p.line(mir(QRectF(L+80+70, y, k-92, 62)), t, 30, c['ink'], al); self.spots.append((r.adjusted(-8, -10, 8, 10), ('star',)))
        # from the foot upwards, then the words take what is left
        bottom = b.bottom()-22; p.text(QRectF(L-14, bottom-34, W+28, 34), w['source'], 22, c['faint'], bold=False); bottom -= 34+16; bottom = self._jumuah(q, c, mir, L, W, bottom, mine)
        n = 372.; r = mir(QRectF(L, bottom-n, n, n)); want = self.want if x.ring else 'way'; self._draw_code(q, c, r, x.way if want == 'way' else x.ring)
        z = QRectF(L+n+28, r.y(), W-n-28, n)
        if x.ring:
            z_px = min([30.]+[30*(z.width()/2-6-20)/p.wide(w[v], 30) for v in ('way', 'call')])
            for i, v in enumerate(('way', 'call')): on = want == v; g = mir(QRectF(z.x()+i*(z.width()+12)/2, z.y(), (z.width()-12)/2, 72)); self._button(q, g, w[v], ('want', v), z_px, c['go'] if on else c['paper'], c['goon'] if on else c['ink'])
            p.text(mir(QRectF(z.x(), z.y()+88, z.width(), z.height()-92)), w[want+'_help'], 34, c['ink'], al | AL.AlignVCenter)
        else: p.text(mir(z), w['way_help'], 36, c['ink'], al | AL.AlignVCenter)
        top = y+62+18; room = r.y()-20-top; far = self.how_far(self.miles_to(self.key)); low = 44+(48 if x.phone else 40)+4; px, h1 = p.fit(W, (room-low)*.60, x.name, 46, least=22); a_px, h2 = p.fit(W, room-low-h1-6, x.address, 32, False, least=20); gap = max(0., min(14., (room-low-h1-h2)/4)); y = top+max(0., (room-low-h1-h2-3*gap)/2)
        p.text(mir(QRectF(L, y, W, h1+2)), x.name, px, c['ink'], al, rtl=False); y += h1+gap; p.text(mir(QRectF(L, y, W, h2+2)), x.address, a_px, c['ink'], al, bold=False, rtl=False); y += h2+gap
        if x.phone: p.line(mir(QRectF(L, y, W, 48)), x.phone, 38, c['ink'], al, rtl=False); y += 48+gap
        else: p.line(mir(QRectF(L, y, W, 40)), w['no_phone'], 26, c['faint'], al, bold=False); y += 40+gap
        p.line(mir(QRectF(L, y, W, 44)), far, 31, c['soft'], al); self.card_spots = self.spots[first:]
    def _slim(self, q, c):
        """The card when there is a 7": what the list there does not say. The star, the Jumu'ah time and how far it is are on the 7"."""
        w = self.words; p = self.p; b = self.card_box; x = self.place; first = len(self.spots); q.setPen(QPen(QColor(c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(b, 22, 22); L, W = b.x()+34, b.width()-68; mid = AL.AlignHCenter; o = b.center().x()
        bottom = b.bottom()-18; p.text(QRectF(L-10, bottom-60, W+20, 60), w['source'], 22, c['faint'], mid | AL.AlignVCenter, bold=False); bottom -= 60+10
        want = self.want if x.ring else 'way'; p.text(QRectF(L, bottom-92, W, 92), w[want+'_help'], 31, c['ink'], mid | AL.AlignVCenter); bottom -= 92+12
        n = min(440., (b.height()-470)); r = QRectF(o-n/2, bottom-n, n, n); self._draw_code(q, c, r, x.way if want == 'way' else x.ring); bottom -= n+16
        if x.ring:
            px = min([31.]+[31*(n/2-26)/p.wide(w[v], 31) for v in ('way', 'call')])
            for i, v in enumerate(('way', 'call')): on = want == v; k = i if not self.rtl else 1-i; self._button(q, QRectF(o-n/2+k*(n+12)/2, bottom-68, (n-12)/2, 68), w[v], ('want', v), px, c['go'] if on else c['paper'], c['goon'] if on else c['ink'])
            bottom -= 68+14
        y = b.y()+24; badge(q, p, QPointF(o, y+31), 30, str(self.number(self.key)), c['pick'], c['pickon']); y += 62+12; room = bottom-y; low = 50 if x.phone else 40; px, h1 = p.fit(W, (room-low)*.60, x.name, 44, least=22); a_px, h2 = p.fit(W, room-low-h1-4, x.address, 30, False, least=20); gap = max(0., min(12., (room-low-h1-h2)/4)); y += max(0., (room-low-h1-h2-2*gap)/2)
        p.text(QRectF(L, y, W, h1+2), x.name, px, c['ink'], mid, rtl=False); y += h1+gap; p.text(QRectF(L, y, W, h2+2), x.address, a_px, c['ink'], mid, bold=False, rtl=False); y += h2+gap
        if x.phone: p.line(QRectF(L, y, W, 50), x.phone, 40, c['ink'], rtl=False)
        else: p.line(QRectF(L, y, W, 40), w['no_phone'], 26, c['faint'], bold=False)
        self.card_spots = self.spots[first:]
    def _draw_code(self, q, c, r, text):
        n = r.width(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor('#ffffff')); q.drawRoundedRect(r, 14, 14); im = self._code(text); f = self.fit[0]*self.devicePixelRatioF(); dots = max(1, int((n-6)*f/im.width())); s = dots*im.width()/f; q.save(); q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, False); a = q.transform().map(QPointF(r.center().x()-s/2, r.center().y()-s/2)); a = q.transform().inverted()[0].map(QPointF(round(a.x()), round(a.y()))); q.drawImage(QRectF(a.x(), a.y(), s, s), im); q.restore(); self.code_box = r
    def _jumuah(self, q, c, mir, L, W, bottom, mine):
        """The time you typed in yourself. Returns where it begins."""
        w = self.words; p = self.p; r = QRectF(L, bottom-112, W, 112); at = self.time_of(self.key)
        if not mine: q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 16, 16); p.text(r.adjusted(24, 10, -24, -10), w['star_hint'], 30, c['ink'])
        elif self.editing is not None:
            for i, s in ((0, '−'), (1, '+')): self._button(q, mir(QRectF(L+i*272, r.y(), 84, 112)), s, ('step', 2*i-1), 60)
            p.line(mir(QRectF(L+88, r.y()+4, 180, 34)), w['jumuah'], 26, c['soft']); p.line(mir(QRectF(L+88, r.y()+34, 180, 74)), clock(self.editing), 62, c['ink'], rtl=False)
            z = L+272+84+18; k = L+W-z; self._button(q, mir(QRectF(z, r.y(), k, 112 if at is None else 60)), w['done'], ('done',), 32, c['go'], c['goon'])
            if at is not None: self._button(q, mir(QRectF(z, r.y()+68, k, 44)), w['remove'], ('remove',), 24, c['paper'], c['ink'])
        elif at is None: self._button(q, r, w['add'], ('edit',), 36)
        elif self.doubt(self.key):
            q.setPen(QPen(QColor(c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 16, 16); p.line(mir(QRectF(L+18, r.y()+6, W-330, 58)), f"{w['jumuah']}  {clock(at)}", 40, c['ink']); p.line(mir(QRectF(L+18, r.y()+64, W-330, 38)), w['clocks'], 27, c['soft']); self._button(q, mir(QRectF(L+W-300, r.y()+18, 134, 76)), w['yes'], ('still',), 30, c['go'], c['goon']); self._button(q, mir(QRectF(L+W-154, r.y()+18, 138, 76)), w['change'], ('edit',), 28)
        else:
            t = self.friday; q.setPen(QPen(QColor(c['go']), 3)); q.setBrush(QColor(c['go'] if t else c['pale'])); q.drawRoundedRect(r, 16, 16); i = c['goon'] if t else c['ink']; p.line(r.adjusted(24, 6, -24, -40), f"{w['today' if t else 'jumuah']}  {clock(at)}", 48, i); p.line(r.adjusted(24, 72, -24, -6), w['typed'], 25, i if t else c['faint'], bold=False); self.spots.append((r, ('edit',)))
        return r.y()-22
    # ---- touch ----
    def hit(self, pos): f = self.fit[0]; p = QPointF(pos.x()/f, pos.y()/f); return next((w for r, w in reversed(getattr(self, 'spots', [])) if r.contains(p)), None)
    def _at(self, e): return self.hit(e.position() if hasattr(e, 'position') else e.localPos())
    def mousePressEvent(self, e): self.held = self._at(e)
    def mouseReleaseEvent(self, e):
        n = self._at(e); h, self.held = self.held, None
        if n and n == h: self.do(n)
