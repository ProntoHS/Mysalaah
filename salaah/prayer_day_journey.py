"""Prayer Day Journey: a dual-touch, five-prayer learning game.

The 16-inch display presents the approved prayer-time scenes. The 7-inch
companion carries translated questions, feedback and controls. A second mode
lets children put the scenes in chronological order on the main touchscreen.
All progress is held in memory and artwork is loaded through ``window.assets``.

TOUCH ONLY, SINCE 2.44. The ring used to play this: a timer walked a highlight round the
answers every 1.35 seconds and one button took whatever it had reached. Harry, 17 November
2026: "the prayer day journey is still enabled for ring control, disable it, touch only and
space answers apart slightly." The timer, the highlight and the one-button press have all gone
-- BACK still leaves, as it does from every other game -- and everything they did is a thing
on one of the two touchscreens. Both of this game's screens are touchscreens; the ring's job
on this mat is the prayer steps.
"""
from __future__ import annotations

import random

from . import parchment
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts
from .theme import palette
from .winning import announce_if_won


SCENES = ("fajr", "dhuhr", "asr", "maghrib", "isha")

#: The answer boxes on the 7in, in the panel's own units (the 1024-tall panel these were drawn
#: against). Half again as big as they were, at Harry's asking: the old 54 came out 101px on
#: his 1080x1920 panel against the Mosque Maze's 120-135, so this brings the one game whose
#: panel looked wrong into line with the ones that look right.
ANSWER_TALL = 81
#: And the air between them, which Harry asked for in the same breath as the ring: "touch only
#: and space answers apart slightly". Fourteen becomes twenty-two -- 26px becomes 41px on his
#: panel. It is a gap rather than a stretch: the five answers are a group, and the spare height
#: still falls below them in the layout's one stretch, so this only ever takes room from the
#: empty part of the panel. At the hardest level, which is the only one that shows all five,
#: they finish at worst 250px above the controls on his panel -- Russian and Spanish, whose
#: question wraps to a third line -- against 341px in English and 411 in Urdu. Measured in all
#: ten, at the hardest level, rather than looked at in one.
ANSWER_GAP = 22
#: Extra height between the mode/level row and the new game/exit row, at 1080p panel pixels.
CONTROL_ROW_GAP = 34
#: And the lettering on them, likewise half again -- 30 lands on the same 56px every other
#: panel's buttons use, so the number is both what was asked for and what already works.
ANSWER_FONT = 30
ASSETS = {
    "fajr": "prayer-day-fajr.png",
    "dhuhr": "prayer-day-zuhr.png",
    "asr": "prayer-day-asr.png",
    "maghrib": "prayer-day-maghrib.png",
    "isha": "prayer-day-isha.png",
}


