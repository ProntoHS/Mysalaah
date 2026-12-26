"""The whole of wu'du, in order: the eight steps, the tap, the three ways of doing it, and the end. No Qt and no screen.

learn: each step is shown first, then you do it.   own: you say what comes next.   basin: it is shown while you make wu'du yourself, and moves on by itself.
tell(what, *more) is called when something happens: 'news' (draw the 7" again), 'sound' name, 'washed' step count, 'finished'.
"""
import math, os, random
from .parts import Skin, ease
from .steps import NECK, Rub, Scoop, Wipe
NAMES = ('hands', 'mouth', 'nose', 'face', 'arms', 'head', 'ears', 'feet')
PLACE = (0., 2.75, 8.2), (0., .84, 0.), 2.42                    # where you stand, what you look at, and half the height that you see
BOY = (.5, 2.45, 8.6), (.85, .86, 0.), 2.42
SECONDS = dict(hands=30, mouth=18, nose=25, face=30, arms=42, head=11, ears=12, feet=42)      # at the basin
DEMO = dict(hands=5., arms=6., feet=6., ears=5., face=10.)      # how long a step is shown before it is yours. The others are shown once through
PACES = (1.5, 1., .7)

class Course:
    def __init__(self, data, tell=lambda *a: None):
        self.tell = tell; self.skins = {n: Skin(os.path.join(data, n+'.bin')) for n in ('arm', 'foot', 'head')}; k = self.skins
        for s in k.values():
            for u in s.uses: s.use(u)
        self.showing = None; self.water = False; self.flow = 0.; c = self
        self.steps = dict(
            hands=Rub(c, 'hands', 'arm', 'hand', (2.95, .02, 0.), ((0., 2.7, 8.), (.1, .76, 0.), 2.0), wrap=True),
            mouth=Scoop(c, 'mouth', BOY), nose=Scoop(c, 'nose', BOY), face=Scoop(c, 'face', BOY),
            arms=Rub(c, 'arms', 'arm', 'arm', (1.70, 0., 0.), PLACE, wrap=True),
            head=Wipe(c, 'head', (BOY, ((1.5, 5.0, 8.2), (1.95, 1.42, 0.), 1.95))),
            ears=Rub(c, 'ears', 'head', 'ears', NECK, ((0., 1.5, 7.), (0., .72, 0.), .74), sides=1, times=1, brush=(.22, .22), first=(-.60, 0.), speed=1.1, focus=((.10, 1.24, .72), (-.36, .80, 0.)), water=False),
            feet=Rub(c, 'feet', 'foot', 'foot', (.62, .32, -.55), ((0., 3.0, 8.2), (0., .60, 0.), 2.2), brush=(.32, .46), first=(0., .30)))
        self.auto_next = True; self.pace = 1; self.menu()
    # ---- where we are ----
    def menu(self): self.mode = None; self.phase = 'menu'; self._reset()
    def _reset(self):
        self.water = False; self.flow = 0.; self.at = 0; self.over = set(); self.showing = None; self.yours = 0.; self.t = 0.; self.move = 0.; self.said = None; self.said_for = 0.; self.missed = 0; self.shown = False; self.step = self.steps[NAMES[0]]
        for s in self.skins.values(): s.clear()
        self.order = list(range(8)); random.Random().shuffle(self.order)
    def play(self, mode, only=None):
        """only: names of the steps to do, for trying one by itself."""
        self.mode = mode; self._reset(); self.names = [n for n in NAMES if not only or n in only]
        if mode == 'own': self.phase = 'choose'
        else: self.begin(0)
        self.news()
    def begin(self, i):
        self.at = i; self.step = self.steps[self.names[i]]; self.step.start(); self.phase = 'play'; self.move = -1.; self.t = 0.; self.said = None; self.shown = False; self.yours = 0.; self.missed = 0; self.showing = {'learn': 'demo', 'basin': 'basin'}.get(self.mode); self._out(); self.news()
    def _out(self): m = self.move; self.step.out = 7.5*ease(-m) if m < 0 else 7.5*ease(m) if m > 0 else 0.
    def news(self): self.tell('news')
    def sound(self, name): self.tell('sound', name)
    def did(self):
        """A step has been done once."""
        if self.showing in (None, 'basin'): self.tell('washed', self.name, self.step.count)
        if self.showing is None: self.sound('done')
        self.news()
    @property
    def name(self): return self.names[self.at] if self.mode else NAMES[0]
    @property
    def needs_tap(self):
        """The tap should be turned now: 'open', 'shut', or None."""
        if self.phase == 'shut': return 'shut'
        if self.phase != 'play' or self.move < 0: return None
        if self.step.phase == 'shut': return 'shut'
        return 'open' if self.step.water and not self.water and self.step.phase not in ('back', 'forward', 'rest', 'done') else None
    @property
    def cam(self):
        s = self.step
        return PLACE if self.phase in ('menu', 'choose', 'shut', 'end') else s.cam_wet if isinstance(s, Wipe) and s.phase in ('fill', 'shut') else s.cam
    # ---- what you can do ----
    def tap(self):
        """The tap was turned by hand."""
        if self.phase == 'shut': self.water = False; self._end(); return True
        if self.phase != 'play' or self.move != 0 or not (self.step.water and self.step.phase not in ('back', 'forward')): return False
        self.water = not self.water; self.step.idle = 0.; self.news(); return True
    def choose(self, i):
        """On my own: is this the step that comes next? i: its place among the eight."""
        if self.phase != 'choose': return None
        if i == NAMES.index(self.names[len(self.over)]): self.begin(len(self.over)); return True
        if i in self.over: return None
        self.missed += 1; self.say('not_yet' if self.missed == 1 else 'first'); self.news(); return False
    def say(self, line, secs=5.): self.said = line; self.said_for = secs
    def show(self):
        """'Show me': once through by itself, and then it is yours again."""
        if self.phase == 'play' and self.showing is None and self.move == 0 and self.step.phase not in ('rest', 'done'): self.kept = self.step.count, self.step.side; self._fresh(); self.showing = 'full'; self.t = 0.; self.news()
    kept = 0, 0
    def _fresh(self):
        """Back to the beginning of the wash we are in."""
        s = self.step; n, side = self.kept; s.start(); s.count, s.side = n, side
        if n % s.times and isinstance(s, Rub): s.skin.dry(105)
    def touched(self):
        """Any touch ends 'Show me'."""
        if self.showing in ('demo', 'full'): self._shown(); return True
        return False
    def _shown(self):
        if self.showing == 'demo': self.kept = 0, 0
        self.showing = None; self._fresh(); self.shown = True; self.water = self.step.water or self.water; self.yours = 3.; self.news()
    def again(self):
        """This step from its beginning."""
        if self.phase == 'play': self.begin(self.at)
        elif self.phase in ('end', 'shut'): self.play(self.mode)
    def next(self):
        """The ring, or Next. At the basin, and when you learn, it goes on to the next step."""
        if self.phase == 'play' and self.mode in ('basin', 'learn'): self.over.add(NAMES.index(self.name)); self._leave()
        elif self.phase == 'shut': self.tap()
    def back(self):
        if self.phase == 'play' and self.mode in ('basin', 'learn'): i = max(0, self.at-1); self.over -= {NAMES.index(n) for n in self.names[i:]}; self.begin(i)
        elif self.phase in ('end', 'shut') and self.mode != 'own': i = len(self.names)-1; self.over.discard(NAMES.index(self.names[i])); self.begin(i)
    # ---- time ----
    def update(self, dt):
        self.flow = max(0., min(1., self.flow+(dt*2.2 if self.water else -dt*3))); self.yours = max(0., self.yours-dt); s = self.step
        if self.said: self.said_for -= dt; self.said = self.said if self.said_for > 0 else None
        if self.phase == 'choose':
            self.t += dt
            if self.t > 5 and self.water: self.water = False                     # nobody is washing
        if self.phase != 'play': return
        if self.move < 0: self.move = min(0., self.move+dt/.7); self._out(); s.step(0.); return
        if self.move > 0: self.move += dt/.55; self._out(); s.step(dt); self.move >= 1 and self._left(); return
        self.t += dt
        if self.showing: self._auto(dt)
        elif self.mode != 'own' or True: s.ring = None
        s.step(dt)
        if self.showing in ('demo', 'full') and (s.count > (0 if self.showing == 'demo' else self.kept[0]) and s.phase in ('rest', 'done') or self.showing == 'demo' and self.t > DEMO.get(self.name, 99)): self._shown()
        elif s.done and self.showing != 'basin' or s.done and self.auto_next and self.t >= self.seconds*.98: self.over.add(NAMES.index(self.name)); self._leave()
        elif s.done and self.showing == 'basin' and not self.auto_next: self.t = 0.; s.start()              # it goes round until you say Next
    @property
    def seconds(self): return SECONDS[self.name]*PACES[self.pace]
    def _auto(self, dt):
        s = self.step
        if s.water and not self.water and s.phase in ('rub', 'fill') and self.t > .5: self.water = True; self.news()
        if self.showing == 'basin':
            n = s.sides*s.times; due = self.t/self.seconds*n
            if s.count > due and s.phase != 'rest' and isinstance(s, Rub): s.ring = None; return                 # it waits: this wash was quicker than people are
            if due > s.count+.86 and n > 1 and isinstance(s, Rub) and s.phase == 'rub' and s.away is None: s.finish()
        s.auto(dt, 1.7 if self.showing == 'basin' and self.name != 'ears' else 1.25 if self.name in ('arms', 'feet', 'hands') else 1.)
    def _leave(self): self.move = 1e-6; self.showing = None; self.news()
    def _left(self):
        last = self.at+1 >= len(self.names); self.move = 0.; self.step.out = 9.
        if last: self.phase = 'shut' if self.water else 'end'; self.phase == 'end' and self._end(); (self.mode == 'basin' and self.water) and self.tap()
        elif self.mode == 'own': self.phase = 'choose'; self.t = 0.; self.missed = 0
        else: self.begin(self.at+1)
        self.news()
    def _end(self): self.phase = 'end'; self.sound('done'); self.tell('finished'); self.news()
    def words(self):
        """Which line to show on the big screen."""
        if self.phase == 'menu': return 'choose_way'
        if self.phase == 'choose': return self.said or 'what_next'
        if self.phase == 'end': return ''
        n = self.needs_tap
        if n and not self.showing: return 'shut_head' if n == 'shut' and self.phase == 'play' else n
        if self.move: return 'good' if self.move > 0 else ''
        if self.showing == 'basin': return 'b_'+self.name
        if self.showing: return 'showing'
        if self.yours: return 'yours'
        return self.step.words()
