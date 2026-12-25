"""The Qur'an room: the open book on its stand, where you carry on from your place; the shelf of thirty volumes; and, inside a volume, its surahs.

An ordinary widget showing one still picture, drawn again only when something in it has changed. The words are laid on top.
"""
import copy, json, math, os, time
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from . import stage as S, juz as J
from .stage import Stage, Look
from .glide import Glide
from .places import Places
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
RTL = ('ar', 'ur')
INK = dict(colour=('#1d4f4b', '#e2b04f', '#fffaf0'), light=('#ffffff', '#000000', '#000000'), dark=('#000000', '#ffffff', '#ffffff'))      # a board, its edge, its words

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

def number(n, theme):
    """The number on a spine."""
    im = QtGui.QImage(128, 128, QtGui.QImage.Format.Format_ARGB32); im.fill(QColor(200, 160, 80, 0)); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); plain = theme != 'colour'
    q.setPen(QPen(QColor('#e2b04f' if not plain else '#ffffff'), 7)); q.setBrush(QColor('#fff6df' if not plain else '#ffffff' if theme == 'light' else '#000000')); q.drawEllipse(QRectF(6, 6, 116, 116)); f = QtGui.QFont(); f.setPixelSize(68); f.setWeight(QtGui.QFont.Weight.Bold); q.setFont(f); q.setPen(QColor('#173f3b' if not plain else '#000000' if theme == 'light' else '#ffffff')); q.drawText(QRectF(0, 0, 128, 128), MID, str(n)); q.end(); return im

