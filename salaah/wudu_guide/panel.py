"""The 7" beside the washing place: the eight steps with this one lit, what to do in words, and the buttons.
A plain QWidget, laid out for 600 x 1024 and scaled to whatever size it is given."""
from .course import NAMES, PACES
from .qt import Qt, QtCore, QtGui, QtWidgets, Signal
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', soft='#7a5a20', bar='#266864', barink='#fdf8ec', line='#d9b46a', box='#fffdf6', on='#266864', onink='#fdf8ec', go='#1e9e57', goink='#ffffff', water='#2f8fb3', empty='#e4eef0', faint='#6c7c75'),
          'light': dict(bg='#ffffff', ink='#000000', soft='#333333', bar='#ffffff', barink='#000000', line='#000000', box='#ffffff', on='#000000', onink='#ffffff', go='#000000', goink='#ffffff', water='#000000', empty='#ffffff', faint='#666666'),
          'dark': dict(bg='#000000', ink='#ffffff', soft='#cfcfcf', bar='#000000', barink='#ffffff', line='#ffffff', box='#121212', on='#ffffff', onink='#000000', go='#ffffff', goink='#000000', water='#ffffff', empty='#000000', faint='#9a9a9a')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', bar='#1d4541', barink='#fdf8ec', line='#8a6a3a', box='#1b1611', on='#266864', empty='#2a241b', faint='#8a7a5c')

