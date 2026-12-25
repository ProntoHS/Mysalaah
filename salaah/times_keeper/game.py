"""The rules of the game, with no screen.

mode 'set': the user moves the sun to where it is when a prayer begins, for all five in a mixed order.
mode 'read': a sky is shown, and the user says which prayer it is time for. Eight skies, all five prayers among them.
mode 'keep': the day passes by itself, and the user calls each prayer as it comes in. It uses today's real day.
"""
import random
from .sky import Day, PRAYERS

MODES = ('set', 'read', 'keep'); SKIES = 8
SOON = {'set': .4, 'keep': .2}          # hours after the start that still count as "right at the start"
EARLY = .07                             # in 'keep', four minutes early is near enough
LATE = dict(fajr=.6, dhuhr=.6, asr=.6, maghrib=.4, isha=.7)      # in 'keep', hours before the sun goes back

class Game:
    def __init__(self, asr=2): self.asr = asr; self.today = None; self.clear()
    def clear(self): self.mode = ''; self.list = []; self.at = 0; self.lit = []; self.stars = 0; self.slips = 0; self.clue = 0; self.sky = [45., 0.]; self.moment = 12.; self.day = Day(45, 0, asr=self.asr)
    def new(self, mode, rnd=random):
        self.clear(); self.mode = mode
        if mode == 'keep': self.list = list(PRAYERS)
        elif mode == 'set':
            self.list = list(PRAYERS)
            while self.list == list(PRAYERS): rnd.shuffle(self.list)
        else:
            self.list = list(PRAYERS)+rnd.sample(PRAYERS, SKIES-5)
            rnd.shuffle(self.list)
            while any(a == b for a, b in zip(self.list, self.list[1:])): rnd.shuffle(self.list)
        self.pick_day(rnd)
    def pick_day(self, rnd=random):
        """A made-up day for practice, somewhere between winter and summer; or the real one for 'keep'."""
        if self.mode == 'keep' and self.today: self.day = self.today; return
        self.sky = [45., round(rnd.uniform(-11, 7), 1)]; self.day = Day(*self.sky, asr=self.asr)
        if self.mode == 'read' and not self.done:
            p = self.target; a, b = self.day.start[p], min(self.day.ends(p), self.day.start[p]+(3 if p in ('dhuhr', 'asr') else 1.1)); self.moment = a+(b-a)*(rnd.uniform(.08, .5) if p == 'fajr' else rnd.uniform(.35, .75) if p == 'isha' else rnd.uniform(.15, .7))
    @property
    def done(self): return bool(self.mode) and self.at >= len(self.list)
    @property
    def target(self): return self.list[self.at] if self.mode and not self.done else None
    def hint(self): self.clue = min(2, self.clue+1)
    def _right(self, star):
        p = self.target; self.stars += star; self.at += 1; self.clue = 0; self.slips = 0
        if p not in self.lit: self.lit.append(p)
    def call(self, t):
        """The user calls the prayer at time t. Returns (right, at the start, what time it really is)."""
        p = self.target; now = self.day.window(t); a = self.day.start[p]
        ok = now == p or (self.mode == 'keep' and a-EARLY <= t < a)
        if ok: star = t-a <= SOON[self.mode] and not self.slips; self._right(star); return True, star, now
        self.slips += 1; self.hint(); return False, False, now
    def answer(self, p):
        """The user says which prayer the sky is for."""
        if p == self.target: star = not self.slips; self._right(star); return True, star
        self.slips += 1; self.hint(); return False, False
    def missed(self, t): p = self.target; return self.mode == 'keep' and p is not None and t > self.day.start[p]+min(LATE[p], (self.day.ends(p)-self.day.start[p])*.8)
    def slip(self): self.slips += 1; self.hint()
    def dump(self): return dict(mode=self.mode, list=self.list, at=self.at, lit=self.lit, stars=self.stars, slips=self.slips, clue=self.clue, sky=self.sky, moment=self.moment) if self.mode else {}
    def load(self, d):
        """Carry on a saved game. Anything damaged is ignored and leaves no game."""
        self.clear()
        try:
            ok = (d['mode'] in MODES and len(d['list']) == (SKIES if d['mode'] == 'read' else 5) and set(d['list']) == set(PRAYERS) and 0 <= d['at'] <= len(d['list']) and set(d['lit']) <= set(PRAYERS) and 0 <= d['stars'] <= d['at']
                  and 0 <= d['clue'] <= 2 and len(d['sky']) == 2 and all(abs(float(v)) <= 60 for v in d['sky']) and -5 < float(d['moment']) < 40 and int(d['slips']) >= 0)
        except (KeyError, TypeError, ValueError): return False
        if not ok: return False
        for k in ('mode', 'list', 'at', 'lit', 'stars', 'slips', 'clue', 'sky', 'moment'): setattr(self, k, d[k])
        self.day = self.today if self.mode == 'keep' and self.today else Day(*self.sky, asr=self.asr); return True
