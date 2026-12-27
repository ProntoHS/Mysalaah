"""The 7" beside the study: what is yours. While you choose: today's hadith, large; the ones you keep; and the last one you opened. While you read: the meaning, large, and the book it is in.
The headings and the sheets under them are only on the big screen. A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given."""
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from .room import AL, MID, MOST, RTL, Pen
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#7a5a20', bar='#266864', barink='#fdf8ec', line='#d9b46a', box='#fffdf6', on='#266864', onink='#fdf8ec', go='#1e9e57', goink='#ffffff', faint='#8a7a5c'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#ffffff', on='#000000', onink='#ffffff', go='#000000', goink='#ffffff', faint='#555555'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#121212', on='#ffffff', onink='#000000', go='#ffffff', goink='#000000', faint='#aaaaaa')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', bar='#1d4541', barink='#fdf8ec', line='#8a6a3a', box='#1b1611', on='#266864', faint='#8a7a5c')

class Panel(QtWidgets.QWidget):
    def __init__(self, room, parent=None):
        """room: the HadithStudy on the big screen. It does whatever is tapped here."""
        super().__init__(parent); self.room = room; self.spots = []; self.held = None; self.setMinimumSize(150, 256); room.looked.connect(lambda _: self.update()); room.read.connect(lambda _: self.update()); room.changed.connect(self.update)
    def follow_theme(self): self.update()
    def button(self, q, r, text, what, fill=None, ink=None, px=28, live=True):
        c = self.c; q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(fill or c['box'])); q.drawRoundedRect(QRectF(r), 16, 16); self.p.line(QRectF(r).adjusted(12, 0, -12, 0), text, px, (ink or c['ink']) if live else c['faint']); live and self.spots.append((QRectF(r), what))
    def paintEvent(self, _):
        m = self.room; c = self.c = THEMES[m.theme]; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f = min(self.width()/W, self.height()/H); self.fit = f, (self.width()-W*f)/2, (self.height()-H*f)/2; q.translate(*self.fit[1:]); q.scale(f, f); self.spots = []; self.p = Pen(q, m.face, m.arabic, m.rtl); self.rtl = m.rtl
        q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); self.p.line(QRectF(30, 8, W-60, 76), m.name(m.cat) if m.cat and (m.key is None or m.key in m.sayings.under(m.cat)) else m.words['title'], 42, c['barink'])
        if m.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        (self.reading if m.key else self.sheets if m.cat else self.choosing)(q, c, m.words, m); q.end()
    def side(self, x, w): return W-x-w if self.rtl else x
    def title(self, key):
        """Its short title; in a language without one, the book it is in."""
        return self.room.words['titles'].get(key) or self.room.ref(key)
    def choosing(self, q, c, w, m):
        """Today's hadith takes all the room that the ones you keep leave, so that it is always whole and as large as it can be."""
        p = self.p; start = AL.AlignRight if self.rtl else AL.AlignLeft; key = m.today; end = 922 if m.last else 1008; low = end-self.tall(); p.line(QRectF(30, 100, W-60, 36), w['today'], 25, c['soft'], start)
        if key:
            b = low-14; r = QRectF(24, 138, W-48, b-138); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 18, 18); t = w['titles'].get(key); y = 148
            if t: y += p.text(QRectF(46, y, W-92, 78), t, 31, c['ink'], AL.AlignHCenter | AL.AlignTop, least=22, rtl=self.rtl)+4
            text, lang = m.sayings.meaning(key, m.lang); p.text(QRectF(40, y, W-80, b-70-y), text, 37, c['ink'], bold=False, least=16, rtl=lang in RTL); p.line(QRectF(self.side(44, 250), b-62, 250, 50), m.ref(key), 22, c['soft'], start); self.button(q, QRectF(self.side(306, W-342), b-64, W-342, 54), w['open'], ('open', key), c['go'], c['goink'], 29)
        self.mine(q, low)
        if m.last: p.line(QRectF(30, 928, W-60, 30), w['last'], 21, c['soft'], start); self.button(q, QRectF(24, 960, W-48, 52), self.title(m.last), ('open', m.last), px=25)
    def tall(self): return 36+max(92, 57*len(self.room.kept))
    def mine(self, q, y):
        """The ones you keep, the newest first."""
        c, p, m = self.c, self.p, self.room; start = AL.AlignRight if self.rtl else AL.AlignLeft; p.line(QRectF(30, y, W-60, 36), m.words['kept'], 25, c['soft'], start); y += 36
        if not m.kept: p.text(QRectF(44, y, W-88, 86), m.words['none'], 25, c['ink'], bold=False, rtl=self.rtl); return
        for k in m.kept:
            r = QRectF(24, y, W-48, 52); q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 14, 14); p.line(QRectF(self.side(44, W-150), y, W-150, 52), self.title(k), 25, c['ink'], start); x = self.side(W-88, 56); v = QPointF(x+28, y+26); q.setPen(QPen(QColor(c['soft']), 3.5)); [q.drawLine(v+QPointF(-10, -10*e), v+QPointF(10, 10*e)) for e in (-1, 1)]
            self.spots.append((QRectF(self.side(W-94, 70), y, 70, 52), ('let_go', k))); self.spots.append((QRectF(self.side(24, W-118), y, W-118, 52), ('open', k))); y += 57
    def sheets(self, q, c, w, m):
        n = len(m.sayings.under(m.cat)); self.p.line(QRectF(30, 112, W-60, 44), w['one'] if n == 1 else w['sheets'].format(n=n), 32, c['ink']); self.p.text(QRectF(44, 160, W-88, 80), w['touch'], 25, c['soft'], bold=False, rtl=self.rtl); self.mine(q, 270)
        self.button(q, QRectF(24, 922, W-48, 80), w['cabinet'], ('back',), c['on'], c['onink'], 30)
    def reading(self, q, c, w, m):
        key = m.key; text, lang = m.sayings.meaning(key, m.lang); p = self.p; row = m.row; i = row.index(key); p.line(QRectF(30, 104, W-60, 44), w['titles'].get(key) or w['meaning'], 32, c['soft']); r = QRectF(24, 156, W-48, 520); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 18, 18); p.text(r.adjusted(24, 16, -24, -16), text, 38, c['ink'], bold=False, least=20, rtl=lang in RTL)
        p.line(QRectF(30, 686, W-60, 40), m.ref(key), 28, c['ink']); mine = key in m.kept; self.button(q, QRectF(24, 740, W-48, 82), w['let_go'] if mine else w['keep_full'] if len(m.kept) == MOST else w['keep'], ('let_go' if mine else 'keep', key), None if mine else c['go'], None if mine else c['goink'], 32)
        if len(row) > 1:
            for k, s, x, ok in ((-1, w['before'], 24, i > 0), (1, w['after'], 306, i+1 < len(row))): self.button(q, QRectF(self.side(x, 270), 834, 270, 78), s, ('turn', k), px=29, live=ok)
        self.button(q, QRectF(24, 924, W-48, 80), w['back'] if m.cat else w['cabinet'], ('back',), c['on'], c['onink'], 30)
    def at(self, e): k, x, y = self.fit; p = QPointF((e.position().x()-x)/k, (e.position().y()-y)/k); return next((n for r, n in self.spots if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.at(e)
    def mouseReleaseEvent(self, e):
        n = self.at(e); m = self.room
        if n and n == self.held: {'open': lambda k: m.open(k), 'heading': lambda k: m.open_heading(k), 'back': m.go_back, 'keep': m.keep, 'let_go': m.let_go, 'turn': m.turn}[n[0]](*n[1:])
        self.held = None
