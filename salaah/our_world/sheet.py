"""What is written on the cards: the one beside the globe, and the 7". The same things in both, laid out to the room there is."""
import datetime, json, math, os, re, sys
from .qt import ASSETS, Qt, QtCore, QtGui
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
AL = Qt.AlignmentFlag; MID = AL.AlignCenter; LEFT = AL.AlignLeft
RTL = ('ar', 'ur')
C = dict(colour=dict(bg='#fdf8ec', ink='#20463f', soft='#8a5f1e', faint='#6f6249', line='#266864', gold='#d99a2b', paper='#fffdf6', box='#f3e6c6', button='#266864', on='#fdf8ec', go='#1e9e57', goon='#ffffff', pale='#e4f1e4', plate='#266864', on_plate='#fdf8ec', way='#b4453a', casing='#fdf8ec', gold_line='#ffc64a', gold_edge='#5a3d10', gold_ink='#4a320c', bar='#266864', barink='#fdf8ec'),
         light=dict(bg='#ffffff', ink='#000000', soft='#333333', faint='#444444', line='#000000', gold='#000000', paper='#ffffff', box='#eeeeee', button='#ffffff', on='#000000', go='#000000', goon='#ffffff', pale='#eeeeee', plate='#ffffff', on_plate='#000000', way='#b4453a', casing='#ffffff', gold_line='#ffffff', gold_edge='#000000', gold_ink='#000000', bar='#ffffff', barink='#000000'),
         dark=dict(bg='#000000', ink='#ffffff', soft='#dddddd', faint='#c4c4c4', line='#ffffff', gold='#ffffff', paper='#0c0c0c', box='#262626', button='#000000', on='#ffffff', go='#ffffff', goon='#000000', pale='#262626', plate='#000000', on_plate='#ffffff', way='#e8604f', casing='#000000', gold_line='#ffffff', gold_edge='#000000', gold_ink='#000000', bar='#000000', barink='#ffffff'))
C['night'] = dict(C['colour'], bg='#000000', ink='#f1e2c6', soft='#bfae92', faint='#8a7a5c', line='#8a6a3a', paper='#15110c', box='#1b1611', pale='#262019', bar='#1d4541', barink='#fdf8ec')
KEYS = ('qwertyuiop', 'asdfghjkl', 'zxcvbnm')
def clock(m): return f'{m//60:02d}:{m % 60:02d}'

def load_words(lang):
    """strings/<lang>.json laid over English, so a missing line shows in English instead of failing."""
    def read(l):
        with open(os.path.join(ASSETS, 'strings', l+'.json'), encoding='utf-8') as f: return json.load(f)
    en = read('en')
    try: o = en if lang == 'en' else read(lang)
    except (OSError, ValueError): return en
    return {k: {**v, **o.get(k, {})} if isinstance(v, dict) else o.get(k, v) for k, v in en.items()}

def load_places(lang):
    """The places to visit, in this language, or in English where a line has no other. None: the page does without them."""
    from .globe import vector
    try:
        with open(os.path.join(ASSETS, 'places', 'places.json'), encoding='utf-8') as f: l = json.load(f)['places']
        say = lambda d: d.get(lang) or d['en']
        return [dict(key=p['key'], lat=float(p['lat']), lon=float(p['lon']), zoom=float(p.get('zoom', 2.)), tz=p['tz'], v=vector(float(p['lat']), float(p['lon'])), name=say(p['name']), town=say(p['town']), country=say(p['country']), words=say(p['words'])) for p in l]
    except (OSError, ValueError, KeyError, TypeError) as why: print(f'our world: no places to visit, {why!r}', file=sys.stderr); return []
_PICTURES = {}
def picture(key):
    """The painting of a place, or None until there is one."""
    if key not in _PICTURES:
        _PICTURES.clear(); im = QtGui.QPixmap(os.path.join(ASSETS, 'places', key+'.webp')); _PICTURES[key] = None if im.isNull() else im
    return _PICTURES[key]

