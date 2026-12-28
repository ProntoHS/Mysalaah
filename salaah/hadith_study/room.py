"""The study: a cabinet with a niche for every heading, a strip of the writing desk under it, and the hadiths as sheets of paper.

An ordinary widget showing one still picture, drawn again only when something in it has changed. The words are laid on top.
Three places: the room; the desk, with a heading's sheets spread out; and one sheet, close enough to read. This screen is for choosing:
today's hadith, the ones you keep and the last one you opened are on the 7", see panel.py.
"""
import copy, json, math, os, time
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from . import stage as S
from .stage import Stage, Look
from .glide import Glide
from .sayings import HEADINGS, THINGS
from .painted import Painted, Move, cell, dusk, W as WIDE, H as HIGH
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
RTL = ('ar', 'ur')
INK = dict(colour=('#1d4f4b', '#e2b04f', '#fffaf0'), light=('#ffffff', '#000000', '#000000'), dark=('#000000', '#ffffff', '#ffffff'))      # a board, its edge, its words
INK['night'] = INK['colour']
PAPER = dict(colour=dict(back='#fffaf0', edge='#d9b46a', line='#266864', ink='#20463f', soft='#7a5a20', faint='#8a7a5c', board='#266864', on='#fdf8ec'), light=dict(back='#ffffff', edge='#000000', line='#000000', ink='#000000', soft='#333333', faint='#555555', board='#000000', on='#ffffff'), dark=dict(back='#0c0c0c', edge='#ffffff', line='#ffffff', ink='#ffffff', soft='#dddddd', faint='#bbbbbb', board='#ffffff', on='#000000'))
PAPER['night'] = dict(PAPER['colour'], back='#14100b', edge='#8a6a3a', line='#8a6a3a', ink='#f1e2c6', soft='#bfae92', faint='#8a7a5c', board='#1d4541')
MOST = 5                                # how many can be kept
SHEET = 1500, 850                       # the size a sheet is painted at, to be laid on the paper while it moves

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: o = en if lang == 'en' else read(lang)
    except (OSError, ValueError): return en
    return {k: {**v, **o.get(k, {})} if isinstance(v, dict) else o.get(k, v) for k, v in en.items()}
def height_of_sun(sun_up, through):
    t = max(0., min(1., through)); return (max(.4, 56*math.sin(math.pi*t)), t < .5) if sun_up else (-.4-34*math.sin(math.pi*t), t > .5)

class Pen:
    """Words, as big as they fit."""
    def __init__(self, q, face, arabic, rtl): self.q, self.face, self.arabic, self.rtl = q, face, arabic, rtl
    def font(self, px, arabic=False, bold=True):
        name = self.arabic if arabic else self.face; f = QtGui.QFont(name) if name else QtGui.QFont(); f.setPixelSize(max(5, int(px))); f.setWeight(QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Medium); return f
    def line(self, box, text, px, colour, align=MID, arabic=False, bold=True):
        """One line, made smaller if it is too wide. Returns how wide it came out."""
        f = self.font(px, arabic, bold); w = QtGui.QFontMetricsF(f).horizontalAdvance(text)
        if w > box.width(): f = self.font(px*box.width()/w, arabic, bold); w = QtGui.QFontMetricsF(f).horizontalAdvance(text)
        self.q.setFont(f); self.q.setPen(QColor(colour)); o = QtGui.QTextOption(align | AL.AlignVCenter); o.setWrapMode(QtGui.QTextOption.WrapMode.NoWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if arabic or self.rtl else Qt.LayoutDirection.LeftToRight)
        if (arabic or self.rtl) and align in (AL.AlignLeft, AL.AlignRight): o.setAlignment((AL.AlignRight if align == AL.AlignLeft else AL.AlignLeft) | AL.AlignVCenter)      # in a line that runs from the right, Qt takes left to mean its beginning
        self.q.drawText(box, text, o); return w

    def text(self, box, text, px, colour, align=MID, arabic=False, bold=True, least=13, rtl=None, spare=1.):
        """Several lines, made smaller until they fit. Returns the height they took. If they do not fit even at the smallest, the end is left out, with dots."""
        rtl = (arabic or self.rtl) if rtl is None else rtl; W = Qt.TextFlag.TextWordWrap.value; big = QRectF(0, 0, box.width(), 99999); px = int(px)
        while True:
            f = self.font(px, arabic, bold); m = QtGui.QFontMetricsF(f); h = m.boundingRect(big, W, text).height()*spare
            w = max((m.horizontalAdvance(v) for v in text.split() if max(v) < '\u2e80'), default=0.)      # the longest word: one that is too wide would be cut off at both ends. (Chinese may be broken anywhere)
            if h <= box.height() and w <= box.width() or px <= least: break
            px = max(least, int(px*max(.72, min(.97, math.sqrt(box.height()/h) if h > box.height() else 1., box.width()/w if w > box.width() else 1.))))
        while h > box.height()+1 and ' ' in text:
            text = text[:max(1, int(len(text)*min(.96, box.height()/h)))].rsplit(' ', 1)[0].rstrip(' ,.;:')+'…'; h = m.boundingRect(big, W, text).height()*spare
        if (arabic or rtl) and align & AL.AlignLeft: align = (align & ~AL.AlignLeft) | AL.AlignLeft
        o = QtGui.QTextOption(align); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); self.q.setFont(f); self.q.setPen(QColor(colour)); self.q.drawText(box, text, o); return min(h, box.height())

