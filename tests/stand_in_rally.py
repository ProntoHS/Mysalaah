"""Stands in for the app's window, for tests/pack_rally.py (3.40)."""
import glob, json, os, random, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))


def words(home, lang='en'):
    out = {}
    for one in ('en', lang):
        try:
            with open(os.path.join(home, 'assets', 'content', 'packs', one, 'pack.json'), encoding='utf-8') as f: out.update(json.load(f)['ui'])
        except (OSError, KeyError, ValueError): pass
    return out


class Window:
    """Only what the game asks of the app."""
    def __init__(self, home, lang='en', side_high=1024, sound=True, **settings):
        from pathlib import Path
        self.assets = Path(home)/'assets'; self.words = words(home, lang); self.pack = types.SimpleNamespace(lang=lang, rtl=lang in ('ur', 'ar')); self.side_high = side_high; self.asleep = False; self.stirred = 0
        self.settings = types.SimpleNamespace(**{**dict(online_play=True, online_find=True, star_rally={}, challenge_url='', recitation=True, game_sounds=True, volume=70), **settings}); self.heard = []; self.saved = 0; self.effects = self
        self.player = next((p for p in ('pw-play', 'paplay') if shutil.which(p)), None) if sound else None
    def t(self, key, **a):
        s = self.words.get(key, key)
        for k, v in a.items(): s = s.replace('{'+k+'}', str(v))
        return s
    def side_px(self, n): return round(n*self.side_high/1024)
    def stir(self): self.stirred += 1
    def persist(self): self.saved += 1
    def arm(self): pass
    def play(self, name):
        self.heard.append(name); f = self.assets/'sfx'/(name+'.wav')
        if self.player and f.is_file():
            import subprocess
            subprocess.Popen([self.player, *(['--volume=0.7'] if self.player == 'pw-play' else ['--volume=45000']), str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class PretendFriend:
    """Another mat and the service, all in here: somebody joins after a moment, plays quite well and is polite."""
    def __init__(self, url='', knows=2, after=2.5, lag=.06, miss=.15, seed=None):
        from salaah import challenge
        self.challenge, self.knows, self.after, self.lag, self.miss, self.rng = challenge, knows, after, lag, miss, random.Random(seed); self.inbox, self.line, self.now, self.friend, self.closed, self.asked, self.sent = [('open',)], [], 0., None, False, None, []; self.off = 0.; self.was = 0; self.wave_at = None
    # the mat's end
    def send(self, text):
        m = json.loads(text); self.sent.append(m)
        if m['t'] in ('host', 'join', 'find'): self.asked = (m['t'], self.now); self.inbox += [('text', '{"t":"code","code":"482915"}')] if m['t'] == 'host' else []
        elif self.friend and not (self.knows < 2 and m['t'] in ('can', 'reach', 'wave')):
            self.line.append((self.now+self.lag, 'there', ('text', text)))
            if m['t'] == 'wave': self.wave_at = (self.now+1.4, m['n'])
    def poll(self): got, self.inbox = self.inbox, []; return got
    def close(self): self.closed = True
    # time, from whoever is holding it
    def step(self, dt):
        self.now += dt
        for one in [q for q in self.line if q[0] <= self.now]: (self.inbox if one[1] == 'here' else self.friend.link.inbox).append(one[2]); self.line.remove(one)
        if self.asked and self.friend is None and self.now-self.asked[1] > self.after:
            outer, how = self, 'find' if self.asked[0] == 'find' else 'friend'
            class End:
                inbox = [('text', json.dumps(dict(t='matched', host=self.asked[0] != 'host', how=how)))]
                def send(s, text):
                    if json.loads(text)['t'] == 'bye': text = json.dumps(dict(t='gone', why=json.loads(text)['why']))          # as the service does
                    if not (outer.knows < 2 and json.loads(text)['t'] in ('can', 'reach', 'wave')): outer.line.append((outer.now+outer.lag, 'here', ('text', text)))
                def poll(s): got = list(s.inbox); s.inbox.clear(); return got
                def close(s): pass
            End.inbox = list(End.inbox); self.friend = self.challenge.Match(End(), 'join', '482915', rng=self.rng); self.inbox.append(('text', json.dumps(dict(t='matched', host=self.asked[0] == 'host', how=how)))); self.began = self.now
        f = self.friend
        if not f or f.over: return
        g = f.rules; way = g.vx < 0
        if f.host and f.state == 'ready' and self.now-self.began > 2: f.play(False)
        if way != self.was: self.was = way; self.off = self.rng.gauss(0, 40)+(400 if self.rng.random() < self.miss else 0)*self.rng.choice((-1, 1))
        if f.state == 'playing': goal = g.y+self.off if way else 540; here = g.paddles[0]; g.move(0, here+max(-1700*dt, min(1700*dt, goal-here)))
        if self.wave_at and self.now > self.wave_at[0]: f.wave({0: 0, 1: 1, 2: 1, 3: 3}[self.wave_at[1]]); self.wave_at = None
        f.step(dt)
