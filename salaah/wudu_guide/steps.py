"""The eight steps, each with its own way of washing: Rub (hands, arms, ears, feet), Scoop (mouth, nose, face) and Wipe (head). No Qt and no screen.

You are at +z, up is +y, and the water falls at x 0. Every step has: phase, count (how many times are done), times, side, words(), step(dt), press/drag/lift
for a finger, auto(dt) for 'Show me', and draw(), a list of what is to be seen. A finger comes as the line of sight through it: from the eye, in a direction.
"""
import math
from .parts import back, cross, dot, ease, mix, put, turn, unit
UP = 1.36                                                       # the mouth of the tap
LEG = ((0, .9, 0), (-.80, 0, 0), (0, 0, .80))                        # a sleeve stood on end, for the trouser leg

def on_plane(eye, d, z=0.):
    """Where a line of sight goes through the upright plane at z."""
    t = (z-eye[2])/d[2]; return eye[0]+d[0]*t, eye[1]+d[1]*t
def times(m, n): return tuple(put(m, (0, 0, 0), c) for c in n)
def item(mesh, m, o, skin=None, glow=0., flip=False): return dict(mesh=mesh, m=m, o=o, skin=skin, glow=glow, flip=flip)

class Step:
    water = True                        # it needs the tap to be on
    kind = 'rub'; sides = 1; times = 3; brush = .30, .44; still = False
    def __init__(self, course, name): self.course = course; self.name = name; self.out = 0.; self.start()
    def start(self): self.count = 0; self.side = 0; self.phase = 'rub'; self.idle = 0.; self.clock = 0.; self.ring = None; self.rubbing = 0.; self.at = (0, 0, 0); self.wait = 0.
    @property
    def done(self): return self.phase == 'done'
    @property
    def time(self): return min(self.times, self.count-self.side*self.times+1)
    @property
    def flowing(self): return self.course.flow > .9
    def press(self, k, eye, d): pass
    def drag(self, k, eye, d, by): pass
    def lift(self, k): pass
    def turned(self): pass
    def land(self): return None         # where the falling water meets something: (top, bottom, z), or None
    def drip(self, rnd): return None    # a place for a drop to fall from

