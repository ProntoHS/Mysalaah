"""The Qur'an room. Three bookcases side by side hold the 114 surahs, 38 in each: touch one and its book comes down to the stand and opens. A fourth holds
the thirty juz: a volume opens in front of you and shows its surahs. Each bookcase has the stand in front of it, with the book you are reading open on it.

An ordinary widget showing one still picture, drawn again only when something in it has changed. Everything else there is to choose is on the 7": see panel.py.
"""
import copy, json, math, os, sys, time
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from . import stage as S, juz as J
from .stage import Stage, Look
from .glide import Glide
from .places import Places
from .painted import Painted, Move, slot, W as WIDE, H as HIGH, OPEN, EDGE, STAND, BOOK, LEFT, RIGHT, TALL
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
RTL = ('ar', 'ur')
SWIPE = 90; STILL = 26                  # dots: a finger that has gone this far sideways turns to the next bookcase; one that has gone less than STILL has touched
INK = dict(colour=('#1d4f4b', '#e2b04f', '#fffaf0'), light=('#ffffff', '#000000', '#000000'), dark=('#000000', '#ffffff', '#ffffff'))      # a board, its edge, its words
INK['night'] = INK['colour']

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: return en if lang == 'en' else {k: read(lang).get(k, v) for k, v in en.items()}
    except (OSError, ValueError): return en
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

