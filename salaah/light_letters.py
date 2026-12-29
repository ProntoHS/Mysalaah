"""Light the Letters (made again for 3.53): lanterns over a sleeping town, and a voice that asks for one.

    Rules    the whole game with no Qt in it
    Screen   the night on the big screen; ``companion`` is the panel on the small one

The voice says a letter. The lanterns drift from side to side and come a little lower at every turn. The child
slides the lamp along the ground and lets go, and a beam of light goes straight up from it. The lantern with that
letter is lit, and one more light comes on in the town. A wrong one sways and says its own name, and the voice asks
again; after two wrong ones the right lantern begins to glow. A beam that meets nothing leaves a star in the sky.
When all twenty-eight are lit one big lantern comes, whose letter keeps changing. Caught on the right one three
times, it opens the door of the mosque.

There is no clock, no score, and nothing to lose: lanterns that have come low float up again. The letter asked for is
never SHOWN: its name is on the small screen in the family's own writing, for a grown-up who is helping and for a
child who cannot hear it. In "Learn the letters" the lanterns hang still and are only touched.

The town is Harry's own painting of the town at night in Ramadan (assets/special-days), and the lamp is from the
desk in his street of du'as. The voice is his recording, one file to a letter.
"""
from __future__ import annotations

import math
import random

from .light_letters_side import Board, Panel
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import mode as theme_mode, palette
from .winning import announce_if_won

#: The alphabet, in order.
LETTERS = tuple("ابتثجحخدذرزسشصضطظعغفقكلمنهوي")

#: Its recordings, in the same order: assets/light-letters/sounds/01-alif.wav ...
FILES = ("alif", "ba", "ta", "tha", "jeem", "hha", "kha", "dal", "dhal", "ra", "zay", "seen", "sheen", "sad", "dad",
         "tta", "zha", "ayn", "ghayn", "fa", "qaf", "kaf", "lam", "meem", "noon", "ha", "waw", "ya")

#: The letters' names. NEVER in Arabic script: a letter's Arabic name begins with the letter, so it
#: would print the answer beside the question. These are drafts and want a teacher's eye.
NAMES = {
    "latin": ("Alif", "Ba", "Ta", "Tha", "Jeem", "Ḥa", "Kha", "Dal", "Dhal", "Ra", "Zay", "Seen", "Sheen",
              "Ṣad", "Ḍad", "Ṭa", "Ẓa", "ʿAyn", "Ghayn", "Fa", "Qaf", "Kaf", "Lam", "Meem", "Noon", "Ha",
              "Waw", "Ya"),
    "ru": ("алиф", "ба", "та", "са", "джим", "ха", "хо", "даль", "заль", "ра", "зай", "син", "шин", "сад",
           "дад", "то", "зо", "айн", "гайн", "фа", "каф", "кяф", "лям", "мим", "нун", "хя", "вав", "йа"),
    "hi": ("अलिफ़", "बा", "ता", "सा", "जीम", "ह़ा", "ख़ा", "दाल", "ज़ाल", "रा", "ज़ै", "सीन", "शीन", "साद",
           "दाद", "त़ा", "ज़ा", "ऐन", "ग़ैन", "फ़ा", "क़ाफ़", "काफ़", "लाम", "मीम", "नून", "हा", "वाव", "या"),
    "bn": ("আলিফ", "বা", "তা", "ছা", "জীম", "হা", "খা", "দাল", "যাল", "রা", "যা", "সীন", "শীন", "ছোয়াদ",
           "দোয়াদ", "ত্বোয়া", "যোয়া", "আইন", "গাইন", "ফা", "ক্বাফ", "কাফ", "লাম", "মীম", "নূন", "হে",
           "ওয়াও", "ইয়া"),
}

#: Letters that share a shape, and letters a beginner hears as the same.
SHAPES = ("بتثني", "جحخ", "دذ", "رزو", "سش", "صض", "طظ", "عغ", "فق", "كل", "ال")
SOUNDS = ("تط", "سصث", "دض", "ذظز", "حهخ", "قك", "اع")
HOW_MANY = (3, 5, 7)          # lanterns at a time: all different, any, and many alike
#: How fast they drift, how much lower they come at a turn (dots of a picture 1920 wide), and how long the
#: big lantern shows one letter.
PACE = ((70., 40., 2.6), (105., 26., 2.0), (140., 18., 1.6))
LOWEST = 235.                 # how far down they come before they float up again
STEP, FLOAT = .6, 2.2         # seconds a step down takes, and the way up
CATCHES = 3
GRACE = .35                   # the big lantern's last letter still counts for so long
FIND, LEARN = "find", "learn"


def alike(a: str, b: str, families=SHAPES) -> bool:
    return any(a in f and b in f for f in families)