_WIDE = re.compile('[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]')
class Pen:
    """Words, as big as they fit."""
    def __init__(self, q, face, rtl): self.q, self.face, self.rtl = q, face, rtl
    def font(self, px, bold=True): f = QtGui.QFont(self.face) if self.face else QtGui.QFont(); f.setPixelSize(max(5, int(px))); f.setWeight(QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Medium); return f
    def wide(self, text, px, bold=True): return QtGui.QFontMetricsF(self.font(px, bold)).horizontalAdvance(text)
    def _to(self, align, rtl, wrap):
        """The side is the side you see. Qt means the beginning and the end of the line by left and right, so in a line that runs from the right they change places."""
        if rtl and align & AL.AlignLeft: align = (align & ~AL.AlignLeft) | AL.AlignRight
        elif rtl and align & AL.AlignRight: align = (align & ~AL.AlignRight) | AL.AlignLeft
        o = QtGui.QTextOption(align); o.setWrapMode(QtGui.QTextOption.WrapMode.WordWrap if wrap else QtGui.QTextOption.WrapMode.NoWrap); o.setTextDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight); return o
    def line(self, box, text, px, colour, align=MID, bold=True, rtl=None):
        """One line, made smaller if it is too wide."""
        w = self.wide(text, px, bold); px = px*.975*box.width()/w if w > box.width() else px; self.q.setFont(self.font(px, bold)); self.q.setPen(QColor(colour)); self.q.drawText(box, text, self._to(align | AL.AlignVCenter, self.rtl if rtl is None else rtl, False))
    def fit(self, w, h, text, px, bold=True, least=14):
        """The size at which it goes in, and how high it then is."""
        px = int(px); W = Qt.TextFlag.TextWordWrap.value; longest = max(_WIDE.sub(' ', text).split() or [''], key=len)      # Chinese breaks between any two characters
        while True:
            m = QtGui.QFontMetricsF(self.font(px, bold)); r = m.boundingRect(QRectF(0, 0, w, 99999), W, text)
            if r.height() <= h and m.horizontalAdvance(longest) <= w or px <= least: return px, r.height()
            px -= 1
    def text(self, box, text, px, colour, align=MID, bold=True, rtl=None):
        px, h = self.fit(box.width(), box.height(), text, px, bold); self.q.setFont(self.font(px, bold)); self.q.setPen(QColor(colour)); self.q.drawText(box, text, self._to(align, self.rtl if rtl is None else rtl, True)); return h

def badge_kaaba(q, c, r):
    """The Ka'bah, small, on a round paper."""
    q.setPen(QPen(QColor('#d99a2b'), r*.10)); q.setBrush(QColor('#fdf8ec')); q.drawEllipse(c, r, r); s = r*.56; a, h = s*.90, s*.52; at = lambda x, y: QPointF(c.x()+x, c.y()+y+s*.04); q.setPen(Qt.PenStyle.NoPen)
    def face(col, *p): q.setBrush(QColor(col)); q.drawPolygon(QtGui.QPolygonF([at(*x) for x in p]))
    t, b = -s*.52, s*.52; face('#3a3a38', (0, t-h), (a, t), (0, t+h), (-a, t)); face('#141414', (-a, t), (0, t+h), (0, b+h), (-a, b)); face('#232322', (a, t), (0, t+h), (0, b+h), (a, b))
    u, v = .24, .40; y = lambda k: t+(b-t)*k; face('#d9a63a', (-a, y(u)), (0, y(u)+h), (0, y(v)+h), (-a, y(v))); face('#e8bb55', (a, y(u)), (0, y(u)+h), (0, y(v)+h), (a, y(v))); e = lambda k: h*(1-k); face('#e8bb55', (a*.34, y(.55)+e(.34)), (a*.68, y(.55)+e(.68)), (a*.68, y(1)+e(.68)), (a*.34, y(1)+e(.34)))

def badge_mosque(q, c, r, d, on=False):
    """A dome between two minarets, small, on a round paper. d: the colours."""
    back, ink = (d['go'], d['goon']) if on else (d['plate'], d['on_plate']); q.setPen(QPen(QColor(ink), r*.14)); q.setBrush(QColor(back)); q.drawEllipse(c, r, r); q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor(ink)); u = r*.1; x, y = c.x(), c.y()
    q.drawRect(QRectF(x-3.6*u, y+.9*u, 7.2*u, 3.7*u)); d_ = QtGui.QPainterPath(); d_.moveTo(x-2.5*u, y+.5*u); d_.cubicTo(x-3.3*u, y-2.4*u, x-.5*u, y-3.*u, x, y-4.8*u); d_.cubicTo(x+.5*u, y-3.*u, x+3.3*u, y-2.4*u, x+2.5*u, y+.5*u); q.drawPath(d_)
    for s in (-1, 1): q.drawRect(QRectF(x+s*4.9*u-.65*u, y-2.6*u, 1.3*u, 7.2*u)); q.drawPolygon(QtGui.QPolygonF([QPointF(x+s*4.9*u-.65*u, y-3.*u), QPointF(x+s*4.9*u+.65*u, y-3.*u), QPointF(x+s*4.9*u, y-4.8*u)]))

