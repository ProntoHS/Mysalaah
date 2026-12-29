"""The 7" screen: choose a walk and a town, then a map that draws itself, hints, a card for every good deed, and the best walks.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import math, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from ..looking import LOOK
from .game import MODES, READY
from .town import WAYS
from .build import places
from .view import FONT, ARABIC_FONT
QRectF, QPointF, QColor, QPen, QFont, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen, QtGui.QFont, QtGui.QPainter

W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', button='#266864', buttonink='#fdf8ec', gold='#d99a2b', paper='#fffdf6'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', button='#ffffff', buttonink='#000000', gold='#000000', paper='#ffffff'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', button='#000000', buttonink='#ffffff', gold='#ffffff', paper='#2a2a2a')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', paper='#15110c')
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter; TOP = AL.AlignHCenter | AL.AlignTop

COLOUR = {'on': '#a4563e', 'walk': '#266864', 'azaan': '#4a6fa0', 'fajr': '#4a4380'}

class Map(QtWidgets.QWidget):
    """The map. It is a widget of its own, so that walking repaints only this and not the whole page."""
    def __init__(self, panel): super().__init__(panel); self.p = panel; self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.still = None; self.hide()
    def fit(self):
        """The size of a tile, and where the corner of tile 0, 0 is, on a map 540 wide."""
        t = self.p.view.town; high = self.p.map_high-12; k = min(high/(t.N+5.6), 528/(t.N+2)); return k, 270-t.N*k/2, 6+3.6*k+(high-(t.N+5.6)*k)/2
    def tile_at(self, x, y): k, ox, oy = self.fit(); return math.floor((x-ox)/k), math.floor((y-oy)/k)
    def _streets(self, w, h, z):
        """Every street you have been in, and the start of those you have not. Kept until there is something new."""
        s = self.p; g = s.view.game; t = g.town; key = (w, h, s.theme, len(g.walked), len(g.done), len(g.taken), t.seed)
        if self.still and self.still[0] == key: return self.still[1]
        c = THEMES[s.theme]; plain = s._plain(); im = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32); im.fill(QColor(c['bg'])); q = QPainter(im); q.setRenderHint(QPainter.RenderHint.Antialiasing); q.scale(z, z); high = s.map_high; q.setPen(QPen(QColor(c['line'] if plain else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(1.5, 1.5, 537, high-3), 18, 18); k, ox, oy = self.fit(); q.setPen(NP)
        known = set(g.walked); edge = {b for a in known for b in t.near(a)}-known; road = QColor(c['paper'] if not plain else '#ffffff' if s.theme == 'light' else '#5a5a5a'); faint = QColor(road); faint.setAlpha(115 if s.theme != 'light' else 160); sea = QColor('#8fc4d6' if not plain else '#c9c9c9' if s.theme == 'light' else '#3a3a3a')
        box = lambda a, e=0.: QRectF(ox+a[0]*k-e, oy+a[1]*k-e, k+2*e, k+2*e); q.save(); clip = QtGui.QPainterPath(); clip.addRoundedRect(QRectF(3, 3, 534, high-6), 16, 16); q.setClipPath(clip)
        for a in known:
            if abs(a[1]-t.canal) <= 1: q.setBrush(sea); [q.drawRect(box((a[0]+x, t.canal))) for x in (-1, 0, 1)]
        if plain and s.theme == 'light': q.setBrush(QColor('#000000')); [q.drawRect(box(a, 1.6)) for a in known]
        q.setBrush(faint); [q.drawRect(box(a)) for a in edge]; q.setBrush(road); [q.drawRect(box(a, .4)) for a in known]
        if t.square and any(t.way[a] == 'square' for a in known): q.setBrush(sea); q.drawEllipse(box(t.square).center(), k*.34, k*.34)
        ink = QColor(c['ink']); x, y = ox+(t.start+.5)*k, oy+(t.N+1)*k; r = max(9, k*.5); q.setBrush(QColor('#a4563e') if not plain else ink); q.drawPolygon(QtGui.QPolygonF([QPointF(x-r*1.25, y-r*.1), QPointF(x, y-r*1.2), QPointF(x+r*1.25, y-r*.1)])); q.drawRect(QRectF(x-r*.85, y-r*.1, r*1.7, r*1.1))      # home
        if g.arrived or any(t.way[a] == 'plaza' or a[1] <= 0 for a in known): x, y = ox+(t.end+.5)*k, oy-2.7*k; r = max(10, k*.7); q.setBrush(QColor('#266864') if not plain else ink); q.drawPie(QRectF(x-r, y-r, 2*r, 2*r), 0, 180*16); q.drawRect(QRectF(x-r*1.4, y-1, r*2.8, r*.9)); q.drawRect(QRectF(x+r*1.6, y-r*1.5, r*.42, r*2.35))      # the mosque
        for d in g.done: x, z_, _ = t.deeds[d]; a = t.tile(x, z_); s.star(q, box(a).center(), max(7, k*.4), QColor(c['gold']) if not plain else ink, QColor('#ffffff') if s.theme != 'light' else ink)
        q.restore(); q.end(); self.still = (key, im); return im
    def paintEvent(self, _):
        s = self.p; g = s.view.game; q = QPainter(self); z = self.width()/540
        if not g.town: q.fillRect(self.rect(), QColor(THEMES[s.theme]['bg'])); q.end(); return
        q.drawImage(0, 0, self._streets(self.width(), self.height(), z)); q.setRenderHint(QPainter.RenderHint.Antialiasing); q.scale(z, z); k, ox, oy = self.fit(); c = THEMES[s.theme]; t = g.town; x, y = ox+(g.x/5.+t.N/2)*k, oy+(g.z/5.+.5)*k; r = max(11, k*.52); q.translate(x, y); q.rotate(-math.degrees(s.view.yaw)); q.setPen(QPen(QColor('#ffffff' if s.theme != 'light' else '#000000'), 2.5)); q.setBrush(QColor('#d8432f' if not s._plain() else '#ffffff' if s.theme == 'light' else '#000000')); q.drawPolygon(QtGui.QPolygonF([QPointF(0, -r*1.15), QPointF(r*.78, r*.8), QPointF(0, r*.38), QPointF(-r*.78, r*.8)])); q.end()

class SidePanel(QtWidgets.QWidget):
    startTapped = Signal(str, str)     # the walk, and the town
    placeTapped = Signal(str)          # a town was chosen, but not started
    onTapped = Signal()                # carry on with the saved walk
    menuTapped = Signal()              # New walk
    helpTapped = Signal()              # Show me
    mapTapped = Signal(float, float)   # walk back to this place
    signed = Signal(str)               # three letters for the board
    enterTapped = Signal()             # Go inside the mosque
    soundTapped = Signal()
    lookTapped = Signal()       # which way a sliding finger turns you: looking.py

    def __init__(self, words, view, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.view, self.theme, self.rtl, self.lang, self.font_name = words, view, theme, rtl, lang, font or FONT
        self.page = 'menu'; self.what = None; self.can_go_on = False; self.can_enter = False; self.sound = True; self.down = None; self.buttons = []; self.mode = 'walk'; self.place = 'east'; self.letters = None; self.pictures = {}; self.map_high = 500; self.map = Map(self)
        self.back = QtCore.QTimer(self); self.back.setSingleShot(True); self.back.timeout.connect(lambda: self.page == 'card' and self.show_game()); self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_menu(self, can_go_on): self.page = 'menu'; self.can_go_on = can_go_on; self.letters = None; self.update()
    def show_game(self): self.page = 'game'; self.update()
    def show_card(self, k): self.page = 'card'; self.what = k; self.back.start(9000); self.update()
    def show_end(self): self.page = 'end'; self.letters = [0, 0, 0] if self.view.game.rank is not None else None; self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name; self.map.still = None
        if rtl is not None: self.rtl = rtl
        self.update()
    def walked(self):
        """You have moved: the arrow on the map moves too, and nothing else is painted again."""
        if self.page == 'game': self.map.update()
    def update(self): self._place(); self.map.update(); super().update()
    def resizeEvent(self, _): self._place()
    def _place(self): k, x, y = self._scale(); self.map.setGeometry(int(x+30*k), int(y+168*k), int(540*k), int(self.map_high*k)); self.map.setVisible(self.page == 'game' and bool(self.view.game.town))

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
        dict(menu=self._menu, choose=self._choose, game=self._game, card=self._card, end=self._end)[self.page](q, c); q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(212 if self.rtl else 36, 14, W-248, 76), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c); LOOK.draw(q, self.rtl, 52, c['barink'], c['bar'])
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 52); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def star(self, q, at, r, col, rim): q.setPen(QPen(rim, 2)); q.setBrush(col); q.drawPolygon(QtGui.QPolygonF([QPointF(at.x()+(r if j % 2 == 0 else r*.46)*math.sin(j*math.pi/5), at.y()-(r if j % 2 == 0 else r*.46)*math.cos(j*math.pi/5)) for j in range(10)])); q.setPen(NP)
    def _picture(self, q, c, name, box, on=None):
        """on: for one of several pictures, whether it is the chosen one."""
        if name not in self.pictures:
            f = os.path.join(ASSETS, 'cards', *name.split('/'))+'.jpg'; self.pictures[name] = QtGui.QImage(f if os.path.isfile(f) else os.path.join(ASSETS, 'cards', name.split('/')[-1]+'.jpg'))
        im = self.pictures[name]
        if im.isNull(): return
        if self._plain(): im = im.convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
        p = QtGui.QPainterPath(); p.addRoundedRect(box, 18, 18); q.save(); q.setClipPath(p); w, h = im.width(), im.height(); r = box.width()/box.height(); cut = QRectF((w-h*r)/2, 0, h*r, h) if w/h > r else QRectF(0, (h-w/r)/2, w, w/r); q.drawImage(box, im, cut); q.restore(); q.setPen(QPen(QColor(c['line'] if self._plain() or on is False else c['gold']), 4 if on is None else 7 if on else 2)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawPath(p)
    def _of(self, name, where=None):
        """The picture of this thing, as it is in this town."""
        where = where or self.place; return name if where == 'east' else where+'/'+name
    def _said(self, k):
        """The words about a good deed. A town may have its own: apples in one, oranges in another."""
        w = self.words; return {**w['deeds'][k], **w.get('in_town', {}).get(self.view.town.place, {}).get(k, {})}
    def _row(self, q, c, y, n, many, r=17):
        gap = min(56, 520/many)
        for i in range(many): self.star(q, QPointF(W/2+((i if not self.rtl else many-1-i)-(many-1)/2)*gap, y), r, QColor(c['gold']) if i < n else QColor(c['box']), QColor(c['line'] if self._plain() else '#b9791c'))
    def _menu(self, q, c):
        w = self.words; g = self.view.game; self._bar(q, c, w['title']); self._picture(q, c, self._of('town'), QRectF(30, 122, W-60, 232)); y = 368; y += self._text(q, QRectF(36, y, W-72, 100), w['start_text'], 26, c['ink'], TOP, bold=False)+14
        rows = ([('on', w['go_on'], w['modes'][g.mode]['name']+'  ·  '+w['towns'][g.place])] if self.can_go_on else [])+[(m, w['modes'][m]['name'], w['modes'][m]['text']) for m in MODES]; h = min(150, (H-20-y)/len(rows)-12)
        for m, t, d in rows: self._big(q, c, QRectF(36, y, W-72, h), t, d, COLOUR[m], self.onTapped.emit if m == 'on' else lambda m=m: self._pick(m)); y += h+12
    def _big(self, q, c, box, t, d, col, do):
        y, h = box.y(), box.height(); q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'] if self._plain() else col)); q.drawRoundedRect(box, 22, 22); self._text(q, QRectF(box.x()+16, y+h*.07, box.width()-32, h*.46), t, 36, c['buttonink'], MID); self._text(q, QRectF(box.x()+18, y+h*.52, box.width()-36, h*.42), d, 23, c['buttonink'], MID, bold=False, least=12); self.buttons.append((box, do))
    def _pick(self, m): self.mode = m; self.page = 'choose'; self.update()
    def _town(self, z):
        if z != self.place: self.place = z; self.update(); self.placeTapped.emit(z)
    def _choose(self, q, c):
        w = self.words; m = self.mode; self._bar(q, c, w['modes'][m]['name']); self._picture(q, c, self._of(m), QRectF(30, 122, W-60, 232)); y = 366; y += self._text(q, QRectF(36, y, W-72, 70), w['modes'][m]['text'], 27, c['ink'], TOP, bold=False)+12; self._text(q, QRectF(36, y, W-72, 36), w['which_town'], 25, c['accent'], TOP); y += 40; l = places(); n = min(258, (W-72-12*(len(l)-1))/len(l)); x0 = (W-n*len(l)-12*(len(l)-1))/2; high = 176
        for i, z in enumerate(l):                                                # a picture of each town, with its name under it
            box = QRectF(self._x(x0+i*(n+12), n), y, n, high); on = z == self.place; self._picture(q, c, self._of('street', z), QRectF(box.x(), y, n, high-46), on); self._text(q, QRectF(box.x()+4, y+high-43, n-8, 40), w['towns'][z], 26 if on else 24, c['ink'] if on else c['accent'], MID, bold=on, least=13); self.buttons.append((box, lambda z=z: self._town(z)))
        y += high+8; self._text(q, QRectF(36, y, W-72, 36), w['best'], 25, c['accent'], TOP); self._board(q, c, y+38, m, self.place)
        self._button(q, QRectF(self._x(36, 170), 916, 170, 84), w['back'], 30, lambda: self.show_menu(self.can_go_on)); self._button(q, QRectF(self._x(220, W-256), 916, W-256, 84), w['start'], 38, lambda: self.startTapped.emit(self.mode, self.place), '#a4563e')
    def _board(self, q, c, y, mode, place, mark=None):
        w = self.words; g = self.view.game; l = g.best.get(f'{mode}-{place}') or []
        if not l: self._text(q, QRectF(48, y+4, W-96, 80), w['no_best'], 26, c['ink'], TOP, bold=False); return
        for i, (deeds, wrong, who) in enumerate(l):
            box = QRectF(36, y+i*54, W-72, 48); q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3) if i == mark else NP); q.setBrush(QColor(c['box'])); q.drawRoundedRect(box, 12, 12); self.star(q, QPointF(self._x(66, 0), box.center().y()), 15, QColor(c['gold']), QColor(c['line'] if self._plain() else '#b9791c')); self._text(q, QRectF(self._x(92, 86), box.y(), 86, 48), who or '–', 27, c['ink'], MID); self._text(q, QRectF(self._x(186, W-236), box.y()+2, W-236, 44), w['place'].format(deeds=deeds, wrong=wrong), 23, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False, least=11)
    def hint(self):
        g = self.view.game; h = self.words['hints']; t = g.town; left = g.left
        if not g.out: return h['home']
        if t.way.get(g.last) == 'plaza': return h['plaza']
        if g.lost and left > g.lost+2: return h['lost']
        if left <= 5: return h['near']
        near = [k for k, (x, z, _) in t.deeds.items() if k not in g.done and t.tile(x, z) in g.walked]
        return self._said(near[0])['see'] if near and math.dist(t.deeds[near[0]][:2], (g.x, g.z)) < 9 else h[g.mode if g.mode != 'azaan' or self.view.misty else 'walk']
    def _game(self, q, c):
        g = self.view.game; w = self.words; self._bar(q, c, w['modes'][g.mode]['name'] if g.mode else w['title'])
        if not g.town: return
        if g.ready: self._row(q, c, 136, len(g.done), g.many)
        else:
            for i, k in enumerate(READY): n = (W-60)/3; box = QRectF(self._x(30+i*n, n), 112, n, 48); self._text(q, box, ('\u2713 ' if k in g.taken else '')+w['items'][k]['name'], 23, c['ink'] if k in g.taken else c['accent'], MID)
        y = 168+self.map_high+12; q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(30, y, W-60, 146), 18, 18); self._text(q, QRectF(48, y+8, W-96, 130), self.hint(), 30, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False)
        self._button(q, QRectF(30, 838, W-60, 78), w['show_me'] if g.ready else w['show_home'], 31, self.helpTapped.emit, '#986c28'); self._button(q, QRectF(30, 928, W-60, 72), w['new'], 28, self.menuTapped.emit); self.buttons.append((QRectF(30, 168, 540, self.map_high), self._on_map))
    def _on_map(self):
        g = self.view.game; t = self.map.tile_at(self.at.x()-30, self.at.y()-168)
        if t in g.walked: self.mapTapped.emit(*g.town.at(t))
    def _card(self, q, c):
        w = self.words; k = self.what; it = w['items'].get(k) or self._said(k); self._bar(q, c, it['name']); self._picture(q, c, self._of(k, self.view.town.place), QRectF(30, 122, W-60, 340)); y = 486
        if 'did' in it: y += self._text(q, QRectF(36, y, W-72, 90), it['did'], 36, c['ink'], TOP)+18
        y += self._text(q, QRectF(40, y, W-80, 880-y), it['fact'], 32, c['ink'], bold=False); self._button(q, QRectF(36, 916, W-72, 84), w['map'], 34, self.show_game)
    def _turn(self, i, d): self.letters[i] = (self.letters[i]+d) % 26; self.update()
    def _sign(self): name = ''.join(chr(65+i) for i in self.letters); self.letters = None; self.signed.emit(name); self.update()
    def _end(self, q, c):
        w = self.words; g = self.view.game; self._bar(q, c, w['modes'][g.mode]['name']); y = 120; y += self._text(q, QRectF(36, y, W-72, 92), w['end'][g.mode], 38, c['ink'], TOP, least=24)+26; self._row(q, c, y+12, len(g.done), g.many, 20); y += 46; n = (W-72)/3
        for i, (k, v) in enumerate((('deeds_done', '%d / %d' % (len(g.done), g.many)), ('wrong', str(g.wrong)), ('steps', str(g.steps)))): box = QRectF(self._x(36+i*n, n), y, n, 96); self._text(q, QRectF(box.x(), y, n, 52), v, 42, c['ink'], MID, rtl=False); self._text(q, QRectF(box.x()+4, y+52, n-8, 44), w[k], 22, c['accent'], TOP, least=11)
        y += 104
        if self.letters is not None:
            self._text(q, QRectF(36, y, W-72, 64), w['sign'], 27, c['ink'], TOP); y += 74
            for i in range(3):
                x = W/2+(i-1)*150; up, box, dn = QRectF(x-60, y, 120, 76), QRectF(x-60, y+84, 120, 112), QRectF(x-60, y+204, 120, 76); q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(box, 16, 16); self._text(q, box, chr(65+self.letters[i]), 74, c['ink'], MID)
                for b, d in ((up, -1), (dn, 1)): q.setPen(QPen(QColor(c['line']), 3) if self._plain() else NP); q.setBrush(QColor(c['button'])); q.drawRoundedRect(b, 16, 16); m = b.center(); q.setPen(NP); q.setBrush(QColor(c['buttonink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(m.x()-22, m.y()-d*11), QPointF(m.x()+22, m.y()-d*11), QPointF(m.x(), m.y()+d*15)])); self.buttons.append((b, lambda i=i, d=d: self._turn(i, d)))
            self._button(q, QRectF(36, 916, W-72, 84), w['done'], 36, self._sign, '#a4563e'); return
        y += self._text(q, QRectF(36, y, W-72, 40), w['best'], 25, c['accent'], TOP)+6; self._board(q, c, y, g.mode, g.place, g.rank if g.arrived else None); y += 54*max(1, len(g.best.get(f'{g.mode}-{g.place}') or []))+12; foot = 818 if self.can_enter else 904; self._text(q, QRectF(40, y, W-80, foot-y-8), w['end_text']+' '+w['calm'], 29, c['ink'], bold=False)
        if self.can_enter: self._button(q, QRectF(36, 822, W-72, 84), w['go_in'], 34, self.enterTapped.emit, '#a4563e')
        self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        self.at = QPointF(x, y)
        for box, do in self.buttons:
            if box.adjusted(-5, -5, 5, 5).contains(QPointF(x, y)): do(); return
        if LOOK.under(x, y, self.rtl): self.lookTapped.emit(); return
        if y < 104 and abs(x-(64 if self.rtl else W-64)) < 46: self.sound = not self.sound; self.update(); self.soundTapped.emit()
