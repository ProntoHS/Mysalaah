"""The rules of the game, with no screen: what is hidden where, what is in the basket, what is on each pillar.

There are 25 things, five for each pillar, and five that belong to none. A game uses three for each pillar, picked and
hidden afresh every time. mode 'easy': the pillars ask for one thing each, by riddle, in three rounds of five.
mode 'hard': no riddles; all fifteen are out at once, with the five that do not belong.
"""
import random
PILLARS = ('shahadah', 'salah', 'zakah', 'sawm', 'hajj')
BELONGS = dict(shahadah=('scroll', 'key', 'heart', 'ring', 'one'), salah=('mat', 'jug', 'compass', 'clock', 'minaret'), zakah=('coins', 'scales', 'grain', 'sheep', 'box'),
               sawm=('dates', 'moon', 'soup', 'samosa', 'drum'), hajj=('ihram', 'pebbles', 'kaaba', 'tent', 'zamzam'))
OTHERS = ('ball', 'kite', 'umbrella', 'boat', 'teapot')
PILLAR_OF = {i: p for p, l in BELONGS.items() for i in l}
ALSO = {'sheep': 'hajj', 'kaaba': 'salah'}                 # also right for this pillar
THINGS = tuple(PILLAR_OF)+OTHERS
# the places each thing might be found in
HIDES = dict(scroll='mosque home', key='home garden', heart='garden home', ring='camp market', one='mosque garden', mat='mosque camp', jug='garden home', compass='camp market', clock='home mosque', minaret='market mosque',
             coins='market home', scales='market camp', grain='market camp', sheep='garden camp', box='mosque market', dates='market camp', moon='camp garden', soup='home camp', samosa='home market', drum='market garden',
             ihram='home market', pebbles='camp garden', kaaba='mosque home', tent='camp garden', zamzam='market camp', ball='garden home', kite='garden camp', umbrella='home market', boat='garden home', teapot='home camp')
EACH, HOLDS = 3, 5
TOTAL = EACH*len(PILLARS)

class Game:
    def __init__(self, spots):
        """spots: the place each hiding spot is in, e.g. ['home', 'home', 'market', ...]"""
        self.spots = spots; self.clear()
    def clear(self):
        self.mode = ''; self.rounds = []; self.round = 0; self.at = 0            # at: which riddle of this round is showing
        self.where = {}; self.basket = [None]*HOLDS; self.placed = {p: [] for p in PILLARS}; self.tries = {}; self.clue = {}; self.binned = []
    def new(self, mode, rnd=random):
        self.clear(); self.mode = mode; picks = {p: rnd.sample(BELONGS[p], EACH) for p in PILLARS}; self.rounds = [[picks[p][r] for p in rnd.sample(PILLARS, 5)] for r in range(EACH)]
        out = [i for r in self.rounds for i in r]+(list(OTHERS) if mode == 'hard' else []); rnd.shuffle(out); free = {}
        for k, room in enumerate(self.spots): free.setdefault(room, []).append(k)
        for i in out:
            likes = [r for r in HIDES[i].split() if free.get(r)] or [r for r in free if free[r]]; room = max(likes, key=lambda r: (len(free[r]), rnd.random())); self.where[i] = free[room].pop(rnd.randrange(len(free[room])))
    # ---- riddles
    @property
    def asking(self):
        """The thing being asked for now, or None: hard mode, or all of this round are found."""
        if self.mode != 'easy' or self.done: return None
        left = self.left_to_find; return left[self.at % len(left)] if left else None
    @property
    def left_to_find(self): return [i for i in self.rounds[self.round] if i in self.where]
    def another(self): self.at += 1
    def hint(self, i): self.clue[i] = min(2, self.clue.get(i, 0)+1)              # 0: the first hint only. 2: all three
    # ---- the basket
    @property
    def held(self): return [i for i in self.basket if i]
    def pick(self, i):
        """'ok', 'full', or 'no' if a pillar is asking for something else"""
        if self.mode == 'easy' and i != self.asking: return 'no'
        if None not in self.basket: return 'full'
        self.basket[self.basket.index(None)] = i; del self.where[i]; self.at = 0; return 'ok'
    def fits(self, i, pillar):
        """The pillar this thing goes on if `pillar` is chosen, or None if that is wrong."""
        own = PILLAR_OF.get(i); return own if own and pillar in (own, ALSO.get(i)) else None
    def place(self, i, pillar):
        """Put it on the pillar. Returns the pillar it went on, or None if it was wrong and stays in the basket."""
        own = self.fits(i, pillar)
        if not own: self.tries[i] = self.tries.get(i, 0)+1; self.hint(i); return None
        self.basket[self.basket.index(i)] = None; self.placed[own].append(i)
        if self.mode == 'easy' and not self.left_to_find and not self.held and self.round < EACH-1: self.round += 1; self.at = 0
        return own
    def bin(self, i):
        """Into the chest for things that do not belong. True if that was right."""
        if i in PILLAR_OF: self.tries[i] = self.tries.get(i, 0)+1; self.hint(i); return False
        self.basket[self.basket.index(i)] = None; self.binned.append(i); return True
    # ---- how far
    @property
    def count(self): return sum(map(len, self.placed.values()))
    @property
    def done(self): return self.count == TOTAL
    @property
    def first_time(self): return sum(1 for l in self.placed.values() for i in l if not self.tries.get(i))
    def dump(self): return dict(mode=self.mode, rounds=self.rounds, round=self.round, where=self.where, basket=self.basket, placed=self.placed, tries=self.tries, clue=self.clue, binned=self.binned) if self.mode else {}
    def load(self, d):
        """Carry on a saved game. Anything damaged, or from another version, is ignored and leaves no game."""
        self.clear()
        try:
            g = {k: d[k] for k in ('mode', 'rounds', 'round', 'where', 'basket', 'placed', 'tries', 'clue', 'binned')}; goal = [i for r in g['rounds'] for i in r]; seen = list(g['where'])+[i for i in g['basket'] if i]+[i for l in g['placed'].values() for i in l]+g['binned']
            ok = (g['mode'] in ('easy', 'hard') and sorted(seen) == sorted(goal+(list(OTHERS) if g['mode'] == 'hard' else [])) and set(seen) <= set(THINGS) and len(goal) == TOTAL and len(g['rounds']) == EACH and set(g['placed']) == set(PILLARS) and len(g['basket']) == HOLDS
                  and all(len(l) <= EACH and all(PILLAR_OF[i] == p for i in l) for p, l in g['placed'].items()) and 0 <= g['round'] < EACH and all(0 <= k < len(self.spots) for k in g['where'].values()))
        except (KeyError, TypeError, AttributeError, ValueError): return False
        if not ok: return False
        for k, v in g.items(): setattr(self, k, v)
        self.placed = {p: list(g['placed'][p]) for p in PILLARS}; self.where = dict(g['where']); self.basket = list(g['basket']); self.tries = dict(g['tries']); self.clue = dict(g['clue']); return True
