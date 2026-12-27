"""The 7" screen: choose a puzzle and its size, then the finished picture as a guide, how far it has got, hints and a fact for every quarter.
A plain QWidget, painted by hand. Laid out for 600 x 1024 and scaled to whatever size it is given.
"""
import math, os
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .game import MODES, SCENES, SIZES
from .view import FONT
from . import pattern
QRectF, QPointF, QColor, QPen, QFont, QPainter = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen, QtGui.QFont, QtGui.QPainter

W, H = 600, 1024
THEMES = {'colour': dict(bg='#fdf8ec', ink='#20463f', bar='#266864', barink='#fdf8ec', accent='#986c28', line='#20463f', box='#f3e6c6', button='#266864', buttonink='#fdf8ec', gold='#d99a2b', paper='#fffdf6'),
          'light': dict(bg='#ffffff', ink='#000000', bar='#ffffff', barink='#000000', accent='#000000', line='#000000', box='#f0f0f0', button='#ffffff', buttonink='#000000', gold='#000000', paper='#ffffff'),
          'dark': dict(bg='#000000', ink='#ffffff', bar='#000000', barink='#ffffff', accent='#ffffff', line='#ffffff', box='#1e1e1e', button='#000000', buttonink='#ffffff', gold='#ffffff', paper='#2a2a2a')}
THEMES['night'] = dict(THEMES['colour'], bg='#000000', ink='#f1e2c6', bar='#1d4541', barink='#fdf8ec', accent='#d9b46a', line='#8a6a3a', box='#1b1611', paper='#15110c')
NP = Qt.PenStyle.NoPen; AL = Qt.AlignmentFlag; MID = AL.AlignCenter; TOP = AL.AlignHCenter | AL.AlignTop