class Rules:
    """Which letters hang, which one is asked for, and which have been lit."""

    def __init__(self, rng: random.Random | None = None, many: int = 0, mode: str = FIND):
        self.rng = rng or random.Random()
        self.many, self.mode = many, mode        # many: a place in HOW_MANY
        self.restart()

    @property
    def finished(self) -> bool:
        return len(self.lit) == len(LETTERS) if self.mode == LEARN else self.catches >= CATCHES

    @property
    def places(self) -> int:
        return 7 if self.mode == LEARN else HOW_MANY[self.many]

    def restart(self) -> None:
        self.lit: list[str] = []                 # in the order they were lit
        self.misses = 0
        self.target = ""
        self.big, self.catches, self.clock, self.held, self.faces = False, 0, 0., 0., []
        self.drift, self.way, self.low, self.to, self.rising = 0., 1, 0., 0., False
        self.waiting = list(LETTERS)
        if self.mode == LEARN:                   # in order, seven at a time
            self.hung = self._seven()
            return
        self.rng.shuffle(self.waiting)
        self.hung = []
        while len(self.hung) < self.places:
            self.hung.append(self._another())
        self.ask()

    def _seven(self) -> list[str]:
        """The next of the alphabet, as they are read: the first is on the right."""
        return [self.waiting.pop(0) for _ in range(self.places)][::-1]

    def _another(self) -> str:
        """The next letter to hang. When all have hung, one that is lit already comes back, so there is always a choice."""
        others = [c for c in self.hung if c]
        there = [c for c in self.waiting if c not in others]
        if not there:
            there = [c for c in self.lit if c not in others]
            self.rng.shuffle(there)
        if self.many == 0:                       # nothing that looks or sounds like another
            good = [c for c in there if not any(alike(c, o) or alike(c, o, SOUNDS) for o in others)]
        elif self.many == 2:                     # and here on purpose
            good = [c for c in there if any(alike(c, o) for o in others)]
        else:
            good = there
        found = (good or there)[0]
        if found in self.waiting:
            self.waiting.remove(found)
        return found

    # ---------------------------------------------------------------- how they move
    def step(self, dt: float, room: float) -> None:
        """The row drifts [room] to either side of the middle, and comes a step lower at each turn."""
        if self.mode == LEARN or self.finished:
            return
        speed, lower, _ = PACE[self.many]
        self.drift += self.way * speed * dt
        if abs(self.drift) >= room:
            self.drift = room if self.drift > 0 else -room
            self.way = -1 if self.drift > 0 else 1
            if not self.big and not self.rising:
                self.to += lower
                if self.to > LOWEST:
                    self.to, self.rising = 0., True
        if self.low < self.to:
            self.low = min(self.to, self.low + lower / STEP * dt)
        elif self.low > self.to:
            self.low = max(self.to, self.low - LOWEST / FLOAT * dt)
        else:
            self.rising = False
        if self.big:
            if self.held > 0:
                self.held = max(0., self.held - dt)
            else:
                self.clock += dt

    # ---------------------------------------------------------------- the big lantern
    def face(self, back: float = 0.) -> str:
        """The letter that the big lantern shows, or showed a moment ago."""
        return self.faces[int(max(0., self.clock - back) / PACE[self.many][2]) % len(self.faces)] if self.faces else ""

    def _new_faces(self) -> None:
        """One to be caught, and three others that are easy to tell from it, or are not."""
        self.target = self.rng.choice([c for c in LETTERS if c != self.target])
        others = [c for c in LETTERS if c != self.target]
        self.rng.shuffle(others)
        near = lambda c: alike(c, self.target) or alike(c, self.target, SOUNDS)
        others.sort(key=near, reverse=self.many > 0)
        self.faces = others[:3]
        self.rng.shuffle(self.faces)
        self.faces.insert(self.rng.randint(1, 3), self.target)
        self.clock, self.misses = 0., 0

    def catch(self) -> tuple[str, str]:
        """The light has met the big lantern: ("right" or "wrong", the letter it was on)."""
        now = self.face()
        if self.target in (now, self.face(GRACE)):
            self.catches += 1
            self.clock = self.faces.index(self.target) * PACE[self.many][2]      # it stays on it
            self.held = 99.
            return "right", self.target
        self.misses += 1
        self.held = 1.6                          # long enough to hear its name
        return "wrong", now

    def ask(self) -> None:
        there = [c for c in self.hung if c not in self.lit and c != self.target]
        self.target = self.rng.choice(there or [c for c in self.hung if c not in self.lit]) if not self.finished else ""
        self.misses = 0

    def touch(self, letter: str) -> str:
        """"right", "wrong", or "again" for one that is alight already."""
        if letter not in self.hung or self.finished or self.big:
            return ""
        if self.mode == LEARN:
            if letter in self.lit:
                return "again"
            self.lit.append(letter)
            return "right"
        if letter == self.target:
            self.lit.append(letter)
            return "right"
        self.misses += 1
        return "wrong"

    def next(self) -> list[int]:
        """After a right one: the places where another lantern has been hung."""
        if self.finished:
            return []
        if self.mode == LEARN:
            if any(c not in self.lit for c in self.hung):
                return []
            self.hung = self._seven()
            return list(range(self.places))
        if self.big or len(self.lit) == len(LETTERS):
            if not self.big:
                self.big, self.hung, self.drift, self.low, self.to, self.rising = True, [], 0., 0., 0., False
            self.held = 0.
            self._new_faces()
            return [0]
        at = self.hung.index(self.target)
        self.hung[at] = ""
        self.hung[at] = self._another()
        self.ask()
        return [at]


# ------------------------------------------------------------------------------- drawing

