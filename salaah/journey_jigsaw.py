"""Islamic Jigsaw: a native multi-picture, multi-level game for both MySalaah screens.

The 16-inch screen is deliberately only the shuffled picture. The companion widget is
intended for the 7-inch touch screen and contains the complete hint, translated title,
Picture, Difficulty, New Game and Exit controls. No web server, browser, worker or file write is used.
"""
from __future__ import annotations

import random

from . import parchment
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts, has_colour, invert
from .theme import palette
from .winning import announce_if_won


#: ONE ROW PER PICTURE, AND ONE TABLE. The file in assets/children, and the key its name is
#: looked up under. Before 2.62 the same list lived in three places -- a tuple of filenames on
#: the Screen, a PICTURE_COUNT of 5 on the Rules, and a tuple of name keys in retell() that
#: had to be in the same order -- so adding a picture meant remembering all three, and the
#: comment on the old list already said "a list is a thing to forget to update". Adding three
#: at once is exactly when that would have been found out the hard way.
#:
#: The order is the order cycle_picture walks them in.
PICTURES = (
    ("kaaba-jigsaw.png", "journey_jigsaw.kaaba"),
    ("journey-jigsaw.png", "journey_jigsaw.journey"),
    ("ramadan-iftar-jigsaw.png", "journey_jigsaw.ramadan_iftar"),
    ("eid-prayer-jigsaw.png", "journey_jigsaw.eid_prayer"),
    ("quran-rehal-jigsaw.png", "journey_jigsaw.quran_rehal"),
    ("mosque-fountain-jigsaw.png", "journey_jigsaw.mosque_fountain"),
    ("quran-arches-jigsaw.png", "journey_jigsaw.quran_arches"),
    ("iftar-courtyard-jigsaw.png", "journey_jigsaw.iftar_courtyard"),
)


class Rules:
    """Pure, deterministic-testable rules for all three difficulty grids."""

    GRIDS = ((3, 2), (4, 3), (6, 3))
    PICTURE_COUNT = len(PICTURES)

    def __init__(self, shuffle=None):
        self._shuffle = shuffle if shuffle is not None else random.shuffle
        self.difficulty = 0
        self.picture = 0
        self.restart()

    @property
    def columns(self) -> int:
        return self.GRIDS[self.difficulty][0]

    @property
    def rows(self) -> int:
        return self.GRIDS[self.difficulty][1]

    @property
    def piece_count(self) -> int:
        return self.columns * self.rows

    def restart(self) -> None:
        self.order = list(range(self.piece_count))
        self._shuffle(self.order)
        if self.order == list(range(self.piece_count)):
            self.order = self.order[1:] + self.order[:1]
        self.selected: int | None = None
        self.moves = 0

    @property
    def complete(self) -> bool:
        return self.order == list(range(self.piece_count))

    def cycle_difficulty(self) -> None:
        self.difficulty = (self.difficulty + 1) % len(self.GRIDS)
        self.restart()

    def cycle_picture(self) -> None:
        self.picture = (self.picture + 1) % self.PICTURE_COUNT
        self.restart()

    def pick_a_picture(self, pick) -> None:
        """Open on any of them rather than always the first.

        Harry, 28 November 2026: "when launching the jigsaw game, can a random jigsaw be the
        first, rather than the same one first" -- and then, of the games generally, "in fact
        all the games should start on a random".

        PURE RANDOM, REPEATS AND ALL. Offered the alternative -- never the same one twice
        running, since with a short list chance hands you a repeat often enough to look
        broken -- and he chose plain chance. He has watched a child play this and I have not.

        THE PICTURE ONLY, NEVER THE DIFFICULTY. Asked about that separately and the answer
        was the picture alone: a child handed expert at random gets a worse game rather than
        a more varied one. Difficulty is chosen and then kept.
        """
        self.picture = pick(self.PICTURE_COUNT)
        self.restart()

    def press(self, slot: int) -> str:
        """Tap once to select a tile and tap another tile to swap it."""
        if not 0 <= slot < len(self.order):
            return "nothing"
        if self.selected is None:
            self.selected = slot
            return "selected"
        if self.selected == slot:
            self.selected = None
            return "nothing"
        source, self.selected = self.selected, None
        return self.swap(source, slot)

    def swap(self, source: int, target: int) -> str:
        if (not 0 <= source < len(self.order)
                or not 0 <= target < len(self.order)
                or source == target):
            return "nothing"
        self.order[source], self.order[target] = self.order[target], self.order[source]
        self.selected = None
        self.moves += 1
        return "moved"


