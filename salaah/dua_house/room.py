"""The house of du'as: every kind of du'a waits where you say it. Touch a place and you go in; its du'as lie beside it as cards; open one and its words light up as they are said.

An ordinary widget showing one still picture, drawn again only when something in it has changed. The words are laid on top.
Three places: the street, seen in three parts, with < and > (or a swipe) from one to the next; one place in it, with its cards; and one du'a, as big as the screen.
This screen is for choosing. The du'a for now, the ones you keep and the last one you opened are on the 7", see panel.py.
"""
import copy, datetime, json, math, os, time
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from . import stage as S
from .stage import Stage, Look
from .glide import Glide
from .places import KINDS, PLACES, STOP, STOPS, TAPS
from .duas import moment
from .voice import Voice
from . import painted as P
from .painted import Painted, Move
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
RTL = ('ar', 'ur')
INK = dict(colour=('#1d4f4b', '#e2b04f', '#fffaf0'), light=('#ffffff', '#000000', '#000000'), dark=('#000000', '#ffffff', '#ffffff'))      # a board, its edge, its words
INK['night'] = INK['colour']
PAPER = dict(colour=dict(back='#fffaf0', edge='#d9b46a', line='#266864', ink='#20463f', soft='#7a5a20', faint='#8a7a5c', board='#266864', on='#fdf8ec', go='#1e9e57', goon='#ffffff', stop='#a4563e', said='#a4563e', yours='#1a7f49', pale='#f3e6c6'),
             light=dict(back='#ffffff', edge='#000000', line='#000000', ink='#000000', soft='#333333', faint='#555555', board='#ffffff', on='#000000', go='#000000', goon='#ffffff', stop='#c0392b', said='#c0392b', yours='#00695c', pale='#eeeeee'),
             dark=dict(back='#0c0c0c', edge='#ffffff', line='#ffffff', ink='#ffffff', soft='#dddddd', faint='#bbbbbb', board='#000000', on='#ffffff', go='#ffffff', goon='#000000', stop='#ff5a47', said='#ff5a47', yours='#6fe3a5', pale='#262626'))
PAPER['night'] = dict(PAPER['colour'], back='#14100b', edge='#8a6a3a', line='#8a6a3a', ink='#f1e2c6', soft='#bfae92', faint='#8a7a5c', board='#1d4541', stop='#a4563e', said='#ff7a5a', yours='#6fc58e', pale='#262019')
WIDE = 1836.                            # a du'a is laid out on a sheet this wide, whatever the size of the screen, so that its lines always break in the same places
SHEET = 1500                            # how wide it is painted, to be laid on the paper while it moves
LEAD = 1.92                             # from one line of the Arabic to the next, against the size of the letters
GROW = 1.15                             # the word that is being said is this much bigger
REPEATS = (1, 3, 10)
MOST = 5                                # how many can be kept
SWIPE, STILL = 90, 40                   # how far a finger must go to be a swipe, and how far it may slip and still be a touch, on a screen 1920 wide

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
        if w > box.width(): f = self.font(px*.975*box.width()/w, arabic, bold); w = QtGui.QFontMetricsF(f).horizontalAdvance(text)
        self.q.setFont(f); self.q.setPen(QColor(colour)); o = QtGui.QTextOption(align | AL.AlignVCenter); o.setWrapMode(QtGui.QTextOption.WrapMode.NoWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if arabic or self.rtl else Qt.LayoutDirection.LeftToRight)
        if (arabic or self.rtl) and align in (AL.AlignLeft, AL.AlignRight): o.setAlignment((AL.AlignRight if align == AL.AlignLeft else AL.AlignLeft) | AL.AlignVCenter)      # in a line that runs from the right, Qt takes left to mean its beginning
        self.q.drawText(box, text, o); return w

    def text(self, box, text, px, colour, align=MID, arabic=False, bold=True, least=13, rtl=None, spare=1.):
        """Several lines, made smaller until they fit. Returns the height they took. If they do not fit even at the smallest, the end is left out, with dots."""
        rtl = (arabic or self.rtl) if rtl is None else rtl; W = Qt.TextFlag.TextWordWrap.value; big = QRectF(0, 0, box.width(), 99999); px = int(px)
        while True:
            f = self.font(px, arabic, bold); m = QtGui.QFontMetricsF(f); h = m.boundingRect(big, W, text).height()*spare
            if h <= box.height() or px <= least: break
            px = max(least, int(px*max(.72, min(.97, math.sqrt(box.height()/h)))))
        while h > box.height()+1 and ' ' in text:
            text = text[:max(1, int(len(text)*min(.96, box.height()/h)))].rsplit(' ', 1)[0].rstrip(' ,.;:')+'…'; h = m.boundingRect(big, W, text).height()*spare
        if (arabic or rtl) and align & AL.AlignLeft: align = (align & ~AL.AlignLeft) | AL.AlignLeft
        o = QtGui.QTextOption(align); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); self.q.setFont(f); self.q.setPen(QColor(colour)); self.q.drawText(box, text, o); return min(h, box.height())

class Lines:
    """The words of a du'a, each with its own place, as big as they fit in a box. Every word is drawn by itself, so that one of them can be lit."""
    def __init__(self, words, box, family, most, least=30):
        self.words = words; lo, hi = least, int(most)
        while lo < hi:                                                       # the biggest that fits
            mid = (lo+hi+1)//2
            if self.lay(box, family, mid) <= box.height(): lo = mid
            else: hi = mid-1
        self.high = self.lay(box, family, lo)
    def lay(self, box, family, px):
        f = QtGui.QFont(family) if family else QtGui.QFont(); f.setPixelSize(px); f.setWeight(QtGui.QFont.Weight.Bold); m = QtGui.QFontMetricsF(f); gap = max(m.horizontalAdvance(' '), px*.32); wide = [m.horizontalAdvance(w) for w in self.words]; most = box.width()-px*.3
        def broken(limit):
            rows = [[]]; x = 0.
            for i, w in enumerate(wide):
                if rows[-1] and x+gap+w > limit: rows.append([]); x = 0.
                x += w+(gap if rows[-1] else 0.); rows[-1].append(i)
            return rows
        rows = broken(most); n = len(rows); a, b = max(wide), most
        if a > most: return 1e9
        for _ in range(12):                                                  # as few lines, but as even as they go
            c = (a+b)/2
            if len(broken(c)) <= n: b = c
            else: a = c
        rows = broken(b); high = px*LEAD; self.px, self.font = px, f; self.big = QtGui.QFont(f); self.big.setPixelSize(round(px*GROW)); self.at = [None]*len(wide); own = [m.tightBoundingRect(w) for w in self.words]; top = min(own[i].top()+r*high for r, row in enumerate(rows) for i in row); low = max(own[i].bottom()+r*high for r, row in enumerate(rows) for i in row); base = box.center().y()-(top+low)/2
        for r, row in enumerate(rows):
            x = box.center().x()+(sum(wide[i] for i in row)+gap*(len(row)-1))/2
            for i in row: x -= wide[i]; y = base+r*high; self.at[i] = QRectF(x, y, wide[i], 0), y, own[i].translated(x, y); x -= gap
        return low-top+px*.10
    def around(self, i):
        """What must be painted again when this word lights up or goes out: all of its ink, when it is big."""
        r = self.at[i][2]; e = r.width()*(GROW-1)/2+self.px*.14; d = r.height()*(GROW-1)+self.px*.14; return r.adjusted(-e, -d, e, d)
    def paint(self, q, ink, lit=-1, colour=None, only=None):
        q.setLayoutDirection(Qt.LayoutDirection.RightToLeft); q.setFont(self.font); q.setPen(QColor(ink))
        for i, (r, y, _) in enumerate(self.at):
            if i != lit and (only is None or only.intersects(self.around(i))): q.drawText(QPointF(r.x(), y), self.words[i])
        if 0 <= lit < len(self.at): r, y, _ = self.at[lit]; q.setFont(self.big); q.setPen(QColor(colour)); q.drawText(QPointF(r.center().x()-QtGui.QFontMetricsF(self.big).horizontalAdvance(self.words[lit])/2, y+self.px*(GROW-1)*.30), self.words[lit])
        q.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