class Panel(QtWidgets.QWidget):
    tapped = Signal(str)                 # 'learn', 'own', 'basin', 'show', 'again', 'menu', 'next', 'back', 'auto', 'pace', 'pray', or 'pick3' for the fourth step
    def __init__(self, words, view, theme='colour', font='', arabic='', rtl=False, parent=None):
        super().__init__(parent); self.words = words; self.view = view; self._theme = theme; self.face = font; self.arabic = arabic; self.rtl = rtl; self.spots = []; self.held = None; self.setMinimumSize(150, 256)
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in THEMES else 'colour'
    def set_look(self, words=None, theme=None, rtl=None, font=None):
        self.words = words or self.words; self._theme = theme or self._theme; self.rtl = self.rtl if rtl is None else rtl; self.face = self.face if font is None else font; self.update()
    def font_(self, px, bold=True, arabic=False):
        name = self.arabic if arabic else self.face; f = QtGui.QFont(name) if name else QtGui.QFont(); f.setPixelSize(max(5, int(px))); f.setWeight(QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Medium); return f
    def put(self, q, box, text, px, colour, align=MID, bold=True, wrap=False, arabic=False):
        """Words in a box, made smaller if they would not fit."""
        o = QtGui.QTextOption(align | AL.AlignVCenter); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap if wrap else QtGui.QTextOption.WrapMode.NoWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if self.rtl or arabic else Qt.LayoutDirection.LeftToRight)
        while px > 12:
            m = QtGui.QFontMetricsF(self.font_(px, bold, arabic)); r = m.boundingRect(QRectF(0, 0, box.width(), 9999), Qt.TextFlag.TextWordWrap.value if wrap else 0, text)
            if r.width() <= box.width() and r.height() <= box.height()+2: break
            px -= 1
        q.setFont(self.font_(px, bold, arabic)); q.setPen(QColor(colour)); q.drawText(QRectF(box), text, o)
    def button(self, q, r, text, name, fill=None, ink=None, px=32, live=True):
        c = self.c; fill = fill or c['box']; ink = (ink or c['ink']) if live else c['faint']; q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(fill)); q.drawRoundedRect(r, 18, 18); self.put(q, r.adjusted(14, 0, -14, 0), text, px, ink); live and self.spots.append((QRectF(r), name))
    def paintEvent(self, _):
        c = self.c = THEMES[self.theme]; w = self.words; k = self.view.course; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); f = min(self.width()/W, self.height()/H); self.fit = f, (self.width()-W*f)/2, (self.height()-H*f)/2; q.translate(*self.fit[1:]); q.scale(f, f); self.spots = []
        q.fillRect(QRectF(0, 0, W, 96), QColor(c['bar'])); self.put(q, QRectF(30, 8, W-60, 80), w['title'] if k.mode is None else w[k.mode], 46 if k.mode is None else 40, c['barink'])
        if self.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 96, W, 96)
        {'menu': self.menu, 'choose': self.choosing, 'end': self.end}.get(k.phase, self.doing)(q, c, w, k); q.end()
    def side(self, x, n): return W-x-n if self.rtl else x
    def menu(self, q, c, w, k):
        self.put(q, QRectF(30, 112, W-60, 70), w['choose_way'], 30, c['soft'], wrap=True); y = 200
        for n in self.view.ways:
            r = QRectF(24, y, W-48, 230); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['on'])); q.drawRoundedRect(r, 22, 22); self.put(q, QRectF(48, y+34, W-96, 70), w[n], 44, c['onink']); self.put(q, QRectF(48, y+112, W-96, 86), w[n+'_line'], 28, c['onink'], bold=False, wrap=True); self.spots.append((r, n)); y += 256
    def tick(self, q, x, y, col): p = QPen(QColor(col), 5); p.setCapStyle(Qt.PenCapStyle.RoundCap); q.setPen(p); q.drawLine(QPointF(x-11, y), QPointF(x-3, y+9)); q.drawLine(QPointF(x-3, y+9), QPointF(x+12, y-10))
    def choosing(self, q, c, w, k):
        """On my own: the eight steps, not in order."""
        self.put(q, QRectF(30, 108, W-60, 64), w[k.said].format(step=w['names'][NAMES.index(k.names[len(k.over)])]) if k.said else w['choose'], 32, c['soft'], wrap=True); y = 184; hint = NAMES.index(k.names[len(k.over)]) if k.missed > 1 else None
        for n, i in enumerate(k.order):
            r = QRectF(self.side(24+(n % 2)*282, 270), y+(n//2)*178, 270, 164); done = i in k.over; q.setPen(QPen(QColor(c['go'] if i == hint else c['line']), 9 if i == hint else 3)); q.setBrush(QColor(c['bg'] if done else c['box'])); q.drawRoundedRect(r, 20, 20)
            self.put(q, r.adjusted(16, 16, -16, -50 if done else -16), w['names'][i], 32, c['faint'] if done else c['ink'], wrap=True)
            if done: self.tick(q, r.center().x(), r.bottom()-34, c['go'])
            else: self.spots.append((r, f'pick{i}'))
        self.button(q, QRectF(24, 912, W-48, 84), w['menu'], 'menu')
    def doing(self, q, c, w, k):
        start = AL.AlignLeft; at = NAMES.index(k.name); y = 106; own = k.mode == 'own'
        for i, name in enumerate(w['names']):                                 # the eight steps, and whether each is fardh or sunnah
            on = i == at; done = i in k.over and not on; hide = own and not on and not done; r = QRectF(24, y, W-48, 50)
            if on: q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['on'])); q.drawRoundedRect(r, 14, 14)
            col = c['onink'] if on else c['ink'] if done else c['faint']; self.put(q, QRectF(self.side(40, 40), y, 40, 50), str(i+1), 25, col)
            if hide: y += 52; continue
            self.put(q, QRectF(self.side(92, 306), y, 306, 50), name, 29 if on else 26, col, start, bold=on); self.put(q, QRectF(self.side(410, 110), y, 110, 50), w['fardh' if w['is_fardh'][i] else 'sunnah'], 22, col, bold=w['is_fardh'][i])
            if done: self.tick(q, self.side(536, 0), y+25, c['go'])
            y += 52
        y = 532; q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(24, y, W-48, 262), 18, 18); self.put(q, QRectF(46, y+10, W-92, 242), w['texts'][at], 30, c['ink'], bold=False, wrap=True); y += 278
        L, R = QRectF(self.side(24, 270), y, 270, 84), QRectF(self.side(306, 270), y, 270, 84); L2, R2 = L.translated(0, 98), R.translated(0, 98)
        if k.mode == 'basin':
            self.button(q, L, w['back'], 'back', live=at > 0); self.button(q, R, w['next'], 'next', c['go'], c['goink']); self.button(q, QRectF(self.side(24, 180), y+98, 180, 84), w['menu'], 'menu', px=28); self.button(q, QRectF(self.side(216, 360), y+98, 360, 84), w['by_itself' if k.auto_next else 'waits'], 'auto', c['on'] if k.auto_next else None, c['onink'] if k.auto_next else None, px=28)
        else:
            can = k.phase == 'play' and k.showing is None and k.move == 0; self.button(q, L, w['show'], 'show', c['go'] if can else None, c['goink'], live=can); self.button(q, R, w['again'], 'again'); self.button(q, L2, w['menu'], 'menu')
            if k.mode == 'learn': self.button(q, R2, w['next'], 'next')
    def end(self, q, c, w, k):
        self.put(q, QRectF(30, 120, W-60, 60), w['ready'], 38, c['ink']); self.put(q, QRectF(30, 190, W-60, 44), w['end_title'], 27, c['soft']); self.put(q, QRectF(36, 244, W-72, 190), w['end_ar'], 40, c['ink'], wrap=True, arabic=True); self.put(q, QRectF(36, 446, W-72, 130), w['end_say'], 27, c['soft'], bold=False, wrap=True); self.put(q, QRectF(36, 588, W-72, 150), w['end_means'], 28, c['ink'], bold=False, wrap=True)
        self.button(q, QRectF(24, 770, W-48, 104), w['pray'], 'pray', c['go'], c['goink'], px=42); self.button(q, QRectF(self.side(24, 270), 894, 270, 90), w['again'], 'again'); self.button(q, QRectF(self.side(306, 270), 894, 270, 90), w['menu'], 'menu')
    def at(self, e):
        k, x, y = self.fit; p = QPointF((e.position().x()-x)/k, (e.position().y()-y)/k); return next((n for r, n in self.spots if r.contains(p)), None)
    def mousePressEvent(self, e): self.held = self.at(e)
    def mouseReleaseEvent(self, e):
        n = self.at(e)
        if n and n == self.held: self.tapped.emit(n)
        self.held = None
