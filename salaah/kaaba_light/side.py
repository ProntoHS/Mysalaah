"""The 7" screen: choose a game, then a map, a live compass and hints, and a card about each city once the light has reached Makkah.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .game import CITIES, KAABA, MODES, along, arc, bearing, km, off, on_flat_map, point
from .view import FONT, ARABIC_FONT
QRectF, QPointF, QColor, QPen, QFont, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen, QtGui.QFont, QtGui.QPainter

with open(os.path.join(ASSETS, 'strings', 'arabic.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', button='#266864', buttonink='#fdf8ec', gold='#d99a2b', paper='#fffdf6'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', button='#ffffff', buttonink='#000000', gold='#000000', paper='#ffffff'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', button='#000000', buttonink='#ffffff', gold='#ffffff', paper='#2a2a2a')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', paper='#15110c')
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter; TOP = AL.AlignHCenter | AL.AlignTop

def rose(q, s, c, R, turn, letters=True, qibla=None):
    """A compass card round 0,0: turned so that `turn` degrees is at the top."""
    plain = s._plain(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(QColor(c['paper'])); q.drawEllipse(QPointF(0, 0), R, R); q.save(); q.rotate(-turn)
    for i in range(72): q.setPen(QPen(QColor(c['ink']), 2.2 if i % 9 == 0 else 1)); q.save(); q.rotate(i*5); q.drawLine(QPointF(0, -R+3), QPointF(0, -R+(12 if i % 9 == 0 else 7))); q.restore()
    for i in (1, 3, 5, 7, 0, 2, 4, 6):
        L, w = (R*.62, R*.13) if i % 2 == 0 else (R*.44, R*.09); q.save(); q.rotate(i*45); north = i == 0
        for e in (-1, 1): q.setPen(QPen(QColor(c['ink']), 1)); q.setBrush(QColor((c['ink'] if (e > 0) == (not north) or plain and north else c['bg']) if plain else ('#a4563e' if e < 0 else '#d8604b') if north else ('#266864' if e < 0 else '#4c9a94'))); q.drawPolygon(QtGui.QPolygonF([QPointF(0, 0), QPointF(e*w, -w*1.1), QPointF(0, -L)]))
        q.restore()
    if qibla is not None: q.save(); q.rotate(qibla); q.setPen(QPen(QColor(c['gold']), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.drawLine(QPointF(0, 0), QPointF(0, -R*.93)); q.setBrush(QColor('#1b1a1f' if not plain else c['bg'])); q.setPen(QPen(QColor(c['gold']), 4)); q.drawRect(QRectF(-11, -R-11, 22, 22)); q.restore()
    if letters:
        for i, k in enumerate(('n', 'e', 's', 'w')): a = i*math.pi/2; q.save(); q.translate(math.sin(a)*R*.76, -math.cos(a)*R*.76); q.rotate(turn); s._text(q, QRectF(-R*.2, -R*.13, R*.4, R*.26), s.words['points'][k][:1], R*.2, '#a4563e' if k == 'n' and not plain else c['ink'], MID, least=8); q.restore()
    q.restore()

class Compass(QtWidgets.QWidget):
    """The live compass. It is a widget of its own, so that turning repaints only this and not the whole page."""
    def __init__(self, panel): super().__init__(panel); self.p = panel; self.way = 0.; self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.hide()
    def paintEvent(self, _):
        s = self.p; c = THEMES[s.theme]; q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing); q.fillRect(self.rect(), QColor(c['bg'])); k = self.width()/540; q.scale(k, k); q.translate(540-116 if s.rtl else 116, 112); rose(q, s, c, 92, self.way)
        q.setPen(QPen(QColor(c['bg']), 2)); q.setBrush(QColor(c['gold'])); q.drawPolygon(QtGui.QPolygonF([QPointF(0, -84), QPointF(-13, -109), QPointF(13, -109)])); left = -540+116 if s.rtl else 130; s._text(q, QRectF(left, -70, 290, 40), s.words['facing'], 25, c['accent']); s._text(q, QRectF(left, -28, 290, 50), s.words['points'][point(self.way)], 38, c['ink']); s._text(q, QRectF(left, 26, 290, 46), '%d°' % (round(self.way) % 360), 34, c['ink']); q.end()

class SidePanel(QtWidgets.QWidget):
    modeTapped = Signal(str)       # 'light', 'where', 'sky', or 'on' (carry on)
    menuTapped = Signal()          # New game
    hintTapped = Signal()
    nextTapped = Signal()          # on to the next city
    soundTapped = Signal()

    def __init__(self, words, view, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.view, self.theme, self.rtl, self.lang, self.font_name = words, view, theme, rtl, lang, font or FONT
        self.page = 'menu'; self.what = None; self.can_go_on = False; self.sound = True; self.down = None; self.buttons = []; self.maps = {}; self.compass = Compass(self)
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_menu(self, can_go_on): self.page = 'menu'; self.can_go_on = can_go_on; self.update()
    def show_game(self): self.page = 'game'; self.update()
    def show_card(self, city): self.page = 'card'; self.what = city; self.update()
    def show_end(self): self.page = 'end'; self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name
        if rtl is not None: self.rtl = rtl
        self.update()
    def facing(self, way):
        """The mihrab has turned: the compass follows, and nothing else is painted again."""
        if abs(off(way, self.compass.way)) > .4: self.compass.way = way; self.compass.update()
    def update(self): self._place(); self.compass.update(); super().update()
    def resizeEvent(self, _): self._place()
    def _place(self): k, x, y = self._scale(); g = self.view.game; self.compass.setGeometry(int(x+30*k), int(y+(462 if g.mode == 'light' else 250)*k), int(540*k), int(214*k)); self.compass.setVisible(self.page == 'game' and g.mode in ('light', 'where') and g.target is not None)

    # ---- drawing ----
    def _scale(self): k = min(self.width()/W, self.height()/H); return k, (self.width()-W*k)/2, (self.height()-H*k)/2
    def _font(self, px, bold=True, family=None):
        f = QFont(family or self.font_name); f.setPixelSize(int(px)); f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium); return f
    def _text(self, q, box, t, px, col, align=None, bold=True, least=15, family=None, rtl=None):
        """Draw wrapped text as big as it fits, up to px. Returns the height used."""
        rtl = self.rtl if rtl is None else rtl; o = QtGui.QTextOption(align if align is not None else AL.AlignLeft | AL.AlignTop); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap)      # Qt mirrors AlignLeft for right-to-left text
        while True:
            q.setFont(self._font(px, bold, family)); r = q.boundingRect(QRectF(box), t, o)
            if (r.height() <= box.height() and r.width() <= box.width()+1) or px <= least: break
            px -= 1
        q.setPen(QColor(col)); q.drawText(QRectF(box), t, o); return r.height()
    def _plain(self): return self.theme not in ('colour', 'night')
    def _x(self, x, w): return W-x-w if self.rtl else x                   # everything beside something else swaps sides for Arabic and Urdu
    def _button(self, q, box, t, px, do, col=None):
        c = THEMES[self.theme]; q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() or not col else col)); q.drawRoundedRect(box, 18, 18); self._text(q, box.adjusted(12, 4, -12, -4), t, px, c['buttonink'], MID); self.buttons.append((box, do))
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg'])); k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); self.buttons = []
        dict(menu=self._menu, game=self._game, card=self._card, end=self._end)[self.page](q, c); q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(120 if self.rtl else 36, 14, W-156, 76), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c)
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 52); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _map(self, q, c, box, places, lines=False, whole=False):
        """A flat map with the cities and Makkah on it. lines: also the way the light goes, which bends on a flat map."""
        paths = {p: [along(p, bearing(p), arc(p)*i/40) for i in range(41)] for p in places}; pts = [KAABA]+list(places)+([v for l in paths.values() for v in l] if lines else [])
        lat0, lat1, lon0, lon1 = min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts); shape = box.width()/box.height(); wide = min(360., max(64., (lon1-lon0)*1.32, (lat1-lat0)*1.5*shape)) if not whole else 360.; tall = wide/shape; cx = max(-180+wide/2, min(180-wide/2, (lon0+lon1)/2)); cy = max(-90+tall/2, min(90-tall/2, (lat0+lat1)/2)) if tall < 180 else 0.
        plain = self._plain(); k = self._scale()[0]; key = (self.theme, int(box.width()*k), round(cx, 2), round(cy, 2), round(wide, 2))
        if key not in self.maps:
            if len(self.maps) > 8: self.maps = {}
            E = self.view.earth_picture; z = E.width()/360; im = E.copy(int((cx-wide/2+180)*z), int((90-cy-tall/2)*z), max(2, int(wide*z)), max(2, int(tall*z))).scaled(int(box.width()*k), int(box.height()*k), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if plain: im = im.convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
            self.maps[key] = im
        path = QtGui.QPainterPath(); path.addRoundedRect(box, 16, 16); q.save(); q.setClipPath(path); q.drawImage(box, self.maps[key])
        if self.theme == 'light': q.fillRect(box, QColor(255, 255, 255, 90))
        at = lambda p: QPointF(box.left()+(p[1]-cx+wide/2)/wide*box.width(), box.top()+(cy+tall/2-p[0])/tall*box.height())
        if lines:
            for p in places:
                if not whole: q.setPen(QPen(QColor(255, 255, 255, 170), 2.5, Qt.PenStyle.DotLine)); q.drawLine(at(p), at(KAABA))
                for col, w in ((QColor(60, 30, 0, 120), 8 if not whole else 5), (QColor('#ffd257' if not plain else '#ffffff'), 4.5 if not whole else 2.6)): q.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPolyline(QtGui.QPolygonF([at(v) for v in paths[p]]))
        r = 11 if not whole else 6.5
        for p in places: q.setPen(QPen(QColor('#ffffff'), 3)); q.setBrush(QColor('#e8503f' if not plain else '#000000')); q.drawEllipse(at(p), r, r)
        o = at(KAABA); q.setPen(QPen(QColor('#ffd257' if not plain else '#ffffff'), 4)); q.setBrush(QColor('#1b1a1f')); q.drawRect(QRectF(o.x()-11, o.y()-11, 22, 22)); q.restore(); q.setPen(QPen(QColor(c['line']), 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(path)
    def hints(self):
        """Three for every question. The first never gives the answer."""
        g = self.view.game; w = self.words['hints']; t = g.target
        if not t: return []
        way = g.way(t); fill = dict(city=self.view.city(t), point=self.words['points_in'][point(way)], n=round(way) % 360, km='{:,}'.format(int(round(km(g.place(t)), -1)))); l = list(w[g.sign] if g.mode == 'sky' else w[g.mode])
        if g.mode == 'light' and abs(off(way, on_flat_map(g.place(t)))) > 25: l[0] = w['round']
        return [v.format(**fill) for v in l]
    def _hint_box(self, q, c, y, foot, px=30):
        g = self.view.game; w = self.words; hints = self.hints()[:g.clue+1]; more = g.clue < 2; high = foot-y; q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(24, y, W-48, high), 20, 20); t = y+10+self._text(q, QRectF(44, y+10, W-88, 36), w['look'], 25, c['accent'])+4
        self._text(q, QRectF(44, t, W-88, y+high-t-(68 if more else 10)), '\n'.join(hints), px, c['ink'], bold=False)
        if more: self._button(q, QRectF(44, y+high-62, W-88, 50), w['more'], 25, self.hintTapped.emit, '#986c28')
    def _game(self, q, c):
        g = self.view.game; w = self.words; t = g.target; self._bar(q, c, w['modes'][g.mode]['name'] if g.mode else w['title'])
        if not t: return
        it = w['cities'][t]; self._text(q, QRectF(36, 114, W-72, 30), w['progress'].format(n=g.at+1, total=g.total), 23, c['accent'], TOP)
        if g.mode == 'light':
            name = self.view.city(t); name = name[:1].upper()+name[1:]; self._text(q, QRectF(36, 142, W-72, 50), name+(', '+it['country'] if it['country'] else ''), 36, c['ink'], TOP); self._map(q, c, QRectF(30, 200, W-60, 250), [g.place(t)[:2]]); self._hint_box(q, c, 684, 916, 27)
        elif g.mode == 'where': self._text(q, QRectF(36, 148, W-72, 96), w['ask']['where'], 42, c['ink'], MID); self._hint_box(q, c, 486, 912, 34)
        else:
            way = g.way(t); y = 150; y += self._text(q, QRectF(36, y, W-72, 56), w['signs'][g.sign].format(city=self.view.city(t)), 40, c['ink'], TOP)+8; y += self._text(q, QRectF(36, y, W-72, 90), w['no_compass'].format(point=w['points_in'][point(way)]), 28, c['ink'], TOP, bold=False)+12; R = 118; q.save(); q.translate(W/2, y+R+14); rose(q, self, c, R, 0, qibla=way); q.restore(); self._hint_box(q, c, y+2*R+32, 912, 31)
        self._button(q, QRectF(36, 930, W-72, 70), w['new'], 28, self.menuTapped.emit)
    def _card(self, q, c):
        w = self.words; g = self.view.game; t = self.what; it = w['cities'][t]; p = g.place(t)[:2]; way = bearing(p); name = self.view.city(t); name = name[:1].upper()+name[1:]; self._bar(q, c, name+(', '+it['country'] if it['country'] else '')); self._map(q, c, QRectF(30, 122, W-60, 280), [p], lines=True); y = 416
        y += self._text(q, QRectF(36, y, W-72, 62), ARABIC['qibla'], 36, c['accent'], TOP, family=ARABIC_FONT, rtl=True)+2 if self.lang != 'ar' else 0; y += self._text(q, QRectF(36, y, W-72, 50), w['qibla'].format(point=w['points'][point(way)], n=round(way) % 360), 36, c['ink'], TOP)+2; y += self._text(q, QRectF(36, y, W-72, 40), w['far'].format(km='{:,}'.format(int(round(km(p), -1)))), 28, c['accent'], TOP)+16
        text = it['fact']+('\n'+w['curve'] if abs(off(way, on_flat_map(p))) > 9 else ''); self._text(q, QRectF(36, y, W-72, 900-y), text, 31, c['ink'], bold=False); self._button(q, QRectF(36, 916, W-72, 84), w['next'], 34, self.nextTapped.emit)
    def _menu(self, q, c):
        w = self.words; g = self.view.game; plain = self._plain(); self._bar(q, c, w['title']); self._map(q, c, QRectF(30, 120, W-60, 216), [v[:2] for v in CITIES.values()], lines=True, whole=True); y = 350; y += self._text(q, QRectF(36, y, W-72, 130), w['start_text'], 26, c['ink'], TOP, bold=False)+14
        rows = ([('on', w['go_on'], w['modes'][g.mode]['name']+'  ·  '+w['progress'].format(n=g.at, total=g.total))] if self.can_go_on else [])+[(m, w['modes'][m]['name'], w['modes'][m]['text']) for m in MODES]; h = min(134, (H-20-y)/len(rows)-12)
        for m, t, d in rows:
            box = QRectF(36, y, W-72, h); q.setPen(QPen(QColor(c['line']), 3) if plain else NP); q.setBrush(QColor(c['button'] if plain else {'on': '#a4563e', 'light': '#266864', 'where': '#4a6fa0', 'sky': '#4a4380'}[m])); q.drawRoundedRect(box, 22, 22)
            self._text(q, QRectF(52, y+h*.07, W-104, h*.46), t, 35, c['buttonink'], MID); self._text(q, QRectF(54, y+h*.52, W-108, h*.42), d, 22, c['buttonink'], MID, bold=False, least=12); self.buttons.append((box, lambda m=m: self.modeTapped.emit(m))); y += h+12
    def _end(self, q, c):
        w = self.words; g = self.view.game; self._bar(q, c, w['title']); self._map(q, c, QRectF(30, 122, W-60, 270), [g.place(t)[:2] for t in g.list], lines=True, whole=True); y = 416; y += self._text(q, QRectF(36, y, W-72, 100), w['end'][g.mode], 44, c['ink'], TOP, least=26)+12; y += self._text(q, QRectF(40, y, W-80, 90), w['end_text'], 30, c['ink'], TOP, bold=False)+24; n = g.total; gap = min(66, 520/n)
        for i in range(n):
            x = W/2+(i-(n-1)/2)*gap; r = gap*.42; q.setPen(QPen(QColor(c['line'] if self._plain() else '#b9791c'), 2.5)); q.setBrush(QColor(c['gold']) if i < g.stars else QColor(c['box'])); q.drawPolygon(QtGui.QPolygonF([QPointF(x+(r if j % 2 == 0 else r*.45)*math.sin(j*math.pi/5), y+30-(r if j % 2 == 0 else r*.45)*math.cos(j*math.pi/5)) for j in range(10)]))
        y += 74; y += self._text(q, QRectF(36, y, W-72, 44), w['stars'].format(n=g.stars, total=n), 30, c['accent'], TOP)+6; self._text(q, QRectF(48, y, W-96, 902-y), w['star_help'], 24, c['ink'], TOP, bold=False); self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        for box, do in self.buttons:
            if box.adjusted(-5, -5, 5, 5).contains(QPointF(x, y)): do(); return
        if y < 104 and abs(x-(64 if self.rtl else W-64)) < 56: self.sound = not self.sound; self.update(); self.soundTapped.emit()
