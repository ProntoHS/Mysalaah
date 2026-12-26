"""The 7" beside the house. In the street: the du'a for now, and every place. In a place: its du'as, each with a play mark. With a du'a open: the word that is being said, large, and the buttons.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given. Everything here can be done on the big screen too."""
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from .places import KINDS
from .room import AL, MID, PAPER, REPEATS, RTL, Pen, arabic, mark, play_mark
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#986c28', bar='#266864', barink='#fdf8ec', line='#d99a2b', box='#f3e6c6', paper='#fffdf6', button='#266864', buttonink='#fdf8ec'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#f0f0f0', paper='#ffffff', button='#ffffff', buttonink='#000000'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#1e1e1e', paper='#121212', button='#000000', buttonink='#ffffff')}
SAID = QRectF(30, 116, W-60, 420)       # where the word being said goes

class Panel(QtWidgets.QWidget):
    def __init__(self, room, parent=None):
        """room: the DuaHouse on the big screen. It does whatever is tapped here."""
        super().__init__(parent); self.room = room; self.spots = []; self.held = None; self.setMinimumSize(150, 256); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); [s.connect(lambda *_: self.update()) for s in (room.looked, room.read, room.changed, room.voice.changed)]; room.voice.word.connect(lambda _: self.update(self.out(SAID)))
    def follow_theme(self): self.update()
    @property
    def fit(self): f = min(self.width()/W, self.height()/H); return f, (self.width()-W*f)/2, (self.height()-H*f)/2
    def out(self, r): f, x, y = self.fit; return QRectF(x+r.x()*f, y+r.y()*f, r.width()*f, r.height()*f).toAlignedRect()
    def side(self, x, w): return W-x-w if self.rtl else x
    def box(self, q, r, fill, edge=3., round_=18): q.setPen(QPen(QColor(self.c['line']), edge)); q.setBrush(QColor(fill)); q.drawRoundedRect(QRectF(r), round_, round_)
    def button(self, q, r, text, what, back=None, ink=None, px=30, sign=None, live=True):
        c = self.c; r = QRectF(r); plain = self.room.theme != 'colour'; q.setPen(QPen(QColor(c['line']), 3) if plain or not live else Qt.PenStyle.NoPen); q.setBrush(QColor(back or c['button']) if live else QColor(c['bg'])); q.drawRoundedRect(r, 16, 16); i = (ink or c['buttonink']) if live else c['soft']; t = r.adjusted(14, 0, -14, 0)
        if sign is not None: k = r.height(); mark(q, QRectF(r.right()-k-4 if self.rtl else r.x()+4, r.y(), k, k), i, sign); t = r.adjusted(14, 0, -k, 0) if self.rtl else r.adjusted(k, 0, -14, 0)
        self.p.line(t, text, px, i)
        if live: self.spots.append((r, what))
    def paintEvent(self, e):
        m = self.room; c = self.c = THEMES[m.theme]; self.d = PAPER[m.theme]; q = QtGui.QPainter(self); q.setClipRect(e.rect()); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f, x, y = self.fit; q.translate(x, y); q.scale(f, f); self.p = Pen(q, m.face, m.arabic, m.rtl); self.rtl = m.rtl
        if m.key and self.out(SAID).contains(e.rect()): self.said(q, c, m.words, m); q.end(); return
        self.spots = []; q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); self.p.line(QRectF(30, 8, W-60, 76), m.title(m.key) if m.key else m.name(m.kind) if m.kind else m.words['title'], 42, c['barink'])
        if m.theme != 'colour': q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        (self.saying if m.key else self.cards if m.kind else self.street)(q, c, m.words, m); q.end()
    def street(self, q, c, w, m):
        p, k = self.p, m.now; go = self.d
        if k:
            r = QRectF(30, 112, W-60, 178); self.box(q, r, c['box']); self.spots.append((r, ('open', k))); b = QRectF(self.side(48, 116), 143, 116, 116); play_mark(q, b, go['go'], go['goon']); self.spots.insert(0, (b.adjusted(-12, -12, 12, 12), ('play', k))); x = self.side(184, W-184-46); n = W-184-46
            p.line(QRectF(x, 122, n, 40), f"{w['now']}: {w['now_kinds'][m.now_kind]}", 25, c['soft']); p.text(QRectF(x, 160, n, 58), m.title(k), 27, c['ink'], rtl=self.rtl); m.begins(p, QRectF(x, 214, n, 68), k, 37, c['ink'])
        p.line(QRectF(30, 298, W-60, 38), w['places'], 26, c['soft']); y = 340; g = 65 if m.close_button else 73
        for i, k in enumerate(KINDS): self.button(q, QRectF(self.side(30+(i % 2)*276, 264), y+(i//2)*g, 264, g-9), m.name(k), ('place', k), px=28)
        if m.close_button: self.button(q, QRectF(30, 938, W-60, 70), w['close'], ('close',), c['paper'] if m.theme == 'colour' else None, c['ink'], 30); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(QRectF(30, 938, W-60, 70), 16, 16)
    def cards(self, q, c, w, m):
        keys = m.duas.under(m.kind); h = min(150, 800/max(1, len(keys))); go = self.d; p = self.p
        for i, k in enumerate(keys):
            r = QRectF(30, 112+i*h, W-60, h-10); self.box(q, r, c['paper'], 2.5, 14); s = min(78, r.height()-16); b = QRectF(self.side(42, s), r.center().y()-s/2, s, s); play_mark(q, b, go['go'], go['goon']); self.spots += [(b.adjusted(-8, -8, 8, 8), ('play', k)), (r, ('open', k))]; x = 54+s; n = W-x-44; x = self.side(x, n); p.line(QRectF(x, r.y()+r.height()*.06, n, r.height()*.36), m.title(k), 27, c['ink']); m.begins(p, QRectF(x, r.y()+r.height()*.40, n, r.height()*.58), k, min(42, h*.34), c['ink'])
        self.button(q, QRectF(30, 928, W-60, 78), w['house'], ('back',), px=32)
    def said(self, q, c, w, m):
        """The word that is being said; while it is quiet, what the du'a means."""
        v = m.voice; p = self.p; r = SAID; q.fillRect(r.adjusted(-6, -6, 6, 6), QColor(c['bg'])); self.box(q, r, c['paper'])
        if v.busy:
            mine = v.state == 'turn'; col = self.d['yours' if mine else 'said']; t = w['your_turn'] if mine else w['mute'] if v.mute else w['my_turn']; t += '  ·  '+w['again'].format(n=v.round, of=v.rounds) if v.rounds > 1 else ''; p.line(QRectF(r.x()+20, r.y()+14, r.width()-40, 44), t, 30, col)
            if v.at >= 0: arabic(p, QRectF(r.x()+20, r.y()+66, r.width()-40, r.height()-84), m.duas.words(m.key)[v.at], 170, col)
            return
        text, lang = m.duas.meaning(m.key, m.lang); p.text(r.adjusted(24, 16, -24, -60), '' if m.arabic_only else text, 38, c['ink'], bold=False, least=19, rtl=lang in RTL); p.line(QRectF(r.x()+20, r.bottom()-52, r.width()-40, 40), m.ref(m.key), 25, c['soft'], bold=False)
    def saying(self, q, c, w, m):
        self.said(q, c, w, m); v = m.voice; d = self.d; live = not m.hushed; stop = d['stop'], '#ffffff' if m.theme != 'dark' else '#000000'; a, b = v.busy and not v.mine, v.busy and v.mine; row = m.row; i = row.index(m.key)
        self.button(q, QRectF(30, 554, W-60, 96), w['stop'] if a else w['listen'], ('listen',), *(stop if a else (d['go'], d['goon'])), 40, a, live); self.button(q, QRectF(30, 660, W-60, 84), w['stop'] if b else w['turns'], ('turns',), *(stop if b else (d['go'], d['goon'])), 34, b, live)
        for j, n in enumerate(REPEATS): on = n == m.repeat; self.button(q, QRectF(self.side(30+j*184, 172), 756, 172, 72), w['times'][str(n)], ('repeat', n), (c['line'] if m.theme == 'colour' else c['ink']) if on else c['box'], (c['bg'] if m.theme != 'colour' else c['ink']) if on else c['ink'], 28)
        for n, s, x, ok in ((-1, w['before'], 30, i > 0), (1, w['after'], 306, i+1 < len(row))): self.button(q, QRectF(self.side(x, 264), 840, 264, 76), s, ('turn', n), px=30, live=ok)
        self.button(q, QRectF(30, 928, W-60, 78), w['back'], ('back',), px=32)
    def at(self, e): k, x, y = self.fit; p = QPointF((e.position().x()-x)/k, (e.position().y()-y)/k); return next((n for r, n in self.spots if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.at(e)
    def mouseReleaseEvent(self, e):
        n = self.at(e); held, self.held = self.held, None
        if n and n == held: self.room.do(n)
