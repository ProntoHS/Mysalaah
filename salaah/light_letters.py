"""Light the Letters: the seventh children's game (3.23).

Plates carrying Arabic letters drift across the night and step down. The side screen asks for one
letter by NAME; the child slides the lamp under it and lets go, and the lamp sends up light. The right
letter lights and becomes a star. After the last wave a big lantern changes letters and has to be
caught on the right one three times.

Nothing is shot, breaks or gets hurt: the light LIGHTS the letter.

`Rules` is the whole game with no Qt in it, in the 1920x1080 coordinates the artwork was drawn at,
moved on by `step(seconds)`. `Screen` only draws it and feeds it fingers and ring presses.
"""
from __future__ import annotations

import json
import random

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import mode as theme_mode, palette
from .winning import announce_if_won

#: The alphabet, in order. A wave takes the next few, so the letters that differ only by their dots
#: are on the screen together, which is the thing a child has to learn to see.
LETTERS = tuple("ابتثجحخدذرزسشصضطظعغفقكلمنهوي")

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

#: Letters that share a shape, for the big lantern to choose its decoys from.
SHAPES = ("بتثني", "جحخ", "دذ", "رزو", "سش", "صض", "طظ", "عغ", "فق", "كل", "مه", "ال")

#: Letters to a wave, and how fast the plates drift (pixels a second at 1920 wide). ONE ROW at every
#: level since 3.26: medium is one letter more and half as fast again, expert two more and twice.
LEVELS = (("beginner", 6, 70.0), ("medium", 7, 105.0), ("expert", 8, 140.0))

WIDE, TALL = 1920, 1080
PLATE = 150
GAP = 170                  # centre to centre, both ways
TOP = 185                  # the first row's centre
EDGE = 40                  # how close the block comes to either side before stepping down
STEP_DOWN = 40
DANGER = 880               # a plate's foot here and the letters have reached the lamp
LAMP_TOP = 872             # where the 180x200 lamp frame sits
TIP = LAMP_TOP + 16        # the flame tip: where the light starts
BEAM_SPEED = 1900.0
BEAMS = 4
RELOAD = 0.45
FLAMES = 3
BOSS_HITS = 3
BOSS_Y = 330
BOSS_SIZE = 330
BOSS_HELD = 1.8            # how long the big lantern shows one letter


class Plate:
    def __init__(self, letter: str, col: int, row: int):
        self.letter, self.col, self.row = letter, col, row
        self.shake = 0.0