class QuranRoom(QtWidgets.QWidget):
    opened = Signal(int, int)           # open this surah at this verse
    allSurahs = Signal()                # the list of all 114
    looked = Signal(object)             # which volume is open now, 1 to 30, or None for the shelf: for the 7"
    own_sky = True

    def __init__(self, surahs, places=None, lang='en', theme='colour', font='', arabic_font='', division='madinah', parent=None):
        """surahs: the app's 114, each with number, arabic, name, meaning, place and verses. theme: 'colour', 'light' or 'dark', or something to call that says which.
        division: 'madinah' or 'indopak', see juz.py."""
        super().__init__(parent); self.surahs = {s.number: s for s in surahs}; self.places = places if places is not None else Places(); self._theme = theme; self.arabic = arabic_font; self.division = division; self.look = Look(); self.juz = None; self.still = None; self.key = None; self.made = 0; self.glide = None; self.set_language(lang, font)
        self.flutter = QtCore.QTimer(self); self.flutter.setInterval(160); self.flutter.timeout.connect(self._breathe); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_sky(True, .5)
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
        """As it is when you first come in."""
        if self.glide and self.glide.running: self.glide.stop()
        self.juz = None; self.looked.emit(None); self.update()
    # ---- getting about ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in INK else 'colour'
    def _go(self, kind, secs, where, melt, still, area):
        """Play it over whatever page is up now."""
        if still is None: return
        top = self.window()
        if self.glide is None or self.glide.parentWidget() is not top: self.glide = Glide(top)
        self.glide.start(dict(kind=kind, secs=secs, where=where, melt=melt, still=still, area=area, ready=lambda: self.isVisible() and self.prepare()))
    def ahead(self, look, page=None):
        """Have the words ready before anything moves, so that there is no hitch on the way. By now the old page is covering the new one, so the wait cannot be seen."""
        st = Stage.get()
        if st is None or not (self.glide and self.glide.running): return
        try: st.current(); [st.word(*it) for it in look.numbers.values()]; page and st.page(*page); self.glide.asked = time.monotonic()      # the wait for its window is counted from now
        except Exception as why: Stage.give_up(why)
    def _before(self): return (self.grab(), QtCore.QRect(self.mapTo(self.window(), QtCore.QPoint(0, 0)), self.size())) if self.ready and self.isVisible() else (None, None)
    def take(self, n):
        """Volume n comes off the shelf and opens."""
        self.dress(); look = copy.copy(self.look); look.out = None; still, area = self._before(); self.juz = n; self.looked.emit(n); self.update(); page = self.page_key(n), lambda: self.leaves(n)
        def where(t): look.out = (n-1, t); look.page = (*page, S.ease((t-.84)/.16)); return S.HOME, look
        self._go('volume', 1.7, where, .2, still, area); self.ahead(look, page)
    def shelve(self):
        n = self.juz; self.dress(); look = copy.copy(self.look); still, area = self._before(); self.juz = None; self.looked.emit(None); self.update(); page = self.page_key(n), lambda: self.leaves(n)
        def where(t): look.out = (n-1, 1-t); look.page = (*page, 1-S.ease(t/.12)); return S.HOME, look
        self._go('volume', 1.2, where, .2, still, area); self.ahead(look, page)
    def turn_to(self, n):
        """The volume beside this one, without going back to the shelf."""
        if 1 <= n <= 30: self.juz = n; self.looked.emit(n); self.update()
    def carry_on(self):
        s, v = self.places.place or (1, 1); self.open(s, v, 'stand')
    def open(self, surah, verse, how='near'):
        """Ask the app for the page, and then play the way there over it. The app changes the page while opened is being sent."""
        self.dress(); look = copy.copy(self.look); still, area = self._before(); self.places.opened(surah); at = self.juz; self.opened.emit(surah, verse)
        if how == 'stand' and at is None: self._go('stand', 1.5, lambda t: (S.lean_in(t), look), .45, still, area)
        elif at is not None and still is not None: page = self.page_key(at), lambda: self.leaves(at); look.page = (*page, 1.); self._go('near', .45, lambda t: (S.closer(t), look), .35, still, area); self.ahead(look, page)
        elif still is not None: self._go('near', .35, lambda t: (S.closer(t), look), .35, still, area)
    # ---- the still picture ----
    def dress(self):
        l = self.look; l.theme = self.theme; l.rtl = self.rtl; p = self.places.place; l.place = J.juz_of(*p, self.division)-1 if p else None; l.out = (self.juz-1, 1.) if self.juz else None; l.page = None; l.numbers = {i: (('n', i, l.theme), lambda i=i, t=l.theme: number(i+1, t)) for i in range(30)}
    def what(self): l = self.look; return self.width(), self.height(), self.devicePixelRatioF(), l.theme, round(l.up*2), l.morning, l.place, l.rtl, l.out
    def prepare(self):
        """Draw the still picture if anything in it has changed. True if there is one to show."""
        if not self.ready or self.width() < 16 or self.height() < 16: return self.still is not None
        self.dress(); k = self.what()
        if k != self.key:
            r = self.devicePixelRatioF(); im = Stage.get().picture(S.HOME, self.look, self.width()*r, self.height()*r, 4)
            if im is None: return self.still is not None
            im.setDevicePixelRatio(r); self.still = QtGui.QPixmap.fromImage(im); self.key = k; self.made += 1
        return True
    # ---- where things are ----
    def spot(self, x, y, z): return Stage.spot(S.HOME, x, y, z, self.width(), self.height())
    def box(self, x0, y0, x1, y1, z): a, b = self.spot(x0, y1, z), self.spot(x1, y0, z); return QRectF(a[0], a[1], b[0]-a[0], b[1]-a[1])
    def volume_box(self, n): x, y = S.spot_of(n-1, self.rtl); return self.box(x-S.GAP/2, y-.38, x+S.GAP/2, y+.40, S.SPINE_Z+S.SPINE)
    def on_stand(self, p):
        """On the open book, its stand or the chest. Its top is a wide V, and what shows above the V is the shelf behind it."""
        m, a, foot = self.spot(0, .915, 1.65), self.spot(.56, 1.185, 1.65), self.spot(.95, .445, 2.5); x = abs(p.x()-m[0])
        return self.board_box().contains(p) or x < a[0]-m[0] and m[1]+(a[1]-m[1])*x/(a[0]-m[0]) < p.y() < self.board_box().bottom() or x < foot[0]-m[0] and foot[1]-self.height()*.05 < p.y() < self.board_box().bottom()
    def board_box(self): return self.box(-.80, .045, .80, .400, 2.58)
    def side_boxes(self):
        """Four boards on the carpet: three favourites, and all the surahs."""
        w, h = self.width(), self.height(); b = self.board_box(); bw, bh = b.left()-w*.036, h*.098; l = [QRectF(w*.016, h*(.772+.112*i), bw, bh) for i in range(2)]; r = [QRectF(w*.984-bw, e.y(), bw, bh) for e in l]; return r+l if self.rtl else l+r
    def spread(self):
        """The two open pages, on the widget."""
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
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); w, h = b.width(), b.height(); t = self.theme; ink, soft, gold, cell = ('#20463f', '#7a5a20', '#d9b46a', '#fffdf6') if t == 'colour' else ('#000000', '#333333', '#000000', '#ffffff') if t == 'light' else ('#ffffff', '#dddddd', '#ffffff', '#101010'); parts = J.parts(n, self.division); W = self.words
        if t != 'colour': q.fillRect(b.adjusted(w*.0135, h*.026, -w*.5135, -h*.026), QColor(cell)); q.fillRect(b.adjusted(w*.5135, h*.026, -w*.0135, -h*.026), QColor(cell))
        head = [QRectF(b.x()+w*.03+i*w/2, b.y()+h*.058, w*.44, h*.085) for i in ((1, 0) if self.rtl else (0, 1))]; p.line(head[0], W['juz'].format(n=n), h*.060, ink); p.line(head[1], W['one'] if len(parts) == 1 else W['surahs'].format(n=len(parts)), h*.040, soft); place = self.places.place
        for box, s, first, last in self.cells(n, b):
            u = self.surahs[s]; here = place is not None and place[0] == s and first <= place[1] <= last; q.setPen(QPen(QColor(gold), h*(.0045 if here else .002))); q.setBrush(QColor(cell)); q.drawRoundedRect(box, h*.014, h*.014); bh, bw = box.height(), box.width(); d = min(bh*.62, bw*.16); side = lambda x, k: box.right()-(x-box.x())-k if self.rtl else x
            disc = QRectF(side(box.x()+bw*.022, d), box.center().y()-d/2, d, d); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#266864' if t == 'colour' else ink)); q.drawEllipse(disc); p.line(disc.adjusted(d*.1, 0, -d*.1, 0), str(s), d*.46, '#fdf8ec' if t == 'colour' else cell)
            aw = bw*.30; x = box.x()+bw*.044+d; nw = bw-(bw*.044+d)-aw-bw*.05; begin = AL.AlignRight if self.rtl else AL.AlignLeft; p.line(QRectF(side(x, nw), box.y()+bh*.10, nw, bh*.46), u.name, bh*.36, ink, begin); p.line(QRectF(side(x, nw), box.y()+bh*.53, nw, bh*.36), self.surah_line(s, first, last), bh*.235, soft, begin, bold=False)
            ax = side(box.right()-aw-bw*.03, aw); p.line(QRectF(ax, box.y(), aw, bh*.96), u.arabic, bh*.48, ink, AL.AlignLeft if self.rtl else AL.AlignRight, arabic=True)
            if here: k = bh*.16; x = side(box.x()+bw*.004, k); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#b8492f' if t == 'colour' else ink)); y = box.y()-h*.004; q.drawPolygon(QtGui.QPolygonF([QPointF(x, y), QPointF(x+k, y), QPointF(x+k, y+bh*.46), QPointF(x+k/2, y+bh*.36), QPointF(x, y+bh*.46)]))
        if len(parts) == 1: u = self.surahs[parts[0][0]]; x = b.x()+(0 if self.rtl else w/2); p.line(QRectF(x+w*.05, b.y()+h*.30, w*.40, h*.26), u.arabic, h*.15, ink, arabic=True); p.line(QRectF(x+w*.05, b.y()+h*.55, w*.40, h*.08), u.meaning, h*.045, soft)
        f = self.foot(b)
        for k, text in (('back', W['back']), ('before', W['juz'].format(n=n-1) if n > 1 else ''), ('after', W['juz'].format(n=n+1) if n < 30 else '')):
            if text: self.board(q, f[k]); p.line(f[k].adjusted(12, 0, -12, 0), text, f[k].height()*.42, INK[t][2])
    def board(self, q, r):
        back, rim, _ = INK[self.theme]; k = r.height(); q.setPen(QPen(QColor(rim), max(2., k*.035))); q.setBrush(QColor(back)); q.drawRoundedRect(r, k*.17, k*.17)
    def shelf_words(self, q):
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); p = Pen(q, self.face, self.arabic, self.rtl); W = self.words; ink = INK[self.theme][2]; b = self.board_box(); s, v = self.places.place or (1, 1); u = self.surahs[s]; h = b.height(); self.board(q, b); soft = '#f0cf7a' if self.theme == 'colour' else ink
        p.line(QRectF(b.x()+20, b.y()+h*.06, b.width()-40, h*.34), W['carry'] if self.places.place else W['begin'], h*.24, soft); start, end = (AL.AlignRight, AL.AlignLeft) if self.rtl else (AL.AlignLeft, AL.AlignRight)
        text = f"{u.name}, {W['verse'].format(n=v)}" if self.places.place else u.name; p.line(QRectF(b.x()+b.width()*(.33 if self.rtl else .04), b.y()+h*.38, b.width()*.63, h*.54), text, h*.31, ink, start); p.line(QRectF(b.x()+b.width()*(.04 if self.rtl else .69), b.y()+h*.36, b.width()*.27, h*.54), u.arabic, h*.42, ink, end, arabic=True)
        boxes = self.side_boxes()
        for r, s in zip(boxes, self.places.favourites()): u = self.surahs[s]; self.board(q, r); w, h = r.width(), r.height(); p.line(QRectF(r.x()+w*(.40 if self.rtl else .06), r.y(), w*.54, h), u.name, h*.34, ink, start); p.line(QRectF(r.x()+w*(.06 if self.rtl else .60), r.y(), w*.34, h*.94), u.arabic, h*.46, ink, end, arabic=True)
        r = boxes[3]; self.board(q, r); p.line(r.adjusted(16, 0, -16, 0), W['all'], r.height()*.34, soft)
    # ---- on the screen ----
    def glow_box(self): return self.board_box().adjusted(-14, -14, 14, 14) if self.juz is None else None
    def _breathe(self):
        r = self.glow_box()
        if r and self.still is not None and not (self.glide and self.glide.running): self.update(r.toAlignedRect())
    def showEvent(self, e): super().showEvent(e); self.flutter.start()
    def hideEvent(self, e): super().hideEvent(e); self.flutter.stop()
    def paintEvent(self, e):
        q = QtGui.QPainter(self)
        if not self.prepare(): q.fillRect(self.rect(), QColor({'colour': '#fdf8ec', 'light': '#ffffff'}.get(self.theme, '#000000'))); q.end(); return
        q.setClipRect(e.rect()); q.drawPixmap(0, 0, self.still)
        if self.juz is not None: self.write(q, self.juz, self.spread()); q.end(); return
        g = self.glow_box(); k = .5+.5*math.sin(time.monotonic()*1.7); c = QColor('#ffd36b' if self.theme == 'colour' else '#000000' if self.theme == 'light' else '#ffffff'); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(4): c.setAlpha(int((14+46*k)*(1-i/4))); q.setPen(QPen(c, 3+i*4)); q.drawRoundedRect(g.adjusted(10, 10, -10, -10), 22, 22)
        self.shelf_words(q); q.end()
    def hit(self, point):
        """What is under a finger: ('juz', n), ('carry',), ('surah', s, verse), ('all',), ('back',) or None."""
        p = QPointF(point)
        if self.juz is not None:
            for box, s, first, last in self.cells(self.juz):
                if box.contains(p): return 'surah', s, first
            f = next((k for k, r in self.foot().items() if r.adjusted(-8, -10, 8, 14).contains(p)), None); n = self.juz
            return ('back',) if f == 'back' else ('turn', n-1) if f == 'before' and n > 1 else ('turn', n+1) if f == 'after' and n < 30 else None if self.spread().contains(p) else ('back',)
        for i, r in enumerate(self.side_boxes()):
            if r.contains(p): return ('all',) if i == 3 else ('surah', self.places.favourites()[i], 1)
        if self.on_stand(p): return ('carry',)
        return next((('juz', n) for n in range(1, 31) if self.volume_box(n).contains(p)), None)
    def mousePressEvent(self, e):
        h = self.hit(e.position())
        if h is None: return
        if h[0] == 'juz': self.take(h[1])
        elif h[0] == 'carry': self.carry_on()
        elif h[0] == 'surah': self.open(h[1], h[2])
        elif h[0] == 'turn': self.turn_to(h[1])
        elif h[0] == 'all': self.allSurahs.emit()
        else: self.shelve()
