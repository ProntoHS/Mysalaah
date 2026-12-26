"""Says a du'a, and knows which word it has got to.

    listen: the recording, once or several times, with a breath between.
    turns:  the recording, and then as long again and a little more in quiet for you to say it; and so on round. Nothing listens to you.

It plays through whatever player it is given: play(path, seconds) -> bool, stop(), position() -> seconds or None. Through is that for the app's own Recitation."""
import time
from .qt import QtCore, Signal
BREATH = .9             # seconds between one saying and the next
LONGER = 1.30           # your turn lasts this much longer than the recording
LATE = .50              # how long a player takes to begin to be heard, in seconds: set by ear on the mat

class Through:
    """The app's Recitation (salaah/audio.py), and its Span."""
    def __init__(self, recitation, span): self.r, self.span = recitation, span
    def play(self, path, seconds):
        from pathlib import Path
        return bool(self.r.play(Path(path), self.span(0., seconds)))
    def stop(self): self.r.stop()
    def position(self): return self.r.position()

class Voice(QtCore.QObject):
    word = Signal(int)              # the word that is being said, or -1
    changed = Signal()              # it has begun, stopped, or it is somebody else's turn
    def __init__(self, player=None, parent=None):
        super().__init__(parent); self.player = player; self.state = 'quiet'; self.at = -1; self.round = self.rounds = 0; self.mute = False; self.now = time.monotonic; self.timer = QtCore.QTimer(self); self.timer.setInterval(30); self.timer.timeout.connect(self.tick); self.clear()
    def clear(self): self.path = ''; self.times = []; self.secs = 0.; self.mine = False; self.began = 0.; self.heard = False
    @property
    def busy(self): return self.state != 'quiet'
    @property
    def part(self):
        """How far through this saying, 0 to 1."""
        if not self.busy or self.state == 'breath': return 0.
        return max(0., min(1., (self.now()-self.began)/(self.secs*(LONGER if self.state == 'turn' else 1.) or 1.)))
    def start(self, path, times, secs, rounds=1, turns=False):
        self.stop(quiet=True); self.path, self.times, self.secs, self.rounds, self.mine = path, times, secs, max(1, rounds), turns; self.round = 0; self.say(); self.timer.start()
    def say(self):
        self.round += 1; self.state = 'listen'; self.began = self.now(); self.heard = bool(self.player and self.path and self.player.play(self.path, self.secs+.3)); self.mute = not self.heard; self.light(-1); self.changed.emit()
    def light(self, i):
        if i != self.at: self.at = i; self.word.emit(i)
    def stop(self, quiet=False):
        was = self.busy; self.timer.stop()
        if self.heard and self.player: self.player.stop()
        self.state = 'quiet'; self.heard = False; self.light(-1)
        if was and not quiet: self.changed.emit()
    def tick(self):
        """Where it has got to. A sound that was wanted and could not be had still has its words lit, at the same pace."""
        now = self.now()
        if self.state == 'listen':
            t = now-self.began
            if self.heard:
                p = self.player.position()
                if t > self.secs+3 or p is None and t >= self.secs*.8 and t > .4 and t-LATE > (self.times[-1][1] if self.times else 0): return self.said()      # the player may be done a little before the last word has had its light
                if p is None and t > 1.5 and t < self.secs*.8: return self.stop()                         # somebody else has stopped it
                if p is None and .4 < t < min(1.6, self.secs*.8): self.player.stop(); self.heard = False; self.mute = True; self.changed.emit()      # it never sounded: there is no loudspeaker, perhaps. Go on in silence
                t = (p if p is not None else t)-LATE
            elif t > self.secs: return self.said()
            self.light(self.which(t))
        elif self.state == 'turn':
            t = (now-self.began)/LONGER
            if t > self.secs: return self.breathe()
            self.light(self.which(t))
        elif self.state == 'breath' and now-self.began > BREATH: self.say()
    def which(self, t):
        """The word at t seconds. Between two words it stays on the one before."""
        l = -1
        for i, (a, b) in enumerate(self.times):
            if t >= a: l = i
            else: break
        return -1 if l == len(self.times)-1 and l >= 0 and t > self.times[l][1]+.25 else l
    def said(self):
        if self.heard and self.player: self.player.stop()
        self.heard = False; self.light(-1)
        if self.mine: self.state = 'turn'; self.began = self.now(); self.changed.emit()
        else: self.breathe()
    def breathe(self):
        self.light(-1)
        if self.round >= self.rounds: self.stop()
        else: self.state = 'breath'; self.began = self.now(); self.changed.emit()
