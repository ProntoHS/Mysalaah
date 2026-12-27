"""The 7" screen while a prayer's hall is on the big one: every part of that prayer, with a line about each.
A plain QWidget. Laid out for 600 x 1024 and scaled to whatever size it is given. A tap on a row is the same as a tap on that arch.
"""
import json, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
W, H = 600, 1024
AL = Qt.AlignmentFlag; MID = AL.AlignCenter; NP = Qt.PenStyle.NoPen
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#d9b46a', box='#fffdf6', tag='#266864', fardh='#a4563e', witr='#12413d', tagink='#fdf8ec', lamp='#e8a21c'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#ffffff', tag='#000000', fardh='#000000', witr='#000000', tagink='#ffffff', lamp='#000000'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#141414', tag='#ffffff', fardh='#ffffff', witr='#ffffff', tagink='#000000', lamp='#ffffff')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', witr='#2f6f69')
RTL = ('ar', 'ur')

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def lay(a, b): return {k: lay(v, b[k]) if isinstance(v, dict) and isinstance(b.get(k), dict) else b.get(k, v) for k, v in a.items()}
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: return en if lang == 'en' else lay(en, read(lang))
    except FileNotFoundError: return en
def about(prayer, kinds, i):
    """Which line belongs to this part."""
    k = kinds[i]
    if k != 'sunnah': return k
    f = kinds.index('farz') if 'farz' in kinds else -1; return 'sunnah_after' if i > f >= 0 else 'sunnah_before_light' if prayer in ('asr', 'isha') else 'sunnah_before'

class Parts(QtWidgets.QWidget):
    chosen = Signal(str)                # '1', '2', '3' from the first part, as Arches sends
    def __init__(self, lang='en', theme='colour', font='', parent=None):
        """theme: 'colour', 'light' or 'dark', or something to call that says which. font: the app's own for this language."""
        super().__init__(parent); self.words, self._theme, self.face, self.rtl = load_words(lang), theme, font, lang in RTL; self.prayer = 'fajr'; self.kinds = (); self.numbers = (); self.done = frozenset(); self.rows = []; self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
    def show_prayer(self, prayer, kinds, numbers, done=()):
        """prayer: 'fajr' and so on; kinds and numbers: of each part, in order, as in the school's file."""
        self.prayer, self.kinds, self.numbers, self.done = prayer, tuple(kinds), tuple(numbers), frozenset(done); self.update()
    def follow_theme(self): self.update()
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in THEMES else 'colour'
    def _text(self, q, box, t, px, col, align=None, bold=True, least=13):
        """Wrapped text as big as it fits, up to px. Returns the height used."""
        o = QtGui.QTextOption(align if align is not None else AL.AlignLeft | AL.AlignTop); o.setTextDirection(Qt.LayoutDirection.RightToLeft if self.rtl else Qt.LayoutDirection.LeftToRight); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap)
        while True:
            f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(int(px)); f.setWeight(QtGui.QFont.Weight.DemiBold if bold else QtGui.QFont.Weight.Medium); q.setFont(f); r = q.boundingRect(QRectF(box), t, o)
            if (r.height() <= box.height() and r.width() <= box.width()+1) or px <= least: break
            px -= 1
        q.setPen(QColor(col)); q.drawText(QRectF(box), t, o); return r.height()
    def paintEvent(self, _):
        c = THEMES[self.theme]; plain = self.theme not in ('colour', 'night'); w = self.words; q = QtGui.QPainter(self); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); k = min(self.width()/W, self.height()/H); q.translate((self.width()-W*k)/2, (self.height()-H*k)/2); q.scale(k, k); self.rows = []; side = lambda x, n: W-x-n if self.rtl else x
        q.fillRect(QRectF(0, 0, W, 104), QColor(c['bar'])); self._text(q, QRectF(36, 14, W-72, 76), w['names'].get(self.prayer, self.prayer), 46, c['barink'], AL.AlignLeft | AL.AlignVCenter)
        if plain: q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 104, W, 104)
        self._text(q, QRectF(36, 116, W-72, 36), w['parts'], 25, c['accent'], MID); n = max(1, len(self.kinds)); top, foot = 160, 936; h = min(190, (foot-top)/n-10); coming = next((i for i in range(len(self.kinds)) if i not in self.done), None)
        for i, kind in enumerate(self.kinds):
            y = top+i*(h+10); box = QRectF(24, y, W-48, h); q.setPen(QPen(QColor(c['line']), 5 if i == coming else 2)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(box, 18, 18); tag = QRectF(side(36, 138), y+12, 138, h-24); q.setPen(NP); q.setBrush(QColor(c['fardh' if kind == 'farz' else 'witr' if kind == 'witr' else 'tag'])); q.drawRoundedRect(tag, 14, 14)
            if kind == 'witr': q.setPen(QPen(QColor(c['tagink']), 2.5)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(tag.adjusted(5, 5, -5, -5), 10, 10)      # wajib: a second edge, as its arch has
            self._text(q, QRectF(tag.x(), tag.y()+tag.height()*.04, 138, tag.height()*.54), str(self.numbers[i]) if i < len(self.numbers) else '', min(60, h*.42), c['tagink'], MID); self._text(q, QRectF(tag.x()+4, tag.y()+tag.height()*.55, 130, tag.height()*.40), w['kinds'].get(kind, kind), min(27, h*.22), c['tagink'], MID)
            self._text(q, QRectF(side(190, W-88-190), y+8, W-88-190, h-16), w['about'][about(self.prayer, self.kinds, i)], 27, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False); self._lamp(q, side(W-76, 28)+14, y+h/2, i in self.done, c); self.rows.append(box)
        self._text(q, QRectF(30, 942, W-60, 70), w['tap']+' '+w['today'], 24, c['accent'], MID, bold=False); q.end()
    def _lamp(self, q, x, y, on, c):
        """A little lamp: filled when it is lit."""
        q.save(); q.translate(x, y); q.setPen(QPen(QColor(c['lamp']), 2.5)); q.setBrush(QColor(c['lamp']) if on else Qt.BrushStyle.NoBrush); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-8, -10), (8, -10), (11, 10), (-11, 10))])); q.setBrush(QColor(c['lamp'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((0, -21), (9, -11), (-9, -11))])); q.drawRect(QRectF(-8, 11, 16, 3))
        if on:
            for a in range(8): q.save(); q.rotate(a*45); q.drawLine(QPointF(0, -25), QPointF(0, -30)); q.restore()
        q.restore()
    def mousePressEvent(self, e):
        k = min(self.width()/W, self.height()/H); p = QPointF((e.position().x()-(self.width()-W*k)/2)/k, (e.position().y()-(self.height()-H*k)/2)/k); i = next((i for i, b in enumerate(self.rows) if b.contains(p)), None)
        if i is not None: self.chosen.emit(str(i+1))