class HadithStudy(QtWidgets.QWidget):
    looked = Signal(object)             # the heading that is spread out on the desk, or None: for the 7"
    read = Signal(object)               # the hadith that is open to be read, by its key, or None
    changed = Signal()                  # another one is kept, or was opened: save what dump() gives
    left = Signal()                     # Back was tapped in the room itself
    own_sky = True
    paintings = True                    # False: the 3D study, as it was before 3.50

    def __init__(self, sayings, saved=None, lang='en', theme='colour', font='', arabic_font='', names=None, side=True, parent=None):
        """sayings: see sayings.py. saved: what dump() gave last time. names: the app's own names for the headings, in the user's language: {'faith': 'Faith', ...}.
        side: whether there is a 7" with the Panel on it. If not, two boards on the desk open today's hadith and the last one kept."""
        super().__init__(parent); self.sayings = sayings; self.side = side; saved = saved if isinstance(saved, dict) else {}; real = lambda k: isinstance(k, str) and k in sayings.items; l = saved.get('kept'); self.kept = [k for k in dict.fromkeys(filter(real, l if isinstance(l, list) else ()))][:MOST]; self.last = saved.get('last') if real(saved.get('last')) else None; self._theme = theme; self.arabic = arabic_font; self.names = names or {}; self.look = Look(); self.cat = self.key = None; self.still = None; self.seen = None; self.made = 0; self.glide = None; self.day = None; self.down = None; self.set_language(lang, font)
        self.flutter = QtCore.QTimer(self); self.flutter.setInterval(1000); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_sky(True, .5)
    # ---- what the app calls ----
    @property
    def ready(self): return Stage.get() is not None and bool(self.sayings.items)
    def set_language(self, lang, font='', names=None): self.lang = lang; self.words = load_words(lang); self.names = names or self.names; self.rtl = lang in RTL; self.face = font; self.update()
    def set_sky(self, sun_up, through): self.look.up, m = height_of_sun(sun_up, through); self.look.morning = 1. if m else 0.; self.look.body = ('sun' if sun_up else 'moon', max(0., min(1., through))); self.update()
    def follow_theme(self): self.update()
    def go_back(self):
        """For the ring button and the Back button. One place back; False if you are in the room already."""
        if self.key is not None: self.lay_down(); return True
        if self.cat is not None: self.put_away(); return True
        return False
    def to_the_room(self):
        """As it is when you first come in."""
        if self.glide and self.glide.running: self.glide.stop()
        self.cat = self.key = None; self.tell()
    def next(self): return self.turn(1)
    def before(self): return self.turn(-1)
    def keep(self, key):
        """Keep this one, the newest first. When there are five already, the one kept longest makes room."""
        if key in self.sayings.items: self.kept = ([key]+[k for k in self.kept if k != key])[:MOST]; self.changed.emit(); self.update()
    def let_go(self, key):
        if key in self.kept: self.kept.remove(key); self.changed.emit(); self.update()
    def dump(self): return dict(kept=list(self.kept), last=self.last)
    def tell(self): self.looked.emit(self.cat); self.read.emit(self.key); self.update()
    # ---- getting about ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in INK else 'colour'
    @property
    def painted(self):
        """Harry's paintings, where they are there and the theme has colours; None: the 3D study."""
        return Painted.get() if self.paintings and self.theme in ('colour', 'night') else None
    def name(self, cat): return self.names.get(cat) or self.words['names'][cat]
    @property
    def today(self): return self.sayings.today(self.day)
    @property
    def row(self):
        """The sheets that lie beside the one you are reading."""
        l = self.sayings.under(self.cat) if self.cat else (); return l if self.key in l else [self.key]
    def _move(self, kind, secs, melt, still, area, look, **k):
        """The same, of the paintings."""
        m = Move(self, kind, look, **k); self._go(kind, secs, lambda t: (m.at(t), look), melt, still, area, m)
    def _go(self, kind, secs, where, melt, still, area, painted=None):
        """Play it over whatever page is up now."""
        if still is None: return
        top = self.window()
        if self.glide is None or self.glide.parentWidget() is not top: self.glide = Glide(top)
        self.glide.start(dict(kind=kind, secs=secs, where=where, melt=melt, still=still, area=area, ready=lambda: self.isVisible() and self.prepare(), drop=painted and painted.drop))
        st = Stage.get() if painted and self.glide.running else None
        if st:                                                                        # paint what it is made of before it sets off: by now the old page is covering the new one
            try: st.current(); painted.hold(st); self.glide.asked = time.monotonic()
            except Exception as why: self.glide.stop(); painted.drop(); Painted.give_up(why); self.seen = None; self.update()
    def ahead(self, look, sheets=()):
        """Have the words ready before anything moves, so that there is no hitch on the way. By now the old page is covering the new one, so the wait cannot be seen."""
        st = Stage.get()
        if st is None or not (self.glide and self.glide.running): return
        try: st.current(); [st.word(*it) for it in look.labels.values()]; [st.page(k, p) if big else st.word(k, p) for k, p, _, _, _, big in sheets]; self.glide.asked = time.monotonic()      # the wait for its window is counted from now
        except Exception as why: Stage.give_up(why)
    def _before(self): return (self.grab(), QtCore.QRect(self.mapTo(self.window(), QtCore.QPoint(0, 0)), self.size())) if self.ready and self.isVisible() else (None, None)
    def _from(self):
        """What the room looked like before the page changed, to begin a glide from."""
        self.dress(); return copy.copy(self.look), *self._before()
    def hover(self, eye, box, d=2.6):
        """Where a sheet must hang in the room to lie exactly over this box of the page: its middle, and its size."""
        w, h = max(1, self.width()), max(1, self.height()); a = S.beyond(eye, box.x(), box.y(), w, h, d); b = S.beyond(eye, box.right(), box.bottom(), w, h, d); return tuple((p+q)/2 for p, q in zip(a, b)), (b[0]-a[0], a[1]-b[1])
    def spread(self, look, cat, away=False):
        """The thing goes to the desk and its sheets fan out; or all of it backwards."""
        n = HEADINGS.index(cat); keys = self.sayings.under(cat); D = S.DESK; cards = [(self.card_key(k), lambda k=k: self.card_picture(k), *self.hover(D, r, 2.6-.012*i)) for i, (k, r) in enumerate(zip(keys, self.cards()))]; x, y = S.niche(n, self.rtl); start = (x, y+.22, .75); many = len(cards)
        def where(t):
            if away: t = 1-t
            e = S.step_up((t-.06)/.74); look.thing = n, max(0., min(1., t/.78)); look.dim = .55*S.ease((t-.30)/.6); look.sheets = l = []
            for i, (k, p, at, size) in enumerate(cards):
                u = S.ease((t-.34-.24*i/max(1, many-1))/.40)
                if u > 0: up = .30*math.sin(math.pi*u); l.append((k, p, (start[0]+(at[0]-start[0])*u, start[1]+(at[1]-start[1])*u+up, start[2]+(at[2]-start[2])*u), tuple(v*(.12+.88*u) for v in size), min(1., u*5), False))
            return e, look
        return where, [(*c, 1., False) for c in cards]
    def open_heading(self, cat):
        """A niche was touched."""
        if not self.sayings.under(cat): return
        look, still, area = self._from(); self.cat = cat; self.key = None; self.tell()
        if self.painted: return self._move('desk', 1.7, .2, still, area, look, taken=HEADINGS.index(cat), cards=self.lying(cat))
        where, sheets = self.spread(look, cat); self._go('desk', 1.7, where, .2, still, area); self.ahead(look, sheets)
    def put_away(self):
        cat = self.cat; look, still, area = self._from(); lying = self.lying(cat); self.cat = self.key = None; self.tell()
        if self.painted: return self._move('desk', 1.1, .2, still, area, look, taken=HEADINGS.index(cat), cards=lying, back_=True)
        where, sheets = self.spread(look, cat, True); self._go('desk', 1.1, where, .2, still, area); self.ahead(look, sheets)
    def lying(self, cat, but=None):
        """The sheets of a heading as they lie on the desk, for Move. Painted now, for they are sized by the heading that is open."""
        l = [(k, r) for k, r in zip(self.sayings.under(cat), self.cards()) if k != but] if cat else []; ims = [self.card_picture(k) for k, _ in l] if self.painted else [None]*len(l); return [(self.card_key(k), lambda im=im: im, r) for (k, r), im in zip(l, ims)]
    def grow(self, look, key, box, eye, closing=False):
        """A sheet comes from its box to where it can be read; or goes back."""
        a, sa = self.hover(eye, box, 2.5); b, sb = self.hover(eye, self.leaf_box(), 2.0); small = self.card_key(key), lambda: self.card_picture(key); large = self.leaf_key(key), lambda: self.leaf_picture(key); rest = list(look.sheets); dim = look.dim
        def where(t):
            u = S.ease(1-t if closing else t); at = tuple(p+(q-p)*u for p, q in zip(a, b)); size = tuple(p+(q-p)*u for p, q in zip(sa, sb)); k = S.ease((u-.01)/.12); look.dim = dim+(1-dim)*u; look.sheets = rest+[(*small, at, size, 1., False)]*(k < 1)+[(*large, (at[0], at[1], at[2]+.004), size, k, True)]*(k > 0); return eye, look
        return where, [*rest, (*small, a, sa, 1., False), (*large, b, sb, 1., True)]
    def laid(self, but=None): return [(self.card_key(k), lambda k=k: self.card_picture(k), *self.hover(S.DESK, r, 2.6-.012*i), 1., False) for i, (k, r) in enumerate(zip(self.sayings.under(self.cat), self.cards())) if k != but] if self.cat else []
    def place_of(self, key):
        """The box a sheet comes from: its card, or the desk itself."""
        if self.cat and key in self.sayings.under(self.cat): return self.cards()[self.sayings.under(self.cat).index(key)]
        return self.desk_box()
    def open(self, key):
        """Read this one. One you keep can be opened over the sheets of any heading, and Back brings you to those again."""
        if key not in self.sayings.items: return
        look, still, area = self._from(); eye = S.DESK if self.cat else S.HOME; box = self.place_of(key); lying = self.lying(self.cat, key); look.sheets = self.laid(key); dim = .55 if self.cat else 0.; self.key = key; self.remember(key); self.tell()
        if self.painted: return self._sheet(key, .60, still, area, look, box, lying, dim)
        where, sheets = self.grow(look, key, box, eye); self._go('sheet', .60, where, .15, still, area); self.ahead(look, sheets)
    def _sheet(self, key, secs, still, area, look, box, lying, dim, closing=False, leaf=None):
        self._move('sheet', secs, .15, still, area, look, taken=HEADINGS.index(self.cat) if self.cat else None, cards=lying, one=(self.card_key(key), lambda: self.card_picture(key), box), leafs=[(self.leaf_key(key), lambda: leaf or self.leaf_picture(key))], back_=closing, dim=dim)
    def remember(self, key):
        if key != self.last: self.last = key; self.changed.emit()
    def lay_down(self):
        """The sheet goes back to where it came from."""
        key = self.key; look, still, area = self._from(); eye = S.DESK if self.cat else S.HOME; look.sheets = self.laid(key); look.dim = .55 if self.cat else 0.; lying = self.lying(self.cat, key); leaf = self.leaf_picture(key) if self.painted else None; self.key = None; self.tell()
        if self.painted: return self._sheet(key, .50, still, area, look, self.place_of(key), lying, look.dim, True, leaf)
        where, sheets = self.grow(look, key, self.place_of(key), eye, True); self._go('sheet', .50, where, .15, still, area); self.ahead(look, sheets)
    def turn(self, by):
        """The sheet beside this one. False if there is none."""
        if self.key is None: return False
        row = self.row; i = row.index(self.key)+by
        if not 0 <= i < len(row): return False
        old, new = self.key, row[i]; look, still, area = self._from(); eye = S.DESK if self.cat else S.HOME; look.sheets = (); self.key = new; self.remember(new); self.tell()
        if self.painted: self._move('turn', .45, .10, still, area, look, taken=HEADINGS.index(self.cat) if self.cat else None, leafs=[(self.leaf_key(k), lambda k=k: self.leaf_picture(k)) for k in (old, new)], way=by*(-1 if self.rtl else 1)); return True
        (x, y, z), size = self.hover(eye, self.leaf_box(), 2.0); s = by*(-1 if self.rtl else 1); far = size[0]*1.12; A, B = ((self.leaf_key(k), lambda k=k: self.leaf_picture(k)) for k in (old, new))
        def where(t): u = S.ease(t); look.sheets = [(*B, (x+s*far*(1-u), y, z-.01), size, 1., True), (*A, (x-s*far*u, y, z), size, 1., True)]; return eye, look
        self._go('turn', .45, where, .10, still, area); self.ahead(look, [(*A, None, None, 1., True), (*B, None, None, 1., True)]); return True
    # ---- the still picture ----
    @property
    def eye(self): return S.DESK if self.cat else S.HOME
    def dress(self):
        l = self.look; t = l.theme = self.theme; l.rtl = self.rtl; l.things = {i: THINGS.get(c, 'doors') for i, c in enumerate(HEADINGS)}; l.thing = (HEADINGS.index(self.cat), 1.) if self.cat else None; l.dim = 1. if self.key else .55 if self.cat else 0.; l.sheets = ()
        l.labels = {i: (('label', c, t, self.face, self.name(c)), lambda c=c: self.label(c)) for i, c in enumerate(HEADINGS)}
    def what(self):
        l = self.look
        if self.painted: return self.width(), self.height(), self.devicePixelRatioF(), 'painted', dusk(l), l.rtl, l.thing, tuple(k for k, _ in l.labels.values())      # how dark it is behind the sheets is laid on afterwards
        return self.width(), self.height(), self.devicePixelRatioF(), l.theme, round(l.up*2), l.morning, l.rtl, l.thing, l.dim, tuple(k for k, _ in l.labels.values())
    def prepare(self):
        """Draw the still picture if anything in it has changed. True if there is one to show."""
        if not self.ready or self.width() < 16 or self.height() < 16: return self.still is not None
        self.dress(); k = self.what()
        if k != self.seen:
            r = self.devicePixelRatioF()
            if self.painted:
                try:
                    w, h = round(self.width()*r), round(self.height()*r); i = self.look.thing[0] if self.look.thing else None; im = self.painted.scene(self.look, w, h, i); im.setDevicePixelRatio(r); down = self.painted.set_down(self.look, self.cat, w, h) if self.cat else None
                    self.painted.rest(); self.down = down; self.still = QtGui.QPixmap.fromImage(im); self.seen = k; self.made += 1; return True
                except Exception as why: Painted.give_up(why); return self.prepare()
            im = Stage.get().picture(self.eye, self.look, self.width()*r, self.height()*r, 4)
            if im is None: return self.still is not None
            im.setDevicePixelRatio(r); self.still = QtGui.QPixmap.fromImage(im); self.seen = k; self.made += 1
        return True
    # ---- where things are ----
    def spot(self, x, y, z, eye=None): return Stage.spot(eye or self.eye, x, y, z, self.width(), self.height())
    def box(self, x0, y0, x1, y1, z, eye=None): a, b = self.spot(x0, y1, z, eye), self.spot(x1, y0, z, eye); return QRectF(a[0], a[1], b[0]-a[0], b[1]-a[1])
    def niche_box(self, i):
        if self.painted: kx, ky = self.width()/WIDE, self.height()/HIGH; r = cell(i, self.rtl); return QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky)
        x, y = S.niche(i, self.rtl); return self.box(x-S.PX/2, y-S.FLOOR, x+S.PX/2, y+S.PY-S.FLOOR, .60, S.HOME)
    def desk_box(self): w, h = self.width(), self.height(); return QRectF(w*.40, h*.90, w*.20, h*.12)
    def low_boards(self):
        """Only when there is no 7": today's hadith, and the last one that was kept."""
        w, h = self.width(), self.height(); return {} if self.side else {k: QRectF(x, h*.905, w*.225, h*.080) for k, x in (('today', w*.012), ('kept', w*.763)) if k == 'today' or self.kept}
    def cards(self):
        """Where each sheet lies when a heading is spread out."""
        n = len(self.sayings.under(self.cat)) if self.cat else 0
        if not n: return []
        w, h = self.width(), self.height(); cols = {1: 1, 2: 2, 3: 3, 4: 2, 5: 3, 6: 3, 9: 3}.get(n, 4); rows = math.ceil(n/cols); x0, x1, y0, y1 = w*.285, w*.985, h*.035, h*.965; g = w*.012; cw = min((x1-x0-g*(cols-1))/cols, w*.34); ch = min((y1-y0-g*(rows-1))/rows, cw*1.30); out = []; top = y0+(y1-y0-ch*rows-g*(rows-1))/2
        for i in range(n):
            r, c = divmod(i, cols); k = min(cols, n-r*cols); left = x0+(x1-x0-cw*k-g*(k-1))/2; c = k-1-c if self.rtl else c; out.append(QRectF(left+c*(cw+g), top+r*(ch+g), cw, ch))
        if self.rtl: out = [QRectF(w-r.right(), r.y(), r.width(), r.height()) for r in out]; k = {}; out = [QRectF(w-r.right(), r.y(), r.width(), r.height()) for r in out]
        return out
    def desk_boards(self): w, h = self.width(), self.height(); return dict(head=QRectF(w*.018, h*.040, w*.250, h*.170), back=QRectF(w*.018, h*.885, w*.250, h*.080))
    def leaf_box(self): w, h = self.width(), self.height(); return QRectF(w*.022, h*.025, w*.956, h*.950)
    def foot(self, b=None):
        """Along the bottom of a sheet: back, the one before, the one after."""
        b = b or self.leaf_box(); w, h = b.width(), b.height(); y, bh = b.y()+h*.866, h*.078; k = w*.13; l, r = QRectF(b.x()+w*.030, y, k, bh), QRectF(b.right()-w*.030-k, y, k, bh)
        return dict(back=QRectF(b.x()+w*.37, y, w*.26, bh), before=r if self.rtl else l, after=l if self.rtl else r)
    # ---- paper ----
    def paper(self, q, b, line=True):
        c = PAPER[self.theme]; k = min(b.width(), b.height()); e = max(1.5, k*.010); q.setPen(QPen(QColor(c['edge']), e*1.5)); q.setBrush(QColor(c['back'])); r = b.adjusted(e, e, -e, -e); q.drawRoundedRect(r, k*.030, k*.030)
        if line: m = k*.030; q.setBrush(Qt.BrushStyle.NoBrush); q.setPen(QPen(QColor(c['line']), max(1., k*.004))); q.drawRoundedRect(r.adjusted(m, m, -m, -m), k*.018, k*.018)
        return c
    def ref(self, key): return self.sayings.items[key]['ref']
    def card_key(self, k): return 'card', k, self.theme, self.lang, self.face, self.arabic
    def leaf_key(self, k): return 'leaf', k, self.theme, self.lang, self.face, self.arabic, self.cat, self.width(), self.height()
    def _picture(self, w, h, paint):
        c = QColor(PAPER[self.theme]['back']); c.setAlpha(0); im = QtGui.QImage(int(w), int(h), QtGui.QImage.Format.Format_ARGB32); im.fill(c); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); paint(q, QRectF(0, 0, w, h)); q.end(); return im
    def card_picture(self, key):
        r = self.cards()[self.sayings.under(self.cat).index(key)] if self.cat and key in self.sayings.under(self.cat) else self.desk_box(); return self._picture(max(64, r.width()), max(48, r.height()), lambda q, b: self.card(q, b, key))
    def leaf_picture(self, key): b = self.leaf_box(); return self._picture(SHEET[0], SHEET[0]*b.height()/max(1, b.width()), lambda q, r: self.leaf(q, r, key))
    def label(self, cat):
        c = INK[self.theme]; f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(50); f.setWeight(QtGui.QFont.Weight.Bold); t = self.name(cat); w = min(500, max(300, int(QtGui.QFontMetricsF(f).horizontalAdvance(t))+56)); im = QtGui.QImage(w, 76, QtGui.QImage.Format.Format_ARGB32); e = QColor(c[0]); e.setAlpha(0); im.fill(e); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.setPen(QPen(QColor(c[1]), 3.5)); q.setBrush(QColor(c[0])); q.drawRoundedRect(QRectF(2, 2, w-4, 72), 14, 14); Pen(q, self.face, self.arabic, self.rtl).line(QRectF(16, 0, w-32, 74), t, 50, c[2]); q.end(); return im
    def card(self, q, b, key):
        """One sheet on the desk: what it is about, and the book it is in. The hadith itself is never shown in part. One with no title yet has only its book."""
        c = self.paper(q, b); p = Pen(q, self.face, self.arabic, self.rtl); w, h = b.width(), b.height(); t = self.words['titles'].get(key); foot = h*.15; k = min(w*.140, h*.175); y = b.bottom()-foot-h*.055; low = QRectF(b.x()+w*.07, y, w*.86, foot)
        p.text(QRectF(b.x()+w*.075, b.y()+h*.07, w*.85, y-b.y()-h*.10), t or self.ref(key), k, c['ink'], MID, least=int(max(13, k*.45)), rtl=self.rtl)
        if not t: return
        q.setPen(QPen(QColor(c['edge']), max(1.5, h*.005))); q.drawLine(QPointF(b.center().x()-w*.16, y), QPointF(b.center().x()+w*.16, y)); p.line(low, self.ref(key), min(w*.086, h*.085), c['soft'])
    def leaf(self, q, b, key):
        """One sheet, to be read: who passed it on, the saying, its meaning, and the book it is in."""
        c = self.paper(q, b); W = self.words; p = Pen(q, self.face, self.arabic, self.rtl); w, h = b.width(), b.height(); x, bw = b.x()+w*.045, w*.91; chain, saying = self.sayings.parts(key); text, lang = self.sayings.meaning(key, self.lang); y = b.y()+h*.045; top = AL.AlignHCenter | AL.AlignTop
        t = self.words['titles'].get(key) or (self.name(self.cat) if self.cat else self.name(self.sayings.heading(key))); row = self.row; p.line(QRectF(x, y, bw, h*.070), t, h*.046, c['soft']); n = f"{W['of'].format(a=row.index(key)+1, b=len(row))}" if len(row) > 1 else ''
        if n: p.line(QRectF(x, y, bw, h*.070), n, h*.030, c['faint'], AL.AlignLeft if self.rtl else AL.AlignRight)
        y += h*.080
        if chain: y += p.text(QRectF(x+bw*.04, y, bw*.92, h*.135), chain, h*.040, c['faint'], top, arabic=True, bold=False, least=int(h*.018))+h*.016
        end = b.y()+h*.855; ref = h*.050; both = end-ref-y; m = QtGui.QFontMetricsF(p.font(h*.040, bold=False)).boundingRect(QRectF(0, 0, bw*.94, 99999), Qt.TextFlag.TextWordWrap.value, text).height(); low = max(both*.24, min(both*.46, m*1.03)); a = both-low-h*.030
        p.text(QRectF(x, y, bw, a), saying, h*.140, c['ink'], MID, arabic=True, least=int(h*.030)); y += a+h*.012; q.setPen(QPen(QColor(c['edge']), max(1.5, h*.003))); q.drawLine(QPointF(b.center().x()-w*.20, y), QPointF(b.center().x()+w*.20, y)); y += h*.014
        p.text(QRectF(x+bw*.03, y, bw*.94, low), text, h*.040, c['ink'], MID, bold=False, least=int(h*.022), rtl=lang in RTL); p.line(QRectF(x, end-ref, bw, ref), self.ref(key), h*.030, c['soft'])
        i = row.index(key)
        for k, s in (('back', W['back'] if self.cat else W['cabinet']), ('before', W['before'] if i else ''), ('after', W['after'] if i+1 < len(row) else '')):
            if s: r = self.foot(b)[k]; q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['board'])); q.drawRoundedRect(r, r.height()*.2, r.height()*.2); p.line(r.adjusted(12, 0, -12, 0), s, r.height()*.44, c['on'])
    def board(self, q, r):
        back, rim, _ = INK[self.theme]; k = min(r.height(), 90); q.setPen(QPen(QColor(rim), max(2., k*.035))); q.setBrush(QColor(back)); q.drawRoundedRect(r, k*.17, k*.17)
    # ---- on the screen ----
    def showEvent(self, e): super().showEvent(e); self.flutter.start()
    def hideEvent(self, e): super().hideEvent(e); self.flutter.stop()
    def paintEvent(self, e):
        q = QtGui.QPainter(self)
        if not self.prepare(): q.fillRect(self.rect(), QColor({'colour': '#fdf8ec', 'light': '#ffffff'}.get(self.theme, '#000000'))); q.end(); return
        q.setClipRect(e.rect()); q.drawPixmap(0, 0, self.still)
        if self.painted:                                                              # the room grows dark behind the paper; what was taken does not
            if self.look.dim: q.fillRect(QRectF(self.rect()), QColor(0, 0, 0, round(255*.52*self.look.dim)))
            if self.cat and self.down: im, r = self.down; kx, ky = self.width()/WIDE, self.height()/HIGH; q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); q.drawImage(QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky), im)
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        if self.key: self.leaf(q, self.leaf_box(), self.key); q.end(); return
        if self.cat:
            p = Pen(q, self.face, self.arabic, self.rtl); W = self.words; ink = INK[self.theme][2]; b = self.desk_boards(); r = b['head']; h = r.height(); n = len(self.sayings.under(self.cat)); self.board(q, r); p.line(QRectF(r.x()+14, r.y()+h*.10, r.width()-28, h*.48), self.name(self.cat), h*.34, ink); p.line(QRectF(r.x()+14, r.y()+h*.56, r.width()-28, h*.34), W['one'] if n == 1 else W['sheets'].format(n=n), h*.20, '#f0cf7a' if self.theme in ('colour', 'night') else ink); self.board(q, b['back']); p.line(b['back'].adjusted(12, 0, -12, 0), W['cabinet'], b['back'].height()*.40, ink)
            for k, r in zip(self.sayings.under(self.cat), self.cards()): self.card(q, r, k)
            q.end(); return
        for k, r in self.low_boards().items(): p = Pen(q, self.face, self.arabic, self.rtl); self.board(q, r); p.line(r.adjusted(16, 0, -16, 0), self.words[k if k == 'today' else 'mine'], r.height()*.36, INK[self.theme][2])
        q.end()
    def hit(self, point):
        """What is under a finger: ('heading', name), ('open', key), ('back',), ('turn', 1 or -1) or None."""
        p = QPointF(point)
        if self.key:
            f = next((k for k, r in self.foot().items() if r.adjusted(-8, -10, 8, 14).contains(p)), None); return ('back',) if f == 'back' or not self.leaf_box().contains(p) else ('turn', 1) if f == 'after' else ('turn', -1) if f == 'before' else None
        if self.cat:
            for k, r in zip(self.sayings.under(self.cat), self.cards()):
                if r.contains(p): return 'open', k
            return ('back',) if self.desk_boards()['back'].adjusted(-8, -12, 8, 12).contains(p) else None
        for k, r in self.low_boards().items():
            if r.adjusted(-8, -10, 8, 14).contains(p): return 'open', self.today if k == 'today' else self.kept[0]
        return next((('heading', c) for i, c in enumerate(HEADINGS) if self.niche_box(i).contains(p)), None)
    def mousePressEvent(self, e):
        h = self.hit(e.position())
        if h is None: return
        if h[0] == 'heading': self.open_heading(h[1])
        elif h[0] == 'open': self.open(h[1])
        elif h[0] == 'turn': self.turn(h[1])
        else: self.go_back()
