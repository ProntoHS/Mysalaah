"""The world. On the left the earth, which turns under a finger and stays where it is left. Night lies on it where it is night now, and a golden line shows where one of the prayers is beginning at
this moment. On the right a card: which prayer, the towns it has just reached, and the places where your own family live. Touch any town and you see its time and its way to Makkah.
With a 7" beside it (side=True) every button is on the 7" and none is here: the earth stands in the middle, larger, and all that is written beside it is what the 7" does not say, the towns the prayer has just reached.

Two fingers bring it nearer, up to three times, with more towns the nearer it is, and a twist of them tilts it until they let go. A good push keeps it turning gently until it is touched, and with nobody there for a
minute it goes back to you and Makkah. Ten places to visit are marked with a small mosque, and are in a list on the 7": assets/our-world/places/places.json, with a picture beside it for each.

It never makes a sound and never uses the internet. The places you add stay on this mat.
"""
import datetime, json, math, os, sys, time
from .qt import ASSETS, Qt, QtCore, QtGui, QtWidgets, Signal
from .globe import Glass, Globe, Scene, View, along, place, rgb, vector
from .sheet import C, RTL, Pen, Sheet, badge_kaaba, badge_mosque, load_places, load_words
from .sky import PRAYERS, UTC, begins, line, over
from .towns import MANY, MOST, Town
QRectF, QPointF, QColor, QPen = QtCore.QRectF, QtCore.QPointF, QtGui.QColor, QtGui.QPen
KAABA = (21.4225, 39.8262); K = vector(*KAABA)
WIDE, HIGH = 1920., 1040.
CARD = 708., 1032.
STRIP = 316.                            # what is left free on either side of the large earth, and how wide the words there are
SLIM = 286., 1032.
WHO = ('grandparents', 'aunt', 'uncle', 'cousins', 'friends', 'home')
ROOM = 4                                # how many places can be kept
MILE = 1.609344
SIZES = (1., .75, .55)                  # how finely the earth is drawn while it moves: a slower mat goes down a step. Still, it is always drawn whole
ROUND = 42.                             # seconds for a whole day to go by
MARGIN = 1.06
CLOSEST = 3.                            # how many times nearer the earth can be brought: past this the painting is soft
LEVEL = 12.                             # how far two fingers may twist, in degrees, before it is taken as a tilt and not a pinch
CRUISE = 7.                             # degrees a second that it goes on turning after a good push, until it is touched
REST = 60000                            # with nobody touching it for so long, the earth goes back to you and Makkah
STEPS = (1.45, .40), (1.95, .30), (2.5, .22)    # how near, and how far apart the towns are then, in radiuses
WAIT = .5                               # seconds to wait for a window of its own to move on

def angle(a, b): return math.acos(max(-1., min(1., sum(p*q for p, q in zip(a, b)))))
def towards(lat, lon):
    """Which way Makkah lies from here, in degrees from north."""
    a, b, d = math.radians(lat), math.radians(KAABA[0]), math.radians(KAABA[1]-lon); return math.degrees(math.atan2(math.sin(d)*math.cos(b), math.cos(a)*math.sin(b)-math.sin(a)*math.cos(b)*math.cos(d))) % 360

