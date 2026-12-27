"""The 7" screen: choose a game, then a map of the prayer so far, the step just laid and what is said in it, and a hint.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import json, math, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .game import COUNTS, MODES
from .view import FONT, ARABIC_FONT, FIGURES
QRectF, QPointF, QColor, QPen, QFont, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen, QtGui.QFont, QtGui.QPainter

with open(os.path.join(ASSETS, 'strings', 'arabic.json'), encoding='utf-8') as _f: ARABIC = json.load(_f)
W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', button='#266864', buttonink='#fdf8ec', gold='#d99a2b', paper='#fffdf6'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', button='#ffffff', buttonink='#000000', gold='#000000', paper='#ffffff'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', button='#000000', buttonink='#ffffff', gold='#ffffff', paper='#2a2a2a')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', paper='#15110c')
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter; TOP = AL.AlignHCenter | AL.AlignTop

class SidePanel(QtWidgets.QWidget):
    modeTapped = Signal(str, int)  # 'build', 'find' or 'memory', and how many rakaat; or 'on' (carry on)
    whoTapped = Signal(str)        # 'boy' or 'girl'
    menuTapped = Signal()          # New game
    hintTapped = Signal()
    nextTapped = Signal()          # on to the next bridge
    soundTapped = Signal()

    def __init__(self, words, view, theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.view, self.theme, self.rtl, self.lang, self.font_name = words, view, theme, rtl, lang, font or FONT
        self.page = 'menu'; self.what = None; self.can_go_on = False; self.sound = True; self.down = None; self.buttons = []; self.n = 2; self.pics = {}
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_menu(self, can_go_on): self.page = 'menu'; self.can_go_on = can_go_on; self.update()
    def show_game(self): self.page = 'game'; self.update()
    def show_found(self, kind, step, other): self.page = 'found'; self.what = (kind, step, other); self.update()
    def show_end(self): self.page = 'end'; self.update()
    def set_sound(self, on): self.sound = on; self.update()
    def set_look(self, words=None, theme=None, rtl=None, lang=None, font=None):
        self.words = words or self.words; self.theme = theme or self.theme; self.lang = lang or self.lang; self.font_name = font or self.font_name
        if rtl is not None: self.rtl = rtl
        self.update()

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
    def _pic(self, q, box, a, who=None):
        """A figure, as large as fits in the box."""
        k = self._scale()[0]; who = who or self.view.who; key = (who, a, int(box.width()*k), int(box.height()*k))
        if key not in self.pics:
            if len(self.pics) > 120: self.pics = {}
            im = QtGui.QImage(os.path.join(FIGURES, who, a+'.png')); f = min(box.width()*k/im.width(), box.height()*k/im.height()); self.pics[key] = im.scaled(max(1, round(im.width()*f)), max(1, round(im.height()*f)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        im = self.pics[key]; w, h = im.width()/k, im.height()/k; q.drawImage(QRectF(box.center().x()-w/2, box.center().y()-h/2, w, h), im)
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg'])); k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); self.buttons = []
        dict(menu=self._menu, game=self._game, found=self._found, end=self._end)[self.page](q, c); q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(120 if self.rtl else 36, 14, W-156, 76), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c)
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 52); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _map(self, q, c, y, laid, on=None, blanks=True, row=78):
        """The prayer as rows of small pictures, one row for each rakat. Returns where it ends."""
        g = self.view.game; good = g.good; cell = 63; gap = 3
        for r in range(1, g.n+1):
            ids = [i for i, s in enumerate(good) if s[1] == r]; x = 38
            if not blanks and ids[0] >= laid: self._text(q, QRectF(self._x(2, 34), y, 34, row-6), str(r), 26, c['accent'], MID); y += row; continue
            self._text(q, QRectF(self._x(2, 34), y, 34, row-6), str(r), 26, c['accent'], MID)
            for i in ids:
                down = i < laid; box = QRectF(self._x(x, cell), y, cell, row-6); x += cell+gap
                if not down and not blanks: continue
                q.setPen(QPen(QColor(c['gold'] if i == on else c['line'] if down else c['accent']), 4 if i == on else 1.6, Qt.PenStyle.SolidLine if down else Qt.PenStyle.DotLine)); q.setBrush(QColor(('#ffe9b0' if not self._plain() else c['box']) if i == on else c['paper'] if down else c['bg'])); q.drawRoundedRect(box, 9, 9)
                if down: self._pic(q, box.adjusted(3, 4, -3, -4), good[i][0])
            y += row
        return y
    def said(self, i):
        """What is said in step i of the prayer."""
        g = self.view.game; a, r = g.good[i]; w = self.words['steps'][a]
        return w['said1'] if (a == 'qiyam' and r == 1) or (a == 'tashahhud' and r == 2 and g.n > 2) else w['said3'] if a == 'qiyam' and r > 2 else w['said']
    def hints(self):
        g = self.view.game; a = g.target; w = self.words['steps']; i = g.laid
        if not a: return []
        k = '1' if (a == 'qiyam' and i == 1) or (a == 'tashahhud' and i < len(g.good)-2) else '2' if a == 'sujood' and g.good[i-1][0] == 'jalsa' else ''
        return [w[a]['hint'+k], w[a]['more'+k]]
    def _step(self, q, c, y, high, i, title):
        """One step: its picture, its name and what is said."""
        f = min(1.4, max(1., high/255)); w = self.words; a = self.view.game.good[i][0]; it = w['steps'][a]; plain = self._plain(); q.setPen(QPen(QColor(c['line'] if plain else c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(QRectF(24, y, W-48, high), 20, 20)
        self._pic(q, QRectF(self._x(34, 150), y+12, 150, high-24), a); x, wide = self._x(196, 368), 368; t = y+12
        if title: t += self._text(q, QRectF(x, t, wide, 28*f), title, 21*f, c['accent'])
        t += self._text(q, QRectF(x, t, wide, 68*f), it['name'], 29*f, c['ink'], least=18)
        ar = ARABIC['said'].get(a) or ARABIC['names'][a]; t += self._text(q, QRectF(x, t+2, wide, 78*f), ar, 32*f, c['accent'], AL.AlignLeft if not self.rtl else None, family=ARABIC_FONT, rtl=True, least=18)+6
        if it['latin'].strip(): t += self._text(q, QRectF(x, t, wide, 54*f), it['latin'], 23*f, c['ink'], bold=False, rtl=False, align=AL.AlignRight if self.rtl else None)+4
        self._text(q, QRectF(x, t, wide, y+high-t-8), self.said(i), 24*f, c['ink'], bold=False, least=13)
    def _game(self, q, c):
        v = self.view; g = v.game; w = self.words; self._bar(q, c, w['modes'][g.mode]['name']+'  ·  '+w['count'].format(n=g.n) if g.mode else w['title'])
        if g.mode == 'find' and v.review is None: return self._finding(q, c)
        showing = v.review is not None or v.finished; i = min(max(v.shown, 0), len(g.good)-1) if showing else g.laid-1
        y = self._map(q, c, 116, len(g.good) if showing else g.laid, on=i if showing else None, blanks=g.mode == 'build' or showing)+6; hints = self.hints() if g.mode == 'build' and not showing else []; foot = 912; room = foot-y
        need = 196 if hints else 0; high = min(262 if hints else 380, room-need-(12 if need else 0))
        if i >= 0: self._step(q, c, y, high, i, '' if showing else w['last'])
        else: self._pic(q, QRectF(self._x(34, 150), y+6, 150, high-12), 'ready'); self._text(q, QRectF(self._x(200, 364), y, 364, high), w['start_text'], 28, c['ink'], AL.AlignLeft | AL.AlignVCenter, bold=False)
        if hints:
            y += high+12; high = foot-y; more = g.clue < 1; q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(24, y, W-48, high), 20, 20)
            t = y+10+self._text(q, QRectF(44, y+10, W-88, 40), w['ask']['build'], 27, c['accent'])+6; room = y+high-t-(66 if more else 10); self._text(q, QRectF(44, t, W-88, room), '\n'.join(hints[:g.clue+1]), 32, c['ink'], bold=False)
            if more: self._button(q, QRectF(44, y+high-62, W-88, 50), w['more'], 25, self.hintTapped.emit, '#986c28')
        self._button(q, QRectF(36, 930, W-72, 70), w['new'], 28, self.menuTapped.emit)
    def _finding(self, q, c):
        g = self.view.game; w = self.words; n = g.total; self._text(q, QRectF(36, 124, W-72, 44), w['map_find'].format(n=min(g.at+1, n), total=n), 30, c['accent'], TOP)
        for i in range(n): q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['gold'] if i < g.at else c['bg'])); q.drawEllipse(QPointF(W/2+(i-(n-1)/2)*56*(-1 if self.rtl else 1), 198), 15, 15)
        y = 236; y += self._text(q, QRectF(36, y, W-72, 60), w['ask']['find'], 42, c['ink'], TOP)+10; self._pic(q, QRectF(60, y, 480, 210), 'rakat'); y += 226
        if g.fault:
            bad, ok = g.fault[1], g.fault[2]; lines = [w['find_hints'][0], w['find_hints'][1].format(n=bad[min(ok)][1]), w['kind'][g.fault[0]]][:g.clue+1]; more = g.clue < 2; high = 888-y; q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(24, y, W-48, high), 20, 20)
            self._text(q, QRectF(48, y+18, W-96, high-36-(74 if more else 0)), '\n\n'.join(lines), 32, c['ink'], bold=False)
            if more: self._button(q, QRectF(48, y+high-80, W-96, 62), w['more'], 28, self.hintTapped.emit, '#986c28')
        self._button(q, QRectF(36, 930, W-72, 70), w['new'], 28, self.menuTapped.emit)
    def _found(self, q, c):
        w = self.words; g = self.view.game; kind, a, b = self.what; self._bar(q, c, w['found']); q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(QRectF(24, 126, W-48, 250), 20, 20)
        if kind == 'swap': self._pic(q, QRectF(self._x(44, 246), 140, 246, 222), a); self._pic(q, QRectF(self._x(310, 246), 140, 246, 222), b)
        else: self._pic(q, QRectF(60, 140, W-120, 222), a)
        y = 392; y += self._text(q, QRectF(36, y, W-72, 130), w[kind].format(step=w['steps'][a]['name'], other=w['steps'][b]['name']), 31, c['ink'], TOP)+14; row = min(78, (890-y)/g.n); self._map(q, c, y, len(g.good), on=self.view.mend and self.view.mend[1], row=row); self._button(q, QRectF(36, 916, W-72, 84), w['next'], 34, self._next)
    def _next(self): self.nextTapped.emit()
    def _menu(self, q, c):
        w = self.words; v = self.view; g = v.game; plain = self._plain(); self._bar(q, c, w['title']); y = 116; y += self._text(q, QRectF(36, y, W-72, 100), w['start_text'], 24, c['ink'], TOP, bold=False)+10
        def pick(box, on): q.setPen(QPen(QColor(c['line'] if plain or not on else c['gold']), 5 if on else 2)); q.setBrush(QColor(c['box'] if on else c['paper'])); q.drawRoundedRect(box, 16, 16)
        y += self._text(q, QRectF(36, y, W-72, 36), w['rakaat'], 25, c['accent'], TOP)+4
        for i, n in enumerate(COUNTS): box = QRectF(self._x(36+i*180, 168), y, 168, 74); pick(box, n == self.n); self._text(q, box, str(n), 44, c['ink'], MID); self.buttons.append((box, lambda n=n: self._choose(n)))
        y += 84; y += self._text(q, QRectF(36, y, W-72, 36), w['who'], 25, c['accent'], TOP)+4
        for i, k in enumerate(('boy', 'girl')): box = QRectF(self._x(36+i*270, 258), y, 258, 96); pick(box, k == v.who); self._pic(q, QRectF(self._x(36+i*270+12, 96), y+5, 96, 86), 'qiyam', k); self._text(q, QRectF(self._x(36+i*270+110, 136), y, 136, 96), w[k], 30, c['ink'], AL.AlignLeft | AL.AlignVCenter); self.buttons.append((box, lambda k=k: self.whoTapped.emit(k)))
        y += 110; rows = ([('on', w['go_on'], w['modes'][g.mode]['name']+'  ·  '+w['count'].format(n=g.n)+'  ·  '+w['progress'].format(n=g.at, total=g.total))] if self.can_go_on else [])+[(m, w['modes'][m]['name'], w['modes'][m]['text']) for m in MODES]; h = min(124, (H-20-y)/len(rows)-10)
        for m, t, d in rows:
            box = QRectF(36, y, W-72, h); q.setPen(QPen(QColor(c['line']), 3) if plain else NP); q.setBrush(QColor(c['button'] if plain else {'on': '#a4563e', 'build': '#266864', 'find': '#4a6fa0', 'memory': '#4a4380'}[m])); q.drawRoundedRect(box, 22, 22)
            self._text(q, QRectF(52, y+h*.07, W-104, h*.46), t, 34, c['buttonink'], MID); self._text(q, QRectF(54, y+h*.52, W-108, h*.42), d, 22, c['buttonink'], MID, bold=False, least=12); self.buttons.append((box, lambda m=m: self.modeTapped.emit(m, self.n))); y += h+10
    def _choose(self, n): self.n = n; self.update()
    def _end(self, q, c):
        w = self.words; g = self.view.game; self._bar(q, c, w['title']); row = 78 if g.n < 4 else 72; y = self._map(q, c, 122, len(g.good), row=row)+14; y += self._text(q, QRectF(36, y, W-72, 100), w['end'][g.mode], 42, c['ink'], TOP, least=26)+8; y += self._text(q, QRectF(40, y, W-80, 76), w['end_text'].format(n=g.n), 27, c['ink'], TOP, bold=False)+20; n = g.total if g.total <= 8 else 5; full = g.stars if g.total <= 8 else 5*g.stars//g.total; gap = min(66, 500/n)
        for i in range(n):
            x = W/2+(i-(n-1)/2)*gap; r = gap*.42; q.setPen(QPen(QColor(c['line'] if self._plain() else '#b9791c'), 2.5)); q.setBrush(QColor(c['gold']) if i < full else QColor(c['box'])); q.drawPolygon(QtGui.QPolygonF([QPointF(x+(r if j % 2 == 0 else r*.45)*math.sin(j*math.pi/5), y+30-(r if j % 2 == 0 else r*.45)*math.cos(j*math.pi/5)) for j in range(10)]))
        y += 70; y += self._text(q, QRectF(36, y, W-72, 44), w['stars'].format(n=g.stars, total=g.total), 30, c['accent'], TOP)+4; self._text(q, QRectF(48, y, W-96, 906-y), w['star_help'], 23, c['ink'], TOP, bold=False); self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        for box, do in self.buttons:
            if box.adjusted(-5, -5, 5, 5).contains(QPointF(x, y)): do(); return
        if y < 104 and abs(x-(64 if self.rtl else W-64)) < 56: self.sound = not self.sound; self.update(); self.soundTapped.emit()