class Rub(Step):
    """Rub the water on with a finger. What is turned away comes round by itself."""
    def __init__(self, course, name, shape, use, origin, cam, sides=2, times=3, brush=(.30, .44), wrap=False, first=(0., .35), speed=3.6, focus=None, water=True):
        self.skin = course.skins[shape]; self.shape = shape; self.use = use; self.origin = origin; self.cam = cam; self.sides = sides; self.times = times; self.brush = brush; self.wrap = wrap; self.first = first; self.speed = speed; self.focus = focus; self.water = water; self.fingers = {}; super().__init__(course, name)
    def start(self): super().start(); self.skin.use(self.use); self.yaw, self.roll = self.first; self.goal = None; self.away = None; self.slide = 0.; self.fingers = {}; self.auto_at = None; self.pause = 0.
    # ---- where it is ----
    @property
    def left(self): return self.side == 1
    def place(self):
        m = turn(self.yaw, self.roll, self.skin.lean, self.left)
        if self.focus: f, to = self.focus; k = ease((-self.yaw-.9)/1.34); f = f[0], f[1], f[2]*(1-2*k); to = to[0]*(1-2*k), to[1], to[2]; o = put(m, (0, 0, 0), f); return m, (to[0]-o[0]+self.out, to[1]-o[1], to[2]-o[2])
        x, y, z = self.origin; x += self.out+self.slide; return m, (-x if self.left else x, y+.012*math.sin(self.clock*1.3), z)
    def touch(self, eye, d):
        """The skin under a finger: (place, which way it faces), or None. A finger just beside it still touches its edge."""
        m, o = self.place(); e = back(m, o, eye); r = self.skin.find(e, back(m, (0, 0, 0), d))
        if r or not self.wrap: return r or self.skin.find(e, back(m, (0, 0, 0), d), .035)
        t = -eye[2]/d[2]; h = eye[1]+d[1]*t
        for k in (.75, .5) if abs(h) < .85 else ():
            r = self.skin.find(e, back(m, (0, 0, 0), unit((d[0]*t, h*k-eye[1], -eye[2]))))
            if r: return r
    # ---- fingers ----
    def press(self, k, eye, d):
        hit = self.phase == 'rub' and self.away is None and self.touch(eye, d); x, y = on_plane(eye, d); m, o = self.place(); near = abs(y-o[1]) < .85 if self.wrap else math.hypot(x-o[0], y-o[1]) < 1.6
        self.fingers[k] = 'rub' if hit else 'beside' if near else 'turn'
        if hit: self.wet(hit)
    def drag(self, k, eye, d, by):
        """by: how far the finger has gone, in the room. True if there may be more to do between here and where it was."""
        a = self.fingers.get(k)
        if a == 'turn' and self.away is None and self.phase == 'rub':
            if self.wrap: self.roll -= by[1]/.62
            else: P = [p[0] for p in self.skin.poses]; self.yaw = max(min(P), min(max(P), self.yaw+by[0]*.9*(-1 if self.left else 1)))
            self.goal = None; self.wait = -1.2
        elif a in ('rub', 'beside') and self.phase == 'rub' and self.away is None:
            hit = self.touch(eye, d)
            if hit: self.fingers[k] = 'rub'; self.wet(hit)
    def lift(self, k): self.fingers.pop(k, None)
    def wet(self, hit):
        if self.water and not self.flowing: return
        self.skin.rub(*hit, self.brush[self.time > 1], -.60 if self.shape == 'arm' and hit[0][0] < -2.7 else -.35) and self._news(); self.at = hit[0]; self.rubbing = min(1.3, self.rubbing+.35)
        if self.skin.washed: self.finish()
    def _news(self): self.idle = 0.                               # somewhere new is wet. Rubbing where it is wet already does not count, so that what is dry comes round
    def finish(self): self.skin.fill(); self.count += 1; self.phase = 'rest'; self.pause = 1.5; self.sides*self.times > 1 and self.course.did(); self.course.news()
    def turned(self):
        """The Turn button."""
        s = self.skin; self.wait = 0.
        if self.wrap: self.goal = self.yaw, (self.roll if self.goal is None else self.goal[1])+1.35
        else: P = s.poses; self.goal = P[(s.pose(*(self.goal or (self.yaw, self.roll)))+1) % len(P)]
    # ---- time ----
    def step(self, dt):
        s = self.skin; self.clock += dt; self.idle += dt; self.rubbing = max(0., self.rubbing-dt*2.2)
        if self.phase == 'rub' and self.away is None and (self.flowing or not self.water) and self.goal is None:      # it turns to show what is still dry
            p = s.pose(self.yaw, self.roll); d = s.dryness(p); ok = d < (.16 if self.idle < 3 else .30)
            if ok: q = s.driest(self.yaw, self.roll); ok = q != p and (s.dryness(q) > d*1.4+.02 or self.idle > 2.5 and s.left[q] > s.left[p]*1.1)
            self.wait = self.wait+dt if ok else min(self.wait, 0.)
            if self.wait > .3: self.goal = s.poses[q]; self.wait = 0.
        if self.goal is not None:
            a = self.goal[0]-self.yaw; b = self.goal[1]-self.roll; b = math.remainder(b, 2*math.pi) if self.wrap and abs(b) > math.pi else b; r = max(abs(a), abs(b)); v = min(1., dt*max(.5, min(2.6, r*3.2))/max(r, 1e-6)); self.yaw += a*v; self.roll += b*v
            if r*(1-v) < .01: self.goal = None
        if self.phase == 'rest':
            self.pause -= dt
            if self.pause <= 0: self.after()
        if self.away is not None:                                # one goes, the other comes
            b = self.away; self.away += dt/.75; self.slide = 6.*ease(self.away) if self.away < 1 else 6.*(1-ease(self.away-1))
            if b < 1 <= self.away: self.side = 1; self.yaw, self.roll = self.first; self.goal = None; s.dry(); self.course.news()
            if self.away >= 2: self.away = None; self.slide = 0.
    def after(self):
        """The moment after a wash is over."""
        if self.count >= self.sides*self.times: self.phase = 'done'; return
        self.phase = 'rub'; self.idle = 0.; self.auto_at = None
        if self.count % self.times: self.skin.dry(105)
        else: self.away = 0.; self.fingers = {}
        self.course.news()
    @property
    def glow(self):
        """How strongly the dry places show, 0 to 1: not until most of it is washed, or after a wait."""
        if self.phase != 'rub' or self.water and not self.flowing or self.course.showing: return 0.
        s = self.skin.share; return 0. if s < .35 else min(1., max(0., (s-.70)/.15, (self.idle-2.5)/1.5))
    def words(self):
        n = self.name
        if self.phase in ('rest', 'done'): return 'good' if self.count % self.times or self.sides == 1 else n+'_half' if self.count == self.times else 'good'
        s = self.skin.shares()
        if self.glow > .5: return f'{n}_dry{s.index(min(s))}'
        return n+'_do' if self.time == 1 else 'more'
    # ---- 'Show me' ----
    def auto(self, dt, fast=1.):
        s = self.skin; self.ring = None
        if self.phase != 'rub' or self.away is not None or self.goal is not None or self.water and not self.flowing: return
        p = s.pose(self.yaw, self.roll); m, o = self.place()
        if self.auto_at is None or self.auto_at[2] != p: a = self.auto_at and self.auto_at[0]; self.auto_at = [a, None, p]
        a, to, _ = self.auto_at; go = self.speed*fast*dt
        while go > 0:
            if to is None:                                       # the next dry place that can be seen: near, and rather along than across
                dry = [v for v in s.show[p][::3] if s.wet[v] < 150]
                if len(dry) < len(s.show[p])*.024: q = s.driest(self.yaw, self.roll); self.goal = s.poses[q] if q != p else None; (q == p) and s.fill(); self.auto_at = None; s.washed and self.finish(); return
                if a is None: a = max((s.at[v] for v in dry), key=lambda q: -q[0]*4+q[1])
                to = min(dry, key=lambda v: (s.at[v][0]-a[0])**2*(.35 if self.wrap else 1)+(s.at[v][1]-a[1])**2+(s.at[v][2]-a[2])**2); 
            b = s.at[to]; f = math.dist(a, b); n = min(go, f, .12); a = mix(a, b, n/f) if f > 1e-6 else b; go -= max(n, 1e-3); s.rub(a, s.out[to], self.brush[self.time > 1 or fast > 1], -.45); self.rubbing = min(1.3, self.rubbing+.1); self.at = a
            if f-n < 1e-6 or s.wet[to] >= 150: to = None
            if s.washed: self.finish(); break
        self.auto_at = [a, to, p]; self.idle = 0.; self.ring = put(m, o, a)
    # ---- what there is to see ----
    def draw(self):
        m, o = self.place(); l = [item(self.shape, m, o, self.skin, self.glow, self.left)]; bare = -1.35 if self.use == 'hand' else 0.
        if self.shape == 'arm': l.append(item('sleeve', m, put(m, o, (bare, 0, 0)), flip=self.left))
        elif self.shape == 'foot': l.append(item('sleeve', times(m, LEG), put(m, o, (.08, .34, 0)), flip=self.left))       # its hem is above the ankle
        elif self.shape == 'head': l.append(item('body', m, o))
        return l
    def land(self):
        if not self.water or abs(self.slide+self.out) > 1.5: return None
        m, o = self.place(); a = self.skin.find(back(m, o, (0, UP-.1, 0)), back(m, (0, 0, 0), (0, -1, 0)))
        if not a: return None
        b = self.skin.find(back(m, o, (0, -1.6, 0)), back(m, (0, 0, 0), (0, 1, 0))); a = put(m, o, a[0]); b = put(m, o, b[0]) if b else a; return a[1], b[1], b[2]
    def drip(self, rnd):
        if self.shape == 'head': return None
        m, o = self.place()
        if self.rubbing > .2: q = put(m, o, self.at); return q[0]+rnd.uniform(-.6, .6), q[1]-.35, q[2]
        if self.phase == 'rest': v = rnd.randrange(self.skin.n); q = put(m, o, self.skin.at[v]); return (q[0], q[1]-.2, q[2]) if self.skin.wet[v] > 150 else None