class Rules:
    def __init__(self, rng: random.Random | None = None, level: int = 0):
        self.rng = rng or random.Random()
        self.level = level
        self.restart()

    # ---------------------------------------------------------------- the shape of a game
    @property
    def per_wave(self) -> int:
        return LEVELS[self.level][1]

    @property
    def waves(self) -> int:
        """Enough waves to meet all twenty-eight letters."""
        return -(-len(LETTERS) // self.per_wave)

    def letters_of(self, wave: int) -> list[str]:
        start = wave * self.per_wave
        return [LETTERS[(start + i) % len(LETTERS)] for i in range(self.per_wave)]

    def restart(self) -> None:
        self.wave = 0
        self.score = 0
        self.flames = FLAMES
        self.beams: list[list[float]] = []      # [x, head_y, time left after hitting or -1]
        self.lamp = WIDE / 2
        self.locked: int | None = None          # the column the ring has the lamp following
        self.reload = 0.0
        self.boss = False
        self.boss_hits = 0
        self.won = False
        self.lost = False
        self.last = ""                          # "right", "wrong", "flame", "boss"
        self.target = ""
        self.start_wave()

    @property
    def finished(self) -> bool:
        return self.won or self.lost

    def start_wave(self, letters: list[str] | None = None) -> None:
        """A block of plates at the top. [letters] are the ones still to light, after a lost flame."""
        letters = list(letters if letters is not None else self.letters_of(self.wave))
        self.rng.shuffle(letters)
        self.total = self.per_wave
        self.plates = [Plate(c, i, 0) for i, c in enumerate(letters)]
        self.x = (WIDE - self.block_width) / 2
        self.y = float(TOP)
        self.way = 1
        self.beams = []
        self.locked = None
        self.ask()

    @property
    def block_width(self) -> float:
        return (self.per_wave - 1) * GAP + PLATE

    def centre(self, plate: Plate) -> tuple[float, float]:
        return self.x + PLATE / 2 + plate.col * GAP, self.y + plate.row * GAP

    def lowest(self) -> list[Plate]:
        """The plate at the foot of each column: the only ones light can reach."""
        foot: dict[int, Plate] = {}
        for p in self.plates:
            if p.col not in foot or p.row > foot[p.col].row:
                foot[p.col] = p
        return [foot[c] for c in sorted(foot)]

    def ask(self) -> None:
        """Only ever ask for a letter that can be reached: a wrong one stays where it is, so a
        target behind it could never be lit."""
        choices = [p.letter for p in self.lowest()]
        self.target = self.rng.choice(choices) if choices else ""

    # ---------------------------------------------------------------- what the child does
    def move(self, x: float) -> None:
        self.locked = None
        self.lamp = min(WIDE - 90.0, max(90.0, float(x)))

    def hop(self) -> None:
        """The ring's second button: under the next column, and stay under it as it drifts."""
        if self.finished:
            return
        if self.boss:
            self.locked = 0
            return
        cols = [p.col for p in self.lowest()]
        if not cols:
            return
        after = [c for c in cols if self.locked is None or c > self.locked]
        self.locked = after[0] if after else cols[0]
        self.follow()

    def nudge(self, way: int) -> None:
        """The ring's up and down: one column along (1 right, -1 left), and stay under it. It
        stops at the last column rather than going round."""
        if self.finished:
            return
        if self.boss:
            self.locked = 0
            self.follow()
            return
        cols = [p.col for p in self.lowest()]
        if not cols:
            return
        if self.locked is None:
            # From wherever a finger left it, to the next column that way.
            here = (self.lamp - self.x - PLATE / 2) / GAP
        else:
            here = self.locked
        onward = [c for c in cols if (c - here) * way > 0.05]
        if onward:
            self.locked = min(onward) if way > 0 else max(onward)
        else:
            self.locked = max(cols) if way > 0 else min(cols)
        self.follow()

    def follow(self) -> None:
        if self.locked is None:
            return
        if self.boss:
            self.lamp = self.boss_x
        else:
            self.lamp = self.x + PLATE / 2 + self.locked * GAP

    def fire(self) -> bool:
        if self.finished or self.reload > 0 or len(self.beams) >= BEAMS:
            return False
        self.beams.append([self.lamp, float(TIP), -1.0])
        self.reload = RELOAD
        return True

    # ---------------------------------------------------------------- time passing
    def step(self, dt: float) -> list[tuple]:
        """Move everything on. Returns what happened, for the screen to animate."""
        if self.finished:
            return []
        happened: list[tuple] = []
        self.reload = max(0.0, self.reload - dt)
        if self.boss:
            self._step_boss(dt)
        else:
            self._step_plates(dt)
        self.follow()
        for beam in list(self.beams):
            if beam[2] >= 0:
                beam[2] -= dt
                if beam[2] <= 0:
                    self.beams.remove(beam)
                continue
            was = beam[1]
            beam[1] -= BEAM_SPEED * dt
            if self.boss:
                self._strike_boss(beam, was, happened)
            else:
                self._strike(beam, was, happened)
            if beam[1] < 0:
                self.beams.remove(beam)
        if not self.boss and not self.finished and self.plates:
            foot = max(self.y + p.row * GAP + PLATE / 2 for p in self.plates)
            if foot >= DANGER:
                self._lose_a_flame(happened)
        return happened

    def _step_plates(self, dt: float) -> None:
        for p in self.plates:
            p.shake = max(0.0, p.shake - dt)
        if not self.plates:
            return
        speed = LEVELS[self.level][2] * (1.0 + 0.8 * (1 - len(self.plates) / self.total))
        self.x += self.way * speed * dt
        left = self.x + min(p.col for p in self.plates) * GAP
        right = self.x + max(p.col for p in self.plates) * GAP + PLATE
        if self.way > 0 and right >= WIDE - EDGE:
            self.x -= right - (WIDE - EDGE)
            self.way, self.y = -1, self.y + STEP_DOWN
        elif self.way < 0 and left <= EDGE:
            self.x += EDGE - left
            self.way, self.y = 1, self.y + STEP_DOWN

    def _strike(self, beam, was: float, happened: list) -> None:
        for p in self.lowest():
            cx, cy = self.centre(p)
            if abs(beam[0] - cx) > PLATE * 0.45 or not (beam[1] <= cy + PLATE / 2 <= was + PLATE):
                continue
            beam[1], beam[2] = cy + PLATE * 0.4, 0.16
            if p.letter == self.target:
                self.plates.remove(p)
                self.score += 1
                self.last = "right"
                happened.append(("right", p.letter, cx, cy))
                if self.plates:
                    self.ask()
                else:
                    self._wave_done(happened)
            else:
                p.shake = 0.34
                self.last = "wrong"
                happened.append(("wrong", p.letter, cx, cy))
            return

    def _wave_done(self, happened: list) -> None:
        self.wave += 1
        if self.wave < self.waves:
            self.start_wave()
            happened.append(("wave",))
        else:
            self._bring_the_boss(happened)

    def _lose_a_flame(self, happened: list) -> None:
        self.flames -= 1
        self.last = "flame"
        happened.append(("flame",))
        if self.flames <= 0:
            self.lost = True
            self.beams = []
            return
        # The letters already lit stay lit: only the ones left go back to the top.
        left = [p.letter for p in self.plates]
        self.start_wave(left)

    # ---------------------------------------------------------------- the big lantern
    def _bring_the_boss(self, happened: list) -> None:
        self.boss = True
        self.plates = []
        self.beams = []
        self.locked = None
        self.last = "boss"
        self.boss_x, self.way = WIDE / 2, 1
        self.boss_shake = 0.0
        self.boss_setup()
        happened.append(("boss",))

    def boss_setup(self) -> None:
        self.target = self.rng.choice(LETTERS)
        near = [c for group in SHAPES if self.target in group for c in group if c != self.target]
        near = list(dict.fromkeys(near))
        self.rng.shuffle(near)
        others = near[:3]
        while len(others) < 3:
            c = self.rng.choice(LETTERS)
            if c != self.target and c not in others:
                others.append(c)
        self.boss_letters = others + [self.target]
        self.rng.shuffle(self.boss_letters)
        self.boss_clock = 0.0

    @property
    def boss_letter(self) -> str:
        return self.boss_letters[int(self.boss_clock / BOSS_HELD) % len(self.boss_letters)]

    def _step_boss(self, dt: float) -> None:
        self.boss_clock += dt
        self.boss_shake = max(0.0, self.boss_shake - dt)
        self.boss_x += self.way * (90 + 50 * self.level) * dt
        half = BOSS_SIZE / 2
        if self.boss_x >= WIDE - EDGE - half:
            self.boss_x, self.way = WIDE - EDGE - half, -1
        elif self.boss_x <= EDGE + half:
            self.boss_x, self.way = EDGE + half, 1

    def _strike_boss(self, beam, was: float, happened: list) -> None:
        foot = BOSS_Y + 110
        if abs(beam[0] - self.boss_x) > 120 or not beam[1] <= foot <= was + PLATE:
            return
        beam[1], beam[2] = foot, 0.16
        if self.boss_letter == self.target:
            self.boss_hits += 1
            self.score += 1
            self.last = "right"
            happened.append(("boss-right", self.target, self.boss_x, BOSS_Y))
            if self.boss_hits >= BOSS_HITS:
                self.won = True
                self.beams = []
                happened.append(("won",))
            else:
                self.boss_setup()
        else:
            self.boss_shake = 0.34
            self.last = "wrong"
            happened.append(("wrong", self.boss_letter, self.boss_x, BOSS_Y))


# ------------------------------------------------------------------------------- drawing

ART = "children/lightletters"
THEMES = ("colour", "light", "dark")       # the looks there are drawings for


def drawings() -> str:
    """Which of them to play with: at night the coloured ones, which have a night sky already."""
    return "colour" if theme_mode() == "night" else theme_mode()


SHAKE = (6, -6, 4, -2)
FRAME = 33                 # ms: thirty a second


class Sheets:
    """One theme's strips, cut into frames and scaled once to the size they are drawn at."""

    def __init__(self, folder, scale: float):
        self.meta = json.loads((folder / "sprites.json").read_text(encoding="utf-8"))
        self.frames: dict[str, list] = {}
        for name, m in self.meta.items():
            strip = QtGui.QPixmap(str(folder / m["file"]))
            w, h = m["frame_width"], m["frame_height"]
            cut = []
            for i in range(m["frames"]):
                part = strip.copy(i * w, 0, w, h)
                if scale != 1.0:
                    part = part.scaled(round(w * scale), round(h * scale),
                                       Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
                cut.append(part)
            self.frames[name] = cut
        self.backing = None
        under = folder / "lamp-backing-optional.png"
        if under.is_file() and "lamp-idle" in self.frames:
            first = self.frames["lamp-idle"][0]
            self.backing = QtGui.QPixmap(str(under)).scaled(
                first.width(), first.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            tint = QtGui.QPainter(self.backing)
            tint.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceIn)
            tint.fillRect(self.backing.rect(),
                          QtGui.QColor("white" if folder.name == "light" else "black"))
            tint.end()

    def at(self, name: str, seconds: float):
        m, frames = self.meta[name], self.frames[name]
        i = int(seconds * m["fps"])
        return frames[i % len(frames)] if m["loop"] else frames[min(i, len(frames) - 1)]

    def length(self, name: str) -> float:
        m = self.meta[name]
        return m["frames"] / m["fps"]


class Screen(QtWidgets.QWidget):
    """The night sky on the big screen; ``companion`` is the panel on the small one."""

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
        self.effects: list[list] = []      # [kind, started, x, y, letter]
        self.fired_at = -9.0
        self.hurt_at = -9.0
        self._sheets: tuple | None = None
        self._field: tuple | None = None
        self._glyphs: dict = {}
        self._elapsed = QtCore.QElapsedTimer()
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME)
        self._timer.timeout.connect(self._tick)
        # The Well Done waits for the last animation to be seen.
        self._end = QtCore.QTimer(self)
        self._end.setSingleShot(True)
        self._end.timeout.connect(self._announce)
        self.companion = self._build_companion()
        self.changed.connect(self.retell)
        self.follow_theme()

    @staticmethod
    def playable(assets) -> bool:
        return all((assets / ART / name).is_file() for t in THEMES
                   for name in (f"field-{t}.png", f"{t}/sprites.json", f"{t}/plate-idle.png"))

    # ---------------------------------------------------------------- the side screen
    def _build_companion(self):
        panel = QtWidgets.QWidget()
        panel.setObjectName("lightLettersCompanion")
        side = self.win.side_px
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(side(22), side(22), side(22), side(22))
        layout.setSpacing(side(12))

        def label(name, wrap=True):
            w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            w.setObjectName(name)
            w.setWordWrap(wrap)
            layout.addWidget(w)
            return w

        self.title = label("gameTitle")
        self.instruction = label("gameStatus")
        layout.addStretch(1)
        self.question = label("lettersQuestion")
        self.name_shown = label("lettersName")
        layout.addStretch(1)

        def icons(count):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(side(10))
            row.addStretch(1)
            made = []
            for _ in range(count):
                w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
                row.addWidget(w)
                made.append(w)
            row.addStretch(1)
            layout.addLayout(row)
            return made

        self.flame_icons = icons(FLAMES)
        self.star_icon, self.score_shown = icons(2)
        self.score_shown.setObjectName("lettersScore")
        self.wave_shown = label("gameStatus", False)
        self.status = label("gameStatus")
        self.status.setMinimumHeight(side(70))

        def button(press):
            w = QtWidgets.QPushButton()
            w.setObjectName("gameButton")
            w.setCursor(Qt.CursorShape.PointingHandCursor)
            w.setMinimumHeight(side(72))
            w.clicked.connect(press)
            return w

        self.level_button = button(self.cycle_level)
        layout.addWidget(self.level_button)
        layout.addStretch(1)          # the level sits up off the two below it (3.26)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(side(14))
        self.new_button = button(self.start_again)
        self.exit_button = button(self.leave.emit)
        row.addWidget(self.new_button, 1)
        row.addWidget(self.exit_button, 1)
        layout.addLayout(row)
        return panel

    def letter_name(self, letter: str) -> str:
        names = NAMES.get(self.win.pack.lang, NAMES["latin"])
        return names[LETTERS.index(letter)] if letter in LETTERS else ""

    def retell(self) -> None:
        t, game = self.win.t, self.game
        self.title.setText(t("lightletters.title"))
        self.instruction.setText(t("lightletters.instruction"))
        self.question.setText(t("lightletters.question"))
        self.name_shown.setText("" if game.finished else self.letter_name(game.target))
        self.question.setVisible(not game.finished)
        self.score_shown.setText(str(game.score))
        if game.boss:
            self.wave_shown.setText(t("lightletters.boss", at=str(game.boss_hits), of=str(BOSS_HITS)))
        else:
            self.wave_shown.setText(t("lightletters.wave", at=str(game.wave + 1), of=str(game.waves)))
        if game.won:
            said = t("lightletters.all_lit")
        elif game.lost:
            said = t("lightletters.over")
        else:
            said = {"right": t("lightletters.right"), "wrong": t("lightletters.wrong"),
                    "flame": t("lightletters.flame")}.get(game.last, "")
        self.status.setText(said)
        self.level_button.setText(t("lightletters.level." + LEVELS[game.level][0]))
        self.new_button.setText(t("praise.new_game"))
        self.exit_button.setText(t("praise.exit"))
        sheets = self._load_sheets()
        side = self.win.side_px(72)
        for i, w in enumerate(self.flame_icons):
            name = "icon-flame-full" if i < game.flames else "icon-flame-empty"
            w.setPixmap(sheets.frames[name][0].scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
        self.star_icon.setPixmap(sheets.frames["icon-star"][0].scaled(
            side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        for w, size, bold in ((self.title, 40, True), (self.instruction, 26, False),
                              (self.question, 32, True), (self.name_shown, 96, True),
                              (self.score_shown, 56, True), (self.wave_shown, 26, False),
                              (self.status, 28, True), (self.level_button, 30, True),
                              (self.new_button, 28, True), (self.exit_button, 28, True)):
            # Urdu needs a face that can join its letters; the Latin face's stand-in does not.
            urdu = self.win.pack.lang == "ur" and w is not self.name_shown
            font = QtGui.QFont(Fonts.arabic("noto") if urdu else Fonts.for_panel(w.text()))
            font.setPixelSize(self.win.side_px(size))
            font.setBold(bold)
            w.setFont(font)
            # The panel's stylesheet would otherwise hand every one of them the main screen's size.
            w.setStyleSheet(f"font-size: {self.win.side_px(size)}px; "
                            f"font-weight: {'bold' if bold else 'normal'}; "
                            f"font-family: '{font.family()}';")

    def follow_theme(self) -> None:
        c = palette()
        radius, edge = self.win.side_px(11), self.win.side_px(3)
        self.companion.setStyleSheet(
            f"QWidget#lightLettersCompanion {{ background: {c.paper}; color: {c.ink}; }}"
            f"QLabel {{ color: {c.ink}; background: {c.paper}; }}"
            f"QPushButton#gameButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; border-radius: {radius}px; }}"
            f"QPushButton#gameButton:pressed {{ background: {c.pressed}; color: {c.ink}; }}")
        self._field = None
        self._glyphs.clear()
        self.retell()
        self.update()

    # ---------------------------------------------------------------- playing
    def start_again(self) -> None:
        self._end.stop()
        self.game.restart()
        self.effects = []
        self.fired_at = self.hurt_at = -9.0
        self.changed.emit()
        announce_if_won(self, False)
        self._run()
        self.update()

    def cycle_level(self) -> None:
        self.game.level = (self.game.level + 1) % len(LEVELS)
        self.start_again()

    def takes_the_arrows(self) -> bool:
        """The ring's up and down move the lamp while a game is on, and are volume after it."""
        return not self.game.finished

    def press(self, action="") -> None:
        """The ring: the middle sends light, up and down move the lamp a column right or left.
        A button that only has "back" steps to the next column, as before."""
        from .buttons import BACK, LOUDER, QUIETER
        if action in (LOUDER, QUIETER):
            self.game.nudge(1 if action == LOUDER else -1)
        elif action == BACK:
            self.game.hop()
        elif str(action).lower() in ("exit", "escape"):
            self.leave.emit()
            return
        else:
            self._fire()
        self.update()

    def _fire(self) -> None:
        if self.game.fire():
            self.fired_at = self.now
            self.win.effects.play("laser")

    def _run(self) -> None:
        if self.isVisible() and not self.game.finished:
            self._elapsed.restart()
            self._timer.start()

    def _tick(self) -> None:
        dt = min(0.1, self._elapsed.restart() / 1000.0)
        if not getattr(self.win, "asleep", False):
            self.advance(dt)

    def advance(self, dt: float) -> None:
        """One step of the game and of what is being animated. The timer calls it; so can a test."""
        self.now += dt
        happened = self.game.step(dt)
        for event in happened:
            kind = event[0]
            if kind in ("right", "boss-right"):
                _, letter, x, y = event
                self.effects.append(["hit" if kind == "right" else "boss-hit", self.now, x, y, letter])
                self.win.effects.play("right")
            elif kind == "wrong":
                self.win.effects.play("wrong")
            elif kind == "flame":
                self.hurt_at = self.now
            elif kind == "won":
                self.effects.append(["defeated", self.now, self.game.boss_x, BOSS_Y, ""])
        self.effects = [e for e in self.effects if self.now - e[1] < 1.2]
        if happened:
            self.changed.emit()
        if self.game.finished:
            if happened:                     # the step that ended it, won or lost
                self.win.effects.play("finish")
            self._timer.stop()
            self.effects = [e for e in self.effects if e[0] == "defeated"]
            self._end.start(900)
        self.update()

    def _announce(self) -> None:
        announce_if_won(self, self.game.finished)

    def showEvent(self, event):
        self.win.effects.arm()
        self.follow_theme()
        super().showEvent(event)
        self._run()

    def hideEvent(self, event):
        self._timer.stop()
        self._end.stop()
        super().hideEvent(event)

    # ---------------------------------------------------------------- fingers
    def layout_of(self) -> tuple[float, float, float]:
        """(scale, x, y) from the artwork's coordinates to this widget's. The top 80 of the drawing
        is empty sky, so a widget shorter than the drawing loses that first and nothing else."""
        w, h = max(1, self.width()), max(1, self.height())
        s = min(w / WIDE, h / (TALL - 80))
        return s, (w - WIDE * s) / 2, h - TALL * s

    def to_game(self, x: float) -> float:
        s, ox, _ = self.layout_of()
        return (x - ox) / s

    def _slide(self, x: float) -> None:
        if not self.game.finished:
            self.game.move(self.to_game(x))
            self.update()

    def mousePressEvent(self, event):
        self._slide(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._slide(event.position().x())

    def mouseReleaseEvent(self, event):
        self._slide(event.position().x())
        self._fire()

    def event(self, event):
        kinds = (QtCore.QEvent.Type.TouchBegin, QtCore.QEvent.Type.TouchUpdate,
                 QtCore.QEvent.Type.TouchEnd)
        if event.type() in kinds:
            points = event.points()
            if points:
                self._slide(points[0].position().x())
                if event.type() == QtCore.QEvent.Type.TouchEnd:
                    self._fire()
            event.accept()
            return True
        return super().event(event)

    # ---------------------------------------------------------------- painting
    def _load_sheets(self) -> Sheets:
        s = self.layout_of()[0]
        # Before it is on screen a widget has no size worth scaling to.
        if not self.isVisible():
            s = 1.0 if self._sheets is None else self._sheets[0][1]
        key = (drawings(), round(s, 3))
        if self._sheets is None or self._sheets[0] != key:
            self._sheets = (key, Sheets(self.win.assets / ART / key[0], key[1]))
        return self._sheets[1]

    def field(self):
        key = (drawings(), self.width(), self.height())
        if self._field is None or self._field[0] != key:
            picture = QtGui.QImage(str(self.win.assets / ART / f"field-{key[0]}.png"))
            ground = QtGui.QImage(max(1, key[1]), max(1, key[2]), QtGui.QImage.Format.Format_RGB32)
            ground.fill(picture.pixelColor(0, 0) if not picture.isNull() else QtGui.QColor("black"))
            s, ox, oy = self.layout_of()
            painter = QtGui.QPainter(ground)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QtCore.QRectF(ox, oy, WIDE * s, TALL * s), picture)
            painter.end()
            self._field = (key, QtGui.QPixmap.fromImage(ground))
        return self._field[1]

    def glyph(self, letter: str, diameter: float):
        """A letter as a picture, centred on its own ink rather than on the font's line box, which
        for Arabic puts a letter with dots under it visibly low."""
        theme = drawings()
        key = (letter, round(diameter), theme)
        if key not in self._glyphs:
            ink = {"colour": "#0F2A33", "night": "#0F2A33", "light": "#000000", "dark": "#FFFFFF"}[theme]
            font = QtGui.QFont(Fonts.families.get("arabic") or Fonts.for_panel(letter))
            font.setPixelSize(max(4, int(diameter * 0.66)))
            font.setBold(True)
            path = QtGui.QPainterPath()
            path.addText(0, 0, font, letter)
            box = path.boundingRect()
            side = max(2, int(round(diameter)))
            fit = min(1.0, side * 0.74 / max(box.width(), 1), side * 0.74 / max(box.height(), 1))
            picture = QtGui.QPixmap(side, side)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QtGui.QPainter(picture)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.translate(side / 2, side / 2)
            painter.scale(fit, fit)
            painter.translate(-box.center().x(), -box.center().y())
            painter.fillPath(path, QtGui.QColor(ink))
            painter.end()
            self._glyphs[key] = picture
        return self._glyphs[key]

    def paintEvent(self, _):
        game = self.game
        sheets = self._load_sheets()
        s, ox, oy = self.layout_of()
        painter = QtGui.QPainter(self)
        painter.drawPixmap(0, 0, self.field())

        def put(picture, cx, cy):
            painter.drawPixmap(QtCore.QPointF(ox + cx * s - picture.width() / 2,
                                              oy + cy * s - picture.height() / 2), picture)

        # The light, under everything it touches.
        if game.beams:
            strip = sheets.at("beam", self.now)
            for x, head, _left in game.beams:
                tall = max(1, int((TIP - head) * s))
                painter.drawPixmap(QtCore.QRect(int(ox + x * s - strip.width() / 2), int(oy + head * s),
                                                strip.width(), tall),
                                   strip, QtCore.QRect(0, max(0, strip.height() - tall),
                                                       strip.width(), min(tall, strip.height())))

        for plate in game.plates:
            cx, cy = game.centre(plate)
            if plate.shake > 0:
                cx += SHAKE[int((0.34 - plate.shake) * 12) % len(SHAKE)]
                put(sheets.at("plate-hit-wrong", 0.34 - plate.shake), cx, cy)
            else:
                put(sheets.at("plate-idle", self.now + plate.col * 0.13), cx, cy)
            put(self.glyph(plate.letter, 108 * s), cx, cy)

        if game.boss and not game.won:
            cx = game.boss_x
            if game.boss_shake > 0:
                cx += SHAKE[int((0.34 - game.boss_shake) * 12) % len(SHAKE)]
                put(sheets.at("boss-hit-wrong", 0.34 - game.boss_shake), cx, BOSS_Y)
            else:
                put(sheets.at("boss-idle", self.now), cx, BOSS_Y)
            # The boss's clear middle is 9 below the middle of its frame.
            put(self.glyph(game.boss_letter, 202 * s), cx, BOSS_Y + 9)

        for kind, started, x, y, letter in self.effects:
            age = self.now - started
            if kind == "hit":
                burst = sheets.length("plate-hit-right")
                if age < burst:
                    put(sheets.at("plate-hit-right", age), x, y)
                    put(self.glyph(letter, 108 * s), x, y)
                else:          # a star, on its way to the corner
                    part = min(1.0, (age - burst) / (1.2 - burst))
                    put(sheets.at("star", self.now), x + (1700 - x) * part, y + (150 - y) * part)
            elif kind == "boss-hit":
                put(sheets.at("star", self.now), x + (1700 - x) * min(1.0, age),
                    y + (150 - y) * min(1.0, age))
            elif kind == "defeated":
                put(sheets.at("boss-defeated", age), x, y)

        # The lamp.
        if self.now - self.hurt_at < sheets.length("lamp-hurt"):
            lamp = sheets.at("lamp-hurt", self.now - self.hurt_at)
        elif self.now - self.fired_at < sheets.length("lamp-fire"):
            lamp = sheets.at("lamp-fire", self.now - self.fired_at)
        else:
            lamp = sheets.at("lamp-idle", self.now)
        where = QtCore.QPointF(ox + game.lamp * s - lamp.width() / 2, oy + LAMP_TOP * s)
        if sheets.backing is not None:
            painter.drawPixmap(where, sheets.backing)
        painter.drawPixmap(where, lamp)
        painter.end()
