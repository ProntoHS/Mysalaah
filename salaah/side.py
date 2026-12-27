"""The second screen: a 7" touchscreen stood upright (600 x 1024) beside the main display.

It gives the main screen's whole width to the words. It shows:

    between prayers   the Qibla compass, from start-up, so the mat can be lined up at any time
                      (while the compass is switched off: the standing figure and the volume bar)
    during a prayer   the posture figure, as large as the screen allows, with the X2 / X3
                      circle in its top right corner (the volume is in the main screen's bar)

With no second screen, none of this is used and the main screen works as it always has, with the
picture on its left.

The 7" is turned upright by the operating system (see the README), so the app simply sees a tall
screen. Its touch has to be tied to that screen too, or a touch on the 7" lands on the 16".
"""
from __future__ import annotations

from . import parchment
from .knowledge import KnowledgeScreen
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts, PostureView
from .theme import palette


class Strip(QtWidgets.QWidget):
    """A line or two across the top of the 7", in the mat's ink with paper lettering. There only
    while it has something to say and nothing else has the screen."""

    SHARE = 0.105                  # of the height of the 7"
    tapped = Signal()

    def __init__(self, window):
        super().__init__()
        self.win, self.lines, self.free = window, ("", ""), True
        # Never the reason the window is wider than the glass: see show_game.
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedHeight(90)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()

    def say(self, first: str, second: str = "") -> None:
        self.lines = first, second
        self.refresh()

    def refresh(self, free: bool | None = None) -> None:
        self.free = self.free if free is None else free
        self.setVisible(bool(self.lines[0]) and self.free)
        self.update()

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(palette().ink))
        painter.setPen(QtGui.QColor(palette().paper))
        lines = [line for line in self.lines if line]
        w, h = self.width(), self.height()
        each = h * 0.84 / max(1, len(lines))
        for n, line in enumerate(lines):
            box = QtCore.QRectF(w * 0.03, h * 0.08 + n * each, w * 0.94, each)
            font = QtGui.QFont(Fonts.for_panel(line))
            font.setBold(n == 0)
            size = int(h * (0.31 if len(lines) > 1 else 0.36))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            while True:
                font.setPixelSize(size)
                painter.setFont(font)
                needs = painter.boundingRect(box, int(flags), line)
                if size <= 12 or (needs.height() <= box.height() and needs.width() <= box.width()):
                    break
                size -= 1
            painter.drawText(box, int(flags), line)
        painter.end()

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()):
            self.tapped.emit()


class Ask(QtWidgets.QWidget):
    """A question across the top of the 7", with two answers: "Has Ramadan begun?" (3.47)."""

    SHARE = 0.17                   # of the height of the 7"
    answered = Signal(bool)

    def __init__(self, window):
        super().__init__()
        self.win, self.words, self.free, self.boxes = window, ("", "", ""), True, ()
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedHeight(160)
        self.hide()

    def put(self, question: str, yes: str, no: str) -> None:
        if (question, yes, no) != self.words:
            self.words = question, yes, no
            self.refresh()

    def refresh(self, free: bool | None = None) -> None:
        self.free = self.free if free is None else free
        self.setVisible(bool(self.words[0]) and self.free)
        self.update()

    def line(self, painter, box, words, size, colour) -> None:
        font = QtGui.QFont(Fonts.for_panel(words))
        font.setBold(True)
        while size > 12:
            font.setPixelSize(int(size))
            if QtGui.QFontMetricsF(font).horizontalAdvance(words) <= box.width():
                break
            size -= 1
        painter.setFont(font)
        painter.setPen(QtGui.QColor(colour))
        painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), words)      # "؟" is a letter of its own direction

    def paintEvent(self, _):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        ink, paper = QtGui.QColor(palette().ink), QtGui.QColor(palette().paper)
        painter.fillRect(self.rect(), ink)
        w, h = float(self.width()), float(self.height())
        self.line(painter, QtCore.QRectF(w * .04, h * .05, w * .92, h * .36), self.words[0], h * .21, paper)
        wide = w * .45
        first, second = QtCore.QRectF(w * .035, h * .45, wide, h * .45), QtCore.QRectF(w * .515, h * .45, wide, h * .45)
        self.boxes = (second, first) if self.win.settings.lang in ("ar", "ur") else (first, second)
        for n, box in enumerate(self.boxes):
            painter.setPen(QtGui.QPen(paper, 3))
            painter.setBrush(paper if n == 0 else Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 14, 14)
            self.line(painter, box.adjusted(8, 0, -8, 0), self.words[1 + n], h * .185, ink if n == 0 else paper)
        painter.end()

    def mouseReleaseEvent(self, event):
        for n, box in enumerate(self.boxes):
            if box.contains(event.position()):
                self.answered.emit(n == 0)
                return