# ---- the boy: his head and shoulders, and his two arms ----
NECK = (2.05, .10, 0.)                                          # where his neck is when he stands at the basin
SHOULDER = (.34, -.52, 1.02); UPPER, FORE = 1.75, 1.60          # how long the arm is above the elbow, and from the elbow to the wrist
PALM = (-2.72, .02, 0.)
STREAM = (0., -.05, 0.); REST = (.80, -.45, 0.)
HOLD = (-1.06, 1.02, .31)                                       # each hand on his face
MOUTH, NOSE = (-1.02, .86, 0.), (-1.12, 1.06, 0.)

class Boy:
    """He looks to the left, over the basin, and is only ever seen from the side and from behind: his face is never shown."""
    def __init__(self, yaw=-.52, lean=.30): self.yaw = yaw; self.lean = lean; self.out = 0.
    def place(self): return turn(self.yaw, 0., self.lean), (NECK[0]+self.out, NECK[1], NECK[2])
    def arm(self, palm, facing, along, left):
        """The hand with the middle of its palm at `palm`, turned towards `facing`, its fingers going `along`; and the arm behind it. All in his own space. His right arm is at -z.
        Returns the turn and place of the hand, the wrist, the elbow and the shoulder."""
        s = 1 if left else -1; x = tuple(-c for c in unit(along)); k = dot(facing, x); y = unit(tuple(p-k*q for p, q in zip(facing, x))); z = cross(x, y)
        if left: z = tuple(-c for c in z)                        # the left hand is the right one mirrored
        m = x, y, z; o = tuple(p-c for p, c in zip(palm, put(m, (0, 0, 0), PALM))); w = put(m, o, (-1.78, 0, 0)); S = (SHOULDER[0], SHOULDER[1], s*SHOULDER[2])
        q = tuple(a-b for a, b in zip(w, S)); n = math.sqrt(dot(q, q)); d = max(.5, min(UPPER+FORE-.02, n)); a = (UPPER**2-FORE**2+d*d)/(2*d); h = math.sqrt(max(0., UPPER**2-a*a)); u = unit(q); g = (.35, -1., s*.55); k = dot(g, u); g = unit(tuple(p-k*r for p, r in zip(g, u)))
        return m, o, w, tuple(S[i]+u[i]*a+g[i]*h for i in range(3)), S
    def draw(self, hands, skin=None, glow=0.):
        """hands: (palm, facing, along, left) for each hand that is up."""
        M, O = self.place(); l = [item('head', M, O, skin, glow), item('body', M, O)]; up = {h[3] for h in hands}
        for left in (False, True):
            if left not in up: hands = [*hands, ((-.25, -2.9, 1.15 if left else -1.15), (1., 0., 0.), (-.1, -1., 0.), left)]                      # hanging by his side
        for palm, facing, along, left in hands:
            m, o, w, e, sh = self.arm(palm, facing, along, left); l.append(item('cup', times(M, m), put(M, O, o), flip=left))
            def cloth(mesh, a, b, long, wide, by=0.):
                t = tuple(q-p for p, q in zip(a, b)); n = math.sqrt(dot(t, t)); t = unit(t); y = unit(cross(t, (.1, .2, 1.))); z = cross(t, y); k = (n+long)/(3.6 if mesh == 'sleeve' else 1.); W = times(M, (t, y, z)); W = tuple(c*k for c in W[0]), tuple(c*wide for c in W[1]), tuple(c*wide for c in W[2]); l.append(item(mesh, W, put(W, put(M, O, a), (by, 0, 0))))
            cloth('sleeve', tuple(a-(b-a)*.09 for a, b in zip(w, e)), e, 0., .90, -.46); cloth('upper', e, sh, 0., 1.)            # the sleeve, below the elbow and above it
            for p, r in ((e, .575), (sh, .60)): l.append(item('ball', tuple(tuple(c*r for c in q) for q in M), put(M, O, p)))
        return l

