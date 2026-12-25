"""The rules of the game, with no screen.

A prayer is a list of steps: (action, which rakat it belongs to). The user lays them as the stones of a bridge.
mode 'build': one step at a time, with hints. From the third rakat on, a whole rakat is laid in one go.
mode 'find': a finished bridge with one thing wrong. The user finds the first step that is out of place.
mode 'memory': every step, no hints.
"""
import random

MODES = ('build', 'find', 'memory'); COUNTS = (2, 3, 4)
ACTIONS = ('takbir', 'qiyam', 'ruku', 'itidal', 'sujood', 'jalsa', 'tashahhud', 'salam')
RAKAT = ('qiyam', 'ruku', 'itidal', 'sujood', 'jalsa', 'sujood')
ROUNDS = {2: 5, 3: 4, 4: 3}                     # how many bridges in 'find'
KINDS = ('missing', 'extra', 'swap')

def steps(n):
    """Every step of a prayer of n rakaat, in order."""
    out = [('takbir', 1)]
    for r in range(1, n+1):
        out += [(a, r) for a in RAKAT]
        if r in (2, n): out.append(('tashahhud', r))
    return out+[('salam', n)]

def pieces(n, whole):
    """What is laid at each turn: (name, number of steps). whole: rakaat after the second go down in one piece."""
    out = []; l = steps(n); i = 0
    while i < len(l):
        k = 6 if whole and l[i][1] > 2 and l[i][0] == 'qiyam' else 1; out.append(('rakat' if k == 6 else l[i][0], k)); i += k
    return out

def spoil(n, kind, rnd):
    """A prayer with one thing wrong. Returns (steps, the places that count as finding it, what to say about it)."""
    good = steps(n); l = list(good)
    if kind == 'missing': i = rnd.randrange(1, len(l)-1); what = [l.pop(i)[0]]
    elif kind == 'swap': i = rnd.randrange(1, len(l)-1); l[i], l[i+1] = l[i+1], l[i]; what = [good[i][0], good[i+1][0]]
    else:
        ends = [i for i in range(1, len(l)) if l[i][0] == 'sujood' and l[i-1][0] == 'jalsa']; odd = [i for i in ends if l[i+1][0] == 'qiyam']      # a third sujood, a second ruku, or sitting for the tashahhud too soon
        a, i = rnd.choice([('sujood', rnd.choice(ends)), ('ruku', rnd.choice([i for i in range(len(l)) if l[i][0] == 'ruku'])), ('tashahhud', rnd.choice(odd))]); l.insert(i+1, (a, l[i][1])); what = [a]
    at = next(i for i in range(len(l)) if i >= len(good) or l[i] != good[i]); ok = {at}
    if l[at-1][0] == l[at][0]: ok.add(at-1)                                      # two the same, side by side: either is right
    if kind == 'swap': ok.add(at+1)
    return l, sorted(ok), what