class SideWindow(QtWidgets.QWidget):
    """The 7" screen's own window. The main window owns it and says what to show."""

    IDLE_PICTURE = "postures/standing_arms_down.png"

    def __init__(self, window, compass_screen=None):
        super().__init__()
        self.win = window
        self.setWindowTitle("Salaah (posture)")
        self.setObjectName("sideRoot")
        self.setAutoFillBackground(True)
        px = window.px

        self.stack = QtWidgets.QStackedWidget(self)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # Above whatever is shown between prayers, and only then: what a parent has to know about
        # the PIN. A tap opens Manage PIN on the big screen, where the PIN stops it.
        self.strip = Strip(window)
        self.strip.tapped.connect(window.open_the_pin)
        lay.addWidget(self.strip)
        #: Ramadan and Eid (3.47): is it time, and are the prayer times right?
        self.check = Strip(window)
        self.check.tapped.connect(window.open_the_times)
        lay.addWidget(self.check)
        self.ask = Ask(window)
        self.ask.answered.connect(window.answer_the_question)
        lay.addWidget(self.ask)
        lay.addWidget(self.stack, 1)

        # The compass. It keeps watching after it is lined up, as the mat can be moved.
        # What the 7" offers between prayers now that the compass has gone: three things to
        # read, chosen here and opened on the big screen.
        self.corner = KnowledgeScreen(window)
        self.corner.chose.connect(window.chose_on_the_small_screen)
        self.stack.addWidget(self.corner)

        self.compass = compass_screen
        if self.compass is not None:
            self.compass.stays = True
            self.stack.addWidget(self.compass)

        # The posture picture, filling the screen.
        self.prayer = QtWidgets.QWidget()
        self.prayer.setObjectName("sidePrayer")
        column = QtWidgets.QVBoxLayout(self.prayer)
        column.setContentsMargins(px(10), px(10), px(10), px(10))
        column.setSpacing(0)
        self.posture = PostureView(window.images, Fonts.english_family)
        self.posture.scale = window.s
        self.posture.modes = window.posture_modes
        self.posture.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                                   QtWidgets.QSizePolicy.Policy.Expanding)
        column.addWidget(self.posture, 1)
        self.stack.addWidget(self.prayer)

        self.stack.currentChanged.connect(
            lambda _n: [each.refresh(self.between_prayers) for each in (self.strip, self.check, self.ask)])
        self.dim = QtWidgets.QWidget(self)
        self.dim.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.dim.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.dim.hide()
        self.follow_theme()

    # What to show

    def show_idle(self) -> None:
        """Between prayers: the Knowledge Corner, or the compass where one is switched on."""
        self.set_dim(0)
        self.idle = True
        if self.compass is not None and self.win.settings.qibla_start:
            self.stack.setCurrentWidget(self.compass)
            self.compass.open()
            return
        self.stack.setCurrentWidget(self.corner)

    show_compass = show_idle

    def show_prayer(self) -> None:
        self.idle = False
        if self.compass is not None:
            self.compass.close_screen()
        self.stack.setCurrentWidget(self.prayer)

    #: The call to prayer borrows the 7in the same way a game does -- it brings its own
    #: widget and this only mounts it -- so it is the same method under a name that says
    #: which of the two is happening. See call.CallBox.small_screen_panel.

    def show_call(self, companion):
        return self.show_game(companion)

    #: A topic page's words (2.90), while its film has the big screen: the same borrowing.
    def show_topic(self, companion):
        return self.show_game(companion)

    def show_game(self, companion):
        """Lend the 7" to a game, which brings its own widget for it.

        REPLACES show_jigsaw, which took a PICTURE and built the panel here. That was fine for
        one game and wrong for three: each of the three dual-touch games added in 1.97 puts
        something different on the 7in -- a hint picture and a piece count, a question with
        answer buttons, a maze's item tally and its Difficulty and New Game controls -- and a
        method here that knew how to build each of them would be this file growing a copy of
        every game.

        So the game owns its companion and this only mounts it. The widget is added to the
        stack once and kept: a game is built on first open now (see ui.open_a_game) and a child
        goes in and out of the same game repeatedly, so adding and removing it each time would
        churn the stack for no gain. Games hand the screen back by calling show_idle.
        """
        if self.stack.indexOf(companion) < 0:
            # A PAGE TAKES THE SCREEN IT IS GIVEN AND MAY NEVER ASK FOR MORE.
            #
            # This window is a top level window, and a top level window cannot be narrower than
            # its own minimum -- which a layout works out from its children. So a panel whose
            # contents would not fit simply made the WINDOW bigger, and a window bigger than the
            # 7in it sits on spills onto the main screen. That is what the Prayer Day Journey
            # did: one row of two side-by-side buttons wanted 1285px on a 1080px panel, 1479px
            # in Russian, and eight of the ten languages overran.
            #
            # Two things make a per-game fix insufficient on its own. The stack KEEPS every page
            # it has ever been shown, and its minimum is the largest of them -- so one bad panel
            # held the window wide for every game opened afterwards, which is why the maze and
            # the jigsaw looked guilty when measured after it and fitted perfectly well when
            # measured alone. And the width of a label is a translation away from changing, so
            # the fault arrives again whenever a pack is edited by somebody who will never see
            # this file.
            #
            # Ignored is the policy that says what is wanted: the page's own size hint and
            # minimum are disregarded, and it is handed exactly the room the window has. If some
            # future panel really will not fit, its contents are clipped inside the 7in -- which
            # is a visible fault on the screen it belongs to, instead of an invisible one on the
            # screen next door.
            companion.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                    QtWidgets.QSizePolicy.Policy.Ignored)
            self.stack.addWidget(companion)
            if hasattr(companion, "follow_theme"):
                companion.follow_theme()
        self.idle = False
        self.set_dim(0)
        self.stack.setCurrentWidget(companion)
        return companion

    @property
    def showing_game(self) -> bool:
        """Whether a game's own panel is on the 7in rather than the corner or the posture."""
        now = self.stack.currentWidget()
        return now is not None and now not in (self.corner, self.prayer, self.compass)

    def close_screens(self) -> None:
        if self.compass is not None:
            self.compass.close_screen()

    @property
    def showing_idle(self) -> bool:
        """Whether the 7" is showing what it shows between prayers -- whichever that is.

        Asked rather than worked out from the page on top, because between prayers and during
        one the same page can be in front: with the compass switched off, both are the posture
        view, showing a standing figure in one case and the posture being prayed in the other.
        """
        return getattr(self, "idle", True)

    @property
    def between_prayers(self) -> bool:
        """The menu or the compass is in front, rather than a prayer, a call or a game."""
        return self.stack.currentWidget() in (self.corner, self.compass)

    @property
    def showing_corner(self) -> bool:
        return self.stack.currentWidget() is self.corner

    @property
    def showing_compass(self) -> bool:
        return self.compass is not None and self.stack.currentWidget() is self.compass

    def set_dim(self, percent: int) -> None:
        if percent <= 0:
            self.dim.hide()
            return
        self.dim.setStyleSheet(f"background: rgba(0,0,0,{int(255 * percent / 100)});")
        self.dim.setGeometry(self.rect())
        self.dim.show()
        self.dim.raise_()

    def follow_theme(self) -> None:
        self.corner.follow_theme()
        pal = self.palette()
        pal.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(palette().paper))
        self.setPalette(pal)
        self.setStyleSheet(self.win.stylesheet())
        for widget in self.findChildren(QtWidgets.QWidget):
            widget.update()

    def paintEvent(self, event):
        """The parchment, in the coloured theme only (3.09); light and dark paint as before."""
        if palette().colour:
            painter = QtGui.QPainter(self)
            parchment.paint(painter, self.rect(), parchment.SIDE)
            painter.end()
            return
        super().paintEvent(event)

    def resizeEvent(self, _):
        for each in (self.strip, self.check, self.ask):
            each.setFixedHeight(max(40, round(self.height() * each.SHARE)))
        self.dim.setGeometry(self.rect())
        # AND MEASURE THE PANEL AGAIN. fill_screen shows this window at 640x480 and then asks
        # the desktop to make it full screen; on Wayland the compositor grants that when it is
        # ready, and main.py asked how tall the panel was on the next line. Asking once, at
        # that moment, is asking before there is an answer -- which is how 2.00 came to lay the
        # 7in out at half size. Measuring here means the last word always comes from a
        # configure event that really happened, and it costs nothing: the games are built when
        # a child first opens one, long after start-up.
        self.win.measure_the_side_screen()
