"""The 7" screen: a floor plan, or the card for the item you walked up to. A plain QWidget, painted by hand.

Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from ..qt import Qt, QtCore, QtGui, QtWidgets, Signal as pyqtSignal
from ..looking import LOOK
from .view import ROOMS, ITEMS, COUNTED, FONT, ARABIC_FONT, ASSETS
QRectF, QPointF, QWidget = QtCore.QRectF, QtCore.QPointF, QtWidgets.QWidget
QColor, QFont, QPainter, QPen, QPixmap, QPolygonF, QTextOption = (QtGui.QColor, QtGui.QFont, QtGui.QPainter, QtGui.QPen, QtGui.QPixmap, QtGui.QPolygonF, QtGui.QTextOption)

with open(os.path.join(ASSETS, 'strings', 'arabic_names.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
W, H = 600, 1024
THEMES = {
    'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', dua='#f3e6c6', new='#f0a820', old='#266864', you='#a4563e',
                   yard='#e9dcc0', entrance='#f1e3c3', wudu='#cfdde9', women='#efd6cb', hall='#cfe3dc', library='#dfe3c4', edge='#fdf8ec'),
    'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', dua='#f0f0f0', new='#000000', old='#ffffff', you='#000000',
                  yard='#ffffff', entrance='#ffffff', wudu='#ffffff', women='#ffffff', hall='#ffffff', library='#ffffff', edge='#000000'),
    'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', dua='#1e1e1e', new='#ffffff', old='#000000', you='#ffffff',
                 yard='#000000', entrance='#000000', wudu='#000000', women='#000000', hall='#000000', library='#000000', edge='#ffffff')}
THEMES['night'] = dict(THEMES['colour'], plan='#20463f', bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', dua='#1b1611', edge='#3c8d86')
SPOT = {'lamp': (0, -6), 'mic': (-2, -12), 'fountain': (0, 20.4)}      # nudged on the plan so they don't overlap
NAME_AT = {'hall': (0, 1.6), 'yard': (1, 17.2), 'library': (12.75, -1.4), 'women': (-10, 10.3), 'entrance': (.2, 9.9), 'wudu': (8, 9.6)}

class SidePanel(QWidget):
    roomTapped = pyqtSignal(str)
    backTapped = pyqtSignal()
    soundTapped = pyqtSignal()
    lookTapped = pyqtSignal()       # which way a sliding finger turns you: looking.py

    def __init__(self, words, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.theme, self.rtl, self.lang, self.font_name = words, theme, rtl, lang, font or FONT
        self.item = None; self.sound = True; self.found = set(); self.you = (0., 26.2, 0.); self.room = 'yard'; self.pics = {}; self.down = None
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_card(self, item): self.item = item; self.found.add(item); self.update()
    def show_map(self): self.item = None; self.update()
    def set_found(self, found): self.found = set(found); self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_you(self, x, z, turn):
        self.you = (x, z, turn)
        if not self.item: self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name
        if rtl is not None: self.rtl = rtl
        self.update()

    # ---- drawing ----
    def _scale(self):
        k = min(self.width()/W, self.height()/H); return k, (self.width()-W*k)/2, (self.height()-H*k)/2
    def _font(self, px, bold=True, family=None):
        f = QFont(family or self.font_name); f.setPixelSize(int(px)); f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium); return f
    def _text(self, q, box, t, px, col, align=None, bold=True, least=18, family=None, rtl=None):
        """Draw wrapped text as big as it fits, up to px. Returns the height used."""
        rtl = self.rtl if rtl is None else rtl; o = QTextOption(align if align is not None else (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignTop); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); o.setWrapMode(QTextOption.WrapMode.WordWrap)
        if rtl and align is None: o.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)      # Qt mirrors AlignLeft for right-to-left text
        while True:
            q.setFont(self._font(px, bold, family)); r = q.boundingRect(QRectF(box), t, o)
            if (r.height() <= box.height() and r.width() <= box.width()+1) or px <= least: break
            px -= 1
        q.setPen(QColor(col)); q.drawText(QRectF(box), t, o); return r.height()
    def _height(self, q, t, px):
        q.setFont(self._font(px, False)); o = QTextOption(); o.setWrapMode(QTextOption.WrapMode.WordWrap); return q.boundingRect(QRectF(0, 0, W-72, 5000), t, o).height()
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg']))
        k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); (self._card if self.item else self._map)(q, c); q.end()
    def _to_plan(self): return 17.0, 300-1.3*17.0, 208+14.9*17.0           # metres to pixels, and where (0, 0) falls
    def _map(self, q, c):
        q.fillRect(QRectF(0, 0, W, 176), QColor(c['bar'])); self._text(q, QRectF(212 if self.rtl else 36, 26, W-248, 58), self.words['title'], 46, c['barink']); self._speaker(q, c); LOOK.draw(q, self.rtl, 50, c['barink'], c['bar'])
        n, t = len(self.found), len(COUNTED); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(0, 0, 0, 50) if self.theme in ('colour', 'night') else QColor(128, 128, 128, 90)); q.drawRoundedRect(QRectF(36, 92, W-72, 16), 8, 8)
        if n: w = max(16, (W-72)*n/t); q.setBrush(QColor(c['new'])); q.drawRoundedRect(QRectF(W-36-w if self.rtl else 36, 92, w, 16), 8, 8)
        self._text(q, QRectF(36, 118, W-72, 44), self.words['all_found'] if n == t else self.words['found'].format(n=n, total=t), 28, c['barink'])
        if self.theme not in ('colour', 'night'): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 176, W, 176)
        s, ox, oy = self._to_plan(); P = lambda a, b: QPointF(ox+a*s, oy+b*s)
        for name, r in ROOMS.items():
            r = r['r']; q.setPen(QPen(QColor(c['line']), 5)); q.setBrush(QColor(c[name])); q.drawRoundedRect(QRectF(P(r[0]+.15, r[1]+.15), P(r[0]+r[2]-.15, r[1]+r[3]-.15)), 9, 9)
        q.setPen(QPen(QColor(c['bg']), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for a, b in (((-1.2, 6), (1.2, 6)), ((5, 8.5), (5, 10.5)), ((9, -4.8), (9, -3.2)), ((-1.1, 13), (1.1, 13)), ((-10.7, 13), (-9.3, 13))): q.drawLine(P(*a), P(*b))
        q.setBrush(Qt.BrushStyle.NoBrush); q.setPen(QPen(QColor(c['line']), 2, Qt.PenStyle.DashLine)); q.setOpacity(.45); q.drawEllipse(P(0, -4), 4*s, 4*s); q.setOpacity(1)
        q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#d9a94e' if self.theme in ('colour', 'night') else c['line'])); q.drawChord(QRectF(P(-1, -15), P(1, -13)), 0, 180*16)
        q.setPen(QPen(QColor(c['line']), 2)); q.setBrush(QColor('#7fc0cf') if self.theme in ('colour', 'night') else Qt.BrushStyle.NoBrush); q.drawEllipse(P(0, 20.4), 1.7*s, 1.7*s); q.setBrush(QColor('#d9a94e') if self.theme in ('colour', 'night') else Qt.BrushStyle.NoBrush); q.drawRect(QRectF(P(12, 14.2), P(14.8, 17)))
        for name, (a, b) in NAME_AT.items():
            w = (ROOMS[name]['r'][2]-(2.2 if name in ('women', 'wudu') else 1))*s; big = name in ('hall', 'yard'); p = P(a, b); self._text(q, QRectF(p.x()-w/2, p.y()-34, w, 68), self.words['rooms'][name], 34 if big else 23, c.get('plan', c['ink']), Qt.AlignmentFlag.AlignCenter, least=13)
        for i in COUNTED:
            it = ITEMS[i]; r = ROOMS[it['room']]['r']; a, b = SPOT.get(i, (it['at'][0], it['at'][2])); a = max(r[0]+.9, min(r[0]+r[2]-.9, a)); b = max(r[1]+.9, min(r[1]+r[3]-.9, b))
            old = i in self.found; q.setPen(QPen(QColor(c['edge']), 2.5)); q.setBrush(QColor(c['old' if old else 'new'])); q.drawEllipse(P(a, b), 9, 9)
        x, z, turn = self.you; q.save(); q.translate(P(x, z)); q.rotate(-math.degrees(turn)); q.setPen(Qt.PenStyle.NoPen); h = QColor(c['you']); h.setAlpha(55); q.setBrush(h); q.drawEllipse(QPointF(0, 0), 27, 27); q.setPen(QPen(QColor(c['bg']), 3)); q.setBrush(QColor(c['you'])); q.drawPolygon(QPolygonF([QPointF(0, -24), QPointF(17, 18), QPointF(0, 8), QPointF(-17, 18)])); q.restore()
        self._text(q, QRectF(36, 952, W-72, 56), self.words['tip'], 27, c['ink'], Qt.AlignmentFlag.AlignCenter, bold=False)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 50); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['barink'])); q.drawPolygon(QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _card(self, q, c):
        w = self.words['items'][self.item]; ar = ARABIC[self.item]; dua = ar.get('dua'); top = 300 if dua else 400
        if self.item not in self.pics: self.pics = {self.item: QPixmap(os.path.join(ASSETS, 'cards', self.item+'.jpg'))}
        p = self.pics[self.item]
        if not p.isNull(): cut = p.width()*top/W; q.drawPixmap(QRectF(0, 0, W, top), p, QRectF(0, (p.height()-cut)/2, p.width(), cut))
        y = top+22; area = 900-y
        if self.lang != 'ar': y += self._text(q, QRectF(36, y, W-72, 84), ar['name'], 50, c['accent'], family=ARABIC_FONT, rtl=True)+2
        y += self._text(q, QRectF(36, y, W-72, 104), w['title'], 46, c['ink'], least=28)+12
        room = 896-y-(190 if dua else 0)-14*(len(w['text'])-1); px = 31
        while px > 18 and sum(self._height(q, t, px) for t in w['text']) > room: px -= 1
        for t in w['text']: y += self._text(q, QRectF(36, y, W-72, 900), t, px, c['ink'], bold=False)+14
        if dua:
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['dua'])); q.drawRoundedRect(QRectF(28, y, W-56, 174), 18, 18); self._text(q, QRectF(44, y+8, W-88, 88), dua, 42, c['ink'], Qt.AlignmentFlag.AlignCenter, family=ARABIC_FONT, rtl=True)
            if self.lang != 'ar': self._text(q, QRectF(44, y+98, W-88, 70), w['dua'], 27, c['ink'], Qt.AlignmentFlag.AlignCenter, bold=False)
        q.setPen(QPen(QColor(c['line']), 3) if self.theme not in ('colour', 'night') else Qt.PenStyle.NoPen); q.setBrush(QColor(c['bar'])); q.drawRoundedRect(QRectF(36, 916, W-72, 84), 18, 18); self._text(q, QRectF(48, 920, W-96, 76), self.words['back'], 34, c['barink'], Qt.AlignmentFlag.AlignCenter)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        if self.item:
            if y > 900: self.show_map(); self.backTapped.emit()
            return
        if LOOK.under(x, y, self.rtl): self.lookTapped.emit(); return
        if y < 100 and abs(x-(64 if self.rtl else W-64)) < 46: self.sound = not self.sound; self.update(); self.soundTapped.emit(); return
        s, ax, ay = self._to_plan(); a, b = (x-ax)/s, (y-ay)/s
        for name, r in ROOMS.items():
            r = r['r']
            if r[0] <= a <= r[0]+r[2] and r[1] <= b <= r[1]+r[3]: self.roomTapped.emit(name); return