class Game:
    def __init__(self): self.clear()
    def clear(self): self.mode = ''; self.n = 2; self.at = 0; self.stars = 0; self.slips = 0; self.clue = 0; self.seed = 0; self.gone = []; self._deal()
    def new(self, mode, n=2, rnd=random): self.clear(); self.mode = mode; self.n = n; self.seed = rnd.randrange(1, 10**9); self._deal()
    def _deal(self):
        """Work out what the seed stands for, so that a saved game only needs the seed."""
        self.good = steps(self.n); self.plan = pieces(self.n, self.mode != 'memory') if self.mode != 'find' else []; self.bad = []
        if self.mode == 'find':
            r = random.Random(self.seed); kinds = list(KINDS)+[r.choice(KINDS) for _ in range(ROUNDS[self.n]-3)]; r.shuffle(kinds); seen = []
            for k in kinds:
                while True:
                    b = spoil(self.n, k, r)
                    if b[0] not in seen: break
                seen.append(b[0]); self.bad.append((k,)+b)
    @property
    def total(self): return len(self.bad) if self.mode == 'find' else len(self.plan)
    @property
    def done(self): return bool(self.mode) and self.at >= self.total
    @property
    def laid(self): return sum(k for _, k in self.plan[:self.at])                # how many stones are down
    @property
    def target(self): return None if not self.mode or self.done else 'find' if self.mode == 'find' else self.plan[self.at][0]
    @property
    def bridge(self):
        """The steps to draw: the spoiled bridge in 'find', otherwise the whole prayer."""
        return self.bad[min(self.at, len(self.bad)-1)][1] if self.mode == 'find' else self.good
    @property
    def fault(self): return self.bad[min(self.at, len(self.bad)-1)] if self.bad else None
    def rakat_done(self, r): return self.mode == 'find' or self.laid >= max(i for i, s in enumerate(self.good) if s[1] == r and s[0] in RAKAT)+1
    def options(self):
        """The cards to choose from: the right one, the mistakes people really make, and others to make four."""
        t = self.target
        if t in (None, 'find'): return []
        i = self.laid; r = random.Random(self.seed*31+self.at)
        if self.mode == 'build' and i and self.good[i][1] >= 2 and self.n > 2 and i > self._middle(): return ['rakat', 'tashahhud', 'salam']
        must = {'takbir': ['qiyam'], 'ruku': ['sujood'], 'itidal': ['sujood'], 'jalsa': ['sujood'], 'tashahhud': ['qiyam', 'salam'], 'salam': ['qiyam', 'sujood']}.get(t, [])
        if t == 'qiyam' and i > 1: must = ['sujood', 'salam' if self.good[i-1][0] == 'tashahhud' else 'tashahhud']
        if t == 'sujood': must = ['ruku', 'jalsa' if self.good[i-1][0] != 'jalsa' else 'qiyam']
        rest = [a for a in ACTIONS if a != t and a not in must]
        if self.mode == 'build': rest = [a for a in rest if {a, t} != {'jalsa', 'tashahhud'}]          # the two ways of sitting are not set against each other when learning
        r.shuffle(rest); l = ([t]+must+rest)[:4]; r.shuffle(l); return l
    def _middle(self): return next(i for i, s in enumerate(self.good) if s[0] == 'tashahhud')
    def _right(self): star = not self.slips; self.stars += star; self.at += 1; self.slips = 0; self.clue = 0; self.gone = []; return star
    def lay(self, card):
        """The user chose this card. Returns (right, first try)."""
        if self.target in (None, 'find') or card in self.gone: return False, False
        if card == self.target: return True, self._right()
        self.slips += 1; self.gone.append(card); self.hint(); return False, False
    def point(self, i):
        """In 'find', the user tapped stone i."""
        if self.target != 'find': return False, False
        if i in self.fault[2]: return True, self._right()
        self.slips += 1; self.hint(); return False, False
    def hint(self):
        if self.mode != 'memory': self.clue = min(self.clue+1, 2 if self.mode == 'find' else 1)
    def dump(self): return dict(mode=self.mode, n=self.n, at=self.at, stars=self.stars, slips=self.slips, clue=self.clue, seed=self.seed, gone=self.gone) if self.mode else {}
    def load(self, d):
        """Carry on a saved game. Anything damaged is ignored and leaves no game."""
        self.clear()
        try:
            if not (d['mode'] in MODES and d['n'] in COUNTS and all(type(d[k]) is int for k in ('n', 'at', 'stars', 'slips', 'clue', 'seed')) and 0 <= d['stars'] <= d['at'] and 0 <= d['clue'] <= 2 and d['slips'] >= 0 and set(d['gone']) <= set(ACTIONS+('rakat',))): return False
        except (KeyError, TypeError): return False
        for k in ('mode', 'n', 'at', 'stars', 'slips', 'clue', 'seed'): setattr(self, k, d[k])
        self.gone = list(d['gone']); self._deal()
        if self.at > self.total or self.target in self.gone: self.clear(); return False
        return True