class Rules:
    """Pure game state: no Qt, files, clocks or input devices."""

    NAME, ORDER = 0, 1
    LEVEL_COUNTS = (3, 4, 5)
    ORDER_LEVELS = (
        ("fajr", "dhuhr", "isha"),
        ("fajr", "dhuhr", "maghrib", "isha"),
        SCENES,
    )

    def __init__(self, shuffle=None):
        self._shuffle = shuffle if shuffle is not None else random.shuffle
        self.mode = self.NAME
        self.difficulty = 0
        self.restart()

    def restart(self) -> None:
        self.done = False
        self.active = 0
        self.selected = None
        self.moves = 0
        self.score = 0
        self.at = 0
        self.locked = False
        self.chosen = None
        if self.mode == self.NAME:
            self.sequence = list(SCENES)
            self._shuffle(self.sequence)
            self._deal()
        else:
            self.target = list(self.ORDER_LEVELS[self.difficulty])
            self.order = list(self.target)
            self._shuffle(self.order)
            if self.order == self.target and len(self.order) > 1:
                self.order = self.order[1:] + self.order[:1]

    @property
    def rounds(self) -> int:
        return len(SCENES)

    @property
    def answer_key(self) -> str:
        return self.sequence[self.at]

    @property
    def right(self):
        if self.chosen is None:
            return None
        return self.choices[self.chosen] == self.answer_key

    @property
    def correct_places(self) -> int:
        if self.mode != self.ORDER:
            return 0
        return sum(left == right for left, right in zip(self.order, self.target))

    def _deal(self) -> None:
        answer = self.answer_key
        distractors = [key for key in SCENES if key != answer]
        self._shuffle(distractors)
        picks = [answer, *distractors[:self.LEVEL_COUNTS[self.difficulty] - 1]]
        self._shuffle(picks)
        self.choices = tuple(picks)
        self.active = 0
        self.locked = False
        self.chosen = None

    def cycle_mode(self) -> None:
        self.mode = self.ORDER if self.mode == self.NAME else self.NAME
        self.restart()

    def cycle_difficulty(self) -> None:
        self.difficulty = (self.difficulty + 1) % len(self.LEVEL_COUNTS)
        self.restart()

    # THERE IS NO step() ANY MORE. It moved the highlight on by one, and a timer called it
    # every 1.35 seconds so that a one-button ring could be pressed when the highlight arrived
    # at the right answer. Harry, 17 November 2026: "the prayer day journey is still enabled
    # for ring control, disable it, touch only". Both screens this game uses are touch, the
    # ring's job on this mat is the prayer steps, and a highlight crawling round five answers
    # on its own is a thing to wait for rather than a thing to use.

    def answer(self, which: int) -> str:
        if (self.mode != self.NAME or self.done or self.locked
                or not 0 <= which < len(self.choices)):
            return "nothing"
        self.active = which
        self.chosen = which
        self.locked = True
        if self.right:
            self.score += 1
        return "answered"

    def next_round(self) -> str:
        if self.mode != self.NAME or not self.locked:
            return "nothing"
        if self.at + 1 >= len(self.sequence):
            self.done = True
            return "complete"
        self.at += 1
        self._deal()
        return "next"

    def tap_order(self, which: int) -> str:
        if self.mode != self.ORDER or self.done or not 0 <= which < len(self.order):
            return "nothing"
        self.active = which
        if self.selected is None:
            self.selected = which
            return "selected"
        if self.selected == which:
            self.selected = None
            return "nothing"
        first = self.selected
        self.order[first], self.order[which] = self.order[which], self.order[first]
        self.selected = None
        self.moves += 1
        if self.order == self.target:
            self.done = True
            return "complete"
        return "moved"

    # AND THERE IS NO press() EITHER, for the same reason. It was the ring's one button: with
    # no index to go on it acted on whatever the highlight had crawled to -- answering,
    # advancing a round, or starting the game again, depending on where the game had got to.
    # Every one of those is a thing on the panel to touch. What is left is `active`, which is
    # no longer a resting place but simply the last thing a finger touched.


