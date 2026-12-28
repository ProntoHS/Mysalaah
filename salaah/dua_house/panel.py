"""The 7" beside the street: what is yours. The du'a for this time of day, whole, with its meaning; the ones you keep; and the last one you opened. With a du'a open: the word that is being said, large, and the buttons.
The places and their du'as are only on the big screen. A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given."""
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
from .room import AL, MID, MOST, PAPER, Lines, REPEATS, RTL, Pen, arabic, mark, play_mark
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#986c28', bar='#266864', barink='#fdf8ec', line='#d99a2b', box='#f3e6c6', paper='#fffdf6', button='#266864', buttonink='#fdf8ec'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#f0f0f0', paper='#ffffff', button='#ffffff', buttonink='#000000'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#1e1e1e', paper='#121212', button='#000000', buttonink='#ffffff')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', bar='#1d4541', barink='#fdf8ec', line='#8a6a3a', box='#1b1611', paper='#15110c')
SAID = QRectF(30, 108, W-60, 372)       # where the word being said goes

class Panel(QtWidgets.QWidget):
    def __init__(self, room, parent=None, close=None):
        """room: the DuaHouse on the big screen. It does whatever is tapped here. close: a Close button here; None: if there is one on the street."""
        super().__init__(parent); self.room = room; self.close_button = room.close_button if close is None else close; self.spots = []; self.held = None; self.kept_plan = None, 0., None; self.setMinimumSize(150, 256); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); [s.connect(lambda *_: self.update()) for s in (room.looked, room.read, room.changed, room.voice.changed)]; room.voice.word.connect(lambda _: self.update(self.out(SAID)))
    def follow_theme(self): self.update()
    @property
    def fit(self): f = min(self.width()/W, self.height()/H); return f, (self.width()-W*f)/2, (self.height()-H*f)/2
    def out(self, r): f, x, y = self.fit; return QRectF(x+r.x()*f, y+r.y()*f, r.width()*f, r.height()*f).toAlignedRect()
    def side(self, x, w): return W-x-w if self.rtl else x
    def box(self, q, r, fill, edge=3., round_=18): q.setPen(QPen(QColor(self.c['line']), edge)); q.setBrush(QColor(fill)); q.drawRoundedRect(QRectF(r), round_, round_)
    def button(self, q, r, text, what, back=None, ink=None, px=30, sign=None, live=True):
        c = self.c; r = QRectF(r); plain = self.room.theme not in ('colour', 'night'); q.setPen(QPen(QColor(c['line']), 3) if plain or not live else Qt.PenStyle.NoPen); q.setBrush(QColor(back or c['button']) if live else QColor(c['bg'])); q.drawRoundedRect(r, 16, 16); i = (ink or c['buttonink']) if live else c['soft']; t = r.adjusted(14, 0, -14, 0)
        if sign is not None: k = r.height(); mark(q, QRectF(r.right()-k-4 if self.rtl else r.x()+4, r.y(), k, k), i, sign); t = r.adjusted(14, 0, -k, 0) if self.rtl else r.adjusted(k, 0, -14, 0)
        self.p.line(t, text, px, i)
        if live: self.spots.append((r, what))
    def paintEvent(self, e):
        m = self.room; c = self.c = THEMES[m.theme]; self.d = PAPER[m.theme]; q = QtGui.QPainter(self); q.setClipRect(e.rect()); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f, x, y = self.fit; q.translate(x, y); q.scale(f, f); self.p = Pen(q, m.face, m.arabic, m.rtl); self.rtl = m.rtl
        if m.key and self.out(SAID).contains(e.rect()): self.said(q, c, m.words, m); q.end(); return
        self.spots = []; q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); self.p.line(QRectF(30, 8, W-60, 76), m.title(m.key) if m.key else m.name(m.kind) if m.kind else m.words['title'], 42, c['barink'])
        if m.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        (self.saying if m.key else self.yours)(q, c, m.words, m); q.end()
    def tall(self): return 36+max(84, 57*len(self.room.kept))
    def yours(self, q, c, w, m):
        """The du'a for now takes all the room that the ones you keep leave, so that all of it is there, as large as it can be."""
        p = self.p; start = AL.AlignRight if self.rtl else AL.AlignLeft; end = 922 if m.kind else 926 if m.last or self.close_button else 1008; low = end-self.tall(); k = m.now
        if k: p.line(QRectF(30, 98, W-60, 38), f"{w['now']}: {w['now_kinds'][m.now_kind]}", 25, c['soft'], start); self.today(q, QRectF(24, 138, W-48, low-14-138), k)
        self.mine(q, low)
        if m.kind: self.button(q, QRectF(24, 930, W-48, 78), w['house'], ('back',), px=32); return
        n = 356 if self.close_button else W-48
        if m.last: p.line(QRectF(30, 928, W-60, 28), w['last'], 21, c['soft'], start); r = QRectF(self.side(24, n), 958, n, 54); self.box(q, r, c['paper'], 2.5, 14); p.line(r.adjusted(16, 0, -16, 0), m.title(m.last), 25, c['ink']); self.spots.append((r, ('open', m.last)))
        if self.close_button: n = 184 if m.last else W-48; self.button(q, QRectF(self.side(W-24-n, n), 958, n, 54), w['close'], ('close',), px=27)
    def today(self, q, r, k):
        """A du'a on a card: its title, all of its Arabic, its meaning and its book, and a button to hear it. If there is not room for both, the meaning is left out, and never a part of either."""
        c, p, m = self.c, self.p, self.room; self.box(q, r, c['paper']); y = r.y()+8; y += p.text(QRectF(r.x()+20, y, r.width()-40, 74), m.title(k), 29, c['ink'], AL.AlignHCenter | AL.AlignTop, least=21, rtl=self.rtl)+4; foot = r.bottom()-70; self.spots.append((r, ('open', k)))
        words = m.duas.words(k); text, lang = m.duas.meaning(k, m.lang); text = '' if m.arabic_only else text; room = foot-y; box = lambda h: QRectF(r.x()+18, y+4, r.width()-36, h-8); key = k, room, m.lang, m.arabic, m.arabic_only, m.face
        if self.kept_plan[0] != key:
            f = p.font(17, bold=False); need = QtGui.QFontMetricsF(f).boundingRect(QRectF(0, 0, r.width()-48, 9999), Qt.TextFlag.TextWordWrap.value, text).height()*(1.25 if lang in RTL else 1.06) if text else 0.; part = max(need+10, min(room*.42, need*3.4)) if text else 0.
            lines = Lines(words, box(room-part), m.arabic, 92, 26)
            if text and lines.high > box(room-part).height()+1: part = need+10; lines = Lines(words, box(room-part), m.arabic, 92, 22)
            if text and lines.high > box(room-part).height()+1: part = 0.; lines = Lines(words, box(room), m.arabic, 92, 16)
            self.kept_plan = key, part, lines
        _, part, lines = self.kept_plan; lines.paint(q, c['ink'])
        if part: q.setPen(QPen(QColor(c['line']), 2)); x = r.center().x(); q.drawLine(QPointF(x-70, foot-part), QPointF(x+70, foot-part)); p.text(QRectF(r.x()+24, foot-part+4, r.width()-48, part-4), text, 35, c['ink'], bold=False, least=15, rtl=lang in RTL)
        d = self.d; n = 250; p.line(QRectF(self.side(r.x()+18, n), foot+8, n, 50), m.ref(k), 21, c['soft'], AL.AlignRight if self.rtl else AL.AlignLeft, bold=False); self.spots.insert(0, None); live = not m.hushed; n = r.width()-300; self.button(q, QRectF(self.side(r.right()-n-14, n), foot+4, n, 56), m.words['listen'], ('play', k), d['go'], d['goon'], 29, False, live); self.spots.pop(0); self.spots.insert(0, self.spots.pop()) if live else None
    def mine(self, q, y):
        """The ones you keep, the newest first."""
        c, p, m = self.c, self.p, self.room; start = AL.AlignRight if self.rtl else AL.AlignLeft; p.line(QRectF(30, y, W-60, 34), m.words['kept'], 25, c['soft'], start); y += 36
        if not m.kept: p.text(QRectF(44, y, W-88, 78), m.words['none'], 25, c['ink'], bold=False, rtl=self.rtl); return
        for k in m.kept:
            r = QRectF(24, y, W-48, 52); self.box(q, r, c['paper'], 2.5, 14); p.line(QRectF(self.side(44, W-150), y, W-150, 52), m.title(k), 25, c['ink'], start); v = QPointF(self.side(W-88, 56)+28, y+26); q.setPen(QPen(QColor(c['soft']), 3.5)); [q.drawLine(v+QPointF(-10, -10*e), v+QPointF(10, 10*e)) for e in (-1, 1)]
            self.spots.append((QRectF(self.side(W-94, 70), y, 70, 52), ('let_go', k))); self.spots.append((QRectF(self.side(24, W-118), y, W-118, 52), ('open', k))); y += 57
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
        self.button(q, QRectF(30, 494, W-60, 88), w['stop'] if a else w['listen'], ('listen',), *(stop if a else (d['go'], d['goon'])), 40, a, live); self.button(q, QRectF(30, 592, W-60, 76), w['stop'] if b else w['turns'], ('turns',), *(stop if b else (d['go'], d['goon'])), 34, b, live)
        for j, n in enumerate(REPEATS): on = n == m.repeat; self.button(q, QRectF(self.side(30+j*184, 172), 678, 172, 66), w['times'][str(n)], ('repeat', n), (c['line'] if m.theme in ('colour', 'night') else c['ink']) if on else c['box'], (c['bg'] if m.theme not in ('colour', 'night') else c['ink']) if on else c['ink'], 28)
        mine = m.key in m.kept; self.button(q, QRectF(30, 754, W-60, 72), w['let_go'] if mine else w['keep_full'] if len(m.kept) == MOST else w['keep'], ('let_go' if mine else 'keep', m.key), c['paper'], c['ink'], 29); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(QRectF(30, 754, W-60, 72), 16, 16)
        for n, s, x, ok in ((-1, w['before'], 30, i > 0), (1, w['after'], 306, i+1 < len(row))): self.button(q, QRectF(self.side(x, 264), 838, 264, 74), s, ('turn', n), px=30, live=ok)
        self.button(q, QRectF(30, 928, W-60, 78), w['back'], ('back',), px=32)
    def at(self, e): k, x, y = self.fit; p = QPointF((e.position().x()-x)/k, (e.position().y()-y)/k); return next((n for r, n in self.spots if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.at(e)
    def mouseReleaseEvent(self, e):
        n = self.at(e); held, self.held = self.held, None
        if n and n == held: self.room.do(n)
