"""The 7" beside the picture map: the five as a list, with the same numbers; further away; and for the one that is open, the star and its Jumu'ah time.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given. Everything here can be done on the big screen too, except Close."""
from .qt import Qt, QtCore, QtGui, QtWidgets
from .page import AL, LEFT, MID, Pen, badge, clock, star
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#8a5f1e', bar='#266864', barink='#fdf8ec', line='#d99a2b', box='#f3e6c6', paper='#fffdf6', button='#266864', buttonink='#fdf8ec', go='#1e9e57', goon='#ffffff', pale='#e4f1e4', pick='#d99a2b', pickon='#20463f', star='#e8a72f', staredge='#7a5412'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#eeeeee', paper='#ffffff', button='#ffffff', buttonink='#000000', go='#000000', goon='#ffffff', pale='#eeeeee', pick='#000000', pickon='#ffffff', star='#000000', staredge='#000000'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#2a2a2a', paper='#0c0c0c', button='#000000', buttonink='#ffffff', go='#ffffff', goon='#000000', pale='#262626', pick='#ffffff', pickon='#000000', star='#ffffff', staredge='#ffffff')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', bar='#1d4541', barink='#fdf8ec', line='#8a6a3a', box='#1b1611', paper='#15110c', pale='#262019', pick='#266864', pickon='#fdf8ec', staredge='#f1e2c6')

class Panel(QtWidgets.QWidget):
    def __init__(self, page, parent=None):
        """page: the LocalMosques on the big screen. It does whatever is tapped here."""
        super().__init__(parent); self.room = page; self.spots = []; self.held = None; self.setMinimumSize(150, 256); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); page.told.connect(self.update)
    def follow_theme(self): self.update()
    @property
    def fit(self): f = min(self.width()/W, self.height()/H); return f, (self.width()-W*f)/2, (self.height()-H*f)/2
    def mir(self, r): return QRectF(W-r.right(), r.y(), r.width(), r.height()) if self.rtl else r
    def button(self, q, r, text, what, back=None, ink=None, px=30, live=True):
        c = self.c; r = self.mir(QRectF(r)); plain = self.room.theme not in ('colour', 'night'); q.setPen(QPen(QColor(c['line']), 3) if plain or not live or back == c['paper'] else Qt.PenStyle.NoPen); q.setBrush(QColor(back or c['button']) if live else QColor(c['bg'])); q.drawRoundedRect(r, 16, 16); self.p.line(r.adjusted(14, 0, -14, 0), text, px, (ink or c['buttonink']) if live else c['soft'])
        if live: self.spots.append((r, what))
    def paintEvent(self, e):
        m = self.room; c = self.c = THEMES[m.theme]; w = m.words; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f, x, y = self.fit; q.translate(x, y); q.scale(f, f); self.rtl = m.rtl; self.p = p = Pen(q, m.face, m.rtl); self.spots = []
        q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); p.line(QRectF(30, 8, W-60, 76), w['title'], 42, c['barink'])
        if m.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        if m.empty: p.text(QRectF(50, 200, W-100, 500), w['no_place' if m.lat is None or m.lon is None else 'none'], 36, c['ink'])
        else: self.five(q, c, w, m, p)
        if m.close_button: self.button(q, QRectF(30, 936, W-60, 70), w['close'], ('close',), c['paper'], c['ink'], 30)
        q.end()
    def five(self, q, c, w, m, p):
        al = AL.AlignRight if self.rtl else LEFT; s = 0 if m.close_button else 16
        for i, (n, d, x) in enumerate(m.shown):
            on = x.key == m.key; mine = x.key == m.ours; r = QRectF(30, 106+i*(106+s), W-60, 98+s); q.setPen(QPen(QColor(c['line']), 5 if on else 2.5)); q.setBrush(QColor(c['box'] if on else c['paper'])); q.drawRoundedRect(r, 16, 16); self.spots.append((r, ('pick', x.key)))
            b = self.mir(QRectF(44, r.center().y()-27, 54, 54)); badge(q, p, b.center(), 26, str(n), c['pick'] if on else c['bar'], c['pickon'] if on else c['barink']); k = W-60-84-(64 if mine else 16)
            if mine: star(q, self.mir(QRectF(W-30-60, r.center().y()-25, 50, 50)).center(), 21, c['star'], c['staredge'])
            z, h = p.fit(k, 60+s, x.name, 27, least=17); g = (r.height()-h-32)/2; p.text(self.mir(QRectF(114, r.y()+g, k, h+2)), x.name, z, c['ink'], al, rtl=False); p.line(self.mir(QRectF(114, r.y()+g+h, k, 32)), m.how_far(d), 23, c['soft'], al)
        y = 640+s*5; self.button(q, QRectF(30, y, 262, 62), w['nearer'], ('turn', -1), live=m.page > 0); self.button(q, QRectF(308, y, 262, 62), w['further'], ('turn', 1), live=m.page < m.pages-1)
        y += 76; mine = m.key == m.ours; r = QRectF(30, y, W-60, 64); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'] if mine else c['paper'])); q.drawRoundedRect(r, 32, 32); star(q, self.mir(QRectF(46, y+7, 50, 50)).center(), 21, c['star'], c['staredge'], mine); p.line(self.mir(QRectF(108, y, W-60-100, 64)), w['ours'] if mine else w['make_ours'], 30, c['ink'], al); self.spots.append((r, ('star',)))
        y += 78; r = QRectF(30, y, W-60, 120); at = m.time_of(m.key)
        if not mine: p.text(r.adjusted(20, 0, -20, -10), w['star_hint'], 28, c['soft'])
        elif m.editing is not None:
            self.button(q, QRectF(30, y, 92, 120), '−', ('step', -1), px=60); self.button(q, QRectF(290, y, 92, 120), '+', ('step', 1), px=60); p.line(self.mir(QRectF(126, y+6, 160, 34)), w['jumuah'], 26, c['soft']); p.line(self.mir(QRectF(126, y+38, 160, 74)), clock(m.editing), 56, c['ink'], rtl=False); self.button(q, QRectF(398, y, 172, 120 if at is None else 66), w['done'], ('done',), c['go'], c['goon'])
            if at is not None: self.button(q, QRectF(398, y+74, 172, 46), w['remove'], ('remove',), c['paper'], c['ink'], 24)
        elif at is None: self.button(q, r, w['add'], ('edit',), px=34)
        elif m.doubt(m.key): q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(r, 16, 16); p.line(r.adjusted(16, 4, -16, -72), f"{w['jumuah']}  {clock(at)}  ·  {w['clocks']}", 28, c['ink']); self.button(q, QRectF(46, y+54, 246, 56), w['yes'], ('still',), c['go'], c['goon']); self.button(q, QRectF(308, y+54, 246, 56), w['change'], ('edit',))
        else: t = m.friday; q.setPen(QPen(QColor(c['go']), 3)); q.setBrush(QColor(c['go'] if t else c['pale'])); q.drawRoundedRect(r, 16, 16); k = c['goon'] if t else c['ink']; p.line(r.adjusted(20, 8, -20, -44), f"{w['today' if t else 'jumuah']}  {clock(at)}", 44, k); p.line(r.adjusted(20, 74, -20, -8), w['typed'], 24, k if t else c['soft'], bold=False); self.spots.append((r, ('edit',)))
    def hit(self, pos): k, x, y = self.fit; p = QPointF((pos.x()-x)/k, (pos.y()-y)/k); return next((n for r, n in reversed(self.spots) if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.hit(e.position())
    def mouseReleaseEvent(self, e):
        n = self.hit(e.position()); h, self.held = self.held, None
        if n and n == h: self.room.do(n)