class SceneCanvas(QtWidgets.QFrame):
    """The artwork-only main display and touch target for ordering mode."""

    chosen = Signal(int)

    def __init__(self, window, game, images):
        super().__init__()
        self.win = window
        self.game = game
        self.images = images
        self._slots = []
        self._ignore_mouse_release = False
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def _picture(self, key):
        """The scene, as drawn, whatever the theme.

        IT USED TO BE TURNED OVER AFTER DARK, and here that did not just look wrong -- it
        answered the question.

        This game asks "which prayer is this?" and a child answers from the light in the sky.
        Inverting the scene inverts exactly that: Zuhr's midday sun became a black disc in a
        dark sky, and Isha's night sky with its crescent became bright white daylight. On a
        dark-themed mat the two read as each other, so the picture argued for the wrong
        answer and the child was marked wrong for believing it.

        The mat's invert-for-dark convention is for line art, where the inverse is the same
        drawing at night. A picture whose SUBJECT is the time of day has no inverse. See
        journey_jigsaw.Screen._image, which had the same fault for a different reason.
        """
        return self.images[key]

    @staticmethod
    def _source_crop(pixmap, target):
        source_ratio = pixmap.width() / max(1, pixmap.height())
        target_ratio = target.width() / max(1.0, target.height())
        if source_ratio > target_ratio:
            wanted = pixmap.height() * target_ratio
            left = (pixmap.width() - wanted) / 2
            return QtCore.QRectF(left, 0, wanted, pixmap.height())
        wanted = pixmap.width() / target_ratio
        top = (pixmap.height() - wanted) / 2
        return QtCore.QRectF(0, top, pixmap.width(), wanted)

    def _grid(self):
        count = len(self.game.order)
        columns = 3 if count in (3, 5) else 2
        rows = (count + columns - 1) // columns
        gap = self.win.px(22)
        margin = self.win.px(36)
        usable_w = self.width() - margin * 2 - gap * (columns - 1)
        usable_h = self.height() - margin * 2 - gap * (rows - 1)
        cell_w = usable_w / columns
        cell_h = usable_h / rows
        ratio = 16 / 9
        card_w = min(cell_w, cell_h * ratio)
        card_h = card_w / ratio
        if card_h > cell_h:
            card_h = cell_h
            card_w = card_h * ratio
        slots = []
        for index in range(count):
            row, column = divmod(index, columns)
            cells_here = min(columns, count - row * columns)
            row_width = cells_here * card_w + (cells_here - 1) * gap
            start_x = (self.width() - row_width) / 2
            row_top = margin + row * (usable_h / rows + gap)
            top = row_top + (usable_h / rows - card_h) / 2
            left = start_x + column * (card_w + gap)
            slots.append(QtCore.QRectF(left, top, card_w, card_h))
        return slots

    def paintEvent(self, _):
        c = palette()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        parchment.fill(painter, self.rect(), c.paper)
        if self.game.mode == self.game.NAME:
            pixmap = self._picture(self.game.answer_key)
            if not pixmap.isNull():
                source = self._source_crop(pixmap, QtCore.QRectF(self.rect()))
                painter.drawPixmap(QtCore.QRectF(self.rect()), pixmap, source)
            return

        self._slots = self._grid()
        for index, (key, slot) in enumerate(zip(self.game.order, self._slots)):
            pixmap = self._picture(key)
            source = self._source_crop(pixmap, slot)
            painter.drawPixmap(slot, pixmap, source)
            edge = c.green if self.game.done else c.line
            thick = self.win.px(8) if self.game.selected == index else self.win.px(4)
            # Only what a finger has picked up, not where a highlight was resting: `active`
            # used to be moved on by a timer and is now only ever set by a touch, so the two
            # would draw the same edge round two different scenes.
            if self.game.selected == index:
                edge = c.lapis
            painter.setPen(QtGui.QPen(QtGui.QColor(edge), thick))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(slot, self.win.px(10), self.win.px(10))
            badge = QtCore.QRectF(slot.left() + self.win.px(12),
                                  slot.top() + self.win.px(12),
                                  self.win.px(54), self.win.px(54))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(c.panel))
            painter.drawEllipse(badge)
            words = str(index + 1)
            font = QtGui.QFont(Fonts.for_panel(words))
            font.setPixelSize(self.win.px(28))
            font.setWeight(QtGui.QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(c.paper))
            painter.drawText(badge, int(Qt.AlignmentFlag.AlignCenter), words)

    def _slot_at(self, point):
        for index, rect in enumerate(self._slots):
            if rect.contains(point):
                return index
        return None

    def mouseReleaseEvent(self, event):
        if self._ignore_mouse_release:
            self._ignore_mouse_release = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.game.mode == self.game.ORDER:
            which = self._slot_at(event.position())
            if which is not None:
                self.chosen.emit(which)
            self._ignore_mouse_release = True
            event.accept()

    @staticmethod
    def _touch_position(event):
        points = event.points() if hasattr(event, "points") else event.touchPoints()
        if not points:
            return None
        point = points[0]
        return point.position() if hasattr(point, "position") else point.pos()

    def event(self, event):
        if event.type() == QtCore.QEvent.Type.TouchEnd and self.game.mode == self.game.ORDER:
            point = self._touch_position(event)
            which = self._slot_at(point) if point is not None else None
            if which is not None:
                self.chosen.emit(which)
            event.accept()
            return True
        return super().event(event)