def arabic(p, r, text, px, colour):
    """One line of Arabic in the middle of a box, made smaller if any of it, down to the lowest vowel, would be outside. Placed by hand: Qt trims the marks off a line that is taller than its box."""
    f = p.font(px, True); m = QtGui.QFontMetricsF(f); b = m.tightBoundingRect(text); k = min(1., r.width()/max(1., m.horizontalAdvance(text)), r.height()/max(1., b.height()))
    if k < 1: f = p.font(px*k, True); m = QtGui.QFontMetricsF(f); b = m.tightBoundingRect(text)
    q = p.q; q.setFont(f); q.setPen(QColor(colour)); q.setLayoutDirection(Qt.LayoutDirection.RightToLeft); q.drawText(QPointF(r.center().x()-m.horizontalAdvance(text)/2, r.center().y()-b.center().y()), text); q.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
def play_mark(q, r, back, ink, stop=False):
    """A round button with a play mark, or a stop mark."""
    q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(back)); q.drawEllipse(r); mark(q, r, ink, stop)
def mark(q, r, ink, stop=False):
    k = min(r.width(), r.height())*.25; c = r.center(); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(ink)); q.drawRoundedRect(QRectF(c.x()-k*.85, c.y()-k*.85, k*1.7, k*1.7), k*.2, k*.2) if stop else q.drawPolygon(QtGui.QPolygonF([QPointF(c.x()-k*.72, c.y()-k*1.05), QPointF(c.x()+k*1.12, c.y()), QPointF(c.x()-k*.72, c.y()+k*1.05)]))

