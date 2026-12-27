"""The 7" screen: choose a game, then the question with its hints, and a card about each prayer once it is found.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .game import MODES
from .sky import PRAYERS, clock
from .view import COLOUR, FONT, ARABIC_FONT, sky_at
QRectF, QPointF, QColor, QPen, QFont, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen, QtGui.QFont, QtGui.QPainter

with open(os.path.join(ASSETS, 'strings', 'arabic_names.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
FARD = dict(fajr=2, dhuhr=4, asr=4, maghrib=3, isha=4)
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', button='#266864', buttonink='#fdf8ec', gold='#d99a2b'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', button='#ffffff', buttonink='#000000', gold='#000000'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', button='#000000', buttonink='#ffffff', gold='#ffffff')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611')
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter

class Dial(QtWidgets.QWidget):
    """The stick and its shadow from above, as they are now. South is at the top, the way you face on the big screen.
    It is a widget of its own, so that a moving shadow repaints only this and not the whole page."""
    def __init__(self, panel): super().__init__(panel); self.p = panel; self.t = 12.; self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.hide()
    def paintEvent(self, _):
        s = self.p; c = THEMES[s.theme]; plain = s._plain(); g = s.game; d = g.day; w = s.words; q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); k = self.width()/540; q.scale(k, k); q.translate(540-122 if s.rtl else 122, 122)
        up, way = d.sun(self.t); tip = d.shadow(self.t); day = up > .5; size = 88/(d.asr_shadow*1.18); a = (way-180)*math.pi/180; x, y = math.sin(a), -math.cos(a); ink = QColor(c['ink'])
        q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['box'] if plain or day else '#8d90ad')); q.drawEllipse(QPointF(0, 0), 92, 92); q.setBrush(Qt.BrushStyle.NoBrush)
        q.setPen(QPen(ink if plain else QColor('#456899'), 3, Qt.PenStyle.DashLine if plain else Qt.PenStyle.SolidLine)); q.drawEllipse(QPointF(0, 0), d.noon_shadow*size, d.noon_shadow*size)
        q.setPen(QPen(ink if plain else QColor('#cc8c1f'), 5)); q.drawEllipse(QPointF(0, 0), d.asr_shadow*size, d.asr_shadow*size)
        if tip: n = min(91, tip*size); q.setPen(QPen(ink, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.drawLine(QPointF(0, 0), QPointF(-x*n, -y*n))
        if day: q.setPen(QPen(ink if plain else QColor('#b9791c'), 2.5)); q.setBrush(QColor(c['gold'] if plain else '#f6b73c')); q.drawEllipse(QPointF(x*106, y*106), 13, 13)
        q.setPen(NP); q.setBrush(ink); q.drawEllipse(QPointF(0, 0), 8, 8)
        left = -540+122 if s.rtl else 136; row = QRectF(left, -96, 282, 78); s._text(q, row, w['shadow'] if day else w['no_shadow'], 26, c['accent'])
        if day and (g.mode != 'read' or g.clue > 1):
            for i, (name, col, dash) in enumerate((('ring_noon', '#456899', True), ('ring_asr', '#cc8c1f', False))):
                yy = 14+i*52; q.setPen(QPen(ink if plain else QColor(col), 3 if i == 0 else 5, Qt.PenStyle.DashLine if plain and dash else Qt.PenStyle.SolidLine)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawEllipse(QPointF(left+282-16 if s.rtl else left+16, yy), 13, 13); s._text(q, QRectF(left if s.rtl else left+44, yy-25, 238, 50), w[name], 23, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False)
        q.end()

class SidePanel(QtWidgets.QWidget):
    modeTapped = Signal(str)       # 'set', 'read', 'keep', or 'on' (carry on)
    menuTapped = Signal()          # New game
    hintTapped = Signal()
    backTapped = Signal()          # on to the next one
    soundTapped = Signal()

    def __init__(self, words, game, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.game, self.theme, self.rtl, self.lang, self.font_name = words, game, theme, rtl, lang, font or FONT
        self.card = None; self.playing = False; self.can_go_on = False; self.sound = True; self.down = None; self.buttons = []; self.dial = Dial(self)
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_card(self, kind, p=''): self.card = (kind, p); self.update()
    def show_question(self): self.card = None; self.update()
    def show_menu(self, can_go_on): self.playing = False; self.card = None; self.can_go_on = can_go_on; self.update()
    def show_game(self): self.playing = True; self.card = None; self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name
        if rtl is not None: self.rtl = rtl
        self.update()

    def sun_at(self, t):
        """The sun has moved: the little dial follows, and nothing else is painted again."""
        if abs(t-self.dial.t) > .015: self.dial.t = t; self.dial.update()
    def update(self): self._place(); self.dial.update(); super().update()
    def resizeEvent(self, _): self._place()
    def _place(self): k, x, y = self._scale(); self.dial.setGeometry(int(x+30*k), int(y+668*k), int(540*k), int(244*k)); self.dial.setVisible(self.playing and not self.card and self.game.target is not None)

    # ---- drawing ----
    def _scale(self): k = min(self.width()/W, self.height()/H); return k, (self.width()-W*k)/2, (self.height()-H*k)/2
    def _font(self, px, bold=True, family=None):
        f = QFont(family or self.font_name); f.setPixelSize(int(px)); f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium); return f
    def _text(self, q, box, t, px, col, align=None, bold=True, least=16, family=None, rtl=None):
        """Draw wrapped text as big as it fits, up to px. Returns the height used."""
        rtl = self.rtl if rtl is None else rtl; o = QtGui.QTextOption(align if align is not None else AL.AlignLeft | AL.AlignTop); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap)      # Qt mirrors AlignLeft for right-to-left text
        while True:
            q.setFont(self._font(px, bold, family)); r = q.boundingRect(QRectF(box), t, o)
            if (r.height() <= box.height() and r.width() <= box.width()+1) or px <= least: break
            px -= 1
        q.setPen(QColor(col)); q.drawText(QRectF(box), t, o); return r.height()
    def _height(self, q, t, px, w=W-72):
        q.setFont(self._font(px, False)); o = QtGui.QTextOption(); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap); return q.boundingRect(QRectF(0, 0, w, 5000), t, o).height()
    def _plain(self): return self.theme not in ('colour', 'night')
    def _button(self, q, box, t, px, do, col=None):
        c = THEMES[self.theme]; q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() or not col else col)); q.drawRoundedRect(box, 18, 18); self._text(q, box.adjusted(12, 4, -12, -4), t, px, c['buttonink'], MID); self.buttons.append((box, do))
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg'])); k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); self.buttons = []
        if not self.playing: self._menu(q, c)
        elif self.card and self.card[0] == 'end': self._end(q, c)
        elif self.card: self._fact(q, c, self.card[1])
        else: self._question(q, c)
        q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(120 if self.rtl else 36, 14, W-156, 76), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c)
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 52); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _arc(self, q, c, top, high, mark=None, names=True):
        """The whole day as a picture: the sun's path from first light to dark, with the start of each prayer on it."""
        d = self.game.day; plain = self._plain(); a, b = d.start['fajr']-.7, d.start['isha']+.8; box = QRectF(30, top, W-60, high); X = lambda t: box.left()+(t-a)/(b-a)*box.width(); peak = max(20., d.sun(d.noon)[0]); base = top+high*.70; Y = lambda t: base-max(-18., d.sun(t)[0])/(peak if d.sun(t)[0] > 0 else 18)*high*(.50 if d.sun(t)[0] > 0 else .07)
        path = QtGui.QPainterPath(); path.addRoundedRect(box, 20, 20); q.save(); q.setClipPath(path)
        if plain: q.fillRect(box, QColor(c['box']))
        else:
            for i in range(180):
                t = a+(b-a)*(i+.5)/180; k = sky_at(d.light(t), max(0., min(1., (d.noon-t)/1.5+.5))); h = QtGui.QLinearGradient(0, top, 0, base); h.setColorAt(0, QColor.fromRgbF(*k['Z'])); h.setColorAt(1, QColor.fromRgbF(*[(k['H'][j]+k['G'][j])/2 for j in range(3)])); q.fillRect(QRectF(box.left()+box.width()*i/180, top, box.width()/180+1, base-top), h)
            q.fillRect(QRectF(box.left(), base, box.width(), high), QColor('#d9c49a'))
        q.restore(); ink = QColor(c['ink'] if plain else '#20463f'); q.setPen(QPen(ink, 2.5)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(path); q.drawLine(QPointF(box.left(), base), QPointF(box.right(), base))
        q.setPen(QPen(ink if plain else QColor(255, 255, 255, 170), 3, Qt.PenStyle.DotLine)); q.drawPolyline(QtGui.QPolygonF([QPointF(X(a+(b-a)*i/60), Y(a+(b-a)*i/60)) for i in range(61)]))
        for i, p in enumerate(PRAYERS):
            t = d.start[p]; on = mark in (None, p); o = QPointF(X(t), Y(t)); z = 15 if p == mark else 10
            q.setPen(QPen(QColor(c['bg'] if plain else '#fffaf0'), 3)); q.setBrush(QColor(c['ink'] if plain else '#f6b73c' if p in ('dhuhr', 'asr') else COLOUR[p]) if on else QColor(150, 150, 150, 160)); q.drawEllipse(o, z, z)
            if names and on: m = min(max(o.x(), box.left()+52), box.right()-52); self._text(q, QRectF(m-52, min(base+high*(.17 if i % 2 == 0 or mark else .055), top+high-27), 104, 26), self.words['prayers'][p]['name'], 19, ink, MID, least=11)
    def _lights(self, q, c, y):
        """Five small lamps: how much of the day is done. In 'Read the sky' there are eight, one for each sky."""
        g = self.game; n = len(g.list); gap = 520/n
        for i in range(n):
            p = PRAYERS[i] if g.mode != 'read' else (g.list[i] if i < g.at else None); on = p in g.lit if g.mode != 'read' else i < g.at; x = W/2+(i-(n-1)/2)*gap*(-1 if self.rtl else 1); q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['bg']) if not on else QColor(c['ink'] if self._plain() else COLOUR[p])); q.drawEllipse(QPointF(x, y), 17, 17)
            if on: q.setPen(QPen(QColor(c['bg']), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPolyline(QtGui.QPolygonF([QPointF(x-7, y+1), QPointF(x-2, y+6), QPointF(x+8, y-6)]))
            if g.mode != 'read': self._text(q, QRectF(x-52, y+22, 104, 28), self.words['prayers'][p]['name'], 20, c['ink'], MID, least=11)
    def _hints(self):
        """What to look for, for the prayer being asked about. It never gives the name away in 'Read the sky'."""
        g = self.game; w = self.words; p = g.target; more = w['prayers'][p].get('more') or w['prayers'][p]['more%d' % g.asr]
        return ([w['read_hint']] if g.mode == 'read' else [])+[w['prayers'][p]['sign'], more]
    def _question(self, q, c):
        w = self.words; g = self.game; self._bar(q, c, w['modes'][g.mode]['name'] if g.mode else w['title']); p = g.target
        if not p: self._arc(q, c, 140, 300); self._text(q, QRectF(36, 480, W-72, 200), w['watch'], 36, c['ink'], AL.AlignHCenter | AL.AlignTop); return
        self._lights(q, c, 150); y = 222 if g.mode != 'read' else 196; ask = w['ask'][g.mode].format(prayer=w['prayers'][p]['name'])
        if g.mode != 'read' and self.lang != 'ar': y += self._text(q, QRectF(36, y, W-72, 76), ARABIC[p], 40, c['accent'], AL.AlignHCenter | AL.AlignTop, family=ARABIC_FONT, rtl=True)
        y += self._text(q, QRectF(36, y, W-72, 120), ask, 40 if g.mode != 'keep' else 36, c['ink'], AL.AlignHCenter | AL.AlignTop, least=24)+18; hints = self._hints(); lines = hints[:g.clue+1]; more = g.clue+1 < len(hints); foot = 662-(40 if g.mode == 'keep' else 0)
        px = 30
        while px > 17 and sum(self._height(q, t, px, W-112)+12 for t in lines) > foot-y-(140 if more else 68): px -= 1
        high = 60+sum(self._height(q, t, px, W-112)+12 for t in lines)+(80 if more else 8); q.setPen(QPen(QColor(c['line'] if self._plain() else COLOUR[p] if g.mode != 'read' else c['gold']), 4)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(30, y, W-60, high), 20, 20); self._text(q, QRectF(56, y+14, W-112, 40), w['look'], 25, c['accent']); t = y+54
        for l in lines: t += self._text(q, QRectF(56, t, W-112, 500), l, px, c['ink'], bold=False)+12
        if more: self._button(q, QRectF(50, y+high-72, W-100, 58), w['more'], 27, self.hintTapped.emit, '#986c28')
        if g.mode == 'keep' and g.today is g.day: self._text(q, QRectF(36, y+high+6, W-72, 40), w['today'].format(time=clock(g.day.start[p])), 27, c['accent'], AL.AlignHCenter | AL.AlignTop)
        self._button(q, QRectF(36, 930, W-72, 70), w['new'], 28, self.menuTapped.emit)
    def _fact(self, q, c, p):
        w = self.words; g = self.game; it = w['prayers'][p]; plain = self._plain(); fact = it.get('fact') or it['fact%d' % g.asr]
        q.fillRect(QRectF(0, 0, W, 92), QColor(c['bg'] if plain else COLOUR[p])); self._text(q, QRectF(30, 8, W-60, 76), it['name'], 46, c['ink'] if plain else '#fffaf0', MID); self._arc(q, c, 112, 268, p); y = 398
        if self.lang != 'ar': y += self._text(q, QRectF(36, y, W-72, 84), ARABIC[p], 48, c['accent'], AL.AlignHCenter | AL.AlignTop, family=ARABIC_FONT, rtl=True)+16
        lines = [it['sign'], fact, w['fard'].format(n=FARD[p])]+([w['today'].format(time=clock(g.day.start[p]))] if g.mode == 'keep' and g.today is g.day else []); px = 31
        while px > 17 and sum(self._height(q, t, px)+13 for t in lines) > 900-y: px -= 1
        for i, t in enumerate(lines): y += self._text(q, QRectF(36, y, W-72, 600), t, px, c['ink'] if i < 2 else c['accent'], bold=i > 1)+13
        self._button(q, QRectF(36, 916, W-72, 84), w['back'], 34, self._on)
    def _on(self): self.show_question(); self.backTapped.emit()
    def _menu(self, q, c):
        w = self.words; g = self.game; self._bar(q, c, w['title']); self._arc(q, c, 124, 220); y = 362; y += self._text(q, QRectF(36, y, W-72, 170), w['start_text'], 26, c['ink'], AL.AlignHCenter | AL.AlignTop, bold=False)+16
        rows = ([('on', w['go_on'], w['modes'][g.mode]['name']+'  ·  '+w['found'].format(n=g.at, total=len(g.list)))] if self.can_go_on else [])+[(m, w['modes'][m]['name'], w['modes'][m]['text']) for m in MODES]; h = min(134, (H-22-y)/len(rows)-12)
        for m, t, d in rows:
            box = QRectF(36, y, W-72, h); q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() else {'on': '#a4563e', 'set': '#266864', 'read': '#4a6fa0', 'keep': '#4a4380'}[m])); q.drawRoundedRect(box, 22, 22)
            self._text(q, QRectF(52, y+h*.07, W-104, h*.44), t, 36, c['buttonink'], MID); self._text(q, QRectF(54, y+h*.50, W-108, h*.44), d, 23, c['buttonink'], MID, bold=False, least=13); self.buttons.append((box, lambda m=m: self.modeTapped.emit(m))); y += h+12
    def _end(self, q, c):
        w = self.words; g = self.game; self._bar(q, c, w['title']); self._arc(q, c, 130, 300); y = 456; y += self._text(q, QRectF(36, y, W-72, 110), w['end'][g.mode], 44, c['ink'], AL.AlignHCenter | AL.AlignTop, least=26)+12; y += self._text(q, QRectF(48, y, W-96, 100), w['end_text'], 28, c['ink'], AL.AlignHCenter | AL.AlignTop, bold=False)+22; n = len(g.list); gap = min(66, 500/n)
        for i in range(n):
            x = W/2+(i-(n-1)/2)*gap; r = gap*.42; q.setPen(QPen(QColor(c['line'] if self._plain() else '#b9791c'), 2.5)); q.setBrush(QColor(c['gold']) if i < g.stars else QColor(c['box'])); q.drawPolygon(QtGui.QPolygonF([QPointF(x+(r if j % 2 == 0 else r*.45)*math.sin(j*math.pi/5), y+30-(r if j % 2 == 0 else r*.45)*math.cos(j*math.pi/5)) for j in range(10)]))
        y += 74; y += self._text(q, QRectF(36, y, W-72, 44), w['stars'].format(n=g.stars, total=n), 30, c['accent'], AL.AlignHCenter | AL.AlignTop)+6; self._text(q, QRectF(48, y, W-96, 902-y), w['star_help_read' if g.mode == 'read' else 'star_help'], 23, c['ink'], AL.AlignHCenter | AL.AlignTop, bold=False); self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        for box, do in self.buttons:
            if box.adjusted(-6, -6, 6, 6).contains(QPointF(x, y)): do(); return
        if self.playing and self.card and self.card[0] == 'fact': return
        if y < 104 and abs(x-(64 if self.rtl else W-64)) < 56: self.sound = not self.sound; self.update(); self.soundTapped.emit()