class Scoop(Step):
    """Take water in the hand, and lift it: to the mouth, to the nose, or with both hands to the face."""
    kind = 'scoop'; LITTLE = dict(mouth=1., nose=.45, face=1.)
    def __init__(self, course, name, cam): self.cam = cam; self.boy = Boy(); self.skin = course.skins['head']; super().__init__(course, name)
    def start(self): super().start(); self.phase = 'fill'; self.held = 0.; self.now = REST; self.goal = REST; self.t = 0.; self.hand = 'both' if self.name == 'face' else 'right'; self.finger = None; self.boy.yaw = -.52; self.up = 0.; self.rub = None; self.skin.use('face')
    @property
    def full(self): return self.LITTLE[self.name]
    def target(self): m, o = self.boy.place(); q = put(m, o, dict(mouth=MOUTH, nose=NOSE, face=(HOLD[0], HOLD[1], 0.))[self.name]); return q[0]-.04, q[1]-.08, 0.
    def press(self, k, eye, d):
        if self.rub: return self.rub.press(k, eye, d)
        if self.finger is None: self.finger = k; self._to(eye, d)
    def drag(self, k, eye, d, by):
        if self.rub: return self.rub.drag(k, eye, d, by)
        if k == self.finger: self._to(eye, d)
    def lift(self, k):
        if self.rub: self.rub.lift(k)
        if k == self.finger: self.finger = None
    def _to(self, eye, d): x, y = on_plane(eye, d); self.idle = 0.; self.goal = max(-.7, min(1.05, x)), max(-1.1, min(1.35, y)), 0.
    def turned(self): self.rub and self.rub.turned()
    @property
    def wants(self):
        """Where the hand should go next: the falling water, or his face."""
        return STREAM if self.phase == 'fill' else self.target() if self.phase in ('lift', 'left') else None
    def step(self, dt):
        self.clock += dt; self.idle += dt; self.t += dt; self.boy.out = self.out; self.rubbing = max(0., self.rubbing-dt*2.2)
        if self.phase in ('fill', 'lift', 'left'): self.now = mix(self.now, self.goal, min(1., dt*9)); far = math.dist(self.now, self.wants)
        if self.phase == 'fill':
            self.up = max(0., self.up-dt*3)
            if self.flowing and abs(self.now[0]) < .42 and self.now[1] < 1.1: self.held = min(self.full, self.held+dt*1.25*self.full); self.rubbing = .6
            if self.held >= self.full: self.phase = 'lift'; self.idle = 0.; self.course.news()
        elif self.phase in ('lift', 'left'):
            self.up = ease(1-(far-.45)/.9)
            if far < .42: self.phase = 'act' if self.phase == 'lift' else 'blow'; self.t = 0.; self.finger = None; self.course.news(); self.course.sound('rub')
        elif self.phase == 'act':
            self.up = 1.; self.now = mix(self.now, self.target(), min(1., dt*9)); self.held = max(0., self.held-dt*1.6)
            if self.name == 'face' and self.t > .55: self._begin()
            elif self.name == 'nose' and self.t > 1.: self.phase = 'left'; self.hand = 'left'; self.now = self.goal = REST; self.up = 0.; self.t = 0.; self.course.news()
            elif self.name == 'mouth' and self.t > 1.2: self.phase = 'spit'; self.t = 0.
        elif self.phase == 'blow':
            self.up = 1.; self.now = mix(self.now, self.target(), min(1., dt*9))
            if self.t > .9: self._again()
        elif self.phase == 'spit':
            self.now = mix(self.now, REST, min(1., dt*5)); self.up = max(0., self.up-dt*3)
            if self.t > 1.1: self._again()
        elif self.phase == 'wash': self._washing(dt)
        elif self.phase == 'rest' and self.t > .9: self._next()
    def _again(self): self.count += 1; self.phase = 'rest'; self.t = 0.; self.goal = REST; self.course.did()
    def _next(self):
        if self.count >= self.times: self.phase = 'done'; return
        self.phase = 'fill'; self.hand = 'both' if self.name == 'face' else 'right'; self.idle = 0.; self.goal = REST; self.held = 0.; self.course.news()
    # ---- the face: when the hands are there, the finger rubs the rest ----
    def _begin(self):
        s = self.skin; s.use('face'); s.dry(105 if self.count else 0); s.wash([v for v in range(s.n) if s.zone[v] == 0]); r = self.rub = Rub(self.course, 'face', 'head', 'face', NECK, self.cam, sides=1, times=1, brush=(.36, .50) if self.count == 0 else (.50, .60), first=(self.boy.yaw, 0.), speed=3.2)
        s.dry(105 if self.count else 0); s.wash([v for v in range(s.n) if s.zone[v] == 0]); r.place = self.boy.place; self.phase = 'wash'; self.course.news()
    def _washing(self, dt):
        r = self.rub; r.step(dt); self.boy.yaw = r.yaw; self.rubbing = r.rubbing; self.idle = r.idle
        if r.phase == 'done' or r.phase == 'rest' and r.pause < 1.: r.phase = 'rest'; r.pause = .5; r.goal = (-.52, 0.) if self.boy.yaw < -.54 else None; 
        if r.count and r.goal is None and self.boy.yaw >= -.54: self.rub = None; self._again()
    @property
    def glow(self): return self.rub.glow if self.rub else 0.
    @property
    def goal_(self): return self.rub.goal if self.rub else None
    def words(self):
        if self.phase in ('rest', 'done'): return 'good'
        if self.rub: w = self.rub.words(); return 'more_face' if w == 'face_do' and self.count else w
        return f'{self.name}_{self.phase}'
    def auto(self, dt, fast=1.):
        self.ring = None
        if self.rub: self.rub.auto(dt, fast); self.ring = self.rub.ring; return
        w = self.wants
        if w and (self.phase != 'fill' or self.flowing): self.finger = None; g = self.goal; f = math.dist(g, w); self.goal = mix(g, w, min(1., dt*2.6*fast/max(f, 1e-6)))
    def hands(self):
        """Where the hands are, in his own space."""
        m, o = self.boy.place(); q = back(m, o, self.target() if self.rub else self.now); u = 1. if self.rub else self.up; l = []; flat = back(m, (0, 0, 0), (0., 1., 0.)); ahead = back(m, (0, 0, 0), (-1., .10, 0.))
        face, along = {'face': ((1., .10, 0.), (.12, 1., 0.)), 'mouth': ((.45, 1., 0.), (-1., .35, 0.)), 'nose': ((.60, 1., 0.), (-1., .60, 0.))}[self.name]; face = unit(mix(flat, face, u)); along = unit(mix(ahead, along, u))
        for left in (False, True):
            if self.hand == 'both' or left == (self.hand == 'left'):
                s = 1 if left else -1
                if self.hand == 'both': bob = .10*math.sin(self.clock*5)*min(1., self.rubbing) if self.rub else 0.; at = mix((q[0], q[1], q[2]+s*.27), (HOLD[0], HOLD[1]+bob, s*HOLD[2]), u)
                else: at = mix(q, (q[0], q[1], s*.05), u)
                l.append((at, face, along, left))
        return l
    def draw(self):
        l = self.boy.draw(self.hands(), self.skin, self.glow)
        if self.held > .02:
            for i in [i for i in l if i['mesh'] == 'cup'][:2 if self.hand == 'both' else 1]: l.append(dict(mesh='pool', m=i['m'], o=put(i['m'], i['o'], (-2.72, .09+.11*self.held, -.02)), size=(.27+.09*self.held, .15+.06*self.held)))
        return l
    def land(self):
        if self.phase == 'fill' and abs(self.now[0]) < .42 and self.now[1] < 1.1 and self.out < 1: return self.now[1]+.14, self.now[1]-.16, self.now[2]+.05
    def drip(self, rnd):
        if self.phase in ('spit', 'blow') and self.t < .9: q = self.target(); return q[0]+.05+rnd.uniform(-.08, .08), q[1]-.05, rnd.uniform(-.1, .1)
        if self.rub or self.phase == 'act': q = self.target(); return q[0]+.1+rnd.uniform(-.25, .25), q[1]-.5, rnd.uniform(-.3, .3)
        if self.held > .1: return self.now[0]+rnd.uniform(-.25, .25), self.now[1]-.2, self.now[2]