class OurWorld(QtWidgets.QWidget):
    changed = Signal()                  # the places kept have changed: save state()
    told = Signal()                     # anything on the cards has changed: for the 7"
    left = Signal()                     # Close was tapped
    own_sky = True
    direct = True                       # False: never use a window of its own
    missed = 0
    calm = staticmethod(lambda: False)   # True: it does not go on turning by itself (the app's Saver)
    level = 0                           # which of SIZES. It is remembered from one time to the next

    def __init__(self, towns, lang='en', theme='colour', font='', shadow=2, ask=None, close=True, side=False, parent=None):
        """towns: see towns.py. theme: 'colour', 'light' or 'dark', or something that says which when it is called. shadow: 2 for the Hanafi Asr, 1 for the others, as in the app's settings.
        ask(then): called before a place is kept or removed. Ask for the grown-up's PIN if there is one, and call then() if it is right. None: anybody may. close: a Close button on the 7". side: there is a 7", with our Panel on it: nothing that is there is here too."""
        super().__init__(parent); self.towns = towns; self._theme = theme; self.shadow = shadow; self.ask = ask; self.close_button = close; self.beside = side; self.family = []; self.others = (); self.count = 0; self.me = None; self.prayer = 'maghrib'; self.mode = 'main'; self.town = None; self.typed = ''; self.results = []; self.all_ways = False; self.running = None
        self.now = lambda: datetime.datetime.now(UTC); self.view = View(30., 20.); self.still = None; self.paces = []; self.glass = None; self.straight = False; self.asked = 0.; self.seen = None; self.before = None; self.sizes = {}; self.shown = None; self.globe_spots = []; self.card_spots = []; self.held = None; self.drag = None; self.glide = None; self.base = {}; self.got = {}; self.spun = 0.; self.turned = False; self.opened = False
        self.zoom = 1.; self.zooms = 1., 1.; self.cruise = False; self.moved = False; self.pinch = None; self.pinched = False; self.place = None; self.places = []; self.more = []; self._choosing = None; self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True); self.rested = QtCore.QTimer(self); self.rested.setSingleShot(True); self.rested.setInterval(REST); self.rested.timeout.connect(self._nobody)
        self.beat = QtCore.QTimer(self); self.beat.setInterval(16); self.beat.setTimerType(Qt.TimerType.PreciseTimer); self.beat.timeout.connect(self._beat); self.minute = QtCore.QTimer(self); self.minute.setInterval(15000); self.minute.timeout.connect(self._minute); self.setMinimumSize(320, 180); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent); self.set_language(lang, font)
    # ---- what the app calls ----
    @property
    def ready(self):
        """False: this screen cannot draw it, so keep the page you had."""
        return Globe.get() is not None
    def set_place(self, lat, lon, name='', tz=''):
        """Where the mat lives."""
        self.me = Town(name or self.words['you'], '', '', lat, lon, tz) if lat is not None and lon is not None else None; self.opened = False; self.home(False)
    def set_mats(self, count, others=()):
        """The mats that have checked in: how many, and roughly where the others are, [(lat, lon)]. They are dots, never names. 0 when this mat is not on the map."""
        self.count = int(count or 0); self.others = [vector(float(a), float(b)) for a, b in others] if self.count else []; self.tell()
    def set_language(self, lang, font=''): self.lang = lang; self.words = load_words(lang); self.places = load_places(lang); self.place = next((p for p in self.places if self.place and p['key'] == self.place['key']), None); self.rtl = lang in RTL; self.face = font; self.tell()
    def set_shadow(self, n): self.shadow = 1 if n == 1 else 2; self.base = {}; self.got = {}; self.tell()
    def follow_theme(self): self.still = None; self.tell()
    def set_sky(self, *_): pass         # it has the real sun
    def hush(self, on=True):
        """Stand still at once, with nothing lying over the page: before the azaan, or anything else that is to cover it. It never makes a sound."""
        if on: was = self.running is not None; self.running = None; self.glide = None; self._stand(); self.beat.stop(); self.still = None; self.repaint(); self._shut_now(); self.tell() if was else None
    def state(self): return dict(family=[dict(who=w, town=t.keep()) for w, t in self.family])
    def restore(self, s):
        """What state() gave. Anything that makes no sense is left out."""
        self.family = []; l = s.get('family') if isinstance(s, dict) else None
        for d in l if isinstance(l, list) else ():
            try:
                n, c, y, a, b, z = d['town']; a, b = float(a), float(b)
                if d['who'] in WHO and isinstance(n, str) and n and isinstance(z, str) and abs(a) <= 90 and abs(b) <= 180 and len(self.family) < ROOM: self.family.append((d['who'], Town(n, str(c), str(y), a, b, z)))
            except (KeyError, TypeError, ValueError): continue
        self.tell()
    def go_back(self):
        """One step back. False: there was none, so the app may leave."""
        if self.running is not None: self.stop(); return True
        if self.mode == 'who': self.mode = 'town'; self.tell(); return True
        if self.mode == 'place': self.visit(); return True
        if self.mode != 'main': self.home(); return True
        if self.all_ways: self.all_ways = False; self.tell(); return True
        return False
    # ---- the sky ----
    @property
    def theme(self): t = self._theme() if callable(self._theme) else self._theme; return t if t in C else 'colour'
    @property
    def moment(self): return self.now().astimezone(UTC)+datetime.timedelta(hours=self.running or 0.)
    def _hours(self, prayer, day):
        """When a prayer begins in each of the towns, in hours after midnight UTC. Worked out once a day."""
        k = prayer, day, self.shadow
        if k not in self.base: self.base = {q: v for q, v in self.base.items() if q[1] == day}; self.base[k] = [(h % 24, t) for t in self.towns.all for h in (begins(prayer, t.lat, t.lon, day, self.shadow, times=1),) if h is not None]
        return self.base[k]
    def reached(self, prayer=None, moment=None):
        """(the towns a prayer has only just come to, soon): [(minutes since, town)], three at the most, in different countries and not on top of each other. soon: it is out at sea, and these are the next."""
        prayer = prayer or self.prayer; m = moment or self.moment; k = prayer, m.replace(second=0, microsecond=0), self.shadow
        if k in self.got: return self.got[k]
        h = m.hour+m.minute/60; l = [((h-b) % 24, t) for b, t in self._hours(prayer, m.date())]; out, soon = [], False; near = lambda t: 0 if t.code in MOST else 1 if t.code in MANY else 2
        def take(rows):
            for d, t in rows:
                if len(out) < 3 and all(t.code != o.code and angle(t.v, o.v) > .15 for _, o in out): out.append((d*60, t))
        for reach in (.34, .7, 1.2):
            if len(out) < (3 if reach < 1 else 1): take(sorted(((d, t) for d, t in l if d <= reach), key=lambda r: (near(r[1]), r[0] > .34, r[1].rank > 700, r[0])))
        if not out: soon = True; take(sorted(((24-d, t) for d, t in l if 24-d <= 2.5), key=lambda r: (r[0]//.4, near(r[1]), r[0])))
        out.sort(key=lambda r: r[0]); self.got = {k: (out, soon)} if len(self.got) > 40 else {**self.got, k: (out, soon)}; return self.got[k]
    def day_of(self, t):
        """(the clock there, [(prayer, when)], the prayer whose time it is, or None)."""
        c = t.clock(self.moment); d = c.date(); off = c.utcoffset().total_seconds()/3600; h = {p: begins(p, t.lat, t.lon, d, self.shadow, p in ('fajr', 'isha')) for p in (*PRAYERS, 'sunrise')}; h = {p: None if v is None else (math.ceil(((v+off) % 24)*60-1e-6) if p == 'maghrib' else round(((v+off) % 24)*60)) % 1440 for p, v in h.items()}      # Maghrib is never early, as on the mat
        n = c.hour*60+c.minute; is_ = None
        for p, e in (('fajr', 'sunrise'), ('dhuhr', 'asr'), ('asr', 'maghrib'), ('maghrib', 'isha'), ('isha', 'fajr')):
            a, b = h[p], h[e]
            if a is not None and b is not None and (a <= n < b if a < b else n >= a or n < b): is_ = p
        return c, [(p, h[p]) for p in PRAYERS], is_
    def clock_at(self, p): return Town(p['town'], '', p['country'], p['lat'], p['lon'], p['tz']).clock(self.moment).strftime('%H:%M')
    def way_words(self, t): b = self.words['dirs'][round(towards(t.lat, t.lon)/45) % 8].replace('-', '\u2011'); n = angle(t.v, K)*6371/MILE; n = round(n/100)*100 if n >= 950 else max(10, round(n/10)*10); return self.words['way'].format(d=b, n=f'{n:,}')
    # ---- what a tap does ----
    def tell(self): self.card_pix = None; self.still = None; self.told.emit(); self.update()
    def _between(self, t):
        """Where to stand to see a town and Makkah at once."""
        a = angle(t.v, K); return along(t.v, K, .5 if a < 2.3 else 1.15/a)
    def home(self, glide=True):
        self.mode = 'main'; self.town = None; self.place = None; self.typed = ''; self.running = None; self._to(self._between(self.me) if self.me else K, glide); self.tell()
    def best(self):
        """The prayer to begin with: the one that is reaching somewhere you can see."""
        return max(('maghrib', 'asr', 'dhuhr', 'isha', 'fajr'), key=lambda p: sum(self.view.see(t.v)[2] > .25 for _, t in self.reached(p)[0]) if not self.reached(p)[1] else -1)
    def choose(self, prayer):
        if self.running is None and self.mode != 'main': self.mode = 'main'; self.town = None
        self.prayer = prayer; self.all_ways = False; l = self.reached()[0]
        if l and self.running is None: s = [sum(t.v[i] for _, t in l) for i in range(3)]; n = math.sqrt(sum(q*q for q in s)) or 1.; self._to(tuple(q/n for q in s))
        self.tell()
    def pick(self, t):
        """A town. From close by it is already in front of you, so the earth stays where it is."""
        here = self.zoom > 1.15 and self.view.see(t.v)[2] > 0 and self.globe_box.contains(self.spot(t.v)[0]); self.stop(False); self.town = t; self.place = None; self.mode = 'town'; self.all_ways = False; self._halt() if here else self._to(self._between(t)); self.tell()
    def visit(self, key=None):
        """The list of places to visit, or one of them."""
        self.stop(False); self.town = None; self.all_ways = False; self.place = p = next((p for p in self.places if p['key'] == key), None)
        if p and key == 'makkah': self.do(('makkah',)); return
        self.mode = 'place' if p else 'places'; self._to(vector(p['lat'], p['lon']), zoom=p['zoom'], limit=62.) if p else self._to(vector(self.view.lat, self.view.lon)); self.tell()
    def nearer(self, k):
        """By a button, or a wheel: the same place, so many times nearer."""
        self.stop(False); z = max(1., min(CLOSEST, self.zoom*k)); z = 1. if z < 1.06 else z
        if z != self.zoom: self.moved = True; self._to(vector(self.view.lat, self.view.lon), zoom=z, limit=89., hand=True)
    def everyone(self): self.stop(False); self.mode = 'main'; self.town = None; self.place = None; self.all_ways = not self.all_ways; self._to(K) if self.all_ways else None; self.tell()
    def watch(self): self.mode = 'main'; self.town = None; self.place = None; self.all_ways = False; self._stand(); self.zooms = self.zoom, 1.; self.glide = None; self.running = 0.; self._t = time.perf_counter(); self._told = 0.; self._set_off(); self.tell()
    def stop(self, home=True):
        if self.running is None: return
        self.running = None; self.choose(self.prayer) if home else self.tell()
    def kept(self, t): return next((i for i, (_, o) in enumerate(self.family) if o.key == t.key), None) if isinstance(t, Town) else None
    def _asked(self, then): self.ask(then) if self.ask else then()
    def _keep(self, who):
        if self.town is None or len(self.family) >= ROOM or self.kept(self.town) is not None: return
        self.family.append((who, self.town)); self.changed.emit(); self.mode = 'town'; self.tell()
    def _remove(self):
        i = self.kept(self.town) if self.town else None
        if i is not None: del self.family[i]; self.changed.emit(); self.tell()
    def _type(self, c): self.typed = self.typed[:-1] if c == 'less' else (self.typed+c)[:24] if c != ' ' or self.typed else ''; self.results = self.towns.find(self.typed); self.tell()
    def do(self, h):
        """A tap on either screen."""
        a, *b = h; self._touched()
        if a == 'prayer': self.choose(b[0])
        elif a == 'town': self.pick(b[0])
        elif a == 'you' and self.me: self.pick(self.me)
        elif a == 'makkah': self.stop(False); self.mode = 'makkah'; self.town = None; self.place = None; self._to(K); self.tell()
        elif a == 'places': self.visit()
        elif a == 'place': self.visit(b[0])
        elif a == 'near': self.nearer(1.45)
        elif a == 'far': self.nearer(1/1.45)
        elif a == 'watch': self.watch() if self.running is None else self.stop()
        elif a == 'everyone': self.everyone()
        elif a == 'home': self.all_ways = False; self.home()
        elif a == 'add': self.stop(False); self.mode = 'find'; self.town = None; self.typed = ''; self.results = []; self.tell(); QtCore.QTimer.singleShot(60, self._names)
        elif a == 'key': self._type(b[0])
        elif a == 'keep' and self.town: self._asked(lambda: (setattr(self, 'mode', 'who'), self.tell()))
        elif a == 'who': self._keep(b[0])
        elif a == 'remove': self._asked(self._remove)
        elif a == 'back': self.go_back()
        elif a == 'close': self.left.emit()
    # ---- turning ----
    def _stand(self):
        """No push left in it, no fingers on it, and north at the top."""
        self.spun = 0.; self.cruise = False; self.drag = None; self.pinch = None
        if self.view.roll: self.view = View(self.view.lat, self.view.lon)
    def _halt(self):
        """Stay just here."""
        self.glide = None; self.spun = 0.; self.cruise = False; self.still = None
    def _touched(self):
        """Somebody is there."""
        self.cruise = False; self.rested.start()
    def _nobody(self):
        """A while with nobody touching it: back to you and Makkah, if a finger had taken it away from there."""
        if self.isVisible() and self.mode == 'main' and self.running is None and not self.all_ways and self.drag is None and self.moved: self.home()
    def _to(self, v, glide=True, zoom=1., limit=55., hand=False):
        lat, lon = place(v); lat = max(-limit, min(limit, lat)); self.moved = hand
        if not glide or not self.isVisible(): self.view = View(lat, lon); self.zoom = zoom; self.glide = None; self.still = None; self.update(); return
        a, b = vector(self.view.lat, self.view.lon), vector(lat, lon); w = angle(a, b); self.spun = 0.; self.cruise = False
        if w < .01 and abs(zoom-self.zoom) < .01 and not self.view.roll: self.glide = None; self.still = None; return
        self.zooms = self.zoom, zoom; self.glide = a, b, None, max(.45+.65*min(1., w/1.6), min(1.1, .35+.8*abs(math.log(zoom/self.zoom)))); self._set_off()
    @property
    def moving(self): return self.glide is not None or self.running is not None or self.drag is not None and self.drag[3] or abs(self.spun) > .5 or self.view.roll != 0
    def _set_off(self):
        """Begin to move, on a window of its own if there can be one."""
        self.seen = self.before = None; self.paces = []
        if not self.beat.isActive() or not self.straight or self.glass is not None and self.glass.size() != self._out(self.globe_box).size(): self.straight = self._open()
        self.beat.start(4 if self.straight else 12)
    def _open(self):
        top = self.window(); over_ = top.windowHandle()
        if not OurWorld.direct or over_ is None or not over_.isVisible() or not self.isVisible() or Globe.get() is None: return False
        try:
            if self.glass is None or self.glass.parent() is not over_: self.glass = Glass(over_, Globe.get())
            r = self._out(self.globe_box); self.glass.setGeometry(QtCore.QRect(self.mapTo(top, r.topLeft()), r.size())); self.glass.show(); self.asked = time.perf_counter(); self.update(r); return True
        except (RuntimeError, AttributeError) as why: print(f'our world: {why!r}; moving the slower way'); self.glass = None; return False
    def _shut(self):
        """The page is painted, so the window over it can go."""
        if self.beat.isActive() and self.straight: return
        self.straight = False
        try: self.glass is not None and self.glass.hide()
        except RuntimeError: self.glass = None
    def _beat(self):
        try: self._step()
        except Exception as why:                                                 # an error in a timer would close the whole app
            print(f'our world: {why!r}; it stands still'); self.glide = None; self.running = None; self.spun = 0.; self.drag = None; OurWorld.direct = False; self._rest()
    def _rest(self): self.beat.stop(); self.still = None; self.repaint(self._out(self.globe_box)); QtCore.QTimer.singleShot(110, self._shut) if self.straight else None
    def _ready(self, t):
        """Whether the window can be drawn on yet. It joins the page only when the page itself is next drawn, so ask for that, and wait."""
        try: seen = self.glass.isExposed()
        except (RuntimeError, AttributeError): self.glass = None; seen = False
        if seen: self.asked = t; OurWorld.missed = 0; return True
        if t-self.asked > WAIT: OurWorld.missed += 1; OurWorld.direct = OurWorld.missed < 3; self._shut_now(); self.beat.start(12)      # no window came: the slower way
        else: self.update(self._out(self.globe_box))
        return False
    def _shut_now(self): self.straight = False; self.glass is not None and self.glass.hide()
    def _step(self):
        t = time.perf_counter()
        if self.straight and self.seen is None and not self._ready(t): self._t = t; return
        self.seen = True
        if self.running is not None:
            dt = min(.12, t-self._t); self.running += dt/ROUND*24; self._t = t
            if self.running >= 24: self.stop(); return
            l = line(self.prayer, self.moment, self.shadow, 24); lon = min(l, key=lambda q: abs(q[0]-28))[1] if l else self.view.lon; d = (lon-self.view.lon+180) % 360-180; e = 1-math.exp(-dt*2.4); self.zoom = 1. if self.zoom < 1.004 else self.zoom**(1-e); self.view = View(self.view.lat+(24-self.view.lat)*e, self.view.lon+d*e)
            if t-self._told > .7:
                self._told = t; n = [o.key for _, o in self.reached()[0]]
                if n != self.shown: self.shown = n; self.card_pix = None; self.update(self._out(self.card_box))      # only the towns have changed: the 7" need not be drawn again
        elif self.glide:
            a, b, t0, secs = self.glide
            if t0 is None: t0 = t; self.glide = a, b, t0, secs
            k = min(1., (t-t0)/secs); s = k*k*(3-2*k); la, lo = place(along(a, b, s)); self.zoom = self.zooms[0]*(self.zooms[1]/self.zooms[0])**s; self.view = View(la, lo, self.view.roll*(1-s) if k < 1 else 0.)
            if k >= 1: self.glide = None
        elif self.drag is None and (abs(self.spun) > .5 or self.view.roll):
            dt = min(.1, t-self._t); self._t = t; e = math.exp(-dt*2.6); on = math.copysign(CRUISE/self.zoom, self.spun) if self.cruise and not self.calm() else 0.; roll = self.view.roll*math.exp(-dt*4.5); self.view = View(self.view.lat, self.view.lon-self.spun*dt, roll if abs(roll) > .15 else 0.); self.spun = on+(self.spun-on)*e
        elif self.drag is None: self.spun = 0.; self._rest(); return
        if self.drag is not None and self.running is None and self.shown == (self.view.lat, self.view.lon, self.view.roll, self.zoom): self.before = None; return      # a finger that rests
        if self.drag is not None: self.shown = self.view.lat, self.view.lon, self.view.roll, self.zoom
        if self.straight:
            if not Globe.get() or not Globe.get().show(self.glass, self._scene(self.glass.devicePixelRatio()), SIZES[self.level]): OurWorld.direct = False; self._shut_now(); self.beat.start(12); return
            z = time.perf_counter()
            if self.before is not None: self._pace(z-self.before)
            self.before = z
        else: self.still = None; self.repaint(self._out(self.globe_box)); self._pace(time.perf_counter()-t)
    def _pace(self, secs):
        """How long from one picture to the next. Too long: draw the earth less finely while it moves."""
        self.paces.append(secs)
        if len(self.paces) >= 9:
            if sorted(self.paces)[5] > .040 and OurWorld.level < len(SIZES)-1: OurWorld.level += 1
            self.paces = []
    def _ahead(self): self._crowd(); QtCore.QTimer.singleShot(60, self._choose_more)
    def _names(self):
        if self.mode == 'find' and self.towns.prepare(): QtCore.QTimer.singleShot(4, self._names)
    def _minute(self):
        """The night moves on, whoever is looking."""
        if self.isVisible() and self.running is None and self.drag is None and self.glide is None and not self.cruise: self.still = None; self.tell()
    def showEvent(self, e):
        super().showEvent(e); self.minute.start(); self.still = None; QtCore.QTimer.singleShot(700, self._ahead); self.rested.start()
        if not self.opened: self.opened = True; self.prayer = self.best()
        self.tell()
    def hideEvent(self, e):
        super().hideEvent(e); self.minute.stop(); self.rested.stop(); self.beat.stop(); self._shut_now(); self.running = None; self.glide = None; self._stand()
        if self.mode == 'main' and self.moved: self._to(self._between(self.me) if self.me else K, False)
    # ---- where things are ----
    @property
    def fit(self): f = min(self.width()/WIDE, self.height()/HIGH); return f, self.width()/f, self.height()/f
    def side(self, r): return QRectF(self.fit[1]-r.right(), r.y(), r.width(), r.height()) if self.rtl else r
    @property
    def globe_box(self): _, w, h = self.fit; return (QRectF(0, 0, w, h) if self.mode in ('places', 'place', 'makkah') else self.side(QRectF(0, 0, w-STRIP, h))) if self.beside else self.side(QRectF(0, 0, w-CARD[0]-54, h))
    @property
    def card_box(self): _, w, h = self.fit; return self.side(QRectF(w-20-SLIM[0], 24, SLIM[0], h-48)) if self.beside else self.side(QRectF(w-30-CARD[0], 24, CARD[0], h-48))
    @property
    def ball_at(self):
        """The middle of the earth, and how large it is. Beside a 7" it is larger than the page is high: its top and its foot are over the edge, and a finger brings them in."""
        _, w, h = self.fit
        if self.beside: return QPointF(w/2, h/2), min((w-2*STRIP)/2/1.07, h*.56)*.95*self.zoom
        b = self.globe_box; return b.center(), min((b.width()-56)/2, (b.height()-52)/2, 505.)*self.zoom
    def _out(self, r): f = self.fit[0]; return QRectF(r.x()*f, r.y()*f, r.width()*f, r.height()*f).toAlignedRect()
    def spot(self, v):
        """Where a place on the earth is on the page, and how near it is to us: below 0, it is round the back."""
        c, r = self.ball_at; x, y, z = self.view.see(v); return QPointF(c.x()+x*r, c.y()-y*r), z
    def resizeEvent(self, e): super().resizeEvent(e); self.still = None; self.card_pix = None; self.sizes = {}
    # ---- the picture ----
    def paintEvent(self, e):
        c = self.c = C[self.theme]; q = QtGui.QPainter(self); f, w, h = self.fit; r = QRectF(e.rect()); r = QRectF(r.x()/f, r.y()/f, r.width()/f, r.height()/f); q.fillRect(e.rect(), QColor(c['bg']))
        if r.intersects(self.globe_box):
            g = Globe.get()
            if self.still is None and g: d = self.devicePixelRatioF(); self.still = g.picture(self._scene(d), SIZES[self.level] if self.moving else 1.); self.still is not None and self.still.setDevicePixelRatio(d)
            if self.still is not None: q.drawImage(self._out(self.globe_box).topLeft(), self.still)
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.scale(f, f)
        if self.beside and self.mode in ('places', 'place', 'makkah'): self.card_spots = []; self.card_pix = None        # nothing is written there, and the earth has all the page
        elif r.intersects(self.card_box): self._card(q, c)
        q.end()
    def _dot(self, r, fill, edge, n=3.5):
        """A round mark, as something to lay on the picture."""
        def make(): k = self._k; s = math.ceil((2*r+n+4)*k); im = QtGui.QImage(s, s, QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.scale(k, k); o = s/k/2; q.setPen(QPen(QColor(edge), n)); q.setBrush(QColor(fill)); q.drawEllipse(QPointF(o, o), r, r); q.end(); return im
        return ('dot', r, fill, edge, n, self._k), make
    def _name(self, text, back, ink, px):
        """A name on a plate: (key, how to paint it, width, height)."""
        key = 'name', text, back, ink, px, self._k, self.face
        if key not in self.sizes:
            if len(self.sizes) > 300: self.sizes = {}
            self.sizes[key] = Pen(None, self.face, self.rtl).wide(text, px)+34, px*1.72
        w, h = self.sizes[key]
        def make(): k = self._k; im = QtGui.QImage(math.ceil((w+4)*k), math.ceil((h+4)*k), QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); q.scale(k, k); r = QRectF(2, 2, w, h); q.setPen(QPen(QColor(ink), 2.5)); q.setBrush(QColor(back)); q.drawRoundedRect(r, h/2, h/2); Pen(q, self.face, self.rtl).line(r.adjusted(12, 0, -12, 0), text, px, ink); q.end(); return im
        return key, make, w, h
    def _scene(self, dpr=1.):
        """Everything on the left of the page, and where it may be touched."""
        c = C[self.theme]; b = self.globe_box; o, R = self.ball_at; out = self._out(b); k = self._k = self.fit[0]*dpr; ox, oy = b.x(), b.y(); X, Y = o.x()-ox, o.y()-oy; v = self.view; S = Scene(round(out.width()*dpr), round(out.height()*dpr), X*k, Y*k, R*k, v.lat, v.lon, over(self.moment), self.theme, c['bg'], MARGIN, v.roll); w = self.words; labels = []; put_at = []; inside = lambda a: 8 < a[0] < b.width()-8 and 8 < a[1] < b.height()-8; alone = lambda a, d: all(math.hypot(a[0]-x, a[1]-y) > d+r for x, y, r in put_at); main = self.mode in ('main', 'find'); self.globe_spots = spots = []
        if self.theme not in ('colour', 'night') and self.zoom < 1.7: r0 = R/self.zoom*k; S.sprites.append((('rim', round(r0), self.theme), lambda: self._rim(r0, c['line']), S.x, S.y, self.zoom))
        if b.width() < self.fit[1]-1 and (R > b.width()-X if not self.rtl else R > X): S.sprites.append((('fade', round(b.height()*k), self.theme, self.rtl), lambda: self._fade(b.height()*k, c['bg']), (33 if self.rtl else b.width()-33)*k, b.height()/2*k))
        def see(p): x, y, z = v.see(p); return X+x*R, Y-y*R, z
        def put(a, key_make): S.sprites.append((*key_make, a[0]*k, a[1]*k))
        def ways(key, l, wide, colour, edge, over_, dash=None): S.lines.append((key, l, wide*k, rgb(colour), rgb(edge), over_*k, dash))
        small = self._dot(6, c['go'], c['casing'], 1.5)
        for p in self.others:
            a = see(p)
            if a[2] > .05 and inside(a): put(a, small)
        if self.all_ways:
            ways(('everyone', len(self._crowd())), [[along(t.v, K, i/16) for i in range(17)] for t in self._crowd()] if ('everyone', len(self._crowd())) not in Globe.one.lines else (), 2.5, c['way'], c['casing'], 4)
            d = self._dot(6.5, c['way'], c['casing'], 2)
            for t in self._crowd():
                a = see(t.v)
                if a[2] > .03: put(a, d)
        elif main: m = self.moment; ways(('begins', self.prayer, self.shadow, m.day, round((m.hour+m.minute/60+m.second/3600)*60, 1 if self.running else 0)), [[vector(*x) for x in line(self.prayer, m, self.shadow)]], 6, c['gold_line'], c['gold_edge'], 5)
        t = self.town if self.mode in ('town', 'who') else self.me if self.running is None and not self.all_ways else None
        if t: ways(('way', t.key), [[along(t.v, K, i/40) for i in range(41)]], 7, c['way'], c['casing'], 5, (.026, .038))
        def dot(p, r, fill, edge, what, text=None, plate=None, ink=None, px=25):
            a = see(p)
            if a[2] < .06 or not inside(a): return
            put(a, self._dot(r, fill, edge)); put_at.append((a[0], a[1], r)); spots.append((QRectF(ox+a[0]-34, oy+a[1]-34, 68, 68), what)); labels.append((a[0], a[1], r, self._name(text, plate, ink, px), what))
        a = see(K)
        if a[2] > .05 and inside(a): put(a, (('kaaba', k), self._badge)); put_at.append((a[0], a[1], 34)); spots.append((QRectF(ox+a[0]-40, oy+a[1]-40, 80, 80), ('makkah',))); labels.append((a[0], a[1], 34, self._name(w['makkah'], c['plate'], c['on_plate'], 25), ('makkah',)))
        if self.me and self.running is None: dot(self.me.v, 12, c['way'], c['casing'], ('you',), w['you'], c['plate'], c['on_plate'])
        if self.mode in ('town', 'who') and self.town and self.town is not self.me: dot(self.town.v, 13, c['way'], c['casing'], ('town', self.town), self.town.name, c['go'], c['goon'], 28)
        if main and not self.all_ways:
            for _, t in self.reached()[0]: dot(t.v, 11, c['gold_line'], c['gold_edge'], ('town', t), t.name, c['gold_line'], c['gold_ink'], 24)
        if self.running is None:
            for who, t in self.family:
                if t is not self.town: dot(t.v, 10, c['plate'], c['on_plate'], ('town', t), w['whos'][who], c['plate'], c['on_plate'], 22)
        if self.running is None and not self.all_ways and self.mode in ('main', 'places', 'place', 'town'):
            for p in self.places:                                                # the places to visit: a small mosque on each, and its name when there is room for names
                a = see(p['v']); it = p is self.place; names = it or self.mode == 'places' or self.zoom > 1.35
                if p['key'] == 'makkah' or a[2] < .06 or not inside(a) or not (it or self.mode == 'places' or alone(a, 22)): continue
                put(a, (('mosque', it, k, self.theme), lambda it=it: self._little_mosque(it))); put_at.append((a[0], a[1], 24 if it else 18)); spots.append((QRectF(ox+a[0]-24, oy+a[1]-24, 48, 48), ('place', p['key'])))
                if names: labels.append((a[0], a[1], 24 if it else 18, self._name(p['town'], c['go'] if it else c['plate'], c['goon'] if it else c['on_plate'], 26 if it else 23), ('place', p['key'])))
            for near, t in self.more if self.mode in ('main', 'town') else ():
                if near > self.zoom: break
                a = see(t.v)
                if a[2] > .2 and inside(a) and alone(a, 26): put(a, self._dot(6.5, c['plate'], c['on_plate'], 2)); put_at.append((a[0], a[1], 7)); spots.append((QRectF(ox+a[0]-30, oy+a[1]-30, 60, 60), ('town', t))); labels.append((a[0], a[1], 7, self._name(t.name, c['paper'], c['ink'], 20), ('town', t)))
        n = self._name(w['turn'], c['plate'], c['on_plate'], 25) if not self.turned and self.mode == 'main' and self.zoom < 1.1 else None; at = (b.width()-n[2]/2-3 if self.rtl else n[2]/2+3) if n and self.beside else X; self._labels(S, labels, b.width(), b.height(), ox, oy, [(at-n[2]/2-6, b.height()-35-n[3]/2-4, at+n[2]/2+6, b.height())] if n else [])      # beside the large earth, not on it
        if n: S.sprites.append((n[0], n[1], at*k, (b.height()-35)*k))
        if n and self.beside and not self.pinched: n = self._name(w['pinch'], c['plate'], c['on_plate'], 25); S.sprites.append((n[0], n[1], (b.width()-n[2]/2-3 if self.rtl else n[2]/2+3)*k, (b.height()-85)*k))
        return S
    def _rim(self, r, ink): s = math.ceil(2*r+8); im = QtGui.QImage(s, s, QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.setPen(QPen(QColor(ink), 3*self._k)); q.drawEllipse(QPointF(s/2, s/2), r, r); q.end(); return im
    def _badge(self): k = self._k; s = math.ceil(76*k); im = QtGui.QImage(s, s, QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.scale(k, k); badge_kaaba(q, QPointF(s/k/2, s/k/2), 34); q.end(); return im
    def _fade(self, h, back):
        """Where the large earth runs under the card beside it, it melts into the page."""
        w = round(66*self._k); im = QtGui.QImage(w, round(h), QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); g = QtGui.QLinearGradient(w if self.rtl else 0, 0, 0 if self.rtl else w, 0); a, b = QColor(back), QColor(back); a.setAlpha(0); g.setColorAt(0, a); g.setColorAt(1, b); q.fillRect(im.rect(), g); q.end(); return im
    def _little_mosque(self, it):
        k = self._k; r = 24 if it else 18; s = math.ceil((2*r+8)*k); im = QtGui.QImage(s, s, QtGui.QImage.Format.Format_ARGB32_Premultiplied); im.fill(0); q = QtGui.QPainter(im); q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing); q.scale(k, k); badge_mosque(q, QPointF(s/k/2, s/k/2), r, self.c if hasattr(self, 'c') else C[self.theme], it); q.end(); return im
    def _labels(self, S, labels, W, H, ox, oy, full=()):
        """Each name beside its dot, on whichever side there is room. full: where something else is written."""
        taken = [(x-r-3, y-r-3, x+r+3, y+r+3) for x, y, r, *_ in labels]+list(full); k = self._k
        for i, (x, y, r, (key, make, w, h), what) in enumerate(labels):
            best = None; up = (x-w/2, y-r-h-7), (x-w/2, y+r+7)
            for a, b in (*(up[::-1] if what == ('makkah',) else up), (x+r+8, y-h/2), (x-r-8-w, y-h/2), (x+r*.6, y-r-h-4), (x+r*.6, y+r+4), (x-w-r*.6, y-r-h-4), (x-w-r*.6, y+r+4)):
                a = max(6., min(W-6-w, a)); b = max(6., min(H-6-h, b)); hid = 0.
                for j, (l, t, m, n) in enumerate(taken):
                    if j != i:
                        p = min(m, a+w)-max(l, a)
                        if p > 0:
                            q = min(n, b+h)-max(t, b)
                            if q > 0: hid += p*q
                if best is None or hid < best[0]-1: best = hid, a, b
                if not hid: break
            _, a, b = best; taken.append((a, b, a+w, b+h)); S.sprites.append((key, make, (a+w/2)*k, (b+h/2)*k)); self.globe_spots.append((QRectF(ox+a-4, oy+b-6, w+8, h+12), what))
    def _crowd(self):
        """Towns from all over, for the picture of everybody facing one place."""
        if not getattr(self, '_many', None):
            self._many = []; far, near = math.cos(.12), math.cos(.21); x, y, z = K
            for t in sorted(self.towns.all, key=lambda t: (0 if t.code in MOST else 1 if t.code in MANY else 2, t.rank)):
                a, b, c = t.v
                if a*x+b*y+c*z < far and all(a*o.v[0]+b*o.v[1]+c*o.v[2] < near for o in self._many): self._many.append(t)
                if len(self._many) >= 40: break
        return self._many
    def _choose_more(self):
        """The towns that are named when you come close, biggest first and never crowded: [(how near, town)], the ones seen from furthest away first. A few at a time, so that nothing waits for it."""
        if self._choosing is None:
            def choose():
                taken = [p['v'] for p in self.places]+[K]; out = []; top = self.towns.all[:2600]
                for near, apart in STEPS:
                    c = math.cos(apart); d = math.cos(.045)
                    for i, t in enumerate(top):
                        if i % 40 == 39: yield
                        a, b, e = t.v
                        if all(a*o[0]+b*o[1]+e*o[2] < (d if j < len(self.places)+1 else c) for j, o in enumerate(taken)): taken.append(t.v); out.append((near, t))
                self.more = out; self.still = None; self.update()
            self._choosing = choose()
        try: next(self._choosing); QtCore.QTimer.singleShot(8, self._choose_more)
        except StopIteration: pass
    # ---- the card ----
    def _card(self, q, c):
        b = self.card_box; d = self.fit[0]*self.devicePixelRatioF(); size = SLIM if self.beside else CARD
        if getattr(self, 'card_pix', None) is None:
            im = QtGui.QPixmap(max(1, round(b.width()*d)), max(1, round(b.height()*d))); im.fill(QColor(c['bg'])); g = QtGui.QPainter(im); g.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing); g.scale(d, d); k = min(b.width()/size[0], b.height()/size[1]); g.translate((b.width()-size[0]*k)/2, (b.height()-size[1]*k)/2); g.scale(k, k)
            s = Sheet(g, self, c, size[0])
            if self.beside: s.slim(size[1])
            else: g.setPen(QPen(QColor(c['gold']), 3)); g.setBrush(QColor(c['paper'])); g.drawRoundedRect(QRectF(1.5, 1.5, size[0]-3, size[1]-3), 22, 22); s.big()
            g.end(); self.card_pix = im; ox, oy = b.x()+(b.width()-size[0]*k)/2, b.y()+(b.height()-size[1]*k)/2; self.card_spots = [(QRectF(ox+r.x()*k, oy+r.y()*k, r.width()*k, r.height()*k), x) for r, x in s.spots]
        f = self.fit[0]; q.save(); q.resetTransform(); self.card_pix.setDevicePixelRatio(self.devicePixelRatioF()); q.drawPixmap(QPointF(round(b.x()*f), round(b.y()*f)), self.card_pix); q.restore()
    # ---- touch ----
    def _p(self, e): f = self.fit[0]; p = e.position(); return QPointF(p.x()/f, p.y()/f)
    def hit(self, p):
        for l in (self.card_spots, self.globe_spots):
            for r, w in reversed(l):
                if r.contains(p): return w
    TOUCH = QtCore.QEvent.Type.TouchBegin, QtCore.QEvent.Type.TouchUpdate, QtCore.QEvent.Type.TouchEnd, QtCore.QEvent.Type.TouchCancel
    one_finger = False                  # touches came in a way that is not understood: leave them to Qt, which makes a mouse of the first finger
    def event(self, e):
        if e.type() in self.TOUCH and not self.one_finger:
            try: self._touch(e); e.accept(); return True
            except Exception as why: OurWorld.one_finger = True; self._stand(); self.held = None; print(f'our world: one finger only, {why!r}', file=sys.stderr); e.ignore(); return True
        return super().event(e)
    def _touch(self, e):
        """Fingers. One turns the earth, two bring it nearer and tilt it."""
        if e.type() == QtCore.QEvent.Type.TouchCancel: self._pinched(); self._stand(); self.held = None; return
        f = self.fit[0]; at = lambda p: (lambda q: QPointF(q.x()/f, q.y()/f))(self.mapFromGlobal(p.globalPosition())); all_ = list(e.points()); on = [at(p) for p in all_ if 'Released' not in p.state().name]
        if e.type() == QtCore.QEvent.Type.TouchBegin and on: self._down(on[0])
        if len(on) > 1: self._two(on[0], on[1])
        elif self.pinch is not None: self._pinched(on[0] if on else None)
        elif on: self._move(on[0])
        elif all_: self._up(at(all_[0]))
    def _two(self, a, b):
        """Two fingers, where they are now. What is between them stays between them."""
        c, r = self.ball_at; m = QPointF((a.x()+b.x())/2, (a.y()+b.y())/2); far = max(40., math.hypot(a.x()-b.x(), a.y()-b.y())); way = math.degrees(math.atan2(a.y()-b.y(), b.x()-a.x())); t = time.perf_counter()
        if self.pinch is None:
            if not self.globe_box.contains(m): return
            if self.running is not None: self.running = None; self.tell()
            self._touched(); self.pinch = far, way, self.zoom, self.view.roll, self.view.under((m.x()-c.x())/r, (c.y()-m.y())/r); self.held = None; self.glide = None; self.spun = 0.; self.moved = True; self.turned = True; self.pinched = True; self.shown = None; self.drag = [m, m, t, True]; self._set_off(); return
        d0, w0, z0, r0, spot = self.pinch; self.zoom = max(1., min(CLOSEST, z0*far/d0)); turn = (way-w0+180) % 360-180; roll = r0+math.copysign(max(0., abs(turn)-LEVEL), turn); v = self.view = View(self.view.lat, self.view.lon, (roll+180) % 360-180); r = self.ball_at[1]; self.drag = [m, m, t, True]
        for _ in range(4) if spot else ():
            g = v.under((m.x()-c.x())/r, (c.y()-m.y())/r)
            if g is None: break
            v = self.view = View(max(-88., min(88., v.lat+spot[0]-g[0])), v.lon+(spot[1]-g[1]+180) % 360-180, v.roll)
    def _pinched(self, left=None):
        """The fingers, or one of them, have gone."""
        if self.pinch is None: return
        self.pinch = None; self.spun = 0.; t = self._t = time.perf_counter(); self.drag = [left, left, t, True] if left is not None else None; self.zoom = 1. if self.zoom < 1.05 else self.zoom; self.rested.start()
    def mousePressEvent(self, e): self._down(self._p(e))
    def mouseMoveEvent(self, e): self._move(self._p(e))
    def mouseReleaseEvent(self, e): self._up(self._p(e))
    def wheelEvent(self, e):
        z = max(1., min(CLOSEST, self.zoom*1.0012**e.angleDelta().y()))
        if z != self.zoom and self.running is None: self._touched(); self.glide = None; self.zoom = z; self.moved = True; self.still = None; self.update()
        e.accept()
    def _down(self, p):
        self._touched(); self.held = self.hit(p); c, r = self.ball_at
        if self.globe_box.contains(p) and math.hypot(p.x()-c.x(), p.y()-c.y()) < r*1.08: self.drag = [p, p, time.perf_counter(), False]; self.glide = None; self.spun = 0.
    def _move(self, p):
        if self.drag is None: return
        a, b, t0, moved = self.drag
        if not moved and math.hypot(p.x()-a.x(), p.y()-a.y()) < 14: return
        if not moved:
            if self.running is not None: self.running = None; self.tell()
            self.turned = True; self.moved = True; self.shown = None; self._set_off()
        v = self.view; _, r = self.ball_at; t = time.perf_counter(); x, y = p.x()-b.x(), p.y()-b.y(); dx, dy = x*v.p-y*v.q, y*v.p+x*v.q; k = 180/math.pi/r/max(.45, math.cos(math.radians(v.lat))); self.view = View(max(-88., min(88., v.lat+dy*180/math.pi/r)), v.lon-dx*k, v.roll); dt = max(.004, t-t0); self.spun = .5*self.spun+.5*dx*k/dt; self.drag = [a, p, t, True]
    def _up(self, p):
        d, self.drag = self.drag, None; h, self.held = self.held, None; self.rested.start()
        if d and d[3]:
            if time.perf_counter()-d[2] > .09: self.spun = 0.
            self.spun = max(-160., min(160., self.spun)); self.cruise = abs(self.spun) > 45/self.zoom; self._t = time.perf_counter(); return
        n = self.hit(p)
        if self.running is not None and (d or n == ('watch',)): self.stop(); return
        if n and n == h: self.do(n); return
        if d and n is None:
            c, r = self.ball_at; g = self.view.under((p.x()-c.x())/r, (c.y()-p.y())/r); t = self.towns.at(*g) if g else None
            if t: self.pick(t)