ART = "light-letters"
PICTURES = ("town-dim", "town-lit", "lantern-dark", "lantern-lit", "lamp")
WIDE, TALL = 1920, 1080
STILL, BUSY = 66, 33             # ms from one picture to the next: only swaying, and while something happens
BEAM = 3000.                     # how fast the light goes up, dots a second
FADE = .30                       # and how long it is seen after it has arrived
RELOAD = .45
STARS = 40                       # misses that are kept in the sky
DAWN = 1.3                       # and a light in the town
MOVE = .60                       # a lantern on its way up or down
SWAY = 1.0
AGAIN = 13.0                     # with nobody touching it, the voice asks once more, twice at the most
ADMIRE = 5.0                     # how long the lit town is looked at before Well Done
LAMP = (748., 1052., 116., 211.) # the middle of its foot, and its size
REACH = 80.                      # how near it goes to either edge
BIG = 300                        # the big lantern's width
#: Lanterns hung at a time -> how wide each is, how far apart, how much lower the next one out hangs.
HANGING = {3: (250, 430, 34), 5: (216, 306, 20), 7: (188, 224, 11)}
LEARNING = (206, 262, 17)        # seven that hang still have the whole width
SHAPE = 440 / 320                # a lantern's picture, high for its width
GLASS = (.5, .605)               # the middle of its glass
#: The lights of the town, in the order they come on: the middle of each, and how far its light reaches.
HOUSES = ((100, 870, 105, 92), (1855, 864, 95, 92), (308, 868, 74, 74), (1489, 884, 82, 78), (539, 861, 58, 60), (1313, 862, 40, 58),
          (180, 872, 90, 86), (1768, 866, 90, 88), (443, 869, 54, 56), (1367, 816, 50, 52), (349, 868, 70, 72), (1430, 884, 84, 78),
          (79, 733, 44, 44), (1520, 768, 46, 46), (572, 860, 37, 56), (1400, 814, 48, 52), (472, 869, 54, 56), (481, 789, 38, 40),
          (521, 788, 38, 40))
MOSQUE = (((664, 575, 66, 235),), ((1214, 575, 66, 235),), ((698, 832, 92, 118),), ((1208, 832, 92, 118),), ((779, 832, 92, 118),),
          ((1132, 832, 92, 118),), ((952, 676, 190, 64),), ((868, 836, 96, 118),), ((1046, 836, 96, 118),))
LIGHTS = tuple((h,) for h in HOUSES) + MOSQUE       # one for each letter; DOOR is after them, and with it everything
DOOR = len(LIGHTS)


def ease(t: float) -> float:
    t = max(0., min(1., t))
    return t * t * (3 - 2 * t)