class Sheet:
    """Writes on a sheet W wide, and notes what may be touched, and where."""
    def __init__(self, q, page, c, W): self.q, self.m, self.c, self.W = q, page, c, W; self.p = Pen(q, page.face, page.rtl); self.w = page.words; self.rtl = page.rtl; self.al = AL.AlignRight if self.rtl else LEFT; self.spots = []
    def mir(self, r): return QRectF(self.W-r.right(), r.y(), r.width(), r.height()) if self.rtl else QRectF(r)
    def button(self, x, y, w, h, text, what, px=30, back=None, ink=None, live=True, edge=None):
        c, q = self.c, self.q; r = self.mir(QRectF(x, y, w, h)); q.setPen(QPen(QColor(edge or c['line']), 3)); q.setBrush(QColor(back or c['button']) if live else QColor(c['paper'])); q.drawRoundedRect(r, 16, 16); self.p.line(r.adjusted(9, 0, -9, 0), text, px, (ink or c['on']) if live else c['faint'])
        if live and what: self.spots.append((r, what))
    def quiet(self, *a, **k): self.button(*a, back=self.c['paper'], ink=self.c['ink'], **k)
    def box(self, x, y, w, h, back, edge, what=None, n=2.5): q = self.q; r = self.mir(QRectF(x, y, w, h)); q.setPen(QPen(QColor(edge), n)); q.setBrush(QColor(back)); q.drawRoundedRect(r, 14, 14); self.spots.append((r, what)) if what else None
    def line(self, x, y, w, h, text, px, ink='ink', to=0, **k):
        """to: 0 where a line begins, 1 the middle, 2 where it ends."""
        a = self.al if to == 0 else MID if to == 1 else (LEFT if self.rtl else AL.AlignRight); self.p.line(self.mir(QRectF(x, y, w, h)), text, px, self.c[ink], a, **k)
    def text(self, x, y, w, h, text, px, ink='ink', to=0, **k): return self.p.text(self.mir(QRectF(x, y, w, h)), text, px, self.c[ink], (self.al if to == 0 else MID if to == 1 else self.al) | AL.AlignVCenter if to != 1 else MID, **k)
    # ---- the pieces ----
    def prayers(self, x, y, w, h, px=26):
        """The five, side by side, each as wide as its word."""
        n = self.w['prayers']; W = [self.p.wide(n[k], px)+26 for k in n]; g = 9; k_ = (w-g*4)/sum(W); at = x
        for k, wide in zip(n, W): on = k == self.m.prayer and self.m.mode == 'main' and not self.m.all_ways; self.button(at, y, wide*k_, h, n[k], ('prayer', k), px, back=self.c['go'] if on else self.c['paper'], ink=self.c['goon'] if on else self.c['ink'], edge=self.c['go'] if on else None); at += wide*k_+g
    def tile(self, x, y, w, h, i):
        """A place of the family, or the way to add one."""
        m, c = self.m, self.c
        if i < len(m.family):
            who, t = m.family[i]; on = t is m.town; self.box(x, y, w, h, c['box'] if on else c['paper'], c['line'], ('town', t), 4 if on else 2.5); self.line(x+16, y+4, w-32, h/2-3, self.w['whos'][who], h*.33); self.line(x+16, y+h/2-2, w-128, h/2-4, t.name, h*.28, 'soft', rtl=False); self.line(x+w-112, y+h/2-4, 97, h/2-2, t.clock(m.moment).strftime('%H:%M'), h*.36, to=2, rtl=False)
        elif i == len(m.family): self.button(x, y, w, h, '+  '+self.w['add'], ('add',), h*.34)
    def keys(self, x, y, w, h):
        g = 7; k = (w-9*g)/10; v = (h-3*g)/4
        for j, row in enumerate(KEYS):
            for i, ch in enumerate(row): self.key(x+(k+g)*(i+(0, .5, 1.5)[j]), y+j*(v+g), k, v, ch.upper(), ch)
        z = x+(k+g)*8.5; self.key(z, y+2*(v+g), x+w-z, v, '\u232b', 'less'); self.key(x+(k+g)*2, y+3*(v+g), (k+g)*6-g, v, '', ' ')
    def key(self, x, y, w, h, text, ch):       # a keyboard is not turned round for a language that runs from the right
        q, c = self.q, self.c; r = QRectF(x, y, w, h); q.setPen(QPen(QColor(c['line']), 2.5)); q.setBrush(QColor(c['paper'])); q.drawRoundedRect(r, 10, 10); self.spots.append((r, ('key', ch)))
        if ch == 'less': s = min(w, h)*.17; o = r.center(); n = QPen(QColor(c['ink']), 4); n.setCapStyle(Qt.PenCapStyle.RoundCap); q.setPen(n); q.drawPolyline(QtGui.QPolygonF([QPointF(o.x()+s*1.5, o.y()), QPointF(o.x()-s*1.5, o.y()), QPointF(o.x()-s*.6, o.y()-s*.9)])); q.drawLine(QPointF(o.x()-s*1.5, o.y()), QPointF(o.x()-s*.6, o.y()+s*.9))
        else: self.p.line(r, text, min(w*.62, h*.6), c['ink'], rtl=False)
    # ---- the whole card ----
    def big(self):
        m = self.m; {'main': self.main, 'town': self.town, 'who': self.who, 'find': self.find, 'makkah': self.makkah, 'places': self.visits, 'place': self.visit}[m.mode](34, self.W-68, 22, 1010)
    def slim(self, end):
        """Beside the large earth, when the 7" has everything else: the towns that the prayer has just reached."""
        m, c, t, w = self.m, self.c, self.w, self.W-4; x = 2; l, soon = m.reached()
        if m.mode == 'main' and m.all_ways: self.box(x, end/2-170, w, 340, c['pale'], c['go']); self.text(x+18, end/2-154, w-36, 308, t['all'], 32, to=1)
        elif m.mode == 'main':
            g = 132; y = end/2-(150+g*len(l))/2; self.text(x, y, w, 136, t['begins'][m.prayer] if not soon else t['soon'] if l else t['sea'], 29, 'ink', to=1); y += 150
            for d, o in l:
                self.box(x, y, w, g-14, c['box'], c['gold'], ('town', o)); self.line(x+18, y+8, w-36, 40, o.name, 30, rtl=False); z = o.clock(m.moment+datetime.timedelta(minutes=d if soon else -d)); self.text(x+18, y+50, w-140, 60, o.country, 22, 'soft', rtl=False); self.line(x+w-118, y+52, 100, 52, z.strftime('%H:%M'), 36, to=2, rtl=False); y += g
            if m.count > 1: self.text(x, y+4, w, 74, t['mats'].format(n=f'{m.count:,}'), 23, 'soft', to=1)
        if m.mode == 'main' and not m.all_ways or m.mode == 'town' and m.town is not m.me: self.text(x, end-84, w, 80, t['rough'], 22, 'faint', to=1, bold=False)
    def main(self, x, w, y, end):
        m, c, t = self.m, self.c, self.w; self.line(x, y, w, 52, t['where'], 40); self.prayers(x, y+64, w, 60); l, soon = m.reached(); self.text(x, y+132, w, 40, t['everyone'] if m.all_ways else t['begins'][m.prayer] if not soon else t['soon'] if l else t['sea'], 27, 'soft'); v = y+178
        if m.all_ways: self.box(x, v, w, 256, c['pale'], c['go']); self.text(x+30, v+16, w-60, 224, t['all'], 36, to=1); v += 264
        for i in range(0 if m.all_ways else 3):
            if i < len(l):
                d, o = l[i]; self.box(x, v, w, 80, c['box'], c['gold'], ('town', o)); g = self.mir(QRectF(x+20, v+27, 26, 26)); self.q.setPen(QPen(QColor(c['gold_edge'] if c['gold_edge'] != c['bg'] else c['line']), 3)); self.q.setBrush(QColor(c['gold_line'])); self.q.drawEllipse(g); self.line(x+64, v+6, w-200, 40, o.name, 30, rtl=False); self.line(x+64, v+42, w-200, 30, o.country, 22, 'soft', rtl=False)
                z = o.clock(m.moment+datetime.timedelta(minutes=d if soon else -d)); self.line(x+w-140, v, 120, 80, z.strftime('%H:%M'), 36, to=2, rtl=False)
            v += 88
        run = m.running is not None; self.button(x, v+6, w, 62, t['stop'] if run else t['watch'], ('watch',), 29, back=c['way'] if run and m.theme in ('colour', 'night') else None, ink='#ffffff' if run and m.theme in ('colour', 'night') else None); v += 92
        self.line(x, v, w, 40, t['family'], 31); v += 48; k = (w-12)/2
        for i in range(4): self.tile(x+(i % 2)*(k+12), v+(i//2)*92, k, 82, i)
        v += 2*92+4; on = m.all_ways; self.button(x, v, w, 62, t['everyone'], ('everyone',), 30, back=c['go'] if on else c['pale'], ink=c['goon'] if on else c['ink'], edge=c['go']); v += 70
        if m.places: self.near(x, v, w, 62, t['places'], ('places',)); v += 68
        if m.count > 1: self.line(x, v, w, 32, t['mats'].format(n=f'{m.count:,}'), 24, 'soft', to=1); v += 34
        self.line(x, end-42, w, 32, t['rough'], 23, 'faint', to=1, bold=False)
    def town(self, x, w, y, end, small=False):
        m, c, t = self.m, self.c, self.w; o = m.town; me = o is m.me; px, h = self.p.fit(w, 104, o.name if not me or o.name != t['you'] else t['you'], 50, least=26); self.p.text(self.mir(QRectF(x, y, w, h+2)), o.name, px, c['ink'], self.al, rtl=False); y += h+2
        if o.country or me: self.line(x, y, w, 38, t['you'] if me else o.country, 28, 'soft', rtl=None if me else False)
        y += 48; g = 58 if small else 66; now, l, is_ = m.day_of(o)
        if not me:                                                             # your own times are at the top of the screen already, and those are the ones to go by
            self.line(x, y, w, 52, t['there'].format(t=now.strftime('%H:%M')), 38); y += 62
            for p, v in l:
                on = p == is_; self.box(x, y, w, g-8, c['go'] if on else c['paper'], c['go'] if on else c['line']); k = 'goon' if on else 'ink'; self.line(x+20, y, w*.5, g-8, t['prayers'][p], 29, k)
                if on: self.line(x+w*.40, y, w*.22, g-8, t['now'], 25, k, to=1)
                self.line(x+w-190, y, 170, g-8, '–' if v is None else clock(v), 31, k, to=2, rtl=False); y += g
            y += 8
        self.box(x, y, w, 116, c['pale'], c['go']); self.text(x+18, y+8, w-36, 100, m.way_words(o), 30, to=1); y += 130
        if not me:
            if m.kept(o) is not None: self.quiet(x, y, w, 66, t['remove'], ('remove',), 28)
            elif len(m.family) < 4: self.button(x, y, w, 66, t['keep'], ('keep',), 30, back=c['go'], ink=c['goon'], edge=c['go'])
            else: self.text(x, y, w, 66, t['full'], 26, 'soft', to=1)
        if not small: self.line(x, end-122, w, 32, t['rough'] if not me else '', 23, 'faint', to=1, bold=False); self.quiet(x, end-78, w, 68, t['back'], ('home',), 30)
    def near(self, x, y, w, h, text, what):
        """- something +: further away, and nearer."""
        z = self.m.zoom; k = h*1.25; self.sign(x, y, k, h, '-', ('far',), z > 1.02); self.quiet(x+k+12, y, w-2*k-24, h, text, what, 30); self.sign(x+w-k, y, k, h, '+', ('near',), z < 2.98)
    def sign(self, x, y, w, h, s, what, live):
        self.button(x, y, w, h, '', what if live else None, back=self.c['paper'], live=live); r = self.mir(QRectF(x, y, w, h)); o = r.center(); n = QPen(QColor(self.c['ink'] if live else self.c['faint']), 5); n.setCapStyle(Qt.PenCapStyle.RoundCap); self.q.setPen(n); a = h*.2; self.q.drawLine(QPointF(o.x()-a, o.y()), QPointF(o.x()+a, o.y())); self.q.drawLine(QPointF(o.x(), o.y()-a), QPointF(o.x(), o.y()+a)) if s == '+' else None
    def painting(self, x, y, w, h, key):
        """The picture of a place, as wide as there is room for, and where it ends. Until it has one, a little mosque."""
        im = picture(key); r = self.mir(QRectF(x, y, w, h)); q = self.q
        if im is None: badge_kaaba(q, QPointF(self.W/2, y+h*.44), h*.33) if key == 'makkah' else badge_mosque(q, QPointF(self.W/2, y+h*.44), h*.33, self.c); return y+h
        k = min(w/im.width(), h/im.height()); a, b = im.width()*k, im.height()*k; r = QRectF(self.W/2-a/2, y, a, b); d = q.deviceTransform().m11(); way = QtGui.QPainterPath(); way.addRoundedRect(r, 16, 16); q.save(); q.setClipPath(way); q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform); s = im.scaled(max(1, round(a*d)), max(1, round(b*d)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation); q.drawPixmap(r, s, QRectF(s.rect())); q.restore()
        if self.m.theme == 'night': q.fillPath(way, QColor(0, 0, 0, 70))
        q.setPen(QPen(QColor(self.c['line']), 3)); q.setBrush(Qt.BrushStyle.NoBrush); q.drawRoundedRect(r, 16, 16); return y+b
    def visits(self, x, w, y, end, small=False):
        """The places to visit, in a list."""
        m, c, t = self.m, self.c, self.w; self.line(x, y, w, 52, t['places'], 38, to=1); y += 62; last = end-(0 if small else 92); g = min(82, (last-y)/max(1, len(m.places)))
        for p in m.places: self.box(x, y, w, g-8, c['paper'], c['line'], ('place', p['key'])); self.line(x+18, y+1, w*.60, g-10, p['name'], 27); self.line(x+w*.62+8, y+1, w*.38-26, g-10, p['country'] or p['town'], 22, 'soft', to=2); y += g
        if not small: self.quiet(x, end-78, w, 68, t['back'], ('home',), 30)
    def visit(self, x, w, y, end, small=False):
        """One of them: its painting, and something worth telling somebody."""
        m, t, p = self.m, self.w, self.m.place; last = end-(0 if small else 92); self.line(x, y, w, 54, p['name'], 42, to=1); where = p['town']+(', ' if m.lang not in ('ur', 'zh') else '، ' if m.lang == 'ur' else '，')+p['country'] if p['country'] else p['town']; self.line(x, y+54, w, 38, where, 27, 'soft', to=1); y += 104; y = self.painting(x, y, w, min(w*.75, (last-y)*.56), p['key'])+14
        self.line(x, last-52, w, 44, t['there'].format(t=m.clock_at(p)), 28, 'soft', to=1); self.text(x, y, w, last-58-y, p['words'], 36, to=1)
        if not small: self.quiet(x, end-78, w, 68, t['back'], ('back',), 30)
    def makkah(self, x, w, y, end, small=False):
        c, t = self.c, self.w; p = next((p for p in self.m.places if p['key'] == 'makkah'), None); self.line(x, y, w, 64, t['makkah'], 46, to=1); y += 72; last = end-(0 if small else 92); y = self.painting(x, y, w, min(w*.75, (last-y)*.56), 'makkah')+12; self.text(x, y, w, last-94-y, p['words'] if p else t['here'], 34, to=1); y = last-84; self.button(x, y, w, 76, t['everyone'], ('everyone',), 31, back=c['pale'], ink=c['ink'], edge=c['go'])
        if not small: self.quiet(x, end-78, w, 68, t['back'], ('home',), 30)
    def find(self, x, w, y, end, small=False):
        m, c, t = self.m, self.c, self.w; self.line(x, y, w, 52, t['find'], 40); y += 62; self.box(x, y, w, 70, c['paper'], c['line'], n=4); self.line(x+20, y, w-40, 70, m.typed.title() or t['type'], 34, 'ink' if m.typed else 'faint', rtl=False if m.typed else None, bold=bool(m.typed)); y += 82; z = 300 if small else 330; g = min(76, (end-z-(0 if small else 92)-8-y)/5)
        for o in m.results: self.box(x, y, w, g-8, c['box'], c['gold'], ('town', o)); self.line(x+18, y, w*.58, g-8, o.name, 29, rtl=False); self.line(x+w*.62, y, w*.38-18, g-8, o.country, 23, 'soft', to=2, rtl=False); y += g
        if m.typed and not m.results: self.text(x, y, w, 80, t['nothing'], 28, 'soft', to=1)
        self.keys(x, end-z-(0 if small else 92), w, z)
        if not small: self.quiet(x, end-78, w, 68, t['back'], ('home',), 30)
    def who(self, x, w, y, end, small=False):
        t = self.w; self.text(x, y, w, 110, t['who'].format(town=self.m.town.name), 40, to=1); y += 130; k = (w-14)/2
        for i, n in enumerate(t['whos']): self.button(x+(i % 2)*(k+14), y+(i//2)*110, k, 96, t['whos'][n], ('who', n), 31)
        if not small: self.quiet(x, end-78, w, 68, t['back'], ('back',), 30)