#: Extra space, in side-screen pixels, above and below the level box on the companion (3.11).
LEVEL_GAP = 30


class Screen(QtWidgets.QWidget):
    """Main touch puzzle; ``companion`` is mounted on the 7-inch screen."""

    leave = Signal()
    changed = Signal()
    won = Signal()

    #: Just the filenames, read off the one table above. The loader and playable() both
    #: use this; see PICTURES for why it is not written out again here.
    PICTURES = tuple(name for name, _key in PICTURES)

    def __init__(self, window, shuffle=None):
        super().__init__()
        self.win = window
        self.game = Rules(shuffle)
        #: Which picture a fresh visit lands on. Injected so the suite is not at the mercy of
        #: chance: a test that opens the jigsaw and asks what it is showing needs an answer.
        self.pick = random.randrange
        self.setObjectName("journeyJigsawMain")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)

        # ONE FILE PER PICTURE, and only one picture per file. The pack this came from shipped
        # a matched dark PNG beside every light one -- 7.6 MB of SD card and 29 MB of RAM --
        # and the two were pixel-exact inversions of each other, so the second was dropped and
        # the inversion done in a blit instead, the way the mat has done it since 1.76.
        #
        # Then the inversion itself was dropped. These pictures must not be turned over at all;
        # _image says why. What is left is the plain thing: eight files, loaded once, drawn as
        # they are.
        #
        # EIGHT AND NOT FIVE SINCE 2.62, and the cost was measured rather than guessed: the
        # five at 1600x900 hold 34 MB and Harry's three at 1920x1080 add 26 MB, so a mat that
        # has opened the jigsaw once holds 60 MB of pictures for as long as it is up. That is
        # affordable on 1.8 GB and it is not nothing -- it is the reason build_a_game is lazy,
        # so a mat that never opens the jigsaw never pays it, and the reason all eight are
        # palette PNGs. The next few are free; a hundred would not be.
        base = window.assets / "children"
        self.images = tuple(QtGui.QPixmap(str(base / name)) for name in self.PICTURES)
        # WHICH OF THEM ARE IN COLOUR, asked of the pictures rather than written down, because
        # a list of names goes stale the next time Harry redraws one. See _image.
        self.coloured = tuple(has_colour(picture) for picture in self.images)
        # THE DARK HALF OF EACH, WORKED OUT ONCE, for any that are not. A hand-drawn one if
        # Harry has drawn it, otherwise the light one inverted -- see _image for which and why.
        #
        # Done here and not in _image, which is called on every repaint and a jigsaw repaints
        # on every frame of a drag. Inverting a 1600x900 pixmap thirty times a second while a
        # child is sliding a piece about is the kind of thing that makes a Pi feel broken.
        # A coloured picture gets no dark half at all: it would be a megabyte of RAM held for
        # something that is never drawn.
        self.dark_images = tuple(
            QtGui.QPixmap() if colour else
            (QtGui.QPixmap(str(base / dark)) if (base / dark).is_file() else invert(light))
            for colour, dark, light in
            ((is_colour, name.replace(".png", "-dark.png"), picture)
             for is_colour, name, picture in zip(self.coloured, self.PICTURES, self.images)))

        self._down_slot: int | None = None
        self._down_at = QtCore.QPointF()
        self._pointer = QtCore.QPointF()
        self._dragging = False
        self._ignore_mouse_release = False
        self._lifecycle_timer = QtCore.QTimer(self)

        self.companion = self._build_companion()
        self.follow_theme()
        self.changed.connect(self.update)
        self.changed.connect(self._look_for_a_win)
        self.changed.connect(self._update_hint)
        self.start_again()

    def _image(self):
        """The picture, as drawn, in both themes.

        A PICTURE WITH COLOUR IN IT IS NEVER TURNED OVER. Otherwise a hand-drawn dark version
        wins, and where there is none the light one is inverted.

        The colour clause is 2.43, and it is the whole of what Harry asked for: "i dont like
        the jigsaw's i had you swap before, they are too b&w which actually makes it difficult
        for a jigsaw, we need colour ... which will stay the same on both light/dark theme."
        He is right about the jigsaw as a game, too -- a piece of flat white is a piece of flat
        white wherever it came from, and colour is what lets a child place one at all.

        ASKED OF THE PICTURE, NOT OF A LIST OF NAMES. A list is a thing to forget to update,
        and this one has been rewritten three times in five releases. What is measured is how
        far the pixels stray from grey, and the margin is not close: these watercolours sit
        between 23 and 76 on a 0-255 scale and a flat black-and-white drawing sits at 0. So the
        rule maintains itself -- drop a drawing in and it turns over after dark, drop a
        painting in and it does not.

        That rule is the whole of this method, and it replaces a flat refusal to turn these
        over at all. The refusal was right about the OLD five, which were pictures of real
        places with grey tones and silhouettes: inverting those made a photographic negative
        rather than a dark rendering.

        Harry's 2.38 set is flat line art, which is the kind that does invert -- and he asked
        for it at 2.40: "i want this in place just for dark theme only - it fits the colour
        scheme much better". He is right about four of them, and two are better than right:
        the family meal and the Qur'an interior are drawn as NIGHT SCENES, with stars, a
        crescent and lanterns, so the light version is a white night sky with black stars.
        Inverted, those two are correct for the first time.

        BUT THE KAABA IS NOT A COLOUR, IT IS THE KISWAH. Inverted, the one thing a child is
        most certain of came out as a white box: measured, 81% paper where the drawing is 82%
        ink. So he drew a proper dark version of that one -- black Kaaba, white courtyard line
        work -- and it is not a negative of anything. It sits beside the light one as
        `<name>-dark.png` and this picks it up.

        Hence the rule rather than a list of exceptions. Drop a dark drawing in beside any of
        the five and it takes over with no code change; leave it out and the inversion does a
        perfectly good job. The files that would be exact negatives are not shipped at all,
        because they are 580 KB to arrive at a picture the mat can make for nothing.

        The chrome around the picture -- the banner, the panel, the lettering, the piece
        outlines -- follows the theme as it always did.
        """
        at = self.game.picture
        if palette().dark and not self.dark_images[at].isNull():
            return self.dark_images[at]
        return self.images[at]

    @property
    def ready(self) -> bool:
        """Whether the pictures are on the mat.

        THE PICTURE IS THE QUESTION in a jigsaw, so a mat without the artwork shows no tile
        rather than a screen of blank rectangles. Asked of the files by Screen.playable before
        this is ever built -- see ui.build_corner -- so that a missing picture costs no widget
        at all; this stays for anything holding a built screen.
        """
        return all(not p.isNull() for p in self.images)

    @staticmethod
    def playable(assets) -> bool:
        """Can this game be built at all? Asked of the DISK, before anything is constructed.

        Readiness used to be decided by building a screen and asking it, which is why every
        game was built at start-up whether or not a child opened the menu. Pictures are files;
        a file is a question the filesystem can answer.
        """
        base = assets / "children"
        return all((base / name).is_file() for name in Screen.PICTURES)

    def _build_companion(self):
        panel = QtWidgets.QWidget()
        panel.setObjectName("journeyJigsawCompanion")

        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(self.win.side_px(22), self.win.side_px(22),
                                  self.win.side_px(22), self.win.side_px(22))
        layout.setSpacing(self.win.side_px(14))

        self.title = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.title.setObjectName("gameTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        # THE PICTURE'S NAME ABOVE THE PICTURE, THE LEVEL IN ITS OLD PLACE BELOW, since 2.74.
        # Harry, 9 December 2026: "in Islamic jigsaw game, on the side menu move the name of
        # the jigsaw game above the picture and move difficulty level setting on its place
        # instead." Same three widgets, new order: name, picture, level, then New and Exit.
        self.picture_button = QtWidgets.QPushButton()
        self.picture_button.setObjectName("gameButton")
        self.picture_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.picture_button.setMinimumHeight(self.win.side_px(64))
        self.picture_button.clicked.connect(self.cycle_picture)
        layout.addWidget(self.picture_button)

        self.hint = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.hint.setObjectName("gameHint")
        # 3.11: THE PICTURE'S BOX HUGS THE PICTURE (its height follows its width; see _update_hint), so
        # "the bottom of the picture" is the bottom of this widget and the spare room of the panel is
        # shared out by the stretches around it and around the level box, not hidden inside a tall
        # label with the picture floating in the middle of it.
        self.hint.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                                QtWidgets.QSizePolicy.Policy.Fixed)
        self.hint.setFixedHeight(self.win.side_px(230))
        self.hint.installEventFilter(self)
        layout.addStretch(1)
        layout.addWidget(self.hint)

        # 3.11: SPACE ABOVE AND BELOW THE LEVEL BOX, THE SAME ON BOTH SIDES, so it sits in the middle
        # between the picture and the New game / Exit buttons. Harry's words: "put some space between
        # the level setting box and the new game and exit buttons ... centre between bottom of picture
        # and the other boxes."
        layout.addSpacing(self.win.side_px(LEVEL_GAP))
        layout.addStretch(1)
        self.difficulty_button = QtWidgets.QPushButton()
        self.difficulty_button.setObjectName("gameButton")
        self.difficulty_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.difficulty_button.setMinimumHeight(self.win.side_px(68))
        self.difficulty_button.clicked.connect(self.cycle_difficulty)
        layout.addWidget(self.difficulty_button)
        layout.addStretch(1)
        layout.addSpacing(self.win.side_px(LEVEL_GAP))

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(self.win.side_px(14))
        self.new_button = QtWidgets.QPushButton()
        self.new_button.setObjectName("gameButton")
        self.new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_button.setMinimumHeight(self.win.side_px(72))
        self.new_button.clicked.connect(self.start_again)
        controls.addWidget(self.new_button, 1)

        self.exit_button = QtWidgets.QPushButton()
        self.exit_button.setObjectName("gameButton")
        self.exit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.exit_button.setMinimumHeight(self.win.side_px(72))
        self.exit_button.clicked.connect(self.leave.emit)
        controls.addWidget(self.exit_button, 1)
        layout.addLayout(controls)

        self.retitle()
        return panel

    def retitle(self) -> None:
        title = self.win.t("journey_jigsaw.title")
        new_game = self.win.t("journey_jigsaw.new_game")
        exit_game = self.win.t("journey_jigsaw.exit")
        levels = (self.win.t("journey_jigsaw.beginner"),
                  self.win.t("journey_jigsaw.medium"),
                  self.win.t("journey_jigsaw.expert"))
        # Read off the one table, so a picture added there is named here without anybody
        # having to remember this line exists.
        pictures = tuple(self.win.t(key) for _name, key in PICTURES)
        level = levels[self.game.difficulty]
        picture_name = pictures[self.game.picture]
        # Both of these are the value on its own, with no label in front: see the note in
        # prayer_day_journey.retell. A button does not wrap, so a prefix is width the 7in has to
        # find in ten languages, and the longest translation sets it for everybody.
        picture = picture_name
        difficulty = level
        self.title.setText(title)
        self.picture_button.setText(picture)
        self.difficulty_button.setText(difficulty)
        self.new_button.setText(new_game)
        self.exit_button.setText(exit_game)

        title_font = QtGui.QFont(Fonts.for_panel(title))
        title_font.setPixelSize(self.win.px(38))
        title_font.setWeight(QtGui.QFont.Weight.Bold)
        self.title.setFont(title_font)
        for button, words in ((self.picture_button, picture),
                              (self.difficulty_button, difficulty),
                              (self.new_button, new_game),
                              (self.exit_button, exit_game)):
            button_font = QtGui.QFont(Fonts.for_panel(words))
            button_font.setPixelSize(self.win.px(27))
            button_font.setWeight(QtGui.QFont.Weight.Bold)
            button.setFont(button_font)

    def follow_theme(self) -> None:
        c = palette()
        radius = self.win.side_px(12)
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
        self.companion.setStyleSheet(
            f"QWidget#journeyJigsawCompanion {{ background: {c.paper}; color: {c.ink}; }}"
            f"QLabel {{ color: {c.ink}; background: {c.paper}; }}"
            # paper AND ink, never panel AND paper. The pack had background:panel with
            # color:paper, which reads as black-on-#1C1C1C after dark -- measured at tone 0 on
            # tone 28, a contrast ratio of about 1.1 to 1, so a child could not read which
            # picture or which size they were on. paper and ink are the one pair this palette
            # guarantees to be opposites in both themes, which is why the rest of the app is
            # built out of them; the :pressed line below already had it right, and that
            # disagreement inside one rule set is what gave it away.
            f"QPushButton#gameButton {{ background: {c.paper}; color: {c.ink}; "
            f"border: {edge}px solid {c.ink}; border-radius: {radius}px; }}"
            f"QPushButton#gameButton:pressed {{ background: {c.pressed}; color: {c.ink}; }}"
            f"QLabel#gameTitle {{ font-size: {title}px; font-weight: bold; }}"
            f"QLabel#gameStatus {{ font-size: {body}px; }}"
            f"QPushButton#gameButton {{ font-size: {label}px; font-weight: bold; }}"
        )
        self._update_hint()
        self.update()

    def open_on_a_random_one(self) -> None:
        """Called by open_a_game, and deliberately NOT by start_again.

        start_again is the New Game button. If the picture changed there, a child who wanted
        another go at the one in front of them would be handed a different one every time --
        and on the maze, where the same method sits beside a speed-run clock, it would move
        the board out from under somebody trying to beat their own time. Opening the game is
        a new visit; pressing New Game is another go at this.
        """
        self._down_slot = None
        self.game.pick_a_picture(self.pick)
        self.changed.emit()

    def cycle_picture(self) -> None:
        self._down_slot = None
        self._dragging = False
        self.game.cycle_picture()
        self.retitle()
        self.changed.emit()

    def cycle_difficulty(self) -> None:
        self._down_slot = None
        self._dragging = False
        self.game.cycle_difficulty()
        self.retitle()
        self.changed.emit()

    def start_again(self) -> None:
        self._down_slot = None
        self._dragging = False
        self.game.restart()
        self.changed.emit()

    def press(self, action) -> None:
        """Optional host-key compatibility; touch remains the normal control."""
        if str(action).lower() in ("back", "exit", "escape"):
            self.leave.emit()

    def _cell_at(self, point: QtCore.QPointF) -> int | None:
        if not self.rect().contains(point.toPoint()) or self.width() <= 0 or self.height() <= 0:
            return None
        columns, rows = self.game.columns, self.game.rows
        col = min(columns - 1, max(0, int(point.x() * columns / self.width())))
        row = min(rows - 1, max(0, int(point.y() * rows / self.height())))
        return row * columns + col

    def _begin_pointer(self, point: QtCore.QPointF) -> None:
        self._down_slot = self._cell_at(point)
        self._down_at = point
        self._pointer = point
        self._dragging = False
        self.update()

    def _move_pointer(self, point: QtCore.QPointF) -> None:
        if self._down_slot is None:
            return
        self._pointer = point
        distance = point - self._down_at
        if distance.x() * distance.x() + distance.y() * distance.y() > self.win.px(18) ** 2:
            self._dragging = True
        self.update()

    def _end_pointer(self, point: QtCore.QPointF) -> None:
        source, target = self._down_slot, self._cell_at(point)
        dragged = self._dragging
        self._down_slot = None
        self._dragging = False
        if source is None or target is None:
            self.update()
            return
        moves = self.game.moves
        if dragged:
            self.game.swap(source, target)
        else:
            self.game.press(target)
        # A tile that changed places clicks; the one that finishes the picture leaves the
        # jingle to say it (3.28).
        if self.game.moves != moves and not self.game.complete:
            self.win.effects.play("tile")
        self.changed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._ignore_mouse_release = False
            self._begin_pointer(event.position())
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._move_pointer(event.position())
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._ignore_mouse_release:
            self._ignore_mouse_release = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._end_pointer(event.position())
            event.accept()

    @staticmethod
    def _touch_position(event):
        points = event.points() if hasattr(event, "points") else event.touchPoints()
        if not points:
            return None
        point = points[0]
        return point.position() if hasattr(point, "position") else point.pos()

    def event(self, event):
        kind = event.type()
        if kind in (QtCore.QEvent.Type.TouchBegin,
                    QtCore.QEvent.Type.TouchUpdate,
                    QtCore.QEvent.Type.TouchEnd):
            point = self._touch_position(event)
            if point is None:
                return True
            if kind == QtCore.QEvent.Type.TouchBegin:
                self._begin_pointer(point)
            elif kind == QtCore.QEvent.Type.TouchUpdate:
                self._move_pointer(point)
            else:
                self._end_pointer(point)
                self._ignore_mouse_release = True
            event.accept()
            return True
        return super().event(event)

    def eventFilter(self, watched, event):
        if watched is self.hint and event.type() == QtCore.QEvent.Type.Resize:
            self._update_hint()
        return super().eventFilter(watched, event)

    def _source_rect(self, piece: int, image) -> QtCore.QRectF:
        columns, rows = self.game.columns, self.game.rows
        row, col = divmod(piece, columns)
        x0 = col * image.width() / columns
        x1 = (col + 1) * image.width() / columns
        y0 = row * image.height() / rows
        y1 = (row + 1) * image.height() / rows
        return QtCore.QRectF(x0, y0, x1 - x0, y1 - y0)

    def _target_rect(self, slot: int) -> QtCore.QRectF:
        columns, rows = self.game.columns, self.game.rows
        row, col = divmod(slot, columns)
        x0 = col * self.width() / columns
        x1 = (col + 1) * self.width() / columns
        y0 = row * self.height() / rows
        y1 = (row + 1) * self.height() / rows
        return QtCore.QRectF(x0, y0, x1 - x0, y1 - y0)

    def paintEvent(self, _):
        c = palette()
        image = self._image()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        parchment.fill(painter, self.rect(), c.paper)
        if image.isNull():
            return

        for slot, piece in enumerate(self.game.order):
            if self._dragging and slot == self._down_slot:
                continue
            painter.drawPixmap(self._target_rect(slot), image, self._source_rect(piece, image))

        line = QtGui.QPen(QtGui.QColor(c.line), self.win.px(2))
        painter.setPen(line)
        columns, rows = self.game.columns, self.game.rows
        for step in range(1, columns):
            x = self.width() * step / columns
            painter.drawLine(QtCore.QPointF(x, 0), QtCore.QPointF(x, self.height()))
        for step in range(1, rows):
            y = self.height() * step / rows
            painter.drawLine(QtCore.QPointF(0, y), QtCore.QPointF(self.width(), y))

        if self.game.selected is not None and not self._dragging:
            painter.setPen(QtGui.QPen(QtGui.QColor(c.lapis), self.win.px(7)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._target_rect(self.game.selected).adjusted(
                self.win.px(4), self.win.px(4), -self.win.px(4), -self.win.px(4)))

        if self._dragging and self._down_slot is not None:
            piece = self.game.order[self._down_slot]
            cell = self._target_rect(self._down_slot)
            floating = QtCore.QRectF(self._pointer.x() - cell.width() / 2,
                                     self._pointer.y() - cell.height() / 2,
                                     cell.width(), cell.height())
            painter.setOpacity(0.92)
            painter.drawPixmap(floating, image, self._source_rect(piece, image))
            painter.setOpacity(1.0)
            painter.setPen(QtGui.QPen(QtGui.QColor(c.lapis), self.win.px(7)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(floating)

    def _update_hint(self) -> None:
        if not hasattr(self, "hint"):
            return
        image = self._image()
        if image.isNull() or self.hint.width() <= 0 or self.hint.height() <= 0:
            self.hint.clear()
            return
        # Height from width, so the box is exactly as tall as the picture it holds.
        wide = self.hint.width()
        tall = max(1, round(wide * image.height() / max(1, image.width())))
        if self.hint.height() != tall:
            self.hint.setFixedHeight(tall)
        shown = image.scaled(QtCore.QSize(wide, tall), Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        self.hint.setPixmap(shown)

    def showEvent(self, event):
        self.win.effects.arm()
        self.retitle()
        self.follow_theme()
        super().showEvent(event)

    def hideEvent(self, event):
        self._lifecycle_timer.stop()
        super().hideEvent(event)

    def _look_for_a_win(self) -> None:
        """Runs after every change. See salaah/winning.py for why it is once and not always."""
        announce_if_won(self, self.game.complete, "jingle")
