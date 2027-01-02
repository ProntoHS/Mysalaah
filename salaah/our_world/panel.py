"""The 7" beside the globe: which prayer, the family's places, and everything else that can be done, with room for a finger. When a town is open, its times; when you look for one, the keyboard.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given. With side=True on the page, these buttons are only here."""
from .qt import Qt, QtCore, QtGui, QtWidgets
from .sheet import C, Sheet
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024

class Panel(QtWidgets.QWidget):
    def __init__(self, page, parent=None):
        """page: the OurWorld on the big screen. It does whatever is tapped here."""
        super().__init__(parent); self.room = page; self.spots = []; self.held = None; self.setMinimumSize(150, 256); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); page.told.connect(self.update)
    def follow_theme(self): self.update()
    @property
    def fit(self): f = min(self.width()/W, self.height()/H); return f, (self.width()-W*f)/2, (self.height()-H*f)/2
    def paintEvent(self, e):
        m = self.room; c = C[m.theme]; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f, x, y = self.fit; q.translate(x, y); q.scale(f, f); s = Sheet(q, m, c, W); t = m.words
        q.fillRect(QRectF(0, 0, W, 92), QColor(c['bar'])); s.p.line(QRectF(30, 8, W-60, 76), t['title'], 42, c['barink'])
        if m.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 92, W, 92)
        end = 922 if m.close_button else 1006
        if m.mode == 'main': self.main(s, m, c, t, end)
        else: {'town': s.town, 'who': s.who, 'find': s.find, 'makkah': s.makkah, 'places': s.visits, 'place': s.visit}[m.mode](30, W-60, 106, end-84, True); s.quiet(30, end-74, W-60, 66, t['back'], ('back',) if m.mode in ('who', 'place') else ('home',), 30)
        if m.close_button: s.quiet(30, 936, W-60, 70, t['close'], ('close',), 30)
        self.spots = s.spots; q.end()
    def main(self, s, m, c, t, end):
        x, w = 30, W-60; s.line(x, 104, w, 40, t['where'], 31); k = (w-24)/3; y = 152
        for i, p in enumerate(t['prayers']): on = p == m.prayer and not m.all_ways; j = i if i < 3 else i-3; kk = k if i < 3 else (w-12)/2; s.button(x+j*(kk+12), y+(i//3)*92, kk, 80, t['prayers'][p], ('prayer', p), 32, back=c['go'] if on else c['paper'], ink=c['goon'] if on else c['ink'], edge=c['go'] if on else None)
        y += 194; run = m.running is not None; s.button(x, y, w, 72, t['stop'] if run else t['watch'], ('watch',), 30, back=c['way'] if run and m.theme in ('colour', 'night') else None, ink='#ffffff' if run and m.theme in ('colour', 'night') else None); y += 86; on = m.all_ways
        s.button(x, y, w, 72, t['everyone'], ('everyone',), 30, back=c['go'] if on else c['pale'], ink=c['goon'] if on else c['ink'], edge=c['go']); y += 86; s.near(x, y, w, 72, t['home'], ('home',)); y += 86
        if m.places: s.quiet(x, y, w, 72, t['places'], ('places',), 30); y += 84
        s.line(x, y, w, 40, t['family'], 30); y += 46; k = (w-12)/2; g = min(104, (end-y)/2)
        for i in range(4): s.tile(x+(i % 2)*(k+12), y+(i//2)*g, k, g-10, i)
    def hit(self, pos): k, x, y = self.fit; p = QPointF((pos.x()-x)/k, (pos.y()-y)/k); return next((n for r, n in reversed(self.spots) if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.hit(e.position())
    def mouseReleaseEvent(self, e):
        n = self.hit(e.position()); h, self.held = self.held, None
        if n and n == h: self.room.do(n)
