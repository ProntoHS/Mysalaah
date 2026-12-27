"""The 7" beside the Qur'an. While you choose: where you stopped, the surahs you open most, your ribbons, and which shelf the big screen shows. While you read: listen to a verse again and again, and leave a ribbon.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given."""
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from . import juz as J
from .places import Places, Repeat
from .room import RTL, Pen, load_words
from .stage import EACH
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#7a5a20', bar='#266864', barink='#fdf8ec', line='#d9b46a', box='#fffdf6', on='#266864', onink='#fdf8ec', go='#1e9e57', goink='#ffffff', red='#b8492f', faint='#e9dcbc'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#ffffff', on='#000000', onink='#ffffff', go='#000000', goink='#ffffff', red='#000000', faint='#cccccc'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#121212', on='#ffffff', onink='#000000', go='#ffffff', goink='#000000', red='#ffffff', faint='#444444')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', bar='#1d4541', barink='#fdf8ec', line='#8a6a3a', box='#1b1611', on='#266864', red='#e0705a', faint='#8a7a5c')

class Panel(QtWidgets.QWidget):
    opened = Signal(int, int)           # open this surah at this verse
    listen = Signal(object)             # a Repeat: say these verses
    stopped = Signal()                  # stop saying them
    changed = Signal()                  # a ribbon was left or taken out: save the places
    again = Signal()                    # back to the first verse of the surah that is open
    bookcase = Signal(int)              # go to this bookcase, 0 to 2: QuranRoom.go_to
    shelf = Signal(str)                 # 'surah' or 'juz': QuranRoom.show_shelf
    divided = Signal(str)               # the other way of dividing the juz was chosen
    divisions = ()                      # [(name, words)], to be offered while you choose; none: it is not asked

    def __init__(self, surahs, places=None, lang='en', theme='colour', font='', arabic_font='', division='madinah', parent=None):
        super().__init__(parent); self.surahs = {s.number: s for s in surahs}; self.places = places if places is not None else Places(); self._theme = theme; self.arabic = arabic_font; self.division = division; self.surah = None; self.verse = 1; self.first = self.last = 1; self.each = 3; self.whole = 1; self.wait = False; self.playing = None; self.turn = False; self.volume = None; self.view = 'surah'; self.case = 0; self.spots = []; self.down = None; self.set_language(lang, font); self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.held = QtCore.QTimer(self); self.held.timeout.connect(self._again); self.times = 0
    # ---- what the app calls ----
    def set_language(self, lang, font=''): self.words = load_words(lang); self.rtl = lang in RTL; self.face = font; self.update()
    def follow_theme(self): self.update()
    def refresh(self): self.update()
    def show_choosing(self, volume=None):
        """The room is on the big screen. volume: the one that is open there, or None."""
        self.surah = None; self.playing = None; self.turn = False; self.volume = volume; self.held.stop(); self.update()
    def show_shelf(self, view, case):
        """Which shelf the big screen is at: QuranRoom.moved."""
        self.view = view; self.case = case; self.update()
    def show_reading(self, surah, verse=1):
        """A surah is open on the big screen, and this verse is at the top of the page (or is being said)."""
        if surah != self.surah: self.surah = surah; self.playing = None; self.turn = False; self.first = self.last = self.verse = verse
        elif self.playing is None and self.first == self.last == self.verse: self.first = self.last = verse      # they follow the page until someone sets them
        self.verse = max(1, min(verse, self.count)); self.update()
    def set_playing(self, repeat, turn=False):
        """What is being said now: the Repeat, or None when it has stopped. turn: it is the listener's turn to say the verse."""
        self.playing = repeat; self.turn = bool(turn) and repeat is not None; self.update()
    # ----
    @property
    def count(self): return self.surahs[self.surah].verses if self.surah else 1
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in THEMES else 'colour'
    def repeat(self): return Repeat(self.first, self.last, self.each, self.whole, self.wait)
    def _spot(self, box, what): self.spots.append((QRectF(box), what))
    def paintEvent(self, _):
        c = self.c = THEMES[self.theme]; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); k = min(self.width()/W, self.height()/H); q.translate((self.width()-W*k)/2, (self.height()-H*k)/2); q.scale(k, k); self.p = Pen(q, self.face, self.arabic, self.rtl); self.spots = []
        q.fillRect(QRectF(0, 0, W, 104), QColor(c['bar']))
        if self.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 104, W, 104)
        self.reading(q) if self.surah else self.choosing(q); q.end()
    def side(self, x, w): return W-x-w if self.rtl else x
    def box(self, q, r, on=False, thick=2, fill=None): c = self.c; q.setPen(QPen(QColor(c['line']), thick)); q.setBrush(QColor(fill or c['on' if on else 'box'])); q.drawRoundedRect(QRectF(r), 14, 14)
    def button(self, q, r, text, what, on=False, px=26, fill=None, ink=None, live=True):
        self.box(q, r, on, fill=fill); self.p.line(QRectF(r).adjusted(8, 0, -8, 0), text, px, ink or self.c['onink' if on else 'ink'] if live else self.c['faint'])
        if live: self._spot(r, what)
    def ribbon(self, q, x, y, h, w=20): q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(self.c['red'])); q.drawPolygon(QtGui.QPolygonF([QPointF(x, y), QPointF(x+w, y), QPointF(x+w, y+h), QPointF(x+w/2, y+h-w*.45), QPointF(x, y+h)]))
    def about(self, s): u = self.surahs[s]; w = self.words; return f"{u.meaning}  ·  {w['every'].format(n=u.verses)}  ·  {w['madinan' if u.place.startswith('medin') or u.place.startswith('madin') else 'makkan']}"
    # ---- while you choose ----
    def choosing(self, q):
        c, w, p = self.c, self.words, self.p; start = AL.AlignRight if self.rtl else AL.AlignLeft; end = AL.AlignLeft if self.rtl else AL.AlignRight
        p.line(QRectF(36, 14, W-72, 76), w['quran'] if self.volume is None else w['juz'].format(n=self.volume), 44, c['barink'], start)
        y = 114; p.line(QRectF(30, y, W-60, 32), w['place'], 22, c['soft'], start); y = 148
        if self.places.place:
            s, v = self.places.place; u = self.surahs[s]; r = QRectF(24, y, W-48, 192); self.box(q, r, thick=3); self.ribbon(q, self.side(46, 26), y-4, 66, 26); p.line(QRectF(90, y+2, W-180, 68), u.arabic, 50, c['ink'], arabic=True); p.line(QRectF(44, y+68, W-88, 36), f"{u.name}, {w['verse'].format(n=v)}", 29, c['ink']); p.line(QRectF(44, y+102, W-88, 26), self.about(s), 19, c['soft'], bold=False)
            self.button(q, QRectF(110, y+132, W-220, 52), w['carry'], ('open', s, v), px=27, fill=c['go'], ink=c['goink'])
        else: self.box(q, QRectF(24, y, W-48, 110)); p.line(QRectF(44, y, W-88, 110), w['nothing'], 26, c['ink'], bold=False)
        p.line(QRectF(30, 348, W-60, 32), w['often'], 22, c['soft'], start); each = (W-48-20)/3
        for i, s in enumerate(self.places.favourites()): self.button(q, QRectF(self.side(24+i*(each+10), each), 382, each, 58), self.surahs[s].name, ('often', s), px=25)
        p.line(QRectF(30, 450, W-60, 32), w['ribbons'], 22, c['soft'], start); y = 486
        if not self.places.ribbons: self.para(q, QRectF(40, y, W-80, 100), w['none'], 23, c['ink'])
        for s, v in reversed(self.places.ribbons):
            u = self.surahs[s]; r = QRectF(24, y, W-48, 54); self.box(q, r); self.ribbon(q, self.side(40, 16), y-3, 40, 16); p.line(QRectF(self.side(70, 272), y, 272, 54), f"{u.name}, {w['verse'].format(n=v)}", 25, c['ink'], start); p.line(QRectF(self.side(352, 140), y-2, 140, 52), u.arabic, 28, c['ink'], end, arabic=True)
            x = self.side(506, 56); q.setPen(QPen(QColor(c['soft']), 3.5)); m = QPointF(x+28, y+27); [q.drawLine(m+QPointF(-10, -10*e), m+QPointF(10, 10*e)) for e in (-1, 1)]; self._spot(QRectF(x-6, y, 68, 54), ('take', s, v)); self._spot(r, ('open', s, v)); y += 60
        q.setPen(QPen(QColor(c['line']), 2)); q.drawLine(24, 798, W-24, 798); p.line(QRectF(30, 806, W-60, 32), w['shelf'], 22, c['soft'], start); each = (W-48-10)/2
        for i, k in enumerate(('surah', 'juz')): self.button(q, QRectF(self.side(24+i*(each+10), each), 840, each, 58), w['by_'+k], ('shelf', k), on=self.view == k, px=28)
        if self.view == 'surah':
            each = (W-48-20)/3
            for i in range(3): self.button(q, QRectF(self.side(24+i*(each+10), each), 916, each, 64), f'{i*EACH+1}–{(i+1)*EACH}', ('case', i), on=self.case == i, px=27)
        elif self.divisions:
            p.line(QRectF(30, 906, W-60, 30), w['division'], 21, c['soft']); n = len(self.divisions); each = (W-48-12*(n-1))/n
            for i, (d, text) in enumerate(self.divisions): self.button(q, QRectF(self.side(24+i*(each+12), each), 942, each, 54), text, ('divide', d), on=d == self.division)
    def para(self, q, box, text, px, colour): o = QtGui.QTextOption(MID); o.setTextDirection(Qt.LayoutDirection.RightToLeft if self.rtl else Qt.LayoutDirection.LeftToRight); q.setFont(self.p.font(px, bold=False)); q.setPen(QColor(colour)); q.drawText(box, text, o)
    # ---- while you read ----
    def reading(self, q):
        c, w, p = self.c, self.words, self.p; u = self.surahs[self.surah]; start = AL.AlignRight if self.rtl else AL.AlignLeft; end = AL.AlignLeft if self.rtl else AL.AlignRight; live = self.playing is None
        p.line(QRectF(self.side(30, 330), 12, 330, 80), u.name, 40, c['barink'], start); p.line(QRectF(self.side(370, 200), 4, 200, 90), u.arabic, 44, c['barink'], end, arabic=True)
        p.line(QRectF(30, 118, W-60, 30), self.about(self.surah), 20, c['soft'], bold=False); p.line(QRectF(30, 150, W-60, 44), f"{w['now'].format(n=self.verse, of=self.count)}  ·  {w['juz'].format(n=J.juz_of(self.surah, self.verse, self.division))}", 28, c['ink'])
        r = QRectF(20, 206, W-40, 660); self.box(q, r, thick=3); p.line(QRectF(40, 216, W-80, 44), w['repeat'], 30, c['ink'])
        for i, (k, name) in enumerate((('first', w['first']), ('last', w['last']))):
            y = 270+i*84; v = getattr(self, k); p.line(QRectF(self.side(44, 190), y, 190, 72), name, 25, c['ink'], start, bold=False); a, b, m = QRectF(self.side(250, 84), y, 84, 72), QRectF(self.side(472, 84), y, 84, 72), QRectF(self.side(342, 122), y, 122, 72)
            self.button(q, a, '\u2212', ('step', k, -1), px=44, live=live and v > 1); p.line(m, str(v), 42, c['ink']); self.button(q, b, '+', ('step', k, 1), px=44, live=live and v < self.count)
        for i, (k, name) in enumerate((('each', w['each']), ('whole', w['whole']))):
            y = 446+i*112; p.line(QRectF(44, y, W-88, 34), name, 25, c['ink'], start, bold=False)
            for j, n in enumerate(Repeat.TIMES): self.button(q, QRectF(self.side(40+j*131, 122), y+38, 122, 62), w['once'] if n == 1 else f'{n}×', ('set', k, n), on=getattr(self, k) == n, px=27, live=live or getattr(self, k) == n)
        y = 676; t = QRectF(self.side(44, 86), y+6, 86, 48); q.setPen(QPen(QColor(c['line']), 2)); q.setBrush(QColor(c['on'] if self.wait else c['faint'])); q.drawRoundedRect(t, 24, 24); q.setBrush(QColor(c['onink'] if self.wait else c['box'])); on = self.wait != self.rtl; q.drawEllipse(QRectF(t.right()-44 if on else t.x()+4, t.y()+4, 40, 40)); p.line(QRectF(self.side(148, 400), y, 400, 60), w['wait'], 25, c['ink'], start, bold=False)
        if live: self._spot(QRectF(24, y-4, W-48, 68), ('wait',))
        b = QRectF(40, 756, W-80, 92)
        if live: self.button(q, b, '\u25b6\ufe0e  '+w['listen'] if not self.rtl else w['listen']+'  \u25c0\ufe0e', ('listen',), px=36, fill=c['go'], ink=c['goink'])
        else:
            z = self.playing; self.box(q, b, fill=c['red'] if self.theme in ('colour', 'night') else c['go']); ink = '#ffffff' if self.theme in ('colour', 'night') else c['goink']; p.line(QRectF(60, 758, W-120, 52), '\u25a0  '+w['stop'], 32, ink); p.line(QRectF(60, 806, W-120, 34), w['turn'] if self.turn else '  ·  '.join([w['verse'].format(n=z.verse)]+([w['count'].format(n=z.said, of=z.each)] if z.each > 1 else [])+([w['round'].format(n=z.round, of=z.whole)] if z.whole > 1 else [])), 22, ink, bold=False); self._spot(b, ('stop',))
        there = (self.surah, self.verse) in self.places.ribbons; b = QRectF(self.side(40, 330), 890, 330, 88); self.box(q, b, thick=4 if there else 2); self.ribbon(q, self.side(58, 22), 886, 62, 22); p.line(QRectF(self.side(92, 266), 890, 266, 88), w['take' if there else 'leave'], 25, c['ink'], start); self._spot(b, ('ribbon',))
        self.button(q, QRectF(self.side(382, 178), 890, 178, 88), w['again'], ('again',), px=25, live=self.verse > 1 or self.surah in self.places.stops)
    # ---- touch ----
    def hit(self, p): k = min(self.width()/W, self.height()/H); q = QPointF((p.x()-(self.width()-W*k)/2)/k, (p.y()-(self.height()-H*k)/2)/k); return next((w for r, w in self.spots if r.contains(q)), None)
    def step(self, k, d):
        v = max(1, min(self.count, getattr(self, k)+d)); setattr(self, k, v)
        if self.first > self.last: self.first = self.last = v
        self.update()
    def _again(self):
        """A finger kept on + or - : on it goes, and faster after a while, for the long surahs."""
        self.times += 1; k, d = self.down; self.held.setInterval(90); self.step(k, d*(1 if self.times < 12 else 5))
    def mousePressEvent(self, e):
        h = self.hit(e.position())
        if h is None: return
        a = h[0]
        if a == 'step': self.down = h[1:]; self.times = 0; self.step(*h[1:]); self.held.start(420)
        elif a == 'open': self.opened.emit(h[1], h[2])
        elif a == 'often': self.opened.emit(h[1], self.places.back_to(h[1]))
        elif a == 'again': self.set_playing(None); self.again.emit()
        elif a == 'case': self.bookcase.emit(h[1])
        elif a == 'shelf': h[1] != self.view and self.shelf.emit(h[1])
        elif a == 'divide': h[1] != self.division and self.divided.emit(h[1])
        elif a == 'take': self.places.ribbon(h[1], h[2]); self.update(); self.changed.emit()
        elif a == 'ribbon': self.places.ribbon(self.surah, self.verse); self.update(); self.changed.emit()
        elif a == 'set': setattr(self, h[1], h[2]); self.update()
        elif a == 'wait': self.wait = not self.wait; self.update()
        elif a == 'listen': r = self.repeat(); self.set_playing(r); self.listen.emit(r)
        elif a == 'stop': self.set_playing(None); self.stopped.emit()
    def mouseReleaseEvent(self, _): self.held.stop(); self.down = None
    def hideEvent(self, e): super().hideEvent(e); self.held.stop()
