"""The 7" beside the study. While you choose: today's, the one you keep, and the headings. While a heading lies on the desk: its sheets. While you read: the meaning, large, and the book it is in.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given."""
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from .room import AL, MID, PAPER, RTL, Pen, load_words
from .sayings import HEADINGS
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#7a5a20', bar='#266864', barink='#fdf8ec', line='#d9b46a', box='#fffdf6', on='#266864', onink='#fdf8ec', go='#1e9e57', goink='#ffffff', faint='#8a7a5c'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#ffffff', on='#000000', onink='#ffffff', go='#000000', goink='#ffffff', faint='#555555'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#121212', on='#ffffff', onink='#000000', go='#ffffff', goink='#000000', faint='#aaaaaa')}

class Panel(QtWidgets.QWidget):
    def __init__(self, room, parent=None):
        """room: the HadithStudy on the big screen. It does whatever is tapped here."""
        super().__init__(parent); self.room = room; self.spots = []; self.held = None; self.setMinimumSize(150, 256); room.looked.connect(lambda _: self.update()); room.read.connect(lambda _: self.update()); room.changed.connect(self.update)
    def follow_theme(self): self.update()
    def button(self, q, r, text, what, fill=None, ink=None, px=28, live=True):
        c = self.c; q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(fill or c['box'])); q.drawRoundedRect(QRectF(r), 16, 16); self.p.line(QRectF(r).adjusted(12, 0, -12, 0), text, px, (ink or c['ink']) if live else c['faint']); live and self.spots.append((QRectF(r), what))
    def paintEvent(self, _):
        m = self.room; c = self.c = THEMES[m.theme]; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f = min(self.width()/W, self.height()/H); self.fit = f, (self.width()-W*f)/2, (self.height()-H*f)/2; q.translate(*self.fit[1:]); q.scale(f, f); self.spots = []; self.p = Pen(q, m.face, m.arabic, m.rtl); self.rtl = m.rtl
        q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); self.p.line(QRectF(30, 8, W-60, 76), m.name(m.cat) if m.cat else m.words['title'], 42, c['barink'])
        if m.theme != 'colour': q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        (self.reading if m.key else self.sheets if m.cat else self.choosing)(q, c, m.words, m); q.end()
    def side(self, x, w): return W-x-w if self.rtl else x
    def slip(self, q, y, h, head, key):
        """Today's, or the one that is kept: how it begins, and where it is from."""
        c, p, m = self.c, self.p, self.room; r = QRectF(24, y, W-48, h); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 16, 16); p.line(QRectF(44, y+8, W-88, 32), head, 23, c['soft'])
        if key is None: p.text(QRectF(48, y+42, W-96, h-52), m.words['none'], 24, c['ink'], bold=False); return
        text, lang = m.sayings.meaning(key, m.lang); p.text(QRectF(48, y+42, W-96, h-52), text, 25, c['ink'], bold=False, least=21, rtl=lang in RTL); self.spots.append((r, ('open', key)))
    def choosing(self, q, c, w, m):
        if m.today: self.slip(q, 106, 160, w['today'], m.today)
        self.slip(q, 278, 150, w['kept'], m.kept); self.p.line(QRectF(30, 436, W-60, 36), w['headings'], 24, c['soft']); y = 476
        for i, k in enumerate(HEADINGS): self.button(q, QRectF(self.side(24+(i % 2)*281, 271), y+(i//2)*60, 271, 53), m.name(k), ('heading', k), px=25)
    def sheets(self, q, c, w, m):
        keys = m.sayings.under(m.cat); start = AL.AlignRight if self.rtl else AL.AlignLeft; h = min(110, 790/max(1, len(keys)))
        for i, k in enumerate(keys):
            r = QRectF(24, 108+i*h, W-48, h-9); q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 14, 14); t = w['titles'].get(k); text, lang = m.sayings.meaning(k, m.lang); b = r.adjusted(18, 6, -18, -6); self.spots.append((r, ('open', k)))
            if t: self.p.line(QRectF(b.x(), b.y(), b.width(), b.height()*.58), t, min(29, h*.30), c['ink'], start); self.p.line(QRectF(b.x(), b.y()+b.height()*.56, b.width(), b.height()*.40), m.ref(k), min(20, h*.21), c['faint'], start, bold=False)
            else: self.p.text(b, text, min(24, h*.27), c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False, least=int(min(20, h*.24)), rtl=lang in RTL)
        self.button(q, QRectF(24, 922, W-48, 80), w['cabinet'], ('back',), c['on'], c['onink'], 30)
    def reading(self, q, c, w, m):
        key = m.key; text, lang = m.sayings.meaning(key, m.lang); p = self.p; row = m.row; i = row.index(key); p.line(QRectF(30, 104, W-60, 44), w['titles'].get(key) or w['meaning'], 32, c['soft']); r = QRectF(24, 156, W-48, 520); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 18, 18); p.text(r.adjusted(24, 16, -24, -16), text, 38, c['ink'], bold=False, least=20, rtl=lang in RTL)
        p.line(QRectF(30, 686, W-60, 40), m.ref(key), 28, c['ink']); mine = key == m.kept; self.button(q, QRectF(24, 740, W-48, 82), w['let_go'] if mine else w['keep'], ('keep', None if mine else key), None if mine else c['go'], None if mine else c['goink'], 32)
        if len(row) > 1:
            for k, s, x, ok in ((-1, w['before'], 24, i > 0), (1, w['after'], 306, i+1 < len(row))): self.button(q, QRectF(self.side(x, 270), 834, 270, 78), s, ('turn', k), px=29, live=ok)
        self.button(q, QRectF(24, 924, W-48, 80), w['back'] if m.cat else w['cabinet'], ('back',), c['on'], c['onink'], 30)
    def at(self, e): k, x, y = self.fit; p = QPointF((e.position().x()-x)/k, (e.position().y()-y)/k); return next((n for r, n in self.spots if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.at(e)
    def mouseReleaseEvent(self, e):
        n = self.at(e); m = self.room
        if n and n == self.held: {'open': lambda k: m.open(k), 'heading': lambda k: m.open_heading(k), 'back': m.go_back, 'keep': m.keep, 'turn': m.turn}[n[0]](*n[1:])
        self.held = None
