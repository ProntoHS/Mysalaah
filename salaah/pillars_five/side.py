"""The 7" screen: choose a game, then the riddle, the five pillars filling up and a map; or a card about one thing.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from ..qt import Qt, QtCore, QtGui, QtWidgets, Signal as pyqtSignal
from ..looking import LOOK
QRectF, QPointF = QtCore.QRectF, QtCore.QPointF
QWidget = QtWidgets.QWidget
QColor, QFont, QPainter, QPen, QPixmap, QPolygonF, QTextOption, QPainterPath = QtGui.QColor, QtGui.QFont, QtGui.QPainter, QtGui.QPen, QtGui.QPixmap, QtGui.QPolygonF, QtGui.QTextOption, QtGui.QPainterPath
from .game import PILLARS, PILLAR_OF, EACH, TOTAL, HOLDS
from .view import ROOMS, WORLD, COLOUR, FONT, ARABIC_FONT, room_at, ASSETS

with open(os.path.join(ASSETS, 'strings', 'arabic_names.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
W, H = 600, 1024
THEMES = {
    'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', empty='#e6dcc2', you='#a4563e', button='#266864', buttonink='#fdf8ec', edge='#266864',
                   yard='#e9dcc0', home='#efd6cb', market='#f3dfb4', mosque='#cfe3dc', garden='#dfe3c4', camp='#f1e3c3'),
    'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', empty='#ffffff', you='#000000', button='#ffffff', buttonink='#000000', edge='#000000', **dict.fromkeys(ROOMS, '#ffffff')),
    'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', empty='#000000', you='#ffffff', button='#000000', buttonink='#ffffff', edge='#ffffff', **dict.fromkeys(ROOMS, '#000000'))}
THEMES['night'] = dict(THEMES['colour'], plan='#20463f', bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', empty='#2a241b', edge='#3c8d86')
MAP = (7.7, 300-1.0*7.7, 0)            # pixels a metre, and where x = 0 falls. The map hangs from `top`, which depends on the game
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter

class SidePanel(QWidget):
    modeTapped = pyqtSignal(str)       # 'easy', 'hard' or 'on' (carry on)
    menuTapped = pyqtSignal()          # New game
    roomTapped = pyqtSignal(str)
    hintTapped = pyqtSignal(str)       # show another hint for this thing
    otherTapped = pyqtSignal()         # another riddle
    backTapped = pyqtSignal()
    soundTapped = pyqtSignal()
    lookTapped = pyqtSignal()       # which way a sliding finger turns you: looking.py

    def __init__(self, words, game, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.game, self.theme, self.rtl, self.lang, self.font_name = words, game, theme, rtl, lang, font or FONT
        self.card = None; self.playing = False; self.can_go_on = False; self.sound = True; self.you = (0., 11.4, 0.); self.pics = {}; self.down = None; self.buttons = []
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_card(self, kind, i=''): self.card = (kind, i); self.update()
    def show_map(self): self.card = None; self.update()
    def show_menu(self, can_go_on): self.playing = False; self.card = None; self.can_go_on = can_go_on; self.update()
    def show_game(self): self.playing = True; self.card = None; self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_you(self, x, z, turn):
        self.you = (x, z, turn)
        if self.playing and not self.card: self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name
        if rtl is not None: self.rtl = rtl
        self.update()

    # ---- drawing ----
    def _scale(self):
        k = min(self.width()/W, self.height()/H); return k, (self.width()-W*k)/2, (self.height()-H*k)/2
    def _font(self, px, bold=True, family=None):
        f = QFont(family or self.font_name); f.setPixelSize(int(px)); f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium); return f
    def _text(self, q, box, t, px, col, align=None, bold=True, least=16, family=None, rtl=None):
        """Draw wrapped text as big as it fits, up to px. Returns the height used."""
        rtl = self.rtl if rtl is None else rtl; o = QTextOption(align if align is not None else AL.AlignLeft | AL.AlignTop); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); o.setWrapMode(QTextOption.WrapMode.WordWrap)      # Qt mirrors AlignLeft for right-to-left text
        while True:
            q.setFont(self._font(px, bold, family)); r = q.boundingRect(QRectF(box), t, o)
            if (r.height() <= box.height() and r.width() <= box.width()+1) or px <= least: break
            px -= 1
        q.setPen(QColor(col)); q.drawText(QRectF(box), t, o); return r.height()
    def _height(self, q, t, px, w=W-72):
        q.setFont(self._font(px, False)); o = QTextOption(); o.setWrapMode(QTextOption.WrapMode.WordWrap); return q.boundingRect(QRectF(0, 0, w, 5000), t, o).height()
    def _plain(self): return self.theme not in ('colour', 'night')
    def _button(self, q, box, t, px, do, col=None, ink=None):
        c = THEMES[self.theme]; q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() or not col else col)); q.drawRoundedRect(box, 18, 18)
        self._text(q, box.adjusted(12, 4, -12, -4), t, px, c['buttonink'] if self._plain() or not ink else ink, MID); self.buttons.append((box, do))
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg']))
        k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); self.buttons = []
        kind = self.card[0] if self.card else ''
        if not self.playing: self._menu(q, c)
        elif kind == 'end': self._end(q, c)
        elif kind: self._card(q, c, *self.card)
        else: self._map(q, c)
        q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(212 if self.rtl else 36, 14, W-248, 72), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c); LOOK.draw(q, self.rtl, 50, c['barink'], c['bar'])
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _pillar(self, q, c, x, foot, wide, high, p, done, name=True):
        """One pillar with its three parts, filled in as far as they are built."""
        plain = self._plain(); col = QColor(COLOUR[p]) if not plain else QColor(c['ink']); line = QPen(QColor(c['line']), 2.5)
        q.setPen(line); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(x-wide*.72, foot-high*.09, wide*1.44, high*.09), 3, 3); h = high*.25
        for l in range(EACH):
            b = QRectF(x-wide/2, foot-high*.09-h*(l+1), wide, h-3); on = l < done; q.setPen(line if on else QPen(QColor(c['line']), 2, Qt.PenStyle.DotLine)); q.setBrush(col if on else QColor(c['empty'])); q.drawRoundedRect(b, 4, 4)
            if on: e = min(wide, h)*.2; q.setPen(NP); q.setBrush(QColor(c['bg'] if plain else '#f0c566')); q.drawPolygon(QPolygonF([QPointF(x, b.center().y()-e), QPointF(x+e, b.center().y()), QPointF(x, b.center().y()+e), QPointF(x-e, b.center().y())]))
        if done == EACH: q.setPen(line); q.setBrush(QColor(c['ink'] if plain else '#f0a820')); q.drawPolygon(QPolygonF([QPointF(x-wide*.74, foot-high*.98), QPointF(x+wide*.74, foot-high*.98), QPointF(x+wide*.5, foot-high*.09-h*3), QPointF(x-wide*.5, foot-high*.09-h*3)]))
        if name: self._text(q, QRectF(x-54, foot+3, 108, 26), self.words['pillars'][p]['name'], 20, c['ink'], MID, least=11)
    def _menu(self, q, c):
        w = self.words; g = self.game; self._bar(q, c, w['title'])
        path = QPainterPath(); path.moveTo(92, 250); path.cubicTo(110, 120, 490, 120, 508, 250); path.closeSubpath(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['bg'] if self._plain() else '#2b7a77')); q.drawPath(path); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(80, 248, 440, 18), 5, 5)
        for i, p in enumerate(PILLARS): self._pillar(q, c, 124+i*88, 420, 42, 156, p, 3)
        y = 462+self._text(q, QRectF(40, 462, W-80, 120), w['start_text'], 27, c['ink'], AL.AlignHCenter | AL.AlignTop, bold=False)+20
        rows = ([('on', w['go_on'], w['found'].format(n=g.count, total=TOTAL))] if self.can_go_on else [])+[('easy', w['easy'], w['easy_text']), ('hard', w['hard'], w['hard_text'])]; h = min(146, (H-28-y)/len(rows)-14)
        for m, t, d in rows:
            box = QRectF(36, y, W-72, h); q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() else {'on': '#a4563e', 'easy': '#266864', 'hard': '#46648c'}[m])); q.drawRoundedRect(box, 22, 22)
            self._text(q, QRectF(52, y+h*.08, W-104, h*.46), t, 38, c['buttonink'], MID); self._text(q, QRectF(56, y+h*.52, W-112, h*.42), d, 23, c['buttonink'], MID, bold=False, least=14); self.buttons.append((box, lambda m=m: self.modeTapped.emit(m))); y += h+14
    def _riddle(self, q, c, y, i):
        """The riddle box: whose it is, the hints given so far, and two buttons. Returns where it ends."""
        w = self.words; p = PILLAR_OF[i]; clue = self.game.clue.get(i, 0); it = w['items'][i]; lines = it['hints'][:clue+1]+([w['look_in'].format(room=w['rooms'][self.game.spots[self.game.where[i]]])] if clue > 1 and i in self.game.where else [])
        px = 28; wide = W-104
        while px > 17 and sum(self._height(q, t, px, wide)+8 for t in lines) > 178: px -= 1
        high = 56+sum(self._height(q, t, px, wide)+8 for t in lines)+8+58; q.setPen(QPen(QColor(c['line'] if self._plain() else COLOUR[p]), 4)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(30, y, W-60, high), 20, 20)
        self._text(q, QRectF(52, y+12, wide, 40), w['asks'].format(pillar=w['pillars'][p]['name']), 26, c['ink'] if self._plain() else QColor(COLOUR[p]).lighter(190) if self.theme == 'night' else COLOUR[p]); t = y+54
        for l in lines: t += self._text(q, QRectF(52, t, wide, 400), l, px, c['ink'], bold=False)+8
        a, b = QRectF(46, y+high-60, 246, 50), QRectF(308, y+high-60, 246, 50)
        if clue < 2: self._button(q, a, w['more'], 23, lambda: self.hintTapped.emit(i))
        if len(self.game.left_to_find) > 1: self._button(q, b if clue < 2 else a, w['other'], 23, self.otherTapped.emit)
        return y+high
    def _map(self, q, c):
        w = self.words; g = self.game; plain = self._plain(); self._bar(q, c, w['title'])
        for i, p in enumerate(PILLARS): self._pillar(q, c, 76+i*112, 238, 46, 124, p, len(g.placed[p]))
        i = g.asking; y = 282
        if i: y = self._riddle(q, c, y, i)
        else:
            t = w['choose'] if g.held else w['left'].format(n=len([k for k in g.where if k in PILLAR_OF])); q.setPen(QPen(QColor(c['line']), 3) if plain else NP); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(30, y, W-60, 88), 20, 20); self._text(q, QRectF(48, y+6, W-96, 76), t, 28, c['ink'], MID); y += 88
        # the map takes what is left
        k = min(7.9, (H-64-y-16)/61.5); ox = W/2-1*k; top = y+14+30.3*k; self.at = k, ox, top; P = lambda a, b: QPointF(ox+a*k, top+b*k); LINE = QColor(c['line'])
        here = room_at(self.you[0], self.you[1]); look = g.spots[g.where[i]] if i and g.clue.get(i, 0) > 1 and i in g.where else ''
        for name, r in ROOMS.items():
            r = r['r']; lit = name == look; q.setPen(QPen(QColor('#f0a820') if lit and not plain else LINE, 7 if lit else 3.5)); q.setBrush(QColor(c[name])); q.drawRoundedRect(QRectF(P(r[0]+.35, r[1]+.35), P(r[0]+r[2]-.35, r[1]+r[3]-.35)), 7, 7)
        q.setPen(QPen(QColor(c['bg']), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for a, b in (((-14, 4), (-14, 7)), ((14, 4), (14, 7)), ((-1.8, -12), (1.8, -12)), ((-10.4, 13), (-6.6, 13)), ((6.6, 13), (10.4, 13)), ((0, 20.9), (0, 23.9))): q.drawLine(P(*a), P(*b))
        for p, (a, b) in zip(PILLARS, WORLD['pillars']): q.setPen(QPen(LINE, 2)); q.setBrush(QColor(c['ink'] if plain else COLOUR[p])); q.drawEllipse(P(a, b), 1.25*k, 1.25*k)
        for name, r in ROOMS.items(): r = r['r']; m = P(r[0]+r[2]/2, r[1]+r[3]/2+(2.4 if name == 'yard' else 0)); self._text(q, QRectF(m.x()-r[2]*k/2+4, m.y()-18, r[2]*k-8, 36), w['map_names'][name], 23, c.get('plan', c['ink']), MID, least=11)
        x, z, turn = self.you; q.save(); q.translate(P(x, z)); q.rotate(-math.degrees(turn)); q.setPen(NP); h = QColor(c['you']); h.setAlpha(55); q.setBrush(h); q.drawEllipse(QPointF(0, 0), 25, 25); q.setPen(QPen(QColor(c['bg']), 3)); q.setBrush(QColor(c['you'])); q.drawPolygon(QPolygonF([QPointF(0, -22), QPointF(15, 16), QPointF(0, 7), QPointF(-15, 16)])); q.restore()
        self._text(q, QRectF(210 if self.rtl else 30, H-50, W-240, 42), w['tip'], 22, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False); self._button(q, QRectF(30 if self.rtl else W-196, H-54, 166, 46), w['new'], 21, self.menuTapped.emit)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 50); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _card(self, q, c, kind, i):
        w = self.words; g = self.game; plain = self._plain(); p = PILLAR_OF.get(i); top = 330; more = False
        if kind in ('item', 'fact'):
            if i not in self.pics: self.pics = {i: QPixmap(os.path.join(ASSETS, 'cards', i+'.jpg'))}
            m = self.pics[i]
            if not m.isNull(): cut = m.width()*top/W; q.drawPixmap(QRectF(0, 0, W, top), m, QRectF(0, max(0, (m.height()-cut)/2), m.width(), min(cut, m.height())))
            title, ar = w['items'][i]['title'], ARABIC['items'][i]; clue = g.clue.get(i, 0)
            if kind == 'fact': lines = [w['items'][i]['fact']]
            else: lines = w['items'][i]['hints'][:clue+1]+([w['about'].format(about=w['pillars'][p]['about'])] if clue > 1 and p else []); more = clue < (2 if p else 1)
            if kind == 'fact' and p:                                            # which pillar it went on
                top += 58; q.setPen(QPen(QColor(c['line']), 3) if plain else NP); q.setBrush(QColor(c['bg'] if plain else COLOUR[p])); q.drawRect(QRectF(0, top-58, W, 58)); self._text(q, QRectF(20, top-56, W-40, 54), w['pillars'][p]['name'], 32, c['ink'] if plain else '#fffaf0', MID)
        elif kind == 'pillar':
            q.fillRect(QRectF(0, 0, W, top), QColor(c['bg'] if plain else COLOUR[i])); q.setPen(NP); q.setBrush(QColor(c['bg'])); q.drawRoundedRect(QRectF(200, 24, 200, top-48), 24, 24); self._pillar(q, c, W/2, top-44, 74, top-84, i, len(g.placed[i]), False); title, ar, lines = w['pillars'][i]['name'], ARABIC['pillars'][i], w['pillars'][i]['text']
        else: title, ar, lines, top = w['chest'], '', [w['chest_text']], 90
        y = top+20
        if self.lang != 'ar' and ar: y += self._text(q, QRectF(36, y, W-72, 84), ar, 46, c['accent'], family=ARABIC_FONT, rtl=True)+2
        y += self._text(q, QRectF(36, y, W-72, 104), title, 44, c['ink'], least=28)+14; room = (820 if more else 896)-y-14*(len(lines)-1); px = 32
        while px > 18 and sum(self._height(q, t, px) for t in lines) > room: px -= 1
        for t in lines: y += self._text(q, QRectF(36, y, W-72, 900), t, px, c['ink'], bold=False)+14
        if more: self._button(q, QRectF(36, 828, W-72, 72), w['more'], 32, lambda: self.hintTapped.emit(i), '#986c28')
        self._button(q, QRectF(36, 916, W-72, 84), w['back'], 34, self._back)
    def _back(self): self.show_map(); self.backTapped.emit()
    def _end(self, q, c):
        w = self.words; g = self.game; self._bar(q, c, w['title'])
        path = QPainterPath(); path.moveTo(92, 270); path.cubicTo(110, 120, 490, 120, 508, 270); path.closeSubpath(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['bg'] if self._plain() else '#2b7a77')); q.drawPath(path); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(80, 268, 440, 18), 5, 5)
        for i, p in enumerate(PILLARS): self._pillar(q, c, 124+i*88, 448, 44, 164, p, 3)
        y = 500; y += self._text(q, QRectF(36, y, W-72, 110), w['end'], 42, c['ink'], AL.AlignHCenter | AL.AlignTop, least=26)+16; y += self._text(q, QRectF(48, y, W-96, 130), w['end_text'], 28, c['ink'], AL.AlignHCenter | AL.AlignTop, bold=False)+18
        self._text(q, QRectF(36, y, W-72, 50), w['first_time'].format(n=g.first_time, total=TOTAL), 28, c['accent'], AL.AlignHCenter | AL.AlignTop); self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        for box, do in self.buttons:
            if box.adjusted(-6, -6, 6, 6).contains(QPointF(x, y)): do(); return
        if self.card and self.card[0] != 'end' and self.playing: return
        if LOOK.under(x, y, self.rtl): self.lookTapped.emit(); return
        if y < 100 and abs(x-(64 if self.rtl else W-64)) < 46: self.sound = not self.sound; self.update(); self.soundTapped.emit(); return
        if self.playing and not self.card:
            s, ox, top = self.at; name = room_at((x-ox)/s, (y-top)/s)
            if name: self.roomTapped.emit(name)
