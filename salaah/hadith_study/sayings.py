"""The hadiths: the app's own file, how it is laid out in the study, today's sheet, and the one you keep. No Qt.

Nothing here writes, shortens or corrects a hadith. The words are the app's own. Three things are laid over them, all of them drafts for a scholar:
data/chain.json says where the chain of narrators ends and the saying begins; data/today.json says which may come up as 'One for today'; and the short titles are in strings/."""
import datetime, json, os
from .qt import ASSETS
HEADINGS = ('faith', 'prayer', 'purification', 'fasting', 'charity', 'hajj', 'knowledge', 'character', 'family', 'community', 'daily', 'hereafter', 'marriage', 'business', 'justice', 'greetings', 'dress', 'health')
THINGS = dict(faith='mlamp', prayer='mat', purification='jug', fasting='dates', charity='coins', hajj='kaaba', knowledge='books', character='flowers', family='house', community='town', daily='meal', hereafter='glass', marriage='rings', business='stall', justice='scales', greetings='coffee', dress='tunic', health='honey')      # what stands in each niche

class Sayings:
    def __init__(self, items):
        """items: the list in the app's hadith.json."""
        def read(n):
            with open(os.path.join(ASSETS, 'data', n), encoding='utf-8') as f: return json.load(f)
        self.chain = read('chain.json'); self.items = {i['key']: i for i in items}; self.daily = [k for k in read('today.json') if k in self.items] or list(self.items)
    def under(self, heading): return [k for k, i in self.items.items() if heading in i['cats']]
    def heading(self, key): return self.items[key]['cats'][0]
    def parts(self, key):
        """The Arabic in two: the chain, and the saying. If the app's text has changed since the chain was marked, all of it is given as the saying."""
        t = self.items[key]['arabic']; n, first = self.chain.get(key, (0, '')); return (t[:n].strip(), t[n:].strip()) if n and t[n:n+len(first)] == first else ('', t)
    def meaning(self, key, lang):
        """The meaning in this language, or in English, and which of the two it is."""
        t = self.items[key]['text']; return (t[lang], lang) if t.get(lang) else (t['en'], 'en')
    def today(self, day=None): day = day or datetime.date.today(); return self.daily[(day.toordinal()*37) % len(self.daily)] if self.daily else None
def load(path):
    with open(path, encoding='utf-8') as f: return Sayings(json.load(f)['items'])
