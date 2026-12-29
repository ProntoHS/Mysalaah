"""The 7" screen: the map with the next step, or the card for the item you walked up to. A plain QWidget, painted by hand.

Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from ..qt import Qt, QtCore, QtGui, QtWidgets, Signal as pyqtSignal
from ..looking import LOOK
QRectF, QPointF = QtCore.QRectF, QtCore.QPointF
QWidget = QtWidgets.QWidget
QColor, QFont, QPainter, QPen, QPixmap, QPolygonF, QTextOption = QtGui.QColor, QtGui.QFont, QtGui.QPainter, QtGui.QPen, QtGui.QPixmap, QtGui.QPolygonF, QtGui.QTextOption
from .view import ROOMS, ITEMS, COUNTED, WALK, MOST, LAST, WORLD, shown, zone_of, FONT, ARABIC_FONT, ASSETS

with open(os.path.join(ASSETS, 'strings', 'arabic_names.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
W, H = 600, 1024
THEMES = {
    'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', dua='#f3e6c6', new='#f0a820', old='#266864', you='#a4563e',
                   hotel='#dfe3c4', camp='#f1e3c3', arafah='#f3dfb4', muz='#cdd3e6', jam='#e4e0d6', farm='#dfe3c4', cut='#efd6cb', mataf='#f7f4ec', hall='#f1e3c3', masa='#cfdde9', edge='#fdf8ec', num='#a4563e', numink='#fffaf0'),
    'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', dua='#f0f0f0', new='#000000', old='#ffffff', you='#000000',
                  hotel='#ffffff', camp='#ffffff', arafah='#ffffff', muz='#ffffff', jam='#ffffff', farm='#ffffff', cut='#ffffff', mataf='#ffffff', hall='#ffffff', masa='#ffffff', edge='#000000', num='#000000', numink='#ffffff'),
    'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', dua='#1e1e1e', new='#ffffff', old='#000000', you='#ffffff',
                 hotel='#000000', camp='#000000', arafah='#000000', muz='#000000', jam='#000000', farm='#000000', cut='#000000', mataf='#000000', hall='#000000', masa='#000000', edge='#ffffff', num='#ffffff', numink='#000000')}
THEMES['night'] = dict(THEMES['colour'], plan='#20463f', bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', dua='#1b1611', edge='#3c8d86')
TOP = 282            # where the map starts. It is 600 x 650, laid out in data/world.json: 'map' gives each part of the world its place and scale
MAP = WORLD['map']
def on_map(x, z, zone): m = MAP[zone]; return QPointF(m[0]+(x-m[3])*m[2], TOP+m[1]+(z-m[4])*m[2])
def room_box(name): r = ROOMS[name]['r']; q = ROOMS[name]['z']; return QRectF(on_map(r[0]+.3, r[1]+.3, q), on_map(r[0]+r[2]-.3, r[1]+r[3]-.3, q))

class SidePanel(QWidget):
    roomTapped = pyqtSignal(str)
    backTapped = pyqtSignal()
    soundTapped = pyqtSignal()
    lookTapped = pyqtSignal()       # which way a sliding finger turns you: looking.py
    nextTapped = pyqtSignal()      # the box with the next step in it
    skipTapped = pyqtSignal()
    againTapped = pyqtSignal()     # Start again was tapped, and then again when asked

    def __init__(self, words, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.theme, self.rtl, self.lang, self.font_name = words, theme, rtl, lang, font or FONT
        self.item = None; self.sound = True; self.found = set(); self.you = (0., 83.6, .24); self.at, self.on, self.lap = 0, '', 0.; self.zone = 'm'; self.pics = {}; self.down = None; self.asking = False
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_card(self, item): self.item = item; self.asking = False; self.found.add(item); self.update()
    def show_map(self): self.item = None; self.asking = False; self.update()
    def set_state(self, found, at, on, lap): self.found, self.at, self.on, self.lap = set(found), at, on, lap; self.update()
    def set_lap(self, lap):
        if lap != self.lap: self.lap = lap; self.item or self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_you(self, x, z, turn):
        self.you = (x, z, turn); self.zone = next((zone_of(k) for k, r in ROOMS.items() if r['r'][0] <= x <= r['r'][0]+r['r'][2] and r['r'][1] <= z <= r['r'][1]+r['r'][3]), self.zone)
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
        k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); (self._card if self.item else self._map)(q, c); self.asking and self._ask(q, c); q.end()
    def _map(self, q, c):
        colour = self.theme in ('colour', 'night'); w = self.words; NP = Qt.PenStyle.NoPen
        q.fillRect(QRectF(0, 0, W, 170), QColor(c['bar'])); self._text(q, QRectF(212 if self.rtl else 36, 24, W-248, 58), w['title'], 46, c['barink']); self._speaker(q, c); LOOK.draw(q, self.rtl, 50, c['barink'], c['bar'])
        q.setPen(NP); q.setBrush(QColor(0, 0, 0, 50) if colour else QColor(128, 128, 128, 90)); q.drawRoundedRect(QRectF(36, 90, W-72, 16), 8, 8)
        part = min(1, (self.at+(self.lap/MOST[self.on] if self.on else 0))/LAST)
        if part > 0: b = max(16, (W-72)*part); q.setBrush(QColor(c['new'])); q.drawRoundedRect(QRectF(W-36-b if self.rtl else 36, 90, b, 16), 8, 8)
        found = w['found'].format(n=len(self.found), total=len(COUNTED)); self._text(q, QRectF(36, 116, W-72, 42), w['complete']+' '+found if self.at == LAST else found, 28, c['barink'])
        if not colour: q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, 170, W, 170)
        # the next step
        q.setPen(NP if colour else QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['dua'])); q.drawRoundedRect(QRectF(28, 184, W-56, 82), 18, 18)
        if self.at == LAST: self._text(q, QRectF(44, 188, W-88, 74), w['again'], 34, c['ink'], Qt.AlignmentFlag.AlignCenter)
        else:
            x = W-72 if self.rtl else 72; q.setPen(NP); q.setBrush(QColor(c['num'])); q.drawEllipse(QPointF(x, 225), 28, 28); self._text(q, QRectF(x-28, 197, 56, 56), str(self.at+1), 34, c['numink'], Qt.AlignmentFlag.AlignCenter)
            n = min(7, int(self.lap+1e-6) % 7+1); t = w['steps'][self.at]
            if self.on: t += ' '+(w['pillar_lap'][min(2, int(self.lap//7))] if self.on == 'rami3' else w['lap']).format(n=n).replace(' ', '\u00a0')
            left = QRectF(40 if self.rtl else 112, 188, W-152, 28); self._text(q, left, w['days'][self.at], 22, c['accent'], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, least=14); self._text(q, QRectF(left.x(), 214, left.width(), 50), t, 31, c['ink'], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, least=15)
        # the places
        LINE = QColor(c['line']); P = lambda a, b, zone='h': on_map(a, b, zone)
        q.setPen(QPen(LINE, 4, Qt.PenStyle.DashLine))
        for a, b, x, y in WORLD['road']: q.drawLine(QPointF(a, TOP+b), QPointF(x, TOP+y))
        for name in ROOMS: q.setPen(QPen(LINE, 4)); q.setBrush(QColor(c[name])); q.drawRoundedRect(room_box(name), 7, 7)
        q.setPen(QPen(QColor(c['bg']), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for a, b, k in (((-24, 30), (24, 30), 'h'), ((36, 34.3), (36, 39.7), 'h'), ((83, 50), (112, 50), 'j'), ((118, 50), (126, 50), 'j')): q.drawLine(P(*a, k), P(*b, k))
        # the two long walks, filling up as you go
        q.setBrush(Qt.BrushStyle.NoBrush); faint = QColor(c['line']); faint.setAlpha(50)
        for k in ('tawaf', 'sai'): path = WALK[k][0]; q.setPen(QPen(faint, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.drawPolyline(QPolygonF([P(*path(i/40)) for i in range(41)]))
        if self.on in WALK and self.lap % 1 > .001: path = WALK[self.on][0]; a = math.floor(self.lap); q.setPen(QPen(QColor(c['num']), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.drawPolyline(QPolygonF([P(*path(a+(self.lap-a)*i/40)) for i in range(41)]))
        q.setPen(NP if colour else QPen(LINE, 3)); q.setBrush(QColor('#17161a')); q.drawRect(QRectF(P(-5, -6), P(5, 6))); q.setPen(QPen(QColor('#d9a94e' if colour else '#ffffff'), 4)); q.drawLine(P(-5, -2.6), P(5, -2.6))
        q.setPen(NP if colour else QPen(LINE, 2)); q.setBrush(QColor('#8d8574' if colour else c['bg']))
        for p in WORLD['pil']: q.drawRoundedRect(QRectF(P(p['at'][0]-5.5, 31.6, 'j'), P(p['at'][0]+5.5, 34.4, 'j')), 5, 5)
        for name, (x, y) in WORLD['labels'].items(): t = w['map_names'].get(name) or w['rooms'][name]; m = {'masa': 38, 'cut': 70, 'hall': 90, 'muz': 100}.get(name, 128); self._text(q, QRectF(x-m/2, TOP+y-20, m, 28), t, 15 if m < 80 else 17 if m == 100 else 19, c['ink'] if name == 'cut' else c.get('plan', c['ink']), Qt.AlignmentFlag.AlignCenter, least=9)
        for i in COUNTED:
            it = ITEMS[i]
            if not shown(it, self.at): continue
            p = QPointF(it['spot'][0], TOP+it['spot'][1]); st = it['step']; old = i in self.found and not st >= self.at
            q.setPen(QPen(QColor(c['edge']), 2.5)); q.setBrush(QColor(c['old' if old else 'num' if st >= 0 else 'new']))
            if st < 0: q.drawEllipse(p, 7, 7)
            else: z = 16 if st == self.at else 12.5; q.drawEllipse(p, z, z); self._text(q, QRectF(p.x()-14, p.y()-14, 28, 28), str(st+1), 20 if st == self.at else 17, (c['ink'] if old and not colour else c['numink']), Qt.AlignmentFlag.AlignCenter, least=10)
        x, z, turn = self.you; q.save(); q.translate(P(x, z, self.zone)); q.rotate(-math.degrees(turn)); q.setPen(NP); h = QColor(c['you']); h.setAlpha(55); q.setBrush(h); q.drawEllipse(QPointF(0, 0), 22, 22); q.setPen(QPen(QColor(c['bg']), 3)); q.setBrush(QColor(c['you'])); q.drawPolygon(QPolygonF([QPointF(0, -20), QPointF(14, 15), QPointF(0, 7), QPointF(-14, 15)])); q.restore()
        # along the bottom: the way to the 7th on a long walk, or else a tip; and Start again, once there is something to go back from
        a, b = self._bottom()
        if self.on in WALK and self.lap < 6:
            q.setPen(NP if colour else QPen(LINE, 3)); q.setBrush(QColor(c['bar'])); q.drawRoundedRect(a, 35, 35); self._text(q, a.adjusted(18, 4, -18, -4), w['skip'], 29, c['barink'], Qt.AlignmentFlag.AlignCenter)
        else: self._text(q, QRectF(a.x(), 938, a.width(), 62), w['tip'], 27, c['ink'], Qt.AlignmentFlag.AlignCenter, bold=False)
        if b:
            q.setPen(QPen(QColor(c['bar' if self.theme in ('colour', 'night') else 'line']), 3)); q.setBrush(QColor(c['bg'])); q.drawRoundedRect(b, 35, 35)
            x = b.right()-38 if self.rtl else b.x()+38; q.save(); q.translate(x, b.center().y()); self.rtl and q.scale(-1, 1); q.setPen(QPen(QColor(c['ink']), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawArc(QRectF(-13, -13, 26, 26), 150*16, 290*16); q.setPen(NP); q.setBrush(QColor(c['ink'])); q.drawPolygon(QPolygonF([QPointF(-18, -13), QPointF(-3, -10), QPointF(-14, 1)])); q.restore()
            self._text(q, b.adjusted(14 if self.rtl else 60, 4, -60 if self.rtl else -14, -4), w['again'], 27, c['ink'], Qt.AlignmentFlag.AlignCenter)
    def _bottom(self):
        """The two boxes along the bottom: the skip or the tip, and Start again (None while there is nothing to go back from)."""
        if self.at == LAST or not (self.at or self.on or self.found): return QRectF(130, 934, W-260, 70) if self.on in WALK else QRectF(36, 934, W-72, 70), None
        a, b = QRectF(24, 934, 268, 70), QRectF(308, 934, 268, 70); return (b, a) if self.rtl else (a, b)
    # Start again asks first: one stray tap must not lose somebody's place
    ASK, GO_ON, YES = QRectF(28, 360, W-56, 400), QRectF(56, 542, W-112, 88), QRectF(56, 648, W-112, 88)
    def _ask(self, q, c):
        w = self.words; plain = self.theme not in ('colour', 'night'); q.fillRect(QRectF(0, 0, W, H), QColor(0, 0, 0, 120 if self.theme != 'light' else 70))
        q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['bg'])); q.drawRoundedRect(self.ASK, 24, 24); self._text(q, self.ASK.adjusted(28, 22, -28, -230), w['sure'], 33, c['ink'], Qt.AlignmentFlag.AlignCenter)
        q.setPen(QPen(QColor(c['line']), 3) if plain else Qt.PenStyle.NoPen); q.setBrush(QColor(c['bar'])); q.drawRoundedRect(self.GO_ON, 18, 18); self._text(q, self.GO_ON.adjusted(12, 4, -12, -4), w['carry_on'], 34, c['barink'], Qt.AlignmentFlag.AlignCenter)
        q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['dua'])); q.drawRoundedRect(self.YES, 18, 18); self._text(q, self.YES.adjusted(12, 4, -12, -4), w['again'], 34, c['ink'], Qt.AlignmentFlag.AlignCenter)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 50); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['barink'])); q.drawPolygon(QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _card(self, q, c):
        w = self.words['items'][self.item]; ar = ARABIC[self.item]; dua = ar.get('dua'); long = dua and len(dua) > 60; tall = 262 if long else 174; top = 220 if long else 300 if dua else 380
        if self.item not in self.pics: self.pics = {self.item: QPixmap(os.path.join(ASSETS, 'cards', self.item+'.jpg'))}
        p = self.pics[self.item]
        if not p.isNull(): cut = p.width()*top/W; q.drawPixmap(QRectF(0, 0, W, top), p, QRectF(0, (p.height()-cut)/2, p.width(), cut))
        y = top+22; area = 900-y
        if self.lang != 'ar': y += self._text(q, QRectF(36, y, W-72, 84), ar['name'], 50, c['accent'], family=ARABIC_FONT, rtl=True)+2
        y += self._text(q, QRectF(36, y, W-72, 104), w['title'], 46, c['ink'], least=28)+12
        room = 896-y-(tall+16 if dua else 0)-14*(len(w['text'])-1); px = 31
        while px > 18 and sum(self._height(q, t, px) for t in w['text']) > room: px -= 1
        for t in w['text']: y += self._text(q, QRectF(36, y, W-72, 900), t, px, c['ink'], bold=False)+14
        if dua:
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(c['dua'])); q.drawRoundedRect(QRectF(28, y, W-56, tall), 18, 18); self._text(q, QRectF(44, y+10, W-88, tall-88), dua, 38 if long else 42, c['ink'], Qt.AlignmentFlag.AlignCenter, family=ARABIC_FONT, rtl=True)
            if self.lang != 'ar': self._text(q, QRectF(44, y+tall-76, W-88, 70), w['dua'], 27, c['ink'], Qt.AlignmentFlag.AlignCenter, bold=False)
        q.setPen(QPen(QColor(c['line']), 3) if self.theme not in ('colour', 'night') else Qt.PenStyle.NoPen); q.setBrush(QColor(c['bar'])); q.drawRoundedRect(QRectF(36, 916, W-72, 84), 18, 18); self._text(q, QRectF(48, 920, W-96, 76), self.words['back'], 34, c['barink'], Qt.AlignmentFlag.AlignCenter)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        if self.asking:                                                           # anywhere but Start again carries on
            self.asking = False; self.update()
            if self.YES.contains(QPointF(x, y)): self.againTapped.emit()
            return
        if self.item:
            if y > 900: self.show_map(); self.backTapped.emit()
            return
        if LOOK.under(x, y, self.rtl): self.lookTapped.emit(); return
        if y < 100 and abs(x-(64 if self.rtl else W-64)) < 46: self.sound = not self.sound; self.update(); self.soundTapped.emit(); return
        if 180 < y < 270: self.nextTapped.emit(); return
        a, b = self._bottom()
        if y > 928:
            if b and b.adjusted(-6, 0, 6, 0).left() <= x <= b.right()+6: self.asking = True; self.update()
            elif self.on in WALK and self.lap < 6: self.skipTapped.emit()
            return
        for name in reversed(ROOMS):                                              # the small ones are last, and win where two are close together
            if room_box(name).adjusted(-6, -6, 6, 6).contains(QPointF(x, y)): self.roomTapped.emit(name); return