class SidePanel(QtWidgets.QWidget):
    startTapped = Signal(str, str, int, bool)      # which game, which picture, how many pieces, turned pieces or not
    onTapped = Signal()            # carry on with the saved puzzle
    menuTapped = Signal()          # New puzzle
    helpTapped = Signal()          # show me where it goes
    soundTapped = Signal()

    def __init__(self, words, view, titles=(), theme='colour', rtl=False, lang='en', font=None, parent=None):
        super().__init__(parent); self.words, self.view, self.titles, self.theme, self.rtl, self.lang, self.font_name = words, view, list(titles), theme, rtl, lang, font or FONT
        self.page = 'menu'; self.can_go_on = False; self.sound = True; self.down = None; self.buttons = []; self.mode = 'living'; self.picture = SCENES[0]; self.size = 24; self.turned = False; self.painted = False; self.sheet = 0; self.fact = None; self.guide = None; self.pics = {}
        self.setMinimumSize(200, 340); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # ---- what the glue code calls ----
    def show_menu(self, can_go_on): self.page = 'menu'; self.can_go_on = can_go_on; self.update()
    def show_game(self): self.page = 'game'; self.fact = None; self.guide = None; q = self.view.game.quarters; self.fact = len(q)-1 if q else None; self.update()
    def show_quarter(self, q): self.fact = min(3, len(self.view.game.quarters)-1); self.update()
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
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform); c = THEMES[self.theme]; q.fillRect(self.rect(), QColor(c['bg'])); k, x, y = self._scale(); q.translate(x, y); q.scale(k, k); self.buttons = []
        dict(menu=self._menu, game=self._game, choose=self._choose, end=self._end)[self.page](q, c); q.end()
    def _bar(self, q, c, t, high=104):
        q.fillRect(QRectF(0, 0, W, high), QColor(c['bar'])); self._text(q, QRectF(120 if self.rtl else 36, 14, W-156, 76), t, 42, c['barink'], AL.AlignLeft | AL.AlignVCenter); self._speaker(q, c)
        if self._plain(): q.setPen(QPen(QColor(c['line']), 3)); q.drawLine(0, high, W, high)
    def _speaker(self, q, c):
        q.save(); q.translate(64 if self.rtl else W-64, 52); q.setPen(NP); q.setBrush(QColor(c['barink'])); q.drawPolygon(QtGui.QPolygonF([QPointF(*p) for p in ((-22, -9), (-11, -9), (3, -21), (3, 21), (-11, 9), (-22, 9))])); q.setPen(QPen(QColor(c['barink']), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); q.setBrush(Qt.BrushStyle.NoBrush)
        if self.sound:
            for r in (11, 21): q.drawArc(QRectF(4-r, -r, 2*r, 2*r), -48*16, 96*16)
        else: q.drawLine(12, -9, 28, 9); q.drawLine(28, -9, 12, 9)
        q.restore()
    def _x(self, x, w): return W-x-w if self.rtl else x                   # everything beside something else swaps sides for Arabic and Urdu
    def _image(self, name, w, h):
        """A picture for this screen, cut to shape and kept: a scene, or 'painting:3'."""
        key = (name, w, h)
        if key not in self.pics:
            if len(self.pics) > 24: self.pics = {}
            im = QtGui.QImage(self.view.paintings[int(name[9:])] if name.startswith('painting:') else os.path.join(ASSETS, 'pictures', name+'.jpg'))
            if im.isNull(): im = QtGui.QImage(16, 10, QtGui.QImage.Format.Format_RGB32); im.fill(QColor('#266864'))
            a = min(im.width(), int(im.height()*w/h)); b = min(im.height(), int(im.width()*h/w)); self.pics[key] = im.copy((im.width()-a)//2, (im.height()-b)//2, a, b).scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self.pics[key]
    def _framed(self, q, c, box, im, on=False):
        path = QtGui.QPainterPath(); path.addRoundedRect(box, 14, 14); q.save(); q.setClipPath(path); q.drawImage(box, im); q.restore(); q.setBrush(Qt.BrushStyle.NoBrush); q.setPen(QPen(QColor(c['gold'] if on else c['line']), 7 if on else 2.5)); q.drawPath(path)
    def about(self):
        """The words for the picture on the table."""
        g = self.view.game; w = self.words['scenes']; return w['pattern'] if g.mode == 'pattern' else w['painting'] if g.picture.startswith('painting:') else w.get(g.picture, w['pattern'])
    def name(self, picture):
        if picture.startswith('painting:'): n = int(picture[9:]); return self.titles[n] if n < len(self.titles) and self.titles[n] else self.words['scenes']['painting']['name']
        return self.words['scenes'][picture]['name']
    def _menu(self, q, c):
        w = self.words; g = self.view.game; plain = self._plain(); self._bar(q, c, w['title']); k = self._scale()[0]; self._framed(q, c, QRectF(30, 124, W-60, 216), self._image('bridge', int(540*k), int(216*k))); y = 356; y += self._text(q, QRectF(36, y, W-72, 90), w['start_text'], 27, c['ink'], TOP, bold=False)+16
        rows = ([('on', w['go_on'], self._title(g)+'  ·  '+w['progress'].format(n=g.fixed, total=g.size))] if self.can_go_on else [])+[(m, w['modes'][m]['name'], w['modes'][m]['text']) for m in MODES]; h = min(138, (H-20-y)/len(rows)-12)
        for m, t, d in rows:
            box = QRectF(36, y, W-72, h); q.setPen(QPen(QColor(c['line']), 3) if plain else NP); q.setBrush(QColor(c['button'] if plain else {'on': '#a4563e', 'living': '#266864', 'pattern': '#4a6fa0', 'day': '#4a4380'}[m])); q.drawRoundedRect(box, 22, 22)
            self._text(q, QRectF(52, y+h*.07, W-104, h*.46), t, 35, c['buttonink'], MID); self._text(q, QRectF(54, y+h*.52, W-108, h*.42), d, 22, c['buttonink'], MID, bold=False, least=12); self.buttons.append((box, self.onTapped.emit if m == 'on' else lambda m=m: self._pick(m))); y += h+12
    def _title(self, g): return self.words['scenes']['pattern']['name'] if g.mode == 'pattern' else self.name(g.picture) if g.picture else ''
    def _pick(self, m):
        self.mode = m; self.page = 'choose'
        if m == 'day': self.painted = False
        if self.picture.startswith('painting:') and (m != 'living' or not self.painted): self.picture = SCENES[0]
        self.update()
    def _set(self, **k): [setattr(self, a, b) for a, b in k.items()]; self.update()
    def _choose(self, q, c):
        w = self.words; plain = self._plain(); self._bar(q, c, w['modes'][self.mode]['name']); k = self._scale()[0]; y = 120
        def pick(box, t, on, px, do): q.setPen(QPen(QColor(c['line'] if plain or not on else c['gold']), 5 if on else 2)); q.setBrush(QColor(c['box'] if on else c['paper'])); q.drawRoundedRect(box, 14, 14); self._text(q, box.adjusted(6, 2, -6, -2), t, px, c['ink'], MID, least=11); self.buttons.append((box, do))
        many = len(self.view.paintings)
        if self.mode == 'pattern': self._framed(q, c, QRectF(30, y+4, W-60, 337), self._star(int(540*k), int(337*k))); y += 356; y += self._text(q, QRectF(36, y, W-72, 90), w['modes']['pattern']['text'], 27, c['ink'], TOP, bold=False)+16
        else:
            if many and self.mode == 'living':
                for i, (t, on) in enumerate(((w['moving'], False), (w['painted'], True))): pick(QRectF(self._x(30+i*275, 265), y, 265, 48), t, self.painted == on, 25, lambda on=on: self._set(painted=on, sheet=0, picture='painting:0' if on else SCENES[0]))
                y += 58
            else: y += self._text(q, QRectF(36, y, W-72, 40), w['choose'], 27, c['accent'], TOP)+8
            l = ['painting:%d' % i for i in range(many)] if self.painted else list(SCENES); sheets = (len(l)+5)//6; tw, th = 262, 164
            for i, p in enumerate(l[self.sheet*6:self.sheet*6+6]):
                box = QRectF(self._x(30+(i % 2)*278, tw), y+(i//2)*176, tw, th); self._framed(q, c, box, self._image(p, int(tw*k), int(th*k)), p == self.picture); r = QRectF(box.left()+4, box.bottom()-38, tw-8, 34); q.setPen(NP); q.setBrush(QColor(0, 0, 0, 150)); q.drawRoundedRect(r, 10, 10); self._text(q, r.adjusted(6, 0, -6, 0), self.name(p), 21, '#ffffff', MID, least=11); self.buttons.append((box, lambda p=p: self._set(picture=p)))
            y += 3*176+2
            if sheets > 1: pick(QRectF(W/2-60, y-4, 120, 40), '%d / %d  ›' % (self.sheet+1, sheets), False, 22, lambda: self._set(sheet=(self.sheet+1) % sheets)); y += 42
        y += self._text(q, QRectF(36, y, W-72, 34), w['how_many'], 25, c['accent'], TOP)+4
        for i, n in enumerate(SIZES): pick(QRectF(self._x(30+i*137, 129), y, 129, 58), str(n), n == self.size, 34, lambda n=n: self._set(size=n))
        y += 70; pick(QRectF(30, y, W-60, 52), w['turned']+':  '+w['on' if self.turned else 'off'], self.turned, 25, lambda: self._set(turned=not self.turned)); self._button(q, QRectF(self._x(30, 150), 936, 150, 70), w['back'], 27, lambda: self._set(page='menu')); self._button(q, QRectF(self._x(194, 376), 936, 376, 70), w['start'], 34, lambda: self.startTapped.emit(self.mode, '' if self.mode == 'pattern' else self.picture, self.size, self.turned), '#a4563e')
    def _star(self, w, h):
        if ('star', w, h) not in self.pics: self.pics['star', w, h] = pattern.draw(5, 1000, 625).scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self.pics['star', w, h]
    def _finished(self, w, h):
        """The picture being put together, as a guide."""
        g = self.view.game
        if g.mode != 'pattern': return self._image(g.picture, w, h)
        if self.guide is None or self.guide[0] != (g.seed, w, h): self.guide = ((g.seed, w, h), pattern.draw(g.seed).scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
        return self.guide[1]
    def _quarters(self, q, c, box):
        """A thin gold line round every quarter that is finished."""
        for k in self.view.game.quarters: q.setPen(QPen(QColor(c['gold']), 5)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(QRectF(box.left()+(k % 2)*box.width()/2+4, box.top()+(k//2)*box.height()/2+4, box.width()/2-8, box.height()/2-8), 9, 9)
    def _game(self, q, c):
        g = self.view.game; w = self.words; self._bar(q, c, self._title(g) or w['title']); k = self._scale()[0]; box = QRectF(30, 122, W-60, 337.5); self._framed(q, c, box, self._finished(int(540*k), int(337*k))); self._quarters(q, c, box); y = 474; full = g.fixed/max(1, g.size)
        q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(QRectF(30, y, W-60, 26), 13, 13); q.setPen(NP); q.setBrush(QColor(c['gold']))
        if full > 0: q.drawRoundedRect(QRectF(self._x(33, max(20, (W-66)*full)), y+3, max(20, (W-66)*full), 20), 10, 10)
        self._text(q, QRectF(36, y+32, W-72, 38), w['progress'].format(n=g.fixed, total=g.size), 27, c['accent'], TOP); y = 552; high = 836-y; told = self.fact is not None; q.setPen(QPen(QColor(c['line'] if self._plain() else c['gold']), 3)); q.setBrush(QColor(c['box'])); q.drawRoundedRect(QRectF(24, y, W-48, high), 20, 20); t = y+12
        if not told: t += self._text(q, QRectF(44, t, W-88, 36), w['tip'], 25, c['accent'])+4
        text = self.about()['facts'][self.fact] if told else w['tips'][0 if not g.fixed else 1+(g.fixed//5) % 3]; self._text(q, QRectF(44, t, W-88, y+high-t-12), text, 36 if told else 32, c['ink'], AL.AlignLeft | AL.AlignVCenter if told else None, bold=False)
        self._button(q, QRectF(30, 850, W-60, 70), w['where'], 29, self.helpTapped.emit, '#986c28'); self._button(q, QRectF(30, 934, W-60, 70), w['new'], 28, self.menuTapped.emit)
    def _end(self, q, c):
        g = self.view.game; w = self.words; self._bar(q, c, self._title(g) or w['title']); k = self._scale()[0]; self._framed(q, c, QRectF(30, 122, W-60, 337.5), self._finished(int(540*k), int(337*k)), True); y = 480; still = g.picture.startswith('painting:'); y += self._text(q, QRectF(36, y, W-72, 100), w['end_still' if still else 'end'], 40, c['ink'], TOP, least=26)+6; y += 10 if still else self._text(q, QRectF(36, y, W-72, 70), w['end_text'], 27, c['accent'], TOP)+16; y += self._text(q, QRectF(36, y, W-72, 180), self.about()['facts'][3], 31, c['ink'], TOP, bold=False)+18
        self._text(q, QRectF(36, y, W-72, 904-y), w['alone'] if not g.helps else w['helped_once'] if g.helps == 1 else w['helped'].format(n=g.helps), 27, c['accent'], TOP); self._button(q, QRectF(36, 916, W-72, 84), w['new'], 34, self.menuTapped.emit)

    # ---- touch ----
    def mousePressEvent(self, e): self.down = e.position()
    def mouseReleaseEvent(self, e):
        if self.down is None: return
        self.down = None; k, ox, oy = self._scale(); x, y = (e.position().x()-ox)/k, (e.position().y()-oy)/k
        for box, do in self.buttons:
            if box.adjusted(-5, -5, 5, 5).contains(QPointF(x, y)): do(); return
        if y < 104 and abs(x-(64 if self.rtl else W-64)) < 56: self.sound = not self.sound; self.update(); self.soundTapped.emit()