class DuaHouse(QtWidgets.QWidget):
    looked = Signal(object)             # the place you have gone to, or None: for the 7"
    read = Signal(object)               # the du'a that is open, by its key, or None
    changed = Signal()                  # how many times to repeat, which du'as are for now, which are kept, or which was opened last: save what dump() gives
    left = Signal()                     # Close was tapped
    own_sky = True
    paintings = True                    # False: the 3D street, as it was before 3.51

    def __init__(self, duas, player=None, lang='en', theme='colour', font='', arabic_font='', names=None, titles=None, repeat=1, arabic_only=False, close=True, saved=None, side=True, parent=None):
        """duas: see duas.py. player: what says them, see voice.py; None: the words light up in silence. names: the app's own names for the kinds, in the user's language: {'sleep': 'Sleep', ...}.
        titles: the app's own titles for the du'as in the user's language, if it has any: {key: title}. close: whether there is a Close button on the street.
        saved: what dump() gave last time. side: whether there is a 7" with the Panel on it; if not, the du'a for now lies on the road."""
        super().__init__(parent); self.duas = duas; self._theme = theme; self.arabic = arabic_font; self.names = names or {}; self.titles = titles or {}; self.repeat = repeat if repeat in REPEATS else 1; self.arabic_only = arabic_only; self.close_button = close; self.look = Look(); self.kind = self.key = None; self.now_kind = 'morning'; self.came = self.stop = STOP['morning']; self.finger = None; self.side = side; saved = saved if isinstance(saved, dict) else {}; real = lambda k: isinstance(k, str) and k in duas.items; l = saved.get('kept'); self.kept = [k for k in dict.fromkeys(filter(real, l if isinstance(l, list) else ()))][:MOST]; self.last = saved.get('last') if real(saved.get('last')) else None; self.day = None; self.still = None; self.seen = None; self.made = 0; self.glide = None; self.lines = None; self.want = None; self.hushed = False; self.shown = -1; self.voice = Voice(player, self); self.voice.word.connect(self._lit); self.voice.changed.connect(self._foot); self.set_language(lang, font)
        self.pulse = QtCore.QTimer(self); self.pulse.setInterval(100); self.pulse.timeout.connect(lambda: self.update(self.state_box().adjusted(-4, -4, 4, 4).toAlignedRect())); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_sky(True, .5)
    # ---- what the app calls ----
    @property
    def ready(self): return Stage.get() is not None and bool(self.duas.items)
    def set_language(self, lang, font='', names=None, titles=None): self.lang = lang; self.words = load_words(lang); self.names = names or self.names; self.titles = self.titles if titles is None else titles; self.rtl = lang in RTL; self.face = font; self.lines = None; self.update()
    def set_sky(self, sun_up, through): self.look.up, m = height_of_sun(sun_up, through); self.look.morning = 1. if m else 0.; self.look.body = ('sun' if sun_up else 'moon', max(0., min(1., through))); self.update()
    def set_times(self, hour, times):
        """Which du'as are for now. hour, and the day's times, in hours after midnight: see duas.moment."""
        k = moment(hour, times)
        if k != self.now_kind: self.now_kind = k; self.changed.emit(); self.update()
    def follow_theme(self): self.lines = None; self.update(); self.changed.emit()
    def hush(self, on=True):
        """The azaan, or anything else that nothing may sound over. It stops at once, and nothing begins until hush(False)."""
        self.hushed = on; self.want = None
        if on: self.voice.stop()
        self.changed.emit(); self.update()
    def go_back(self):
        """For the ring button and the Back button. One place back; False if you are in the street already."""
        if self.key is not None: self.lay_down(); return True
        if self.kind is not None: self.go_out(); return True
        return False
    def to_the_street(self):
        """As it is when you first come in: before the part of the street where the du'a for now belongs."""
        self.hurry(); self.voice.stop(); self.kind = self.key = None; self.stop = STOP[self.now_kind]; self.tell()
    def keep(self, key):
        """Keep this one, the newest first. When there are five already, the one kept longest makes room."""
        if key in self.duas.items: self.kept = ([key]+[k for k in self.kept if k != key])[:MOST]; self.changed.emit(); self.update()
    def let_go(self, key):
        if key in self.kept: self.kept.remove(key); self.changed.emit(); self.update()
    def remember(self, key):
        if key != self.last: self.last = key; self.changed.emit()
    def dump(self): return dict(kept=list(self.kept), last=self.last)
    def next(self): return self.along(1) if self.kind is None and self.key is None else self.turn(1)
    def before(self): return self.along(-1) if self.kind is None and self.key is None else self.turn(-1)
    def along(self, by): return self.walk(self.stop+by)
    def set_repeat(self, n): self.repeat = n if n in REPEATS else 1; self.changed.emit(); self.update()
    def listen(self, turns=False):
        """Say the one that is open; or stop, if it is being said."""
        v = self.voice
        if v.busy and v.mine == turns: return v.stop()
        if self.key is None or self.hushed: return
        d = self.duas; v.start(d.sound(self.key), d.times(self.key), d.seconds(self.key), self.repeat, turns)
    def middle(self):
        """For the ring's middle button: say it, or stop."""
        if self.key is None: return False
        v = self.voice; v.stop() if v.busy else self.listen(); return True
    def tell(self): self.lines = None; self.looked.emit(self.kind); self.read.emit(self.key); self.update()
    # ---- getting about ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in INK else 'colour'
    def name(self, kind): return self.names.get(kind) or self.words['names'][kind]
    def title(self, key): return self.titles.get(key) or self.duas.title(key)
    def ref(self, key): t = self.duas.ref(key); return self.words['quran'].format(ref=t) if t[:1].isdigit() else t
    @property
    def now(self): return self.duas.for_now(self.now_kind, self.day)
    @property
    def row(self):
        """The du'as beside the one that is open."""
        l = self.duas.under(self.kind or self.now_kind); l = l if self.kind or self.now in l else [self.key]; return l if self.key in l or self.key is None else [self.key]
    @property
    def eye(self): return S.at(self.kind, self.rtl) if self.kind else S.HOMES[self.stop]
    @property
    def painted(self):
        """Harry's paintings, where they are there and the theme has colours; None: the 3D street."""
        return Painted.get() if self.paintings and self.theme in ('colour', 'night') else None
    def _move(self, kind, secs, melt, still, area, look, **k):
        """The same as _go, of the paintings."""
        m = Move(self, kind, look, **k); self._go(kind, secs, lambda t: (m.at(t), look), melt, still, area, m)
    def lying(self, kind, but=None):
        """The cards beside a place, for Move. Painted now, for they are sized by the place that is open."""
        l = [(k, r) for k, r in zip(self.duas.under(kind), self.cards(kind)) if k != but] if kind and self.painted else []; ims = [self.card_picture(k, r) for k, r in l]; return [(self.card_key(k), lambda im=im: im, r) for (k, r), im in zip(l, ims)]
    def hurry(self):
        if self.glide and self.glide.running: self.glide.stop()
    def _go(self, kind, secs, where, melt, still, area, painted=None):
        """Play it over whatever page is up now."""
        if still is None: return self._landed()
        top = self.window()
        if self.glide is None or self.glide.parentWidget() is not top: self.glide = Glide(top); self.glide.finished.connect(self._landed)
        want, self.want = self.want, None; self.glide.start(dict(kind=kind, secs=secs, where=where, melt=melt, still=still, area=area, ready=lambda: self.isVisible() and self.prepare(), drop=painted and painted.drop)); self.want = want
        st = Stage.get() if painted and self.glide.running else None
        if st:                                                                        # paint what it is made of before it sets off: by now the old page is covering the new one
            try: st.current(); painted.hold(st); self.glide.asked = time.monotonic()
            except Exception as why: Painted.give_up(why); self.seen = None; painted.drop(); self.glide.stop(); self.update(); return
        if not self.glide.running: self._landed()
    def _landed(self):
        """It has stopped moving. If the play mark on a card was what was touched, say it now."""
        k, self.want = self.want, None
        if k is not None and k == self.key and self.isVisible(): self.listen()
    def ahead(self, look, sheets=()):
        """Have the words ready before anything moves, so that there is no hitch on the way. By now the old page is covering the new one, so the wait cannot be seen."""
        st = Stage.get()
        if st is None or not (self.glide and self.glide.running): return
        try: st.current(); [st.word(*it) for it in look.labels.values()]; [st.page(k, p) if big else st.word(k, p) for k, p, _, _, _, big in sheets]; self.glide.asked = time.monotonic()      # the wait for its window is counted from now
        except Exception as why: Stage.give_up(why)
    def _before(self): return (self.grab(), QtCore.QRect(self.mapTo(self.window(), QtCore.QPoint(0, 0)), self.size())) if self.ready and self.isVisible() else (None, None)
    def _from(self):
        """What it looked like before the page changed, to begin a glide from."""
        want = self.want; self.hurry(); self.want = want; self.voice.stop(); self.dress(); return copy.copy(self.look), *self._before()
    def hover(self, eye, box, d=1.5):
        """Where a sheet must hang in the house to lie exactly over this box of the page: its middle, and its size."""
        w, h = max(1, self.width()), max(1, self.height()); a, b, c = (S.beyond(eye, *p, w, h, d) for p in ((box.x(), box.y()), (box.right(), box.bottom()), (box.right(), box.y()))); return tuple((p+q)/2 for p, q in zip(a, b)), (math.dist(a, c), math.dist(c, b))
    def dealt(self, kind, eye, but=None): return [(self.card_key(k), lambda k=k: self.card_picture(k), *self.hover(eye, r, 1.5-.006*i), 1., False) for i, (k, r) in enumerate(zip(self.duas.under(kind), self.cards(kind))) if k != but]
    def fly(self, look, a, b, out=None, into=None):
        """From one place to stand to another. The cards of the place you leave (out) go back into it, and those of the place you come to (into) come out of it."""
        look.stop = self.came; A, B = (S.at(k, self.rtl) if k else S.HOMES[self.came] for k in (a, b)); old = self.dealt(a, A) if a else []; new = self.dealt(b, B) if b else []; far = 6.5 if a and b else 0.
        def deck(cards, kind, u):
            x, y, z = PLACES[kind]['look']; l = []; n = len(cards)
            for i, (k, p, at, size, _, big) in enumerate(cards):
                v = S.ease(u*1.5-.5*i/max(1, n-1))
                if v > .01: src = tuple(q+(r-q)*.55 for q, r in zip(at, (x, y, z))); l.append((k, p, tuple(r+(q-r)*v for q, r in zip(at, src)), tuple(s*(.10+.90*v) for s in size), min(1., v*3), big))
            return l
        def where(t):
            e = S.between(A, B, t); e.z += far*math.sin(math.pi*S.ease(t)); look.named = (1.-S.ease(t/.45) if not a else S.ease((t-.6)/.4) if not b else 0.); look.at = b or a; look.sheets = (deck(old, a, 1-t/.30) if old and t < .30 else [])+(deck(new, b, (t-.58)/.42) if new and t > .58 else []); return e, look
        return where, [*old, *new]
    def go_in(self, kind):
        """A place was touched."""
        if kind == self.kind and self.key is None or not self.duas.under(kind): return
        was = self.kind; self.want = None; look, still, area = self._from(); out = self.lying(was); self.came, self.stop = self.stop, STOP[kind]; self.kind = kind; self.key = None; self.tell(); look.dim = 0.
        if self.painted: return self._move('in', 1.9 if was else 1.6, .2, still, area, look, a=was or self.came, b=kind, out=out, into=self.lying(kind))
        where, sheets = self.fly(look, was, kind); self._go('in', 1.9 if was else 1.6, where, .2, still, area); self.ahead(look, sheets)
    def walk(self, stop):
        """Along the street, to another of its three parts. False if there is none, or you are not in the street."""
        if self.kind or self.key or stop == self.stop or not 0 <= stop < len(STOPS): return False
        self.want = None; look, still, area = self._from(); old = self.stop; a, b = S.HOMES[old], S.HOMES[stop]; self.stop = stop; self.tell()
        if self.painted: self._move('along', 1.1, .15, still, area, look, a=old, b=stop); return True
        def where(t): look.stop, look.named = (old, 1-S.ease(t/.30)) if t < .5 else (stop, S.ease((t-.70)/.30)); return S.between(a, b, t, 1.), look
        self._go('along', 1.1, where, .15, still, area); self.ahead(look); return True
    def go_out(self):
        was = self.kind; self.came = self.stop = STOP[was]; self.want = None; look, still, area = self._from(); out = self.lying(was); self.kind = self.key = None; self.tell(); look.dim = 0.
        if self.painted: return self._move('in', 1.2, .2, still, area, look, a=was, b=self.stop, out=out)
        where, sheets = self.fly(look, was, None); self._go('in', 1.2, where, .2, still, area); self.ahead(look, sheets)
    def grow(self, look, key, box, eye, closing=False):
        """A card comes from its place to where it can be read; or goes back."""
        a, sa = self.hover(eye, box, 1.4); b, sb = self.hover(eye, self.leaf_box(), 1.2); small = self.card_key(key), lambda: self.card_picture(key); large = self.leaf_key(key), lambda: self.leaf_picture(key); rest = list(look.sheets); dim = look.dim
        def where(t):
            u = S.ease(1-t if closing else t); at = tuple(p+(q-p)*u for p, q in zip(a, b)); size = tuple(p+(q-p)*u for p, q in zip(sa, sb)); k = S.ease((u-.01)/.12); look.dim = dim+(1-dim)*u; f = 1-S.ease((u-.55)/.35); look.sheets = [(*c[:4], f, c[5]) for c in rest if f > 0]+[(*small, at, size, 1., False)]*(k < 1)+[(*large, tuple(p+(q-p)*.004 for p, q in zip(at, (eye.x, eye.y, eye.z))), size, k, True)]*(k > 0); return eye, look
        return where, [*rest, (*small, a, sa, 1., False), (*large, b, sb, 1., True)]
    def place_of(self, key): l = self.duas.under(self.kind) if self.kind else (); return self.cards()[l.index(key)] if key in l else self.near_box()
    def open(self, key, say=False):
        """Read this one; and say it, if its play mark was touched. One you keep can be opened over any place, and Back brings you there again."""
        if key not in self.duas.items: return
        if key == self.key: return self.listen() if say and not self.voice.busy else None
        self.want = key if say else None
        if self.key is not None and key in self.row: return self.turn(self.row.index(key)-self.row.index(self.key))
        look, still, area = self._from(); eye = self.eye; box = self.place_of(key); look.sheets = self.dealt(self.kind, eye, key) if self.kind else []; lying = self.lying(self.kind, key); self.key = key; self.remember(key); self.tell()
        if self.painted: return self._sheet(key, .60, still, area, look, box, lying)
        where, sheets = self.grow(look, key, box, eye); self._go('sheet', .60, where, .15, still, area); self.ahead(look, sheets)
    def _sheet(self, key, secs, still, area, look, box, lying, closing=False, leaf=None): self._move('sheet', secs, .15, still, area, look, a=self.kind or self.stop, out=lying, one=(self.card_key(key), lambda: self.card_picture(key), box), leafs=[(self.leaf_key(key), lambda: leaf or self.leaf_picture(key))], back_=closing)
    def lay_down(self):
        """The du'a goes back to where it came from."""
        key = self.key; self.want = None; look, still, area = self._from(); eye = self.eye; look.sheets = self.dealt(self.kind, eye, key) if self.kind else []; look.dim = 0.; lying = self.lying(self.kind, key); leaf = self.leaf_picture(key) if self.painted else None; self.key = None; self.tell()
        if self.painted: return self._sheet(key, .50, still, area, look, self.place_of(key), lying, True, leaf)
        where, sheets = self.grow(look, key, self.place_of(key), eye, True); self._go('sheet', .50, where, .15, still, area); self.ahead(look, sheets)
    def turn(self, by):
        """The du'a beside this one. False if there is none."""
        if self.key is None: return False
        row = self.row; i = row.index(self.key)+by
        if not by or not 0 <= i < len(row): return False
        if self.want != row[i]: self.want = None
        old, new = self.key, row[i]; look, still, area = self._from(); eye = self.eye; look.sheets = (); self.key = new; self.remember(new); self.tell()
        if self.painted: self._move('turn', .45, .10, still, area, look, a=self.kind or self.stop, leafs=[(self.leaf_key(k), lambda k=k: self.leaf_picture(k)) for k in (old, new)], way=(1 if by > 0 else -1)*(-1 if self.rtl else 1)); return True
        (x, y, z), size = self.hover(eye, self.leaf_box(), 1.2); s = (1 if by > 0 else -1)*(-1 if self.rtl else 1); far = size[0]*1.12; c, n = math.cos(eye.yaw), math.sin(eye.yaw); A, B = ((self.leaf_key(k), lambda k=k: self.leaf_picture(k)) for k in (old, new))
        def where(t): u = S.ease(t); p, r = s*far*(1-u), -s*far*u; look.sheets = [(*B, (x+c*p, y, z-n*p), size, 1., True), (*A, (x+c*r, y, z-n*r), size, 1., True)]; return eye, look
        self._go('turn', .45, where, .10, still, area); self.ahead(look, [(*A, None, None, 1., True), (*B, None, None, 1., True)]); return True
    # ---- the still picture ----
    def dress(self):
        l = self.look; t = l.theme = self.theme; l.rtl = self.rtl; l.at = self.kind; l.stop = self.stop; l.dim = 1. if self.key else 0.; l.sheets = (); l.low = not self.side; l.named = 0. if self.kind else 1.; l.labels = {c: (('label', c, t, self.face, self.name(c)), lambda c=c: self.label(c)) for c in KINDS}
    def what(self):
        l = self.look
        if self.painted: return self.width(), self.height(), self.devicePixelRatioF(), 'painted', round(l.up*2), l.morning, l.body[0], round(l.body[1]*60), l.rtl and l.at, l.at, None if l.at else (self.stop, l.low, tuple(k for k, _ in l.labels.values()))      # how dark it is behind a du'a is laid on afterwards
        return self.width(), self.height(), self.devicePixelRatioF(), l.theme, round(l.up*2), l.morning, l.body[0], round(l.body[1]*60), l.rtl, l.at, None if l.at else self.stop, l.dim, l.named and tuple(k for k, _ in l.labels.values())
    def prepare(self):
        """Draw the still picture if anything in it has changed. True if there is one to show."""
        if not self.ready or self.width() < 16 or self.height() < 16: return self.still is not None
        self.dress(); k = self.what()
        if k != self.seen:
            r = self.devicePixelRatioF()
            if self.painted:
                try: im = self.painted.scene(self.look, round(self.width()*r), round(self.height()*r), self.kind, self.stop); im.setDevicePixelRatio(r); self.still = QtGui.QPixmap.fromImage(im); self.seen = k; self.made += 1; return True
                except Exception as why: Painted.give_up(why); return self.prepare()
            im = Stage.get().picture(self.eye, self.look, self.width()*r, self.height()*r, 4)
            if im is None: return self.still is not None
            im.setDevicePixelRatio(r); self.still = QtGui.QPixmap.fromImage(im); self.seen = k; self.made += 1
        return True
    # ---- where things are ----
    def spot(self, x, y, z): return Stage.spot(S.HOMES[self.stop], x, y, z, self.width(), self.height())
    def of_page(self, r): kx, ky = self.width()/P.W, self.height()/P.H; return QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky)
    def tap_box(self, kind):
        if self.painted: return self.of_page(P.across(P.home(self.stop), P.TAP[kind]).intersected(P.FULL))
        x0, y0, x1, y1, z = PLACES[kind]['tap']; a, b = self.spot(x0, y1, z), self.spot(x1, y0, z); return QRectF(a[0], a[1], b[0]-a[0], b[1]-a[1])
    def label_box(self, kind):
        """Where the name of a place is, on the street."""
        if self.painted: return self.of_page(P.name_box(kind, self.label_wide(kind)/76, not self.side))
        (x, y, z), high = S.name_at(kind); w = high*self.label_wide(kind)/76; a, b = self.spot(x-w/2, y+high/2, z), self.spot(x+w/2, y-high/2, z); return QRectF(a[0], a[1], b[0]-a[0], b[1]-a[1])
    def near_box(self):
        """Where a du'a that has no card here comes from: below the screen, where the 7" is."""
        w, h = self.width(), self.height(); return QRectF(w*.34, h*.90, w*.32, h*.15)
    def arrows(self):
        """{which way: its board}. A way with nothing at its end is left out. The street does not turn round in Arabic and Urdu, so left is always left."""
        w, h = self.width(), self.height(); bw, bh = w*.040, h*.215; y = h*.30; return {n: QRectF(w-w*.004-bw if n > 0 else w*.004, y, bw, bh) for n in (-1, 1) if 0 <= self.stop+n < len(STOPS)}
    def dots(self):
        w, h = self.width(), self.height(); d = h*.017; return [QRectF(w/2+(i-1)*d*2.2-d/2, h*.971-d/2, d, d) for i in range(len(STOPS))]
    def now_box(self): w, h = self.width(), self.height(); return QRectF(w*(.27 if self.rtl else .22), h*.898, w*.52, h*.092)
    def close_box(self): w, h = self.width(), self.height(); k = QRectF(w*.905, h*.022, w*.082, h*.056); return QRectF(w-k.right(), k.y(), k.width(), k.height()) if self.rtl else k
    def cards(self, kind=None):
        """Where each card lies, beside the place."""
        n = len(self.duas.under(kind or self.kind)) if kind or self.kind else 0
        if not n: return []
        w, h = self.width(), self.height(); cols = 1 if n <= 4 else 2; rows = math.ceil(n/cols); x0, x1, y0, y1 = w*.445, w*.985, h*.030, h*.970; g = w*.011; cw = (x1-x0-g*(cols-1))/cols; ch = min((y1-y0-g*(rows-1))/rows, h*.270); top = y0+(y1-y0-ch*rows-g*(rows-1))/2; out = [QRectF(x0+(i % cols)*(cw+g), top+(i//cols)*(ch+g), cw, ch) for i in range(n)]
        return [QRectF(w-r.right(), r.y(), r.width(), r.height()) for r in out] if self.rtl else out
    @staticmethod
    def narrow(r): return r.width() < r.height()*3
    def card_play(self, r): h = r.height(); n = self.narrow(r); k = h*(.36 if n else .46); m = h*(.06 if n else .10); return QRectF(r.right()-k-m if self.rtl else r.x()+m, r.y()+m if n else r.center().y()-k/2, k, k)
    def now_play(self): r = self.now_box(); k = r.height()*.76; m = (r.height()-k)/2; return QRectF(r.right()-k-m if self.rtl else r.x()+m, r.y()+m, k, k)
    def boards(self):
        w, h = self.width(), self.height(); b = dict(head=QRectF(w*.018, h*.030, w*.270, h*.150), back=QRectF(w*.018, h*.890, w*.270, h*.080)); return {k: QRectF(w-r.right(), r.y(), r.width(), r.height()) for k, r in b.items()} if self.rtl else b
    def leaf_box(self): w, h = self.width(), self.height(); return QRectF(w*.022, h*.025, w*.956, h*.950)
    # ---- a du'a, laid out on a sheet WIDE across ----
    @property
    def tall(self): b = self.leaf_box(); return WIDE*b.height()/max(1., b.width())
    def on_page(self, r): b = self.leaf_box(); k = b.width()/WIDE; return QRectF(b.x()+r.x()*k, b.y()+r.y()*k, r.width()*k, r.height()*k)
    def state_box(self): r = QRectF(WIDE/2-200, 112, 400, 54); return self.on_page(r)
    def foot(self):
        """Along the bottom: the one before, back, listen, listen and say, how many times, the one after."""
        H = self.tall; y, h = H-126, 92; g = 16; wide = dict(before=200, back=230, listen=340, turns=430, repeat=0, after=200); left = WIDE-2*46-g*5-sum(wide.values()); wide['repeat'] = left; x = 46.; out = {}
        for k, w in wide.items(): out[k] = QRectF(WIDE-x-w if self.rtl else x, y, w, h); x += w+g
        return out
    def leaf_parts(self, key):
        """Where the Arabic, the meaning and the book go. The meaning is given what it needs, up to a point, and the Arabic has all the rest."""
        H = self.tall; top, end = 176., H-146; text, lang = self.duas.meaning(key, self.lang); ref = 46.
        if self.arabic_only or not text: return QRectF(60, top, WIDE-120, end-ref-10-top), None, QRectF(80, end-ref, WIDE-160, ref)
        f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(44); f.setWeight(QtGui.QFont.Weight.Medium); need = QtGui.QFontMetricsF(f).boundingRect(QRectF(0, 0, WIDE-260, 99999), Qt.TextFlag.TextWordWrap.value, text).height()*(1.25 if lang in RTL else 1.04); low = max(66., min((end-ref-top)*.40, need)); return QRectF(60, top, WIDE-120, end-ref-low-34-top), QRectF(130, end-ref-low-6, WIDE-260, low), QRectF(80, end-ref, WIDE-160, ref)
    def lay_lines(self, key):
        k = key, self.arabic, self.tall, self.lang, self.arabic_only, self.face
        if self.lines is None or self.lines[0] != k: self.lines = k, Lines(self.duas.words(key), self.leaf_parts(key)[0], self.arabic, 168)
        return self.lines[1]
    # ---- paper ----
    def paper(self, q, b, k=None):
        c = PAPER[self.theme]; k = k or min(b.width(), b.height()); e = max(1.5, k*.010); q.setPen(QPen(QColor(c['edge']), e*1.5)); q.setBrush(QColor(c['back'])); q.drawRoundedRect(b.adjusted(e, e, -e, -e), k*.08, k*.08); return c
    def card_key(self, k): return 'card', k, self.kind, self.theme, self.lang, self.face, self.width(), self.height()
    def leaf_key(self, k): return 'leaf', k, self.theme, self.lang, self.face, self.kind, self.width(), self.height(), self.repeat, self.arabic_only, self.hushed
    def _picture(self, w, h, paint):
        c = QColor(PAPER[self.theme]['back']); c.setAlpha(0); im = QtGui.QImage(max(48, int(w)), max(32, int(h)), QtGui.QImage.Format.Format_ARGB32); im.fill(c); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); paint(q, QRectF(0, 0, im.width(), im.height())); q.end(); return im
    def card_picture(self, key, r=None):
        r = r or self.place_of(key); return self._picture(r.width(), r.height(), lambda q, b: self.card(q, b, key))
    def leaf_picture(self, key):
        def paint(q, b): k = b.width()/WIDE; q.scale(k, k); self.leaf(q, key); Lines(self.duas.words(key), self.leaf_parts(key)[0], self.arabic, 168).paint(q, PAPER[self.theme]['ink'])
        return self._picture(SHEET, SHEET*self.tall/WIDE, paint)
    def label_wide(self, kind):
        f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(46); f.setWeight(QtGui.QFont.Weight.Bold); return min(470, int(QtGui.QFontMetricsF(f).horizontalAdvance(self.name(kind)))+52)
    def label(self, kind):
        c = INK[self.theme]; w = self.label_wide(kind); im = QtGui.QImage(w, 76, QtGui.QImage.Format.Format_ARGB32); e = QColor(c[0]); e.setAlpha(0); im.fill(e); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.setPen(QPen(QColor(c[1]), 4)); q.setBrush(QColor(c[0])); q.drawRoundedRect(QRectF(3, 3, w-6, 70), 35, 35); Pen(q, self.face, self.arabic, self.rtl).line(QRectF(20, 0, w-40, 74), self.name(kind), 46, c[2]); q.end(); return im
    def begins(self, p, r, key, px, colour):
        """How a du'a begins: as many of its first words as fit on one line."""
        w = self.duas.words(key); m = QtGui.QFontMetricsF(p.font(px, True)); n = len(w)
        while n > 1 and m.horizontalAdvance(' '.join(w[:n])+(' …' if n < len(w) else '')) > r.width(): n -= 1
        arabic(p, r, ' '.join(w[:n])+(' …' if n < len(w) else ''), px, colour)
    def card(self, q, b, key):
        """One card: what the du'a is called, how it begins, where it is from, and a play mark."""
        c = self.paper(q, b); p = Pen(q, self.face, self.arabic, self.rtl); h = b.height(); m = self.card_play(b); play_mark(q, m, c['go'], c['goon']); x0, x1 = (b.x()+h*.09, m.x()-h*.09) if self.rtl else (m.right()+h*.09, b.right()-h*.09); w = x1-x0
        if self.narrow(b): a, z = b.x()+h*.08, b.width()-h*.16; p.text(QRectF(x0, b.y()+h*.05, w, h*.38), self.title(key), h*.148, c['ink'], rtl=self.rtl); self.begins(p, QRectF(a, b.y()+h*.42, z, h*.38), key, h*.235, c['ink'])
        else: a, z = x0, w; p.text(QRectF(x0, b.y()+h*.07, w, h*.31), self.title(key), min(h*.155, w*.080), c['ink'], rtl=self.rtl); self.begins(p, QRectF(x0, b.y()+h*.37, w, h*.42), key, h*.25, c['ink'])
        p.line(QRectF(a, b.y()+h*.80, z, h*.14), self.ref(key), min(h*.10, 26), c['faint'], bold=False)
    def now_card(self, q, b):
        """On the road before the house: the du'a for this time of day."""
        k = self.now; c = self.paper(q, b, b.height()*1.6); p = Pen(q, self.face, self.arabic, self.rtl); h = b.height(); m = self.now_play(); m = QRectF(m.x()-self.now_box().x()+b.x(), m.y()-self.now_box().y()+b.y(), m.width(), m.height()); play_mark(q, m, c['go'], c['goon']); x0, x1 = (b.x()+h*.2, m.x()-h*.2) if self.rtl else (m.right()+h*.2, b.right()-h*.2); w = x1-x0; a = QRectF(x0, b.y(), w*.50, h); z = QRectF(x0+w*.52, b.y(), w*.48, h)
        if self.rtl: a, z = QRectF(x1-a.width(), a.y(), a.width(), h), QRectF(x0, z.y(), z.width(), h)
        W = self.words; p.line(QRectF(a.x(), b.y()+h*.10, a.width(), h*.34), f"{W['now']}: {W['now_kinds'][self.now_kind]}", h*.24, c['soft'], AL.AlignRight if self.rtl else AL.AlignLeft); p.line(QRectF(a.x(), b.y()+h*.45, a.width(), h*.44), self.title(k), h*.31, c['ink'], AL.AlignRight if self.rtl else AL.AlignLeft); self.begins(p, z, k, h*.38, c['ink'])
    def leaf(self, q, key, live=False):
        """One du'a: what it is called, its words, their meaning, and the book it is in. The Arabic itself is painted by Lines."""
        H = self.tall; c = self.paper(q, QRectF(0, 0, WIDE, H), 600); W = self.words; p = Pen(q, self.face, self.arabic, self.rtl); row = self.row if key in self.row else [key]; box, low, ref = self.leaf_parts(key); text, lang = self.duas.meaning(key, self.lang); p.line(QRectF(240, 34, WIDE-480, 74), self.title(key), 52, c['soft'])
        if len(row) > 1: p.line(QRectF(60, 40, WIDE-120, 60), W['of'].format(a=row.index(key)+1, b=len(row)), 32, c['faint'], AL.AlignLeft if self.rtl else AL.AlignRight)
        if low is not None: y = low.y()-12; q.setPen(QPen(QColor(c['edge']), 3)); q.drawLine(QPointF(WIDE*.32, y), QPointF(WIDE*.68, y)); p.text(low, text, 44, c['ink'], MID, bold=False, least=24, rtl=lang in RTL)
        p.line(ref, self.ref(key), 30, c['soft'], bold=False); self.buttons(q, p, c, key, row, live)
        if live: self.state(q, p, c)
    def buttons(self, q, p, c, key, row, live=False):
        W = self.words; i = row.index(key); f = self.foot(); v = self.voice; on = live and v.busy; hush = self.hushed
        def one(k, text, back, ink, px=36, sign=None):
            r = f[k]; q.setPen(QPen(QColor(c['line']), 3) if back in (c['board'], c['back']) and self.theme not in ('colour', 'night') or back == c['back'] else Qt.PenStyle.NoPen); q.setBrush(QColor(back)); q.drawRoundedRect(r, 18, 18); t = r.adjusted(16, 0, -16, 0)
            if sign is not None:
                m = QRectF(r.right()-88 if self.rtl else r.x()+8, r.y()+6, 80, 80); mark(q, m, ink, sign); t = QRectF(r.x()+16, r.y(), r.width()-100, r.height()) if self.rtl else QRectF(r.x()+84, r.y(), r.width()-100, r.height())
            p.line(t, text, px, ink)
        if i: one('before', W['before'], c['board'], c['on'])
        if i+1 < len(row): one('after', W['after'], c['board'], c['on'])
        one('back', W['back'], c['board'], c['on']); a, b = on and not v.mine, on and v.mine; off = c['pale'], c['faint']
        one('listen', W['stop'] if a else W['listen'], *(off if hush else (c['stop'], '#ffffff' if self.theme != 'dark' else '#000000') if a else (c['go'], c['goon'])), 40, a); one('turns', W['stop'] if b else W['turns'], *(off if hush else (c['stop'], '#ffffff' if self.theme != 'dark' else '#000000') if b else (c['go'], c['goon'])), 38, b); one('repeat', f"{W['repeat']}: {W['times'][str(self.repeat)]}", c['back'], c['ink'], 34)
    def state(self, q, p, c):
        """Whose turn it is, how far through, and how many more times."""
        v = self.voice
        if not v.busy or not v.mine and v.rounds < 2 and not v.mute: return
        W = self.words; r = QRectF(WIDE/2-200, 112, 400, 54); mine = v.state == 'turn'; col = QColor(c['yours'] if mine else c['said']); t = W['your_turn'] if mine else W['mute'] if v.mute else W['my_turn']
        if v.rounds > 1: t += '  ·  '+W['again'].format(n=v.round, of=v.rounds)
        q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['pale'])); q.drawRoundedRect(r, 27, 27); q.save(); path = QtGui.QPainterPath(); path.addRoundedRect(r, 27, 27); w = r.width()*v.part; bar = QtGui.QPainterPath(); bar.addRect(QRectF(r.right()-w if self.rtl else r.x(), r.y(), w, r.height())); e = QColor(col); e.setAlpha(70); q.fillPath(path.intersected(bar), e); q.setPen(QPen(col, 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(r, 27, 27); q.restore(); p.line(r.adjusted(18, 0, -18, 0), t, 30, c['ink'])
    def board(self, q, r):
        back, rim, _ = INK[self.theme]; k = min(r.height(), 90); q.setPen(QPen(QColor(rim), max(2., k*.035))); q.setBrush(QColor(back)); q.drawRoundedRect(r, k*.17, k*.17)
    # ---- on the screen ----
    def _lit(self, i):
        """Another word is being said: paint that one, and the one before it, and nothing else."""
        old, self.shown = self.shown, i
        if self.key is None: return
        l = self.lay_lines(self.key)
        for n in (old, i):
            if 0 <= n < len(l.at): self.update(self.on_page(l.around(n)).adjusted(-2, -2, 2, 2).toAlignedRect())
    def _foot(self):
        """It has begun, or stopped, or it is your turn."""
        self.update(self.state_box().adjusted(-4, -4, 4, 4).toAlignedRect()); H = self.tall; self.update(self.on_page(QRectF(0, H-140, WIDE, 140)).toAlignedRect()); self.pulse.start() if self.voice.busy else self.pulse.stop()
    def hideEvent(self, e): super().hideEvent(e); self.want = None; self.voice.stop()
    def paintEvent(self, e):
        q = QtGui.QPainter(self); c = PAPER[self.theme]
        if not self.prepare(): q.fillRect(self.rect(), QColor({'colour': '#fdf8ec', 'light': '#ffffff'}.get(self.theme, '#000000'))); q.end(); return
        q.setClipRect(e.rect()); q.drawPixmap(0, 0, self.still); self.painted and self.look.dim and q.fillRect(QRectF(self.rect()), QColor(0, 0, 0, round(255*P.DIM*self.look.dim))); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); W = self.words; ink = INK[self.theme][2]
        if self.key:
            b = self.leaf_box(); k = b.width()/WIDE; l = self.lay_lines(self.key); r = QRectF(e.rect()); part = QRectF((r.x()-b.x())/k, (r.y()-b.y())/k, r.width()/k, r.height()/k); q.translate(b.x(), b.y()); q.scale(k, k); area = self.leaf_parts(self.key)[0]
            if area.contains(part): q.fillRect(part, QColor(c['back']))               # only a word has changed
            else: self.leaf(q, self.key, True)
            l.paint(q, c['ink'], self.voice.at, c['yours'] if self.voice.state == 'turn' else c['said'], part); q.end(); return
        if self.kind:
            b = self.boards(); r = b['head']; h = r.height(); n = len(self.duas.under(self.kind)); self.board(q, r); p.line(QRectF(r.x()+14, r.y()+h*.10, r.width()-28, h*.50), self.name(self.kind), h*.36, ink); p.line(QRectF(r.x()+14, r.y()+h*.58, r.width()-28, h*.32), W['one'] if n == 1 else W['count'].format(n=n), h*.21, '#f0cf7a' if self.theme in ('colour', 'night') else ink); self.board(q, b['back']); p.line(b['back'].adjusted(12, 0, -12, 0), W['house'], b['back'].height()*.38, ink)
            for k, r in zip(self.duas.under(self.kind), self.cards()): self.card(q, r, k)
            q.end(); return
        if self.now and not self.side: self.now_card(q, self.now_box())
        for n, r in self.arrows().items(): self.board(q, r); w, h = r.width(), r.height(); c_ = r.center(); a = w*.24; q.setPen(QPen(QColor(ink), w*.13, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPolyline(QtGui.QPolygonF([c_+QPointF(-n*a*.55, -a*1.2), c_+QPointF(n*a*.55, 0), c_+QPointF(-n*a*.55, a*1.2)]))
        if self.side:
            for i, r in enumerate(self.dots()): q.setPen(QPen(QColor(INK[self.theme][0] if self.theme != 'light' else '#000000'), max(1.5, r.width()*.16))); q.setBrush(QColor(('#f0cf7a' if self.theme in ('colour', 'night') else '#000000' if self.theme == 'light' else '#ffffff') if i == self.stop else ('#fffaf0' if self.theme in ('colour', 'night') else '#ffffff' if self.theme == 'light' else '#555555'))); k = r.width()*(.22 if i == self.stop else 0); q.drawEllipse(r.adjusted(-k, -k, k, k))
        if self.close_button: r = self.close_box(); q.setPen(QPen(QColor(INK[self.theme][1]), 2.5)); q.setBrush(QColor('#20463f' if self.theme in ('colour', 'night') else INK[self.theme][0])); q.drawRoundedRect(r, r.height()/2, r.height()/2); p.line(r.adjusted(12, 0, -12, 0), W['close'], r.height()*.46, ink)
        q.end()
    def hit(self, point):
        """What is under a finger: ('place', kind), ('along', 1 or -1), ('open', key), ('play', key), ('back',), ('turn', 1 or -1), ('listen',), ('turns',), ('repeat',), ('close',) or None."""
        p = QPointF(point)
        if self.key:
            k = next((k for k, r in self.foot().items() if self.on_page(r).adjusted(-6, -10, 6, 14).contains(p)), None); row = self.row; i = row.index(self.key)
            return ('turn', -1) if k == 'before' and i else ('turn', 1) if k == 'after' and i+1 < len(row) else (k,) if k in ('back', 'listen', 'turns', 'repeat') else ('back',) if not self.leaf_box().contains(p) else None
        if self.kind:
            for k, r in zip(self.duas.under(self.kind), self.cards()):
                if r.contains(p): return ('play' if self.card_play(r).adjusted(-14, -14, 14, 14).contains(p) else 'open'), k
            return ('back',) if self.boards()['back'].adjusted(-8, -12, 8, 12).contains(p) else None
        if self.close_button and self.close_box().adjusted(-10, -10, 10, 14).contains(p): return ('close',)
        w, h = self.width(), self.height()
        for n, r in self.arrows().items():                                         # all the way to the edge of the screen, and well above and below
            if r.adjusted(-w*.01, -h*.07, w*.008, h*.07).contains(p): return 'along', n
        if self.now and not self.side and self.now_box().contains(p): return ('play' if self.now_play().adjusted(-10, -10, 10, 10).contains(p) else 'open'), self.now
        return next((('place', k) for k in KINDS if STOP[k] == self.stop and self.label_box(k).adjusted(-6, -6, 6, 6).contains(p)), None) or next((('place', k) for k in (P.TAPS if self.painted else TAPS) if STOP[k] == self.stop and self.tap_box(k).contains(p)), None)
    def do(self, h):
        """What a tap does, here or on the 7"."""
        w = h[0]
        if w == 'place': self.go_in(h[1])
        elif w in ('open', 'play'): self.open(h[1], w == 'play')
        elif w == 'turn': self.turn(h[1])
        elif w == 'along': self.along(h[1])
        elif w == 'keep': self.keep(h[1])
        elif w == 'let_go': self.let_go(h[1])
        elif w == 'repeat': self.set_repeat(h[1] if len(h) > 1 else REPEATS[(REPEATS.index(self.repeat)+1) % len(REPEATS)])
        elif w == 'back': self.go_back()
        elif w == 'close': self.voice.stop(); self.left.emit()
        else: self.listen(w == 'turns')
    def mousePressEvent(self, e): self.finger = QPointF(e.position())
    def mouseReleaseEvent(self, e):
        """A touch counts when the finger is lifted, so that a swipe is never taken for one."""
        a, self.finger = self.finger, None
        if a is None or self.glide and self.glide.running: return
        d = QPointF(e.position())-a; k = self.width()/1920
        if abs(d.x()) > SWIPE*k and abs(d.x()) > abs(d.y())*1.4: return self.swiped(-1 if d.x() > 0 else 1)
        if max(abs(d.x()), abs(d.y())) > STILL*k: return
        h = self.hit(a)
        if h: self.do(h)
    def swiped(self, way):
        """way: 1 for what is to the right of this. The street moves with the finger; with a du'a open, the sheet does."""
        if self.key: self.turn(-way if self.rtl else way)
        elif self.kind is None: self.along(way)