class Screen(QtWidgets.QWidget):
    """Host screen with an attached widget for the 7-inch companion display."""

    leave = Signal()
    changed = Signal()
    won = Signal()

    def __init__(self, window, shuffle=None):
        super().__init__()
        self.win = window
        self.game = Rules(shuffle)
        self.setObjectName("prayerDayJourneyMain")
        base = window.assets / "children"
        # FIVE PIXMAPS, not ten. This arrived turning every scene over at construction for a
        # dark set it kept beside the light one -- 37 MB of pixmaps rather than 18 -- which
        # was first made lazy and then taken out altogether, because these scenes must not be
        # inverted at all. SceneCanvas._picture says why.
        self.images = {key: QtGui.QPixmap(str(base / ASSETS[key])) for key in SCENES}

        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = SceneCanvas(window, self.game, self.images)
        self.canvas.chosen.connect(self._order_choice)
        main_layout.addWidget(self.canvas)

        self.companion = self._build_companion()
        self.changed.connect(self.canvas.update)
        self.changed.connect(self._look_for_a_win)
        self.changed.connect(self.retell)
        self.follow_theme()
        self.start_again()

    def _build_companion(self):
        panel = QtWidgets.QWidget()
        panel.setObjectName("prayerDayCompanion")
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(self.win.side_px(20), self.win.side_px(18),
                                  self.win.side_px(20), self.win.side_px(18))
        layout.setSpacing(self.win.side_px(10))

        # NAMED, so the panel's own stylesheet can size them.
        #
        # THIS IS WHY ONE GAME'S PANEL LOOKED WRONG. These four labels had no object names, so
        # the panel stylesheet's QLabel#gameTitle and QLabel#gameStatus rules never matched
        # them and they fell through to the app-wide QWidget rule -- font-size px(24), the MAIN
        # screen's scale -- which on Harry's 1080x1920 panel is 24px against the Mosque Maze's
        # 75. retell() does call setFont on them, but a stylesheet rule BEATS setFont in Qt, so
        # that had no effect on size and never could. The maze and the jigsaw were right only
        # because they happened to name their labels.
        #
        # setFont still earns its place: it picks the FACE for the script in use, which no
        # stylesheet here sets, and Arabic, Bengali and Chinese all need their own.
        self.title = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.title.setObjectName("gameTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.progress = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.progress.setObjectName("gameStatus")
        layout.addWidget(self.progress)
        self.question = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.question.setObjectName("gameStatus")
        self.question.setWordWrap(True)
        layout.addWidget(self.question)

        # THE HINT GOES ABOVE THE ANSWERS, and the answers are a group rather than a column
        # stretched down the panel. They used to take every spare pixel -- on Harry's
        # 1080x1920 that was three 101px buttons strung out over 1400px with 280px gaps,
        # with the hint stranded underneath them. Read in the order a person uses it: what
        # to look for, then the things to press.
        self.feedback = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.feedback.setObjectName("gameStatus")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)

        self.answers = []
        self.answer_box = QtWidgets.QWidget()
        answer_layout = QtWidgets.QVBoxLayout(self.answer_box)
        answer_layout.setContentsMargins(0, 0, 0, 0)
        answer_layout.setSpacing(self.win.side_px(ANSWER_GAP))
        # THE SPARE HEIGHT NOW FALLS BETWEEN THE ANSWERS, EQUALLY -- and this REVERSES the rule
        # that stood here ("the spare height falls here, not between the answers"). Harry, 9
        # December 2026: "the options are too close together, they should be spaced vertically
        # apart equally, a wrong press can be avoided. I know the space is dependent on which
        # difficulty level is run but make use of the available screen possible."
        #
        # So the box of answers takes the panel's spare height (stretch 1 below) and shares it
        # out: a stretch above the first, between each pair and below the last, all equal, on
        # top of the ANSWER_GAP floor. With fewer answers at an easier level the same height is
        # shared among fewer gaps, so they spread further -- which is what "dependent on which
        # difficulty level" asks for. The hidden answers' stretches are taken out in retell().
        self.answer_gaps: list[QtWidgets.QSpacerItem] = []
        for index in range(len(SCENES)):
            gap = QtWidgets.QSpacerItem(0, 0, QtWidgets.QSizePolicy.Policy.Minimum,
                                        QtWidgets.QSizePolicy.Policy.Expanding)
            answer_layout.addItem(gap)
            self.answer_gaps.append(gap)
            button = QtWidgets.QPushButton()
            button.setObjectName("answerButton")
            button.setMinimumHeight(self.win.side_px(ANSWER_TALL))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, which=index: self._choose(which))
            answer_layout.addWidget(button)
            self.answers.append(button)
        last = QtWidgets.QSpacerItem(0, 0, QtWidgets.QSizePolicy.Policy.Minimum,
                                     QtWidgets.QSizePolicy.Policy.Expanding)
        answer_layout.addItem(last)
        self.answer_gaps.append(last)
        layout.addWidget(self.answer_box, 1)
        # Takes the room only when the answers are gone (the game over), so the panel does not
        # hand that height to its labels instead.
        layout.addStretch(0)

        self.next_button = QtWidgets.QPushButton()
        self.next_button.setObjectName("controlButton")
        self.next_button.setMinimumHeight(self.win.side_px(58))
        self.next_button.clicked.connect(self._next)
        layout.addWidget(self.next_button)

        # SIDE BY SIDE, which is only safe because the labels lost their prefixes.
        #
        # This row was Harry's bug report about the 7in "infringing onto main screen's display".
        # A button does not wrap its text, so side by side these two demanded the SUM of their
        # labels: "Mode: Name the Prayer" at 651px plus "Difficulty: Beginner" at 542px, with
        # spacing and margins, came to 1285px of minimum width on a 1080px screen. A top level
        # window cannot be narrower than its own minimum, so Qt made the side window 205px wider
        # than the panel it sits on and the overspill landed on the main screen. Russian was
        # 1479px. Eight of the ten languages overran.
        #
        # Stacking them was the first fix and it worked. It was undone again once the prefixes
        # went, because the sum of two bare values is 848px at the worst of the ten languages --
        # Spanish, "Nombra la oración" and "Principiante" -- which with the spacing and margins
        # comes to about 898 against 1080. Measured in all ten, not assumed. This is also the
        # shape the panel was designed with: the prefixes were the fault, not the row.
        #
        # What makes that safe to say is not the measurement, which is only true of today's ten
        # packs: SideWindow.show_game now hands every panel the Ignored size policy, so no panel
        # can drag that window off its screen whatever a future translation does. There is a
        # test that fails if either half of that stops being true.
        selectors = QtWidgets.QHBoxLayout()
        selectors.setSpacing(self.win.side_px(10))
        self.mode_button = QtWidgets.QPushButton()
        self.mode_button.setObjectName("controlButton")
        self.mode_button.setMinimumHeight(self.win.side_px(58))
        self.mode_button.clicked.connect(self.cycle_mode)
        selectors.addWidget(self.mode_button, 1)
        self.difficulty_button = QtWidgets.QPushButton()
        self.difficulty_button.setObjectName("controlButton")
        self.difficulty_button.setMinimumHeight(self.win.side_px(58))
        self.difficulty_button.clicked.connect(self.cycle_difficulty)
        selectors.addWidget(self.difficulty_button, 1)
        layout.addLayout(selectors)
        # SPACE BETWEEN THE MODE AND LEVEL BUTTONS AND THE NEW GAME AND EXIT BELOW THEM (3.20).
        # Harry, 21 Dec 2026: "give some vertical space between [them] and the buttons below",
        # a wrong press being easy where two rows sit 10 px apart. It comes on top of the
        # layout's own spacing.
        layout.addSpacing(self.win.side_px(CONTROL_ROW_GAP))

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(self.win.side_px(10))
        self.new_button = QtWidgets.QPushButton()
        self.new_button.setObjectName("controlButton")
        self.new_button.setMinimumHeight(self.win.side_px(62))
        self.new_button.clicked.connect(self.start_again)
        controls.addWidget(self.new_button, 1)
        self.exit_button = QtWidgets.QPushButton()
        self.exit_button.setObjectName("controlButton")
        self.exit_button.setMinimumHeight(self.win.side_px(62))
        self.exit_button.clicked.connect(self.leave.emit)
        controls.addWidget(self.exit_button, 1)
        layout.addLayout(controls)
        return panel

    def _font(self, words, size, bold=False):
        """A face for the PANEL, so sized in the panel's own pixels.

        THE 2.00 FAULT, SURVIVING IN ONE METHOD. Every widget size in this file moved to
        side_px in 2.01 and the stylesheet's type sizes with them -- but this helper kept
        calling px(), the MAIN screen's scale, and an explicit setFont beats a stylesheet. So
        on Harry's 1080x1920 panel the Prayer Day title came out at 24 px where the Mosque
        Maze's is 75, and its hint at 24 against the maze's 52. One game's panel looked right
        and the other did not, for a reason nowhere near where anyone was looking.
        """
        font = QtGui.QFont(Fonts.for_panel(words))
        font.setPixelSize(self.win.side_px(size))
        if bold:
            font.setWeight(QtGui.QFont.Weight.Bold)
        return font

    def _prayer(self, key):
        return self.win.t("prayer." + key)

    def _level(self):
        keys = ("prayer_day.beginner", "prayer_day.medium", "prayer_day.expert")
        return self.win.t(keys[self.game.difficulty])

    def retell(self) -> None:
        title = self.win.t("prayer_day.title")
        mode = (self.win.t("prayer_day.mode_name") if self.game.mode == self.game.NAME
                else self.win.t("prayer_day.mode_order"))
        # The mode on its own, no "Mode:" in front, exactly as the level below it. Pressing it
        # still cycles. Harry's first instruction was to take this button out altogether; it is
        # here because it is the only way to reach "Order the Day", where the day's scenes are
        # dragged into order instead of a prayer being named -- a separate interaction with its
        # own touch handling and its own difficulty levels. Told that, he kept it.
        mode_text = mode
        # THE LEVEL ON ITS OWN, with no "Difficulty:" in front of it. Harry's asking, and the
        # reason is width: a button does not wrap, so every word in front of the value is width
        # the 7in has to find in ten languages at once, and the longest translation decides.
        # "Beginner" is understood from the thing it is written on; "Difficulty: Beginner" only
        # says the same thing in more room. The same change is made in the maze and the jigsaw.
        difficulty = self._level()
        new_game = self.win.t("prayer_day.new_game")
        exit_game = self.win.t("prayer_day.exit")
        next_text = self.win.t("prayer_day.next")

        self.title.setText(title)
        self.mode_button.setText(mode_text)
        self.difficulty_button.setText(difficulty)
        self.new_button.setText(new_game)
        self.exit_button.setText(exit_game)
        self.next_button.setText(next_text)

        if self.game.mode == self.game.NAME:
            progress = self.win.t("prayer_day.round", at=str(self.game.at + 1),
                                  of=str(self.game.rounds))
            self.progress.setText(progress)
            self.answer_box.show()
            if self.game.done:
                self.question.setText(self.win.t("prayer_day.complete_name"))
                self.feedback.setText(self.win.t("prayer_day.final_score",
                                                 score=str(self.game.score),
                                                 of=str(self.game.rounds)))
                self.answer_box.hide()
                self.next_button.hide()
            else:
                self.question.setText(self.win.t("prayer_day.question"))
                self.next_button.setVisible(self.game.locked)
                for index, button in enumerate(self.answers):
                    visible = index < len(self.game.choices)
                    button.setVisible(visible)
                    # A HIDDEN ANSWER'S GAP GOES WITH IT. A layout skips a hidden button but
                    # not a spacer, so two empty gaps would sit together at the foot and the
                    # last answer would have twice the room under it that the others have
                    # between them -- not "spaced equally".
                    self.answer_gaps[index].changeSize(
                        0, 0, QtWidgets.QSizePolicy.Policy.Minimum,
                        QtWidgets.QSizePolicy.Policy.Expanding if visible
                        else QtWidgets.QSizePolicy.Policy.Fixed)
                    self.answer_box.layout().invalidate()
                    if not visible:
                        continue
                    key = self.game.choices[index]
                    button.setText(self._prayer(key))
                    state = "idle"
                    if self.game.locked:
                        if key == self.game.answer_key:
                            state = "right"
                        elif index == self.game.chosen:
                            state = "chosen"
                    # NO "active" STATE. That lapis border marked where the ring's highlight
                    # was resting, and with the ring gone it marked the first answer from the
                    # moment the round opened -- a child reading an edge the game draws round
                    # one of five answers before anybody has touched anything.
                    button.setProperty("answerState", state)
                    button.style().unpolish(button)
                    button.style().polish(button)
                if self.game.locked:
                    clue = self.win.t("prayer_day.clue." + self.game.answer_key)
                    if self.game.right:
                        feedback = self.win.t("prayer_day.correct", clue=clue)
                    else:
                        feedback = self.win.t("prayer_day.answer",
                                              prayer=self._prayer(self.game.answer_key),
                                              clue=clue)
                    self.feedback.setText(feedback)
                elif self.game.difficulty == 0:
                    self.feedback.setText(self.win.t("prayer_day.beginner_hint"))
                else:
                    self.feedback.clear()
        else:
            progress = self.win.t("prayer_day.places",
                                  at=str(self.game.correct_places),
                                  of=str(len(self.game.target)))
            self.progress.setText(progress)
            self.answer_box.hide()
            self.next_button.hide()
            self.question.setText(self.win.t("prayer_day.order_question"))
            if self.game.done:
                self.feedback.setText(self.win.t("prayer_day.complete_order"))
            elif self.game.selected is None:
                self.feedback.setText(self.win.t("prayer_day.order_first"))
            else:
                self.feedback.setText(self.win.t("prayer_day.order_second"))

        self.title.setFont(self._font(title, 32, True))
        self.progress.setFont(self._font(self.progress.text(), 21, True))
        self.question.setFont(self._font(self.question.text(), 25, True))
        self.feedback.setFont(self._font(self.feedback.text(), 19, True))
        for button in self.answers:
            button.setFont(self._font(button.text(), ANSWER_FONT, True))
        for button in (self.next_button, self.mode_button, self.difficulty_button,
                       self.new_button, self.exit_button):
            button.setFont(self._font(button.text(), ANSWER_FONT, True))

    def follow_theme(self) -> None:
        c = palette()
        radius = self.win.side_px(11)
        edge = self.win.side_px(3)
        # TYPE SIZES IN THE PANEL'S OWN PIXELS. Without these the panel inherits the app
        # stylesheet's QWidget rule -- font-size px(24) -- which is scaled by the MAIN screen.
        # On a 1080x1920 panel beside a 1920x1200 display that lettering is about half the
        # size it was drawn at, which is the other half of why Harry's photographs showed a
        # thin strip of unreadable controls. Sized against the 1024-tall panel these were
        # designed on, so they come out the same on any panel.
        title = self.win.side_px(40)
        body = self.win.side_px(28)
        label = self.win.side_px(30)
        marked = self.win.side_px(6)      # the thicker edge the two answered states get
        self.companion.setStyleSheet(
            # THE PANEL IS PAPER, not ink. This arrived inverted against the rest of the mat --
            # a white panel at night and a black one by day -- so the 7in beside the Islamic
            # Jigsaw and the maze was the opposite colour to both of them and to every other
            # screen. Nothing needed it; it was simply the odd one out.
            f"QWidget#prayerDayCompanion {{ background: {c.paper}; color: {c.ink}; }}"
            f"QLabel {{ color: {c.ink}; background: {c.paper}; }}"
            f"QPushButton {{ border-radius: {radius}px; }}"
            # THE EDGE IS INK. It was paper -- the same colour as the button's own fill and as
            # the box the five of them sit in -- so an answer had no visible edge at all and
            # the five choices read as bare words floating on the panel. Only the one the ring
            # was resting on could be seen, because its lapis border came from the rule that
            # used to sit below this one. That rule has gone with the ring, which leaves this
            # as the edge every answer has until one is pressed, and makes the two state
            # borders below the only thing that ever overrides it.
            f"QPushButton#answerButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; }}"
            f"QPushButton#answerButton[answerState='right'] {{ border: {marked}px solid {c.green}; "
            f"color: {c.green}; }}"
            f"QPushButton#answerButton[answerState='chosen'] {{ border: {marked}px solid {c.highlight}; "
            f"color: {c.highlight}; }}"
            f"QPushButton#controlButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; }}"
            f"QPushButton:pressed {{ background: {c.pressed}; }}"
            f"QLabel#gameTitle {{ font-size: {title}px; font-weight: bold; }}"
            f"QLabel#gameStatus {{ font-size: {body}px; }}"
            f"QPushButton {{ font-size: {label}px; font-weight: bold; }}"
        )
        self.retell()
        self.canvas.update()

    @property
    def ready(self) -> bool:
        return all(not p.isNull() for p in self.images.values())

    @staticmethod
    def playable(assets) -> bool:
        """Asked of the disk before anything is built. See journey_jigsaw.Screen.playable."""
        base = assets / "children"
        return all((base / ASSETS[key]).is_file() for key in SCENES)

    def start_again(self) -> None:
        self.game.restart()
        self.changed.emit()

    def cycle_mode(self) -> None:
        self.game.cycle_mode()
        self.changed.emit()

    def cycle_difficulty(self) -> None:
        self.game.cycle_difficulty()
        self.changed.emit()

    def _choose(self, which) -> None:
        if self.game.answer(which) == "answered":
            self.changed.emit()

    def _next(self) -> None:
        if self.game.next_round() != "nothing":
            self.changed.emit()

    def _order_choice(self, which) -> None:
        if self.game.tap_order(which) != "nothing":
            self.changed.emit()

    def press(self, action="") -> None:
        """BACK leaves. NOTHING ELSE DOES ANYTHING, and that is what Harry asked for.

        Word for word the same as build_the_salaah.Screen.press, and for the same reason: the
        ring's job on this mat is the prayer steps, and a game played on two touchscreens has
        no one-button reading. Everything this used to do on a press -- answer, next round,
        play again -- is a button on the panel beside it.
        """
        from .buttons import BACK
        if action == BACK or str(action).lower() in ("back", "exit", "escape"):
            self.leave.emit()

    def showEvent(self, event):
        self.follow_theme()
        super().showEvent(event)

    def _look_for_a_win(self) -> None:
        """Runs after every change. See salaah/winning.py for why it is once and not always."""
        announce_if_won(self, self.game.done)