class QuranRoom(QtWidgets.QWidget):
    opened = Signal(int, int)           # open this surah at this verse
    allSurahs = Signal()                # the list of all 114
    looked = Signal(object)             # which juz is open now, 1 to 30, or None for the shelf: for the 7"
    moved = Signal(str, int)            # which shelf you are at: 'surah' or 'juz', and which of the three bookcases: for the 7"
    own_sky = True
    paintings = True                    # False: the 3D room, as it was before 3.50

    def __init__(self, surahs, places=None, lang='en', theme='colour', font='', arabic_font='', division='madinah', side=True, parent=None):
        """surahs: the app's 114, each with number, arabic, name, meaning, place and verses. theme: 'colour', 'light' or 'dark', or something to call that says which.
        division: 'madinah' or 'indopak', see juz.py. side: whether there is a 7" with the Panel on it. If not, two boards by the stand do what cannot be done without it."""
        super().__init__(parent); self.surahs = {s.number: s for s in surahs}; self.places = places if places is not None else Places(); self._theme = theme; self.arabic = arabic_font; self.division = division; self.side = side; self.look = Look(); self.juz = None; self.view = 'surah'; self.case = 0; self.stills = {}; self.written = {}; self.made = 0; self.glide = None; self.finger = None; self.open_book = None; self.set_language(lang, font)
        self.flutter = QtCore.QTimer(self); self.flutter.setInterval(700); self.flutter.timeout.connect(self._idle); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_sky(True, .5)
    # ---- what the app calls ----
    @property
    def ready(self): return Stage.get() is not None and len(self.surahs) == 114
    def set_language(self, lang, font=''): self.words = load_words(lang); self.rtl = lang in RTL; self.face = font; self.update()
    def set_sky(self, sun_up, through): self.look.up, m = height_of_sun(sun_up, through); self.look.morning = 1. if m else 0.; self.look.body = ('sun' if sun_up else 'moon', max(0., min(1., through))); self.update()
    def follow_theme(self): self.update()
    def refresh(self):
        """The place, a ribbon or a favourite has changed."""
        self.update()
    def go_back(self):
        """For the ring button and the Back button. Puts the volume back; False if there was none out."""
        if self.juz is None: return False
        self.shelve(); return True
    def to_the_shelf(self):
        """As it is when you first come in: at the bookcase with the book you are reading."""
        if self.glide and self.glide.running: self.glide.stop()
        self.juz = None; p = self.places.place
        if p: self.case = (p[0]-1)//S.EACH
        self.looked.emit(None); self.moved.emit(self.view, self.case); self.update()
    def go_to(self, case):
        """Along the wall to one of the three bookcases, 0 to 2. From the shelf of the juz too."""
        if 0 <= case <= 2 and (self.view, self.case, self.juz) != ('surah', case, None): self._along('surah', case)
    def show_shelf(self, view):
        """'surah' or 'juz'."""
        if view in ('surah', 'juz') and view != self.view: self._along(view, self.case)
    # ---- getting about ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in INK else 'colour'
    @property
    def painted(self):
        """Harry's paintings, where they are there and the theme has colours; None: the 3D room."""
        return Painted.get() if self.paintings and self.theme in ('colour', 'night') else None
    @property
    def at(self): return S.JUZ if self.view == 'juz' else self.case
    def _along(self, view, case):
        self.dress(); look = copy.copy(self.look); look.out = None; still, area = self._before(); a = self.at; was, self.juz = self.juz, None; self.view, self.case = view, case; b = self.at
        if was is not None: self.looked.emit(None)
        self.moved.emit(view, case); self.update()
        if self.painted: return self._move('along', .60+.17*abs(b-a), .18, still, area, look, a, b=b)
        self._go('along', .55+.17*abs(b-a), lambda t: (S.home(a+(b-a)*S.ease(t), look.rtl), look), .18, still, area); self.ahead(look, sheets=range(min(a, b), max(a, b)+1))
    def _move(self, kind, secs, melt, still, area, look, a, **k):
        """The same, of the paintings."""
        m = Move(self, kind, look, a, **k); self._go(kind, secs, lambda t: (m.at(t), look), melt, still, area, m)
    def _go(self, kind, secs, where, melt, still, area, painted=None):
        """Play it over whatever page is up now."""
        if still is None: return
        top = self.window()
        if self.glide is None or self.glide.parentWidget() is not top: self.glide = Glide(top)
        self.glide.start(dict(kind=kind, secs=secs, where=where, melt=melt, still=still, area=area, ready=lambda: self.isVisible() and self.prepare(), drop=painted and painted.drop))
        st = Stage.get() if painted and self.glide.running else None
        if st:                                                                        # paint what it is made of before it sets off: by now the old page is covering the new one
            try: st.current(); painted.hold(st); self.glide.asked = time.monotonic()
            except Exception as why: self.glide.stop(); painted.drop(); Painted.give_up(why); self.stills = {}; self.update()
    def ahead(self, look, page=None, sheets=(), gone=None):
        """Have the words ready before anything moves, so that there is no hitch on the way. By now the old page is covering the new one, so the wait cannot be seen.
        sheets: the bookcases that will be seen; gone: (bookcase, book), the one that comes out."""
        st = Stage.get()
        if st is None or not (self.glide and self.glide.running): return
        try:
            st.current()
            for n in sheets: st.sheet(look.sheets[n], n, None, look.rtl); st.shelf(n, look.rtl)
            if gone: st.sheet(look.sheets[gone[0]], *gone, look.rtl)
            if look.title: st.word(*look.title)
            if page: st.page(*page)
            self.glide.asked = time.monotonic()                                      # the wait for its window is counted from now
        except Exception as why: Stage.give_up(why)
    def _before(self): return (self.grab(), QtCore.QRect(self.mapTo(self.window(), QtCore.QPoint(0, 0)), self.size())) if self.ready and self.isVisible() else (None, None)
    def take(self, n):
        """Juz n comes off its shelf and opens."""
        if self.view != 'juz': self.view = 'juz'; self.moved.emit(self.view, self.case)
        self.dress(); look = copy.copy(self.look); look.out = None; still, area = self._before(); self.juz = n; self.looked.emit(n); self.update(); page = self.page_key(n), lambda: self.leaves(n)
        if self.painted: return self._move('volume', 1.8, .2, still, area, look, S.JUZ, n=n, page=page)
        def where(t): look.out = (S.JUZ, n-1, t); look.page = (*page, S.ease((t-.84)/.16)); return S.home(S.JUZ, look.rtl), look
        self._go('volume', 1.7, where, .2, still, area); self.ahead(look, page, gone=(S.JUZ, n-1))
    def shelve(self):
        n = self.juz; self.dress(); look = copy.copy(self.look); still, area = self._before(); self.juz = None; self.looked.emit(None); self.update(); page = self.page_key(n), lambda: self.leaves(n)
        if self.painted: return self._move('volume', 1.3, .2, still, area, look, S.JUZ, n=n, page=page, back=True)
        def where(t): look.out = (S.JUZ, n-1, 1-t); look.page = (*page, 1-S.ease(t/.12)); return S.home(S.JUZ, look.rtl), look
        self._go('volume', 1.2, where, .2, still, area); self.ahead(look, page, gone=(S.JUZ, n-1))
    def turn_to(self, n):
        """The volume beside this one, without going back to the shelf."""
        if 1 <= n <= 30: self.juz = n; self.looked.emit(n); self.update()
    def carry_on(self): self.open(*(self.places.place or (1, 1)))
    def open(self, surah, verse=1):
        """Ask the app for the page, and then play the way there over it. The app changes the page while opened is being sent.
        The book you are reading, at its place, is on the stand already: you lean over it. Any other comes off the shelf and opens on the stand. From an open juz you go straight in."""
        self.dress(); look = copy.copy(self.look); still, area = self._before(); there = self.places.place == (surah, verse); a = self.at; inside = self.juz; self.places.opened(surah); case, i = divmod(surah-1, S.EACH); rtl = look.rtl
        if self.view == 'surah' and self.case != case: self.case = case; self.moved.emit(self.view, case)
        self.opened.emit(surah, verse)
        if still is None: return
        if self.painted:
            if inside is not None: self._move('near', .45, .35, still, area, look, a, n=inside, page=(self.page_key(inside), lambda: self.leaves(inside)))
            elif there: self._move('stand', 1.3, .45, still, area, look, a)
            elif a == S.JUZ: self._move('near', .35, .35, still, area, look, a)
            else: self._move('book', 2.5+.35*abs(case-a), .45, still, area, look, a, b=case, i=i, surah=surah)
            return
        if inside is not None: page = self.page_key(inside), lambda: self.leaves(inside); look.page = (*page, 1.); self._go('near', .45, lambda t: (S.closer(t, a, rtl), look), .35, still, area); self.ahead(look, page, gone=(S.JUZ, inside-1))
        elif there: self._go('stand', 1.4, lambda t: (S.lean_in(t, a, rtl), look), .45, still, area); self.ahead(look, sheets=(a,))
        elif a == S.JUZ: self._go('near', .35, lambda t: (S.closer(t, a, rtl), look), .35, still, area)
        else:
            look.title = self.title_key(surah), lambda: self.front(surah)
            def where(t): eye, u = S.fly(case, i, t, a, rtl); look.out = (case, i, u); return eye, look
            self._go('book', 2.1+.35*abs(case-a), where, .45, still, area); self.ahead(look, sheets=range(min(a, case), max(a, case)+1), gone=(case, i))
    # ---- the still picture ----
    def dress(self):
        l = self.look; l.theme = self.theme; l.rtl = self.rtl; p = self.places.place; l.place = (p[0], J.juz_of(*p, self.division)) if p else None; l.out = (S.JUZ, self.juz-1, 1.) if self.juz else None; l.page = l.title = None; l.sheets = {n: (self.sheet_key(n), lambda n=n: self.spines(n)) for n in range(4)}
    def what(self, at): l = self.look; return self.width(), self.height(), self.devicePixelRatioF(), l.theme, round(l.up*2), l.morning, l.place, l.rtl, l.out if at == S.JUZ and not self.painted else None, l.sheets[at][0], self.painted is not None
    @property
    def still(self): return self.stills.get(self.at, (None, None))[1]
    @still.setter
    def still(self, _): self.stills = {}        # draw them all again
    def prepare(self): return self._draw(self.at)
    def _draw(self, at):
        """The still picture of a bookcase, drawn again if anything in it has changed. True if there is one to show."""
        if not self.ready or self.width() < 16 or self.height() < 16: return self.still is not None
        self.dress(); k = self.what(at)
        if self.stills.get(at, (None,))[0] != k:
            r = self.devicePixelRatioF(); l = self.look
            if self.painted:
                try: im = self.painted.wall(l, at, round(self.width()*r), round(self.height()*r), self.pen, self.surahs); im.setDevicePixelRatio(r); self.stills[at] = k, QtGui.QPixmap.fromImage(im); self.made += 1; return True
                except Exception as why: Painted.give_up(why); return self._draw(at)
            if at != S.JUZ: l = copy.copy(l); l.out = None
            im = Stage.get().picture(S.home(at, self.rtl), l, self.width()*r, self.height()*r, 4)
            if im is None: return self.still is not None
            im.setDevicePixelRatio(r); self.stills[at] = k, QtGui.QPixmap.fromImage(im); self.made += 1
        return True
    def pen(self, q): return Pen(q, self.face, self.arabic, False)
    def wall_picture(self, at):
        """A bookcase as it is painted, without the stand: for Move."""
        self._draw(at); k = self.stills.get(at); im = k[1].toImage() if k else None
        if im is None or not self.painted: raise RuntimeError('no painting of the bookcase')
        return im if im.width() <= WIDE*1.05 else im.scaled(int(WIDE), int(HIGH), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    def painted_spread(self):
        """The two open pages of a juz, in dots of the painting."""
        return OPEN.adjusted(EDGE, EDGE, -EDGE, -EDGE)
    def on_screen(self, r): kx, ky = self.width()/WIDE, self.height()/HIGH; return QRectF(r.x()*kx, r.y()*ky, r.width()*kx, r.height()*ky)
    def _idle(self):
        """Nothing is going on: draw the bookcase beside this one, so that it is there when it is wanted. One at a time."""
        if self.finger or self.glide and self.glide.running or not self.isVisible() or self.juz is not None or not self.ready: return
        try: self.dress(); todo = [n for n in sorted(range(4), key=lambda n: abs(n-self.at)) if self.stills.get(n, (None,))[0] != self.what(n)]; todo and self._draw(todo[0])
        except Exception as why: print(f'quran room: {why!r}; not drawn ahead', file=sys.stderr); self.flutter.stop()      # an error in a timer would close the whole app
    # ---- where things are ----
    def spot(self, x, y, z): return Stage.spot(S.HOME, x, y, z, self.width(), self.height())      # x: from the middle of the bookcase
    def box(self, x0, y0, x1, y1, z): a, b = self.spot(x0, y1, z), self.spot(x1, y0, z); return QRectF(a[0], a[1], b[0]-a[0], b[1]-a[1])
    def book_box(self, i, at=None):
        """Book i of the bookcase you are at. They touch, so that there is no gap to miss in."""
        at = self.at if at is None else at
        if self.painted: return self.on_screen(slot(at, i, self.rtl).adjusted(0, -8, 0, 6))
        x, y, g = S.spot_of(at, i, self.rtl); x -= S.along(at, self.rtl); return self.box(x-g/2, y-S.TALL/2-.03, x+g/2, y+S.TALL/2+.03, S.FRONT)
    def on_stand(self, p):
        """On the open book, its stand or the plinth. Its top is a wide V, and what shows above the V is the shelf behind it."""
        if self.painted: return any(self.on_screen(r).contains(p) for r in (QRectF(BOOK.left(), 742, BOOK.width(), 200), QRectF(STAND.left()+40, 870, STAND.width()-80, 210)))
        X, Y, Z = S.REST; m, a, foot = self.spot(0, Y+.09, Z-.35), self.spot(.72, Y+.35, Z-.35), self.spot(1.05, .47, Z+.55); x = abs(p.x()-m[0])
        return x < a[0]-m[0] and p.y() > max(m[1]+(a[1]-m[1])*x/(a[0]-m[0]), self.spot(0, S.BOARD[1]-.02, S.FRONT)[1]) or x < foot[0]-m[0] and p.y() > foot[1]
    def arrows(self):
        """{which way: (its board, the bookcase it leads to)}. A way with nothing at its end is left out."""
        if self.view == 'juz': return {}
        w, h = self.width(), self.height(); edge = w*(LEFT-16)/WIDE if self.painted else self.spot(-S.WIDE/2-.03, 0, .72)[0]; bw, bh = edge-w*.009, h*.235; y = h*.255; out = {}
        for way, n in ((-1, self.case-1), (1, self.case+1)):
            if 0 <= n <= 2: right = (way > 0) != self.rtl; out['right' if right else 'left'] = QRectF(w-w*.0045-bw if right else w*.0045, y, bw, bh), n
        return out
    def low_boards(self):
        """Only when there is no 7": carry on, and the other shelf."""
        if self.side: return {}
        w, h = self.width(), self.height(); bw = w*(STAND.left()/WIDE-.03) if self.painted else self.spot(-1.16, 0, S.REST[2]+.57)[0]-w*.03; l, r = QRectF(w*.013, h*.885, bw, h*.095), QRectF(w*.987-bw, h*.885, bw, h*.095); return dict(carry=r if self.rtl else l, other=l if self.rtl else r)
    def spread(self):
        """The two open pages, on the widget."""
        if self.painted: return self.on_screen(self.painted_spread())
        X, Y, Z = S.held(S.HOME); w, h = S.PAGE; return self.box(-w, Y-h/2, w, Y+h/2, Z+S.LID+.004)
    def cells(self, n, box=None):
        """[(where, surah, first, last)] on the two pages; the left page first, or the right one in Arabic and Urdu."""
        b = box or self.spread(); w, h = b.width(), b.height(); l = J.parts(n, self.division); each = (len(l)+1)//2 if len(l) > 1 else 1; cols = 1 if each <= 7 else 2; rows = math.ceil(each/cols); out = []; pw = w/2; top, foot = h*.150, h*.855; ch = min(h*.200, (foot-top)/rows); top += (foot-top-ch*rows)*(.42 if rows < 4 else 0.); m = w*.040; cw = (pw-2*m)/cols
        for i, p in enumerate(l):
            page, k = divmod(i, each); c, r = divmod(k, rows); side = 1-page if self.rtl else page; c = cols-1-c if self.rtl else c; out.append((QRectF(b.x()+side*pw+m+c*cw+cw*.012, b.y()+top+r*ch+ch*.05, cw*.976, ch*.90), *p))
        return out
    def foot(self, box=None):
        """Under the surahs: the volume before, back to the shelf, the volume after."""
        b = box or self.spread(); w, h = b.width(), b.height(); y, bh = b.y()+h*.868, h*.066; k = w*.105; l, r = QRectF(b.x()+w*.040, y, k, bh), QRectF(b.right()-w*.040-k, y, k, bh)
        return dict(back=QRectF(b.x()+w*.155, y, w*.305, bh), before=r if self.rtl else l, after=l if self.rtl else r)
    # ---- the words ----
    def surah_line(self, s, first, last): w = self.words; v = self.surahs[s].verses; return w['every'].format(n=v) if (first, last) == (1, v) else w['some'].format(a=first, b=last)
    def page_key(self, n): return 'page', n, self.theme, self.rtl, self.face, self.words['juz'], self.places.place
    def leaves(self, n):
        """What is written in volume n, as a picture to lay on its pages while they move."""
        im = QtGui.QImage(1780, int(1780*S.PAGE[1]/S.PAGE[0]/2), QtGui.QImage.Format.Format_ARGB32); im.fill(QColor(240, 225, 190, 0)); q = QtGui.QPainter(im); self.write(q, n, QRectF(im.rect())); q.end(); return im
    def write(self, q, n, b):
        """The surahs of volume n, on pages at b."""
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); w, h = b.width(), b.height(); t = self.theme; ink, soft, gold, cell = ('#20463f', '#7a5a20', '#d9b46a', '#fffdf6') if t in ('colour', 'night') else ('#000000', '#333333', '#000000', '#ffffff') if t == 'light' else ('#ffffff', '#dddddd', '#ffffff', '#101010'); parts = J.parts(n, self.division); W = self.words
        if t not in ('colour', 'night'): q.fillRect(b.adjusted(w*.0135, h*.026, -w*.5135, -h*.026), QColor(cell)); q.fillRect(b.adjusted(w*.5135, h*.026, -w*.0135, -h*.026), QColor(cell))
        head = [QRectF(b.x()+w*.03+i*w/2, b.y()+h*.058, w*.44, h*.085) for i in ((1, 0) if self.rtl else (0, 1))]; p.line(head[0], W['juz'].format(n=n), h*.060, ink); p.line(head[1], W['one'] if len(parts) == 1 else W['surahs'].format(n=len(parts)), h*.040, soft); place = self.places.place
        for box, s, first, last in self.cells(n, b):
            u = self.surahs[s]; here = place is not None and place[0] == s and first <= place[1] <= last; q.setPen(QPen(QColor(gold), h*(.0045 if here else .002))); q.setBrush(QColor(cell)); q.drawRoundedRect(box, h*.014, h*.014); bh, bw = box.height(), box.width(); d = min(bh*.62, bw*.16); side = lambda x, k: box.right()-(x-box.x())-k if self.rtl else x
            disc = QRectF(side(box.x()+bw*.022, d), box.center().y()-d/2, d, d); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#266864' if t in ('colour', 'night') else ink)); q.drawEllipse(disc); p.line(disc.adjusted(d*.1, 0, -d*.1, 0), str(s), d*.46, '#fdf8ec' if t in ('colour', 'night') else cell)
            aw = bw*.30; x = box.x()+bw*.044+d; nw = bw-(bw*.044+d)-aw-bw*.05; begin = AL.AlignRight if self.rtl else AL.AlignLeft; p.line(QRectF(side(x, nw), box.y()+bh*.10, nw, bh*.46), u.name, bh*.36, ink, begin); p.line(QRectF(side(x, nw), box.y()+bh*.53, nw, bh*.36), self.surah_line(s, first, last), bh*.235, soft, begin, bold=False)
            ax = side(box.right()-aw-bw*.03, aw); p.line(QRectF(ax, box.y(), aw, bh*.96), u.arabic, bh*.48, ink, AL.AlignLeft if self.rtl else AL.AlignRight, arabic=True)
            if here: k = bh*.16; x = side(box.x()+bw*.004, k); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#b8492f' if t in ('colour', 'night') else ink)); y = box.y()-h*.004; q.drawPolygon(QtGui.QPolygonF([QPointF(x, y), QPointF(x+k, y), QPointF(x+k, y+bh*.46), QPointF(x+k/2, y+bh*.36), QPointF(x, y+bh*.46)]))
        if len(parts) == 1: u = self.surahs[parts[0][0]]; x = b.x()+(0 if self.rtl else w/2); p.line(QRectF(x+w*.05, b.y()+h*.30, w*.40, h*.26), u.arabic, h*.15, ink, arabic=True); p.line(QRectF(x+w*.05, b.y()+h*.55, w*.40, h*.08), u.meaning, h*.045, soft)
        f = self.foot(b)
        for k, text in (('back', W['back']), ('before', W['juz'].format(n=n-1) if n > 1 else ''), ('after', W['juz'].format(n=n+1) if n < 30 else '')):
            if text: self.board(q, f[k]); p.line(f[k].adjusted(12, 0, -12, 0), text, f[k].height()*.42, INK[t][2])
    def board(self, q, r):
        back, rim, _ = INK[self.theme]; k = r.height(); q.setPen(QPen(QColor(rim), max(2., k*.035))); q.setBrush(QColor(back)); q.drawRoundedRect(r, k*.17, k*.17)
    # ---- what is written on the books ----
    def span(self, n): a = n*S.EACH; return f'{a+1}–{a+S.EACH}'
    def sheet_key(self, n): return 'spines', n, self.theme, self.rtl, self.arabic if self.rtl else self.face
    def title_key(self, s): return 'front', s, self.theme, self.rtl, self.face, self.arabic
    def spines(self, at):
        """The names and numbers on the books of one bookcase, as a picture to lay over them. Kept, so that it is only ever written once."""
        k = self.sheet_key(at)
        if k not in self.written: self.written = {a: b for a, b in self.written.items() if a[2:] == k[2:]}; self.written[k] = self.write_spines(at)
        return self.written[k]
    def write_spines(self, at):
        l, b, r, t = S.SHEET; k = 1760/(r-l); im = QtGui.QImage(1760, int((t-b)*k), QtGui.QImage.Format.Format_ARGB32); theme = self.theme; im.fill(QColor({'colour': '#fff3d2', 'light': '#ffffff'}.get(theme, '#000000')).rgb() & 0xffffff); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, False)
        paper, rim, ink, cloth = ('#fff6df', '#e2b04f', '#173f3b', '#fff3d2') if theme in ('colour', 'night') else ('#ffffff', '#000000', '#000000', '#000000') if theme == 'light' else ('#000000', '#ffffff', '#ffffff', '#ffffff')
        for i in range(S.books(at)):
            x, y, g = S.spot_of(at, i, self.rtl); x = (x-S.along(at, self.rtl)-l)*k; top = (t-y-S.TALL/2)*k; g *= k; h = S.TALL*k
            if at == S.JUZ: d = g*.74; c = QPointF(x, top+h*.46)
            else: d = g*.66; c = QPointF(x, top+h*.105+d/2)
            if at != S.JUZ:
                s = self.surahs[at*S.EACH+i+1]; a = c.y()+d/2+h*.030; z = top+h*.900
                if theme not in ('colour', 'night'): q.setPen(QPen(QColor(rim), 2)); q.setBrush(QColor(paper)); q.drawRoundedRect(QRectF(x-g*.30, a-h*.012, g*.60, z-a+h*.024), 8, 8)
                q.save(); q.translate(x, (a+z)/2); q.rotate(90); n = z-a; p.line(QRectF(-n/2, -g*.40, n, g*.78), s.arabic if self.rtl else s.name, g*(.62 if self.rtl else .47), cloth, MID, arabic=self.rtl); q.restore()
            q.setPen(QPen(QColor(rim), max(2., d*.05))); q.setBrush(QColor(paper)); q.drawEllipse(c, d/2, d/2); text = str(i+1 if at == S.JUZ else at*S.EACH+i+1); p.line(QRectF(c.x()-d*.42, c.y()-d/2, d*.84, d), text, d*(.56 if len(text) < 3 else .46), ink)
        q.end(); return im
    def front(self, s):
        """What is on the front of a surah's book: so that you see at once whether it is the one you meant."""
        im = QtGui.QImage(624, 792, QtGui.QImage.Format.Format_ARGB32); theme = self.theme; ink, gold = ('#fff3d2', '#f0cf7a') if theme in ('colour', 'night') else ('#ffffff', '#ffffff'); im.fill(QColor(ink).rgb() & 0xffffff); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); u = self.surahs[s]
        if theme == 'light': ink = gold = '#000000'; q.setPen(QPen(QColor('#000000'), 4)); q.setBrush(QColor('#ffffff')); q.drawRoundedRect(QRectF(30, 130, 564, 540), 24, 24)
        p.line(QRectF(50, 170, 524, 220), u.arabic, 150, gold, arabic=True); p.line(QRectF(50, 410, 524, 110), u.name, 84, ink); p.line(QRectF(50, 530, 524, 70), u.meaning, 44, ink, bold=False); q.end(); return im
    def shelf_words(self, q):
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); W = self.words; ink = INK[self.theme][2]; soft = '#f0cf7a' if self.theme in ('colour', 'night') else ink
        for name, (r, n) in self.arrows().items():
            self.board(q, r); w, h = r.width(), r.height(); way = 1 if name == 'right' else -1; c = QPointF(r.center().x()+way*w*.04, r.y()+h*.36); a = w*.23; q.setPen(QPen(QColor(ink), w*.115, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPolyline(QtGui.QPolygonF([c+QPointF(-way*a*.55, -a*1.15), c+QPointF(way*a*.55, 0), c+QPointF(-way*a*.55, a*1.15)])); p.line(QRectF(r.x()+w*.09, r.y()+h*.66, w*.82, h*.22), self.span(n), w*.29, soft)
        b = self.low_boards()
        if b:
            r = b['carry']; s, v = self.places.place or (1, 1); u = self.surahs[s]; self.board(q, r); h = r.height(); start = AL.AlignRight if self.rtl else AL.AlignLeft; p.line(r.adjusted(18, h*.06, -18, -h*.56), W['carry'] if self.places.place else W['begin'], h*.26, soft, start); p.line(r.adjusted(18, h*.42, -18, -h*.08), f"{u.name}, {W['verse'].format(n=v)}" if self.places.place else u.name, h*.36, ink, start)
            r = b['other']; self.board(q, r); p.line(r.adjusted(18, 0, -18, 0), W['by_juz' if self.view == 'surah' else 'by_surah'], h*.36, ink)
    # ---- on the screen ----
    def showEvent(self, e): super().showEvent(e); self.flutter.start()
    def hideEvent(self, e): super().hideEvent(e); self.flutter.stop()
    def paintEvent(self, e):
        q = QtGui.QPainter(self)
        if not self.prepare(): q.fillRect(self.rect(), QColor({'colour': '#fdf8ec', 'light': '#ffffff'}.get(self.theme, '#000000'))); q.end(); return
        q.setClipRect(e.rect()); q.drawPixmap(0, 0, self.still)
        if self.painted: self.before(q)
        if self.juz is not None: self.write(q, self.juz, self.spread()); q.end(); return
        self.shelf_words(q); q.end()
    def before(self, q):
        """What stands in front of the painted bookcase: the stand, or the open juz, with the room dimmed behind it."""
        P = self.painted; r = self.devicePixelRatioF(); w, h = self.width(), self.height(); im = P.stand(self.look, round(w*r), round(h*r)); q.drawImage(QRectF(0, 0, w, h), im)
        if self.juz is None: return
        q.fillRect(QRectF(0, 0, w, h), QColor(0, 0, 0, 107)); k = (S.kind_of(S.JUZ, self.juz-1), w, h, r)
        if self.open_book is None or self.open_book[0] != k: b = self.on_screen(OPEN); im = P.small(P.image('spread-'+('green' if k[0] == 'a' else 'red')), b.width()*r, b.height()*r); P.rest(); self.open_book = k, im
        q.drawImage(self.on_screen(OPEN), self.open_book[1])
    def hit(self, point):
        """What is under a finger: ('juz', n), ('carry',), ('surah', s, verse), ('case', n), ('shelf', which), ('back',) or None."""
        p = QPointF(point)
        if self.juz is not None:
            for box, s, first, last in self.cells(self.juz):
                if box.contains(p): return 'surah', s, first
            f = next((k for k, r in self.foot().items() if r.adjusted(-8, -10, 8, 14).contains(p)), None); n = self.juz
            return ('back',) if f == 'back' else ('turn', n-1) if f == 'before' and n > 1 else ('turn', n+1) if f == 'after' and n < 30 else None if self.spread().contains(p) else ('back',)
        w, h = self.width(), self.height()
        for name, (r, n) in self.arrows().items():                                # all the way to the edge of the screen, and well above and below
            if r.adjusted(-w*.01, -h*.09, w*.01, h*.09).contains(p): return 'case', n
        b = next((k for k, r in self.low_boards().items() if r.adjusted(-10, -8, 10, 14).contains(p)), None)
        if b: return ('carry',) if b == 'carry' else ('shelf', 'juz' if self.view == 'surah' else 'surah')
        if self.on_stand(p): return ('carry',)
        i = next((i for i in range(S.books(self.at)) if self.book_box(i).contains(p)), None); return None if i is None else ('juz', i+1) if self.view == 'juz' else ('surah', self.case*S.EACH+i+1, 1)
    def mousePressEvent(self, e): self.finger = QPointF(e.position())
    def mouseReleaseEvent(self, e):
        """A touch counts when the finger is lifted, so that a swipe is never taken for one."""
        a, self.finger = self.finger, None
        if a is None or self.glide and self.glide.running: return
        d = QPointF(e.position())-a; k = self.width()/1920
        if abs(d.x()) > SWIPE*k and abs(d.x()) > abs(d.y())*1.4: return self.swiped(-1 if d.x() > 0 else 1)
        if max(abs(d.x()), abs(d.y())) > STILL*k: return
        self.touched(self.hit(a))
    def swiped(self, way):
        """way: 1 for what is to the right of this. The bookcases move with the finger; in an open juz, the pages do."""
        way = -way if self.rtl else way
        if self.juz is not None: self.turn_to(self.juz+way)
        elif self.view == 'surah': self.go_to(self.case+way)
    def touched(self, h):
        if h is None: return
        if h[0] == 'juz': self.take(h[1])
        elif h[0] == 'carry': self.carry_on()
        elif h[0] == 'surah':           # where it was left, if that is in what was touched: a whole surah, or the part of it in this juz
            last = next((l for _r, s, f, l in self.cells(self.juz) if (s, f) == h[1:]), 999) if self.juz is not None else 999; self.open(h[1], self.places.back_to(h[1], h[2], last))
        elif h[0] == 'turn': self.turn_to(h[1])
        elif h[0] == 'case': self.go_to(h[1])
        elif h[0] == 'shelf': self.show_shelf(h[1])
        else: self.shelve()
