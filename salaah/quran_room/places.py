"""Where the reader stopped, the ribbons they have left, and the surahs they open most. No Qt. Only the mat sees it, and nothing is counted aloud."""
from .juz import real
START = (36, 67, 18)                    # shown until the mat knows better: Ya-Sin, Al-Mulk and Al-Kahf
MOST = 5                                # ribbons

class Places:
    def __init__(self, saved=None):
        """saved: what dump() gave last time. A damaged one is an empty one."""
        self.place = None; self.ribbons = []; self.opens = {}; self.glance = None; self.stops = {}; self.over = None     # stops: {surah: (verse, seconds into it)}, for every surah left part way
        if not isinstance(saved, dict): return
        def pair(p): return tuple(p) if isinstance(p, (list, tuple)) and len(p) == 2 and all(type(v) is int for v in p) and real(*p) else None
        self.place = pair(saved.get('place')); r = saved.get('ribbons'); o = saved.get('opens')
        for p in r if isinstance(r, list) else ():
            if (q := pair(p)) and q not in self.ribbons: self.ribbons.append(q)
        self.ribbons = self.ribbons[-MOST:]
        for k, v in (o.items() if isinstance(o, dict) else ()):
            if str(k).isdigit() and real(int(k)) and type(v) is int and v > 0: self.opens[int(k)] = v
        o = saved.get('stops')
        for k, v in (o.items() if isinstance(o, dict) else ()):
            if str(k).isdigit() and isinstance(v, (list, tuple)) and len(v) == 2 and type(v[0]) is int and type(v[1]) in (int, float) and 0 <= v[1] < 3600 and real(int(k), v[0]): self.stops[int(k)] = (v[0], float(v[1]))
    def dump(self): return dict(place=list(self.place) if self.place else None, ribbons=[list(p) for p in self.ribbons], opens={str(k): v for k, v in self.opens.items()}, stops={str(k): list(v) for k, v in self.stops.items()})
    def opened(self, surah):
        """A surah was opened."""
        if real(surah): self.opens[surah] = min(10**6, self.opens.get(surah, 0)+1)
    def at(self, surah, verse):
        """This is the verse in front of the reader now. True if that is news."""
        if not real(surah, verse) or self.place == (surah, verse): return False
        self.place = (surah, verse)
        if self.stops.get(surah, (0,))[0] != verse: self.stops[surah] = (verse, 0.)
        return True
    def heard_to(self, surah, verse, seconds):
        """The voice was stopped here, this far into the verse."""
        if real(surah, verse): self.place = (surah, verse); self.stops[surah] = (verse, round(max(0., float(seconds)), 2)); self.over = None
    def finished(self, surah):
        """Said to the end: next time it is opened at the beginning. Sitting on its last page afterwards does not count as stopping there."""
        self.stops.pop(surah, None); self.over = (surah, None)
    def start_again(self, surah): self.stops.pop(surah, None); self.over = self.glance = None; self.place = (surah, 1) if self.place and self.place[0] == surah else self.place
    def back_to(self, surah, first=1, last=999):
        """The verse to open a surah at: where it was left, if that is between these; else the first of them."""
        v = self.stops.get(surah, (first,))[0]; return v if first <= v <= last else first
    STAY = 20.                          # seconds
    def look(self, surah, verse, now):
        """This verse is at the top of the page (or is being said); now: time.monotonic(). True if the place has moved. A glance into another surah does not
        lose the place: it moves there only once a page has been turned, a verse has been said, or the page has been open for STAY seconds. Call it again now and then with the same verse."""
        if self.over and self.over[0] == surah:
            if self.over[1] in (None, verse): self.over = (surah, verse); return False
        self.over = None; g = self.glance
        if g is None or g[0] != surah: g = self.glance = (surah, verse, now)
        if self.place and self.place[0] == surah and verse >= self.place[1]: return self.at(surah, verse)      # further on in the surah they are reading
        return self.at(surah, verse) if g[1] != verse or now-g[2] >= self.STAY else False
    def closed(self): """The reading page has been left."""; self.glance = self.over = None
    def ribbon(self, surah, verse):
        """Leave a ribbon here, or take out the one that is here. True if there is one now."""
        p = (surah, verse)
        if p in self.ribbons: self.ribbons.remove(p); return False
        if not real(*p): return False
        self.ribbons = (self.ribbons+[p])[-MOST:]; return True
    def favourites(self, n=3):
        """The surahs opened most, at least twice each; the usual ones make up the number."""
        l = [k for k, v in sorted(self.opens.items(), key=lambda e: (-e[1], e[0])) if v > 1][:n]; return (l+[s for s in START if s not in l])[:n]

class Repeat:
    """Saying some verses over and over, to learn them. The reading page asks it, after each verse, which verse comes next.

        r = Repeat(first=12, last=14, each=3, whole=2, wait=True)
        verse = r.start()                 # 12
        verse, wait = r.after()           # 12 again; wait: leave a gap as long as the verse, for the listener to say it
        ...                               # None when it is all done
    """
    TIMES = (1, 3, 5, 10)
    def __init__(self, first, last, each=1, whole=1, wait=False): self.first, self.last = min(first, last), max(first, last); self.each, self.whole, self.wait = max(1, each), max(1, whole), bool(wait); self.start()
    def start(self): self.verse = self.first; self.said = 1; self.round = 1; self.over = False; return self.verse
    def after(self):
        """The verse to say now, and whether to wait first."""
        if self.over: return None, False
        if self.said < self.each: self.said += 1
        elif self.verse < self.last: self.verse += 1; self.said = 1
        elif self.round < self.whole: self.round += 1; self.verse = self.first; self.said = 1
        else: self.over = True; return None, self.wait
        return self.verse, self.wait