class Screen(QtWidgets.QWidget):
    leave = Signal()
    changed = Signal()
    won = Signal()

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.game = Rules()
        self.setObjectName("lightLettersMain")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.now = 0.0
        self.later: list[tuple] = []             # [when, what]: what is still to come of this turn
        self.said = ""                           # "", "right", "wrong", "again"
        self.named = ""                          # the letter that was said last
        self.picked: int | None = None           # the lantern the ring is on
        self.asked = 0
        self._art: dict = {}
        self._made: dict = {}
        self.was_there = self.part = QtGui.QRegion()
        self._ground: tuple | None = None
        self.quiet_since = 0.
        self.clear()
        self._elapsed = QtCore.QElapsedTimer()
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(STILL)
        self._timer.timeout.connect(self._tick)
        self._end = QtCore.QTimer(self)
        self._end.setSingleShot(True)
        self._end.timeout.connect(self._announce)
        self.companion = Panel(self)
        for name in ("title", "question", "name_shown", "status", "again_button", "find_button", "learn_button",
                     "new_button", "exit_button", "board", "many_buttons"):
            setattr(self, name, getattr(self.companion, name))
        self.changed.connect(self.retell)
        self.follow_theme()

    @staticmethod
    def playable(assets) -> bool:
        return all((assets / ART / f"{n}.webp").is_file() for n in PICTURES)

    def clear(self) -> None:
        """Everything that is on its way somewhere."""
        self.later = []
        self.beam: list | None = None            # [x, how high it is, where it ends, what it meets, when it got there]
        self.fired = -9.
        self.stars: list = []                    # beams that met nothing
        self.lamp = LAMP[0] if not hasattr(self, "lamp") else self.lamp
        self.held_down = False                   # a finger is on the lamp
        self.opened = False                      # the door
        self.swaying: dict = {}                  # place -> since when
        self.moving: dict = {}                   # place -> (since when, the letter going up)
        self.lighting: dict = {}                 # light -> since when
        self.shown_lit: set = set()              # places that are alight
        self.on: set = set()                     # lights that have been lit
        self.drawn: set = set()                  # and those that are in the picture of the town
        self.picked = None
        self.leaving: tuple | None = None        # the last row, going up
        self.boxes_before: list = []

    # ---------------------------------------------------------------- the voice
    def say(self, letter: str) -> bool:
        self.named = letter
        n = LETTERS.index(letter)
        return self.win.effects.say(self.win.assets / ART / "sounds" / f"{n + 1:02d}-{FILES[n]}.wav")

    def chime(self) -> None:
        self.win.effects.sound(self.win.assets / ART / "sounds" / "lit.wav")

    def ask(self) -> None:
        """The voice says the letter that is wanted."""
        if self.game.mode == FIND and self.game.target and not self.game.finished:
            self.say(self.game.target)
            self.quiet_since = self.now

    def say_again(self) -> None:
        """The big button, and the middle of the ring when it is on no lantern."""
        self.asked = 0
        if self.game.mode == FIND:
            if not self.busy:
                self.ask()
        elif self.named:
            self.say(self.named)

    def hear(self, letter: str) -> None:
        """A letter on the small screen's board: only said."""
        self.later = [x for x in self.later if x[2] != "ask"]
        self.say(letter)
        self.quiet_since = self.now

    def letter_name(self, letter: str) -> str:
        names = NAMES.get(self.win.pack.lang, NAMES["latin"])
        return names[LETTERS.index(letter)] if letter in LETTERS else ""

    # ---------------------------------------------------------------- playing
    @property
    def busy(self) -> bool:
        """Between a right letter and the next question."""
        return any(x[2] == "turn" for x in self.later)

    def after(self, seconds: float, what, kind: str = "turn") -> None:
        self.later.append((self.now + seconds, what, kind))

    def start_again(self) -> None:
        self._end.stop()
        self.game.restart()
        self.clear()
        self.said = self.named = ""
        self.asked = 0
        self.quiet_since = self.now
        self.moving = {i: (self.now + .09 * i, "") for i in range(self.game.places)}
        self.after(1.3, self.ask, "ask")
        self._ground = None
        self.changed.emit()
        announce_if_won(self, False)
        self._run()
        self.update()

    def choose_mode(self, mode: str) -> None:
        self.game.mode = mode
        self.start_again()

    def choose_many(self, many: int) -> None:
        self.game.many = many
        self.start_again()

    # ---- the lamp and its light
    def tip(self) -> float:
        """Where the beam leaves the lamp, in dots of the painting."""
        return LAMP[1] - LAMP[3] * .40

    def slide(self, x: float) -> None:
        """The lamp goes to where the finger is on this widget."""
        s, ox, _ = self.layout_of()
        self.lamp = max(REACH, min(WIDE - REACH, (x - ox) / s))
        self.picked = None

    def ready(self) -> bool:
        return not (self.busy or self.game.finished or self.moving or self.beam and self.beam[4] is None or self.now - self.fired < RELOAD)

    def fire(self) -> bool:
        """The light goes straight up from the lamp. What it meets is settled as it gets there: the lanterns are moving."""
        if not self.ready():
            return False
        self.fired = self.now
        self.beam = [self.lamp, self.tip(), None, None, None]
        self.asked = 0
        self.quiet_since = self.now
        self.win.effects.sound(self.win.assets / ART / "sounds" / "beam.wav")      # the old one, quieter than the voice
        self._run()
        return True

    def _fly(self, dt: float) -> None:
        b = self.beam
        if b[4] is not None:
            if self.now - b[4] > FADE:
                self.beam = None
            return
        s, ox, oy = self.layout_of()
        x, was = ox + b[0] * s, oy + b[1] * s
        b[1] -= BEAM * dt
        y = oy + b[1] * s
        for i in range(self.count()):
            box = self.at(i)[2]
            foot = box.top() + box.height() * .82
            if abs(x - box.center().x()) < box.width() * .43 and y <= foot and was >= box.top():
                b[1], b[3], b[4] = (foot - oy) / s, i, self.now
                self._met(i)
                return
        if y < -20:
            b[4] = self.now
            self.stars = self.stars[-STARS + 1:] + [(b[0], 26 + (len(self.stars) * 61 + int(b[0]) * 7) % 300)]

    def _met(self, place: int) -> None:
        if self.game.big:
            found, letter = self.game.catch()
        else:
            letter = self.game.hung[place]
            found = self.game.touch(letter)
        self.said = found
        self.later = [x for x in self.later if x[2] != "ask"]
        if found == "right":
            self.named = letter
            self._arrive(place, letter)
        elif found:
            self.swaying[place] = self.now
            self.say(letter)
            if found == "wrong":
                self.after(1.9, self.ask, "ask")
        self.changed.emit()

    def touch_lantern(self, place: int) -> None:
        """Learning, and the ring: the lamp goes under this one, and its light up to it."""
        s, ox, _ = self.layout_of()
        if self.ready():
            self.lamp = (self.lantern_box(place).center().x() - ox) / s
            self.fire()

    def _arrive(self, place: int, letter: str) -> None:
        if not self.game.big:
            self.shown_lit.add(place)
            self._light_up(len(self.game.lit) - 1)
        self.chime()
        self.after(.45, lambda: self.say(letter))
        learning = self.game.mode == LEARN and any(c not in self.game.lit for c in self.game.hung)
        self.after(.55 if learning else 1.7, self._go_on)
        self.changed.emit()

    def _light_up(self, light: int) -> None:
        self.on.add(light)
        self.lighting[light] = self.now

    def _go_on(self) -> None:
        if self.game.finished:
            self.shown_lit = set(range(self.count()))
            self._light_up(DOOR)
            self._end.start(int(ADMIRE * 1000))
            self.win.effects.play("finish")
            self.changed.emit()
            return
        old, was_big = list(self.game.hung), self.game.big
        new = self.game.next()
        if new:
            self.said = ""
            self.after(.7 if was_big else 2 * MOVE + .3, self.ask, "ask")
        if self.game.big and not was_big:        # all are alight: they go up together, and the big one comes
            self.leaving = (self.now, [(c, self.boxes_before[i]) for i, c in enumerate(old)])
            self.moving = {0: (self.now + .5, "")}
            self.shown_lit = set()
            self.picked = None
        elif not self.game.big:
            for n, place in enumerate(new):
                self.moving[place] = (self.now + .06 * n, old[place])
                self.shown_lit.discard(place)
        self.changed.emit()

    def takes_the_arrows(self) -> bool:
        """The ring's up and down go from lantern to lantern while a game is on, and are volume after it."""
        return not self.game.finished

    def press(self, action="") -> None:
        """The ring: up and down put the lamp under the next lantern, where it stays, and the middle sends the light."""
        from .buttons import BACK, LOUDER, QUIETER
        n = self.count()
        if action in (LOUDER, QUIETER):
            way = 1 if action == LOUDER else -1
            self.picked = max(0, min(n - 1, self.picked + way)) if self.picked is not None else 0 if way > 0 else n - 1
        elif action == BACK:
            self.picked = 0 if self.picked is None else (self.picked + 1) % n
        elif str(action).lower() in ("exit", "escape"):
            self.leave.emit()
            return
        elif self.picked is None:
            self.say_again()
        else:
            self.follow()
            self.fire()
        self.follow()
        self.update()

    def follow(self) -> None:
        """The lamp keeps under the lantern the ring has chosen, a little ahead, so that the light meets it."""
        if self.picked is not None and self.picked < self.count():
            s, ox, _ = self.layout_of()
            self.lamp = max(REACH, min(WIDE - REACH, (self.lantern_box(self.picked).center().x() - ox) / s))

    def _run(self) -> None:
        """Wake the picture. Never by starting the timer over: a sliding finger is told of more often than the timer
        rings, so it never rang, and the lamp stood still until the finger did."""
        if not self.isVisible():
            return
        if not self._timer.isActive():
            self._elapsed.restart()
            self._timer.start(BUSY)
        elif self._timer.interval() != BUSY:
            self._timer.setInterval(BUSY)

    def _tick(self) -> None:
        dt = min(.12, self._elapsed.restart() / 1000)
        if not getattr(self.win, "asleep", False):
            self.advance(dt)

    def advance(self, dt: float) -> None:
        """The timer calls it; so can a test."""
        self.now += dt
        self.boxes_before = [self.at(i)[2] for i in range(self.count())]
        if not self.game.finished and not self.moving.get(0, (0, 1))[1] == "":      # not while a new row is coming down
            self.game.step(dt, self.room())
        if self.game.big and self.game.finished:           # to the middle, over the open door
            self.game.drift *= max(0., 1 - 2.2 * dt)
        self.follow()
        if self.beam:
            self._fly(dt)
        for x in sorted([x for x in self.later if x[0] <= self.now], key=lambda x: x[0]):
            if x in self.later:
                self.later.remove(x)
                x[1]()
        self.swaying = {k: t for k, t in self.swaying.items() if self.now - t < SWAY}
        self.moving = {k: v for k, v in self.moving.items() if self.now - v[0] < (2 if v[1] else 1) * MOVE}
        self.lighting = {k: t for k, t in self.lighting.items() if self.now - t < DAWN}
        if self.leaving and self.now - self.leaving[0] > MOVE + .1:
            self.leaving = None
        if self.game.mode == FIND and not self.later and self.asked < 2 and self.now - self.quiet_since > AGAIN:
            self.asked += 1
            self.ask()
        going = self.beam or self.swaying or self.moving or self.lighting or self.later or self.held_down or self.game.mode == FIND
        want = BUSY if going else STILL
        if self._timer.interval() != want:
            self._timer.setInterval(want)
        there = self.dirty()                     # and where everything was: a finger may have moved the lamp since
        self.part, self.was_there = self.was_there.united(there), there
        self.update(self.part)

    def _announce(self) -> None:
        announce_if_won(self, self.game.finished)

    def showEvent(self, event):
        self.win.effects.arm()
        self.follow_theme()
        super().showEvent(event)
        if not self.later and not self.game.finished:
            self.after(.8, self.ask, "ask")
        self._run()

    def hideEvent(self, event):
        self._timer.stop()
        self._end.stop()
        self.win.effects.hush()
        super().hideEvent(event)

    # ---------------------------------------------------------------- fingers
    def layout_of(self) -> tuple[float, float, float]:
        """(scale, x, y) from the painting to this widget. It fills it: what is lost is empty sky at the top."""
        w, h = max(1, self.width()), max(1, self.height())
        s = max(w / WIDE, h / TALL)
        return s, (w - WIDE * s) / 2, h - TALL * s

    def count(self) -> int:
        return 1 if self.game.big else self.game.places

    def shape(self) -> tuple:
        return (BIG, 0, 0) if self.game.big else LEARNING if self.game.mode == LEARN else HANGING[self.game.places]

    def room(self) -> float:
        """How far the row can drift to either side."""
        wide, apart, _ = self.shape()
        return (WIDE - wide - (self.count() - 1) * apart) / 2 - 26

    def lantern_box(self, place: int) -> QtCore.QRectF:
        """Where a lantern hangs now, but for its swaying. They hang from the top of the page, not of the painting."""
        n = self.count()
        wide, apart, drop = self.shape()
        s, ox, _ = self.layout_of()
        k = min(s, self.width() / WIDE)
        out = place - (n - 1) / 2
        x = self.width() / 2 + (out * apart + self.game.drift) * k
        y = (16 + drop * abs(out) ** 1.35 + self.game.low) * k
        return QtCore.QRectF(round(x - wide * k / 2), round(y), round(wide * k), round(wide * SHAPE * k))      # whole dots are drawn much faster

    def lamp_box(self) -> QtCore.QRectF:
        s, ox, oy = self.layout_of()
        _, y, w, h = LAMP
        x = self.lamp
        return QtCore.QRectF(ox + (x - w / 2) * s, oy + (y - h) * s, w * s, h * s)

    def finger(self, at, how: str) -> None:
        """"down", "moved" or "up". The lamp goes where the finger goes, and letting go sends the light."""
        if self.game.finished:
            return
        if self.game.mode == LEARN:
            if how == "down":
                for i in range(self.count()):
                    box = self.lantern_box(i)
                    if box.adjusted(-box.width() * .12, -box.height(), box.width() * .12, box.height() * .10).contains(at):
                        self.picked = None
                        self.touch_lantern(i)
            return
        if how == "down":
            self.held_down = True
        if self.held_down:
            self.slide(at.x())
            if how == "up":
                self.held_down = False
                self.fire()
        self._run()

    def mousePressEvent(self, event):
        self.finger(event.position(), "down")

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.finger(event.position(), "moved")

    def mouseReleaseEvent(self, event):
        self.finger(event.position(), "up")

    def event(self, event):
        kinds = {QtCore.QEvent.Type.TouchBegin: "down", QtCore.QEvent.Type.TouchUpdate: "moved", QtCore.QEvent.Type.TouchEnd: "up"}
        if event.type() in kinds:
            if event.points():
                self.finger(event.points()[0].position(), kinds[event.type()])
            event.accept()
            return True
        if event.type() == QtCore.QEvent.Type.TouchCancel:
            self.held_down = False
        return super().event(event)

    # ---------------------------------------------------------------- painting
    def retell(self) -> None:
        self.companion.retell()

    def follow_theme(self) -> None:
        self._made.clear()
        self._ground = None
        self.companion.follow_theme()
        self.update()

    @staticmethod
    def painted() -> bool:
        return theme_mode() in ("colour", "night")

    def art(self, name: str) -> QtGui.QImage:
        if name not in self._art:
            self._art[name] = QtGui.QImage(str(self.win.assets / ART / f"{name}.webp")).convertToFormat(
                QtGui.QImage.Format.Format_RGB32 if name.startswith("town") else QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        return self._art[name]

    def ground(self) -> QtGui.QPixmap:
        """The town with the lights that are on. A light is put into it once, when it has come all the way up."""
        size = (max(1, self.width()), max(1, self.height()))
        if self._ground is None or self._ground[0] != size or not self.drawn <= self.on:
            made = QtGui.QPixmap(*size)
            q = QtGui.QPainter(made)
            if self.painted():
                s, ox, oy = self.layout_of()
                q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
                q.drawImage(QtCore.QRectF(ox, oy, WIDE * s, TALL * s), self.art("town-dim"))
            else:
                q.fillRect(made.rect(), QtGui.QColor(palette().paper))
                for i in range(len(LETTERS)):
                    self._window(q, i, False)
            q.end()
            self._ground = (size, made)
            self.drawn = set()
        for i in sorted(self.on - self.drawn - set(self.lighting)):
            q = QtGui.QPainter(self._ground[1])
            self._light(q, i, 1.)
            q.end()
            self.drawn.add(i)
        return self._ground[1]

    def _window(self, q, i: int, lit: bool) -> None:
        """The black and white themes: twenty-eight little windows along the foot."""
        k = self.width() / WIDE
        ink = QtGui.QColor(palette().ink)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        q.setPen(QtGui.QPen(ink, 4 * k))
        q.setBrush(ink if lit else Qt.BrushStyle.NoBrush)
        path = QtGui.QPainterPath()
        x, y = (WIDE / 2 + (i - 13.5) * 62) * k, self.height() - 120 * k
        path.moveTo(x - 18 * k, y + 32 * k)
        path.lineTo(x - 18 * k, y)
        path.quadTo(x - 18 * k, y - 18 * k, x, y - 30 * k)
        path.quadTo(x + 18 * k, y - 18 * k, x + 18 * k, y)
        path.lineTo(x + 18 * k, y + 32 * k)
        path.closeSubpath()
        q.drawPath(path)

    def light_boxes(self, i: int) -> list:
        """The parts of the page that one light changes."""
        if not self.painted() and i < DOOR:
            k = self.width() / WIDE
            return [QtCore.QRectF((WIDE / 2 + (i - 13.5) * 62 - 24) * k, self.height() - 156 * k, 48 * k, 76 * k)]
        if i >= DOOR:
            return [QtCore.QRectF(self.rect())]
        s, ox, oy = self.layout_of()
        return [QtCore.QRectF(ox + (x - a) * s, oy + (y - b) * s, 2 * a * s, 2 * b * s) for x, y, a, b in LIGHTS[i]]

    def _light(self, q, i: int, how: float) -> None:
        """Light number [i] of the town, coming on: 0 to 1."""
        if not self.painted():
            if how > .5 and i < DOOR:
                self._window(q, i, True)
            return
        s, ox, oy = self.layout_of()
        lit = self.art("town-lit")
        q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        if i >= DOOR:
            q.setOpacity(how)
            q.drawImage(QtCore.QRectF(ox, oy, WIDE * s, TALL * s), lit)
            q.setOpacity(1.)
            return
        for x, y, a, b in LIGHTS[i]:
            key = ("light", x, y)
            if key not in self._made:
                piece = lit.copy(int(x - a), int(y - b), 2 * a, 2 * b).convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                p = QtGui.QPainter(piece)
                p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_DestinationIn)
                p.translate(a, b)
                p.scale(a, b)
                fade = QtGui.QRadialGradient(0, 0, 1)
                for at, k in ((0, 1.), (.38, 1.), (.55, .80), (.75, .36), (.90, .08), (1, 0.)):
                    fade.setColorAt(at, QtGui.QColor(0, 0, 0, int(255 * k)))
                p.fillRect(QtCore.QRectF(-1, -1, 2, 2), fade)
                p.end()
                self._made[key] = piece
            q.setOpacity(how)
            q.drawImage(QtCore.QRectF(ox + int(x - a) * s, oy + int(y - b) * s, 2 * a * s, 2 * b * s), self._made[key])
            q.setOpacity(1.)

    def glyph(self, letter: str) -> QtGui.QPainterPath:
        """A letter, about its own middle and not the line's: a letter with dots under it would hang low."""
        font = QtGui.QFont(Fonts.families.get("arabic") or Fonts.for_panel(letter))
        font.setPixelSize(100)
        font.setBold(True)
        path = QtGui.QPainterPath()
        path.addText(0, 0, font, letter)
        box = path.boundingRect()
        k = min(1.5, 112 / max(1, box.width()), 122 / max(1, box.height()))
        return QtGui.QTransform().scale(k, k).translate(-box.center().x(), -box.center().y()).map(path)

    def lantern(self, letter: str, lit: bool, wide: int) -> QtGui.QPixmap:
        """One lantern with its letter, ready to be put on the page."""
        key = ("lantern", letter, lit, wide)
        if key not in self._made:
            if sum(k[0] == "lantern" for k in self._made) > 24:
                self._made = {k: v for k, v in self._made.items() if k[0] != "lantern"}
            made = QtGui.QPixmap(wide, round(wide * SHAPE))
            made.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(made)
            q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            k = wide / 320
            if self.painted():
                big = self.art("lantern-lit" if lit else "lantern-dark")
                q.drawImage(0, 0, big.scaled(made.width(), made.height(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
                ink = QtGui.QColor("#3a1d08" if lit else "#1c2626")
            else:
                c = palette()
                ink, back = QtGui.QColor(c.ink), QtGui.QColor(c.paper)
                q.setPen(QtGui.QPen(ink, 9 * k))
                q.setBrush(ink if lit else back)
                q.drawEllipse(QtCore.QRectF(44 * k, 140 * k, 232 * k, 226 * k))
                q.setBrush(ink)
                q.drawRoundedRect(QtCore.QRectF(66 * k, 128 * k, 188 * k, 20 * k), 6 * k, 6 * k)
                q.drawRoundedRect(QtCore.QRectF(84 * k, 354 * k, 152 * k, 20 * k), 6 * k, 6 * k)
                q.setBrush(back)
                q.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x * k, y * k) for x, y in ((72, 126), (160, 52), (248, 126))]))
                q.drawEllipse(QtCore.QPointF(160 * k, 30 * k), 14 * k, 14 * k)
                ink = back if lit else ink
            q.translate(wide * GLASS[0], made.height() * GLASS[1])
            q.scale(k, k)
            q.fillPath(self.glyph(letter), ink)
            q.end()
            self._made[key] = made
        return self._made[key]

    def halo(self, wide: int) -> QtGui.QPixmap:
        key = ("halo", wide)
        if key not in self._made:
            made = QtGui.QPixmap(wide, wide)
            made.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(made)
            g = QtGui.QRadialGradient(wide / 2, wide / 2, wide / 2)
            for at, a in ((0, 150), (.35, 105), (.6, 42), (.82, 10), (1, 0)):
                g.setColorAt(at, QtGui.QColor(255, 196, 96, a))
            q.fillRect(made.rect(), g)
            q.end()
            self._made[key] = made
        return self._made[key]

    def at(self, place: int) -> tuple:
        """(letter, lit, box) of what hangs in this place now, wherever it has got to."""
        box = self.lantern_box(place)
        letter, lit = (self.game.face(), self.game.held > 5 or self.game.finished) if self.game.big else (self.game.hung[place], place in self.shown_lit)
        far = box.bottom() + 30
        if place in self.moving:
            since, old = self.moving[place]
            t = (self.now - since) / MOVE
            if old and t < 1:                   # the lit one goes up
                return old, True, box.translated(0, round(-far * ease(t)))
            box = box.translated(0, round(-far * (1 - ease(t - (1 if old else 0)))))
            return letter, False, box
        k = min(1.3, box.width() / 200)
        x = math.sin(self.now * .8 + place * 1.9) * 4 * k if self.game.mode == LEARN else 0.
        if place in self.swaying:
            t = self.now - self.swaying[place]
            x += math.sin(t * 13) * 20 * k * max(0., 1 - t / SWAY)
        return letter, lit, box.translated(round(x), 0)

    def beam_box(self) -> QtCore.QRectF:
        s, ox, oy = self.layout_of()
        x, top = ox + self.beam[0] * s, oy + self.beam[1] * s
        return QtCore.QRectF(x - 34 * s, max(-10., top), 68 * s, max(0., oy + self.tip() * s - max(-10., top)))

    def dirty(self) -> QtGui.QRegion:
        """What may look different in the next picture."""
        r = QtGui.QRegion()
        for i in range(self.count()):
            letter, lit, box = self.at(i)
            m = box.width() * .55 if lit or i in self.moving or self.helping() else 6
            r += QtCore.QRectF(box.x() - m, 0, box.width() + 2 * m, max(0., box.bottom() + m)).toAlignedRect()
        if self.leaving:
            r += QtCore.QRectF(0, 0, self.width(), max(b.bottom() + b.width() * .55 for _, b in self.leaving[1])).toAlignedRect()
        lamp = self.lamp_box()
        r += lamp.adjusted(-lamp.width(), -lamp.width() * .3, lamp.width(), lamp.width() * .3).toAlignedRect()
        if self.beam:
            box = self.beam_box()
            k = box.width() * 1.6
            r += box.toAlignedRect()
            r += QtCore.QRectF(box.center().x() - k, box.top() - k, 2 * k, 2 * k).toAlignedRect()
        for i in self.lighting:
            for box in self.light_boxes(i):
                r += box.toAlignedRect()
        return r

    def helping(self) -> bool:
        return self.game.mode == FIND and self.game.misses >= 2 and not self.busy

    def paintEvent(self, event):
        ground = self.ground()
        q = QtGui.QPainter(self)
        q.drawPixmap(event.rect(), ground, event.rect())       # Qt has clipped it to what changed
        for i, since in self.lighting.items():
            self._light(q, i, ease((self.now - since) / DAWN))
        q.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        painted = self.painted()
        s, ox, _ = self.layout_of()
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QtGui.QColor(255, 232, 178, 215) if painted else QtGui.QColor(palette().ink))
        for n, (x, y) in enumerate(self.stars):
            q.drawEllipse(QtCore.QPointF(ox + x * s, y * s), (2.4 + n % 3 * .7) * s, (2.4 + n % 3 * .7) * s)
        if self.beam:
            self._draw_beam(q)
        lamp = self.lamp_box()
        if painted:
            wide = round(lamp.width() * 2.9)
            bright = max(0., 1 - (self.now - self.fired) / .4)
            q.setOpacity(min(1., .72 + .10 * math.sin(self.now * 5.1) * math.sin(self.now * 2.3) + .3 * bright))
            q.drawPixmap(QtCore.QPoint(round(lamp.center().x() - wide / 2), round(lamp.top() + lamp.height() * .62 - wide / 2)), self.halo(wide))
            q.setOpacity(1.)
            q.drawPixmap(lamp.topLeft().toPoint(), self.lamp_picture())
        else:
            self._line_lamp(q, lamp)
        if self.leaving:
            up = ease((self.now - self.leaving[0]) / MOVE)
            for letter, box in self.leaving[1]:
                self._draw_lantern(q, -1, letter, True, box.translated(0, round(-(box.bottom() + 40) * up)), False)
        for i in range(self.count()):
            letter, lit, box = self.at(i)
            if box.bottom() >= -4:
                self._draw_lantern(q, i, letter, lit, box, self.helping() and letter == self.game.target)
        if self.beam and painted:                                    # its head, and where it met the lantern
            box, wide = self.beam_box(), round((110 if self.beam[3] is None else 190) * s)
            q.setOpacity(1. if self.beam[4] is None else max(0., 1 - (self.now - self.beam[4]) / FADE))
            q.drawPixmap(QtCore.QPoint(round(box.center().x() - wide / 2), round(box.top() - wide / 2)), self.halo(wide))
            q.setOpacity(1.)
        q.end()

    def _draw_beam(self, q) -> None:
        box = self.beam_box()
        left = 1. if self.beam[4] is None else max(0., 1 - (self.now - self.beam[4]) / FADE)
        if not self.painted():
            q.fillRect(box.adjusted(box.width() * .42, 0, -box.width() * .42, 0), QtGui.QColor(palette().ink))
            return
        g = QtGui.QLinearGradient(box.left(), 0, box.right(), 0)
        for at, c, a in ((0, "#ffb347", 0), (.24, "#ffb347", 46), (.40, "#ffc861", 150), (.455, "#fff0b8", 245), (.5, "#fffdf0", 255),
                         (.545, "#fff0b8", 245), (.60, "#ffc861", 150), (.76, "#ffb347", 46), (1, "#ffb347", 0)):
            colour = QtGui.QColor(c)
            colour.setAlpha(int(a * left))
            g.setColorAt(at, colour)
        q.fillRect(box, g)

    def lamp_picture(self) -> QtGui.QPixmap:
        box = self.lamp_box()
        key = ("lamp", round(box.width()))
        if key not in self._made:
            self._made[key] = QtGui.QPixmap.fromImage(self.art("lamp").scaled(round(box.width()), round(box.height()),
                                                                              Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
        return self._made[key]

    def _line_lamp(self, q, box) -> None:
        """The black and white themes' lamp."""
        k, ink = box.width() / 116, QtGui.QColor(palette().ink)
        q.save()
        q.translate(box.topLeft())
        q.scale(k, k)
        q.setPen(QtGui.QPen(ink, 5))
        q.setBrush(QtGui.QColor(palette().paper))
        q.drawArc(QtCore.QRectF(18, 8, 80, 130), 0, 180 * 16)
        q.drawRoundedRect(QtCore.QRectF(26, 78, 64, 92), 26, 26)
        q.setBrush(ink)
        q.drawEllipse(QtCore.QRectF(47, 108, 22, 40))
        q.drawRoundedRect(QtCore.QRectF(16, 172, 84, 32), 8, 8)
        q.drawRoundedRect(QtCore.QRectF(34, 58, 48, 18), 6, 6)
        q.restore()

    def _draw_lantern(self, q, i: int, letter: str, lit: bool, box, helped: bool) -> None:
        painted = self.painted()
        cord = QtGui.QColor("#8a6b34") if painted else QtGui.QColor(palette().ink)
        k = box.width() / 320
        still = self.lantern_box(i).center().x() if i >= 0 else box.center().x()
        q.setPen(QtGui.QPen(cord, max(1.5, 4.5 * k)))
        q.drawLine(QtCore.QPointF(still, -4), QtCore.QPointF(box.center().x(), box.top() + 12 * k))
        if painted and (lit or helped or self.game.big and self.game.catches and i == 0):
            wide = round(box.width() * 2.0)
            q.setOpacity(1. if lit else .45 + .35 * math.sin(self.now * 3.2) if helped else .25 * self.game.catches)
            q.drawPixmap(QtCore.QPoint(round(box.center().x() - wide / 2), round(box.top() + box.height() * .58 - wide / 2)), self.halo(wide))
            q.setOpacity(1.)
        if i == self.picked and i >= 0 or helped and not painted:
            q.setPen(QtGui.QPen(QtGui.QColor("#ffd98a") if painted else cord, 7 * k))
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawRoundedRect(box.adjusted(4 * k, 4 * k, -4 * k, 0), 60 * k, 60 * k)
        q.drawPixmap(box.topLeft().toPoint(), self.lantern(letter, lit, round(box.width())))
