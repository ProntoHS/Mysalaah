"""The du'as: the app's own file, where each word is in its recording, and which kind belongs to this time of day. No Qt.

Nothing here writes, shortens or corrects a du'a: the Arabic, the meaning, the title and the recording are the app's own. data/words.json says when each word is said. It was
worked out from the recordings, and is used only while the Arabic is as long as it was then; otherwise the app's own times are used."""
import datetime, json, os
from .qt import ASSETS
from .places import KINDS

class Duas:
    def __init__(self, items, sounds=''):
        """items: the list in the app's duas.json. sounds: the folder that its 'audio' names begin in (assets/audio)."""
        with open(os.path.join(ASSETS, 'data', 'words.json'), encoding='utf-8') as f: self.found = json.load(f)
        self.items = {i['key']: i for i in items}; self.sounds = sounds
    def under(self, kind): return [k for k, i in self.items.items() if kind in i['cats']]
    def kind(self, key): return next((c for c in self.items[key]['cats'] if c in KINDS), None)
    def title(self, key): return self.items[key].get('title') or ''
    def ref(self, key): return self.items[key].get('ref') or ''
    def words(self, key): return self.items[key]['arabic'].split()
    def meaning(self, key, lang):
        """The meaning in this language, or in English, and which of the two it is."""
        t = self.items[key]['text']; return (t[lang], lang) if t.get(lang) else (t.get('en', ''), 'en')
    def sound(self, key): a = self.items[key].get('audio'); return os.path.join(self.sounds, a) if a else ''
    def times(self, key):
        """[(from, to)] in seconds, one for each word."""
        w = self.words(key); f = self.found.get(key)
        if f and f['letters'] == len(' '.join(w)) and len(f['times']) == len(w): return [tuple(t) for t in f['times']]
        t = self.items[key].get('times') or []; return [(a/1000, b/1000) for a, b in t] if len(t) == len(w) else []
    def seconds(self, key): t = self.times(key); return max(self.items[key].get('seconds') or 0., t[-1][1]+.15 if t else 0.)
    def for_now(self, kind, day=None): l = self.under(kind); day = day or datetime.date.today(); return l[day.toordinal() % len(l)] if l else None

def moment(hour, times):
    """The kind of du'a for this time of day: hour, and times {'fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha'}, all in hours after midnight. A draft, for a scholar."""
    t = times; h = hour
    if h < t['fajr']-1: return 'sleep'
    if h < t['sunrise']: return 'waking'
    if h < t['dhuhr']: return 'morning'
    if h < t['asr']: return 'food'
    if h < t['isha']+.75: return 'evening'
    return 'sleep'
def load(path, sounds):
    with open(path, encoding='utf-8') as f: return Duas(json.load(f)['items'], sounds)
