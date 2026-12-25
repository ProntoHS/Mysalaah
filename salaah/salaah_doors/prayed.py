"""Which parts of each prayer have been prayed today. Only the mat sees it: it lights the lamps, and nothing is counted or kept.

A new day begins at Fajr and not at midnight, so Isha and Witr prayed late in the night still belong to the day before.
"""
from datetime import datetime, timedelta

class Prayed:
    def __init__(self, saved=None):
        self.day = ''; self.parts = {}
        try:
            if isinstance(saved['day'], str): self.parts = {str(p): sorted({int(i) for i in l if 0 <= int(i) < 20}) for p, l in saved['parts'].items()}; self.day = saved['day']
        except (KeyError, TypeError, ValueError, AttributeError): self.day, self.parts = '', {}
    @staticmethod
    def day_of(now, fajr):
        """fajr: today's Fajr, as a datetime or a time; None counts from midnight."""
        at = fajr.time() if isinstance(fajr, datetime) else fajr; d = now.date()
        return str(d-timedelta(days=1) if at is not None and now.time() < at else d)
    def mark(self, prayer, part, now, fajr=None):
        """This part has been prayed to the end. part: counted from 0."""
        self.today(prayer, now, fajr); l = self.parts.setdefault(prayer, [])
        if part not in l: l.append(int(part)); l.sort()
    def today(self, prayer, now, fajr=None):
        """The parts of this prayer already prayed today."""
        d = self.day_of(now, fajr)
        if d != self.day: self.day, self.parts = d, {}
        return set(self.parts.get(prayer, ()))
    def dump(self): return dict(day=self.day, parts={k: list(v) for k, v in self.parts.items() if v})