class Wipe(Step):
    """Both hands over the head, once: from the front to the back, and forward again."""
    kind = 'wipe'; times = 1; ARC = 12., 208.                    # degrees, from the front of the hair to the nape
    def __init__(self, course, name, cam): self.cam_wet, self.cam = cam; self.skin = course.skins['head']; self.boy = Boy(-.52, .30); super().__init__(course, name)
    def start(self):
        super().start(); s = self.skin; s.use('head'); self.phase = 'fill'; self.held = 0.; self.now = self.goal = REST; self.finger = None; self.boy.yaw = -.52; self.boy.lean = .30; self.up = 0.; self.along = 0.; self.t = 0.; self.rows = {}
        for v in range(s.n):
            if s.zone[v] < 255: x, y, _ = s.at[v]; a = math.degrees(math.atan2((y-1.52)/.92, -(x-.03)/1.02)) % 360; self.rows.setdefault(int(a//4), []).append(v)
    def turned(self): pass
    def press(self, k, eye, d):
        if self.finger is None: self.finger = k; self._to(eye, d)
    def drag(self, k, eye, d, by):
        if k != self.finger: return
        self._to(eye, d)
        if self.phase in ('back', 'forward') and self.up > .95:
            a, b = (self.on_head(self.along+e) for e in (-.03, .03)); m, o = self.boy.place(); a, b = put(m, o, a), put(m, o, b); t = b[0]-a[0], b[1]-a[1]-(b[2]-a[2])*.45; n = t[0]*t[0]+t[1]*t[1]; self._slide((by[0]*t[0]+by[1]*t[1])/max(n, .012)*.06)
    def lift(self, k):
        if k == self.finger: self.finger = None
    def _to(self, eye, d): x, y = on_plane(eye, d); self.idle = 0.; self.goal = max(-.7, min(1.05, x)), max(-1.1, min(1.35, y)), 0.
    def _slide(self, by):
        """Move the hands along the head. They only go the way they should."""
        s = self.skin; by = max(0., by) if self.phase == 'back' else min(0., by); a = self.along; self.along = max(0., min(1., a+by)); self.rubbing = min(1., self.rubbing+abs(by)*8); lo, hi = self.ARC; g = lambda t: lo+(hi-lo)*t
        if self.phase == 'back':
            for r in range(int((g(a)-14)//4) if a > .01 else -4, int((g(self.along)+14)//4)+1): s.wash(self.rows.get(r % 90, ()), 200)
            if self.along >= .985: s.fill(); self.phase = 'forward'; self.course.news()
        elif self.along <= .02: self.count = 1; self.phase = 'rest'; self.t = 0.; self.course.did()
    def on_head(self, t, off=.10): lo, hi = self.ARC; a = math.radians(lo+(hi-lo)*t); return .03-(1.02+off)*math.cos(a)*(1-.10*t), 1.52+(.92+off)*math.sin(a), 0.
    @property
    def wants(self): return STREAM if self.phase == 'fill' else None
    def step(self, dt):
        self.clock += dt; self.idle += dt; self.t += dt; self.boy.out = self.out; self.rubbing = max(0., self.rubbing-dt*2.2); b = self.boy
        if self.phase == 'fill':
            self.now = mix(self.now, self.goal, min(1., dt*9))
            if self.flowing and abs(self.now[0]) < .42 and self.now[1] < 1.1: self.held += dt*1.2; self.rubbing = .6
            if self.held >= 1: self.phase = 'shut'; self.goal = REST; self.course.news()
        elif self.phase == 'shut':
            self.now = mix(self.now, self.goal, min(1., dt*4))
            if not self.course.water: self.phase = 'back'; self.finger = None; self.course.news()
        elif self.phase in ('back', 'forward'):
            self.up = min(1., self.up+dt*1.3); y = -.75-1.0*ease(self.along); k = min(1., dt*2.5); b.yaw += (y-b.yaw)*k; b.lean += (.06-b.lean)*k
        elif self.phase == 'rest':
            self.up = max(0., self.up-dt*1.4)
            if self.t > 1.2: self.phase = 'done'
    glow = 0.
    def words(self): return 'good' if self.phase in ('rest', 'done') else 'shut_head' if self.phase == 'shut' else 'head_'+self.phase
    def auto(self, dt, fast=1.):
        self.ring = None
        if self.phase == 'fill' and self.flowing: g = self.goal; f = math.dist(g, STREAM); self.goal = mix(g, STREAM, min(1., dt*2.6*fast/max(f, 1e-6)))
        elif self.phase == 'shut' and self.t > .5: self.course.water = False
        elif self.phase in ('back', 'forward') and self.up >= 1: self._slide((1 if self.phase == 'back' else -1)*dt*.42*fast)
    def hands(self):
        m, o = self.boy.place(); l = []; u = ease(self.up); t = self.along
        for left in (False, True):
            s = 1 if left else -1; q = back(m, o, self.now); q = q[0], q[1], q[2]+s*.27; p = self.on_head(t); c = unit((p[0]-.03, p[1]-1.52, 0)); p = p[0], p[1]-.02, s*(.56-.06*math.sin(math.pi*t)); l.append((mix(q, p, u), unit(mix(back(m, (0, 0, 0), (0., 1., 0.)), (-c[0], -c[1], -s*.25), u)), unit(mix(back(m, (0, 0, 0), (-1., .10, 0.)), (-c[1]*.85, c[0]*.85, -s*.62), u)), left))
        return l
    def draw(self): return self.boy.draw(self.hands(), self.skin)
    def land(self):
        if self.phase in ('fill', 'shut') and abs(self.now[0]) < .42 and self.now[1] < 1.1 and self.out < 1: return self.now[1]+.14, self.now[1]-.16, .05
    def drip(self, rnd): return (self.now[0]+rnd.uniform(-.25, .25), self.now[1]-.2, 0.) if self.phase in ('fill', 'shut') and self.held > .1 else None
