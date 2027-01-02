"""Touchscreen interface for the mat display prototype. Runs full screen on the Pi's monitor."""
from __future__ import annotations

import json
import unicodedata
import math
import sys
import threading
import time
from collections import OrderedDict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import __version__
from .buttons import BACK, LOUDER, NEXT, QUIETER, SEQUENCE_PRESSES, VOLUME_STEP, VolumeSequence
from .backlight import Backlight
from . import audio
from .audio import Call, Recitation, Timings, clamp_volume, heard
from .audio import Span
from .effects import Effects
from .content import PRAYERS, Content, LanguagePack, StepRef, UnitEntry
from .family_ui import ASK_FOR, Household
from .filmsheet import KEEP, STAMP, film_now, how_it_turns, turn_inside_out
from .mosque import ArchButton, ArchShape, GearButton, MosqueScreen, ZoomVeil
from .pager import Arrow
from .rooms import DIVISIONS, Rooms
from .salaah_doors import Arches
from .prayer_times import Place, current_prayer, day_fraction, next_prayer, times_for
from .hijri import RAMADAN
from .homelife import EVERY
from .homeday import TOPIC, HomeDay, load_words as day_words, say_day, draw_day_line, DATE_SIZE, TIME_RED
from .special import Special
from . import asleep, banner_icons, battery_shown
from .timetable import Mawaqit, Timetable, look_for_a_sheet
from .pages import TextPage, build_pages
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import (joined, FONTS, MAX_ARABIC_PX, MIN_ARABIC_PX, Fonts, PixmapCache, PostureView,
                     ParallelText, Speaker, Switch, TextBox, VolumeBar, load_posture_modes,
                     load_timings, paint_house, paint_power, paint_speaker)
from .session import Debouncer, Page as SessionPage, PrayerSession
from .tasbih import TasbihScreen
from .timing import TimingScreen
from .compass import CompassScreen
from .side import SideWindow
from .quran import Quran
from .passages import ArchMenu, PassageList, PassageReader, Passages
from .duamenu import DuaMenu, SAYINGS, SAYINGS_ACROSS, CHILDREN_PAGE_2
from .light_letters import Screen as LightLettersScreen
from .star_rally import Screen as StarRallyScreen
from .touchscroll import DRAG, TouchScrolling
from .topics import ORDER, PROPHETS, TOPICS, KalimaPicture, TopicScreen, banner_title, topic_title
from .radio import RadioScreen, Stations
from .duaboard import DuaBoard
from .recite import Store, WordTimes
from .call import Adhan, CallBox
from .reading import (COLUMN_TEXT, NUMBER_LINE, READING_TEXT_SIZE_PX, Reader,
                      SurahList)
from .qibla import MOVED, Facing, NoCompass, bearing_to_kaaba, turn_needed
from .power import Fan, Halt, Layout, Outputs, StatusLed, kept_when_dark
from . import battery_page, saver
from .battery_shown import Keeper
from .heat import Heat
from .pulse import Pulse
from .settings import Settings
from . import parchment
from . import pin as pins
from . import theme
from types import SimpleNamespace

PAPER = "#F5F6F3"
INK = "#1D2327"
LAPIS = "#274B8F"
# The banner is black whatever the theme, so the place is picked out in a blue that reads on
# black rather than the ink-dark lapis used on paper.
BANNER_BLUE = "#8FB1F0"

#: The prayer times on the strip. Raised a tenth now the strip is taller than it was: a 16:10
#: screen hands the banner its slack (see banner_height) and the words are what people read.
BANNER_TEXT_PX = 31          # was 28
#: The place, its pin and the clock (3.65): twice what they were in 3.64 where the town's name is short enough, and
#: smaller, as far as the least, where it is long.
PLACE_TEXT_PX, PLACE_TEXT_LEAST = 72, 30
CLOCK_PX, CLOCK_GAP = 56, 18          # the height of the digital clock's figures, and the room between it and the ring
#: The foot of the painted Kaaba, as a share of the film's height, measured on the drawings in assets/welcome.
KAABA_FOOT = 657 / 1080

#: The hairline under the strip, at 1080p. 2.07 put the strip on the mat's own theme, which
#: means it paints the same colour as the page below it -- black on black for a dark mat -- and
#: a strip you can only find by the lettering on it is not a strip. So its edge is drawn
#: instead, in the theme's own line colour: #3A3D40 at night, #D9DCD6 by day. Harry chose this
#: over leaving it merged and over tinting the strip a shade off the page.
#:
#: IT COMES OUT OF THE STRIP, not off the top of the page, and it is subtracted in two places
#: that have to agree: the row's bottom margin, which keeps the children off it, and the Main
#: screen button's side, which would otherwise overflow that margin and be clipped. The border
#: itself does NOT shrink the widget's contents rect -- that was assumed once and measured to
#: be false -- so neither subtraction happens on its own. Both are counted in pixels by tests.
BANNER_RULE = 2

#: The volume control on the banner, at 1080p: the line and the knob that rides it.
#:
#: Larger since 2.34. Harry, after using it: "increase volume slider control size slightly".
#: The knob grew more than the line did, because the knob is what the thumb is aiming at and
#: the line is only where it has got to.
#:
#: THE WIDTH IS THE EXPENSIVE ONE and it is measured, not chosen. The strip has to hold a pin,
#: a place name, five prayer times, this, a Main screen button and sometimes a cog, and in 2.09
#: that overran at 1920 in Spanish -- which is why this went DOWN to 240 then. Measured again
#: at 2.34 across all ten languages, the slack on the strip was 155px in Arabic, the tightest,
#: and 498 in Hindi; 300 leaves Arabic 95px of air. Anything much past that and the times
#: start to give instead, which is what people actually read.
VOLUME_WIDTH = 300
VOLUME_LINE = 12
VOLUME_KNOB = 36

#: How large the percentage beside the volume bar is written. Harry, 27 November 2026: "remove
#: it & increase number font size twice as big" -- it was 26 with a box round it, and this is
#: the twice. ONE NUMBER, IN ONE PLACE, because it is used twice: the stylesheet writes the
#: type and the label reserves the width of "100%" at that type so the popup cannot change
#: width as the volume is dragged. Two copies of 52 would drift apart and the drift would show
#: up as a bar that moves under a finger, which is a horrible thing to trace back to a number.
VOLUME_READ_SIZE = 52

#: Milliseconds the volume slider stays open with nothing happening, before it puts itself
#: away. Restarted by every move of the slider, so it cannot close under a finger.
#:
#: Four seconds because of what the other end costs. Too short and it shuts while somebody is
#: deciding; too long and a child who has wandered off leaves the strip covered, on the one
#: control that is in front of the place name and the times. Pressing anywhere else closes it
#: at once in any case -- this is only for the press that never comes.
#: How long anything that opens over the page waits, with nobody touching it, before it puts
#: itself away. Harry, 27 November 2026, asked for ten seconds on the option lists and was
#: asked whether the volume slider's four should match: "make both 5 seconds".
#:
#: ONE NUMBER FOR BOTH, which is the point of it. A slider and a list of choices are the same
#: situation from the mat's side -- something is open over the page and the child has walked
#: off -- and two numbers for one situation is two things to get right and one to forget.
QUIET_BEFORE_IT_CLOSES = 5000

#: How long the prayer-steps screen stays lit with the prayer not moving on. A floor rather
#: than a fixed value -- see stir(). Three minutes is long enough for the longest prostration
#: and short enough that a mat left behind does not burn the night away.
PRAYER_QUIET_MINUTES = 3

#: The old name, kept because the volume slider is where this started.
VOLUME_POPUP_IDLE = QUIET_BEFORE_IT_CLOSES


class ClosesOnAPressElsewhere(QtCore.QObject):
    """Shuts [watch] when a press lands anywhere that is not [watch] or [key].

    THIS IS THE HALF A POPUP WINDOW USED TO DO FOR FREE. Until 2.57 the volume slider was a
    Qt popup, and a Qt popup takes the next press anywhere on the screen and closes on it --
    which on a mat with no keyboard and no back button is the only way out of it.

    It stopped being a window because of Wayland. A Wayland client is not allowed to place
    its own windows: it asks, and the compositor decides. Harry's mat is Wayland, and the
    slider's foot sat across the rule under the banner no matter what the app asked for --
    first measured on 25 November, and still wrong after a fix that worked on X11 and on the
    offscreen platform the suite uses. Neither of those is what he owns.

    Inside the banner, Qt lays the slider out in the banner's own coordinates and no
    compositor has a say, so it is exact everywhere -- and the banner CLIPS it, so even a
    mistake cannot put it across the rule: there is nothing below the rule for it to be drawn
    on. A worse position is now a worse-looking slider rather than one in the wrong place.

    The press is not swallowed, so whatever was pressed still gets it -- except a press on
    the key that opened the slider, which would otherwise close it and immediately reopen it.
    """

    def __init__(self, watch, key):
        super().__init__(watch)
        self.watch = watch
        self.key = key

    def eventFilter(self, who, event):
        kinds = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.TouchBegin)
        if event.type() not in kinds:
            return False
        watch = self.watch
        if watch is None or sip_deleted(watch) or not watch.isVisible():
            return False
        # A FINGER IS NOT A MOUSE (3.28). A touch event carries a list of points and no
        # position of its own, and asking it for one took the whole app down -- Harry: "when
        # trying to use the touch screen slider the app crashes and reboots".
        if event.type() == QtCore.QEvent.Type.TouchBegin:
            points = event.points()
            if not points:
                return False
            where = points[0].globalPosition().toPoint()
        else:
            where = event.globalPosition().toPoint()
        if watch.rect().contains(watch.mapFromGlobal(where)):
            return False
        watch.close()
        key = self.key
        if key is not None and not sip_deleted(key) \
                and key.rect().contains(key.mapFromGlobal(where)):
            return True        # the key closed it; do not let the press open it again
        return False


class ClosesWhenNobodyTouchesIt(QtCore.QObject):
    """Shuts an open option list after QUIET_BEFORE_IT_CLOSES with nothing touching it.

    Harry, 27 November 2026: "when selecting any option box, the new box appears which is
    fine but it will not disappear until an option is selected or a press is detected on
    another part of the screen. could we have a timer, 10 seconds, if no press is detected,
    option list disappears" -- and then, asked whether that should match the volume slider's
    four: "make both 5 seconds".

    A LIST LEFT OPEN IS A MAT WITH ITS SETTINGS COVERED UP. Qt's own answer is that the list
    waits for ever, which is right for a mouse and wrong for a thing a child wanders away
    from: the next person finds a list of languages over the page and no obvious way back
    except pressing somewhere they were not aiming for.

    ANY TOUCH RESTARTS IT, not just a press on a row. Someone scrolling a long list of
    languages with a finger is reading it, and a list that shuts while being read is worse
    than one that never shuts at all.
    """

    #: Everything that counts as somebody still being there.
    TOUCHES = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease,
               QtCore.QEvent.Type.MouseMove, QtCore.QEvent.Type.Wheel,
               QtCore.QEvent.Type.TouchBegin, QtCore.QEvent.Type.TouchUpdate,
               QtCore.QEvent.Type.KeyPress)

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.clock = QtCore.QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(QUIET_BEFORE_IT_CLOSES)
        self.clock.timeout.connect(self.put_it_away)
        view = box.view()
        view.viewport().installEventFilter(self)
        self.lid = view.window()
        if self.lid is not None:
            self.lid.installEventFilter(self)

    def put_it_away(self) -> None:
        if not sip_deleted(self.box):
            self.box.hidePopup()

    def eventFilter(self, who, event):
        kind = event.type()
        if who is self.lid:
            if kind == QtCore.QEvent.Type.Show:
                self.clock.start()
            elif kind == QtCore.QEvent.Type.Hide:
                self.clock.stop()
        if kind in self.TOUCHES and self.clock.isActive():
            self.clock.start()
        return False


#: How big the countdown on the Downloading box is drawn, before px() scales it for the
#: screen. (It was an hourglass until 2.97, drawn at 46 * 1.5; the size is kept.)
#: A further 15% since 3.30: Harry, "in the update box, the countdown timer, make it 15% bigger".
#: And 10% again in 3.60: "the update download timer, make 10% bigger".
COUNTDOWN_SIZE = round(46 * 1.5 * 1.15 * 1.1)

#: How much of an update has to be done, and for how long it has been going, before the
#: countdown dares to say a time. Before that a guess from a few bytes swings wildly.
COUNTDOWN_MIN_DONE = 0.03
COUNTDOWN_MIN_SECONDS = 2.0


def clock_text(seconds: int | None) -> str:
    """m:ss for a time left, or "…" while there is not yet enough to say one."""
    if seconds is None:
        return "…"
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


class Countdown(QtWidgets.QWidget):
    """A countdown for the update box: a ring that empties with the minutes and seconds left
    in the middle of it (2.97; Harry: "could it be a countdown timer, counting down instead?").

    THE TIME LEFT IS WORKED OUT FROM THE DOWNLOAD, AND IT IS REDRAWN WHEN BYTES ARRIVE, NOT BY
    A QTimer. The update runs on the UI thread, so no timer can fire while install() has it; a
    countdown on a timer would stand still for the whole download. What it reads is the share
    of the whole update done so far and the time since it began: time left = time so far
    divided by that share, less the time so far. Until 3% is done and two seconds have gone
    it says "…" rather than a guess. It never counts upwards (a slow patch of wifi holds it
    rather than putting it back), and it does not reach 0:00 until the update is done, so a
    slow ending reads as 0:01 and not as a broken clock. There are no words, so nothing to
    translate.
    """

    def __init__(self, size: int):
        super().__init__()
        self.setFixedSize(size, size)
        self.run = 0.0
        self.painted = 0.0
        self.known = False
        self.part = (0.0, 1.0)
        self.began = time.monotonic()
        self.left: int | None = None

    def seconds_left(self) -> int | None:
        """The seconds to show now, or None while it is too early to say. Never rises."""
        spent = time.monotonic() - self.began
        if self.run >= 1.0:
            self.left = 0
        elif self.run >= COUNTDOWN_MIN_DONE and spent >= COUNTDOWN_MIN_SECONDS:
            guess = max(1, round(spent / self.run - spent))
            self.left = guess if self.left is None else min(self.left, guess)
        return self.left

    #: How often it is allowed to repaint, in milliseconds. A 137MB release arrives in about
    #: two thousand 64KB lumps, and repainting on every one would have the mat spending its
    #: time drawing a countdown instead of reading its wifi.
    EVERY = 80

    #: How much sand a part of unknown length moves per call, as a share of whatever is left
    #: of that part. A share rather than a step, so it always moves and never arrives: a step
    #: would either run out of part or need a wrap, and the wrap is what this used to do.
    BLIND_SHARE = 0.02

    #: WHERE EACH PART OF AN UPDATE SITS IN THE ONE FALL OF SAND, as fractions of the glass.
    #:
    #: Harry, 28 November 2026: "when installing the hourglass reappears full... can they all
    #: 3 be consistent". They were not three hourglasses behaving differently. They were one
    #: glass whose number was being reset by `(run + step) % 1.0` -- fine for a job with no
    #: end in sight, and the download ends at exactly 1.0, so the wrap rolled it straight
    #: back to full at the handover.
    #:
    #: Consistency is now structural rather than agreed: the glass is filled once when the
    #: update starts, drains once, and is put away. Every part only moves it forward, and
    #: within its own span, so no part can send it back to where another part had got to.
    #:
    #: THE SHARES ARE MEASURED, NOT PICKED. Unpacking the real 137MB release takes 0.7s here
    #: and writes 158MB across 2,154 files; on a Pi's SD card, call it ten seconds. The
    #: checksum reads the same 137MB once, so two or three. Against a download of the same
    #: release: 110s on 10Mbps wifi, 44s on 25, 22s on 50 -- so the download is between
    #: two-thirds and nine-tenths of the whole wait depending on the house. 85/4/11 sits in
    #: that range. Getting it wrong makes the sand fall unevenly; it cannot make it go back.
    PARTS = {
        "downloading": (0.00, 0.85),
        "checking":    (0.85, 0.89),
        "unpacking":   (0.89, 1.00),
    }

    def __init__(self, size: int):
        super().__init__()
        self.setFixedSize(size, size)
        self.run = 0.0              # 0 at the start of the update, 1 when it is done
        self.began = time.monotonic()
        self.left = None            # the seconds shown, once there is enough to go on
        self.painted = 0.0
        self.known = False          # whether `run` is a real fraction or just motion
        self.part = (0.0, 1.0)      # the span of the glass the part now running owns

    def fill(self) -> None:
        """Back to the start, at the start of one update and nowhere else."""
        self.run = 0.0
        self.began = time.monotonic()
        self.left = None
        self.known = False
        self.part = (0.0, 1.0)
        self.update()

    def working_on(self, name: str) -> None:
        """Move to a named part of the job. An unknown name leaves the glass where it is --
        an updater that grows a fourth step must not be able to jolt the sand."""
        span = self.PARTS.get(name)
        if span is None:
            return
        self.part = span
        # Never backwards, even if a part is announced late or out of order.
        self.run = max(self.run, span[0])

    def showing(self, got: int = 0, total: int = 0) -> None:
        """Called as the work goes on. With a total, the sand is the true fraction of THIS
        part of the job; without one it creeps across the part and never leaves it.

        Must be cheap and must never raise: an hourglass is not allowed to be the reason an
        update fails.
        """
        low, high = self.part
        if total > 0:
            self.known = True
            here = low + (high - low) * min(1.0, max(0.0, got / total))
        else:
            here = self.run + (high - self.run) * self.BLIND_SHARE
        # THE COUNT ONLY EVER FALLS (the progress only ever grows). This is the whole fix, and it is one word: max.
        self.run = min(1.0, max(self.run, here))
        now = time.monotonic()
        if now - self.painted < self.EVERY / 1000:
            return
        self.painted = now
        self.update()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            # The download owns this thread. Without this the repaint is queued and never
            # delivered until the whole update is over, which is the thing being fixed.
            app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        side = min(self.width(), self.height())
        # RED, THE BACK BUTTONS' RED, since 2.99. Harry, 15 December 2026: "the countdown timer in
        # update box is great but make it red instead of white." The track, the ring and the
        # numbers all take it; the box is black, where this red reads.
        red = QtGui.QColor(COUNTDOWN_RED)
        width = max(2.0, side * 0.09)
        box = QtCore.QRectF(width / 2, width / 2, side - width, side - width)
        # The whole ring, faint, and over it the part still to go, emptying from the top.
        faint = QtGui.QColor(red)
        faint.setAlpha(70)
        pen = QtGui.QPen(faint)
        pen.setWidthF(width)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(box)
        pen = QtGui.QPen(red)
        pen.setWidthF(width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        left = max(0.0, 1.0 - self.run)
        if left > 0.005:
            painter.drawArc(box, 90 * 16, round(left * 360 * 16))
        text = clock_text(self.seconds_left())
        font = QtGui.QFont(self.font())
        font.setBold(True)
        font.setPixelSize(max(8, round(side * (0.27 if len(text) > 4 else 0.31))))
        painter.setFont(font)
        painter.setPen(red)
        painter.drawText(QtCore.QRectF(0, 0, side, side), int(Qt.AlignmentFlag.AlignCenter), text)
        painter.end()


#: How long "Reset high scores" has to be held before it does anything.
HOLD_TO_BE_SURE = 2000


class HoldToBeSure(QtWidgets.QPushButton):
    """A button that does nothing until it has been held down for two seconds, and fills from
    the left while it is being held so that the holding is visibly doing something.

    THIS IS AN "ARE YOU SURE" BOX THAT COSTS ONE STRING INSTEAD OF THREE. A dialog needs a
    question and two answers, and this mat carries ten language packs of which nine are
    translated by nobody qualified -- so three sentences is thirty entries and twenty-seven
    unchecked ones, to guard a child's game scores. A hold cannot happen by accident, which is
    the only thing the dialog was for.

    It emits `held` once and then resets. Letting go early is simply nothing happening, with
    no message to say so: the bar going back down says it.
    """

    held = Signal()

    TICK = 40

    def __init__(self, text: str, how_long: int = HOLD_TO_BE_SURE):
        super().__init__(text)
        self.how_long = how_long
        self.filled = 0.0
        self.since = 0.0
        self.clock = QtCore.QTimer(self)
        self.clock.setInterval(self.TICK)
        self.clock.timeout.connect(self._fill)

    def _fill(self) -> None:
        # MEASURED AGAINST THE CLOCK, NOT COUNTED IN TICKS. Adding TICK/how_long each time
        # assumes the timer fires exactly every TICK milliseconds, which ties the length of
        # the hold to the timer's interval: change one and the other silently changes with
        # it. It also makes the hold longer than it should be on a busy Pi, where a 40ms
        # timer does not fire every 40ms. The credits crawl keeps its position as a float
        # for the same reason, and this one was written the wrong way first -- it made my own
        # test read a half-finished hold as empty, because the hold had already finished.
        gone = (time.monotonic() - self.since) * 1000
        self.filled = min(1.0, gone / max(1, self.how_long))
        self.update()
        if self.filled >= 1.0:
            self.clock.stop()
            self.filled = 0.0
            self.update()
            self.held.emit()

    def _let_go(self) -> None:
        self.clock.stop()
        self.filled = 0.0
        self.update()

    def mousePressEvent(self, event):
        self.filled = 0.0
        self.since = time.monotonic()
        self.clock.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        # Deliberately NOT calling the base class's click: a tap on this button is a tap that
        # did not finish, and the whole point is that it does nothing.
        self._let_go()
        event.accept()

    def leaveEvent(self, event):
        self._let_go()
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.filled <= 0:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        c = theme.palette()
        across = round(self.width() * self.filled)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(QtCore.QRectF(self.rect()), self.height() / 2, self.height() / 2)
        painter.setClipPath(shape)
        tint = QtGui.QColor(c.progress_fill)
        tint.setAlpha(90)
        painter.fillRect(QtCore.QRect(0, 0, across, self.height()), tint)
        painter.end()


#: How fast "Where the words come from" takes itself to the bottom, in pixels a second, and
#: how long it waits before setting off. Harry, 27 November 2026: "can it auto scroll to the
#: bottom slowly and stop."
#:
#: 34 px/s was about a line of this page a second -- film-credit speed, which is the thing
#: this most resembles and the one people have the most practice reading. Harry, 28 November
#: 2026: "make it twice as fast." So 68, which is two lines a second: brisker than film
#: credits and still slower than a person scrolling by hand. The pause is so the top of the
#: page can be read standing still before anything moves; without it the first thing the page
#: does is slide away from under the heading, and it is left where it was -- doubling the
#: speed was asked for, cutting the pause was not.
CREDITS_CRAWL = 34.0 * 2
CREDITS_WAIT = 1500


class TakesItselfToTheBottom(QtCore.QObject):
    """Walks a scroll area gently to its end, once, and stops -- or stops the moment a finger
    arrives, whichever comes first.

    IT STOPS FOR GOOD WHEN TOUCHED, and that is the rule worth stating. A page that resumes
    after a touch fights the person reading it: they drag back to a name they want to read
    again and the page hauls them forward out of it. The crawl is a convenience for somebody
    standing in front of a mat with no mouse; the moment they take hold, it is theirs.

    FLOATING POINT, NOT WHOLE PIXELS. The obvious loop adds 1 to the scrollbar every so often,
    which ties the speed to the tick and comes out as a judder at any speed slow enough to
    read. The position is kept as a float and the bar is set from it, so 34 pixels a second is
    34 pixels a second whatever the tick is doing.

    Nothing runs when there is nothing to scroll: a short credits page on a big screen simply
    sits there, which is correct and is also what the test asks for.
    """

    #: A touch of any kind. Wheel and key included -- a mouse is not the only way in, and
    #: somebody who presses End should not then be dragged by the crawl.
    HANDS_ON = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.TouchBegin,
                QtCore.QEvent.Type.Wheel, QtCore.QEvent.Type.KeyPress)

    TICK = 30

    def __init__(self, area, speed: float = CREDITS_CRAWL, wait: int = CREDITS_WAIT):
        super().__init__(area)
        self.area = area
        self.speed = speed
        self.where = 0.0
        self.taken_over = False
        area.viewport().installEventFilter(self)
        area.installEventFilter(self)
        bar = area.verticalScrollBar()
        if bar is not None:
            bar.installEventFilter(self)
        self.clock = QtCore.QTimer(self)
        self.clock.setInterval(self.TICK)
        self.clock.timeout.connect(self.crawl)
        # Not started here: at this point the page has not been laid out and the scrollbar
        # still says there is nothing to scroll. The wait covers that as well as being the
        # pause the top of the page wants.
        QtCore.QTimer.singleShot(wait, self.set_off)

    def set_off(self) -> None:
        if self.taken_over or sip_deleted(self.area):
            return
        bar = self.area.verticalScrollBar()
        if bar is None or bar.maximum() <= 0:
            return                      # the whole page already fits; nothing to do
        self.where = float(bar.value())
        self.clock.start()

    def stop(self) -> None:
        self.taken_over = True
        self.clock.stop()

    def crawl(self) -> None:
        if sip_deleted(self.area) or not self.area.isVisible():
            self.clock.stop()
            return
        bar = self.area.verticalScrollBar()
        if bar is None:
            self.clock.stop()
            return
        # If something else moved the bar -- a scrollbar drag, a key -- follow it rather than
        # yanking the page back to where the crawl had got to.
        if abs(bar.value() - round(self.where)) > 2:
            self.where = float(bar.value())
        self.where += self.speed * self.TICK / 1000.0
        if self.where >= bar.maximum():
            bar.setValue(bar.maximum())
            self.clock.stop()           # arrived: stop, and do not start again
            return
        bar.setValue(round(self.where))

    def eventFilter(self, _who, event):
        if event.type() in self.HANDS_ON:
            self.stop()
        return False


def beside(key_left: int, key_width: int, popup_wide: int, screen, mirrored: bool) -> int:
    """Where to put the left edge of something hung beside a key on the top strip.

    A FUNCTION OF ITS OWN, and that is not tidiness. The offscreen Qt the suite runs on
    reports an 800x800 screen while the window under test is 1920 wide, so the clamp at the
    end of this swallows everything else: in Arabic the key sits at 1852 and the popup gets
    pinned to 376 whatever side it was aiming for. A test that reads the finished geometry
    therefore cannot see the rule at all -- which it proved, by passing with the mirroring
    taken out. Asked directly, with the screen handed in, it is the same question on every
    platform.

    BESIDE MEANS FURTHER ALONG THE STRIP, not "to the right". In Arabic and Urdu the window
    is laid out right to left and the speaker leads the strip from the right-hand end; hanging
    the slider off its right edge there puts it through the edge of the glass, and the clamp
    would then shove it back across the key it came out of -- a slider sitting on its own
    button, which cannot then be pressed to shut it. Same rule TopBar.place_between settled
    on at 2.52.

    THE CLAMP IS THE LAST WORD and stays: a longer slider, a narrower screen or a language
    nobody has added yet can still need it.

    screen.right() IS THE LAST PIXEL INSIDE, not the first one outside. The line this
    replaced read `screen.right() - popup.width()`, which holds the popup a pixel short of
    the edge. Harmless, and wrong in the same way the bluetooth ring was at 2.52 -- the same
    off-by-one, found again while moving the thing that sits next to it.
    """
    want = key_left - popup_wide if mirrored else key_left + key_width
    return min(max(screen.left(), want), screen.right() + 1 - popup_wide)

#: The gap on the strip between the volume slider and what comes after it -- the cog, or the
#: Main screen button where there is no cog. At Harry's asking: the slider's right-hand end sat
#: hard against the next thing along, and on a bar where everything else has air around it that
#: reads as the two being one control.
#: The air between the map pin and the place name. Small on purpose: see make_banner. The
#: pin is trimmed of its transparent columns first, so this is the whole of the gap the
#: layout adds -- what is left beyond it is the text label's own left bearing.
PIN_GAP = 0
# How tall the black strip across the top is, at 1080p. Fixed rather than left to whatever is
# in it, because what is in it differs: the screens with a Main screen button came out five
# pixels taller than the front door and the mosque, and going between them the strip visibly
# grew. Harry saw it the other way round -- the main page's looking thin -- which is the same
# five pixels. It is the slider's own height (52, a finger rather than a mouse) plus the row's
# margins, so the strip is as tall as the tallest thing that HAS to fit in it, and anything
# added later has to fit rather than push it about.
BANNER_TALL = 52 + 10 + 10
#: The red/green ring on the prayer strip, at 1080p. Was 68, and it moved from the right-hand
#: end to the left at 2.40 when the house took its place. Up by a sixth with everything else
#: on that strip, for the reason BIGGER_ON_THE_PRAYER_STRIP gives.
DOT_PX = 80
#: How much the prayer strip's own controls grew when the strip did. It was forty pixels short
#: of every other strip on Harry's 1920x1200 screen; given that back, the boxes and the switch
#: on it were still sized for the old height and sat in it looking lost. Harry: "make slightly
#: bigger to take advantage of extra height". A sixth is what fills the new height while
#: keeping the same air above and below -- the type sizes beside it in stylesheet() are the
#: same step, applied by hand so each one lands on a whole pixel.
BIGGER_ON_THE_PRAYER_STRIP = 7 / 6
# The pair of chevrons that walks a board's cards, at 1080p. It was 88, bigger than the reading
# bar's 64 ("a board is read standing in front of it"). Harry, 21 December 2026: "the <> buttons
# for both should be same size and location as the individual kalima pages" -- so the same 64.
BOARD_ARROW = READING_TEXT_SIZE_PX
STONE = "#6B737A"
LINE = "#D9DCD6"
MINT = "#3C8D6B"
BRICK = "#B4443A"
#: The update box's countdown, 2.99: the same red as Back and the other ways out.
COUNTDOWN_RED = BRICK
#: The one type size on the prayer screen's strip -- prayer, rak'ah, Translation and
#: Transliteration alike, at 1080p. 2.74. See ThePrayerStripFitsTest for how it was chosen.
STRIP_WORDS = 30
#: The Settings page's rectangles, padding above and below the words, at 1080p. 14 until 2.74;
#: three pixels off each of the page's pills is the last of the room About needed in Chinese
#: -- see the note where the Sources heading used to be built.
SET_PILL_PAD = 11
#: The same, for the rows of what the mat is attached to: there are five since 3.47, and in Chinese the page
#: would scroll. Five pixels a side, half the gaps between them, and half the gap above.
SET_FIVE_PAD = 6
#: The version's gap from the bottom of the Settings page, at 1080p. 2.74.
VERSION_FOOT = 14
#: The ring outline on the answer the ring has moved to in a Notice -- gold, because it has to
#: stand out on the black box AND on the brick-red Yes. 2.74; see Notice.pick.
PICKED = "#F2C94C"
# Joined to a network that cannot reach anything. Neither green nor red would be true, and this
# is the state the mat actually spent an evening in.
AMBER = "#C08A2E"

# How large the Settings page is set. Raised together in 1.83 -- Harry: "increase font sizes to
# take advantage of extra room now" -- with the room coming from the cog, the school picker and
# the recitation note, all three of which went in the same version. They live here rather than
# inline because they have to be chosen together against one question: does the page still fit
# a 1920x1080 monitor in every language the mat speaks? Chinese is the one that decides it, by
# about 100 points over English, because CJK glyphs carry more line height at the same size.
# Raise any of these and the test that measures all seven languages will say so.
SET_HEAD = 37           # a section heading
SET_HINT = 24           # the small print under one, where there still is any
SET_VALUE = 29          # a setting's current value, and the words beside the switches
SET_PICKER = 31         # a dropdown while it is shut
SET_PICKER_TALL = 51    # how tall a shut dropdown is, which the text size alone does not set
#: THE ROWS INSIDE A DROPDOWN WHILE IT IS OPEN, which is a different question from the box.
#: Harry, 19 November 2026: "when selecting an option from a drop menu, the drop down list is
#: small and its easy to select the wrong option, can you make drop down box twice as big when
#: selecting." A shut box is read; an open row is pressed with a finger, and a finger is about
#: 9mm across. Twice the shut box's height is 102px at 1920x1080, which on a 16in panel is
#: about 11mm -- comfortably over the bar and still ten rows inside a 1080-tall screen.
SET_PICKER_ROW = 102    # how tall each row is in the open list
SET_PICKER_ROW_TEXT = 42  # and how big its words are. NOT set by the stylesheet alone: every
                          # row carries its own face, chosen for its own script, so the size
                          # has to go on with it -- see dropdown().
SET_CHOICE = 31         # a row of circles to choose between
SET_KNOB = 35           # the circle itself
SET_KNOB_EDGE = 3       # and the line round it, which Qt draws OUTSIDE that 35
#: WHAT THE BOY/GIRL CIRCLE ACTUALLY MEASURES ON THE GLASS, which is not SET_KNOB. A Qt
#: stylesheet ::indicator takes width/height as the box INSIDE the border, so a 35px circle
#: with a 3px line round it draws 41px across -- confirmed by grabbing the button and counting
#: the ink, not by reading the box model and hoping.
#:
#: Named because two things now depend on it. Harry, 27 November 2026: "can you have the 4
#: circles for ring, audio, wifi, location be the same size circle as the circle for boy/girl."
#: Setting those dots to SET_KNOB would have left them six pixels short of the thing they are
#: supposed to match, and six pixels is exactly the kind of near-miss that looks like
#: carelessness rather than a choice.
SET_DOT = SET_KNOB + 2 * SET_KNOB_EDGE
SWITCH_AIR = 8           # above each switch on the Settings page, now that each is one line
SLEEP_CHOICES = (3, 5, 10, 30, 0)    # minutes before the screens go off; 0 is never
NEVER_HOME = 15          # on a mat set never to sleep, minutes untouched before it goes back to the home page (3.53)
SLEEP_PICKER_WIDTH = 250
GROWN_UP_STAYS = 120.0   # after the right PIN, how long before it is asked for again, in seconds
SET_PILL = 31           # the four boxes in the two-column block, on this page only

# The posture screen has no backlight of its own, so it is dimmed by drawing a black film over
# it. These ease that off: matched one-for-one to the slider it runs ahead of the monitor, which
# dims for real. 0.6 was picked by looking at the two screens side by side, not by arithmetic.
VEIL_STRENGTH = 0.6
VEIL_MOST = 60          # never darker than this: the postures still have to be followed
NIGHT = "#0B0C0D"
NIGHT_TEXT = "#E6E7E3"

# The seventh row of the language picker: Arabic, and nothing beside it.
#
# It is a language rather than a switch because that is what it is to the person using the mat.
# The six others say "show me the mat in this"; this one says "show me the Arabic and let me
# read it", which is the same kind of answer. Putting it anywhere else would have meant a
# second control saying "...and no meaning, thanks", which is the control that was just taken
# out for asking the same question twice.
#
# What it does: Harry's Arabic menus, the Qur'an across both pages instead of one with the
# meaning beside it, and no translation under anything. Words the mat has no Arabic for -- the
# Settings screen, the update messages -- fall back to English through the pack fallback that
# has always been there, so nothing goes blank.
ARABIC_ONLY = "ar"
#: What WirePlumber calls the mat's own sound output.
BUILT_IN_SINK = "Built-in Audio"

#: The Knowledge menu's tiles, in the order of the sheet: Wu'du and the six kalima, then the five
#: topics (2.83). Since 3.06 the prophets are not tiles here: ONE tile, Prophets, opens a menu of them. Each is a box in assets/knowledge-menu/menu.json.
KNOWLEDGE_TILES = ("wudu", "kalima", "pillars", "iman", "fasting", "prophets", "names", "umrah",
                   "hajj", "friday", "angels", "eidfitr", "eidadha")

NEXT_KEYS = {
    Qt.Key.Key_VolumeUp, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Right,
    Qt.Key.Key_PageDown, Qt.Key.Key_MediaNext, Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaTogglePlayPause,
}
BACK_KEYS = {Qt.Key.Key_VolumeDown, Qt.Key.Key_Left, Qt.Key.Key_PageUp, Qt.Key.Key_MediaPrevious,
             Qt.Key.Key_Backspace}

# The Qibla compass. Off, because the mat has a mechanical compass set into its frame: a needle
# that needs no power, no calibration and no screen, and is easier to trust than a chip. The
# code stays because it works and costs nothing switched off -- turn this back on and the
# compass returns to the 7" screen, to start-up and to Settings exactly as it was.
QIBLA = False

# Two clicks closer together than this leave the prayer.
DOUBLE_CLICK = 0.55

# After the salam of a fardh prayer, before the beads: astaghfirullah (X3), then Ayat al-Kursi.
ISTIGHFAR = "istighfar"
#: (space between the lines, share of the box they may fill) for the Arabic, set across the whole screen (3.55). The two
#: pages named need more room than the rest: marks under the last line of A'udhu and Bismillah ran off the screen, and
#: on Ayat al-Kursi the lines met. Their letters come out a little smaller for it.
ARABIC_ROOM = (0.18, 0.98)
ROOMIER = {"taawwudh_basmala": (0.18, 0.88), "ayat_kursi": (0.36, 0.93)}
AFTER_FARDH = (ISTIGHFAR, "ayat_kursi")


def sip_deleted(widget) -> bool:
    """Whether the C++ object behind a Python widget has already been destroyed.

    ASKED BY TOUCHING IT, not by importing sip or shiboken. This app runs on PyQt6 and
    PySide6 through salaah/qt.py, and the two spell this differently -- sip.isdeleted against
    shiboken6.isValid, with the sense reversed. Reading a property that every QObject has and
    catching the RuntimeError the dead one raises works the same on both, costs nothing on
    the live ones, and keeps the shim from growing a binding-specific import.

    Needed because this app keeps lists of widgets that outlive the widgets: every banner
    ever built stays in self.banners, including those whose page has been deleteLater'd.
    """
    try:
        widget.objectName()
    except RuntimeError:
        return True
    return False


def no_focus(w: QtWidgets.QWidget) -> QtWidgets.QWidget:
    """Buttons must not steal Space/Enter from the prayer button."""
    w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return w



class Bridge(QtCore.QObject):
    """Carries button events from the reader threads to the screen thread."""
    action = Signal(str)
    devices = Signal(list)
    power = Signal()
    hold = Signal()          # the same switch, held down: the shutdown question
    #: A ring's address, the first time one is seen, so the mat can write down which ring it
    #: answers to. Carried across the same way as everything else here, because the reader
    #: thread must not touch the settings.
    ring = Signal(str)


class ImageCache:
    """Keeps recently used slides scaled to the screen, so page turns are instant on a Pi."""

    def __init__(self, capacity: int = 14):
        self.capacity = capacity
        self._items: OrderedDict[tuple[str, int, int], QtGui.QPixmap] = OrderedDict()

    def get(self, path: Path, size: QtCore.QSize) -> QtGui.QPixmap:
        key = (str(path), size.width(), size.height())
        pix = self._items.get(key)
        if pix is None:
            src = QtGui.QPixmap(str(path))
            pix = src.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) \
                if not src.isNull() else src
            self._items[key] = pix
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)
        else:
            self._items.move_to_end(key)
        return pix


# Harry's map pin, traced off the drawing he sent rather than guessed at. Half the outline --
# the shape is symmetric, so only the right-hand side is kept -- as (how far down, how far out),
# both as fractions of the pin's own box. Thirty-seven samples, which is more than enough at the
# thirty pixels the banner draws it: the curve between two of them is under a third of a pixel.
#
# Kept as numbers rather than as the PNG for the reason the old drawn pin was drawn: it has to
# take the banner's colour, and it has to be sharp at whatever size the screen asks for. A
# picture would be one size, one colour, and another file in the release.
PIN_SIDE = (
    (0.0000, 0.0229), (0.0050, 0.0858), (0.0100, 0.1257), (0.0150, 0.1494),
    (0.0200, 0.1746), (0.0208, 0.1783), (0.0250, 0.1908), (0.0300, 0.2101),
    (0.0350, 0.2234), (0.0400, 0.2396), (0.0417, 0.2419), (0.0450, 0.2500),
    (0.0500, 0.2648), (0.0550, 0.2744), (0.0600, 0.2855), (0.0625, 0.2899),
    (0.0650, 0.2944), (0.0700, 0.3033), (0.0750, 0.3136), (0.0800, 0.3210),
    (0.0833, 0.3269), (0.0850, 0.3306), (0.0900, 0.3373), (0.0950, 0.3462),
    (0.1000, 0.3521), (0.1042, 0.3595), (0.1250, 0.3854), (0.1458, 0.4068),
    (0.1667, 0.4260), (0.1875, 0.4423), (0.2083, 0.4564), (0.2292, 0.4675),
    (0.2500, 0.4778), (0.2708, 0.4852), (0.2917, 0.4911), (0.3125, 0.4956),
    (0.3333, 0.4985), (0.3542, 0.5000), (0.3750, 0.5000), (0.3958, 0.4985),
    (0.4167, 0.4956), (0.4375, 0.4911), (0.4583, 0.4845), (0.4792, 0.4778),
    (0.5000, 0.4689), (0.5208, 0.4593), (0.5417, 0.4490), (0.5625, 0.4364),
    (0.5833, 0.4246), (0.6042, 0.4098), (0.6250, 0.3942), (0.6458, 0.3787),
    (0.6667, 0.3617), (0.6875, 0.3447), (0.7083, 0.3254), (0.7292, 0.3062),
    (0.7500, 0.2855), (0.7708, 0.2648), (0.7917, 0.2433), (0.8125, 0.2204),
    (0.8333, 0.1982), (0.8542, 0.1738), (0.8750, 0.1509), (0.8958, 0.1257),
    (0.9167, 0.1006), (0.9375, 0.0754), (0.9583, 0.0503), (0.9792, 0.0251),
    (1.0000, 0.0000),
)
PIN_HOLE = (0.3565, 0.1864)      # how far down its middle sits, and its radius
PIN_WIDE = 676 / 892             # the drawing is taller than it is wide


def trim_sides(pix: QtGui.QPixmap) -> QtGui.QPixmap:
    """The same picture with its fully transparent left and right columns cut off.

    Only the sides: the height is what sets a pin's size beside lettering, and trimming the
    top and bottom as well would make it grow and shrink as the shape changed.
    """
    image = pix.toImage().convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    ink = [x for x in range(image.width())
           if any(image.pixelColor(x, y).alpha() > 8 for y in range(image.height()))]
    if not ink or (ink[0] == 0 and ink[-1] == image.width() - 1):
        return pix
    return QtGui.QPixmap.fromImage(
        image.copy(ink[0], 0, ink[-1] - ink[0] + 1, image.height()))


def map_pin(size: int, colour: str) -> QtGui.QPixmap:
    """Harry's map pin, drawn to fit a [size] by [size] box and filled with [colour].

    Drawn rather than loaded, as the one before it was: it takes whatever colour the words
    beside it are in, it is sharp at any size, and it keeps a stock-library picture -- watermark
    and licence and all -- out of the mat. What changed in 1.64 is the shape, which is now his
    rather than four curves of mine that happened to look like a pin.

    The outline is walked down the right-hand side and back up the left, because the pin is
    symmetric and storing half of it is the half that can be wrong.
    """
    pin = QtGui.QPixmap(size, size)
    pin.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pin)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

    # As tall as the box, as wide as that makes it, and centred in what is left.
    tall = float(size)
    wide = tall * PIN_WIDE
    left = (size - wide) / 2
    middle = left + wide / 2

    body = QtGui.QPainterPath()
    body.moveTo(middle + PIN_SIDE[0][1] * wide, PIN_SIDE[0][0] * tall)
    for down, out in PIN_SIDE[1:]:
        body.lineTo(middle + out * wide, down * tall)
    for down, out in reversed(PIN_SIDE[:-1]):
        body.lineTo(middle - out * wide, down * tall)
    body.closeSubpath()

    hole = QtGui.QPainterPath()
    hole.addEllipse(QtCore.QPointF(middle, PIN_HOLE[0] * tall), PIN_HOLE[1] * wide,
                    PIN_HOLE[1] * wide)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(colour))
    p.drawPath(body.subtracted(hole))
    p.end()
    return pin


#: The sun beside the brightness bar: a ring and eight rays, as fractions of the box.
SUN_RING = 0.19        # the ring's radius
SUN_RAY_IN = 0.30      # where a ray starts, measured from the middle
SUN_RAY_OUT = 0.46     # and where it ends
SUN_STROKE = 0.075     # how thick ring and rays are drawn


def sun_face(size: int, colour: str) -> QtGui.QPixmap:
    """The brightness sun, drawn to fit a [size] box in [colour].

    Harry, 26 November 2026, sending a picture of the slider he wants: "i also want to
    replace the current screen brightness slider with the new one, i have enclosed 2
    different theme versions."

    DRAWN AND NOT LOADED, for the reasons map_pin above already gives and that this release
    had to make again out loud: his switch picture arrived with a stock library's watermark
    tiled across it. Drawn, there is no watermark, no licence to keep track of, one file
    instead of two, and the thing takes the colour of whatever page it lands on -- which is
    the whole of the difference between his light version and his dark one.

    Eight rays rather than twelve, and a ring rather than a disc, because that is what he
    drew and because at the size this sits on a settings row a filled disc with fine rays
    turns into a blob.
    """
    face = QtGui.QPixmap(size, size)
    face.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(face)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    pen = QtGui.QPen(QtGui.QColor(colour))
    pen.setWidthF(max(1.0, SUN_STROKE * size))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    middle = size / 2.0
    p.drawEllipse(QtCore.QPointF(middle, middle), SUN_RING * size, SUN_RING * size)
    for step in range(8):
        angle = math.radians(step * 45)
        across, down = math.cos(angle), math.sin(angle)
        p.drawLine(QtCore.QPointF(middle + across * SUN_RAY_IN * size,
                                  middle + down * SUN_RAY_IN * size),
                   QtCore.QPointF(middle + across * SUN_RAY_OUT * size,
                                  middle + down * SUN_RAY_OUT * size))
    p.end()
    return face


def play_icon(size: int, colour: str, stop: bool = False, pause: bool = False) -> QtGui.QPixmap:
    """A ring with a play triangle inside it, drawn rather than loaded.

    The same mark is wanted beside every du'a and on the Qur'an's recite button, at sizes from a
    row's height to a bar's. Drawn, it is sharp at all of them and takes the colour of whatever
    it sits on, so one icon serves the light screen and the dark one. A picture would need two
    copies and would go soft on the big screen.

    With `stop` it becomes a square in the same ring, so the button does not change shape when
    the recitation starts. With `pause` it is two bars in the same ring instead (2.84: Harry,
    12 December 2026, "use a pause icon instead of the stop icon" on the Qur'an and kalima pages).
    """
    icon = QtGui.QPixmap(size, size)
    icon.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(icon)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    ink = QtGui.QColor(colour)
    line = max(2.0, size * 0.075)
    middle = QtCore.QPointF(size / 2, size / 2)
    ring = size / 2 - line / 2 - size * 0.04
    pen = QtGui.QPen(ink, line)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(middle, ring, ring)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)
    if pause:
        bar, gap, tall = size * 0.09, size * 0.09, size * 0.34
        for x in (middle.x() - gap / 2 - bar, middle.x() + gap / 2):
            p.drawRect(QtCore.QRectF(x, middle.y() - tall / 2, bar, tall))
    elif stop:
        side = size * 0.30
        p.drawRect(QtCore.QRectF(middle.x() - side / 2, middle.y() - side / 2, side, side))
    else:
        # Set a little right of centre: a triangle centred on its bounding box looks left-heavy
        # inside a ring, which is why every play button in the world is nudged across.
        reach = size * 0.21
        mark = QtGui.QPainterPath()
        mark.moveTo(middle.x() - reach * 0.82 + size * 0.03, middle.y() - reach)
        mark.lineTo(middle.x() + reach * 1.02 + size * 0.03, middle.y())
        mark.lineTo(middle.x() - reach * 0.82 + size * 0.03, middle.y() + reach)
        mark.closeSubpath()
        p.drawPath(mark)
    p.end()
    return icon


class Dot(QtWidgets.QWidget):
    """Green when a button is connected, red when not. No words: it is read at a glance."""

    def __init__(self, size: int, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.color = QtGui.QColor(BRICK)
        self.setFixedSize(size, size)

    def set_color(self, c: str) -> None:
        self.color = QtGui.QColor(c)
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(self.rect())


class ProgressLine(QtWidgets.QWidget):
    def __init__(self, height: int):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(height)

    def set_value(self, v: float) -> None:
        self.value = v
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        colours = theme.palette()
        p.fillRect(self.rect(), QtGui.QColor(colours.progress_track))
        w = int(self.width() * self.value)
        p.fillRect(0, 0, w, self.height(), QtGui.QColor(colours.progress_fill))


def notice_colours() -> tuple[str, str, str, str]:
    """The pop-up's ground, its lettering, its quieter lettering and its pressed-button fill, in
    the theme the mat is on.

    Until 3.11 every pop-up was black with white lettering in all three themes, on purpose.
    Harry, 19 December 2026: "every pop up that appears has a background of black, I want it to be
    the colour of its theme, the text colour can be changed to stand out." So the ground is the
    theme's paper and the words its ink. The dark theme comes out as it always did.
    """
    c = theme.palette()
    return (c.paper, c.ink, c.soft, "#333333" if c.dark else c.pressed)


class TapAway(QtWidgets.QWidget):
    """An unseen sheet over a whole screen while a question is up: a press on it means no.

    It closes on the LIFT of the finger, so the whole press is spent here and none of it
    reaches what is underneath.
    """

    def __init__(self, over, box):
        super().__init__(over)
        self.box = box
        self.setObjectName("tapAway")
        self.setGeometry(over.rect())
        self.show()
        self.raise_()

    def mousePressEvent(self, event) -> None:
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()
        self.box.reject()


class Notice(QtWidgets.QDialog):
    """A message in the middle of the screen that cannot be missed or mistaken for decoration.

    Deliberately not a QMessageBox. Those are drawn by the desktop rather than by us, they
    ignore half of what a stylesheet tells them, and the two Qt kits disagree about the rest --
    so the one thing they will not reliably do is look like part of this app. This is a plain
    dialog we draw ourselves: black, white text, big enough to read across a room, and framed
    so it reads as a thing on top of the screen rather than part of it.

    Black in every theme until 3.11; now it wears the theme's own paper and ink (see
    notice_colours), and the frame and the brick buttons still mark it as on top of the screen.
    """

    def __init__(self, parent, px, title: str):
        super().__init__(parent)
        self.setObjectName("notice")
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        # BLACK IN BOTH THEMES, AND ONE SHAPE FOR ALL THREE BOXES. 2.13 gave the Well Done
        # box a themed, centred variant of its own on the grounds that a reward is part of
        # the game rather than a message about the app. Harry looked at it and asked for the
        # opposite: "the 'well done' & 'update' pop-up boxes should be the same as the
        # 'shutdown' box". So the variant is gone rather than left behind a default nobody
        # passes -- three boxes that look alike are easier to recognise across a room than
        # three that each argue their own case, and he is the one looking at the mat.
        ground, ink, soft, pressed = notice_colours()
        self.setStyleSheet(f"""
            QDialog#notice {{ background:{ground}; border:{px(3)}px solid {ink};
                              border-radius:{px(20)}px; }}
            QDialog#notice QLabel {{ color:{ink}; background:transparent; }}
            QLabel#noticeTitle {{ font-size:{px(44)}px; font-weight:bold; }}
            QLabel#noticeText {{ font-size:{px(32)}px; }}
            QLabel#noticeNotes {{ font-size:{px(24)}px; color:{soft}; }}
            QDialog#notice QPushButton {{ background:{BRICK}; color:#FFFFFF; border:none;
                                          border-radius:0px; font-size:{px(28)}px;
                                          font-weight:bold;
                                          padding:{px(14)}px {px(34)}px; }}
            QDialog#notice QPushButton:pressed {{ background:#8E342C; }}
            QDialog#notice QPushButton#quiet {{ background:transparent; color:{ink};
                                                border:{px(2)}px solid {ink}; }}
            QDialog#notice QPushButton#quiet:pressed {{ background:{pressed}; }}
            QDialog#notice QPushButton[picked="true"] {{ border:{px(6)}px solid {PICKED};
                                                        padding:{px(8)}px {px(28)}px; }}
            /* THE QUIET ANSWERS TOO, since 2.77. Harry, 10 December 2026: "as I cycle through the
               options only YES has a yellow border around it ... give yellow borders to the
               other 2." Restart app and Sleep are #quiet, and an id selector outranks the
               attribute one above, so their own white two-pixel border won and the yellow was
               never drawn -- the property was set (the test saw it) and the pixels were not.
               The padding is smaller by the border's extra four pixels, so a button does not
               change size when it is picked. */
            QDialog#notice QPushButton#quiet[picked="true"] {{ border:{px(6)}px solid {PICKED};
                                                        padding:{px(10)}px {px(30)}px; }}
        """)
        self.least = px(620)          # never narrower than this, however short the message

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(px(44), px(40), px(44), px(36))
        lay.setSpacing(px(20))

        # THE TITLE AND, AT THE FAR END OF IT, AN HOURGLASS. Harry, 28 November 2026: "when
        # applying update & the pop up box appears when downloading update, could i have a
        # spinning hourglass in the top right of the pop up box, this will give a visual
        # indication that it is being downloaded and be patient."
        #
        # It is hidden until something asks for it, so every other notice in the app looks
        # exactly as it did.
        crown = QtWidgets.QHBoxLayout()
        crown.setContentsMargins(0, 0, 0, 0)
        head = QtWidgets.QLabel(title)
        head.setObjectName("noticeTitle")
        self.head = head
        crown.addWidget(head)
        crown.addStretch(1)
        # HALF AS BIG AGAIN AS IT FIRST SHIPPED. Harry, 28 November 2026: "can you make the
        # hourglass a little bigger by 50%." It went in at 46 and this is 46 * 1.5, written
        # as the sum so that the next person can see it is a deliberate enlargement of the
        # original rather than a number somebody liked.
        self.countdown = Countdown(px(COUNTDOWN_SIZE))
        self.countdown.hide()
        crown.addWidget(self.countdown, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(crown)

        self.text = QtWidgets.QLabel("")
        self.text.setObjectName("noticeText")
        self.text.setWordWrap(True)
        lay.addWidget(self.text)

        self.notes = QtWidgets.QLabel("")
        self.notes.setObjectName("noticeNotes")
        self.notes.setWordWrap(True)
        self.notes.hide()
        lay.addWidget(self.notes)

        lay.addSpacing(px(8))
        self.buttons = QtWidgets.QHBoxLayout()
        self.buttons.addStretch(1)
        lay.addLayout(self.buttons)

    def say(self, message: str) -> None:
        """Show a message with nothing to press: the app is busy and about to say more."""
        self.text.setText(message)
        self.notes.hide()
        self.clear_buttons()
        self.settle()

    def finish(self, message: str, close_label: str) -> None:
        """The last word. One button, which closes."""
        self.text.setText(message)
        self.notes.hide()
        self.clear_buttons()
        self.add_button(close_label, self.accept, quiet=True)
        self.settle()

    def ask(self, message: str, yes_label: str, no_label: str, notes: str = "") -> None:
        self.text.setText(message)
        self.notes.setText(notes)
        self.notes.setVisible(bool(notes))
        self.clear_buttons()
        self.add_button(no_label, self.reject, quiet=True)
        self.add_button(yes_label, self.accept)
        self.settle()

    def choose(self, message: str, options) -> None:
        """Several answers rather than two, in the order given, the last one loudest.

        [options] is (label, what it does, quiet) per button. ask() cannot do this: it is built
        around a dialog's own accept and reject, and the shutdown question has a third answer --
        sleep -- which is neither. An empty message leaves the box as a heading and its buttons,
        which is what Harry asked for: nothing to read, three things to press.
        """
        self.text.setText(message)
        self.text.setVisible(bool(message))
        self.notes.hide()
        self.clear_buttons()
        made = [self.add_button(label, does, quiet=quiet) for label, does, quiet in options]
        self.choices = made
        self.picked = None
        # ONE HEIGHT ACROSS THE ROW. A quiet button carries a border and a loud one does not,
        # which leaves them a few pixels apart -- unnoticeable on an ordinary notice and plainly
        # ragged on this one, which is drawn at twice the size.
        if made:
            tallest = max(b.sizeHint().height() for b in made)
            for b in made:
                b.setFixedHeight(tallest)
        self.settle()

    #: The buttons choose() made, in order, and which of them the ring has moved to (None until
    #: it moves). 2.74: Harry, 9 December 2026: "pressing the volume button up and down could
    #: cycle through the 3 options and pressing the middle button commits that selection."
    choices: list = []
    picked: int | None = None

    def pick(self, step: int) -> None:
        """Move the ring's choice one along (+1) or back (-1), round the end.

        NOTHING IS CHOSEN TO BEGIN WITH, and the first press of either button lands on the
        FIRST answer, never the last. On the shutdown box the last is Yes, and one volume
        press from a child should not put the mat one press from halting."""
        if not self.choices:
            return
        if self.picked is None:
            self.picked = 0
        else:
            self.picked = (self.picked + step) % len(self.choices)
        for n, button in enumerate(self.choices):
            button.setProperty("picked", n == self.picked)
            button.style().unpolish(button)
            button.style().polish(button)

    def commit(self) -> bool:
        """Press the answer the ring has moved to, exactly as a finger would. With none
        chosen yet, nothing -- a middle press on a box nobody has looked at answers nothing."""
        if self.picked is None or not (0 <= self.picked < len(self.choices)):
            return False
        self.choices[self.picked].click()
        return True

    def add_button(self, label: str, does, quiet: bool = False) -> QtWidgets.QPushButton:
        b = no_focus(QtWidgets.QPushButton(label))
        if quiet:
            b.setObjectName("quiet")
        b.clicked.connect(does)
        self.buttons.addWidget(b)
        return b

    def clear_buttons(self) -> None:
        self.choices, self.picked = [], None
        while self.buttons.count() > 1:                  # the stretch at the front stays
            item = self.buttons.takeAt(1)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def settle(self) -> None:
        """Size to the words, sit in the middle of the parent, and paint before anything slow
        happens next -- the check runs on this thread, so nothing repaints while it waits.

        The width is fixed first and the heights worked out from it, in that order. A wrapped
        label has no height until it knows its width: asking a layout to size itself around one
        in a single pass gives a box that is too short, and the last line is cut in half.
        """
        parent = self.parentWidget()
        wide = self.least if parent is None else max(self.least, int(parent.width() * 0.55))
        # AND WIDE ENOUGH FOR ITS BUTTONS, which do not wrap their text.
        #
        # The width used to be 55% of the window and nothing else, fixed before adjustSize()
        # ran -- so a box whose buttons needed more simply squeezed them, and a label longer
        # than its button was clipped. On the shutdown box, which is drawn at twice the size and
        # gained REBOOT APP in 2.09, that clipped five of the ten languages: Portuguese wanted
        # 1533px and got 1240. Portuguese cannot be fixed by breaking the label over two lines
        # either, because SUSPENDER is one word.
        #
        # So the 55% is a FLOOR and not a ceiling now, and the box takes what its buttons need
        # up to 92% of the window -- still a box on a screen rather than the whole screen. An
        # ordinary notice is unaffected: its buttons are a word each and fit inside the 55% it
        # already had, which is why nothing else moves.
        # NOT GATED ON HAVING A PARENT, which is how the first attempt at this did nothing at
        # all. This dialog is created without a parent widget, so it takes the `least` branch
        # above -- 620px, which at the shutdown box's double size is exactly the 1240 that was
        # being measured -- and a clause that only ran when there was a parent never ran. The
        # ceiling falls back to the screen when there is no parent to measure against.
        # SUMMED FROM THE BUTTONS, NOT ASKED OF THE ROW. self.buttons.sizeHint().width() is 0
        # here: the layout has just had widgets added and has not been activated, so its hint is
        # not yet computed -- measured by printing it, after two silent attempts at this that
        # changed nothing. The buttons' own hints are good at this point, which is how choose()
        # already equalises their heights a line earlier.
        wants = [self.buttons.itemAt(i).widget().sizeHint().width()
                 for i in range(self.buttons.count())
                 if self.buttons.itemAt(i).widget() is not None]
        room = sum(wants) + self.buttons.spacing() * max(0, len(wants) - 1)
        edge = self.layout().contentsMargins()
        # AND WIDE ENOUGH FOR ITS TITLE, which does not wrap. "MySalaah ring not connected" is
        # longer than the 55% a one-line box gets, and was drawn with its last letters cut off
        # (seen in the 2.75 screenshot, not by a test: nothing asked whether a title fitted).
        # The title is the only thing in the box that cannot be broken over two lines.
        if self.head.isVisible() or self.head.text():
            room = max(room, self.head.sizeHint().width())
        if room:
            if parent is not None:
                ceiling = int(parent.width() * 0.92)
            else:
                screen = self.screen() or QtWidgets.QApplication.primaryScreen()
                ceiling = int(screen.availableGeometry().width() * 0.92) if screen else wide
            wide = min(max(wide, room + edge.left() + edge.right()), max(wide, ceiling))
        self.setFixedWidth(wide)
        edges = self.layout().contentsMargins()
        inner = wide - edges.left() - edges.right()
        for label in (self.text, self.notes):
            if not label.isVisible():
                label.setMinimumHeight(0)
                continue
            # heightForWidth is the exact minimum, which leaves the last line's descenders
            # sitting on the boundary. A few pixels of air costs nothing and reads far better.
            label.setMinimumHeight(label.heightForWidth(inner)
                                   + max(2, label.fontMetrics().descent()))
        self.adjustSize()

        if parent is not None:
            here = parent.geometry()
            self.move(here.center().x() - self.width() // 2,
                      here.center().y() - self.height() // 2)
        if not self.isVisible():
            self.show()
        self.raise_()
        QtWidgets.QApplication.processEvents()


class BigButton(QtWidgets.QPushButton):
    """A large touch target with a main line and an optional smaller second line."""

    def __init__(self, title: str, detail: str = "", title_px: int = 40, detail_px: int = 20):
        super().__init__()
        no_focus(self)
        self.setObjectName("big")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addStretch(1)
        for text, px, name in ((title, title_px, "bigTitle"), (detail, detail_px, "bigDetail")):
            if not text:
                continue
            lab = QtWidgets.QLabel(text)
            lab.setObjectName(name)      # its colour comes from the stylesheet, with the theme
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setWordWrap(True)
            lab.setStyleSheet(f"font-size:{px}px; background:transparent;")
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(lab)
        lay.addStretch(1)


#: Not one of the five: it has no arch and no call, and is offered on the home page in Ramadan (3.47).
TARAWEEH = "taraweeh"


class FrontDoor(QtWidgets.QWidget):
    """The screen the mat opens on: one moving picture, and touching it goes in.

    It was a mosque with MySalaah across its front until 1.76 -- the same drawing machinery as
    the other two mosques, with the sky moving behind it, the clock on its dome and the black
    strip of prayer times above. Harry replaced the lot with his own mark, and asked for
    nothing to be added to it: "dont add banner or anything, keep as is".

    WHAT IT DOES. The name turns over through the ten languages the mat speaks -- My, Ma, Mi,
    صلاتي, میری نماز, मेरी, 我的, আমার, Моя, Minha -- resting seven tenths of a second on each and
    crossing to the next over three frames, while the Kaaba stands still. Forty frames, ten
    seconds round. None of that is known here: it is a film, and this plays it.

    IT FOLLOWS THE THEME, like every other drawing on the mat, and from 2.46 in two different
    ways. Between light and dark there is one film: Harry sent it black on white, and the dark
    screen gets it turned over, which is one blit and no second file to keep in step. The
    colour theme has a film of its own -- the same Kaaba drawn again in colour on black, the
    same forty frames and the same ten languages -- and that one is never turned over, because
    turning a coloured drawing over is not a change of theme, it is a different picture. Which
    of the two is being shown decides both, and it is asked of the drawing rather than listed:
    see filmsheet.film_now and filmsheet.how_it_turns, and tools/make_front_film.py for how the
    black-and-white film is cut.

    Nothing is cached. The frame is scaled as it is drawn, which on a 1080p mat is ten scalings
    a second of a 1600x900 picture; the version that kept them cost a menu 135MB (see
    filmsheet.draw_themed) and this screen is up for longer than any menu.
    """

    chosen = Signal(str)
    pressed = Signal(str)     # a button on a special day's page: "dua", "taraweeh", "topic:eidfitr"

    THANKS_HEIGHT = 0.020     # of the screen's height. 21px on a 1080 screen, 24 on the mat's
                              # 1200: there to be read in a photograph and when somebody looks
                              # for it, not from standing at the mat.
    THANKS_FLOOR = 11         # never smaller than this, whatever the screen
    THANKS_MARGIN = 0.022     # clear of the bottom edge by about the same again

    def __init__(self, picture: Path, film: Path | None = None):
        super().__init__()
        # Who the words on the mat belong to, across the foot of the screen. Harry asked for
        # this screen to carry it: it is the one the mat shows most -- it is what is up while
        # the mat is idle and what it goes to sleep on -- so a publisher's name here is seen
        # more than anywhere else on the device, and a photograph of the mat carries it.
        #
        # Drawn by the app rather than baked into the artwork, which would be ten re-exports
        # now and ten more every time a source changed, with no way to tell that the picture
        # and the files had drifted apart.
        #
        # NO BUTTON, and that is deliberate. A press anywhere on this screen goes in -- see
        # mousePressEvent -- so a control here would be a small rectangle that does something
        # else in the middle of a screen that means "go in", on the screen that gets touched
        # without being looked at to wake the mat. The full list is a tap away in Settings.
        self.thanks = ""
        #: The five prayers, left of the Kaaba (3.64): (name, time, whether it is that prayer's time).
        self.times_rows: list = []
        #: Ramadan and the Eids (3.47), when they have a page; and the date and time, every day (3.49).
        self.day = None
        #: The family's pictures, over it on the right: family_ui.Faces.
        self.family = None
        self.date_said = ""
        #: What moves in a special day's picture (3.49): a clock of its own, only while there is such a picture to be seen.
        self.living = QtCore.QTimer(self)
        self.living.setInterval(EVERY)
        self.living.timeout.connect(self.live)
        self.lived = QtCore.QElapsedTimer()
        self.lived.start()
        self.resting, self.effort = False, 0.0
        #: The light behind the Kaaba (3.52), and the same at the size it was last drawn.
        self.halo, self.halo_ready = QtGui.QPixmap(), None
        self.sheet = QtGui.QPixmap(str(picture)) if picture.is_file() else QtGui.QPixmap()
        self.reel = film
        self.film: QtGui.QMovie | None = None
        #: What the dark screen does to this drawing -- see filmsheet.how_it_turns. Asked of
        #: the film rather than listed here, and asked again whenever the film changes, because
        #: the answer belongs to the drawing: the black-and-white mark is stamped, and Harry's
        #: coloured Kaaba is left exactly as he drew it.
        self.turns = STAMP
        self.playing_file: Path | None = None     # which drawing the film was opened from
        self.open_film()
        self.setObjectName("frontDoor")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoFillBackground(not theme.palette().colour)

    def wear(self, strip: QtWidgets.QWidget) -> None:
        """Put the mat's banner across the top, as on every other screen (3.15).

        Harry left it off the front door on purpose, then asked for it back: the prayer times
        are what you want at a glance when you wake the mat, and it is the same banner all
        through. It is a child laid over the top of the screen rather than a layout around it,
        so this widget is still the front door to everything that holds it, and the film is drawn
        in what is left below. A press on the banner is the banner's: the controls take it, and
        a press that falls through on the times goes nowhere. A press anywhere else goes in."""
        self.strip = strip
        strip.setParent(self)
        strip.installEventFilter(self)
        self.place_strip()
        strip.show()

    def place_strip(self) -> None:
        strip = getattr(self, "strip", None)
        if strip is not None:
            strip.setGeometry(0, 0, self.width(), strip.height())

    def strip_height(self) -> int:
        strip = getattr(self, "strip", None)
        return strip.height() if strip is not None else 0

    def field(self) -> QtCore.QRect:
        """The part of the screen below the banner: where the film is drawn."""
        top = self.strip_height()
        return QtCore.QRect(0, top, self.width(), max(0, self.height() - top))

    def resizeEvent(self, ev):
        self.place_strip()
        if self.family is not None:
            self.family.place()
        super().resizeEvent(ev)

    def eventFilter(self, obj, ev):
        # The banner's height is set by the window on every resize, after this widget has been
        # laid out: when it changes, the film has to be drawn again in the room that is left.
        if obj is getattr(self, "strip", None) and ev.type() == QtCore.QEvent.Type.Resize:
            self.update()
            if self.family is not None:
                self.family.place()
        return super().eventFilter(obj, ev)

    @property
    def ready(self) -> bool:
        """A film, or failing that a still. Either is a front door; neither is not."""
        return self.film is not None or not self.sheet.isNull()

    @property
    def moving(self) -> bool:
        return self.film is not None

    def open_film(self) -> None:
        """Open the front door's film for the screen as it is set now.

        The colour theme has its own: Harry drew the Kaaba again in colour on black, with the
        same forty frames and the same ten languages turning over inside it. Light and dark
        share the black-and-white one between them, as they always have.
        """
        if self.reel is None:
            return
        wanted = film_now(self.reel)
        if not wanted.is_file():
            return
        movie = QtGui.QMovie(str(wanted))
        if not movie.isValid() or movie.frameCount() < 2:
            return
        movie.setParent(self)
        # A bound method rather than a lambda, for the reason the call box and the turning
        # globe both learned it: a lambda holding this widget outlives it, and a frame arriving
        # after the widget has gone took one of the two Qt kits down.
        movie.frameChanged.connect(self.turned)
        was, self.film = self.film, movie
        if was is not None:
            was.stop()
            try:
                was.frameChanged.disconnect(self.turned)
            except (TypeError, RuntimeError):
                pass
            was.setParent(None)
            was.deleteLater()
        movie.jumpToFrame(0)
        self.turns = how_it_turns(movie.currentPixmap())
        self.playing_file = wanted
        # Its light goes by the film's own name: front-parchment has glow-parchment. A film without one has no light.
        self.halo = QtGui.QPixmap(str(wanted.with_name(wanted.stem.replace("front", "glow", 1) + ".webp")))
        self.halo_ready = None
        if self.isVisible():
            self.start()

    def follow_theme(self) -> None:
        """Colour and night each have a film of their own, and both count as colour to the palette, so it is the
        file that is compared: until 3.49 a change between the two kept the old one on the home page."""
        if self.reel is not None and film_now(self.reel) != self.playing_file:
            self.open_film()
        # The parchment is the window's, so the colour theme must not fill over it.
        self.setAutoFillBackground(not theme.palette().colour)
        self.update()

    def turned(self, _frame: int) -> None:
        if self.special:                     # only the mark moves: the page behind it does not
            field, card = self.field(), self.day.card.toAlignedRect()
            self.update(card.translated(field.topLeft()).adjusted(-2, -2, 2, 2))
            return
        self.update()

    @property
    def special(self) -> bool:
        """Whether today's page is up in place of the mark. Only with the coloured artwork."""
        return self.day is not None and theme.palette().colour and self.day.on

    def see_to_the_living(self) -> None:
        """Run the picture's own clock while there is something in it that moves and somebody to see it."""
        moves = bool(self.day.life.things) if self.special else self.glowing
        wanted = self.isVisible() and not self.resting and moves and not saver.still
        if wanted != self.living.isActive():
            self.living.start() if wanted else self.living.stop()

    def not_too_much(self, took: int) -> None:
        """[took]: nanoseconds. A machine that finds this hard is asked for it half as often: everything here goes by the
        clock, so it moves at the same speed either way."""
        self.effort = .85 * self.effort + .15 * took / 1e6
        wanted = EVERY * 2 if self.effort > EVERY * .4 else EVERY if self.effort < EVERY * .2 else self.living.interval()
        if wanted != self.living.interval():
            self.living.setInterval(wanted)

    def live(self) -> None:
        self.see_to_the_living()
        if self.living.isActive():
            self.update(self.day.moving(self.field(), self.lived.elapsed() / 1000) if self.special
                        else self.halo_box())

    #: The light behind the Kaaba (3.52) comes and goes once in this many seconds, never less than HALO_LEAST of itself.
    #: Slow on purpose: a lamp in a quiet room, not a heartbeat. The Kaaba does not change, and the light is only round it.
    HALO, HALO_LEAST = 8.0, .30

    @property
    def glowing(self) -> bool:
        return not self.special and theme.palette().colour and not self.halo.isNull()

    def breath(self) -> float:
        if saver.still:
            return 1.0
        turn = self.lived.elapsed() / 1000 / self.HALO
        return self.HALO_LEAST + (1 - self.HALO_LEAST) * (.5 - .5 * math.cos(2 * math.pi * turn))

    def film_box(self) -> QtCore.QRect:
        """Where the film is: whole, in the middle of the room there is."""
        field = self.field()
        size = QtCore.QSize(1920, 1080).scaled(field.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QtCore.QRect(field.left() + (field.width() - size.width()) // 2,
                            field.top() + (field.height() - size.height()) // 2, size.width(), size.height())

    def halo_box(self) -> QtCore.QRect:
        """The part of it the light reaches, which is all that is drawn again while only the light moves."""
        film = self.film_box()
        k = film.width() / 1920
        return QtCore.QRect(film.left() + int(460 * k), film.top() + int(100 * k), int(1000 * k), int(722 * k))

    def paint_the_halo(self, p: QtGui.QPainter) -> None:
        """Over the film, for the Kaaba itself is cut out of it. Made ready once at the size it is shown."""
        box, film, r = self.halo_box(), self.film_box(), self.devicePixelRatioF()
        if self.halo_ready is None or self.halo_ready[0] != (box, r):
            whole = QtGui.QPixmap(round(box.width() * r), round(box.height() * r))
            whole.fill(Qt.GlobalColor.transparent)
            q = QtGui.QPainter(whole)
            q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            q.scale(r, r)
            q.drawPixmap(film.translated(-box.topLeft()), self.halo)
            q.end()
            whole.setDevicePixelRatio(r)
            self.halo_ready = ((box, r), whole)
        p.setOpacity(self.breath())
        p.drawPixmap(box.topLeft(), self.halo_ready[1])
        p.setOpacity(1.0)

    def rest(self, resting: bool) -> None:
        """The mat has gone to sleep, or woken: nothing moves on a dark screen."""
        self.resting = resting
        self.see_to_the_living()
        self.update()

    def tell(self, date_said: str) -> None:
        """The Islamic date, the time and the western date, under the banner. The day's own page has them already."""
        self.date_said = date_said
        self.update()

    def now(self) -> QtGui.QPixmap:
        """The frame to draw: the film's, or the still it falls back to."""
        if self.film is not None:
            frame = self.film.currentPixmap()
            if not frame.isNull():
                return frame
        return self.sheet

    def paintEvent(self, _):
        shown = self.now()
        if shown.isNull():
            return
        p = QtGui.QPainter(self)
        if self.special:
            parchment.fill(p, self.rect(), theme.palette().paper)       # behind the banner
            self.day.thanks = self.thanks
            self.day.paint(p, self.field(), self.devicePixelRatioF())
            began = self.lived.nsecsElapsed()
            self.day.paint_life(p, self.field(), 0. if saver.still else self.lived.elapsed() / 1000)
            self.not_too_much(self.lived.nsecsElapsed() - began)
            self.day.paint_mark(p, self.field(), shown)
            self.draw_the_times(p)
            self.see_to_the_living()
            return
        # The field first, in the colour it was drawn on, so a screen that is not the film's
        # shape has no bar down the side of it -- and so the inversion below takes the whole
        # screen rather than leaving a white edge round a black picture.
        #
        # WHICH colour it was drawn on is the drawing's own business. The black-and-white mark
        # is on white and is turned over after dark; Harry's coloured Kaaba is already on black
        # and is never turned over, so filling white behind it would put a white border round a
        # black picture and then leave it there.
        keeps = self.turns == KEEP
        field = self.field()      # below the banner, if there is one
        if keeps:
            parchment.fill(p, self.rect(), theme.palette().paper)   # in colour: the parchment
        else:
            p.fillRect(self.rect(), QtGui.QColor("white"))
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        # Whole, not cropped: the mark keeps the proportions it was drawn in.
        shown = shown.scaled(field.size(), Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap(field.left() + (field.width() - shown.width()) // 2,
                     field.top() + (field.height() - shown.height()) // 2, shown)
        if self.glowing:
            began = self.lived.nsecsElapsed()
            self.paint_the_halo(p)
            self.not_too_much(self.lived.nsecsElapsed() - began)
        self.see_to_the_living()
        if theme.palette().dark and not keeps:
            turn_inside_out(p, self.rect())
        self.draw_thanks(p)
        self.draw_the_date(p)
        self.draw_the_times(p)

    def show_times(self, rows: list) -> None:
        if rows != self.times_rows:
            self.times_rows = rows
            self.update()

    def times_box(self) -> QtCore.QRectF:
        """Where the five stand: far left, level with the middle of the picture. A special day's page has its big
        words across the top and its painting below, so there they are one row between the two."""
        field = self.field()
        if self.special:
            wide, tall = self.width() * .70, self.height() * .088
            return QtCore.QRectF((self.width() - wide) / 2, field.top() + field.height() * .305, wide, tall)
        wide, row = self.width() * .25, self.height() * .072
        rows = max(len(self.times_rows), 1)
        # The last of them, Isha, sits on the line of the Kaaba's foot (3.65): its figures' baseline is there.
        film = self.film_box()
        figures = QtGui.QFont(Fonts.for_panel("00:00"))
        figures.setBold(True)
        figures.setPixelSize(max(13, int(row * .48)))
        metrics = QtGui.QFontMetricsF(figures)
        last = film.top() + film.height() * KAABA_FOOT - (metrics.ascent() - metrics.descent()) / 2
        return QtCore.QRectF(self.width() * .045, last - (rows - .5) * row, wide, row * rows)

    def draw_the_times_across(self, p: QtGui.QPainter) -> None:
        """The special day's row: each name over its time, on a card of the mat's own paper."""
        paper = theme.palette()
        box = self.times_box()
        cell = box.width() / len(self.times_rows)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        green = QtGui.QColor(paper.green)
        p.save()
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        card = QtGui.QColor(paper.paper)
        card.setAlphaF(.86)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(card)
        p.drawRoundedRect(box, box.height() * .22, box.height() * .22)
        for n, (name, at, now) in enumerate(self.times_rows):
            where = len(self.times_rows) - 1 - n if rtl else n
            one = QtCore.QRectF(box.x() + where * cell, box.y(), cell, box.height())
            if now:
                p.setPen(QtGui.QPen(green, max(2.0, self.height() * .003)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(one.adjusted(cell * .06, box.height() * .07, -cell * .06, -box.height() * .07),
                                  box.height() * .18, box.height() * .18)
            p.setPen(green if now else QtGui.QColor(paper.ink))
            for said, top, size in ((name, .06, .30), (at, .49, .36)):
                font = QtGui.QFont(Fonts.for_panel(said))
                font.setBold(True)
                font.setPixelSize(max(12, int(box.height() * size)))
                p.setFont(font)
                p.drawText(QtCore.QRectF(one.x(), one.y() + box.height() * top, cell, box.height() * .45),
                           int(Qt.AlignmentFlag.AlignCenter), said)
        p.restore()

    def draw_the_times(self, p: QtGui.QPainter) -> None:
        """Two columns, names and times, the prayer whose time it is in a green box. After the inversion,
        for the reason draw_thanks gives. In Arabic and Urdu the names are on the right."""
        if not self.times_rows:
            return
        if self.special:
            return self.draw_the_times_across(p)
        paper = theme.palette()
        ink = QtGui.QColor(paper.ink if paper.colour else "white" if paper.dark else "black")
        box = self.times_box()
        row = box.height() / len(self.times_rows)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        left, right = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight
        p.save()
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for n, (name, at, now) in enumerate(self.times_rows):
            line = QtCore.QRectF(box.x(), box.y() + n * row, box.width(), row)
            inner = line.adjusted(box.width() * .06, 0, -box.width() * .06, 0)
            font = QtGui.QFont(Fonts.for_panel(name))
            font.setBold(True)
            font.setPixelSize(max(13, int(row * .48)))
            metrics = QtGui.QFontMetricsF(font)
            room = inner.width() * .66
            if metrics.horizontalAdvance(name) > room:
                font.setPixelSize(max(11, int(font.pixelSize() * room / metrics.horizontalAdvance(name))))
            p.setFont(font)
            green = QtGui.QColor(paper.green)
            if now:
                p.setPen(QtGui.QPen(green, max(2.0, self.height() * .003)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(line.adjusted(0, row * .08, 0, -row * .08), row * .14, row * .14)
            p.setPen(green if now else ink)
            p.drawText(inner, int((right if rtl else left) | Qt.AlignmentFlag.AlignVCenter
                                  | Qt.AlignmentFlag.AlignAbsolute), name)
            figures = QtGui.QFont(Fonts.for_panel(at))
            figures.setBold(True)
            figures.setPixelSize(max(13, int(row * .48)))
            p.setFont(figures)
            p.drawText(inner, int((left if rtl else right) | Qt.AlignmentFlag.AlignVCenter
                                  | Qt.AlignmentFlag.AlignAbsolute), at)
        p.restore()

    def draw_the_date(self, p: QtGui.QPainter) -> None:
        """After the inversion, for the reason draw_thanks gives."""
        if not self.date_said or not theme.palette().colour:      # the old line drawings are left as they were
            return
        field = self.field()
        font = QtGui.QFont(Fonts.for_panel(self.date_said))
        font.setBold(True)
        font.setPixelSize(max(14, int(self.height() * DATE_SIZE)))
        box = QtCore.QRectF(0, field.top() + int(field.height() * 0.025), self.width(), int(self.height() * 0.07))
        draw_day_line(p, box, self.date_said, font, theme.palette().ink, TIME_RED)

    def say_thanks(self, said: str) -> None:
        """The acknowledgement to carry. Empty for none, and then nothing is drawn."""
        if said != self.thanks:
            self.thanks = said
            self.update()

    def draw_thanks(self, p: QtGui.QPainter) -> None:
        """AFTER the inversion, not before it.

        Everything else on this screen is drawn and then turned inside out for a dark screen,
        because the artwork ships one way round and is inverted for the other. Text drawn
        before that would be inverted with it -- white would come out black on the dark screen
        and the line would vanish into the black ground it was meant to sit on. So it is drawn
        last, in the colour it is to be: white after dark, black by day.
        """
        if not self.thanks:
            return
        size = max(self.THANKS_FLOOR, int(self.height() * self.THANKS_HEIGHT))
        font = QtGui.QFont(self.font())
        font.setPixelSize(size)
        p.setFont(font)
        p.setPen(QtGui.QColor(theme.palette().ink) if theme.palette().colour
                 else QtGui.QColor("white") if theme.palette().dark else QtGui.QColor("black"))
        margin = int(self.height() * self.THANKS_MARGIN)
        where = QtCore.QRect(0, self.height() - margin - size * 2, self.width(), size * 2)
        p.drawText(where, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom),
                   self.thanks)

    def start(self) -> None:
        if self.film is not None:
            if saver.still:                 # the first frame, never one caught half way between two names
                self.film.stop()
                self.film.jumpToFrame(0)
            else:
                self.film.start()

    def stop(self) -> None:
        if self.film is not None:
            self.film.stop()

    def showEvent(self, ev):
        self.start()
        super().showEvent(ev)

    def hideEvent(self, ev):
        # Off screen means stopped, the same rule the turning globe follows: a film left
        # running is a timer waking the Pi ten times a second to repaint something nobody is
        # looking at -- and this screen is the one the mat goes to sleep on.
        self.stop()
        self.living.stop()
        super().hideEvent(ev)

    def mousePressEvent(self, ev):
        if ev.position().y() < self.strip_height():
            return      # the banner's, not the front door's
        if self.special:
            what = self.day.touched(ev.position() - QtCore.QPointF(self.field().topLeft()))
            if what:
                self.pressed.emit(what)
                return
        self.chosen.emit("enter")


class StripFitter(QtCore.QObject):
    """Writes a strip again when it changes size: the middle is placed by hand, and a long town is cut to fit."""

    def __init__(self, window, banner):
        super().__init__(banner)
        self.window_ = window

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show):
            self.window_.write_the_strip(obj)
        return False


class TopBar(QtWidgets.QWidget):
    """The row across the top of the prayer screen. Whatever sits at its ends, the prayer's
    name in Arabic stays in the middle of the screen: it is placed by hand, not by a layout,
    so a wide volume bar on one side cannot shift it."""

    def __init__(self):
        super().__init__()
        self.centre: QtWidgets.QWidget | None = None
        #: Placed by hand too, midway between `centre` and `before`. See place_between.
        self.between: QtWidgets.QWidget | None = None
        self.before: QtWidgets.QWidget | None = None

    def place_centre(self) -> None:
        if self.centre is None:
            return
        # NOT sizeHint() ALONE, for the reason place_between spells out below and which this
        # method only inherited at 2.72: the centre is now the ring, and Dot is a
        # setFixedSize widget with no sizeHint of its own, so it answers QSize(-1, -1).
        # Centring on minus one puts it half its own width off -- measured at 39 pixels on a
        # 1920 screen, which is exactly half the dot. The centre used to be a layout widget
        # with a real hint, so this line was right for as long as that was true.
        hint = self.centre.sizeHint().expandedTo(self.centre.minimumSize())
        width = min(hint.width(), self.width())
        self.centre.setGeometry((self.width() - width) // 2,
                                (self.height() - hint.height()) // 2, width, hint.height())
        self.centre.raise_()
        # ALWAYS, because where the ring goes is worked out FROM where the centre just went.
        # Leaving these as two calls cost the first attempt at this: dress_the_player calls
        # place_centre by hand when a prayer starts, since the Translation switch may have
        # hidden itself and changed the block's width -- and the ring kept the position it
        # had been given against the previous width, 399 pixels from the switch and 320 from
        # the house when the whole point of it is that those two are equal.
        self.place_between()

    def place_between(self) -> None:
        """Put `between` halfway between the centre block and `before`, by measurement.

        Harry, 21 November 2026: "the bluetooth circle can be moved to between translation
        button and home button. equal distance apart."

        BY HAND RATHER THAN BY STRETCH FACTORS, for the same reason the centre is. The grid's
        right-hand column begins at two thirds of the way across, and the centre block does
        not end where that column begins -- it ends wherever the word "Translation" happens to
        end, which is a different place in each of the ten languages the mat speaks. A pair of
        stretches inside the right column would centre the dot in the column, which is not
        what was asked for and would drift by a different amount per language.

        Both directions. In Arabic and Urdu the row is mirrored, so the house is to the LEFT
        of the centre and the gap to halve is on that side.
        """
        if self.between is None or self.centre is None or self.before is None:
            return
        # NOT sizeHint() ALONE. Dot is a setFixedSize widget with no sizeHint of its own, so
        # it answers QSize(-1, -1) -- and halving a gap after subtracting minus one puts the
        # thing half its own width too far along, which is precisely the 399-against-320 this
        # method exists to avoid. Expanded to the minimum, a fixed-size widget gives its real
        # size and anything else still gives its hint.
        hint = self.between.sizeHint().expandedTo(self.between.minimumSize())
        house = self.before.mapTo(self, QtCore.QPoint(0, 0)).x()
        middle = self.centre.geometry()
        # right() is the LAST pixel inside a QRect, not the first one outside it, so the gap
        # starts at right() + 1. Using right() itself put the ring a pixel late on the left
        # and a pixel early on the right -- 326 against 328, which is exactly the kind of
        # not-quite that this method exists to rule out.
        if house >= middle.right():
            low, high = middle.right() + 1, house
        else:
            low, high = house + self.before.width(), middle.left()
        if high - low < hint.width():
            return                       # no room; leave it where the layout had it
        self.between.setGeometry(low + (high - low - hint.width()) // 2,
                                 (self.height() - hint.height()) // 2,
                                 hint.width(), hint.height())
        self.between.raise_()

    def resizeEvent(self, _):
        self.place_centre()         # which places the ring too


class Cover(QtWidgets.QWidget):
    """A panel that lies over a page and must hide it. In colour the stylesheet's paper is
    transparent, so such a panel has to paint the parchment itself or the page shows through."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def paintEvent(self, ev):
        if theme.is_colour():
            p = QtGui.QPainter(self)
            parchment.paint(p, self.rect(), parchment.MAIN)
            p.end()
            return
        super().paintEvent(ev)


class PrayerPage(QtWidgets.QWidget):
    """The prayer screen: Arabic above English on the left, posture figure on the right.
    Tapping or clicking the start third goes back, the rest goes forward."""
    tapped = Signal(str)

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.win = window
        self.setAutoFillBackground(True)
        self.follow_theme()

        px = window.px
        # Even margins all round. The bottom used to be two and a half times the top, which read
        # as a band of nothing along the bottom of the screen; the words are fitted to whatever
        # box they are given, so that margin was costing letter size as well as looking odd.
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(px(36), px(22), px(36), px(22))
        lay.setSpacing(px(40))

        text_col = QtWidgets.QVBoxLayout()
        text_col.setSpacing(px(18))
        self.arabic = TextBox(Fonts.arabic(window.settings.arabic_font), MIN_ARABIC_PX, MAX_ARABIC_PX,
                              rtl=True, weight=700, slack=ARABIC_ROOM[1], by_word=True, gap=ARABIC_ROOM[0])
        self.arabic.scale = window.s
        # The word being said is bigger with the translation off as well (3.30); with it on,
        # ParallelText has always done that.
        self.arabic.grow = True
        # CENTRED, LINE BY LINE, since 2.74 -- the Arabic-only pages and the intention ("I
        # intend to perform...") alike. Harry, 9 December 2026: "in beginning of every prayer
        # and on the page I intend to perform...centre this text on screen", and of the steps,
        # "centered and equal distance".
        self.arabic.centred = True
        self.split = window.side is not None
        if self.split:
            # A second screen carries the picture and the X2 / X3 circle, so the words have the
            # whole width of this one. The volume lives in the top bar either way.
            self.posture = window.side.posture
            self.repeat_badge = self.posture.badge
        else:
            # Picture on the left in a frame of its own, words on the right. The circle saying
            # how many times to recite rides inside the picture frame, top right.
            self.posture = PostureView(window.images, Fonts.english_family)
            self.posture.scale = window.s
            self.posture.modes = window.posture_modes
            self.repeat_badge = self.posture.badge
            lay.addWidget(self.posture)

        # With a translation chosen: the Arabic on the right, its meaning on the left.
        self.parallel = ParallelText(Fonts.arabic(window.settings.arabic_font), Fonts.english_family)
        self.parallel.scale = window.s
        self.parallel.centred = True          # "like pages of a book on either side" -- 2.74
        self.parallel.hide()
        text_col.addWidget(self.arabic, 1)
        text_col.addWidget(self.parallel, 1)
        lay.addLayout(text_col, 1)

        # The notice that nobody qualified has read the transliteration. Bottom left, out of
        # the way of the words and never over them -- a child of the page rather than a row in
        # the column, so it cannot push the Arabic up or steal a line from it.
        self.draft_note = QtWidgets.QLabel(window.t("player.transliteration_draft"), self)
        self.draft_note.setObjectName("draftNote")
        self.draft_note.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.draft_note.hide()

        self.dim = QtWidgets.QWidget(self)
        self.dim.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.dim.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.dim.hide()
        self.done = Cover(self)
        self.done.setObjectName("done")
        self.done.hide()
        self.ask = Cover(self)
        self.ask.setObjectName("done")
        self.ask.hide()
        # A fardh prayer ends on the counted dhikr. Nothing else ends on anything.
        self.tasbih = TasbihScreen(Fonts.arabic(window.settings.arabic_font),
                                   Fonts.english_family, px)
        self.tasbih.setParent(self)
        self.tasbih.set_scale(window.s)
        self.tasbih.hide()

    def follow_theme(self) -> None:
        pal = self.palette()
        pal.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(theme.palette().paper))
        self.setPalette(pal)
        if hasattr(self, "tasbih"):
            self.tasbih.follow_theme()

    def set_dim(self, percent: int) -> None:
        if percent <= 0:
            self.dim.hide()
            return
        self.dim.setStyleSheet(f"background: rgba(0,0,0,{int(255 * percent / 100)});")
        self.dim.setGeometry(self.rect())
        self.dim.show()
        self.dim.raise_()

    def show_page(self, page: TextPage, assets: Path) -> None:
        # The intention is written in the pack's language, left to right; everything else is Arabic.
        arabic_face = Fonts.arabic(self.win.settings.arabic_font)
        chosen = self.win.translation
        meaning_rtl = bool(chosen is not None and chosen.rtl)
        # The intention is written in the language of the translation: Urdu takes the Arabic
        # face and runs right to left, English and French the plain face, left to right.
        # The face follows the letters that will be shown: Chinese and Devanagari get a bundled
        # face, because the Pi has neither and would draw empty boxes instead.
        shown = page.arabic if page.latin else page.english
        meaning_face = arabic_face if meaning_rtl else Fonts.for_text("".join(shown))
        self.arabic.set_family(meaning_face if page.latin else arabic_face)
        self.arabic.rtl = meaning_rtl if page.latin else True
        self.arabic.gap, self.arabic.SLACK = ROOMIER.get(page.recitation, ARABIC_ROOM)
        self.arabic.set_lines(page.arabic)
        # The switch in the bar decides whether the meaning is drawn; the pages are built with
        # it either way, which is why flipping it mid-prayer takes effect on the page in front
        # of you rather than at the next unit. It costs nothing to carry: a page is one screen
        # of Arabic whether or not the meaning goes beside it (build_pages is called with
        # one_page), so the English lines being there change neither the paging nor the size
        # the Arabic is set at.
        #
        # The intention is not touched by this. It has no Arabic to stand beside -- it is one
        # sentence saying which prayer you are about to perform -- so hiding "the meaning"
        # there would leave the first screen of every prayer blank.
        # THE SAME COLUMN, TWO POSSIBLE OCCUPANTS. The meaning says what the words mean; the
        # transliteration says how to SAY them. Harry, 4 December 2026: "salaah is prayed in
        # arabic this way the user can speak the words." Only one can have the column, which
        # the two switches enforce between them.
        #
        # AND THE RED WORD FOLLOWS A STORED MAP, NOT A PROPORTION. A transliteration written
        # the way the prayer is said splits "wa" off and runs words together, so its groups do
        # not line up one-for-one with the Arabic words -- see ParallelText.lit_meaning.
        said, lights = (self.win.transliteration_for(page) if self.win.settings.transliteration
                        else (None, None))
        side_by_side = not page.latin and any(page.english) and self.win.settings.meaning
        as_sounds = bool(not page.latin and said and any(said))
        if as_sounds:
            self.parallel.set_family(arabic_face)
            self.parallel.set_meaning_face(Fonts.for_text("".join(said)), False)
            self.parallel.set_lines(page.arabic, said, False, lights=lights)
        elif side_by_side:
            self.parallel.set_family(arabic_face)
            self.parallel.set_meaning_face(meaning_face, meaning_rtl)
            self.parallel.set_lines(page.arabic, page.english, meaning_rtl)
        self.parallel.setVisible(side_by_side or as_sounds)
        self.arabic.setVisible(not (side_by_side or as_sounds))
        # THE NOTICE, WHILE NOBODY HAS CHECKED THESE WORDS. Harry: "maybe have a small
        # disclaimer on the left side of the screen on the transliteration page at the bottom
        # permanently... i dont want to be held liable".
        #
        # DRIVEN BY `reviewedBy` RATHER THAN BY A FLAG SOMEBODY CLEARS. The day a qualified
        # reviewer signs the pack the notice goes by itself, and until that day nobody can
        # take it off by forgetting. A notice that can be switched off by hand is a notice
        # that will be, and this one is about words somebody says in prayer.
        self.draft_note.setVisible(as_sounds and self.win.transliteration_unchecked())
        self.repeat_badge.set_count(page.repeat)
        self.posture.set_image(self.win.picture(page.posture_image))

    def set_highlight(self, where: tuple[int, int] | None) -> None:
        """The word being recited, in whichever of the two ways the words are shown."""
        self.arabic.set_highlight(where)
        self.parallel.set_highlight(where)

    PICTURE_SHARE = 0.30   # the left third of the screen is always the picture frame

    @property
    def volume(self):
        """The volume bar, which lives in the top bar of this screen."""
        return self.win.volume

    #: The notice's inset from the bottom corner, at 1080p.
    NOTE_INSET = 18

    def resizeEvent(self, _):
        if not self.split:
            self.posture.setFixedWidth(int(self.width() * self.PICTURE_SHARE))
        for w in (self.done, self.dim, self.ask, self.tasbih):
            w.setGeometry(self.rect())
        self.place_draft_note()

    def place_draft_note(self) -> None:
        """Bottom left, by hand. "on the left side of the screen... at the bottom permanently".

        LEFT MEANS LEFT, not "wherever the language starts". Everything else on this screen
        mirrors for Urdu -- the Back third, the columns, the meaning -- and this does not,
        because it is not part of what is being read. It is a notice about the page, it sits
        where a footnote sits, and a notice that moves about is one a reader has to find.
        """
        inset = self.win.px(self.NOTE_INSET)
        hint = self.draft_note.sizeHint()
        self.draft_note.setGeometry(inset, self.height() - hint.height() - inset,
                                    min(hint.width(), self.width() - 2 * inset),
                                    hint.height())
        self.draft_note.raise_()

    def mousePressEvent(self, e):
        if self.done.isVisible() or self.tasbih.isVisible():
            return
        if self.ask.isVisible():
            self.win.move(NEXT)   # a click while the question is up answers it
            return
        x = e.position().x()
        third = self.width() / 3
        # Back is the third at the edge the language starts from: the left for English and
        # French, the right for Urdu, so "back" always means "the way you came".
        back = x > self.width() - third if self.win.pack.rtl else x < third
        self.tapped.emit(BACK if back else NEXT)


class Picker(QtWidgets.QComboBox):
    """A drop-down with a real arrow. The stylesheet cannot draw one: the borders that make a
    triangle on a web page come out as a small block here."""

    def __init__(self, ink):
        super().__init__()
        self.ink = ink                    # asked each time, because the theme can change

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        q = QtGui.QPainter(self)
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QtGui.QColor(self.ink()))
        k = self.height() * 0.15
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        x = self.height() * 0.5 if rtl else self.width() - self.height() * 0.5
        y = self.height() / 2
        q.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x - k, y - k * 0.55),
                                       QtCore.QPointF(x + k, y - k * 0.55),
                                       QtCore.QPointF(x, y + k * 0.65)]))
        q.end()


class MainWindow(QtWidgets.QWidget):
    # Everything is laid out inside a box of this shape, centred in the window. If the screen
    # is a different shape (or the monitor is cutting off an edge), the app stays whole and the
    # spare space becomes a margin, instead of the bottom of the screen disappearing.
    ASPECT = 16 / 9

    def __init__(self, content: Content, packs: dict[str, LanguagePack], settings: Settings,
                 scale: float = 1.0, save_settings: bool = True, aspect: float | None = 16 / 9,
                 compass=None, side: bool = False):
        super().__init__()
        self.aspect = aspect
        Fonts.load(content.root)
        self.assets = content.root
        parchment.use(self.assets)
        self.arch_shape = ArchShape(content.root)
        self.posture_modes = load_posture_modes(content.root, settings.figure)
        self.content = content
        self.packs = packs
        self.english = packs["en"]
        self.settings = settings
        self.pin_clock = pins.Clock(settings)       # a forgotten grown-ups' PIN goes a day later
        self.special = Special(settings, self.prayer_times)      # Ramadan and the Eids (3.47)
        self.timetable = Timetable.kept()                        # the mosque's own, if the mat has it
        self.save_settings = save_settings
        self.s = scale
        #: The 7in panel's own scale, set once its window exists. 1.0 until then, so anything
        #: asking early gets the design size rather than nothing. See side_px.
        self.side_s = 1.0
        self.images = PixmapCache()
        self.debouncer = Debouncer(0.3)
        self.counter_debouncer = Debouncer(0.12)   # counting beads is meant to be quick
        self.session: PrayerSession | None = None
        self.text_pages: list[TextPage] = []
        self.last_click: float | None = None
        # THE OUTPUT BEFORE THE PLAYERS, and the order matters. launch_volume asks the output
        # whether it is carrying the level, so the first attempt has to have happened before
        # anything is launched -- otherwise the first verse of the session plays at full.
        self.the_output = audio.Output()
        audio.THE_OUTPUT = self.the_output
        self.the_output.set(settings.volume if settings.recitation else 0)
        self.recitation = Recitation(volume=settings.volume)
        self.timings: dict[str, Timings] = load_timings(content.root)
        self.dhikr_follow = QtCore.QTimer(self)      # the beads screen's recordings
        self.dhikr_follow.setInterval(60)
        self.dhikr_follow.timeout.connect(self.follow_dhikr)
        self.dhikr_now: tuple[str, object] | None = None   # (recording, the line it lights)
        self.dhikr_then = None                              # what plays when it ends
        self.follow = QtCore.QTimer(self)
        self.follow.setInterval(60)
        self.follow.timeout.connect(self.follow_audio)
        self.prayer: str | None = None
        self.kind: str = ""          # the unit being prayed: farz, sunnah, nafl or witr
        self.title = ""
        self.device_names: list[str] = []
        # The connected speaker's name, when one is known. It is the one thing that tells a
        # ring's input device apart from a speaker's media keys, which arrive on the same bus
        # under the same kind of name -- see ring_names.
        self.speaker_name: str = ""

        self.bridge = Bridge()
        self.bridge.action.connect(self.on_button)
        self.bridge.devices.connect(self.on_devices)
        self.bridge.ring.connect(self.remember_the_ring)
        self.bridge.power.connect(self.toggle_sleep)
        self.bridge.hold.connect(self.ask_to_shut_down)
        self.asleep = False
        #: Whether this mat has a button that wakes it. Then the ring does not (2 January 2027): see asleep.py.
        self.button_wakes = False
        self.radios, self.sleep_log = asleep.Radios(self), asleep.Log()
        #: Does nothing at all until main() finds a battery and starts it.
        self.battery = Keeper(self)
        self.saver = saver.Saver(self)
        self.heat = Heat(self)
        #: Says nothing to anybody until main() gives it somewhere to say it. See pulse.py.
        self.pulse = Pulse()
        self.outputs = Outputs()
        self.layout = Layout()
        self.halt = Halt()
        #: The shutdown-intent line to the carrier (BCM22). None unless main() found a carrier
        #: profile that says there is one: the suite builds a thousand windows and not one of
        #: them should touch a pin.
        self.intent = None
        #: The light on the front. Built here so sleep, wake and shutdown can all reach it;
        #: LIT by main.py once the two gpiozero Buttons have taken their pins, because that is
        #: the start-up step that put the light out when it was on GPIO 17. Never started in a
        #: test, which is harmless: set() works without start() and simply uses the plain
        #: command, and a machine with no pinctrl on it reports that and carries on.
        self.led = StatusLed()
        #: The case fan, which follows the mat's waking exactly as the light does. Its own
        #: object rather than a flag on the light: they share the pin-driving and nothing else,
        #: and the fan carries a thermometer the light has no use for.
        self.fan = Fan()
        #: Which outputs the last sleep actually switched off, by name. Empty means none were
        #: -- they were darkened instead, or left alone on purpose -- and waking must not try
        #: to undo something that never happened.
        self.blanked: tuple[str, ...] = ()
        # Screens on, whatever state the last run left them in. The app only ever turned them
        # back on when it woke or shut down cleanly, which was fine while those were the only
        # ways it ended -- and stopped being fine in 1.64, when run.sh learnt to start the app
        # again after a crash. Crash while asleep and the panels are off; the new instance
        # thinks it is awake, never calls wake(), and the mat is dark with nothing wrong with
        # it. This also covers the power going off mid-sleep, and a kill from a terminal.
        if not self.outputs.set(True):
            print(f"start: {self.outputs.why}", file=sys.stderr)
        #: What is waiting for the main screen to wake, by its timer.
        self.waiting_for_the_screen: dict = {}
        # A main screen that was off is still waking, so its brightness may not be found yet.
        self.when_the_main_screen_is_up(self.ask_for_the_brightness_again)
        self.notice = None          # the update dialog, while one is on screen
        #: Four alternating volume presses ask the shutdown question -- see on_button. The level
        #: the first of them found, so the fourth can put the sound back. 2.76.
        self.volume_sequence = VolumeSequence()
        self.volume_before_sequence = 0
        self.backlight = Backlight()
        # Every volume slider and every banner on screen, kept so they can be moved and
        # relabelled together: one notion of volume, one notion of what the banner says.
        self.volume_bars: list = []
        self.banner_labels: list = []
        self.quran = Quran(self.assets)
        # The recitation: verse recordings fetched as they are needed, and the word timings
        # that say which word is sounding. Both are quiet about being absent.
        self.verses = Store()
        self.word_times = WordTimes(self.assets)
        self.duas = Passages(self.assets, "duas")
        self.kalima = Passages(self.assets, "kalima")
        self.sayings = Passages(self.assets, "hadith", folder="hadith")
        self.stations = Stations(self.assets)
        self.call = Call(volume=settings.volume)   # the call to prayer
        # AND STOP ONE THE LAST RUN LEFT PLAYING. The player is a separate process, so an app
        # that went down mid-azaan left mpg123 sounding with nothing able to reach it -- which
        # is the half of Harry's "i press stop ... i press stop again" that the stop button
        # could never have fixed. It identifies the process before signalling it; see
        # Call.left_behind.
        was_still_calling = self.call.left_behind()
        if was_still_calling:
            print(f"start: stopped a call the last run left playing ({was_still_calling})",
                  file=sys.stderr)
        self.adhan = Adhan(self.assets)           # and the words of it, for the screen
        self.call_box = None                       # the TIME TO PRAY notice, while it is up
        #: A player of its own for the praise phrase on a finished game, so that it cannot cut
        #: the call to prayer short or be cut short by it -- the same reason Call is separate
        #: from Recitation. It plays a whole short file and stops.
        self.praise = Call(volume=settings.volume)
        self.praise_box = None                     # the WELL DONE notice, while it is up
        self.effects = Effects(self, self.assets)  # the games' short noises (3.27)
        #: WHERE THE ROTATION LIVES. On the window rather than in a game, so the three phrases
        #: take their turn across all six games rather than each game having its own count and
        #: a child hearing the first phrase six times. It starts again at the first phrase when
        #: the mat restarts, which is deliberate: a counter in settings.json would be written
        #: to disk every time a child finished a puzzle, to remember something nobody can
        #: notice having forgotten.
        self.praise_at = 0
        #: prayer -> the day it was last called. READ BACK FROM DISK, and that is the whole
        #: point of it; see remember_the_call and CALLED_AT.
        self.called: dict[str, object] = self.calls_already_made()

        self.setWindowTitle("Salaah")
        # No layout: the stack is placed by hand in resizeEvent, so the drawing area keeps its
        # shape whatever the screen does. A layout with big margins would fight the window size.
        self.stack = QtWidgets.QStackedWidget(self)
        # Solid black over the whole window while the mat is asleep, for a screen whose power
        # cannot safely be cut. SEPARATE from the brightness veil on the prayer page, which is
        # a film with WA_TransparentForMouseEvents so a tap goes through it to what is below.
        # This one must NOT let a tap through: asleep, a child's finger on the mat has to land
        # on nothing at all rather than open the Qur'an behind a black sheet.
        self.blackout = QtWidgets.QWidget(self)
        self.blackout.setObjectName("blackout")
        self.blackout.setAutoFillBackground(True)
        self.blackout.setStyleSheet("background: #000000;")
        self.blackout.hide()
        self.faces: dict[str, str] = {}          # the menu face per interface language
        self.veil = ZoomVeil(self)               # the walk into an arch, laid over the top
        self.rooms = Rooms(self)                 # the salaah pages and the Qur'an room (3.38)
        self.family = Household(self)            # who is here, "Who prayed?" and the parents' page
        self.facing = Facing(compass or NoCompass(), settings.compass_declination,
                             settings.compass_mounting)
        theme.set_mode(self.look_now())
        # The 7" screen, when there is one: the Qibla between prayers, the posture during one.
        self.side: SideWindow | None = None
        if side:
            self.side = SideWindow(self, CompassScreen(self, self.facing) if QIBLA else None)
            if self.side.compass is not None:
                self.side.compass.done.connect(self.side_lined_up)
        self.rebuild()
        QtWidgets.QApplication.instance().installEventFilter(self)
        # EVERY PAGE THAT SCROLLS IS SCROLLED WITH A FINGER, AND NONE HAS A SCROLLBAR (2.98)
        self.touch_scrolling = TouchScrolling(self, self.px(DRAG))
        QtWidgets.QApplication.instance().installEventFilter(self.touch_scrolling)

        # A forgotten PIN is counted whatever else is happening, and while the mat is asleep.
        self.pin_watch = QtCore.QTimer(self)
        self.pin_watch.setInterval(30_000)
        self.pin_watch.timeout.connect(self.look_at_the_pin)
        self.pin_watch.start()
        self.look_at_the_pin()

        # These two run whatever else is happening, including while the mat is asleep -- which
        # is the whole point of them. The ten-second clock is stopped when the screens go off,
        # because nobody can see what it draws; a prayer falling due does not stop mattering.
        self.muezzin = QtCore.QTimer(self)
        self.muezzin.setInterval(15_000)
        self.muezzin.timeout.connect(self.check_the_hour)
        # A SECOND SLOT ON THE SAME TIMER rather than a line inside check_the_hour, which
        # returns at once when the azaan is switched off -- and a mat with the call silenced
        # still has an SoC in it. Fifteen seconds is finer than a fan needs and costs nothing:
        # Fan.check reads one small file and only spends a pinctrl call when the answer moves.
        self.muezzin.timeout.connect(self.watch_the_temperature)
        self.muezzin.timeout.connect(self.radios.look)
        self.muezzin.start()
        self.call_watch = QtCore.QTimer(self)       # notices when the call has finished
        self.call_watch.setInterval(500)
        self.call_watch.timeout.connect(self.watch_the_call)
        self.idle = QtCore.QTimer(self)             # nothing pressed for a while -> sleep
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.maybe_sleep)
        self.stir()
        self.watch_the_ring()
        self.watch_for_a_newer_version()

    def content_box(self) -> QtCore.QRect:
        """The area the app draws in: the largest box of the right shape that fits.

        It used to be inset by a few pixels for a monitor that cut its edges off, set from a
        row in Settings. That went in 1.81 -- see settings.py for why -- and the box is now
        simply the screen.
        """
        w = max(1, self.width())
        h = max(1, self.height())
        if self.aspect:
            if w / h > self.aspect:
                w = int(h * self.aspect)
            else:
                h = int(w / self.aspect)
        return QtCore.QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)

    def paintEvent(self, event):
        """The parchment behind everything in the coloured theme; light and dark paint as before."""
        if theme.is_colour():
            painter = QtGui.QPainter(self)
            parchment.paint(painter, self.rect(), parchment.MAIN)
            painter.end()
            return
        super().paintEvent(event)

    def resizeEvent(self, event):
        box = self.content_box()
        self.stack.setGeometry(box)
        if getattr(self, "blackout", None) is not None:
            self.blackout.setGeometry(self.rect())   # the whole window, not the drawing box
        self.set_banner_heights()
        # Laid out for 1920 x 1080; a taller screen (1920 x 1200) keeps the same sizes and
        # gets the extra height as room.
        scale = max(0.5, min(box.height() / 1080, box.width() / 1920))
        if abs(scale - self.s) > 0.01:
            self.s = scale
            QtCore.QTimer.singleShot(0, self.restyle)
        # THE SCROLL BARS ARE THE HOUSE'S WIDTH, and the house can change size without the
        # scale changing -- a 16:10 screen gives the strip its extra height. So a change of
        # that width restyles as well. See home_side.
        elif self.home_side() != getattr(self, "styled_for_side", None):
            QtCore.QTimer.singleShot(0, self.restyle)
        super().resizeEvent(event)

    def home_side(self) -> int:
        """The side of the red square with the house in it -- and, since 2.74, the width of
        every scroll bar on the main screen wherever that is wider than the lists' old 84.
        See the scroll bar rule in stylesheet()."""
        return max(1, self.banner_height() - self.px(BANNER_RULE))

    def set_banner_heights(self) -> None:
        """Every banner to the height this window's shape allows. Called on every resize.

        NOT FROM restyle(), where this started. restyle only runs when the text scale changes
        by more than a hundredth, and the scale is min(height/1080, width/1920) -- so going
        from 1920x1080 to 1920x1200 leaves it at exactly 1.0 and restyle never fires. The
        banners built before the resize kept the old height while the ones built lazily
        afterwards got the new one, and the strip changed height as you moved about the mat.

        Which is the very fault BannerStripTest was written for: Harry reported the strip over
        the prayer menu being "slightly narrower than the others", and this reintroduced it
        from the other end. The height follows the window's SHAPE, so it belongs on the resize
        and not on a scale change that a shape change need not cause.
        """
        # THE DEAD ONES ARE DROPPED FIRST, and this was a crash waiting for somebody to
        # resize the window at the wrong moment. Both lists only ever grow: every banner ever
        # built is still in self.banners, including those belonging to pages that have since
        # been removed from the stack and deleteLater'd. Calling setFixedHeight on one of
        # those raises "wrapped C/C++ object of type QWidget has been deleted" and takes the
        # mat down.
        #
        # It had never fired because the only caller was the resize, and the one page that
        # rebuilds itself -- Sources -- is not usually opened twice with a resize in between.
        # Calling this from make_banner so that a freshly built banner is sized at once made
        # it fire on the second opening, every time. The fix belongs here either way: a list
        # of widgets that outlives the widgets needs clearing out, whoever walks it.
        alive = [w for w in getattr(self, "banners", ()) if not sip_deleted(w)]
        self.banners = alive
        tall = self.banner_height()
        for banner in alive:
            banner.setFixedHeight(tall)
        # And the Main screen button, which is square and FILLS the strip. It is sized from the
        # same number, so it has to follow the same resize.
        #
        # The whole height less the hairline under it: in 2.06 it came out 20px short of the
        # strip it sits in, which Harry saw straight away. The row's 10px margins are gone from
        # make_banner, so there is nothing left to subtract but the rule -- and that one has to
        # be subtracted, because the row carries a bottom margin of exactly that to keep the
        # labels from painting over the line, and a fixed-size button overflows a margin and
        # gets clipped rather than shrinking to fit it. If either number changes behind the
        # other's back the button silently goes short again, which is what the test here
        # measures, in painted pixels.
        side = self.home_side()
        self.banner_homes = [w for w in getattr(self, "banner_homes", ())
                             if not sip_deleted(w)]
        for home in self.banner_homes:
            home.setFixedSize(side, side)
            self.draw_the_way_home(home, side)
        # AND THE POWER KEY, which stands where the house does on the front door.
        self.banner_powers = [w for w in getattr(self, "banner_powers", ())
                              if not sip_deleted(w)]
        for key in self.banner_powers:
            key.setFixedSize(side, side)
            self.draw_the_power_key(key, side)
        # THE VOLUME KEY IS SQUARED HERE TOO, by the same number and for the same reason: it is
        # the house's twin at the other end of the strip, and the two looking different sizes
        # would be the first thing anybody noticed. Kept in its own list rather than added to
        # banner_homes, because what gets drawn on it differs and a list named for one of two
        # things is a list somebody puts the wrong thing in.
        self.banner_volumes = [w for w in getattr(self, "banner_volumes", ())
                               if not sip_deleted(w)]
        for key in self.banner_volumes:
            key.setFixedSize(side, side)
            self.draw_the_volume_key(key, side)

    @staticmethod
    def draw_the_way_home(home, side: int) -> None:
        """Put a house on the Main screen button, drawn at the size the button has just become.

        DRAWN HERE RATHER THAN LOADED, and redrawn on every resize, for the reason the button
        is squared here in the first place: the strip's height follows the window's shape, so
        the size is not known when the button is built. A picture made once at the wrong size
        and scaled into the right one would be softest on the screens that changed most.
        """
        if side <= 0:
            return
        picture = QtGui.QPixmap(side, side)
        picture.fill(QtGui.QColor(0, 0, 0, 0))
        p = QtGui.QPainter(picture)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        # Inside the square rather than against its corners: the button has rounded corners,
        # and a roof that reaches them is a roof that looks clipped even when it is not.
        inset = side * 0.18
        p.translate(inset, inset)
        paint_house(p, side - inset * 2, side - inset * 2, QtGui.QColor("white"))
        p.end()
        home.setIcon(QtGui.QIcon(picture))
        home.setIconSize(picture.size())

    @staticmethod
    def draw_the_power_key(key, side: int) -> None:
        """The power sign, at the size the button has just become. As draw_the_way_home."""
        if side <= 0:
            return
        picture = QtGui.QPixmap(side, side)
        picture.fill(QtGui.QColor(0, 0, 0, 0))
        p = QtGui.QPainter(picture)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        inset = side * 0.18
        p.translate(inset, inset)
        paint_power(p, side - inset * 2, side - inset * 2, QtGui.QColor("white"))
        p.end()
        key.setIcon(QtGui.QIcon(picture))
        key.setIconSize(picture.size())

    def colour_the_pins(self) -> None:
        """Draw every strip's map pin again (red since 3.22, in every theme).

        DROPS THE PINS WHOSE PAGE HAS GONE first, the same way show_volume and
        forget_the_strips_that_have_gone do, and for the same reason: a strip is rebuilt every
        time its page is, and this list would otherwise keep a Python wrapper around a label
        Qt has already deleted. Touching one of those raises from a timer, somewhere that looks
        nothing like the cause -- sixteen crashes in Harry's log between 1.66 and 2.05 were
        exactly that, one list along.
        """
        self.redraw_the_pins()
        # AND THE BRIGHTNESS SUN, for the same reason and with the same dropping of the dead.
        # It is drawn in the page's ink, which is the one colour that is certain to change
        # when the theme does -- white on the dark page, black on the light one -- so a sun
        # left alone is a sun the colour of the theme you just left.
        self.brightness_suns = [s for s in getattr(self, "brightness_suns", ())
                                if not sip_deleted(s)]
        ink = QtGui.QColor(theme.palette().ink)
        for sun in self.brightness_suns:
            sun.setPixmap(sun_face(self.px(44), ink))

    def how_loud_it_looks(self) -> tuple[int, bool]:
        """The volume as the speaker draws it: how many arcs, and whether to cross it out.

        SILENCE IS A CROSS, NOT NO ARCS. A speaker with nothing beside it is a speaker at some
        volume the drawing is not saying; a crossed one says the mat will make no sound, which
        is a different fact and the one worth being able to read from across a room. The
        recitation being switched off in Settings reads the same way, because to a child
        standing in front of it the two are the same thing.
        """
        if not self.settings.recitation or self.settings.volume <= 0:
            return 0, True
        return (1 if self.settings.volume <= 50 else 2), False

    def draw_the_volume_key(self, key, side: int) -> None:
        """Put a loudspeaker on the volume button, at the size the button has just become.

        THE SAME EVERYTHING AS THE HOUSE next to it: drawn rather than loaded, redrawn on every
        resize because the strip's height follows the window's shape, and inset from the corners
        so a rounded button does not look as if it has clipped the drawing. See
        draw_the_way_home, which this deliberately mirrors line for line.

        AND REDRAWN WHEN THE VOLUME MOVES, which the house never has to be. The arcs are the
        only thing left on the strip that says how loud the mat is, now that the slider has gone
        behind this button -- so if they did not follow the volume, hiding the slider would have
        taken the reading away rather than moved it. show_volume calls this for exactly that.
        """
        if side <= 0:
            return
        waves, crossed = self.how_loud_it_looks()
        picture = QtGui.QPixmap(side, side)
        picture.fill(QtGui.QColor(0, 0, 0, 0))
        p = QtGui.QPainter(picture)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        # A SHADE MORE INSET THAN THE HOUSE, and measured rather than matched. The speaker is
        # drawn wider than it is tall -- the body reaches x=0.62 and the outer arc to x=0.95,
        # against a house that fills its box -- so at the house's 0.18 the arcs sat against the
        # button's edge while the body floated in the middle of it. 0.21 puts the whole drawing
        # inside the square and keeps the body the same weight as the house beside it.
        inset = side * 0.21
        p.translate(inset, inset)
        paint_speaker(p, side - inset * 2, side - inset * 2, QtGui.QColor("white"),
                      waves=waves, crossed=crossed)
        p.end()
        key.setIcon(QtGui.QIcon(picture))
        key.setIconSize(picture.size())

    def restyle(self) -> None:
        """Text and spacing follow the box size, so the app looks the same on any screen."""
        self.setStyleSheet(self.stylesheet())
        if self.side is not None:
            self.side.setStyleSheet(self.stylesheet())
        if hasattr(self, "meaning_switch") and not sip_deleted(self.meaning_switch):
            # The switch is DRAWN, so its size comes from its scale and not from the
            # stylesheet: a text-scale change that misses it leaves it the size it was built
            # at while everything around it moves. It grew at 2.40 with the rest of that
            # strip, so the growth has to be applied again here and not just at build time.
            self.meaning_switch.scale = self.s * BIGGER_ON_THE_PRAYER_STRIP
        if hasattr(self, "slide"):
            self.slide.arabic.scale = self.s
            self.slide.parallel.scale = self.s
            self.slide.posture.scale = self.s
        # The Qur'an sizes two of its own parts from widgets this has just restyled, so it has
        # to be told after the fact rather than working it out from a resize it saw first --
        # and a turn later again, because setting a stylesheet does not resize anything until
        # the next layout pass. Measured: called here directly, Back is still its old height
        # and the play button matches a size that is about to change, which is the same trap
        # the note on match_buttons describes from the first time round.
        if hasattr(self, "reader"):
            QtCore.QTimer.singleShot(0, self.reader.follow_scale)

    # Sleep

    def toggle_sleep(self) -> bool:
        """The power button: asleep becomes awake and the other way about, from any screen.

        One rule with no exceptions -- press to put the mat away, press to pick it up, and it
        always comes back at the mosque. That includes partway through a prayer, which this used
        to refuse on the grounds that a press then was more likely a knee than a decision. That
        reasoning was borrowed from the wrong button: the ring that gets knelt on lies on the
        mat, while this one is on the box, where a knee will not find it. And a button that does
        nothing is worse than one that does something, particularly for a child, who has no way
        of telling "ignored on purpose" from "broken".

        It doubles as the way out of a screen that has stopped behaving, which on a mat with no
        keyboard is worth more than the case it was guarding against.
        """
        self.wake() if self.asleep else self.sleep()
        return True

    def catch_up_with_the_sky(self, *screens) -> None:
        """Put the time and the sky on a mosque that has only just been built.

        A new MosqueScreen starts at its own defaults -- midday, the sun half way across --
        and waits for the ten-second clock to tell it otherwise. On the two screens built when
        the app starts nobody notices, because the first tick follows immediately. On a
        prayer's own page, which is built the moment an arch is touched, it is the whole of
        what you see: open a prayer after dark and there is a sun in a daylit sky for up to
        ten seconds before it snaps to the moon. Harry saw it as the sky being "different when
        selecting rakats of any prayer", and it was -- it was ten seconds behind.

        Called wherever a mosque is built, so the answer cannot be forgotten in one place and
        remembered in another.
        """
        now = datetime.now()
        times = self.prayer_times(now)
        for screen in screens:
            if screen is None or not getattr(screen, "ready", False):
                continue
            screen.set_sky(*theme.evening(*day_fraction(now, times)))
            if screen.own_sky:
                screen.flutter.start() if screen.isVisible() and not saver.still else None

    def every_sky(self):
        """Every mosque on the mat that paints a moving sky of its own.

        Written as a list rather than left to each screen's own showEvent because of sleep: a
        hidden screen stops its own sky, but the one still on show when the panels go dark does
        not, and nobody is looking at that either. It used to be just the main mosque, which was
        true when it was the only drawing with a see-through sky; the front door and the five
        prayer pages have one now, so a list that names one of them goes stale the next time a
        drawing is added. Everything that has a flutter is in here by construction.
        """
        found = [getattr(self, "mosque", None), getattr(self, "welcome_mosque", None),
                 getattr(self, "prayer_mosque", None)]
        found += [menu.mosque for menu in getattr(self, "arch_menus", {}).values()]
        found.append(self.rooms.room)
        found.append(self.rooms.study)
        return [s for s in found if s is not None and hasattr(s, "flutter")]

    @property
    def screens_in_use(self) -> tuple[str, ...]:
        """The outputs this run is drawing on, as the compositor names them.

        Out of Settings rather than out of a new argument: main.remember() already writes the
        screens that were actually used there on every start, resolved from --main-output and
        --side-output or worked out by shape, so this is the same pair the windows went to.
        """
        return tuple(name for name in (self.settings.main_output, self.settings.side_output)
                     if name)

    #: How long the shutdown question waits before answering itself. A modal dialog nobody
    #: dismisses is a mat that has stopped working, and the person best placed to leave one up
    #: is a child who held the button to see what it did.
    SHUTDOWN_ASK_FOR = 10_000        # milliseconds
    #: AND NEVER LONGER THAN THIS IN ALL, however many times the ring steps through the
    #: answers. 2.74: each step restarts the ten seconds (see on_button), and without a ceiling
    #: a box opened by the front button and then stepped through could stay up for as long as
    #: somebody kept pressing -- while the supervisor on A5, armed by that front-button hold,
    #: waits a provisional 30 seconds for the halt. Response 23 told the hardware workstream
    #: "2 s hold + up to 10 s deciding + the halt". With the ring it is now 2 + up to 20 + the
    #: halt, and that is the figure Response 24 gives them.
    SHUTDOWN_ASK_MOST = 20_000       # milliseconds, from the box opening

    #: How much bigger the shutdown box is than an ordinary notice. It is pressed by a child,
    #: from across a mat, and is the only box on this app that can switch the mat off.
    SHUTDOWN_TIMES = 2.0

    def ask_to_shut_down(self) -> None:
        """The switch held down: offer to halt, and take silence for no."""
        if self.warning_of_sleep:
            self.cancel_the_sleep_warning()   # the hand that held the switch is the answer (3.01)
        if self.notice is not None:
            return                       # something is already being asked; one question at a time
        # WAKE FIRST. Asleep, the main screen is under a black sheet with its backlight at zero,
        # so a question asked there is a question asked of nobody -- and the answer would decide
        # whether the mat shuts down.
        if self.asleep:
            self.wake()
        # TWICE THE SIZE, and nothing to read. This box is pressed by a child, from across a
        # mat, often in a dim room, and the one thing it must not be is a paragraph. A heading
        # and three buttons.
        self.say("", title="shutdown.title", times=self.SHUTDOWN_TIMES, modal=False)
        asked = self.notice
        self.notice.choose("", (
            # REBOOT APP WHERE NO USED TO BE, at Harry's asking: "if the displays messes up or
            # glitches, this could relaunch the app instead". It restarts the app, not the Pi.
            #
            # THE WAY OUT OF THIS BOX IS A PRESS ANYWHERE ELSE (3.46), OR THE TIMEOUT. That
            # timeout was already here and already took silence for no, which is the only reason
            # losing NO is safe: a child who holds the switch to see what happens still gets a
            # box that closes itself and a mat that does nothing. It is worth knowing that the
            # countdown is now load-bearing rather than a courtesy, which is why there is a test
            # that fails if it stops answering for the person.
            #
            # Deferred, like sleep below and the halt further down, so the dialog has finished
            # closing before the process is replaced underneath it.
            (self.t("shutdown.restart"),
             lambda: (asked.reject(), QtCore.QTimer.singleShot(0, self.restart_the_app)), True),
            # Sleep is deferred for the reason the halt is: let the dialog finish closing
            # before the screens go black underneath it.
            (self.t("shutdown.sleep"),
             lambda: (asked.reject(), QtCore.QTimer.singleShot(0, self.sleep)), True),
            (self.t("shutdown.yes"), asked.accept, False),
        ))
        self.let_a_press_elsewhere_close(asked)
        # AFTER the dialog has finished closing, not during. Qt emits accepted() BEFORE
        # finished(), and finished() is what clears self.notice -- so anything this put on
        # screen from inside accepted() would land on the dialog the app is about to forget,
        # already hidden, and the person would see nothing at all. That matters on the path
        # where the halt is refused and the only thing left to do is say so.
        asked.accepted.connect(lambda: QtCore.QTimer.singleShot(0, self.shut_the_mat_down))
        # PARENTED TO THE DIALOG, not a bare singleShot. A loose timer outlives whatever it was
        # about: if the dialog is destroyed inside the ten seconds -- the window closing, a
        # language change rebuilding every screen -- the timer still fires and reaches into a
        # deleted C++ object. That raises inside a Qt slot, which does not fail politely; it
        # takes the process down, and on the mat that is the app disappearing while a child
        # looks at it. A timer with the dialog as its parent is destroyed with the dialog and
        # cannot fire at all. The identity check then covers the dialog that is merely closed.
        countdown = QtCore.QTimer(asked)
        countdown.setSingleShot(True)
        countdown.timeout.connect(lambda: asked.reject() if asked is self.notice else None)
        countdown.start(self.SHUTDOWN_ASK_FOR)
        # KEPT so the ring can find the box and restart its clock -- see on_button. Somebody
        # stepping through the answers with the volume buttons is answering, and the ten
        # seconds starts again at each step rather than closing the box under them.
        self.shutdown_box, self.shutdown_countdown = asked, countdown
        self.shutdown_opened = time.monotonic()

    def let_a_press_elsewhere_close(self, box) -> None:
        """A press anywhere outside the box closes it, on either screen.

        Harry, 27 December 2026: "pressing anywhere else on the screen should cancel and make
        the popup disappear rather than wait 30 seconds." A box that is modal is no use for
        this: Qt throws the press away before anything can hear it. So this one is not, and an
        unseen sheet lies over every screen instead, so that nothing under it can be pressed.
        """
        for window in QtWidgets.QApplication.topLevelWidgets():
            if window is box or not window.isVisible() or window.windowType() in (
                    Qt.WindowType.Popup, Qt.WindowType.ToolTip):
                continue
            sheet = TapAway(window, box)
            box.finished.connect(sheet.hide)
            box.finished.connect(sheet.deleteLater)

    def shut_the_mat_down(self) -> bool:
        """Halt, having first put back anything that would make the next boot look broken.
        True if the Pi has agreed to."""
        # THE BRIGHTNESS GOES BACK BEFORE THE POWER GOES OFF. Sleep drives the monitor to zero
        # over DDC/CI, and a monitor keeps what it was last told through a power cycle -- so a
        # mat halted while dimmed comes back to a black desktop, and stays black until the app
        # has started and set it again. Somebody watching that boot sees a dead mat.
        if self.backlight.available:
            self.backlight.set(self.settings.brightness)
            self.backlight.settle(5.0)   # it has to reach the monitor, not just be asked for
        self.stop_audio()
        # Out just before the halt is asked for, which is what the brief asks -- and BACK ON if
        # the halt is refused. A refusal is not hypothetical: this mat spent an evening with no
        # passwordless sudo for shutdown, and a light left dark over a mat that is still running
        # is the light telling a lie. The boot service drives the pin low at shutdown as well,
        # so the real halt is covered twice over and this one only has to be honest.
        self.show_whether_the_mat_is_awake(False)
        self.send_the_shutdown_intent()
        if not self.halt.now():
            # Refused: the mat is still running and the person is owed an explanation rather
            # than a button that appeared to do nothing.
            self.show_whether_the_mat_is_awake(True)
            print(f"shutdown: {self.halt.why}", file=sys.stderr)
            self.say("", title="shutdown.title")
            self.notice.finish(self.halt.why, self.t("update.close"))
            return False
        return True

    def send_the_shutdown_intent(self) -> None:
        """Tell the carrier's supervisor the mat is about to halt, since 2.79.

        Called from the one Yes handler, after the backlight has settled and immediately before
        the halt command -- and from nowhere else, so sleep, an app restart, a dialog that
        expires, a reboot and merely opening the dialog send nothing. A mat with no intent line
        (self.intent is None) does nothing at all here.

        NOTHING HERE MAY STOP THE HALT. The pulse swallows its own failures; this prints what
        happened, with monotonic times, so the journal can be lined up against the scope.
        """
        intent = self.intent
        if intent is None:
            return
        import time
        try:
            seen = intent.pulse()
        except Exception as problem:          # never fatal: see above
            print(f"shutdown intent: pulse failed unexpectedly ({problem}); halting anyway",
                  file=sys.stderr)
            return
        print(f"shutdown intent: BCM{intent.pin} rising edge requested at {seen['rise']:.3f} "
              f"({'ok' if seen['rise_ok'] else 'FAILED'}); low requested at {seen['low']:.3f} "
              f"({'ok' if seen['low_ok'] else 'FAILED'}); halt command next at "
              f"{time.monotonic():.3f}" + (f" [{seen['why']}]" if seen["why"] else ""),
              file=sys.stderr)

    def screens_to_power_down(self) -> tuple[str, ...]:
        """Which outputs sleep switches OFF, as opposed to darkens.

        THE RULE: a screen whose backlight the app can reach, it turns down; a screen whose
        backlight it cannot reach, it powers off.

        That is not a quirk of one desk, it is the distinction the app already draws for the
        brightness slider -- see veil_percent and side_veil_percent. A monitor that answers
        DDC/CI has its real backlight driven; a panel that refuses, like the 7in MPI7002, is
        dimmed with a black film instead, because a film is all there is.

        Sleep is the same question asked harder. A film does not save power, so a panel that
        only has a film is better off switched off altogether. A monitor whose backlight comes
        down for real needs no such thing -- and on Harry's mat must not have it, because
        HDMI-A-1 goes off and will not come back, while HDMI-A-2 sleeps and wakes perfectly.
        The saving is smaller than a power cut and it is a saving that actually happens.

        With no reachable backlight at all this returns every screen, which is what the mat did
        before any of this, guarded by cannot_bring_back.

        SINCE JANUARY 2027 THE MAIN SCREEN GOES OFF TOO, where the Pi has been told not to lose it:
        see power.kept_when_dark, which is also why it used not to come back.
        """
        if not self.backlight.available:
            return self.screens_in_use
        return tuple(name for name in self.screens_in_use
                     if name != self.settings.main_output or self.kept_when_dark(name))

    #: Asked afresh at each sleep. An attribute, so that a test can answer for the Pi.
    kept_when_dark = staticmethod(kept_when_dark)

    #: How long the main screen is given to wake once its picture is back, in milliseconds, before
    #: anything is asked of it: its brightness, or to carry the sound of the call. And how many times
    #: it is asked for again if it has not come.
    MAIN_WAKES_IN = 6000
    MAIN_ASKED_AGAIN = 3

    @property
    def main_is_off(self) -> bool:
        """Whether the last sleep took the main screen's picture away."""
        return bool(self.settings.main_output) and self.settings.main_output in self.blanked

    def when_the_main_screen_is_up(self, do) -> None:
        """Do [do] once the main screen has had time to wake. Closing the app cancels it.

        [do] is kept here and not handed to the timer: a timer holding a hold on its own window
        took the whole run down when a window was closed with one still waiting.
        """
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        self.waiting_for_the_screen[timer] = do
        timer.timeout.connect(self.the_screen_is_up)
        timer.start(self.MAIN_WAKES_IN)

    def the_screen_is_up(self) -> None:
        timer = self.sender()
        do = self.waiting_for_the_screen.pop(timer, None)
        timer.deleteLater()
        if do is not None:
            do()

    def stop_waiting_for_the_screen(self) -> None:
        for timer in list(self.waiting_for_the_screen):
            timer.stop()
            timer.deleteLater()
        self.waiting_for_the_screen.clear()

    def once_the_main_screen_is_up(self, again: int = MAIN_ASKED_AGAIN) -> None:
        """Some seconds after waking. See that it came, and tell it how bright to be: a monitor that is
        asleep hears neither, and one told nothing keeps the brightness it had."""
        if self.asleep:
            return
        name = self.settings.main_output
        if self.outputs.cannot_bring_back((name,)):
            if not again:
                print(f"wake: {name} did not come back, after being asked {self.MAIN_ASKED_AGAIN} times more",
                      file=sys.stderr)
                return
            self.layout.switch_on((name,))
            self.outputs.set(True, (name,))
            self.when_the_main_screen_is_up(lambda: self.once_the_main_screen_is_up(again - 1))
            return
        self.apply_brightness()

    def ask_for_the_brightness_again(self, again: int = MAIN_ASKED_AGAIN, asked: bool = False) -> None:
        """Some seconds after starting. Only where the main screen sleeps can the app have started
        with it off; there, a monitor that did not answer about its brightness is asked again."""
        if not self.kept_when_dark(self.settings.main_output):
            return
        if self.backlight.available:
            if asked and not self.asleep:
                self.apply_brightness()
            return
        if again:
            self.backlight.look_again()
            self.when_the_main_screen_is_up(lambda: self.ask_for_the_brightness_again(again - 1, True))

    def go_dark(self) -> None:
        """Black over every screen, and the main monitor's backlight as low as it will go.

        The blackout is what makes a screen that is still powered look asleep; the backlight is
        what makes it cost almost nothing while it does. Neither depends on the compositor, the
        panel's DPMS behaviour, or anything else that has proved unreliable on this hardware.

        A SCREEN THAT IS TO BE SWITCHED OFF KEEPS ITS BRIGHTNESS. Turned down to nothing first, it would
        have to be turned up again while it is still waking, and a monitor that misses that is a black
        mat. So the backlight is asked after the switching off, and only if the screen stayed on.
        """
        self.blackout.setGeometry(self.rect())
        self.blackout.show()
        self.blackout.raise_()
        if self.side is not None:
            self.side.set_dim(100)

    def turn_the_light_down(self) -> None:
        """The half of going dark that waits until it is known which screens are still on."""
        if self.backlight.available and not self.main_is_off:
            self.backlight.set(0, floor=0)   # floor 0: the way back is the button, not the slider

    def come_back(self) -> None:
        """Undo go_dark. Brightness returns to whatever the setting says, not to full."""
        self.blackout.hide()
        if self.main_is_off:            # it cannot hear yet: once_the_main_screen_is_up
            self.apply_the_veils()
        else:
            self.apply_brightness()

    def show_whether_the_mat_is_awake(self, on: bool) -> None:
        """Ask the light and the fan to say what the mat is doing, and never let it matter.

        RENAMED FROM light() IN 2.27, when the fan joined it. The five places that call this
        are not asking for a light -- they are saying the mat has just woken, or is going to
        sleep, or is stopping -- and a method named for one of the two things it drives is a
        method somebody adds a third thing to and leaves lying about the second.

        StatusLed already swallows everything it can go wrong with -- a missing pinctrl, a
        refusal, a hang, a fault nobody predicted -- so on the face of it this is a belt over a
        pair of braces. It is here because of WHERE the guarantee has to hold.

        Harry's brief puts it plainly: "Sleep, wake and shutdown must continue even if LED
        control fails." That is a promise about the mat, and holding it inside one class means
        it survives exactly as long as nobody swaps the class, nobody adds a path through it
        that escapes, and the constructor itself never raises. A test that replaced the light
        with a broken one found this: the mat stopped sleeping. The light is a nicety and sleep
        is not, so the ordering of those two is settled here as well as there.
        """
        # SEPARATELY, so that one failing cannot take the other with it. They are independent
        # pieces of hardware on independent pins and there is no reading of this mat in which
        # a fan that will not start is a reason to leave the light dark.
        try:
            self.led.set(on)
        except Exception as problem:       # a light may never cost a sleep: see above
            print(f"status light: {problem}", file=sys.stderr)
        try:
            self.fan.set(on)
        except Exception as problem:       # nor may a fan: the same promise, the same reason
            print(f"fan: {problem}", file=sys.stderr)
        try:
            self.battery.light.look()     # asleep with the charger in, the light blinks slowly
        except Exception as problem:
            print(f"status light: {problem}", file=sys.stderr)

    def sleep(self) -> None:
        """Screens off, and everything that was only drawing them stopped.

        The panels are the bulk of what the mat costs to run, so they matter most, but the work
        behind them is worth stopping too: the sky animates several times a second and the clock
        redraws the times, neither of which anyone can see now.
        """
        self.grown_up_until = 0.0
        if self.asleep:
            return
        box = self.sleep_box
        if box is not None and not sip_deleted(box) and box is self.notice:
            box.slept = False                       # the power button got there first
            box.reject()
        self.put_the_newer_version_away(self.UPDATE_BUSY_RETRY)
        self.battery.charger.put_away()
        self.asleep = True
        self.end_any_challenge("sleep")
        # THE LIGHT GOES OUT FIRST, before anything is darkened or powered down. Harry's brief
        # asks for it immediately before sleep, and before is the useful order: if a screen
        # then fails to blank, the light is already saying "asleep" and the mat's state is
        # readable from the front rather than inferred from a panel that is lying.
        self.show_whether_the_mat_is_awake(False)
        self.idle.stop()     # nothing to count down to; waking starts it again
        self.stop_audio()
        self.family.walked_away(self.prayed_and_left())
        self.family.sign_out()                          # whoever wakes it may be somebody else
        # NEVER BLANK A SCREEN THIS CANNOT PROVE IT CAN BRING BACK. The mat used to fire the
        # wildcard `wlopm --off '*'` and treat a zero exit code as success, which says only that
        # the command ran -- not that it covered the screen somebody is looking at. On Harry's
        # mat it did not: the main display came back disabled rather than blanked and no amount
        # of `--on` recovered it, so three idle minutes left a child's prayer mat dark until the
        # plug was pulled. Sleeping still stops the audio, the animations and the clock, which
        # is most of the work; the panels simply stay lit, which is the mat looking ordinary
        # instead of looking broken.
        self.go_dark()
        wanted = self.screens_to_power_down()
        stuck = self.outputs.cannot_bring_back(wanted)
        if stuck:
            print(f"sleep: leaving {', '.join(stuck)} lit -- {self.outputs.COMMAND} has no "
                  f"power over them, so they could not be switched back on", file=sys.stderr)
            self.blanked = ()
        elif not wanted:
            self.blanked = ()
        elif not self.outputs.set(False, wanted):
            print(f"sleep: {self.outputs.why}", file=sys.stderr)
            self.blanked = ()
        else:
            self.blanked = tuple(wanted)
        self.turn_the_light_down()
        # Back to the mosque while nobody can see it happen, so whoever wakes the mat is met by
        # the main menu rather than by wherever the last person left it. The mat gets picked up
        # by whoever is praying next, and a screen left open in the middle of someone else's
        # Settings is no way to greet them. Doing it now rather than on the way back means the
        # panels come up already showing the right thing.
        self.go_home()
        if self.side is not None:
            self.side.show_idle()
        # After go_home, because showing the mosque is what starts the sky animating.
        self.let_the_picture_rest(True)
        if hasattr(self, "clock"):
            self.clock.stop()
        for sky in self.every_sky():
            sky.flutter.stop()
        self.put_the_pages_away(True)
        self.sleep_log.begin(self.battery.now)
        self.radios.look()

    def put_the_pages_away(self, away: bool) -> None:
        """Under the black sheet both screens' pages are hidden, and not only covered. A page that is covered goes on
        being shown as far as it knows: until January 2027 the home page's film and the menu's turned all night long, which was
        two thirds of the work of a mat that is awake. Everything here that moves stops when it is hidden."""
        self.stack.setVisible(not away)
        if self.side is not None:
            self.side.stack.setVisible(not away)

    def wake(self) -> None:
        """Screens back on, at the front door.

        It used to come back wherever it had been left, which after a night asleep is a screen
        somebody opened yesterday. The front door is where the mat starts, so it is where it
        starts again -- except when a prayer is what woke it, and the call takes it home itself.
        """
        if not self.asleep:
            return
        self.asleep = False
        self.sleep_log.end()
        self.radios.look()
        self.put_the_pages_away(False)
        self.let_the_picture_rest(False)
        # THE LIGHT COMES ON AT THE START OF THE WAKE, NOT AT THE END OF IT, and this is a
        # deliberate departure from the brief, which asks for the displays to be restored first.
        #
        # The reason is the fault this mat actually has. Harry's main display sometimes refuses
        # to come back, and the wake below says so in the log and carries on. Lighting the LED
        # only after a successful wake would mean that exactly when the mat fails, the light is
        # dark and the screens are dark -- indistinguishable from a mat that is switched off,
        # which is the reading that has twice led to pulling the plug. On at the start, that
        # same failure reads as "the Pi is alive, the screen did not return", which is the one
        # thing the light can tell somebody that nothing else on the mat can.
        #
        # It costs one pinctrl call -- a few milliseconds -- ahead of the displays, which is
        # not a delay in the sense the brief warns about. Harry has this written down and can
        # have it the other way round for a line.
        self.show_whether_the_mat_is_awake(True)
        self.come_back()
        if self.blanked:
            main, slow = self.settings.main_output, self.main_is_off
            if not self.outputs.set(True, self.blanked):
                print(f"wake: {self.outputs.why}", file=sys.stderr)
            # AND BY NAME, because the wildcard is not enough. An output that came back disabled
            # rather than blanked needs enabling, which is a different protocol -- see
            # power.Layout. This is idempotent: enabling a screen that is already on does
            # nothing, so it is not worth asking first. BUT FOR A MAIN SCREEN THE PI HAS KEPT: it was
            # never disabled, and laying out a screen that is just waking is one more thing for it to miss.
            kept = slow and self.kept_when_dark(main) and not self.outputs.cannot_bring_back((main,))
            if not self.layout.switch_on(tuple(n for n in self.blanked if not (kept and n == main))):
                print(f"wake: {self.layout.why}", file=sys.stderr)
            # THEN CHECK, and say so if a screen is still gone. Tonight's fault was invisible
            # for exactly as long as it was: the app had no way of noticing it had failed, so
            # the only report was a dark mat and somebody reaching for the power. A line in the
            # log is what a photograph of a terminal can show.
            lost = self.outputs.cannot_bring_back(self.blanked)
            if lost:
                print(f"wake: {', '.join(lost)} did not come back. Re-apply the display layout "
                      f"(display-setup.sh on this mat, or wlr-randr --output <name> --on).",
                      file=sys.stderr)
            self.blanked = ()
            if slow:
                self.when_the_main_screen_is_up(self.once_the_main_screen_is_up)
        if getattr(self, "welcome", None) is not None and not self.playing:
            self.stack.setCurrentWidget(self.welcome)
        if hasattr(self, "clock"):
            self.clock.start()
        for sky in self.every_sky():
            if sky.isVisible():
                getattr(sky, "live", sky.flutter.start)()
        self.tick()          # the time and the prayer due have moved on while it slept
        self.stir()          # picked up: start the going-to-sleep clock from the top

    def shutdown(self) -> None:
        """Detach from the application before it closes (avoids a crash on exit with PyQt6)."""
        self.stop_waiting_for_the_screen()
        self.family.sign_out()              # the last few minutes of somebody's time, on to the card
        self.sleep_log.end()
        # The light goes out with the app, because an app that is not running is not awake.
        # BEST EFFORT AND NOT THE ONLY GUARD: this runs on a clean close and on an unhandled
        # exception, and not on a kill, an OOM or a pulled plug. run.sh carries a trap on
        # TERM, INT and EXIT for those, and lights it again before each start -- so a crash the
        # guard restarts comes back lit even though nothing here ran.
        self.battery.stop()
        self.heat.stop()
        self.radios.finish()
        self.show_whether_the_mat_is_awake(False)
        # Never leave the screens dark for the next thing that runs: the app owns their power
        # while it is up, so it has to hand them back before it goes.
        if self.asleep:
            # The wildcard here on purpose, unlike wake(): this is the app handing the screens
            # back to whatever runs next, and it has no business leaving any output dark for a
            # desktop it is not going to be around to see.
            self.outputs.set(True)
            if self.blanked:        # and by name, for the reason wake() does it
                self.layout.switch_on(self.blanked)
            if self.backlight.available and not self.main_is_off:       # one that was off was never turned down
                self.backlight.set(self.settings.brightness)
                self.backlight.settle(5.0)   # a monitor left at zero is the next person's mat
            self.asleep = False
            self.put_the_pages_away(False)
            self.blanked = ()
        for timer in ("muezzin", "call_watch", "idle", "ring_timer", "pin_watch", "newer_timer", "newer_listen"):
            if hasattr(self, timer):
                getattr(self, timer).stop()
        # And the recitation's own clock. It ticks twenty times a second and repaints the page
        # each time, so a window that has been closed but not yet collected would go on drawing
        # a surah nobody is looking at.
        if hasattr(self, "reader") and self.reader.reciting:
            self.reader.stop_reciting()
        self.hush_passages()
        self.call.stop()
        self.stop_audio()
        # The ten-second clock has to be stopped, not just left to be collected. It calls
        # apply_theme, which sets the light-or-dark palette for the whole app, so a window that
        # has been shut down but not yet deleted could still reach out and change the colours
        # under a window that is live. One window at a time is the normal case and never saw it;
        # the tests run several in turn and saw it now and then.
        if hasattr(self, "clock"):
            self.clock.stop()
        if self.veil.running:
            self.veil.stop()
        self.rooms.looking.stop()
        self.rooms.stop_moving()
        # An nmcli errand can still be out when the window goes. It holds a signal into this
        # window, so it is waited for rather than left to land on something that has gone.
        errand = getattr(self, "wifi_errand", None)
        if errand is not None:
            errand.wait(5000)
        # The same for Bluetooth, which has two: the one that paints the circle in Settings, and
        # the screen's own, which can be ten seconds into a scan when somebody closes the lid.
        errand = getattr(self, "bt_errand", None)
        if errand is not None:
            errand.wait(5000)
        screen = getattr(self, "bt_screen", None)
        if screen is not None:
            screen.shutdown()
        if self.side is not None:
            self.side.close_screens()
            self.side.close()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    # Helpers

    def px(self, n: float) -> int:
        return max(1, int(n * self.s))

    def redraw_the_pins(self) -> None:
        """Every strip's map pin, in the theme's blue and at the size its own name is written."""
        self.banner_pins = [p for p in getattr(self, "banner_pins", ()) if not sip_deleted(p)]
        for pin in self.banner_pins:
            self.draw_the_pin(pin, pin.tall)

    def draw_the_pin(self, pin: QtWidgets.QLabel, tall: int) -> None:
        pin.tall = tall
        pin.setPixmap(trim_sides(map_pin(tall, QtGui.QColor(theme.place_blue()))))

    #: The 7in panel these sizes were drawn against: 600 x 1024, stood upright.
    SIDE_TALL = 1024

    #: The most of a screen's height the banner will take as slack. Above this the screen is
    #: not "a 16:9 picture with a strip on top of it" at all and the floor is what it gets.
    #: See banner_height, which had no ceiling at all in 2.00.
    BANNER_SLACK_SHARE = 1 / 6

    def side_px(self, n: float) -> int:
        """px() for the 7in panel, which is a different screen with a different height.

        WHY THIS EXISTS. px() scales by self.s, which is the MAIN screen's height over 1080 --
        and every widget on the 7in was built with it. On a mat whose main screen is 1920x1200
        and whose panel is 1080x1920 that gives px(72) = 80 px for a button, which is 4.2% of
        the panel's height. The same button is 7% of the height at the size these panels were
        designed and rendered at, so every control on the small screen came out about half the
        size it should be: Harry photographed it and the option boxes were a thin strip along
        the bottom while the picture took the rest.

        It was not a styling mistake. It was measuring one screen in another screen's pixels,
        and it only showed up when the panel stopped being the same shape as the main display.

        Falls back to the main scale until the side window exists, so nothing asking during
        construction gets a nonsense size.
        """
        return max(1, int(n * (self.side_s or self.s)))

    #: What fill_screen shows a window at before asking the desktop to make it full screen.
    #: A height at or under this is that placeholder and not the panel. See main.fill_screen.
    SIDE_PLACEHOLDER = 480

    def measure_the_side_screen(self, screen=None) -> None:
        """Work out the 7in panel's scale. The named output first, then the window.

        2.00 ASKED THE WINDOW, AND ASKED IT TOO EARLY. fill_screen shows the window at 640x480
        and then asks the desktop to make it full screen; under Wayland that is a request the
        compositor grants when it gets round to it, and main.py asked for the height on the
        line after. The height at that instant was the placeholder, so the scale came out at
        the 0.5 floor -- and 2.00 made the panel SMALLER than 1.99, which is the opposite of
        what it was for and what Harry photographed.

        The tests did not catch it because every one of them hands the window a size before
        measuring. None of them went through fill_screen, so none of them could see the race:
        the measurement that produced the value was not the path the mat takes.

        Two things fix it between them. Where --side-output named a real output, that output's
        geometry is settled at start-up and cannot race, so it is asked first. And nothing here
        may leave the panel smaller than 1.99 had it: a height that is only the placeholder
        leaves the scale at 1.0, which is exactly what 1.99 used, and SideWindow.resizeEvent
        measures again the moment the window is really sized.
        """
        if self.side is None:
            self.side_s = 1.0
            return
        tall = screen.geometry().height() if screen is not None else 0
        if not tall:
            tall = self.side.height()
            if tall <= self.SIDE_PLACEHOLDER:
                self.side_s = 1.0
                return
        self.side_s = max(0.5, tall / self.SIDE_TALL) if tall else 1.0

    def banner_height(self) -> int:
        """How tall the strip across the top is.

        A method rather than a number other files reach in for, because the call box sits
        under it and call.py importing from here would close a circle -- ui imports call.

        IT ABSORBS WHATEVER THE PICTURES DO NOT WANT. Every full-screen drawing on this mat is
        16:9, because that is the shape screens were when they were drawn. Harry's main display
        is 1920x1200, which is 16:10 -- and 1200 is exactly 1080 plus 120. So a 16:10 screen is
        a 16:9 picture with a banner on top of it, and the banner may as well be the 120 rather
        than the pictures being stretched into the gap.

        What that was costing before: the maze and the Pillar Match board are drawn into the
        whole widget rect, so they were stretched 4.4% taller than drawn -- coherently, since
        the maze maps its cells onto the same rect, but 4.4% off square. The prayer-day scenes
        and the jigsaw centre-crop instead, so they lost about 41 px off each side. At 1:1 both
        stop happening and the maze's cell mapping becomes exact.

        The floor is what the banner has always been, so nothing shrinks. On a 1920x1080 screen
        the remainder is zero and this returns the old height unchanged; on the 1024x600 panel a
        16:9 picture leaves 24 px, which is less than the floor, so again nothing changes. The
        taller banner happens only where the screen is actually taller than the artwork, which
        is the one case it was wanted for.

        AND THERE IS A CEILING, which 2.00 did not have. "Take the slack" is only sane while
        the slack is a believable banner. The upright 7in panel is 1080x1920, where a 16:9
        picture leaves 1312 px over -- so a window that landed on the panel got a banner taking
        68% of the screen with everything else crushed underneath it, and a 4:3 monitor got
        25%. The mat does put windows on the wrong screen sometimes, which is exactly when the
        app should look ordinary rather than broken, so past BANNER_SLACK_SHARE of the height
        the premise is wrong and the floor is what it gets.
        """
        wide, tall = self.width(), self.height()
        spare = tall - round(wide * 9 / 16) if wide and tall else 0
        if spare > tall * self.BANNER_SLACK_SHARE:
            spare = 0
        return max(self.px(BANNER_TALL), spare)

    @property
    def pack(self) -> LanguagePack:
        return self.packs.get(self.settings.lang, self.english)

    @property
    def school(self):
        return self.content.schools.get(self.settings.school) or next(iter(self.content.schools.values()))

    def t(self, key: str, **args) -> str:
        return self.pack.t(key, self.english, **args)

    def persist(self) -> None:
        if self.save_settings:
            self.settings.save()

    def rebuild(self) -> None:
        """(Re)creates every screen, e.g. after a language change."""
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self.about_page = None          # it was in the stack, so it has just gone too
        self.family.page = self.family.sheet = None
        self.times_page = None
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.pack.rtl else Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(self.stylesheet())
        self.day_words = day_words(self.assets, self.settings.lang)
        self.home = self.build_home()
        self.welcome = self.build_welcome()
        self.look_at_the_day()
        self.pick = QtWidgets.QWidget()
        self.player = self.build_player()
        self.settings_screen = self.build_settings()
        self.timing_screen = self.build_timing()
        self.corner_screen = self.build_corner()
        # LEAVING THE QUR'AN STOPS THE RECITATION, wherever you leave it from.
        #
        # `[mat]` Harry, 4 December 2026: "when Quran is playing and you exit the screen, the
        # recitation continues, it should stop."
        #
        # It did not, because nothing was watching. stop_reciting() was called from exactly
        # one place -- open(), when a DIFFERENT surah is opened -- so every other way out left
        # it playing: the back button, the home button, a corner, a prayer starting.
        #
        # Hooked to the stack rather than to the fourteen places that change it. A screen is
        # left when it stops being the current one, and that is one fact in one place; adding
        # a line to fourteen call sites would mean the fifteenth is already written wrong.
        self.corner_screen.currentChanged.connect(self.corner_screen_changed)
        self.stack.currentChanged.connect(lambda _i: self.corner_screen_changed())
        # The same banner as the front door, above the whole Knowledge Corner -- the surah
        # list, a surah open, the du'as and the kalima -- so wherever you are on the mat you
        # can see where you are, what is next, and how loud it is.
        self.corner_page = QtWidgets.QWidget()
        corner_lay = QtWidgets.QVBoxLayout(self.corner_page)
        corner_lay.setContentsMargins(0, 0, 0, 0)
        corner_lay.setSpacing(0)
        self.corner_banner = self.make_banner(gear=True, home=True)
        corner_lay.addWidget(self.corner_banner)
        corner_lay.addWidget(self.corner_screen, 1)
        screens = [self.home, self.pick, self.player, self.settings_screen, self.timing_screen,
                   self.corner_page]
        if self.welcome is not None:
            screens.insert(0, self.welcome)
        if QIBLA:
            self.compass_screen = CompassScreen(self, self.facing)
            self.compass_screen.done.connect(self.qibla_done)
            screens.append(self.compass_screen)
        elif hasattr(self, "compass_screen"):
            del self.compass_screen
        for w in screens:
            self.stack.addWidget(w)
        # The front door the mat opens on, if there is one drawn. Everything else -- the way
        # back from a sub screen, waking up, a prayer falling due -- still goes to the mosque
        # with the five arches, because that is the screen the mat is for.
        self.stack.setCurrentWidget(self.welcome if self.welcome is not None else self.home)
        # The monitor is a thing in the world and keeps whatever it was last told, including by
        # somebody else. Say it again at startup so the setting and the screen agree.
        self.apply_brightness()

    def colours(self) -> SimpleNamespace:
        """The stylesheet's colours for the theme in use. By day they are the app's own black
        on white; after dark, white on black, with the blue lifted so it reads on black."""
        if theme.is_night():
            # The coloured theme on black: `paper` is transparent here too, and what shows
            # through it is the black that parchment.paint gives at night.
            return SimpleNamespace(paper="transparent", ink="#F1E2C6", strong="#FFF3DC",
                                   line="#6B5B45", lapis="#7FC4BD", stone="#BFAE92",
                                   pale="#1B2A28", chip="#1D4541", hint="#BFAE92",
                                   source="#A8987E", divider="#5A4E3E", pressed="#332A20",
                                   highlight=theme.palette().highlight)
        if theme.is_colour():
            # THE PARCHMENT (3.09). `paper` is TRANSPARENT here, so the parchment the window
            # paints (parchment.py) shows through every page; it is the one place the word
            # does not mean a colour. Dark ink #20463F for the words, gold-brown for rules,
            # teal for headings and terracotta for the word being recited.
            return SimpleNamespace(paper="transparent", ink="#20463F", strong="#20463F",
                                   line="#986C28", lapis="#266864", stone="#46635C",
                                   pale="#EFE4C6", chip="#20463F", hint="#3D5A54",
                                   source="#46635C", divider="#B9A97F", pressed="#E9DDBF",
                                   highlight=theme.palette().highlight)
        if theme.is_dark():
            return SimpleNamespace(paper="black", ink="#F2F2F2", strong="white", line="#3A3D40",
                                   lapis="#8FB1F0", stone="#A7AEB4", pale="#1F2A40",
                                   chip="#262626", hint="#BBBBBB", source="#AAAAAA",
                                   divider="#444444", pressed="#333333",
                                   # the word being recited, taken from the theme rather than
                                   # written again here, so the two can never disagree
                                   highlight=theme.palette().highlight)
        return SimpleNamespace(paper="white", ink=INK, strong="black", line=LINE, lapis=LAPIS,
                               stone=STONE, pale="#E8ECF5", chip="black", hint="#444",
                               source="#555", divider="#CCCCCC", pressed="#DDDDDD",
                               highlight=theme.palette().highlight)

    def pack_face(self) -> str:
        """The face the menus are written in.

        Worked out from the pack's own words, so a language whose script the Pi has not got
        (Chinese, Hindi) gets the bundled face instead of a screenful of empty boxes. Remembered
        per language, because the stylesheet is rebuilt on every resize.
        """
        lang = self.pack.lang
        if lang not in self.faces:
            self.faces[lang] = Fonts.for_text("".join(self.pack.ui.values()))
        return self.faces[lang]

    def stylesheet(self) -> str:
        px = self.px
        c = self.colours()
        # The scroll bars' width, which is the house's -- see home_side. Remembered so a
        # resize can tell whether it has to restyle for them.
        # NEVER THINNER THAN IT WAS, which the first version of this missed: on a 1920x1080
        # screen the house is 70px, under the 84 the lists already had, so "the house's width"
        # made them thinner -- the full suite caught it. Harry asked for "slightly thicker,
        # same width as the red box"; on his 1920x1200 mat the house is 118, so this is the
        # house's width there and the old 84 wherever the house is smaller.
        self.styled_for_side = self.home_side()
        # How much bigger the surah list's words are drawn, which depends on how many columns
        # it is laid out in. Read from the setting rather than from the list itself, because
        # this is built before the list exists and again every time the theme changes.
        grew = COLUMN_TEXT.get(getattr(self.settings, "surah_columns", 3), 1.0)
        # THE STRIP ACROSS THE TOP IS THE MAT'S OWN THEME. Black with white lettering while the
        # mat is dark, white with black while it is light. 2.06 had it the other way round on
        # purpose and 2.07 puts it back, so this name no longer means anything clever: it is
        # the current palette, and it stays spelled out here because everything on the strip --
        # the place name, the prayer whose time it is, the slider, the borders -- is written
        # against `strip` rather than `c`, and all of it has to move together if it ever moves
        # again.
        strip = theme.palette()
        # The strip is see-through on the parchment (3.09); everywhere else it is the paper.
        strip_paper = "transparent" if strip.colour else strip.paper
        # How large the words on the Settings page are set. Named, and in one place, because
        # they were raised together in 1.83 and have to be judged together: the page either
        # fits a 1920x1080 monitor in all seven languages or it does not, and raising any one
        # of these is what spends the margin. Chinese is the language that decides -- CJK
        # glyphs carry more line height than Latin at the same size, so English has room to
        # spare at the size Chinese can just afford. The test that measures all seven is what
        # these numbers were chosen against; raise one and it will say so.
        head, hint, value = px(SET_HEAD), px(SET_HINT), px(SET_VALUE)
        pick, pick_tall = px(SET_PICKER), px(SET_PICKER_TALL)
        row_tall, row_text = px(SET_PICKER_ROW), px(SET_PICKER_ROW_TEXT)
        # 3.14. The open list of a picker. In the colour theme the options were dark teal on a grey
        # ground and barely readable (Harry, 20 December 2026: "grey is fine but white instead of
        # teal"): the grey stays, the words are white, and the row being chosen goes darker.
        # Light and dark are as they were.
        if theme.is_colour():
            open_ground, open_ink, open_chosen = "#6B6F6E", "#FFFFFF", "#3E4443"
        else:
            open_ground, open_ink, open_chosen = c.paper, c.strong, c.pale
        choice, knob, knob_round = px(SET_CHOICE), px(SET_KNOB), px(SET_KNOB // 2 + 3)
        pill_text, pill_pad = px(SET_PILL), px(SET_PILL_PAD)
        # URDU ON A GAME'S PANEL NEEDS A FACE THAT JOINS ITS LETTERS (3.25). A rule here rather
        # than setFont on each label, because the family named on QWidget below beats setFont.
        # The panels only: the Arabic face is taller, and everywhere makes Settings scroll.
        joins = ""
        if self.pack.lang == "ur":
            panels = ("buildTheSalaah", "journeyJigsaw", "lightLetters", "mosqueMaze", "pillarMatch",
                      "prayerDay", "qiblaQuest", "starRally")
            joins = (", ".join(f"QWidget#{n}Companion QLabel, QWidget#{n}Companion QPushButton"
                              for n in panels)
                     + f" {{ font-family:'{Fonts.arabic('noto')}'; }}")
        return f"""
            QWidget {{ background:{c.paper}; color:{c.ink}; font-size:{px(24)}px;
                       font-family:'{self.pack_face()}'; }}
            {joins}
            QPushButton#big {{ background:{c.paper}; border:{px(2)}px solid {c.line}; border-radius:{px(18)}px; }}
            QPushButton#big:pressed {{ background:{c.pale}; border-color:{c.lapis}; }}
            QPushButton#link {{ background:transparent; border:none; color:{c.lapis}; font-size:{px(28)}px;
                                padding:{px(14)}px {px(20)}px; }}
            QPushButton#pill {{ background:{c.paper}; border:{px(2)}px solid {c.line}; border-radius:{px(14)}px;
                                font-size:{px(28)}px; padding:{px(14)}px {px(28)}px; min-width:{px(80)}px; }}
            QPushButton#pill:checked {{ border-color:{c.lapis}; color:{c.lapis}; background:{c.pale}; }}
            QPushButton#primary {{ background:{LAPIS}; color:white; border:none; border-radius:0px;
                                   font-size:{px(34)}px; padding:{px(18)}px {px(48)}px; }}
            QLabel#gameWhere {{ font-size:{px(26)}px; color:{c.stone};
                                letter-spacing:{px(2)}px; }}
            QLabel#gameQuestion {{ font-size:{px(48)}px; font-weight:bold; color:{c.strong}; }}
            QLabel#gameSaid {{ font-size:{px(30)}px; color:{c.hint}; }}
            QLabel#bigTitle {{ color:{c.ink}; }}
            QLabel#bigDetail {{ color:{c.stone}; }}
            QLabel#h1 {{ font-size:{px(64)}px; font-weight:bold; }}
            QLabel#wifiName {{ font-size:{px(30)}px; font-weight:bold; color:{c.strong}; }}
            QLabel#wifiLock {{ font-size:{px(26)}px; color:{c.stone}; }}
            QLabel#wifiField {{ font-size:{px(38)}px; color:{c.strong}; letter-spacing:{px(3)}px;
                                border:{px(3)}px solid {c.line}; border-radius:{px(10)}px;
                                padding:{px(8)}px {px(16)}px; }}
            QLabel#wifiTrouble {{ font-size:{px(24)}px; color:{BRICK}; }}
            QPushButton#key {{ background:{c.paper}; color:{c.strong};
                               border:{px(2)}px solid {c.line}; border-radius:{px(10)}px;
                               font-size:{px(32)}px; font-weight:bold; }}
            QPushButton#key:pressed {{ background:{c.pale}; border-color:{c.lapis}; }}
            QPushButton#keyShift {{ background:{c.pale}; color:{c.lapis};
                                    border:{px(3)}px solid {c.lapis}; border-radius:{px(10)}px;
                                    font-size:{px(32)}px; font-weight:bold; }}
            QPushButton#keyDone {{ background:{LAPIS}; color:white; border:none;
                                   border-radius:0px; font-size:{px(32)}px;
                                   font-weight:bold; }}
            /* The du'a and hadith boards' heading (3.19): the kalima page's ring, on the page. */
            QLabel#boardHead {{ font-size:{px(30)}px; font-weight:bold; color:{c.strong};
                                background:transparent;
                                border:{px(2)}px solid {c.ink}; border-radius:{px(10)}px;
                                padding:{px(6)}px {px(16)}px; }}
            QLabel#namePlate {{ background:white; color:black; font-size:{px(52)}px;
                              font-weight:bold; padding:{px(14)}px {px(48)}px; }}
            /* The same plate as a frame, for the prayer names, which need two fonts on it:
               the name in the app's lettering and the same name in Arabic. */
            QFrame#namePlate {{ background:white; }}
            QLabel#plateWord {{ background:transparent; color:black; font-size:{px(52)}px;
                                font-weight:bold; }}
            QLabel#plateArabic {{ background:transparent; color:black;
                                  font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                  font-size:{px(52)}px; font-weight:bold; }}
            QFrame#worldRail {{ background:{c.line}; border:none; }}
            QLabel#worldTallyHead {{ font-size:{px(34)}px; font-weight:bold; color:{c.ink}; }}
            QLabel#worldTally {{ font-size:{px(120)}px; font-weight:bold; color:{theme.palette().green}; }}
            QLabel#worldWho {{ font-size:{px(34)}px; color:{c.ink}; }}
            QFrame#duaCard {{ background:{c.paper}; border:{px(2)}px solid {c.line};
                              border-radius:{px(10)}px; }}
            QLabel#duaCardName {{ font-size:{px(38)}px; font-weight:bold; color:{c.strong};
                                  border:none; }}
            QLabel#duaCardArabic {{ font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                    font-size:{px(66)}px; color:{c.strong}; border:none; }}
            QLabel#duaCardSaid {{ font-size:{px(28)}px; color:{c.stone};
                                  font-style:italic; border:none; }}
            QLabel#duaCardMeaning {{ font-size:{px(32)}px; color:{c.ink}; border:none; }}
            QToolButton#duaPlay {{ background:transparent; border:none; }}
            QToolButton#duaPlay:pressed {{ background:{c.pressed};
                                           border-radius:{px(8)}px; }}
            QLabel#h2 {{ font-size:{px(30)}px; color:{c.lapis}; font-weight:bold; }}
            QLabel#sub {{ font-size:{px(28)}px; color:{c.stone}; }}
            QLabel#note {{ font-size:{px(22)}px; color:{c.stone}; }}
            QWidget#settingsRoot {{ background:{c.paper}; }}
            QWidget#settingsRoot QLabel, QWidget#settingsRoot QRadioButton {{ background:{c.paper}; }}
            QScrollArea#settingsScroll {{ background:{c.paper}; border:none; }}
            QScrollArea#settingsScroll > QWidget > QWidget {{ background:{c.paper}; }}
            QScrollArea#sourcesScroll {{ background:{c.paper}; border:none; }}
            QScrollArea#sourcesScroll > QWidget > QWidget {{ background:{c.paper}; }}
            /* No scrollbar anywhere since 2.98: every page that scrolls is scrolled with a finger
               (touchscroll.py), and the bars are switched off there. */
            /* Settings is set larger since 1.83. Harry: "increase font sizes to take
               advantage of extra room now" -- the room being what the cog, the school picker
               and the recitation note gave back. The rise is close to the same proportion on
               every part of the page, so the hierarchy is unchanged, and it is sized to the
               language that needs the most height rather than to English: see the test that
               measures all seven. */
            QLabel#settingHead {{ font-size:{head}px; font-weight:bold; color:{c.strong}; }}
            QLabel#settingHint {{ font-size:{hint}px; color:{c.hint}; }}
            QLabel#settingValue {{ font-size:{value}px; font-weight:bold; color:{c.strong}; }}
            QLabel#settingVersion {{ font-size:{hint}px; color:{c.hint}; }}
            QLabel#sourceWhat {{ font-size:{value}px; font-weight:bold; color:{c.strong}; }}
            QLabel#sourceWho {{ font-size:{value}px; color:{c.strong}; }}
            QLabel#sourceNote {{ font-size:{hint}px; color:{c.hint}; }}
            QComboBox#picker {{ background:{c.paper}; color:{c.strong}; font-size:{pick}px;
                                 border:{px(3)}px solid {c.strong}; border-radius:{px(10)}px;
                                 padding:{px(8)}px {px(16)}px; min-height:{pick_tall}px; }}
            QComboBox#picker::drop-down {{ width:{px(46)}px; border:none; }}
            QComboBox#picker::down-arrow {{ image:none; border:none; }}
            QComboBox#picker QAbstractItemView {{ background:{open_ground}; color:{open_ink};
                                                  font-size:{row_text}px;
                                                  border:{px(3)}px solid {c.strong};
                                                  selection-background-color:{open_chosen};
                                                  selection-color:{open_ink}; }}
            QComboBox#picker QAbstractItemView::item {{ min-height:{row_tall}px;
                                                        padding:0 {px(16)}px; }}
            QRadioButton#choice {{ font-size:{choice}px; font-weight:bold; color:{c.strong};
                                   spacing:{px(14)}px; padding:{px(6)}px 0; }}
            QRadioButton#choice::indicator {{ width:{knob}px; height:{knob}px;
                                              border:{px(SET_KNOB_EDGE)}px solid {c.strong};
                                              border-radius:{knob_round}px; background:{c.paper}; }}
            QRadioButton#choice::indicator:checked {{ background:{c.strong}; }}
            /* The four boxes in the two-column block. #pill is worn on the Wi-Fi, Bluetooth,
               radio and place screens too, and those have their own room to answer for, so the
               larger size is scoped to this page rather than applied to every pill on the
               mat. */
            /* AND THE DROP-DOWNS' BORDER, 3.26: "i want them to be all the same as the drop
               down option border". The padding gives back what the thicker line takes. */
            QWidget#settingsRoot QPushButton#pill {{ font-size:{pill_text}px;
                                                     border:{px(3)}px solid {c.strong};
                                                     border-radius:{px(10)}px;
                                                     padding:{max(0, pill_pad - px(1))}px {px(30)}px; }}
            /* Normal and Saver on the Battery page: square, and bigger lettered (3.64). */
            QWidget#settingsRoot QPushButton#pill[square="true"] {{ font-size:{px(38)}px; padding:0px;
                                                                    min-width:0px; }}
            QWidget#settingsRoot QPushButton#pill[paired="true"] {{ padding-left:{px(6)}px;
                                                                    padding-right:{px(6)}px; }}
            /* The juz button shares a line with a switch, so it is no taller than the switch
               (3.38): a full pill there made the Chinese page scroll. */
            QWidget#settingsRoot QPushButton#pill[five="true"] {{ padding-top:{px(SET_FIVE_PAD)}px;
                padding-bottom:{px(SET_FIVE_PAD)}px; }}
            QWidget#settingsRoot QPushButton#pill[slim="true"] {{ padding-top:0px;
                                                                  padding-bottom:0px; }}
            /* Square, and no side padding: the width is set in make_banner to match its own
               height, and padding would fight that. Its red and white are deliberately NOT
               the strip's -- it is the one thing on the banner you press, and red is what
               everything pressable on this mat is.
               NO FONT SIZE SINCE 2.26: it carries a drawn house and no words, and a rule for
               lettering that is not there is a rule the next reader has to work out is idle. */
            QPushButton#mainScreen {{ background:{BRICK}; color:white; border:none;
                                      border-radius:0px; padding:0; }}
            QPushButton#mainScreen:pressed {{ background:#8E342C; }}
            QPushButton#powerKey {{ background:{BRICK}; color:white; border:none;
                                    border-radius:0px; padding:0; }}
            QPushButton#powerKey:pressed {{ background:#8E342C; }}
            /* The speaker at the other end of the strip, and deliberately the same rule as
               the house: the two are a pair of red squares bookending the row, and a second
               set of numbers for the second one is how they stop matching. */
            QPushButton#volumeKey {{ background:{BRICK}; color:white; border:none;
                                     border-radius:0px; padding:0; }}
            QPushButton#volumeKey:pressed {{ background:#8E342C; }}
            /* The slider that drops out of it. Painted in the strip's own colours rather than
               the page's, because it belongs to the strip it hangs from and lands over a page
               that may be any of the three themes. */
            QWidget#volumePopup {{ background:{strip.paper}; border:{px(2)}px solid {strip.line};
                                   border-radius:{px(10)}px; }}
            /* AND AGAIN, SCOPED TO THE PRAYER STRIP, because the rule above loses to it.
               Qt follows CSS specificity: `QWidget#bar QPushButton` is one id and two types,
               `QPushButton#mainScreen` is one id and one type, so the strip's own catch-all
               -- which makes every button on it transparent -- wins. The house arrived on
               that strip at 2.40 and came out as a bare white outline on black while the
               same button on every other strip was a red square. Written out rather than
               folded into the rule above: the catch-all is doing a real job for the other
               buttons on that bar, and the fix is to say this one is not one of them. */
            QWidget#bar QPushButton#mainScreen {{ background:{BRICK}; color:white; border:none;
                                                  border-radius:0px; padding:0; }}
            QWidget#bar QPushButton#mainScreen:pressed {{ background:#8E342C; }}
            /* The speaker, for exactly the reason above, now that 2.52 has put it on this
               strip too. Rendered without this it is a white speaker on black beside a red
               house -- the same mismatch the house itself had for a release. */
            QWidget#bar QPushButton#volumeKey {{ background:{BRICK}; color:white; border:none;
                                                 border-radius:0px; padding:0; }}
            QWidget#bar QPushButton#volumeKey:pressed {{ background:#8E342C; }}
            QPushButton#backButton {{ background:{BRICK}; color:white; border:none;
                                      border-radius:0px; font-size:{px(28)}px;
                                      font-weight:bold; padding:{px(12)}px {px(30)}px; }}
            QPushButton#backButton:pressed {{ background:#8E342C; }}
            /* The way OUT of the Wi-Fi and Bluetooth screens, matched to the Update button
               on the Settings page it came from. Harry, 3 December 2026: "in the wifi, audio
               page, make Back button the same size as the update button."

               ITS OWN NAME RATHER THAN CHANGING #backButton, because that style is also worn
               by the "Menu" button on the radio screen, which sits in a crowded header and
               was not asked about. Three sizes of Back in one app is not elegant and it is
               honest: these two are the pair that face an Update button, and the others were
               not part of the request. Measured against #updateButton below -- same type
               size, same padding, same corner, same 110 floor. */
            QPushButton#wayOut {{ background:{BRICK}; color:white; border:none;
                                  font-size:{px(32)}px; font-weight:bold;
                                  padding:{px(13)}px {px(43)}px;
                                  border-radius:0px;
                                  min-height:{px(110)}px; min-width:{px(110)}px; }}
            QPushButton#wayOut:pressed {{ background:#8E342C; }}
            /* SEARCH AGAIN, since 2.76: Back's type size and floor in the mat's blue, with a narrow
               side padding and almost none above and below, because its words go over two lines and must
               fit inside Back's height; match_size() widens it to
               Back's width (or its own, if the words need more). Harry's words. */
            QPushButton#wayOutBlue {{ background:{LAPIS}; color:white; border:none;
                                      font-size:{px(32)}px; font-weight:bold;
                                      padding:{px(2)}px {px(14)}px;
                                      border-radius:0px;
                                      min-height:{px(110)}px; min-width:{px(110)}px; }}
            QPushButton#wayOutBlue:pressed {{ background:#1C3768; }}
            QPushButton#wayOutBlue:disabled {{ background:#8B97B5; color:white; }}
            /* The same rectangle in the mat's blue, for the button that does the thing rather
               than leaving: Set Location. 2.74. Its words go over two lines and a size down
               so they fit a box the width of UPDATE -- Harry asked for exactly that. */
            QPushButton#wayOutPrimary {{ background:{LAPIS}; color:white; border:none;
                                         font-size:{px(26)}px; font-weight:bold;
                                         padding:{px(8)}px {px(20)}px;
                                         border-radius:0px;
                                         min-height:{px(110)}px; min-width:{px(110)}px; }}
            QPushButton#wayOutPrimary:pressed {{ background:#1C3768; }}
            /* A station on the radio list. A row rather than a tile: these are names with a
               line under them saying what they carry, so the screen scrolls like the surah
               list rather than trying to be a grid. Checked is the one playing -- the same
               red the mat uses for the thing happening now. The name is kept from the shelf
               this replaced, because it is the same row and renaming it would churn every
               screenshot and test for nothing. */
            QPushButton#nasheedRow {{ background:{c.paper}; color:{c.strong}; text-align:left;
                                      border:{px(2)}px solid {c.line}; border-radius:{px(10)}px;
                                      font-size:{px(30)}px; padding:{px(20)}px {px(26)}px; }}
            QPushButton#nasheedRow:pressed {{ background:{c.pressed}; }}
            QPushButton#nasheedRow:checked {{ background:{BRICK}; color:#FFFFFF;
                                              border-color:{BRICK}; font-weight:bold; }}
            /* The same button, given a thumb's worth of height. It is pressed by somebody
               standing over a mat on the floor, and it was 29 pixels tall on the 7" panel --
               a fingernail. Twice that, and a floor under the width as well so that a short
               word cannot shrink it: Chinese has two characters for Back and came out 60 wide
               against 60 tall, which the floor takes to 80. The sizes live here rather than on
               the widget because the scale changes with the window, and it is the stylesheet,
               not the widgets, that gets rebuilt when it does -- a minimum set on the widget
               at build time keeps whatever scale happened to be in force then, which is how
               the first attempt at this came out full size on the 7" screen. */
            QPushButton#bigBack {{ background:{BRICK}; color:white; border:none;
                                   border-radius:0px; font-size:{px(28)}px;
                                   font-weight:bold; padding:{px(12)}px {px(30)}px;
                                   min-height:{px(90)}px; min-width:{px(90)}px; }}
            QPushButton#bigBack:pressed {{ background:#8E342C; }}
            QLabel#prayerNameBig {{ font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                    font-size:{px(64)}px; font-weight:bold; }}
            QWidget#banner {{ background:{strip_paper};
                              border-bottom:{px(BANNER_RULE)}px solid {strip.line}; }}
            QWidget#compassRoot, QWidget#compassRoot QLabel {{ background:{c.paper}; color:{c.strong}; }}
            QLabel#compassTitle {{ font-size:{px(44)}px; font-weight:bold; }}
            QLabel#compassArabic {{ font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                    font-size:{px(52)}px; font-weight:bold; }}
            /* A step bigger again, and square-ish: it sits in the corner of the screen now
               with nothing beside it, where before it was a block on the end of a row. */
            /* A QUARTER BIGGER AGAIN at Harry's asking: "increase update button box & text
               size by 25%". Every number in the rule, so the box grows with the lettering
               rather than the words outgrowing their padding. 26 -> 32, 88 -> 110. */
            QPushButton#updateButton {{ background:{BRICK}; color:white; border:none;
                                        font-size:{px(32)}px; font-weight:bold;
                                        padding:{px(13)}px {px(43)}px;
                                        border-radius:0px;
                                        min-height:{px(110)}px; min-width:{px(110)}px; }}
            QPushButton#updateButton:pressed {{ background:#8E342C; }}
            QPushButton#updateButton:disabled {{ background:#8E342C; color:#E3BDB9; }}
            QWidget#knowledge {{ background:{c.paper}; }}
            QLabel#cornerTitle {{ font-size:{px(40)}px; font-weight:bold; color:{c.strong}; }}
            QAbstractButton#tile {{ background:transparent; border:none; }}
            QWidget#corner, QWidget#surahList, QWidget#reader {{ background:{c.paper}; }}
            QWidget#passageList, QWidget#passageReader {{ background:{c.paper}; }}
            QLabel#passageSaid {{ font-size:{px(26)}px; color:{c.stone};
                                  font-style:italic; }}
            QLabel#passageMeaning {{ font-size:{px(30)}px; color:{c.strong}; }}
            /* The kalima's translation, three times the size where it fits: no font-size here,
               because PassageReader.fit_the_meaning measures and sets it. 2.82. */
            QLabel#kalimaMeaning {{ color:{c.strong}; }}
            QWidget#topicScreen {{ background:{c.paper}; }}
            QLabel#topicHead {{ font-size:{px(52)}px; font-weight:bold; color:{c.strong}; }}
            QLabel#topicRef {{ font-size:{px(24)}px; color:{c.stone}; font-style:italic; }}
            QFrame#topicCell {{ border:{px(2)}px solid {c.stone}; border-radius:{px(10)}px; }}
            QScrollArea {{ background:{c.paper}; }}
            QPushButton#surahRow {{ background:{c.paper}; border:{px(2)}px solid {c.line};
                                    border-radius:{px(12)}px; text-align:left; }}
            QPushButton#surahRow:pressed {{ background:{c.pressed}; border-color:{c.lapis}; }}
            QPushButton#surahRow QLabel {{ background:transparent; }}
            /* The list of surahs is laid out three across, two or one, and the words grow as
               the columns go: fewer columns, more room per row, bigger type. That is the whole
               reason the control exists -- Harry: "not everyone has the same eyesight, this
               will help to what is good for them" -- so the sizes here are multiplied rather
               than the layout merely rearranged. COLUMN_TEXT in reading.py holds the numbers
               and says why they are not simply the ratio of the widths. */
            QLabel#surahNumber {{ font-size:{px(30 * grew)}px; font-weight:bold; color:{c.strong};
                background:transparent; border:{px(NUMBER_LINE * grew)}px solid {c.strong}; }}
            QLabel#surahName {{ font-size:{px(28 * grew)}px; font-weight:bold; color:{c.strong}; }}
            QLabel#surahMeaning {{ font-size:{px(20 * grew)}px; color:{c.stone}; }}
            QLabel#surahArabic {{ font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                  font-size:{px(34 * grew)}px; color:{c.strong}; }}
            /* THE ARABIC SURAH NAMES IN THE QUR'AN LIST, bigger and bolder (3.20). Harry, 21 Dec
               2026: "a little too small, make them just a little bigger & bolder". Only the
               Qur'an's rows, which say so with the property; the du'a and hadith lists share
               the rule above and were not asked about. 34 -> 40, bold. */
            QLabel#surahArabic[quran="true"] {{ font-size:{px(40 * grew)}px; font-weight:bold; }}
            /* A THIN BORDER ROUND THE SURAH'S NAME since 2.74 -- Harry, 9 December 2026:
               "the surah name should have a thin border around it." The ink colour, so it
               turns white with the words after dark; two pixels, the page's thin line. */
            /* The du'a and hadith page's title (3.12): plain words in the theme's ink, no ring. */
            QLabel#passageTitle {{ font-size:{px(34)}px; font-weight:bold; color:{c.strong};
                                   background:transparent; border:none; }}
            QLabel#readerTitle {{ font-size:{px(30)}px; font-weight:bold; color:{c.strong};
                                  border:{px(2)}px solid {c.ink}; border-radius:{px(10)}px;
                                  padding:{px(6)}px {px(16)}px; }}
            /* THE READER'S BACK, the arrows' size and in capitals since 2.74 -- its own name,
               because #backButton is also worn by the radio's Menu, which was not asked about.
               Same red as every other way out. Its size is set in Reader.match_buttons. */
            QPushButton#readerBack {{ background:{BRICK}; color:white; border:none;
                                      border-radius:0px; font-size:{px(28)}px;
                                      font-weight:bold; padding:0 {px(8)}px; }}
            QPushButton#readerBack:pressed {{ background:#8E342C; }}
            /* Whose translation is on the page. Quieter than the surah's name beside it: it is
               there to be read once and then not to compete with the text. */
            QLabel#readerCredit {{ font-size:{px(19)}px; color:{c.hint}; }}
            /* The same metrics as the Back button beside it, so the pair reads as a pair.
               Its width is matched to Back's at runtime too, because "Back" is a different
               length in every language and the glyph is always one character wide. */
            QPushButton#reciteButton {{ background:transparent; border:none;
                                        padding:{px(4)}px; }}
            QPushButton#reciteButton:pressed {{ background:{c.pale};
                                                border-radius:{px(8)}px; }}
            QLabel#sayingVerse {{ font-size:{px(22)}px; color:{c.highlight};
                                  padding-left:{px(8)}px; }}
            QLabel#readerWhere {{ font-size:{px(24)}px; color:{c.stone};
                                  min-width:{px(200)}px; qproperty-alignment:AlignCenter; }}
            /* White, not c.paper. The chip this sits on is dark in BOTH themes -- "#262626"
               after dark and "black" by day -- so c.paper meant a BLACK arrow on a near-black
               button whenever the screen was dark, which is to say most of the time on a mat.
               The arrow was invisible and the page buttons read as dead. Worse, the DISABLED
               rule underneath was the brighter of the two, so the one that did nothing was the
               one you could see. Harry reported it as "the left and right buttons dont do
               anything?", and they did; you could not see them. */
            /* As tall as the largest of the three A's beside them, which is what Harry asked
               for once those grew: "make them a little bigger so their boxes are the same
               size as the largest A". Their height, the way the wu'du step matches its A's
               to its arrows -- they stay a little wider than they are tall, because an arrow
               in a square is a smaller target for a thumb than an arrow in a pill. */
            QPushButton#turnPage {{ background:{c.chip}; color:white; border:none;
                                    border-radius:0px; font-size:{px(36)}px;
                                    font-weight:bold; min-width:{px(READING_TEXT_SIZE_PX)}px;
                                    /* No padding up and down: a stylesheet's min-height is
                                       the room INSIDE the padding, so four pixels top and
                                       bottom made a 64 box come out 72. */
                                    min-height:{px(READING_TEXT_SIZE_PX)}px;
                                    padding:0px {px(16)}px; }}
            /* The pair on a board -- the du'as and the sayings -- is the same button a size
               up and in the mat's red, which is the colour of everything you press on it.
               Harry: "make them angular and bigger too, they should also be in a red box
               instead of grey". The chevron inside is drawn: see ArrowButton. */
            QPushButton#turnBoard {{ background:{BRICK}; color:white; border:none;
                                     border-radius:0px;
                                     /* The type is #turnPage's, because it is the type that
                                        gives that button its width (3.19). */
                                     font-size:{px(36)}px; font-weight:bold;
                                     min-width:{px(BOARD_ARROW)}px;
                                     min-height:{px(BOARD_ARROW)}px;
                                     padding:0px {px(16)}px; }}
            QPushButton#turnBoard:pressed {{ background:#8E342C; }}
            /* Dead at the end of a category: the box fades back to the chip colour and the
               chevron greys with it, the same way the reading bar's pair goes out. */
            QPushButton#turnBoard:disabled {{ background:{c.chip}; }}
            QPushButton#turnPage:hover:enabled {{ background:{BRICK}; }}
            QPushButton#turnPage:pressed {{ background:{BRICK}; }}
            /* The same button with the arrow faded, rather than a differently coloured one:
               nothing moves when you reach the end of a surah, the way on just stops. */
            QPushButton#turnPage:disabled {{ background:{c.chip}; color:#555555; }}
            QPushButton#tongue {{ background:{c.paper}; color:{c.strong};
                                  border:{px(2)}px solid {c.line}; border-radius:{px(10)}px;
                                  font-size:{px(22)}px; padding:{px(6)}px {px(14)}px; }}
            QPushButton#tongue:checked {{ background:{BRICK}; color:white; border-color:{BRICK}; }}
            /* HARRY'S BRIGHTNESS SLIDER, 2.56. One rule for both of the versions he drew:
               the box is the page's paper, everything on it is the page's ink. The part of
               the bar behind the knob is filled solid and the part in front of it is drawn
               as an outline -- which is what tells you how far there is left to go without
               needing a second colour, and is exactly what his two pictures show. */
            QFrame#brightnessBox {{ background:{c.paper}; border:{px(3)}px solid {c.ink};
                                    border-radius:{px(26)}px; }}
            QLabel#brightnessSun {{ background:transparent; border:none; }}
            QLabel#brightnessRead {{ background:transparent; border:none; color:{c.ink};
                                     font-size:{px(30)}px; font-weight:bold; }}
            QSlider#brightness::groove:horizontal {{ height:{px(16)}px; background:transparent;
                                                     border-radius:{px(8)}px; }}
            QSlider#brightness::sub-page:horizontal {{ background:{c.ink};
                                                       border:{px(3)}px solid {c.ink};
                                                       border-radius:{px(8)}px; }}
            /* Hollow, not a lighter fill: the far end of the bar is the page showing
               through a line, so it reads the same on a white box and a black one. */
            QSlider#brightness::add-page:horizontal {{ background:transparent;
                                                       border:{px(3)}px solid {c.ink};
                                                       border-radius:{px(8)}px; }}
            QSlider#brightness::handle:horizontal {{ background:{c.ink};
                                                     border:none;
                                                     width:{px(44)}px; height:{px(44)}px;
                                                     margin:{-px(14)}px 0;
                                                     border-radius:{px(22)}px; }}
            /* The slider's own background, which the blanket QWidget rule paints paper-white.
               On the black banner that showed as a white rectangle with a bar across it rather
               than a slider -- invisible in the layout, obvious the moment it was rendered. */
            QSlider#volume, QSlider#volumeOnDark {{ background:transparent; }}
            /* The groove and the knob are both a little larger since 2.34 -- Harry, after
               using it: "increase volume slider control size slightly". The knob is what the
               thumb is actually aiming at, so it grew by more than the line did. The negative
               margin is half the difference between them and has to follow both: get it wrong
               and the knob sits off the line rather than on it. */
            QSlider#volume::groove:horizontal {{ height:{px(VOLUME_LINE)}px; background:{c.line};
                                                 border-radius:{px(VOLUME_LINE // 2)}px; }}
            QSlider#volume::sub-page:horizontal {{ background:{c.lapis};
                                                   border-radius:{px(VOLUME_LINE // 2)}px; }}
            QSlider#volume::handle:horizontal {{ background:{c.strong};
                                                 border:{px(2)}px solid {c.paper};
                                                 width:{px(VOLUME_KNOB)}px;
                                                 height:{px(VOLUME_KNOB)}px;
                                                 margin:{-px((VOLUME_KNOB - VOLUME_LINE) // 2)}px 0;
                                                 border-radius:{px(VOLUME_KNOB // 2)}px; }}
            /* On the banner, which is the OTHER theme -- so this follows the strip's ink, not
               the mat's. It used to be hardcoded white on #555555, which was right while the
               strip was a dark chip in both themes and invisible the moment the strip went
               white: a white handle on a white background. The name is now the only thing
               about it that still says "dark". */
            QSlider#volumeOnDark::groove:horizontal {{ height:{px(VOLUME_LINE)}px;
                                                       background:{strip.faint};
                                                       border-radius:{px(VOLUME_LINE // 2)}px; }}
            /* RED BEHIND THE HANDLE AND A WHITE KNOB RINGED IN RED, since 2.55. Harry drew
               it that way and asked for "mine or something similar": the part of the bar
               that is filled says how loud it is, and in his drawing it is the one coloured
               thing in the popup, so it is the thing the eye lands on.
               THE RING IS THE GLOW. His mock has the knob glowing, which a stylesheet cannot
               do -- a real glow is a QGraphicsDropShadowEffect and that applies to a whole
               widget, not to a sub-control of one. A white knob inside a red ring reads as
               the same object at arm's length and costs nothing to draw, which on a Pi
               repainting a slider under a finger is the difference worth having. */
            QSlider#volumeOnDark::sub-page:horizontal {{ background:{BRICK};
                                                         border-radius:{px(VOLUME_LINE // 2)}px; }}
            QSlider#volumeOnDark::handle:horizontal {{ background:white;
                                                       border:{px(4)}px solid {BRICK};
                                                       width:{px(VOLUME_KNOB)}px;
                                                       height:{px(VOLUME_KNOB)}px;
                                                       margin:{-px((VOLUME_KNOB - VOLUME_LINE) // 2)}px 0;
                                                       /* HALF THE WIDTH, NOT HALF THE WIDTH
                                                          PLUS THE BORDER. Qt sizes a handle
                                                          by width/height alone and ignores a
                                                          radius larger than half of that --
                                                          silently, leaving a square knob with
                                                          a red box round it, which is what
                                                          the first attempt drew. */
                                                       border-radius:{px(VOLUME_KNOB // 2)}px; }}
            QLabel#volumeRead {{ font-size:{px(22)}px; color:{c.stone}; }}
            /* AND THE FIGURE IS BACK, which REVERSES 2.50. It was taken off then because it
               was the one thing on the strip nobody was reading -- and the strip is exactly
               where it no longer is. In a popup opened on purpose to set the volume there is
               room for it and a reason to look at it, which is why Harry drew it back in.

               NO BOX ROUND IT, AND TWICE THE SIZE, SINCE 2.58. Harry, 27 November 2026: "i
               have noticed the volume slider's percentage number is surround by its own box,
               remove it & increase number font size twice as big."

               The box came in with the figure at 2.56 and was never the point: it was there to
               hold a 26px number together against a dark strip. At twice the size the number holds
               itself, and the box was doing the opposite of what it looked like -- it drew the
               eye to a border rather than to the figure inside it, on a control that is already
               fenced by the slider's own edge a few pixels away.

               WHAT THE SIZE COSTS, so it is known: the popup is as wide as its contents, and
               this is the widest thing in it after the bar. The minimum width below grew with
               the type to match, or the popup would change width between 9% and 100% and the
               bar would jump under a finger that was still on it. */
            QLabel#volumeReadOnDark {{ background:transparent; color:{strip.ink};
                                       border:none; padding:0;
                                       font-size:{px(VOLUME_READ_SIZE)}px;
                                       font-weight:bold; }}
            QLabel#compassBearing {{ font-size:{px(150)}px; font-weight:bold; color:{c.strong}; }}
            QLabel#compassStatus {{ font-size:{px(40)}px; font-weight:bold; }}
            QLabel#compassDetail {{ font-size:{px(24)}px; color:{c.hint}; }}
            QWidget#timingRoot, QWidget#timingRoot QLabel {{ background:{c.paper}; color:{c.strong}; }}
            QWidget#timingRoot QLabel#timingTitle {{ background:{c.chip}; color:white; font-size:{px(30)}px;
                                                    font-weight:bold; padding:{px(10)}px {px(24)}px;
                                                    border-radius:{px(8)}px; }}
            QLabel#timingCount {{ font-size:{px(28)}px; font-weight:bold; }}
            QLabel#timingHint {{ font-size:{px(30)}px; font-weight:bold; }}
            QPushButton#timingButton {{ background:{c.paper}; color:{c.strong}; border:{px(3)}px solid {c.strong};
                                        border-radius:{px(8)}px; font-size:{px(28)}px; font-weight:bold;
                                        padding:{px(12)}px {px(34)}px; }}
            QPushButton#timingButton:pressed {{ background:{c.pressed}; }}
            QPushButton#tapTimings {{ background:{c.chip}; color:white; border:none; border-radius:{px(8)}px;
                                      font-size:{px(24)}px; font-weight:bold; padding:{px(10)}px {px(26)}px; }}
            QLabel#bannerText {{ background:{strip_paper}; color:{strip.ink};
                                 font-size:{px(BANNER_TEXT_PX)}px; font-weight:bold; }}
            QLabel#bannerPlace {{ background:{strip_paper}; color:{strip.ink};
                                  font-size:{px(PLACE_TEXT_PX)}px; font-weight:bold; }}
            /* The pin is drawn with its background left see-through, and it needs saying here
               or it is not: the blanket QWidget rule at the top of this sheet paints every
               widget in the paper colour, and a QLabel is a widget. So the pin's square came
               out black on the strip's dark grey by night, and white on its black by day --
               a box around the pin either way. Harry: "the geo icon has a black background".
               The strip is the one place on the mat where paper is not what is behind you. */
            QLabel#bannerPin {{ background:transparent; }}
            QWidget#playerRoot {{ background:{c.paper}; }}
            QWidget#bar, QWidget#bar QLabel {{ background:{c.paper}; color:{c.strong}; }}
            QWidget#bar QPushButton {{ background:transparent; color:{c.strong}; border:none;
                                       font-size:{px(28)}px; padding:{px(10)}px {px(18)}px; }}
            /* THE EXTRA HEIGHT IS SPENT HERE. The strip went from 80px to the standard
               banner's 120 on Harry's 1920x1200 screen, and he asked for the boxes to take
               advantage of it: "the other boxes prayer & rakaat make slightly bigger ...
               same with centre translation text and button". Each of these is up by about a
               sixth, which is what fits the new height with the same air around it. */
            QWidget#bar QLabel#rakat {{ background:{c.chip}; color:white; font-size:{px(STRIP_WORDS)}px;
                                        font-weight:bold; padding:0 {px(24)}px;
                                        border-radius:{px(10)}px; min-height:{px(66)}px; }}
            QLabel#prayerName {{ font-family:'{Fonts.arabic(self.settings.arabic_font)}';
                                 font-size:{px(54)}px; font-weight:bold; }}
            /* The word beside the switch in the middle of the prayer bar. Smaller than the
               Arabic name that used to sit there: it is a label on a control, not a heading,
               and the control is the thing the eye should land on. */
            /* ONE SIZE FOR ALL FOUR WORDS ON THIS STRIP since 2.74 -- the prayer, the rak'ah,
               Translation and Transliteration. Harry, 9 December 2026: the strip "is missing
               translation text because of Bluetooth ring icon. make text for prayer name,
               rakat, translation transliteration consistent and the same, this way they will
               all fit." They were 31, 42, 35 and 35; see STRIP_WORDS for the number. */
            QWidget#bar QLabel#meaningWord {{ font-size:{px(STRIP_WORDS)}px; font-weight:bold; }}
            /* THE NOTICE UNDER AN UNCHECKED TRANSLITERATION. Quiet on purpose -- small, in
               the muted ink, no box and no colour. It has to be permanently legible without
               competing with the words somebody is praying, which is the opposite of how a
               warning usually wants to look. It is a footnote, not an alarm. */
            QLabel#draftNote {{ font-size:{px(20)}px; color:{c.stone};
                                background:transparent; }}
            QWidget#bar QLabel#meaningWord:disabled {{ color:{c.stone}; }}
            QWidget#bar QLabel#title {{ background:{c.chip}; color:white; font-size:{px(STRIP_WORDS)}px;
                                        font-weight:bold; padding:0 {px(24)}px;
                                        border-radius:{px(10)}px; min-height:{px(66)}px; }}
            QWidget#done {{ background:{c.paper}; }}
            QWidget#done QLabel {{ background:transparent; color:{c.strong}; font-size:{px(56)}px; font-weight:bold; }}
            QWidget#tasbih {{ background:{c.paper}; }}
            QLabel#askHint {{ font-size:{px(26)}px; font-weight:normal; color:{c.source}; }}
        """

    def page(self, title: str, subtitle: str = "", back: bool = False) -> tuple[QtWidgets.QWidget, QtWidgets.QVBoxLayout]:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(self.px(64), self.px(36), self.px(64), self.px(36))
        lay.setSpacing(self.px(12))
        if back:
            b = no_focus(QtWidgets.QPushButton(self.t("settings.back")))
            b.setObjectName("link")
            b.clicked.connect(self.go_home)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)
        h = QtWidgets.QLabel(title)
        h.setObjectName("h1")
        lay.addWidget(h)
        if subtitle:
            s = QtWidgets.QLabel(subtitle)
            s.setObjectName("sub")
            lay.addWidget(s)
        return w, lay

    # Home: five prayers, big enough to tap while kneeling

    def build_welcome(self):
        """The screen the mat opens on: Harry's mark, and touching it goes in.

        His mark, and since 3.15 the banner across the top. It was a mosque with a moving sky and
        the prayer times across the top until 1.76, and Harry replaced it with his own drawing
        and asked for nothing to be put back on it -- then in 3.15 asked for the banner back, so
        the prayer times are there at a glance and it is the same banner on every screen. See
        FrontDoor.

        The film if there is one, the still if there is not, and None if there is neither --
        and then the mat opens on the mosque with the five arches rather than on an empty
        screen. That matters more than it looks: both arrive in a release, so a mat part way
        through an update meets whichever of the three it has.
        """
        folder = self.assets / "welcome"
        if not (folder / "front.gif").is_file() and not (folder / "front.png").is_file():
            return None
        screen = FrontDoor(folder / "front.png", folder / "front.gif")
        if not screen.ready:
            screen.deleteLater()
            return None
        screen.chosen.connect(self.leave_welcome)
        # 3.15: the same banner as every other screen. Home is not offered on it: this IS home.
        screen.wear(self.make_banner(gear=True, home=False))
        # Read off the texts that are actually installed rather than written down here, so the
        # line cannot say one thing while the mat holds another. See salaah/sources.py.
        from . import sources
        screen.say_thanks(sources.short(self.quran))
        screen.day = HomeDay(self.assets)
        lang = self.settings.lang
        screen.day.speak(lang, {name: topic_title(self.assets, name, lang) for name in set(TOPIC.values())
                                 if topic_title(self.assets, name, lang)})
        screen.pressed.connect(self.pressed_on_the_day)
        self.family.put_on(screen)
        # There is no mosque on the front door any more, so nothing here to keep a sky or a
        # clock for. The two places that look for one take None for an answer.
        self.welcome_mosque = None
        return screen

    def leave_welcome(self, _which: str = "") -> None:
        """MySalaah was touched. In to the mosque, walking into the name on the way.

        The same walk as stepping into an arch, and built the same way round: the screen is
        changed first and the animation played over the top, so a walk cut short -- or never
        started -- leaves you on the mosque either way.
        """
        self.stir()
        walk = None
        front = getattr(self, "welcome_mosque", None)
        if front is not None and self.stack.currentWidget() is self.welcome:
            focus = front.arch_centre("enter")
            if focus is not None:
                walk = (self.stack.grab(), self.stack.geometry(),
                        front.mapTo(self.stack, focus))
        self.stack.setCurrentWidget(self.home)
        if walk is not None:
            self.veil.start(*walk)

    def name_the_arches(self) -> None:
        """The five prayers' names across the main mosque, from the pack -- unless the drawing
        has them already.

        Three versions of this screen now. The first mosque had the names drawn into it, which
        made them English wherever the mat was set: the one screen that could not follow the
        language, and the first one anybody sees. 1.63 replaced it with empty arches and the
        app wrote the names from the pack. For 1.84 Harry drew the mosque again ten times over,
        once per language, with the names printed in -- so the language follows the picture
        instead, and the app must keep its hands off: writing a second word over his would show
        both.

        The names in the pack are still live and still matter -- they are on the prayer pages,
        the call box, the times banner and the dome -- so there is a test that the pack says
        what the drawings say, arch by arch, in all ten languages.
        """
        mosque = getattr(self, "mosque", None)
        if mosque is None or not mosque.ready or mosque.own_names:
            return
        mosque.set_labels({p: ("", self.t(f"prayer.{p}")) for p in PRAYERS}, self.pack_face())

    def build_home(self) -> QtWidgets.QWidget:
        """The mosque: an arch per prayer, the time on the dome, and the prayer whose time it is
        lit up. If the picture is missing for any reason, fall back to plain buttons."""
        self.mosque = self.rooms.arches()
        if self.mosque is None:          # no 3D on this screen: the drawings, as before
            self.mosque = MosqueScreen(self.assets, Fonts.english_family,
                                       lang=self.settings.lang, rtl=self.pack.rtl)
        if not self.mosque.ready:
            return self.build_plain_home()
        self.mosque.chosen.connect(self.enter_prayer)
        self.name_the_arches()
        self.catch_up_with_the_sky(self.mosque)

        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # home=True like every other sub screen. This banner was built without it from the days
        # when the mosque WAS the main screen and a button back to it would have pointed at
        # itself. The front door took that job in 1.76 -- go_home goes to the welcome screen,
        # not here -- and this strip was never caught up with, so the five arches were the one
        # screen on the mat whose banner had no way off it. Everywhere else: Main screen.
        banner = self.make_banner(gear=True, home=True)
        # The front door's own label, kept under its old name: it is the one the clock tests
        # and the theme tests reach for, and it is a fair name for the banner you see first.
        self.times_label = self.banner_labels[-1]
        lay.addWidget(banner)
        lay.addWidget(self.mosque, 1)

        # A version is on trial until it has run a while; this is what ends the trial.
        from .update import Installer
        QtCore.QTimer.singleShot(int(Installer.SETTLES * 1000), self.settled)

        self.clock = QtCore.QTimer(self)
        self.clock.setInterval(10_000)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.tick()
        return w

    def build_plain_home(self) -> QtWidgets.QWidget:
        """The old row of buttons, kept for when the mosque picture is not there."""
        w, lay = self.page(self.t("app_name"), self.t("home.subtitle"))
        lay.addSpacing(self.px(24))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(self.px(20))
        for pid in PRAYERS:
            entries = self.school.prayers.get(pid, [])
            detail = "\n".join(self.content.unit_label(e, self.pack, self.english) for e in entries)
            b = BigButton(self.t(f"prayer.{pid}"), detail, self.px(60), self.px(28))
            b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
            b.clicked.connect(lambda _=False, p=pid: self.open_prayer(p))
            row.addWidget(b)
        lay.addLayout(row, 1)
        lay.addSpacing(self.px(16))
        bottom = QtWidgets.QHBoxLayout()
        bottom.addStretch(1)
        settings = no_focus(QtWidgets.QPushButton(self.t("home.settings")))
        settings.setObjectName("link")
        settings.clicked.connect(self.open_settings)
        bottom.addWidget(settings)
        lay.addLayout(bottom)
        return w

    @property
    def needs_a_gear(self) -> bool:
        """Whether the strip has to carry a cog.

        It does not when there is a 7in screen, because its Settings tile is the way in and a
        red cog on every screen was one thing too many. With no second screen there is no tile,
        so the cog stays rather than walling Settings off altogether.
        """
        return self.side is None

    def way_home_button(self) -> QtWidgets.QPushButton:
        """The house. Last in the row, square, hard against the right edge of the strip.

        ONE BUILDER SINCE 2.40, because there are two strips that carry it now. The prayer
        screen's bar had a red "Menu" button at the LEFT end that went to exactly the same
        place -- so the way out of a prayer was a different shape, a different colour and at
        the other end of the strip from the way out of everywhere else. Harry: "the home
        button should now stay in the same place on all the screens."

        Built in one place so the two cannot drift. That is not a hypothetical: the Sources
        page builds its strip fresh every time it opens, missed the squaring that runs on a
        resize, and carried a 97x72 button where every other page had 118x118. Harry saw it
        as "the top banner is different to the rest of the app".

        A HOUSE RATHER THAN WORDS SINCE 2.26, because the words never fitted the square. They
        were broken over two lines and balanced by letter count, as well as anything could --
        and it was not enough: "Main screen" overran a 70px square by 27px, and the Russian by
        57, in eight of the ten languages this mat speaks. The words stay on the button where
        they cost nothing and still help: as its accessible name and its tooltip, so a screen
        reader and a long press both still say where it goes.
        """
        back = QtWidgets.QPushButton()
        back.setObjectName("mainScreen")
        back.setAccessibleName(self.t("settings.main_screen"))
        back.setToolTip(self.t("settings.main_screen"))
        back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        back.clicked.connect(self.go_home)
        # KEPT, AND RE-SIZED ON EVERY RESIZE, for the reason the banners themselves are. Its
        # side comes from banner_height(), and at the moment a strip is built the window has
        # not been given its real shape yet -- so sizing it once here made a 52px button where
        # 100 was wanted. Exactly the fault the strip itself had in 2.00, one widget along.
        self.banner_homes = getattr(self, "banner_homes", [])
        self.banner_homes.append(back)
        # AND SIZED NOW AS WELL AS ON THE NEXT RESIZE, which is the half that was missing:
        # set_banner_heights runs on a resize, which is no use at all to a strip built later.
        self.set_banner_heights()
        return back

    def power_button(self) -> QtWidgets.QPushButton:
        """The power key: the front door's last square, where every other strip has the house.

        Harry, 27 December 2026: "on the main home page, there is no home icon in top right of
        the banner... i want to place the same red button but a white shutdown icon instead.
        when pressed, this will bring the shutdown / sleep popup box." It asks the same question
        the switch does when it is held down, so nothing happens until an answer is pressed.
        """
        key = QtWidgets.QPushButton()
        key.setObjectName("powerKey")
        key.setAccessibleName(self.t("shutdown.title"))
        key.setToolTip(self.t("shutdown.title"))
        key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        key.clicked.connect(lambda _checked=False: self.ask_to_shut_down())
        self.banner_powers = getattr(self, "banner_powers", [])
        self.banner_powers.append(key)
        self.set_banner_heights()
        return key

    def volume_key_button(self) -> QtWidgets.QPushButton:
        """The loudspeaker. First in the row, square, hard against the edge of the strip.

        WHY A BUTTON AND NOT THE SLIDER IT REPLACES. The slider was 384px of the strip -- a
        speaker at each end, 300 of bar between them and the spacing -- on a strip that also has
        to hold a pin, a place name, five prayer times, a cog and the house. At 1920 in Arabic,
        the tightest language, that left 155px of slack, and the place name is the piece that
        grows: "Bury" is 81px and "Islamabad" is 180. Harry, 20 November 2026, having watched it
        coming: "once a longer location than Bury is entered....its going to effect it."

        His own answer, and it is the right one: fix the things that cannot shrink and let the
        rest have what is left. A square of 118 in place of 384 hands 266px back to the place
        name, which is the difference between a mat that can say where it is and one that can
        say Bury.

        A SQUARE AT EACH END, so the strip is anchored rather than lopsided -- this one where
        the reading starts and the house where it ends. In Arabic and Urdu the window is laid
        out right to left and the two swap sides by themselves, which is the correct answer
        rather than a lucky one: the speaker leads the strip in the direction that language is
        read, exactly as it does in English.

        WHAT A PRESS DOES is open the slider beside it -- under it until 2.54. The slider has
        not been taken away; it has been put behind the one control that says what it is for.
        """
        key = QtWidgets.QPushButton()
        key.setObjectName("volumeKey")
        # The word stays on the button where it costs nothing and still helps: as its accessible
        # name and its tooltip, so a screen reader and a long press both still say what it is.
        # Exactly the arrangement the house settled on at 2.26, and for the same reason -- a
        # drawing is quicker to find across a room than a word, and worse to explain.
        key.setAccessibleName(self.t("settings.volume"))
        key.setToolTip(self.t("settings.volume"))
        key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        key.clicked.connect(lambda: self.open_the_volume(key))
        self.banner_volumes = getattr(self, "banner_volumes", [])
        self.banner_volumes.append(key)
        # Sized now as well as on the next resize, for the reason way_home_button gives.
        self.set_banner_heights()
        return key

    def open_the_volume(self, under) -> None:
        """Show the slider beside the speaker, and take it away again when it is done with.

        A POPUP RATHER THAN A PANEL ON THE PAGE, which is Qt doing the hard half: a popup takes
        the next press anywhere else and closes on it, so there is no way to leave it open by
        pressing something it does not know about. On a mat with no keyboard and no back button
        that matters more than it would anywhere else.

        AND IT CLOSES ITSELF, because a child who walks away is the ordinary case rather than
        the awkward one. The timer is restarted by moving the slider, so it cannot shut while a
        finger is on it.
        """
        if getattr(self, "volume_popup", None) is not None and not sip_deleted(self.volume_popup):
            self.volume_popup.close()
        # A CHILD OF THE BANNER, NOT A WINDOW OF ITS OWN, SINCE 2.57.
        #
        # It was a Qt popup window until now, for a good reason: a popup takes the next press
        # anywhere on the screen and closes on it, which on a mat with no keyboard and no back
        # button is the only way out of it. That reason still stands and is honoured below by
        # ClosesOnAPressElsewhere, which does the same job by hand.
        #
        # WHAT BROKE IT WAS WAYLAND. Harry's mat runs a Wayland session -- found on
        # 27 November, after the fact -- and a Wayland client may not place its own windows:
        # it asks, the compositor decides, and `move()` on a shown window is simply ignored.
        # So the slider sat two pixels low with its foot across the rule under the banner, a
        # fix for that worked on X11 and on the offscreen platform the suite uses, and it was
        # still wrong on the only platform he owns. He checked and said so twice.
        #
        # Inside the banner there is nothing to go wrong: Qt lays the slider out in the
        # banner's own coordinates, and the banner clips it, so it CANNOT be drawn across the
        # rule -- there is no banner below the rule to draw on. The old fault is now
        # impossible rather than corrected, which is the difference worth having.
        # EITHER STRIP, AND THE SECOND NAME IS A FAULT HARRY FOUND ON THE MAT. The app has
        # two top strips: make_banner builds one called "banner" for the front door and the
        # Qur'an, and the prayer screen builds a TopBar of its own called "bar". This walk
        # knew only the first, so on a prayer step it found nothing to live in and returned.
        #
        # Which was invisible until 2.68, when let_the_volume_be_seen started OPENING this
        # from the ring's top and bottom buttons. Harry, 3 December 2026: "during the prayer
        # steps ... the volume buttons are inactive". They were not -- the volume really was
        # moving, measured here at 60 -> 65 -> 70 -- but nothing opened to show it, and a
        # control you cannot see move is a control that does not work.
        #
        # The lesson is in the name of the thing I missed: I built that feature and checked
        # it on the screen where the strip is called "banner", which is not the screen it
        # matters most on. STRIPS below is named so the next one added has somewhere obvious
        # to be declared.
        STRIPS = ("banner", "bar")
        banner = under.parentWidget()
        while banner is not None and banner.objectName() not in STRIPS:
            banner = banner.parentWidget()
        if banner is None:                       # no strip to live in; nothing sensible to do
            return
        popup = QtWidgets.QWidget(banner)
        popup.setObjectName("volumePopup")
        # DESTROYED WHEN IT CLOSES, not merely hidden, and this is not tidiness. The slider
        # inside it registers itself in volume_bars so that it moves with every other volume
        # control -- and a popup that is only hidden keeps that slider alive for ever. Measured
        # before this line existed: five presses left five popups parented to the window and
        # five sliders in volume_bars, every one of them walked by show_volume on every tick,
        # for the life of a mat that runs for weeks at a time.
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        lay = QtWidgets.QHBoxLayout(popup)
        lay.setContentsMargins(self.px(20), self.px(12), self.px(20), self.px(12))
        # THE SAME SLIDER AS EVER, built by the same method, so it registers itself in
        # volume_bars and moves with every other one the app owns. A second kind of volume
        # control was the fault the prayer strip had until 2.40; there is no reason to make it
        # again inside a popup where it would be even harder to notice.
        # THE WHOLE WAY FROM THE SPEAKER TO THE HOUSE, since 2.74. Harry, 9 December 2026:
        # "when the speaker button is pressed, the volume slider appears, can I have the volume
        # slider occupy the entire width between the speaker and home icon." So the popup is
        # given that span, measured off the two keys on THIS strip, and the bar inside takes
        # whatever the speakers and the reading leave -- see volume_slider(stretch=True).
        span = self.span_to_the_house(under, banner)
        lay.addLayout(self.volume_slider(dark=True, stretch=span is not None))
        popup.adjustSize()

        # EXACTLY THE KEY'S HEIGHT AND EXACTLY ITS TOP, in the banner's coordinates. No
        # screen, no compositor, no reading the position back afterwards to see what happened
        # to it: inside a parent, a widget is where it is put.
        #
        # Harry, 25 November: "i want this volume slider to be same height as the speaker
        # button itself, it will fit nicely as it appears and easier to press too." It covers
        # the place name and the times while it is open, which is his call and costs nothing:
        # the strip is redrawn the moment it closes.
        popup.setFixedHeight(under.height())
        corner = under.mapTo(banner, QtCore.QPoint(0, 0))
        mirrored = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        room = QtCore.QRect(0, 0, banner.width(), banner.height())
        if span is not None:
            popup.setFixedWidth(span.width())
            popup.move(span.left(), corner.y())
        else:
            popup.move(beside(corner.x(), under.width(), popup.width(), room, mirrored),
                       corner.y())
        popup.raise_()

        self.volume_popup = popup
        shut = QtCore.QTimer(popup)
        shut.setSingleShot(True)
        shut.timeout.connect(popup.close)
        shut.start(VOLUME_POPUP_IDLE)
        self.volume_popup_timer = shut
        self.volume_popup_watch = ClosesOnAPressElsewhere(popup, under)
        QtWidgets.QApplication.instance().installEventFilter(self.volume_popup_watch)
        popup.show()

    def span_to_the_house(self, under, banner) -> QtCore.QRect | None:
        """The stretch of [banner] between the speaker key [under] and its house, or None if
        this strip has no house to measure to. Either way round: in Arabic and Urdu the
        speaker is on the right and the house on the left."""
        house = None
        # The front door's power key stands where the house does, so it is measured the same.
        for h in (*getattr(self, "banner_homes", ()), *getattr(self, "banner_powers", ())):
            if sip_deleted(h) or not h.isVisible():
                continue
            up = h.parentWidget()
            while up is not None and up is not banner:
                up = up.parentWidget()
            if up is banner:
                house = h
                break
        if house is None:
            return None
        key = QtCore.QRect(under.mapTo(banner, QtCore.QPoint(0, 0)), under.size())
        home = QtCore.QRect(house.mapTo(banner, QtCore.QPoint(0, 0)), house.size())
        first, last = (key, home) if key.left() < home.left() else (home, key)
        between = QtCore.QRect(first.right() + 1, key.top(),
                               last.left() - first.right() - 1, key.height())
        return between if between.width() > 0 else None

    def make_banner(self, gear: bool = True, home: bool = False) -> QtWidgets.QWidget:
        """The strip across the top: how loud the mat is, where you are and what time it is, the
        prayer whose time it is dead in the middle, and what is connected beside the battery.

        THE FIVE TIMES LEFT THE STRIP AT 3.64, for the home page: see FrontDoor.show_times.

        THE VOLUME IS A BUTTON SINCE 2.50, and the volume is a button now rather than a slider laid out
        along the strip. See volume_key_button for what that bought and why it was needed.

        Built here rather than written out on each screen, so the Qur'an gets exactly the same
        strip as the front door and the two cannot drift apart. Every label it makes is kept in
        banner_labels and written to by the ten-second clock.
        """
        banner = QtWidgets.QWidget()
        banner.setObjectName("banner")
        # NO WA_StyledBackground HERE, THOUGH IT WAS TRIED. When the hairline under the strip
        # would not appear, the obvious culprit was box painting needing a styled widget, and
        # setting the attribute did make it appear -- which looked like a diagnosis and was a
        # coincidence: the bottom margin went on in the same breath. Taking the attribute back
        # out again and re-measuring put #3A3D40 at y=118 either way. The border had been drawn
        # all along and the times label was painting over it.
        #
        # It is written down because a line that does nothing, with a confident comment over it
        # explaining a mechanism that is not the mechanism, is worse than no line at all: the
        # next person to touch the strip would have believed it.
        # banner_height(), not px(BANNER_TALL): on a screen taller than 16:9 it takes the slack
        # so the pictures below can be drawn at their own size. Recorded in banner_labels so
        # resize_banners can set it again when the window changes shape.
        banner.setFixedHeight(self.banner_height())
        self.banners = getattr(self, "banners", [])
        self.banners.append(banner)
        strip = theme.palette()      # the banner is the mat's own theme: see stylesheet()
        row = QtWidgets.QHBoxLayout(banner)
        # NO TOP MARGIN, AND A BOTTOM ONE EXACTLY THE WIDTH OF THE HAIRLINE. The Main screen
        # button goes hard against the edge of the strip and fills it down to the rule, so
        # there is nothing for a left-over margin to hold it off from -- and a layout will not
        # let a widget grow past the content rect, so a top and bottom margin here is the same
        # thing as a shorter button. That is what made it 20px short in 2.06.
        #
        # THE BOTTOM MARGIN IS THE RULE'S OWN AND NOT A SPARE. Taken out altogether, the times
        # label and the volume read fill the full height and PAINT THEIR OWN BACKGROUND OVER
        # THE HAIRLINE: it survived only in the left 28px where no child reaches, so the strip
        # had a 28px line and then nothing. That is measured -- #3A3D40 at y=118 under the
        # margin, the paper colour under the label -- and it is why this number is tied to
        # BANNER_RULE rather than chosen.
        #
        # Nothing else on the row loses anything by it. The pin and the button are placed
        # AlignVCenter, the cog carries its own fixed size, and the two things that do stretch
        # -- the times label and the slider -- are painted in the strip's own paper with the
        # groove centred by the style, so they look the same either way.
        # NO LEADING MARGIN SINCE 2.50, because the speaker now sits where it was. The house
        # has always gone hard against its end of the strip and filled it down to the rule; the
        # speaker is its twin and does the same at the other end, so a margin in front of it
        # would hold one square off the edge and not the other. The 28px it used to add is now
        # spacing AFTER the speaker, where it does the job it was always for: keeping the pin
        # off whatever is beside it.
        row.setContentsMargins(0, 0, 0, self.px(BANNER_RULE))
        # THE SPEAKER FIRST, where the reading starts. See volume_key_button for why it is a
        # button at all; what matters here is only that it comes before the pin, so the strip
        # reads speaker, place, times, and ends on the house.
        banner.speaker = self.volume_key_button()
        row.addWidget(banner.speaker, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(self.px(28))
        # The pin, then the place, then the times. Its own widget rather than a picture inside
        # the rich text: no file to find, and it is drawn at whatever size the screen is.
        pin = QtWidgets.QLabel()
        pin.setObjectName("bannerPin")
        # TRIMMED OF ITS DEAD COLUMNS. map_pin draws into a square, and the pin shape is
        # taller than it is wide -- three transparent pixels down each side at this size. The
        # label is as wide as the pixmap, so those three sat between the pin and the place
        # name and no layout spacing could take them away: the gap measured 12px when 3 of
        # those were the spacing, 3 the dead pixmap and 6 the label's own bearing.
        # BLUE AGAIN SINCE 2.50, and this reverses a decision rather than drifting from one.
        # At 2.42 the pin and the place went red -- "like everything else a hand goes to on
        # this mat: Menu, Main screen, the cog" -- on Harry's asking, 12 November 2026, and
        # that reasoning was sound while red meant "pressable" and the strip had nothing
        # pressable at that end.
        #
        # 2.50 put a red square at the start of the strip, a foot from the place name, and it
        # IS pressable. Red on a name nobody can press, an inch from red on a button they can,
        # teaches the opposite of what the colour is for. So red keeps its job and the place
        # goes back to lapis. Harry, 20 November 2026: "change location icon and font colour
        # to blue."
        #
        # THE THEME'S LAPIS, NOT THE CONSTANT, which is the part that is easy to get wrong.
        # The strip follows the mat's palette -- white paper in light, near-black in dark and
        # colour -- so one fixed blue cannot serve both: #274B8F is unreadable on the dark
        # strip and the dark theme's #8FB1F0 is washed out on the white one. palette() already
        # carries the right one for each.
        # RED AGAIN SINCE 3.22, AND THIS REVERSES 2.50. Harry, 21 December 2026: "change the
        # location icon & text to red". One red, the same in all three themes.
        self.draw_the_pin(pin, self.px(30))
        # KEPT, BECAUSE A PIXMAP DOES NOT FOLLOW A STYLESHEET. Every other coloured thing on
        # this strip is painted by the sheet and restyles itself when the theme changes; the
        # pin is a picture drawn once at the colour of the moment. While it was BRICK that
        # never mattered -- the same red in all three themes -- but a colour that differs by
        # theme has to be redrawn when the theme does, or the pin keeps the old theme's blue.
        self.banner_pins = getattr(self, "banner_pins", [])
        self.banner_pins.append(pin)
        row.addWidget(pin, 0, Qt.AlignmentFlag.AlignVCenter)
        # TIGHT TO THE PIN. Harry: "in top banner, narrow the gap between location icon and
        # location text". The pin and the place name are one thing being read, not two.
        row.addSpacing(self.px(PIN_GAP))
        label = QtWidgets.QLabel()
        label.setObjectName("bannerPlace")
        label.setTextFormat(Qt.TextFormat.RichText)
        self.banner_labels.append(label)
        row.addWidget(label)
        row.addStretch(1)
        # Ring, Bluetooth, Wi-Fi and then the battery (3.65), which is placed by hand in the seat kept for it.
        banner.place_label, banner.pin, banner.icons = label, pin, []
        # The time, in a digital clock's figures, next to the ring (3.66).
        banner.clock = banner_icons.DigitalClock(
            self.px(CLOCK_PX), lambda: "white" if theme.palette().dark else theme.palette().ink)
        row.addWidget(banner.clock, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(self.px(CLOCK_GAP))
        for kind in ("ring", "bluetooth", "wifi"):
            sign = banner_icons.Icon(kind, self.px(76), self.px(battery_shown.Mark.TALL), self.px, theme.palette)
            if kind == "ring":
                sign.setEnabled(False)
            else:
                sign.clicked.connect(lambda _=False, which=kind: self.open_from_the_strip(which))
            banner.icons.append(sign)
            row.addWidget(sign, 0, Qt.AlignmentFlag.AlignVCenter)
        banner.seat = QtWidgets.QWidget()
        banner.seat.setObjectName("batterySeat")
        banner.seat.setFixedSize(self.px(battery_shown.Mark.SEAT), 1)
        banner.seat.hide()                      # until there is a battery to sit in it
        row.addWidget(banner.seat)
        row.addSpacing(self.px(battery_shown.Mark.AFTER))
        if gear and self.needs_a_gear:
            # Red, the colour everything you press is in: Menu, Main screen, the leave buttons.
            cog = GearButton(self.px(52), QtGui.QColor(BRICK))
            cog.setToolTip(self.t("home.settings"))
            cog.pressed_signal.connect(self.open_settings)
            row.addWidget(cog)
            row.addSpacing(self.px(16))
        if home:
            # On the sub screens the way back lived on the screen itself, and once the banner
            # went in above it there was nowhere for it to sit. It belongs up here with the
            # other things that are true wherever you are.
            #
            # LAST IN THE ROW AND SQUARE, hard against the right edge of the strip. It used to
            # sit before the cog as a wide lozenge; the strip is taller now, so there is room
            # for a square that is easier to hit than a thin bar and sits where a hand already
            # goes.
            #
            # A HOUSE RATHER THAN WORDS SINCE 2.26, because the words never fitted the square.
            # They were broken over two lines and balanced by letter count, as well as anything
            # could -- and it was not enough: measured on the button, "Main screen"
            # overran a 70px square by 27px and the Russian by 57, in eight of the ten
            # languages this mat speaks. Shrinking them in meant 13px lettering in Spanish,
            # French, Portuguese and Russian, on the one button that has to be found from
            # across a room. Harry had seen it as "Main creen" on the glass since 2.19.
            #
            # The words stay on the button where they cost nothing and still help: as its
            # accessible name and its tooltip, so a screen reader and a long press both still
            # say where it goes, in the language the mat is set to.
            row.addWidget(self.way_home_button(), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            # Only the front door is built without a way home, and the power key takes its place.
            row.addWidget(self.power_button(), 0, Qt.AlignmentFlag.AlignVCenter)
        # NOT IN THE ROW: the middle of the strip is the middle of the screen, whatever stands at either end.
        banner.now_label = QtWidgets.QLabel(banner)
        banner.now_label.setObjectName("bannerText")
        banner.now_label.setTextFormat(Qt.TextFormat.RichText)
        banner.fitter = StripFitter(self, banner)
        banner.installEventFilter(banner.fitter)
        self.light_the_signs(banner)
        self.battery.mark(banner, label)
        # Filled in now rather than at the next tick: see write_the_times. A strip built
        # between ticks -- which is every strip but the mosque's -- would otherwise come up
        # blank, and on a prayer's units that is a new one every time an arch is touched.
        self.write_the_times()
        return banner

    def build_corner(self) -> QtWidgets.QWidget:
        """What the big screen shows when something is chosen on the 7": the list of surahs,
        one of them open, or -- for the two sections not filled in yet -- a plain word to that
        effect rather than an empty screen that looks broken."""
        stack = QtWidgets.QStackedWidget()
        stack.setObjectName("corner")

        self.surah_list = SurahList(self, self.quran)
        self.surah_list.chose.connect(self.rooms.open_from_the_list)
        stack.addWidget(self.surah_list)

        self.reader = Reader(self, self.quran)
        self.reader.back.connect(self.rooms.leave_the_reader)
        stack.addWidget(self.reader)

        room = self.rooms.build_room()
        if room is not None:
            stack.addWidget(room)

        # The two shorter sections. Same widgets for both, told apart by which file they read
        # and what the list is headed.
        self.section_lists: dict[str, PassageList] = {}
        self.section_readers: dict[str, PassageReader] = {}
        for name, source in (("duas", self.duas), ("kalima", self.kalima),
                             ("hadith", self.sayings)):
            listing = PassageList(self, source, self.t(f"corner.{name}"))
            listing.chose.connect(lambda i, n=name: self.open_passage(n, i))
            stack.addWidget(listing)
            self.section_lists[name] = listing

            reader = PassageReader(self, source)
            reader.back.connect(lambda n=name: self.open_section(n))
            stack.addWidget(reader)
            self.section_readers[name] = reader

        # The kalima are chosen off a mosque with six arches rather than a list, so the sub
        # menu looks like the front door. The list is still there behind it, and is what shows
        # if the drawing is missing.
        # The du'as are chosen by kind before they are chosen by name: eighteen tiles, and
        # behind each only the du'as filed under it. Without the drawing this falls back to
        # the plain list, which is what the mat did before there was a menu.
        self.dua_menu = DuaMenu(self)
        if self.dua_menu.ready:
            self.dua_menu.chose.connect(self.open_dua_category)
            stack.addWidget(self.dua_menu)
        else:
            self.dua_menu.deleteLater()
            self.dua_menu = None

        # The sayings are chosen the same way: twelve headings off Harry's drawing, and behind
        # each one only the hadiths filed under it. Same widget as the du'a menu, four across
        # instead of six and pointed at its own folder.
        self.hadith_menu = DuaMenu(self, names=SAYINGS, folder="hadith-menu",
                                   across=SAYINGS_ACROSS)
        if self.hadith_menu.ready:
            self.hadith_menu.chose.connect(self.open_saying_category)
            stack.addWidget(self.hadith_menu)
        else:
            self.hadith_menu.deleteLater()
            self.hadith_menu = None

        # THE STUDY (3.39) is what the Hadith tile opens. The drawn headings and the board above
        # are what a mat that cannot draw it opens instead.
        study = self.rooms.build_study()
        if study is not None:
            stack.addWidget(study)
        house = self.rooms.build_house()
        if house is not None:
            stack.addWidget(house)

        # THE SIX KALIMA ARE CHOSEN OFF ONE PICTURE since 2.87, not off the mosque's six arches.
        # Harry, 12 December 2026: "I want to remove the main 6 kalima page with the 6 doors and
        # instead replace it with the image supplied in the zip ... I want each tile to be
        # clickable and proceed to the page that was already wired previously." Each column opens
        # the page the matching arch opened. The arches are kept as the fallback, for a mat whose
        # update brought the code and not the pictures: that one still has a way in.
        self.arch_menus: dict[str, ArchMenu] = {}
        self.kalima_picture = KalimaPicture(self)
        if self.kalima_picture.ready:
            self.kalima_picture.chose.connect(self.chose_a_kalima)
            self.kalima_picture.back.connect(self.open_the_knowledge_menu)
            self.kalima_picture.give_it_a_key(self.section_readers["kalima"].story)
            stack.addWidget(self.kalima_picture)
        else:
            self.kalima_picture.deleteLater()
            self.kalima_picture = None
            menu = ArchMenu(self, "kalima", Fonts.english_family)
            if menu.ready:
                menu.chose.connect(lambda n: self.open_passage("kalima", n - 1))
                stack.addWidget(menu)
                self.arch_menus["kalima"] = menu
                self.catch_up_with_the_sky(menu.mosque)
            else:
                menu.deleteLater()

        # The du'as of one kind are shown on a board rather than in a list, two at a time,
        # and walked with the same pair of chevrons as the sayings. They were dealt off a
        # shuffled bag until 1.69: a kind holds two to five, so the bag worked, but "a
        # different two each visit" and "the two I was reading a moment ago" are different
        # things to want and the second is the one you want when you are stood on a mat.
        self.dua_board = DuaBoard(self, self.duas)
        self.dua_board.chose.connect(lambda n: self.open_passage("duas", n))
        stack.addWidget(self.dua_board)

        # The children's games. The sheet is drawn for eighteen tiles and eleven of them now
        # carry a game's name and picture, but only the ones BUILT here are asked for, so the
        # rest are drawing and not buttons: a child pressing one gets nothing, which is the
        # truth. The alternative -- wiring all eleven and showing "not filled in yet" -- tells
        # a child they pressed the right thing and the mat let them down.
        #
        # WATCH THE TILE NAMES. The sheet Harry drew for 1.89 moved every one of them: the box
        # the menu used to call "wudu" is now the Prayer Game and the box it called "game" is
        # Qibla Quest, because Wu'du has gone to the Knowledge menu. assets/children/menu.json
        # was renamed to follow the pictures, and tools/check_menu_names.py now reads the
        # words out of the drawing and refuses a menu whose names have drifted from them.
        self.games: dict[str, QtWidgets.QWidget] = {}
        # In the order Harry drew them on the sheet, so the registry reads like the menu.
        # Six games were taken out in October 2026: Charity Counter, Mosque Manners, Ramadan
        # Calendar, Arabic Letter Match, Tasbih Counter and Islamic Pattern Builder. Four of
        # them put an Islamic name on a secular drill -- Tasbih Counter asked which strand had
        # seven beads, Ramadan Calendar asked what came after 29, Islamic Pattern Builder
        # offered circle, square, triangle and diamond. A child who finished them had counted
        # and matched shapes, and the mat had told him he was doing something else. Arabic
        # Letter Match and Mosque Manners did teach something, and may come back built properly
        # -- five of twenty-eight letters as three-way multiple choice was not that.
        # BUILT ON FIRST OPEN, not here. Until 1.97 this loop constructed every game while the
        # window was being built, and the three dual-touch games added in 1.97 made that
        # expensive enough to matter: between them they hold 119 MB of QPixmaps -- five jigsaw
        # pictures at 1600x900, five prayer-day scenes, three maze masks -- and all of it was
        # allocated on a mat whose owner might never open the children's menu. This project has
        # paid that bill before; FrontDoor carries the note about a menu that cost 135 MB by
        # keeping its scaled frames.
        #
        # What made it eager was READINESS. A game whose picture is the question is left off
        # the menu when the picture is not installed, and the only way to ask used to be to
        # build the screen and read its .ready. So each class now answers playable(assets) from
        # the FILESYSTEM instead -- a picture is a file, and whether a file is there is not a
        # question that needs a widget. The tile can then be offered or withheld without
        # building anything, and the widget waits until a child presses it.
        #
        self.game_builders: dict[str, type] = {}
        # The sheet's order. A box with no builder here is one of the 3D games, which
        # salaah/explorer.py makes: Time Keeper, Light to the Ka'bah, Living Jigsaws, the
        # Bridge of Salaah, Build upon Five and Walk to the Mosque.
        tiles = []
        for tile, build in (("timekeeper", None),
                            ("qiblaquest", None),
                            ("jigsaw", None),
                            ("bridge", None),
                            ("pillars", None),
                            ("mosque", None),
                            ("lightletters", LightLettersScreen),
                            ("starrally", StarRallyScreen)):
            if build is not None:
                playable = getattr(build, "playable", None)
                if playable is not None and not playable(self.assets):
                    continue
                self.game_builders[tile] = build
            tiles.append(tile)
        tiles += CHILDREN_PAGE_2
        # UMRAH AND HAJJ EXPLORER, moved here from Knowledge at 3.46. Harry, 27 December 2026:
        # "it is better suited here, there is plenty of tiles available."
        tiles += ("umrahexplorer", "hajjexplorer")
        # And Mosque Explorer after them, at 3.64: "move mosque explorer in knowledge section to children section".
        tiles.append("explorer")

        self.children_menu = DuaMenu(self, names=tuple(tiles), folder="children",
                                     across=6, paged=True)
        if self.children_menu.ready and tiles:
            self.children_menu.chose.connect(self.open_from_the_children_menu)
            stack.addWidget(self.children_menu)
        else:
            self.children_menu.deleteLater()
            self.children_menu = None

        # Knowledge: one tile, Wu'du, on a sheet drawn for eighteen. It is the way back to
        # the wu'du steps now that the children's menu is eleven games and has no Wu'du on it
        # -- without this there is no route to them from anywhere in the app.
        #
        # The film is Harry's children's launcher with the Prayer Game tile rubbed out, because
        # the one-tile sheet does not exist yet and the prayer game has moved under Children.
        # The square it leaves is the drawing's own empty square. When a real Knowledge sheet
        # arrives it goes in over the top with tools/swap_menu_film.py like any other.
        # And the six kalima beside it since 2.80: Harry moved their tile here from the du'a menu,
        # where it was the eighteenth square and not a kind of du'a. The tile is drawn into the
        # films by tools/move_kalima_tile.py; the "kalima" box in menu.json is where it sits.
        # And the five topics since 2.83, after them in the order they were drawn: the pillars,
        # the six articles of faith, Ramadan, the Prophet's life and the 99 names. Six across, as
        # the sheet is, so that is how the tiles are laid out here.
        self.knowledge_menu = DuaMenu(self, names=KNOWLEDGE_TILES, folder="knowledge-menu",
                                      across=6, paged=True)
        if self.knowledge_menu.ready:
            self.knowledge_menu.chose.connect(self.chose_from_the_knowledge_menu)
            stack.addWidget(self.knowledge_menu)
        else:
            self.knowledge_menu.deleteLater()
            self.knowledge_menu = None

        self.add_the_page_arrows()

        # THE PROPHETS MENU (3.06). Harry, 17 December 2026: "consolidate all the prophets into its own
        # menu... a 10 grid menu, Prophet Muhammad included... a nice Arabic font of their name, the
        # translation underneath." A grid of stills, two rows of five, under the same banner Wu'du wears;
        # Back goes to the Knowledge menu. The three empty places are empty: nothing is drawn or touchable.
        self.prophets_menu = DuaMenu(self, names=PROPHETS, folder="prophets-menu", across=5,
                                     title=banner_title(self.assets, "prophets", self.settings.lang, ""))
        if self.prophets_menu.ready:
            for tile in self.prophets_menu.tiles:
                tile.blank_when_pressed = True
            self.prophets_menu.banner.without_arrows()
            self.prophets_menu.back.connect(self.open_the_knowledge_menu)
            self.prophets_menu.chose.connect(self.chose_a_prophet)
            stack.addWidget(self.prophets_menu)
        else:
            self.prophets_menu.deleteLater()
            self.prophets_menu = None
        #: Where the topic on screen was opened from, so Back returns to the right menu.
        self.topic_from = "knowledge"

        self.topic_screen = TopicScreen(self)
        self.topic_screen.back.connect(self.leave_a_topic)
        stack.addWidget(self.topic_screen)

        # The same board for the sayings, with the play mark carried down beside the
        # translation rather than sitting over the Arabic.
        self.hadith_board = DuaBoard(self, self.sayings, sayings=True)
        self.hadith_board.chose.connect(lambda n: self.open_passage("hadith", n))
        stack.addWidget(self.hadith_board)

        # Radio: a handful of stations, played straight off the internet. It replaced the
        # nasheed shelf in 1.70 -- see the note at the top of radio.py for why a receiver
        # suits this mat where a library never could.
        # No way back off it since 1.75, and no heading: the 7" panel is showing the menu the
        # whole time this is up, so the way out is already under the hand that opened it.
        self.radio_screen = RadioScreen(self, self.stations)
        self.radio_screen.wifi.connect(self.open_wifi)
        stack.addWidget(self.radio_screen)

        # Local and the World (3.41): a picture map of the mosques near this mat, and a globe
        # that turns under a finger.
        self.rooms.build_outdoors()
        for new in (self.rooms.near, self.rooms.world):
            if new is not None:
                stack.addWidget(new)

        self.corner_soon = self.page_soon()
        stack.addWidget(self.corner_soon)

        # The turning globe of before, only where the new one cannot be drawn. Built here rather
        # than when it is first touched, because it holds a film.
        self.world_page = None
        self.world_screen = None if self.rooms.world is not None else self.page_world()
        if self.world_screen is not None:
            stack.addWidget(self.world_page)
        return stack

    def page_world(self):
        """The turning globe, with the way to the Kaaba drawn on it. None if the film is not on
        this mat, and then the tile lands on the empty screen as it did before."""
        from .worldscreen import WorldScreen
        page, lay = self.page("", "")
        blank = next(x for x in page.findChildren(QtWidgets.QLabel) if x.objectName() == "h1")
        blank.hide()

        # NOTHING ON THE PAGE BUT THE GLOBE AND THE TALLY BESIDE IT, as of 1.76. The heading
        # ("MySalaah Community") and the Back button have both gone at Harry's asking, and the
        # globe has the room they were taking: the two rows between them were about 215 points
        # of a 1008-point screen, and the globe's size is whatever height is left over after
        # everything else on the page, so taking them off is most of the 25% he asked for.
        #
        # The way out is the 7" panel, which is showing the menu the whole time this is up --
        # the same reason the radio screen could lose its Back button in 1.75.
        #
        # Tight margins for the same reason: every point not spent on the edge of the page is
        # a point of globe. On a 7" panel there is not much to go round at all.
        lay.setContentsMargins(self.px(28), self.px(12), self.px(28), self.px(12))
        lay.setSpacing(self.px(6))

        screen = WorldScreen(self, page, lay)
        if not screen.there:
            page.deleteLater()
            return None
        self.world_page = page
        return screen

    def page_soon(self) -> QtWidgets.QWidget:
        """The screen a tile with nothing behind it yet lands on.

        It carries the strip above it like every other Knowledge screen, and it is headed with
        the name of the tile that was touched rather than one title for all of them -- so it
        says which of the three it is, not merely that something is missing.
        """
        w, lay = self.page("", "")
        # The page's own heading is emptied and the name goes in a plate of its own, centred
        # at the top: white, filled, black letters.
        blank = next(x for x in w.findChildren(QtWidgets.QLabel) if x.objectName() == "h1")
        blank.hide()
        plate = QtWidgets.QHBoxLayout()
        # Left, like the world screen's. A heading centred over an empty page has nothing to
        # be centred on.
        self.soon_title = QtWidgets.QLabel("")
        self.soon_title.setObjectName("namePlate")
        self.soon_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        plate.addWidget(self.soon_title)
        plate.addStretch(1)
        lay.insertLayout(0, plate)

        lay.addStretch(1)
        said = QtWidgets.QLabel(self.t("corner.not_yet"))
        said.setObjectName("settingHead")
        said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        said.setWordWrap(True)
        lay.addWidget(said)
        lay.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        # Back rather than Main screen: you got here from somewhere one step away -- the kinds
        # of du'a, usually -- and being thrown out to the front door to try the next one is a
        # long way round.
        back = no_focus(QtWidgets.QPushButton(self.t("corner.back")))
        # One name, not two. It set "backButton" and then "bigBack" on the next line, so the
        # first did nothing at all -- found while reading this for the 2.68 sizing and tidied
        # rather than left to confuse the next person.
        back.setObjectName("bigBack")
        back.clicked.connect(self.leave_the_empty_screen)
        self.soon_back_button = back
        row.addWidget(back)
        lay.addLayout(row)
        return w

    # Where Back goes from the empty screen. Set when it is opened, so the button leads back
    # the way the person came rather than always to the same place.
    soon_back = None

    def leave_the_empty_screen(self) -> None:
        where = self.soon_back
        if where is None:
            self.go_home()
            return
        where()

    def chose_on_the_small_screen(self, which: str) -> None:
        """A tile was touched on the 7in. Most of them open something to read; Settings is the
        one that is not a reading, so it goes its own way rather than being bent into one."""
        if which == "settings":
            if self.playing or self.asleep:
                return
            self.stir()
            self.open_settings()
            return
        self.open_corner(which)

    def open_corner(self, which: str) -> None:
        """Something was touched on the 7". Open it on the big screen -- unless a prayer is
        going on, when the big screen is busy and the touch is almost certainly a stray knee."""
        if self.playing or self.asleep:
            return
        self.stir()
        # LEAVING THE BOOK STOPS THE RECITATION, and the side menu is leaving the book.
        #
        # Harry: "i was playing the qu'ran and i clicked on another menu option on the side
        # menu, the app carried on as normal but the qu'ran carried on playing, it shouldn't
        # do". He is right, and the rule was already written down -- put_it_all_down says
        # "leaving the book stops the recitation" -- it was just never applied to this door.
        # Menu in the banner went through it and the 7in tiles did not, so the same act of
        # leaving behaved differently depending on which way you left.
        #
        # Not put_it_all_down itself: that also drops the session, stops the veil, closes the
        # compass and hands the 7in back, and the 7in is the very thing being pressed. Only
        # the voices are put down here, which is what "it shouldn't do" asks for.
        self.quieten()
        # Not a section: the way to the five prayers, where the six kalima used to sit. Straight
        # to the arches rather than out to the front door -- a tile with a prayer mat on it and
        # the word Salaah should land on the prayers, not on the screen you came in by.
        if which == "salaah":
            return self.go_to_prayers()
        if which == "quran" and self.quran.there:
            if not self.rooms.enter_the_room():
                self.open_corner_list()
            return
        # The kinds are worth offering only if there is something behind them. On a mat whose
        # assets were half copied there are no du'as at all, and eighteen tiles that every one
        # of them lands on "nothing here yet" is a worse answer than saying so once.
        if which == "duas" and self.rooms.enter_the_house():
            return
        if (which == "duas" and getattr(self, "dua_menu", None) is not None
                and self.section_lists["duas"].passages.items):
            self.open_the_kinds_of_dua()
            return
        if which == "hadith" and self.rooms.enter_the_study():
            return
        if (which == "hadith" and getattr(self, "hadith_menu", None) is not None
                and self.section_lists["hadith"].passages.items):
            self.open_the_kinds_of_saying()
            return
        if which == "knowledge" and getattr(self, "knowledge_menu", None) is not None:
            self.deal_afresh(self.knowledge_menu)
            self.open_the_knowledge_menu()
            return
        if which == "children" and getattr(self, "children_menu", None) is not None:
            self.deal_afresh(self.children_menu)
            self.open_the_children_menu()
            return
        if which in self.section_lists and self.section_lists[which].passages.items:
            self.open_section(which)
            return
        if which == "world" and self.rooms.enter_world():
            return
        if which == "world" and getattr(self, "world_screen", None) is not None:
            self.open_world()
            return
        if which == "local" and self.rooms.enter_near():
            return
        if which == "radio" and getattr(self, "radio_screen", None) is not None:
            # Always opens, with or without a connection: the screen says what is wrong and
            # offers the way to fix it, which is more use than a tile that does nothing.
            self.radio_screen.retitle()
            self.radio_screen.shuffle()
            self.corner_screen.setCurrentWidget(self.radio_screen)
            self.stack.setCurrentWidget(self.corner_page)
            return
        # Anything with nothing behind it yet -- the three new tiles, or one of the three old
        # ones whose content is missing -- lands here, named.
        self.soon_title.setText(self.t(f"corner.{which}") if which else "")
        self.soon_back = self.go_home        # nothing behind these tiles to go back to
        self.corner_screen.setCurrentWidget(self.corner_soon)
        self.stack.setCurrentWidget(self.corner_page)

    def open_world(self) -> None:
        # Nothing left on the page to relabel -- the heading and the Back button went in
        # 1.76 -- but the words beside the globe follow the language, and retell writes them.
        self.world_screen.retell()
        self.corner_screen.setCurrentWidget(self.world_page)
        self.stack.setCurrentWidget(self.corner_page)

    def open_corner_list(self) -> None:
        self.surah_list.to_the_top()
        self.corner_screen.setCurrentWidget(self.surah_list)
        self.stack.setCurrentWidget(self.corner_page)

    def quieten(self) -> None:
        """Stop every voice, and nothing else.

        The two lines that open put_it_all_down, lifted out so that leaving by the 7in can use
        them without also dropping the session and handing the small screen back. Both callers
        are "the listener has gone somewhere else", which is the only thing that matters to a
        voice.

        IT SAID "EVERY VOICE" AND MEANT TWO OF THE THREE. The prayer's own recitation -- the
        words of the step being shown, which is the voice a child is most likely to have
        running -- was not among them, so pressing Home part way through a prayer left it
        talking to an empty room. Harry, 20 November 2026: "in prayer steps, during the pray
        sequence & when audio is playing, when home button is pressed, audio continues, it
        should stop straightaway."
        """
        if hasattr(self, "reader") and self.reader.reciting:
            self.reader.stop_reciting()
        self.hush_passages()
        # AND THE PRAYER'S OWN VOICE. stop_audio and not recitation.stop() alone, because the
        # highlight that runs along the words is driven by timers following that recording:
        # stopping the sound and leaving them going lights up words nobody is saying.
        #
        # Safe on the 7in route as well, which is the other caller. open_corner returns at its
        # first line while a prayer is on -- the big screen is busy and the touch is a stray
        # knee -- so the only recitation this can reach from there is one that is not part of a
        # prayer at all.
        if hasattr(self, "recitation"):
            self.stop_audio()

    def hush_passages(self) -> None:
        """Stop a kalima part way through. Leaving the screen, the call to prayer and shutting
        down all go through here, so a voice is never left talking to an empty room."""
        for reader in getattr(self, "section_readers", {}).values():
            if reader.saying:
                reader.stop_saying()
            if getattr(reader, "story", None) is not None:
                reader.story.stop()
        for board in self.boards():
            if board.saying:
                board.stop_saying()
        if getattr(self, "topic_screen", None) is not None and not sip_deleted(self.topic_screen):
            self.topic_screen.story.stop()
        rooms = getattr(self, "rooms", None)
        if rooms is not None:
            rooms.hush_the_house()
            rooms.hush_the_world()

    def boards(self) -> list:
        """The two-column screens: the du'as' and the sayings'. Both can be reading aloud."""
        return [b for b in (getattr(self, "dua_board", None),
                            getattr(self, "hadith_board", None)) if b is not None]

    def saying_a_passage(self) -> bool:
        """Is anything being listened to that the screens should stay on for?

        The boards count: going to sleep over a du'a is as rude as going to sleep over a
        surah. The radio does not, and that is deliberate -- a station plays until somebody
        turns it off, so a mat that cannot go dark while it is on is a mat left bright all
        evening. Sleep stops the panels and leaves the sound alone; see RadioScreen.saying.
        """
        radio = getattr(self, "radio_screen", None)
        return (any(r.saying for r in getattr(self, "section_readers", {}).values())
                or self.kalima_story() is not None
                or any(b.saying for b in self.boards())
                or (getattr(self, "topic_screen", None) is not None and self.topic_screen.story.telling)
                or self.rooms.saying_a_dua
                or (radio is not None and radio.saying))

    def open_section(self, which: str) -> None:
        """Back out of a du'a or a saying lands on the board it came from; the kalima have
        their arches."""
        for name, board in (("duas", getattr(self, "dua_board", None)),
                            ("hadith", getattr(self, "hadith_board", None))):
            if which == name and board is not None and board.only:
                self.corner_screen.setCurrentWidget(board)
                self.stack.setCurrentWidget(self.corner_page)
                return
        if which == "kalima" and getattr(self, "kalima_picture", None) is not None:
            self.kalima_picture.show_it()
            self.corner_screen.setCurrentWidget(self.kalima_picture)
            self.stack.setCurrentWidget(self.corner_page)
            return
        menu = self.arch_menus.get(which)
        if menu is not None:
            self.corner_screen.setCurrentWidget(menu)
            self.stack.setCurrentWidget(self.corner_page)
            return
        listing = self.section_lists.get(which)
        if listing is None:
            return
        listing.to_the_top()
        self.corner_screen.setCurrentWidget(listing)
        self.stack.setCurrentWidget(self.corner_page)

    def open_the_kinds_of_dua(self) -> None:
        """The eighteen tiles. This is where the Du'as tile lands; Back out of a du'a returns
        to the list it came from, so getting here again is a fresh touch of the tile."""
        self.corner_screen.setCurrentWidget(self.dua_menu)
        self.stack.setCurrentWidget(self.corner_page)

    def open_dua_category(self, cat: str) -> None:
        """A kind of du'a was touched. Show the ones filed under it -- or, if none are, say so
        under that kind's own name rather than opening an empty list."""
        if self.playing or self.asleep:
            return
        self.stir()
        listing = self.section_lists.get("duas")
        named = self.t(f"dua.{cat}")
        if listing is None or not any(cat in item.cats for item in listing.passages.items):
            self.soon_title.setText(named)
            self.soon_back = self.open_the_kinds_of_dua
            self.corner_screen.setCurrentWidget(self.corner_soon)
            self.stack.setCurrentWidget(self.corner_page)
            return
        self.dua_board.show_only(cat, named)
        self.dua_board.to_the_top()
        self.corner_screen.setCurrentWidget(self.dua_board)
        self.stack.setCurrentWidget(self.corner_page)

    def open_the_kinds_of_saying(self) -> None:
        """The twelve headings. Where the Hadith tile lands."""
        self.corner_screen.setCurrentWidget(self.hadith_menu)
        self.stack.setCurrentWidget(self.corner_page)

    def open_saying_category(self, cat: str) -> None:
        """A heading was touched. The sayings filed under it, two to a row."""
        if self.playing or self.asleep:
            return
        self.stir()
        listing = self.section_lists.get("hadith")
        named = self.t(f"saying.{cat}")
        if listing is None or not any(cat in item.cats for item in listing.passages.items):
            self.soon_title.setText(named)
            self.soon_back = self.open_the_kinds_of_saying
            self.corner_screen.setCurrentWidget(self.corner_soon)
            self.stack.setCurrentWidget(self.corner_page)
            return
        self.hadith_board.show_only(cat, named)
        self.hadith_board.to_the_top()
        self.corner_screen.setCurrentWidget(self.hadith_board)
        self.stack.setCurrentWidget(self.corner_page)

    def chose_from_the_knowledge_menu(self, name: str) -> None:
        """Wu'du opens its steps; the six kalima open their arches."""
        if self.playing or self.asleep:
            return
        self.stir()
        if name == "kalima":
            return self.open_section("kalima")
        if name == "prophets":
            return self.open_the_prophets_menu()
        if name in TOPICS:
            return self.open_topic(name)

    #: The 3D games (3.34, 3.35), each made the first time its tile is touched: by the name of
    #: the tile. See salaah/explorer.py.
    walks: dict = {}

    def open_a_walk(self, tile: str) -> None:
        """One of the 3D games. A mat that cannot run it says so and stays where it is."""
        try:
            from . import explorer
            kind = explorer.BY_TILE[tile]
            explorer.load(kind.PACKAGE)
        except ImportError as why:
            print(f"{tile}: {why}", file=sys.stderr)
            return self.say_it_cannot_run()
        if tile not in self.walks:
            self.walks = dict(self.walks, **{tile: kind(self)})
        self.walks[tile].open()

    @property
    def explorer(self):
        """Mosque Explorer, once it has been made."""
        return self.walks.get("explorer")

    def open_the_explorer(self) -> None:
        self.open_a_walk("explorer")

    def say_it_cannot_run(self) -> None:
        self.say("", title="explorer.broken")
        box = self.notice
        box.choose("", ((self.t("challenge.ok"), box.accept, False),))

    def close_the_explorer(self) -> None:
        """A 3D game draws over everything, so whatever wants the screen closes it first.
        So do the walk into the mosque and the Qur'an room's movement (3.38)."""
        self.rooms.stop_moving()
        self.rooms.hush_the_world()     # the globe turns on a window of its own too (3.41)
        for walk in self.walks.values():
            walk.close()

    def chose_a_kalima(self, n: int) -> None:
        """A column of the six kalima picture was touched: the page its arch used to open."""
        if self.playing or self.asleep:
            return
        self.stir()
        self.open_passage("kalima", n - 1)

    def chose_a_prophet(self, name: str) -> None:
        """A tile of the Prophets menu: that prophet's topic, whose Back returns here."""
        if self.playing or self.asleep:
            return
        self.stir()
        if name in PROPHETS:
            self.open_topic(name, "prophets")

    def open_the_prophets_menu(self) -> None:
        """The Prophets tile of the Knowledge menu lands here. Without the drawing (a mat that has
        not got it) it stays on the Knowledge menu rather than showing nothing."""
        if getattr(self, "prophets_menu", None) is None:
            return
        self.prophets_menu.retitle(banner_title(self.assets, "prophets", self.settings.lang, ""))
        self.corner_screen.setCurrentWidget(self.prophets_menu)
        self.stack.setCurrentWidget(self.corner_page)

    def leave_a_topic(self) -> None:
        """Back from a topic: to the Prophets menu if that is where it was opened, else Knowledge."""
        if self.topic_from == "prophets" and getattr(self, "prophets_menu", None) is not None:
            return self.open_the_prophets_menu()
        self.open_the_knowledge_menu()

    def open_topic(self, name: str, came_from: str = "knowledge") -> None:
        """One of the Knowledge topics, from its first page."""
        self.topic_from = came_from
        if self.topic_screen.open(name):
            self.corner_screen.setCurrentWidget(self.topic_screen)
            self.stack.setCurrentWidget(self.corner_page)

    def open_the_knowledge_menu(self) -> None:
        """Where the Knowledge tile lands: Wu'du, and room for what comes after it."""
        self.corner_screen.setCurrentWidget(self.knowledge_menu)
        self.stack.setCurrentWidget(self.corner_page)

    def open_the_children_menu(self) -> None:
        """The children's games. Where the Children tile lands, and where Exit comes back to.

        Gives the 7in back on the way. The three dual-touch games borrow it for their own
        panel, and a child who left a game and found the jigsaw's hint still sitting on the
        small screen would have no way to get rid of it.
        """
        if self.side is not None and getattr(self.side, "showing_game", False):
            self.side.show_idle()
        self.corner_screen.setCurrentWidget(self.children_menu)
        self.stack.setCurrentWidget(self.corner_page)

    def add_the_page_arrows(self) -> None:
        """< and > on every menu that is shown eight to a page (3.39, and both menus from 3.44)."""
        self.page_arrows: list = []
        folder = self.assets / "children" / "pager"
        for menu in (self.children_menu, self.knowledge_menu):
            if menu is None or menu.sheet is None or menu.sheet.pages < 2:
                continue
            for which, by in (("prev", -1), ("next", 1)):
                arrow = Arrow(menu, which, folder)
                arrow.clicked.connect(lambda _=False, m=menu, b=by: self.turn_the_page(m, b))
                self.page_arrows.append(arrow)

    def turn_the_page(self, menu, by: int) -> None:
        """< and >. The pages go round, so either arrow leads on."""
        if self.playing or self.asleep:
            return
        self.stir()
        menu.sheet.turn(by)

    def deal_afresh(self, menu) -> None:
        """Opened from the front: a new order, from the first page (3.44). Coming back from a
        topic or a game does not come through here, so things are where they were left."""
        if menu is not None and menu.sheet is not None:
            menu.sheet.shuffle()

    def open_from_the_children_menu(self, which: str) -> None:
        """A tile on the children's own menu. Only the games that can be played have tiles at
        all, so an unknown name here means the sheet and the registry have come apart -- do
        nothing rather than guess, which on this menu would open the wrong game."""
        from .explorer import BY_TILE
        if which in BY_TILE:
            if self.playing or self.asleep:
                return
            self.stir()
            return self.open_a_walk(which)
        if which not in self.game_builders:
            return
        self.open_a_game(which)

    def build_a_game(self, which: str):
        """The game behind a tile, built the first time it is pressed and kept after that.

        See the note in build_corner about why this is not done up front. Kept rather than
        rebuilt because a child goes in and out of the same game over and over, and because
        start_again() already puts a game back to round one -- a fresh widget each time would
        throw away nothing worth throwing away and churn the stack doing it.
        """
        screen = self.games.get(which)
        if screen is None:
            screen = self.game_builders[which](self)
            screen.leave.connect(self.open_the_children_menu)
            # Every game says so when it is won; what that LOOKS like is decided here, once,
            # rather than six times. See salaah/winning.py.
            if hasattr(screen, "won"):
                screen.won.connect(lambda s=screen: self.say_well_done(s))
            self.corner_screen.addWidget(screen)
            self.games[which] = screen
        return screen

    def open_a_game(self, which: str) -> None:
        """Any of the children's games, always from round one."""
        screen = self.build_a_game(which)
        # A FRESH VISIT LANDS SOMEWHERE NEW, where a game has somewhere to land. Harry, 28
        # November 2026: "in fact all the games should start on a random".
        #
        # IT TURNED OUT TO BE TWO GAMES, NOT ALL OF THEM, and that is worth writing down so
        # nobody goes looking for the other four. Pillar Match, Build the Salaah, Qibla Quest
        # and the prayer day journey all shuffle their contents on every single round already
        # -- they have been random since they were written. Only the jigsaw and the maze held
        # something fixed, because theirs is a choice of WHICH artwork or WHICH map rather
        # than an order to deal out, and both of those opened on the first in the list every
        # time. Those are the two he named.
        #
        # Asked here rather than in start_again, which is the New Game button: see either
        # screen's open_on_a_random_one for why that distinction matters to a speed run.
        fresh = getattr(screen, "open_on_a_random_one", None)
        if callable(fresh):
            fresh()
        screen.start_again()
        # The 7in is part of these games, not a decoration beside them: the jigsaw's hint, the
        # prayer-day question and its answer buttons, the maze's tally all live there. A game
        # that brought no companion leaves the 7in showing whatever it was showing.
        companion = getattr(screen, "companion", None)
        if companion is not None and self.side is not None:
            self.side.show_game(companion)
        self.corner_screen.setCurrentWidget(screen)
        self.stack.setCurrentWidget(self.corner_page)

    #: 3.53. Harry: "I had a popup that played after a game saying well done & audio clip. disable, don't remove."
    #: True brings the box and its phrases back.
    WELL_DONE = False

    #: The praise phrases, played in turn. Found on disk rather than listed here, so that
    #: adding a fourth recording to the folder is all it takes -- and so a mat that never
    #: received them shows the box in silence instead of failing to show it.
    PRAISE = "audio/praise"

    def praise_sounds(self) -> list[Path]:
        """The praise recordings, in a settled order so the turn-taking is the same each run."""
        folder = self.assets / self.PRAISE
        if not folder.is_dir():
            return []
        return sorted(p for p in folder.iterdir()
                      if p.is_file() and p.suffix.lower() == ".mp3")

    def next_praise(self) -> Path | None:
        """The next phrase, and move the turn on.

        IN TURN AND NOT AT RANDOM. Harry: "remember to play the next mp3 on the next one and
        in turn so, each phrase will get its turn rather than random choice, and user will
        hear all 3 at some point". Random would have been one line shorter and would let a
        child hear the same phrase four times running, which is the thing he asked against.
        """
        sounds = self.praise_sounds()
        if not sounds:
            return None
        chosen = sounds[self.praise_at % len(sounds)]
        self.praise_at = (self.praise_at + 1) % len(sounds)
        return chosen

    def say_well_done(self, screen) -> None:
        """The box on the big screen when a game is finished, and the phrase that goes with it.

        Harry: "there should be a box 'Well Done' and 2 boxes underneath 'Play again' & 'Exit'
        which will take user back to game menu". New Game rather than Play again because every
        pack already carries those words for the other games and nothing new had to be
        written in nine languages to say them.

        Nothing to read between the heading and the buttons: Notice.choose takes an empty
        message and leaves the box as a heading and the things to press, which is what the
        shutdown box does. The score stays where it already is, on the 7in panel behind.
        """
        if not self.WELL_DONE:
            return
        if screen is not self.game_in_front or self.asleep:
            # Won off-screen, which a test can do and a reshuffle might: no box for a screen
            # nobody is looking at, and nothing that makes a noise on a sleeping mat.
            return
        self.let_go_of_the_praise_box()
        # THE SHUTDOWN BOX'S SIZE, at Harry's asking, and the same reasoning applies: it is
        # pressed by a child from across a mat. [times] scales everything Notice draws --
        # border, margins, lettering, buttons -- through the px it is handed.
        big = (lambda n: self.px(n * self.SHUTDOWN_TIMES))
        box = Notice(self, big, self.t("corner.well_done"))
        box.choose("", ((self.t("praise.new_game"),
                         lambda: self.play_a_game_again(screen), False),
                        (self.t("praise.exit"), self.leave_a_finished_game, True)))
        self.praise_box = box
        box.show()
        sound = self.next_praise()
        if sound is not None:
            def speak() -> None:
                if self.praise_box is box:       # not if the box has gone in the meantime
                    self.praise.volume = self.settings.volume
                    self.praise.play(sound)
            wait = self.effects.wait_for_finish()   # after the game's own end sound (3.27)
            if wait:
                QtCore.QTimer.singleShot(wait, speak)
            else:
                speak()

    def let_go_of_the_praise_box(self) -> None:
        box, self.praise_box = self.praise_box, None
        if box is not None:
            box.close()
            box.deleteLater()

    def play_a_game_again(self, screen) -> None:
        self.let_go_of_the_praise_box()
        screen.start_again()

    def leave_a_finished_game(self) -> None:
        self.let_go_of_the_praise_box()
        self.open_the_children_menu()

    @property
    def game_in_front(self):
        """Whichever game is on the corner screen now, or None.

        Not "is the prayer game in front" any more. A ring press IS the whole of how a game is
        played, so this is what decides between playing a game and moving a prayer, and with
        three games behind the children's menu a press that always went to the prayer game
        would be a press into a screen nobody is looking at.
        """
        if self.stack.currentWidget() is not self.corner_page:
            return None
        now = self.corner_screen.currentWidget()
        return now if now in getattr(self, "games", {}).values() else None

    @property
    def game_open(self) -> bool:
        return self.game_in_front is not None

    def open_passage(self, which: str, index: int) -> None:
        reader = self.section_readers.get(which)
        if reader is None:
            return
        reader.open(index)
        self.corner_screen.setCurrentWidget(reader)
        self.stack.setCurrentWidget(self.corner_page)

    def the_sky(self):
        now = datetime.now()
        return theme.evening(*day_fraction(now, self.prayer_times(now)))

    def open_surah(self, number: int, verse: int = 1) -> None:
        self.reader.open(number)
        self.corner_screen.setCurrentWidget(self.reader)
        self.stack.setCurrentWidget(self.corner_page)
        if verse > 1:
            self.reader.show_verse(verse - 1)
        self.reader.pick_up(verse)
        self.rooms.sync()

    @property
    def reading(self) -> bool:
        return self.stack.currentWidget() is self.corner_page

    def pack_name(self, lang: str) -> str:
        pack = self.packs.get(lang)
        return pack.native_name if pack is not None else lang.upper()

    # The call to prayer, and going to sleep on its own

    GRACE = 120.0        # seconds after a prayer falls due that the call is still worth making

    def azaan_for(self, prayer: str) -> Path | None:
        """The call to play for this prayer, or None if there is no right one for it.

        Fajr has its own: the call at dawn carries a line the other four do not, so calling
        Fajr with the ordinary recording would be saying the wrong words. Until there was a
        Fajr recording the mat showed the notice and stayed silent, which was the honest way
        round; now there is one, so it speaks.
        """
        own = self.assets / "audio" / f"azaan-{prayer}.mp3"
        if own.is_file():
            return own
        if prayer == "fajr":
            return None                  # rather than the wrong words
        ordinary = self.assets / "audio" / "azaan.mp3"
        return ordinary if ordinary.is_file() else None

    @property
    def azaan_file(self) -> Path:
        """Kept for the four prayers that share the one recording."""
        return self.assets / "audio" / "azaan.mp3"

    def watch_the_temperature(self) -> None:
        """Keep the fan on while the SoC is hot, even though the mat has gone to sleep.

        The fan follows the app, which is what Harry asked for and is right nearly all of the
        time: the mat sleeps because nobody has touched it, and a Pi nobody is touching is a
        Pi that is barely working. Nearly all is not all. Sleep runs on a timer, and the mat
        can go to sleep partway through fetching an update -- at which point the app has
        stopped asking for air and the SoC has not stopped needing it.

        Never fatal, by the same rule as the light: see show_whether_the_mat_is_awake.
        """
        try:
            self.fan.check()
        except Exception as problem:       # a fan may never cost the mat its clock
            print(f"fan: {problem}", file=sys.stderr)
        try:
            self.heat.hear(self.fan.degrees())
        except Exception as problem:       # and neither may what is said about it
            print(f"heat: {problem}", file=sys.stderr)

    #: Which prayers have already been called today, kept outside the app folder because an
    #: update replaces the app folder and this has to live through one.
    CALLED_AT = Path.home() / ".salaah" / "called.json"

    def calls_already_made(self) -> dict[str, object]:        # noqa: D401 -- see below
        """What this mat has already called today, from whichever run of the app did it.

        THIS IS THE FIX FOR THE AZAAN PLAYING TWICE, so the reasoning is written out.

        A prayer is worth calling for GRACE seconds -- two minutes -- after it falls due, so
        that a mat which was busy, or whose clock jumped after an update, does not miss the
        prayer altogether. That is right and it stays.

        The guard against calling the same prayer twice was a dict built empty in __init__. It
        therefore guarded one RUN of the app, not one day. Anything that restarted the app
        inside those two minutes -- and run.sh restarts it after `sleep 2` whenever it exits
        non-zero -- came back with an empty dict, found the prayer still inside its window, and
        called it again. Harry heard it twice two seconds apart one day and a minute apart
        another, which is the restart taking different lengths of time, and most often around
        waking, which is when the display code runs and his main display sometimes does not
        come back.

        Written down, the rule becomes what it always claimed to be: once a day, whatever
        happens to the app in between. It does NOT stop the app restarting, and it is not meant
        to -- crash-log.txt is where that is chased.

        Kept deliberately small and dumb: a date per prayer, today's only, and any trouble
        reading it means an empty answer rather than an error. The worst a lost file can do is
        call a prayer twice, which is where this started; the worst a crash here could do is
        stop the mat, which is far worse.

        IT GOES THROUGH save_settings, like the settings file does. A mat built with
        save_settings=False is a mat that is not supposed to touch the disk -- which is every
        mat in the test suite. Without that, this wrote into the real ~/.salaah while the
        suite ran and handed one test's prayers to the next one, which is exactly what it did
        on the first run after it was written: two tests that had nothing to do with it went
        red because a window built in one of them had already called dhuhr in another.
        """
        if not self.save_settings:
            return {}
        try:
            said = json.loads(self.CALLED_AT.read_text(encoding="utf-8"))
            today = date.today()
            return {prayer: today for prayer, when in said.items()
                    if prayer in PRAYERS and when == today.isoformat()}
        except (OSError, ValueError, AttributeError):
            return {}

    def remember_the_call(self, prayer: str, day) -> None:
        """Write down that this prayer has been called, before making the call."""
        self.called[prayer] = day
        if not self.save_settings:
            return
        try:
            self.CALLED_AT.parent.mkdir(parents=True, exist_ok=True)
            self.CALLED_AT.write_text(
                json.dumps({p: d.isoformat() for p, d in self.called.items()
                            if hasattr(d, "isoformat")}),
                encoding="utf-8")
        except OSError:
            pass        # a read-only or full disk must not stop the call being made

    def check_the_hour(self) -> None:
        """Has a prayer just fallen due? Runs every fifteen seconds, asleep or awake.

        The grace period matters: the mat may have been busy, or the clock may have jumped
        after an update. Without it a prayer missed by a second is missed for the day. With it,
        a prayer missed by two minutes is not called at all -- which is right, because a call
        long after the time is worse than none.
        """
        if not self.settings.azaan:
            return
        # 3.18: NO CALL WHILE AN UPDATE IS BEING INSTALLED. One sounded during an install once.
        # It did no harm, but the install owns this thread and the screen, and a call opening its
        # own box and sound over "Installing update..." is one more thing in the way. Nothing is
        # marked as called, so if the update fails the call still goes out inside the grace
        # period and is skipped, as any late call is, after it.
        if self.updating:
            return
        now = datetime.now()
        times = self.prayer_times(now)
        for prayer in PRAYERS:
            due = times.get(prayer)
            if due is None or self.called.get(prayer) == now.date():
                continue
            late = (now - datetime.combine(now.date(), due)).total_seconds()
            if 0 <= late < self.GRACE:
                # Marked before calling, and written to disk in the same breath: once a day
                # even if something below goes wrong, AND once a day even if the app does not
                # live to see the end of the call. See calls_already_made.
                self.remember_the_call(prayer, now.date())
                self.call_to_prayer(prayer)
                return

    #: True from the moment an update starts downloading until it has failed or the app restarts.
    updating = False

    def call_to_prayer(self, prayer: str, woken: bool = False) -> None:
        """Wake the mat, say whose time it is, and give the call.

        Nothing happens if somebody is already praying. A call over the top of the prayer it is
        calling for would be absurd, and it is the one moment when an interruption is worst.
        """
        if self.playing or self.updating:
            return
        # Wherever it was -- asleep, in Settings, at the front door -- the call takes it to the
        # mosque. Waking on its own now comes back at the front door, so this can no longer
        # lean on wake() to land in the right place.
        #
        # THE MAIN SCREEN IS LET WAKE FIRST, if it was off: the mat's own speaker is at the end of the
        # same cable, and the first words of the call would go to a screen still asleep. [woken] is that
        # second time. If the mat has been put back to sleep in between, somebody did not want it.
        if self.asleep:
            if woken:
                return
            slow = self.main_is_off
            self.wake()
            if slow:
                self.when_the_main_screen_is_up(lambda: self.call_to_prayer(prayer, woken=True))
                return
        # A station playing when a prayer falls due is stopped before the muezzin starts.
        # Two things sounding at once is the worst version of this, and of the two it is not
        # the call that should give way.
        radio = getattr(self, "radio_screen", None)
        if radio is not None:
            radio.stop()
        # A match with another mat ends, and the friend is told why (3.25).
        self.end_any_challenge("pray")
        self.put_the_newer_version_away(self.UPDATE_BUSY_RETRY)
        self.effects.stop()          # nothing of a game sounds over the call (3.27)
        self.go_home()
        # Fajr has its own recording, because the call at dawn says something the others do
        # not. If a prayer has no recording the notice still appears on its own, so the mat
        # still says it is time rather than passing the moment in silence.
        sound = self.azaan_for(prayer)
        # The call itself on the screen -- the muezzin, the words, and what they mean -- when
        # the words are there to show. Otherwise the plain notice it always was, which says it
        # is time and nothing it cannot back up.
        self.let_go_of_the_box()
        if self.adhan.there:
            box = CallBox(self, prayer, sound.name if sound else "", self.adhan)
        else:
            box = Notice(self, self.px, self.t("call.title"))
            box.finish(self.t(f"prayer.{prayer}"), self.t("call.stop").upper())
        box.finished.connect(self.end_the_call)
        self.battery.charger.put_away()
        self.call_box = box
        self.rooms.azaan(True)
        box.show()
        if sound is not None:
            self.call.volume = self.settings.volume
            if self.call.play(sound):
                self.call_watch.start()

    @property
    def answering_the_shutdown(self) -> bool:
        """Whether the hold's question is the box on the screen now."""
        box = getattr(self, "shutdown_box", None)
        return (box is not None and box is self.notice and not sip_deleted(box)
                and box.isVisible())

    @property
    def calling(self) -> bool:
        """Whether the call to prayer is up on the screen right now."""
        box = getattr(self, "call_box", None)
        return box is not None and not sip_deleted(box) and box.isVisible()

    def watch_the_call(self) -> None:
        """Close the notice when the call ends of its own accord, so nobody has to dismiss it."""
        if self.call_box is not None and not self.call.playing:
            self.call_box.accept()

    def let_go_of_the_box(self) -> None:
        """Close and drop whatever box is up.

        It used to be enough to forget it: the old notice was a few labels and Qt collected it
        with the window. The box that replaced it carries a film, and five of those left over
        from five calls are five timers repainting widgets nobody can see -- and, on one of the
        two Qt kits, a crash on the way out. A mat runs for months and calls five times a day,
        so they have to be let go of as they finish, not at the end.
        """
        box, self.call_box = self.call_box, None
        if box is not None:
            box.close()
            box.deleteLater()

    def end_the_call(self, *_) -> None:
        """Stop, whether the call finished or somebody pressed the button."""
        self.call.stop()
        self.call_watch.stop()
        self.rooms.azaan(False)
        self.let_go_of_the_box()
        self.stir()
        # At Maghrib in Ramadan, the du'a for breaking the fast follows the call.
        here = self.special.now(datetime.now())
        if here is not None and here.count == "breaking" and self.stack.currentWidget() is self.welcome:
            self.open_the_iftar_dua()

    def stir(self) -> None:
        """Something happened. Start the going-to-sleep clock again from the top.

        A PRAYER GETS LONGER, NOT FOREVER. Until 2.71 a prayer was exempt outright, on the
        reasoning that mid-prayer the screen is being read rather than pressed. That is true
        of somebody praying and false of somebody who walked away, and the mat cannot tell
        the two apart -- so it stayed lit until the battery went.

        Harry, 4 December 2026: "someone leaving on prayer step screen and walking away will
        drain battery ... maybe increase time to 3 mins when on prayer steps screen".

        WHAT THE THREE MINUTES ACTUALLY MEASURE is the useful part. This clock restarts on
        every interaction, and ADVANCING A STEP IS ONE -- so it is not three minutes into the
        prayer, it is three minutes without the prayer moving on. Somebody in prostration is
        back well inside that; somebody in the kitchen is not.

        A FLOOR, not a fixed value: a mat told to sleep after ten minutes must not sleep
        faster during a prayer than it does anywhere else.
        """
        minutes = self.quiet_minutes()
        self.stirred = time.monotonic()
        if hasattr(self, "idle"):
            # IN SAVER IT LOOKS EVERY MINUTE, because how long it waits goes by the page that is open, and
            # that can change after the last press.
            self.idle.start(int((min(minutes, saver.MINUTES) if self.saver.on and minutes else minutes or NEVER_HOME) * 60_000))

    stirred = 0.0

    def quiet_minutes(self) -> int:
        """How long with nothing pressed before the mat sleeps, as things are now; 0 for never."""
        minutes = self.saver.minutes()
        if minutes and (self.playing or self.recitation_is_held()):
            minutes = max(minutes, PRAYER_QUIET_MINUTES)
        return minutes

    def maybe_sleep(self) -> None:
        """Nothing has been pressed for a while. Sleep -- unless that would be rude."""
        if self.asleep:
            return
        # The call is being listened to, and a message on screen is waiting to be answered.
        # Neither is idleness. A PRAYER IS NO LONGER ON THIS LIST -- it gets a longer clock in
        # stir() instead of an exemption, because an exemption cannot tell a child mid-prayer
        # from an empty room, and only one of those should keep the panels lit.
        if self.call_box is not None or self.notice is not None:
            return self.stir()
        # Somebody listening to a surah is not idle. Going to sleep over the recitation would
        # be the rudest possible moment to do it -- and that holds during a prayer too, which
        # is why this check comes after the prayer stopped being exempt rather than before.
        # ...BUT NOT A PAUSED ONE, since 2.86. Harry, 12 December 2026: "I was on quran recitation
        # and paused it and walked away, it did not go to sleep mode, it should after 3 mins? I
        # have something similar in salaah steps, replicate that rule here." A held voice is
        # silence, and silence on a mat nobody is at is what drains the battery. It gets the
        # prayer's three minutes as a floor (see stir), and sleep() lets go of the held voice.
        if ((hasattr(self, "reader") and self.reader.reciting) or self.saying_a_passage()) \
                and not self.recitation_is_held():
            return self.stir()
        if self.playing and self.something_is_sounding():
            return self.stir()
        minutes = self.quiet_minutes()
        if not minutes:
            return self.go_back_to_the_front_door()
        left = minutes * 60 - (time.monotonic() - self.stirred)
        if self.saver.on and left > 1:
            return self.idle.start(int(min(left, saver.MINUTES * 60) * 1000))
        self.warn_before_sleep()

    def go_back_to_the_front_door(self) -> None:
        """3.53. Harry: "if a mat is set to sleep never and after 15 minutes of no activity (unless radio is on)
        defaults to home page, rather than staying on its current page." Nothing that can be heard is cut off, and
        an update is left alone."""
        radio = getattr(self, "radio_screen", None)
        station = radio is not None and not sip_deleted(radio) and radio.playing is not None
        front = self.welcome if self.welcome is not None else self.home
        if station or self.updating or self.something_is_sounding():
            return self.stir()
        self.family.sign_out()
        if self.stack.currentWidget() is not front:
            self.go_home()
        self.stir()

    #: How long the "Entering sleep mode" box waits for a press before the mat sleeps (3.01).
    SLEEP_WARNING_FOR = 10_000       # milliseconds

    def warn_before_sleep(self) -> None:
        """The idle time is up: say so, and give a hand ten seconds to say no (3.01).

        Harry, 16 December 2026: "we have a auto sleep function if no activity, could I have a pop
        up box before it sleeps saying Entering sleep mode and a button to press to cancel, this
        popup will reset sleep timer, if no button is pressed when pop up box is on it will enter
        sleep".

        THE SHUTDOWN QUESTION'S OWN BOX, turned the other way about: that one takes silence for
        no, this one takes silence for yes. The countdown is parented to the box so that it goes
        with it (a loose timer reaching into a closed box takes the process down: see
        ask_to_shut_down), and what closed the box is remembered, because a box that vanished some
        other way -- the call to prayer let go of it, the language changed -- is not the mat
        being left alone and must not put it to sleep.
        """
        if self.asleep or self.notice is not None:
            return self.stir()
        self.say("", title="sleep.title", times=self.SHUTDOWN_TIMES)
        box = self.notice
        box.slept = False
        box.choose("", ((self.t("wifi.cancel").upper(), box.accept, False),))
        box.finished.connect(lambda *_: self.sleep_warning_over(box))
        countdown = QtCore.QTimer(box)
        countdown.setSingleShot(True)
        countdown.timeout.connect(lambda: self.nobody_answered(box))
        countdown.start(self.SLEEP_WARNING_FOR)
        self.sleep_box = box

    sleep_box = None

    @property
    def warning_of_sleep(self) -> bool:
        """Whether the "Entering sleep mode" box is the one on the screen now."""
        box = self.sleep_box
        return (box is not None and box is self.notice and not sip_deleted(box)
                and box.isVisible())

    def nobody_answered(self, box) -> None:
        """The ten seconds are up with no press: close the box and go to sleep."""
        if box is not self.notice or sip_deleted(box):
            return
        box.slept = True
        box.reject()

    def sleep_warning_over(self, box) -> None:
        """The box has closed. If nobody answered, sleep; whatever else closed it, stay awake and
        start the going-to-sleep clock again from the top (that is what the button is for)."""
        if self.sleep_box is box:
            self.sleep_box = None
        if getattr(box, "slept", False):
            # Deferred so the box has finished closing before the screens go black under it.
            QtCore.QTimer.singleShot(0, self.sleep)
        else:
            QtCore.QTimer.singleShot(0, self.stir)

    def cancel_the_sleep_warning(self) -> None:
        """Answer the box for the hand that is there: any press at all means somebody is."""
        box = self.sleep_box
        if box is not None and not sip_deleted(box) and box is self.notice:
            box.accept()

    def recitation_is_held(self) -> bool:
        """Is the voice paused -- held by the ring or the button, not playing and not stopped?"""
        story = self.topic_story()      # a story told with the sound off holds without the player
        return bool(getattr(getattr(self, "recitation", None), "held", False) or (story and story.held))

    def kalima_story(self):
        """The six kalima's Story mode while it is being told, or None."""
        reader = getattr(self, "section_readers", {}).get("kalima")
        story = None if reader is None or sip_deleted(reader) else reader.story
        return story if story is not None and story.telling else None

    def topic_story(self):
        """The Knowledge topic's Story mode, or the six kalima's while that is told, or None before there is a topic screen."""
        if self.kalima_story() is not None:
            return self.kalima_story()
        screen = getattr(self, "topic_screen", None)
        return None if screen is None or sip_deleted(screen) else screen.story

    def something_is_sounding(self) -> bool:
        """Whether a noise is coming out of the mat right now.

        The prayer screen may sleep, but never OVER something: a step with a recitation
        playing is the one case where the screen going black would be worse than the battery
        it saves. Asked of the players rather than of the screen, because what matters is
        whether a child can hear it.
        """
        for player in (getattr(self, "recitation", None), getattr(self, "call", None)):
            if player is not None and getattr(player, "playing", False):
                return True
        radio = getattr(self, "radio_screen", None)
        return bool(radio is not None and not sip_deleted(radio) and radio.saying)

    # The clock and the prayer times

    @property
    def place(self) -> Place:
        return Place(self.settings.latitude, self.settings.longitude, self.settings.place)

    def prayer_times(self, when: datetime | None = None) -> dict:
        """Worked out on the device, so it needs no internet. Cached for the day."""
        when = when or datetime.now()
        s, table = self.settings, self.timetable if self.settings.mosque_times else None
        # What the answer depends on, besides the day. More than one day is kept (3.47): the home page
        # asks for tomorrow's Fajr every ten seconds in Ramadan.
        key = (s.latitude, s.longitude, self.school.id, s.asr, s.high_latitude, s.times_method, repr(s.times_moved),
               s.hijri_shift, repr(s.hijri_seen), repr(s.hijri_later), id(table))
        if getattr(self, "_times_key", None) != key:
            self._times_key, self._times = key, {}
        day = when.date()
        if day not in self._times:
            if len(self._times) > 40:
                self._times.clear()
            self._times[day] = (table.for_day(day) if table is not None else None) or self.sums_for(day)
        return self._times[day]

    def sums_for(self, day, method: str = "") -> dict:
        """The times worked out from the sun: the family's way, or [method] just as it is published."""
        s = self.settings
        hijri = self.special.calendar.on(day)
        return times_for(day, self.place, s.asr or self.school.id, high_latitude=s.high_latitude,
                         method=method or s.times_method, changes=None if method else s.times_moved,
                         ramadan=hijri is not None and hijri[1] == RAMADAN)

    # -- Ramadan, the Eids and the Islamic date (3.47): special.py, homeday.py --
    def look_at_the_day(self, now: datetime | None = None) -> None:
        """What the home page and the 7" have to say about today. With the clock, every ten seconds."""
        now = now or datetime.now()
        if getattr(self, "looked_on", None) != now.date():
            self.looked_on = now.date()
            self.look_for_a_timetable()
        self.take_the_new_timetable()
        here = self.special.now(now)
        door = getattr(self, "welcome", None)
        if door is not None and not sip_deleted(door) and door.day is not None:
            night = bool(theme.palette().dark)
            if door.day.set(here, now, self.prayer_times(now), night, self.settings.latitude < 0):
                door.update()
            said = say_day(self.day_words, here.hijri, now) if here is not None else ""
            if said != door.date_said:
                door.tell(said)
            self.family.faces.place()           # a special day has less room for them
        if self.side is None or sip_deleted(self.side):
            return
        asked = self.special.question(now)
        self.side.ask.put(self.day_words["q_" + asked[0]] if asked else "", self.day_words["yes"], self.day_words["not_yet"])
        self.side.check.say(*((self.day_words["check"], self.day_words["check_touch"]) if self.times_want_checking(now)
                              else ("", "")))

    def times_want_checking(self, now: datetime) -> bool:
        """From four days before Ramadan until a grown-up has said that the times are right.

        People stop eating by Fajr and break their fast by Maghrib. Whoever set the mat up may have done it in summer."""
        if not self.settings.special_days:
            return False
        for ahead in range(0, 5):
            day = now.date() + timedelta(days=ahead)
            hijri = self.special.calendar.on(day)
            if hijri is not None and hijri[1] == RAMADAN and hijri[2] <= 3:
                return self.settings.times_checked < (now.date() - timedelta(days=14)).isoformat()
        return False

    def answer_the_question(self, yes: bool) -> None:
        """"Has Ramadan begun?" A child cannot make it Eid: the PIN is asked for, where there is one."""
        if self.asleep or self.playing or self.ask_a_grown_up(lambda: self.answer_the_question(yes)):
            return
        self.stir()
        if self.special.answer(datetime.now(), yes):
            self.persist()
        self.tick()

    def saver_has_changed(self) -> None:
        """Normal or Saver, from this moment: see saver.py. Asleep the screens are left dark, and waking asks again."""
        saver.keep_still(self.saver.on)
        bar = getattr(self, "brightness_bar", None)
        if bar is not None and not sip_deleted(bar):
            with QtCore.QSignalBlocker(bar):
                bar.setValue(self.saver.brightness())
            self.brightness_read.setText(f"{bar.value()}%")
        self.redraw_the_battery_page()
        front, topic = self.welcome, getattr(self, "topic_screen", None)
        if isinstance(front, FrontDoor) and not sip_deleted(front) and front.isVisible():
            front.start()
            front.see_to_the_living()
            front.update()
        if topic is not None and not sip_deleted(topic):
            topic.film_panel.start()
        if self.asleep:
            return
        for sky in self.every_sky():
            if sky.isVisible() and hasattr(sky, "live"):       # the rooms stir once a second, and cost nothing
                sky.live()
        self.apply_brightness()
        self.stir()

    def let_the_picture_rest(self, resting: bool) -> None:
        """What moves in the home page's picture stops with the screens."""
        if isinstance(self.welcome, FrontDoor) and not sip_deleted(self.welcome):
            self.welcome.rest(resting)

    def pressed_on_the_day(self, what: str) -> None:
        """A button on a special day's home page."""
        self.stir()
        if what == "dua":
            self.open_the_iftar_dua()
        elif what == "taraweeh":
            self.start_taraweeh()
        elif what.startswith("topic:"):
            self.open_topic(what[6:])

    def open_the_iftar_dua(self) -> bool:
        """The du'a for breaking the fast, open on the big screen. It is not said until it is asked to be."""
        if not self.rooms.enter_the_house():
            return False
        self.rooms.house.open("breaking_the_fast")
        return True

    def start_taraweeh(self) -> None:
        """Two rakats, as often as wanted: the mat does not say how many Taraweeh is, and does not count them."""
        self.start(TARAWEEH, UnitEntry("sunnah", "two_rakat"))

    def prayer_name(self, prayer: str) -> str:
        return self.day_words["taraweeh"] if prayer == TARAWEEH else self.t(f"prayer.{prayer}")

    def open_the_times(self) -> None:
        """Settings' "Prayer times", and the 7"'s reminder before Ramadan."""
        if self.playing or self.asleep or self.ask_a_grown_up(self.open_the_times):
            return
        self.stir()
        page = getattr(self, "times_page", None)
        if page is None or sip_deleted(page):
            from .timesscreen import TimesScreen
            screen = TimesScreen(self)
            screen.leave.clicked.connect(self.open_settings)
            screen.changed.connect(self.the_times_changed)
            self.times_screen = screen
            page = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.make_banner(gear=False, home=True))
            lay.addWidget(screen, 1)
            self.times_page = page
            self.stack.addWidget(page)
        self.times_screen.redraw()
        self.stack.setCurrentWidget(page)
        for button in (self.times_screen.right, self.times_screen.leave):
            self.match_the_update_button(button)

    def the_times_changed(self) -> None:
        self.persist()
        self.say_whose_times()
        self.tick()

    def say_whose_times(self) -> None:
        """Beside the button in Settings: the mosque, or the way they are worked out."""
        label = getattr(self, "whose_times_label", None)
        if label is None or sip_deleted(label):
            return
        s = self.settings
        if self.timetable is not None and s.mosque_times and self.timetable.for_day(datetime.now().date()):
            label.setText(self.timetable.name or self.day_words["mosque"])
        else:
            name = self.day_words["way_" + s.times_method] if "way_" + s.times_method in self.day_words else ""
            label.setText(name + (" ±" if s.times_moved else ""))

    def look_for_a_timetable(self) -> None:
        """A file somebody has put on the mat; and MAWAQIT's new year, if their permission is here."""
        found = look_for_a_sheet(self.place)
        if found is not None:
            self.timetable, self.settings.mosque_times = found, True
            self.persist()
            self.say_whose_times()
        table, soon = self.timetable, date.today() + timedelta(days=7)
        if table is None or table.source != "mawaqit" or table.until >= soon.isoformat():
            return
        source, place = Mawaqit.load(), self.place
        if source is None:
            return

        def ask() -> None:                       # off this thread, and taken by the clock when it comes
            try:
                self.new_timetable = source.year(table.uuid, table.name, place, soon.year)
            except Exception:                    # noqa: BLE001 - no internet: tomorrow, then
                pass
        threading.Thread(target=ask, daemon=True).start()

    new_timetable = None

    def take_the_new_timetable(self) -> None:
        new, self.new_timetable = self.new_timetable, None
        if new is not None and new.days:
            if self.timetable is not None:
                new.days = {**{d: t for d, t in self.timetable.days.items() if d >= date.today().isoformat()}, **new.days}
            new.keep()
            self.timetable = new

    def tick(self) -> None:
        self.apply_theme()
        self.look_at_the_day()
        self.look_for_the_radios()
        # A 3D mosque whose graphics are lost keeps its last picture, and the banner its clock.
        if not hasattr(self, "mosque") or not (self.mosque.ready
                                               or isinstance(self.mosque, Arches)):
            return
        now = datetime.now()
        times = self.prayer_times(now)
        for screen in (self.rooms.room, self.rooms.study, self.rooms.near):
            if screen is not None:
                screen.set_sky(*theme.evening(*day_fraction(now, times)))
        self.rooms.tell_the_house(now, times)
        self.mosque.set_time(now.strftime("%H:%M"))
        self.mosque.set_lit(current_prayer(now, times))
        self.mosque.set_sky(*theme.evening(*day_fraction(now, times)))
        for menu in getattr(self, "arch_menus", {}).values():
            menu.follow_clock(now.strftime("%H:%M"), *theme.evening(*day_fraction(now, times)))
        # The front door keeps the same clock and the same sky as the screens behind it. No
        # prayer is lit on it: it is a way in, not a choice of prayer.
        front = getattr(self, "welcome_mosque", None)
        if front is not None:
            front.set_time(now.strftime("%H:%M"))
            front.set_sky(*theme.evening(*day_fraction(now, times)))
        # A prayer's own page gets the same sky and nothing else: its dome carries the prayer's
        # name, so there is no clock on it to keep.
        units = getattr(self, "prayer_mosque", None)
        if units is not None:
            units.set_sky(*theme.evening(*day_fraction(now, times)))
        self.write_the_times(now, times)

    def forget_the_strips_that_have_gone(self) -> None:
        """Drop the labels whose page has been taken down.

        A prayer's units are rebuilt every time an arch is touched and the old page is thrown
        away -- so the strip that was on it is thrown away with it, while this list goes on
        holding a Python handle to a widget that is no longer there. Writing the time to one
        of those does not quietly do nothing: both Qt bindings raise, out of a timer, which
        takes the app down. Two prayers and a tick was all it needed.

        There is no asking a dead wrapper whether it is dead, so it is asked something
        harmless and the ones that object are dropped.
        """
        alive = []
        for label in self.banner_labels:
            try:
                label.objectName()
            except RuntimeError:
                continue
            alive.append(label)
        self.banner_labels = alive

    def write_the_times(self, now: datetime | None = None, times: dict | None = None) -> None:
        """The place and the clock, and the prayer whose time it is, onto every strip; the five times
        onto the home page.

        Its own method rather than part of the clock because a banner can be built between
        ticks -- the front door's, a prayer's units, every corner screen -- and a label nobody
        has written to yet is blank. So make_banner calls this as soon as it has made one.
        """
        now = now or datetime.now()
        times = self.prayer_times(now) if times is None else times
        self.forget_the_strips_that_have_gone()
        self.strip_said = (now, times)
        for label in self.banner_labels:
            self.write_the_strip(label.parentWidget())
        door = getattr(self, "welcome", None)
        if door is not None and not sip_deleted(door):
            praying = current_prayer(now, times)
            door.show_times([(self.t(f"prayer.{name}"), times[name].strftime("%H:%M"), name == praying)
                             for name in PRAYERS if times.get(name) is not None])

    def write_the_strip(self, banner: QtWidgets.QWidget) -> None:
        """One strip, from what was last said: also when it changes size, which is when a new page is first shown."""
        said = getattr(self, "strip_said", None)
        if said is None or banner is None or getattr(banner, "now_label", None) is None:
            return
        now, times = said
        band = theme.palette()       # the strip is the mat's own theme: see stylesheet()
        # A strip not yet shown has no size of its own, so it is worked out for the window's.
        across = banner.width() if banner.isVisible() else self.width()
        for sign in banner.icons:    # the battery's height, or the strip's on a screen where that is less
            sign.setFixedHeight(min(self.px(battery_shown.Mark.TALL), self.banner_height() - self.px(BANNER_RULE)))

        # THE MIDDLE. The prayer whose time it is, in a green box; between sunrise and Dhuhr, which is no
        # prayer's time, the one that comes next, with no box. A one-row table: see the note on borders --
        # Qt's rich text draws one round a table cell and not round a span.
        praying = current_prayer(now, times)
        name = praying or next_prayer(now, times)
        middle = banner.now_label
        if name is None or times.get(name) is None:
            middle.setText("")
        else:
            words = f'{joined(self.t(f"prayer.{name}"))} {times[name].strftime("%H:%M")}'
            box = f"color:{band.green}; border:{self.px(3)}px solid {band.green};" if praying else ""
            middle.setText(f'<table cellspacing="0" cellpadding="{self.px(2)}"><tr>'
                           f'<td style="{box}">&nbsp;{words}&nbsp;</td></tr></table>')
        middle.adjustSize()
        middle.move((across - middle.width()) // 2,
                    (banner.height() - self.px(BANNER_RULE) - middle.height()) // 2)
        middle.raise_()

        # THE LEFT. Where, and what time it is. Light blue for the place: brighter on a dark strip, deeper on a
        # light one so that it can be read. The clock is white on a dark strip and in ink on a light one.
        label = banner.place_label
        where = self.settings.place or f"{self.settings.latitude:.2f}, {self.settings.longitude:.2f}"
        banner.clock.set_time(now.strftime("%H:%M"))
        room = (across - middle.width()) // 2 - banner.speaker.sizeHint().width() - self.px(28) - self.px(30)
        size, where = self.fit_the_town(label, where, room)
        if banner.pin.tall != (tall := round(size * 30 / 36)):
            self.draw_the_pin(banner.pin, tall)
        town = f'<span style="color:{theme.place_blue()}">{joined(where)}</span>'
        label.setText(f'<span style="font-size:{size}px">&#8206;{town}&#8206;</span>')

    def fit_the_town(self, label: QtWidgets.QLabel, where: str, room: int) -> tuple:
        """(size, name): the largest lettering at which the pin and the name go into [room], no larger
        than the strip is tall enough for. A name too long even at the least is cut short."""
        label.ensurePolished()
        font = QtGui.QFont(label.font())
        font.setBold(True)
        least = self.px(PLACE_TEXT_LEAST)
        largest = max(least, min(self.px(PLACE_TEXT_PX), int((self.banner_height() - self.px(BANNER_RULE)) * .70)))
        for size in range(largest, least - 1, -1):
            font.setPixelSize(size)
            metrics = QtGui.QFontMetrics(font)
            left = room - round(size * 30 / 36 * .8)
            if metrics.horizontalAdvance(where) <= left:
                return size, where
        return least, metrics.elidedText(where, Qt.TextElideMode.ElideRight, max(left, self.px(100)))

    def light_the_signs(self, banner: QtWidgets.QWidget | None = None) -> None:
        """What is connected, onto the signs of [banner], or of every strip there is."""
        wifi = getattr(self, "wifi_is", banner_icons.OFF)
        ring = bool(self.ring_names()) if hasattr(self, "device_names") else False
        blue = bool(getattr(self, "speaker_is_on", False) or getattr(self, "device_names", None))
        states = {"wifi": wifi, "bluetooth": banner_icons.ON if blue else banner_icons.OFF,
                  "ring": banner_icons.ON if ring else banner_icons.OFF}
        strips = [banner] if banner is not None else getattr(self, "banners", [])
        for strip in strips:
            if sip_deleted(strip):
                continue
            for sign in getattr(strip, "icons", []):
                sign.set_state(states[sign.kind])

    def look_for_the_radios(self) -> None:
        """Keep the signs on the strip true. Every third tick: asking takes a moment, off the screen's thread."""
        self.ticks_since_asked = getattr(self, "ticks_since_asked", 2) + 1
        if self.ticks_since_asked < 3 or self.playing or self.asleep or not self.isVisible():
            return
        self.ticks_since_asked = 0
        self.ask_the_radio()
        self.ask_the_speaker()

    def open_from_the_strip(self, which: str) -> None:
        """The Wi-Fi or Bluetooth sign was pressed. Back from there goes to wherever this was."""
        here = self.stack.currentWidget()
        if here not in (getattr(self, "wifi_page", None), getattr(self, "bt_page", None)):
            self.radio_came_from = here
        (self.open_wifi if which == "wifi" else self.open_bluetooth)()

    def leave_the_radio_page(self) -> None:
        back = getattr(self, "radio_came_from", None)
        self.radio_came_from = None
        if back is None:
            self.open_settings()
        elif not sip_deleted(back) and self.stack.indexOf(back) >= 0:
            self.stir()
            self.stack.setCurrentWidget(back)
        else:
            self.go_home()

    # Light and dark

    def look_now(self) -> str:
        """Which look the screen mode in Settings means at this moment."""
        now = datetime.now()
        return theme.showing(self.settings.theme, now, self.prayer_times(now))

    def at_rest(self) -> bool:
        """Whether nobody is in the middle of anything: the front door, the five arches, or asleep.

        Auto may only turn the screen here. Maghrib is exactly when people begin to pray, and a
        screen that changed under somebody praying, reading or playing would be worse than one
        that is an hour late."""
        if self.playing or any(walk.is_open for walk in self.walks.values()):
            return False
        return bool(self.asleep) or self.stack.currentWidget() in (self.home, self.welcome)

    def apply_theme(self, chosen: bool = False) -> bool:
        """The screen mode, as Settings says. A change somebody makes waits for a prayer in
        progress to finish rather than repainting under them; and auto, which changes on its own,
        waits until nobody is in the middle of anything. Returns True if the screen changed."""
        if not chosen and self.playing:
            return False
        # Light or dark is set for the whole application, so a window nobody is looking at must
        # not set it. Ordinarily there is only one window and this never bites; under test
        # several exist at once, and a hidden one whose ten-second clock was still running would
        # quietly put the palette back to light underneath the window being examined.
        if not chosen and not self.isVisible():
            return False
        if not chosen and self.settings.theme == "auto" and not self.at_rest():
            return False
        if not theme.set_mode(self.look_now()):
            return False
        self.setStyleSheet(self.stylesheet())
        # Everything that reads a DIFFERENT DRAWING in the colour theme is told before anything
        # repaints: the mosques since 2.45, and from 2.46 the front door, the two film menus
        # and the turning globe. Each one reloads only when the colour-ness changes, so moving
        # between light and dark still costs nothing but a repaint.
        #
        # Asked of the widgets rather than listed by class. The list was MosqueScreen alone,
        # and four more screens grew a follow_theme in one release -- a list is the thing
        # nobody remembers to add to, and the cost of missing one is a screen still showing
        # the drawing for the theme the mat has just left.
        for widget in self.findChildren(QtWidgets.QWidget):
            follow = getattr(widget, "follow_theme", None)
            if callable(follow):
                follow()
        if hasattr(self, "slide"):
            self.slide.follow_theme()
        if self.side is not None:
            self.side.follow_theme()
        self.rooms.follow_theme()      # the 7" panels of the halls, the Qur'an room and the study
        for arrow in getattr(self, "page_arrows", []):
            if not sip_deleted(arrow):
                arrow.follow_theme()
        # The map pin, which is a picture rather than anything the sheet can reach. See
        # make_banner: it is lapis now, and lapis differs between the light strip and the dark
        # one, so the theme changing means the pin has to be drawn again.
        self.colour_the_pins()
        for widget in self.findChildren(QtWidgets.QWidget):
            widget.update()
        return True

    def set_theme(self, mode: str) -> None:
        self.settings.theme = mode
        self.persist()
        self.apply_theme(chosen=True)
        self.tick()                          # the skies follow it too

    def enter_prayer(self, pid: str) -> None:
        """A tap on an arch of the mosque: walk into it, and come out at that prayer's units.

        The picture is taken while the mosque is still up, the screen is then changed in the
        ordinary way, and the walk is played over the top of it. So the screen is right from the
        first moment whatever the animation does, and anything else that opens a prayer - a
        test, a button - simply gets no animation.
        """
        walk = plan = None
        ask = getattr(getattr(self, "mosque", None), "walk", None)
        if ask is not None and self.stack.currentWidget() is self.home:
            plan = ask(pid, self)
        if plan is None and getattr(self, "mosque", None) is not None \
                and self.stack.currentWidget() is self.home:
            focus = self.mosque.arch_centre(pid)
            if focus is not None:
                walk = (self.stack.grab(), self.stack.geometry(),
                        self.mosque.mapTo(self.stack, focus))
        self.open_prayer(pid)
        if plan is not None:
            self.rooms.walk.start(plan, self.prayer_mosque)
        elif walk is not None:
            self.veil.start(*walk)

    def touched_unit(self, pid: str, name: str) -> None:
        """An arch on a prayer's own mosque. The arches are numbered left to right and so are
        the prayer's units, so the name is the position -- the drawing never has to know what a
        nafl is, which is what lets one builder handle all five pages."""
        entries = self.school.prayers.get(pid, [])
        try:
            entry = entries[int(name) - 1]
        except (ValueError, IndexError):
            return
        walk = plan = None
        front = getattr(self, "prayer_mosque", None)
        if front is not None and self.stack.currentWidget() is self.pick:
            ask = getattr(front, "walk", None)
            plan = ask(name, self) if ask is not None else None
            focus = front.arch_centre(name) if plan is None else None
            if focus is not None:
                walk = (self.stack.grab(), self.stack.geometry(),
                        front.mapTo(self.stack, focus))
        self.start(pid, entry)
        if plan is not None:
            self.rooms.walk.start(plan)
        elif walk is not None:
            self.veil.start(*walk)

    def enter_unit(self, pid: str, entry, arch=None) -> None:
        """A tap on one of a prayer's unit arches: the same walk again, into that arch, and out
        at the first screen of the prayer. Built the same way round as [enter_prayer] - the
        prayer begins first and the walk is played over the top of it."""
        walk = None
        if arch is not None and self.stack.currentWidget() is self.pick:
            walk = (self.stack.grab(), self.stack.geometry(),
                    arch.mapTo(self.stack, arch.arch_rect().center()))
        self.start(pid, entry)
        if walk is not None:
            self.veil.start(*walk)

    def prayer_page(self, pid: str):
        """This prayer's own mosque, if one has been drawn for it.

        The same widget as the front door and the kalima menu, pointed at its own folder: the
        drawing, the sky painted behind it, and a box per unit to touch. What the drawing does
        NOT carry is the words -- they were taken out when it was built -- so the number and the
        kind are written in here, from the pack, in the language the mat is set to.

        None if the folder is not there, and then open_prayer falls back to the arches it has
        always drawn for itself. That matters more than it looks: the drawings arrive in a
        release and the five of them are new, so a mat part way through an update should meet
        the old screen rather than an empty one.
        """
        entries = self.school.prayers.get(pid, [])
        if entries:
            hall = self.rooms.arches([e.kind for e in entries])
            if hall is not None:
                return hall
        if not entries or not (self.assets / "prayers" / pid / "mosque.json").is_file():
            return None
        screen = MosqueScreen(self.assets, Fonts.english_family, folder=f"prayers/{pid}",
                              idle_glow=False)
        if not screen.ready or len(screen.arches) != len(entries):
            # An arch per unit or nothing: a drawing and a school that disagree about how many
            # units a prayer has would put the wrong number on the wrong arch, and the one place
            # that must never be wrong on this mat is how many rakats you are about to pray.
            if screen.ready:
                print(f"prayers/{pid}: {len(screen.arches)} arches for {len(entries)} units; "
                      f"drawing the arches instead", file=sys.stderr)
            screen.deleteLater()
            return None
        return screen

    def dress_prayer_page(self, pid: str, screen, entries) -> None:
        """The name on the dome and the words in the arches, in the current language."""
        screen.set_dome(self.t(f"prayer.{pid}"))
        said = {}
        for i, entry in enumerate(entries, start=1):
            unit = self.content.units.get(entry.unit_id)
            said[str(i)] = (str(unit.rakats if unit else ""), self.t(f"kind.{entry.kind}"))
        screen.set_labels(said, self.pack_face())
        if isinstance(screen, Arches):
            self.rooms.dress_hall(pid, screen, entries)

    def prayer_mosque_is_a_hall(self) -> bool:
        return isinstance(getattr(self, "prayer_mosque", None), Arches)

    def open_prayer(self, pid: str) -> None:
        """The units of this prayer, each as an arch like the ones on the mosque."""
        self.prayer = pid
        old = self.pick
        entries = self.school.prayers.get(pid, [])

        drawn = self.prayer_page(pid)
        if drawn is not None:
            self.dress_prayer_page(pid, drawn, entries)
            self.catch_up_with_the_sky(drawn)
            drawn.chosen.connect(lambda name: self.touched_unit(pid, name))
            self.prayer_mosque = drawn
            page = QtWidgets.QWidget()
            box = QtWidgets.QVBoxLayout(page)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(0)
            # The same strip as the front door and the mosque behind it, which is also the way
            # home: there is no Menu button on this page because the banner already has one.
            box.addWidget(self.make_banner(gear=True, home=True))
            box.addWidget(drawn, 1)
            self.pick = page
            self.stack.insertWidget(1, page)
            self.stack.removeWidget(old)
            old.deleteLater()
            self.stack.setCurrentWidget(page)
            self.rooms.sync()
            return

        self.prayer_mosque = None
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(self.px(48), self.px(16), self.px(48), self.px(20))
        lay.setSpacing(self.px(4))

        # "Menu", the same word as the button that leaves a prayer, rather than "Back": it goes
        # to the same place, so it should read the same wherever you meet it.
        back = no_focus(QtWidgets.QPushButton(self.t("player.menu")))
        back.setObjectName("backButton")
        back.clicked.connect(self.go_home)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(back)
        top.addStretch(1)
        lay.addLayout(top)

        # The prayer's name on a white plate, the same one the Hadith and world screens wear,
        # with the Arabic beside the English rather than thrown to the far side of the screen.
        # They are the same name; having them at opposite edges read as two separate headings.
        plate = QtWidgets.QFrame()
        plate.setObjectName("namePlate")
        inside = QtWidgets.QHBoxLayout(plate)
        inside.setContentsMargins(self.px(30), self.px(6), self.px(30), self.px(6))
        inside.setSpacing(self.px(26))
        english = QtWidgets.QLabel(self.t(f"prayer.{pid}"))
        english.setObjectName("plateWord")
        inside.addWidget(english, 0, Qt.AlignmentFlag.AlignVCenter)
        arabic = QtWidgets.QLabel(self.content.prayer_names.get(pid, ""))
        arabic.setObjectName("plateArabic")
        inside.addWidget(arabic, 0, Qt.AlignmentFlag.AlignVCenter)
        self.prayer_plate = plate
        names = QtWidgets.QHBoxLayout()
        names.addWidget(plate, 0, Qt.AlignmentFlag.AlignLeft)
        names.addStretch(1)
        lay.addLayout(names)

        if self.arch_shape.ready and entries:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(self.px(10))
            for entry in entries:
                unit = self.content.units.get(entry.unit_id)
                arch = ArchButton(self.arch_shape, str(unit.rakats if unit else ""),
                                  self.t(f"kind.{entry.kind}"), entry, self.pack_face())
                arch.chosen.connect(lambda e=entry, a=arch: self.enter_unit(pid, e, a))
                row.addWidget(arch, 1)
            lay.addLayout(row, 1)
        else:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(self.px(24))
            for entry in entries:
                b = BigButton(self.content.unit_label(entry, self.pack, self.english), "", self.px(64))
                b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
                b.clicked.connect(lambda _=False, e=entry: self.start(pid, e))
                row.addWidget(b)
            lay.addLayout(row, 1)

        self.pick = w
        self.stack.insertWidget(1, w)
        self.stack.removeWidget(old)
        old.deleteLater()
        self.stack.setCurrentWidget(w)

    def put_it_all_down(self) -> None:
        """Stop whatever the mat was in the middle of. Shared by the two ways of leaving.

        Not folded into go_home with a flag, because go_home is wired straight to button
        clicked signals and Qt hands those a bool -- a flag here would be set by any button
        that happened to be checkable, which is the kind of bug that takes an evening.
        """
        # Leaving the book stops the recitation. This is also what silences it when a prayer
        # falls due, because the call comes home first before it speaks. Shared with the 7in
        # menu since 2.39, which was leaving the book without stopping anything.
        self.close_the_explorer()
        self.quieten()
        self.see_to_the_prayer()
        self.session = None
        self.rooms.praying = None
        if self.veil.running:
            self.veil.stop()        # don't walk into an arch we have just walked back out of
        self.rooms.stop_moving()
        if hasattr(self, "compass_screen"):
            self.compass_screen.close_screen()
        # AND GIVE THE 7in BACK. It was the one thing this did not put down, so Menu in the
        # banner sent the main screen home and left the small screen holding whatever it had:
        # the jigsaw's hint, the maze's item count, or the posture figure from a prayer. The
        # child then had a game's panel beside the front door and no way to clear it.
        #
        # open_the_children_menu and the prayer session's stop() each did this for their own
        # way out, which is why it looked like the banner behaved differently inside a game --
        # it did. Here it covers every route, which is what "stop whatever the mat was in the
        # middle of" was always meant to mean.
        if self.side is not None:
            self.side.show_idle()

    def corner_screen_changed(self, _index: int = 0) -> None:
        """Something else is in front now. Anything the Qur'an reader was saying stops.
        The 7" is put right for it too, where it goes with the screen (3.38).

        Asked of the widget rather than of the navigation: `isVisible()` is false the moment
        the reader is not the shown page of a shown stack, which covers leaving by the back
        button, the home button, another corner, a prayer starting, or the mat going to sleep.
        """
        # A GAME THAT WANTS THE WHOLE SCREEN HAS IT (3.24): Harry, 22 December 2026: "maybe the
        # game goes full screen and no top banner at all?". Asked of whatever is in front, so
        # the banner is back the moment anything else is.
        bar = getattr(self, "corner_banner", None)
        if bar is not None and not sip_deleted(bar):
            front = self.corner_screen.currentWidget()
            bar.setVisible(not getattr(front, "full_screen", False))
        reader = getattr(self, "reader", None)
        if reader is None or sip_deleted(reader):
            return
        if reader.reciting and not reader.isVisible():
            reader.stop_reciting()
        self.rooms.sync()

    def go_home(self) -> None:
        self.grown_up_until = 0.0            # the next person at Settings may be a child
        self.put_it_all_down()
        # The front door, not the mosque. It is the main page now -- Harry's word -- and
        # everything labelled Menu lands on it: the button off a prayer's units, Main screen
        # from the Knowledge Corner. From there one touch anywhere is the prayers.
        self.stack.setCurrentWidget(self.welcome if self.welcome is not None else self.home)
        self.apply_theme()                   # if Maghrib or sunrise came while they were busy

    def go_to_prayers(self) -> None:
        """Straight to the five arches, past the front door. The Salaah tile on the 7in."""
        self.put_it_all_down()
        self.stack.setCurrentWidget(self.home)
        self.apply_theme()

    # The Qibla

    def qibla_bearing(self) -> float:
        return bearing_to_kaaba(self.settings.latitude, self.settings.longitude)

    def walk_records(self) -> dict:
        """The Walk to the Mosque's boards, out of its saved progress."""
        game = (getattr(self.settings, "mosque_walk", None) or {}).get("game")
        best = game.get("best") if isinstance(game, dict) else None
        return best if isinstance(best, dict) else {}

    def refresh_reset(self) -> None:
        """Show the reset button only when there is a walk on a board for it to reset."""
        button = getattr(self, "reset_scores_button", None)
        if button is None or sip_deleted(button):
            return
        button.setVisible(any(self.walk_records().values()))

    def wipe_the_high_scores(self) -> None:
        """Clear every board of the Walk to the Mosque (3.37; the old maze's before it), and
        write that down. A walk left unfinished is kept."""
        kept = dict(getattr(self.settings, "mosque_walk", None) or {})
        game = kept.get("game")
        if isinstance(game, dict):
            kept["game"] = {key: value for key, value in game.items() if key != "best"}
        self.settings.mosque_walk = kept
        walk = self.walks.get("mosque")
        if walk is not None and walk.game is not None:
            walk.game.view.game.best.clear()      # or its next save would bring them back
        self.persist()
        self.refresh_reset()

    def start_watching_the_packages(self) -> None:
        """Count what the Pi's own software has outstanding, two minutes from now and once a
        day after that, and write one line about it into the journal.

        IT ONLY EVER COUNTS. See salaah/packages.py for why the mat does not update its own
        packages alongside itself, which is the question this came out of.

        The timer is kept on the window so it dies with the app, and the counting itself
        happens on a thread: apt reading its lists off an SD card takes long enough to be felt
        as a stutter on a screen somebody is touching.
        """
        from . import packages

        self.package_watch = QtCore.QTimer(self)
        self.package_watch.timeout.connect(packages.report_quietly)
        # Single-shot for the first one, then its own interval: start(interval) would wait a
        # whole day before saying anything, and a mat that is switched off at night would then
        # never report at all.
        self.package_watch.setSingleShot(True)
        self.package_watch.timeout.connect(self._package_watch_settles)
        self.package_watch.start(int(packages.FIRST_AFTER * 1000))

    def _package_watch_settles(self) -> None:
        from . import packages

        self.package_watch.setSingleShot(False)
        self.package_watch.timeout.disconnect(self._package_watch_settles)
        self.package_watch.start(int(packages.THEN_EVERY * 1000))

    def begin(self) -> None:
        """What the app shows when it starts: the Qibla compass first, unless it is switched
        off, or a compass shows the display still faces the way it did when last lined up.
        With a second screen, the compass goes there and the main screen comes straight up."""
        if self.side is not None:
            self.side.show_idle()
            return self.go_home()
        if not QIBLA or not self.settings.qibla_start:
            return self.go_home()
        if self.facing.fitted and self.settings.qibla_heading is not None:
            now = self.facing.read()
            if now is not None and abs(turn_needed(now, self.settings.qibla_heading)) <= MOVED:
                return self.go_home()              # not moved since it was lined up
        self.open_qibla()

    def open_qibla(self) -> None:
        if not hasattr(self, "compass_screen"):
            return
        self.stack.setCurrentWidget(self.compass_screen)
        self.compass_screen.open()

    @property
    def qibla_open(self) -> bool:
        return hasattr(self, "compass_screen") and self.stack.currentWidget() is self.compass_screen

    def side_lined_up(self, lined_up: bool) -> None:
        """The 7" compass has been lined up: remember which way the display faces."""
        heading = self.side.compass.heading
        if lined_up and heading is not None:
            self.settings.qibla_heading = round(heading, 1)
            self.persist()

    def qibla_done(self, lined_up: bool) -> None:
        if lined_up and self.compass_screen.heading is not None:
            self.settings.qibla_heading = round(self.compass_screen.heading, 1)
            self.persist()
        self.go_home()

    # Player

    def build_player(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        w.setObjectName("playerRoot")
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Three equal columns, so the Arabic name sits dead centre whatever is either side of it.
        bar = TopBar()
        bar.setObjectName("bar")
        grid = QtWidgets.QGridLayout(bar)
        # NO MARGIN ON THE RIGHT, AND NONE TOP OR BOTTOM, which is what make_banner does and
        # for the same reason: the house goes hard against the edge of the strip and fills it
        # top to bottom, and a layout will not let a widget grow past the content rect -- so a
        # margin here is the same thing as a shorter button. That is what made it 20px short
        # on the ordinary banner back in 2.06.
        #
        # The centre column is still dead centre: TopBar places it by hand against the widget,
        # not against the layout's content rect, so an uneven margin cannot pull it off centre.
        #
        # AND NONE ON THE LEFT EITHER since 2.74, so the speaker goes hard against that edge
        # as the house does against the other, the way the main strip has it. Harry, 9 December
        # 2026: "the speaker isn't at the top far left, there is a gap, nudge the speaker icon
        # fully to the left like the main top banner." The 16px here was that gap.
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(self.px(12))
        for column in range(3):
            grid.setColumnStretch(column, 1)

        left = QtWidgets.QHBoxLayout()
        left.setSpacing(self.px(12))
        # THE RING, WHERE THE MENU BUTTON USED TO BE. Harry, 16 November 2026: "there is also
        # a menu button, remove it and replace it with the home button instead and swap its
        # location with the red/green ring circle. the home button should now stay in the same
        # place on all the screens."
        #
        # The Menu button went to the same place the house does, so two buttons said the same
        # thing in two different shapes depending on which screen you were on. The house is
        # the one every other screen already has, hard against the right edge -- so putting it
        # there here is what makes "the same place on all the screens" true, and the ring
        # takes the corner the Menu button has left.
        # THE SPEAKER TAKES THE CORNER, AND THE RING MOVES ALONG. Harry, 21 November 2026:
        # "during the prayer steps, the volume icon in top left banner is no longer there due
        # to bluetooth circle ring connectivity. i want to put the volume icon there, this
        # will make it consistent across all screens. the bluetooth circle can be moved to
        # between translation button and home button."
        #
        # THIS REVERSES 2.50, which is worth saying plainly rather than letting the comment
        # above quietly disappear. At 2.50 he asked for volume in the top banner and nowhere
        # else, was asked what that meant for this strip, and chose to take the slider off it
        # -- leaving no volume control anywhere while a prayer was on screen. That cost is now
        # paid back: the speaker here is the SAME key as the one at the start of every other
        # strip, built by the same volume_key_button, so there is one volume control on the
        # mat with one look, and it is on every screen including this one.
        #
        # Not a slider. The old comment at the other end of this method warned that if volume
        # came back it must come back as the control every other strip carries rather than as
        # something drawn for this bar alone -- and since 2.50 that control is the key.
        left.addWidget(self.volume_key_button(), 0, Qt.AlignmentFlag.AlignVCenter)
        left.addSpacing(self.px(10))
        # The ring is no longer in this row: it is a child of the bar, placed by hand midway
        # between the Translation switch and the house. See TopBar.place_between.
        # The ring sign of the main strip (3.66), where a green or red circle was.
        self.dot = banner_icons.Icon("ring", self.px(76), self.px(battery_shown.Mark.TALL), self.px, theme.palette)
        self.dot.setParent(bar)
        self.dot.setEnabled(False)
        bar.icons = [self.dot]          # so light_the_signs keeps it, with the others
        self.title_label = QtWidgets.QLabel()
        self.title_label.setObjectName("title")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignVCenter)
        # The rakat reads with the prayer it belongs to - "Dhuhr, 2 Nafl" then "Rakat 2 of 2" -
        # rather than being stranded at the other end of the banner. Centred in the row, not
        # stretched, so its box is the same height as the one beside it.
        left.addSpacing(self.px(10))
        self.rakat_label = QtWidgets.QLabel()
        self.rakat_label.setObjectName("rakat")
        left.addWidget(self.rakat_label, 0, Qt.AlignmentFlag.AlignVCenter)
        left.addStretch(1)
        grid.addLayout(left, 0, 0)

        # Dead centre: the switch that takes the meaning off the screen and leaves the Arabic.
        #
        # The prayer's name in Arabic was here until 1.75, and it was the one thing in the bar
        # that nobody needed: you are three touches into Dhuhr and the English name of it is
        # already in the box at the left-hand end. Harry asked for the switch in its place,
        # and for the reason the rest of this comment is about.
        #
        # Praying with the Arabic alone was possible before -- it is what "Arabic only" in
        # Settings does -- but that is a LANGUAGE, so choosing it turned the menus, the du'as,
        # the sayings and the wu'du steps Arabic too. Somebody who reads English menus and
        # wants the Arabic alone in front of them while they pray had no way to say so. This
        # is that, and nothing else: it hides a column on this screen and touches no setting
        # that any other screen reads.
        #
        # The word beside it for the same reason the Settings switches have one -- a knob on
        # its own, read from a few feet away, says nothing about what it does.
        # DEAD CENTRE IS NOW THE RING, AND THIS REVERSES 2.52 RATHER THAN QUIETLY REPLACING
        # IT. Harry, 4 December 2026: "move ring to dead centre translation / transliteration
        # on rights of it, and prayer/rakaat to the left of it."
        #
        # The switch held this spot from 1.75, for a reason the old comment gave well: the
        # prayer's Arabic name was here and nobody needed it, while a control you reach for
        # mid-prayer did. That reason still holds -- the switches are still on this strip and
        # still reachable. What changed is that there are TWO of them now, so "dead centre"
        # could no longer mean the pair of them without the pair growing lopsided as the words
        # change length in ten languages. A single round dot is the one thing on this bar that
        # is the same width in every language, which makes it the only honest thing to centre.
        centre = self.dot
        bar.centre = centre
        # THE SAME HEIGHT AS EVERY OTHER STRIP, and this is measured rather than eyeballed.
        #
        # It was `switch height + px(24)`, a number of its own that answered to nothing. On a
        # 16:9 screen that comes to 80 against the standard 72, so on the bench they look
        # alike and nothing shows. On Harry's main display, which is 1920x1200, banner_height
        # takes the slack a taller screen leaves and returns 120 -- while this stayed at 80.
        # FORTY PIXELS SHORT, on the one screen he actually uses. "during the prayer steps,
        # the top banner height is shorter to the standard top banner height, make it the
        # same."
        #
        # TWO LINES, AND THE SECOND IS THE ONE THAT HOLDS. Registering it in self.banners is
        # what makes it follow a resize; set_banner_heights then owns its height for the rest
        # of the window's life. Sabotaging the setFixedHeight below -- putting the old
        # `switch + px(24)` back -- made no test fail, because the first resize corrects it.
        #
        # It stays because it is not quite redundant: it covers the moment between the player
        # being built and the first resize arriving. That moment is real and it is too short
        # to write an honest test around, so it is said here instead of being dressed up as a
        # guarantee.
        bar.setFixedHeight(self.banner_height())
        self.banners = getattr(self, "banners", [])
        self.banners.append(bar)

        right = QtWidgets.QHBoxLayout()
        # THE SAME GAP AS THE LEFT-HAND ROW, which is what "equal distance apart from one
        # another" comes to once the ends are pinned. Volume is hard against one edge and the
        # house hard against the other -- "home and volume icon stay the same location
        # throughout" -- so the spacing is the only thing left to make even, and both rows now
        # ask for px(12).
        right.setSpacing(self.px(12))
        right.addStretch(1)
        # THE TWO SWITCHES, to the right of the ring. One column of the screen below can hold
        # the meaning OR the Arabic in letters you can say, never both, so the switches clear
        # each other -- see set_meaning and set_transliteration.
        self.meaning_word = QtWidgets.QLabel(self.t("player.meaning"))
        self.meaning_word.setObjectName("meaningWord")
        self.meaning_word.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        right.addWidget(self.meaning_word, 0, Qt.AlignmentFlag.AlignVCenter)
        self.meaning_switch = Switch(self.settings.meaning,
                                     scale=self.s * BIGGER_ON_THE_PRAYER_STRIP)
        self.meaning_switch.setObjectName("meaningSwitch")
        self.meaning_switch.toggled.connect(self.set_meaning)
        right.addWidget(self.meaning_switch, 0, Qt.AlignmentFlag.AlignVCenter)
        self.translit_word = QtWidgets.QLabel(self.t("player.transliteration"), bar)
        self.translit_word.setObjectName("meaningWord")
        self.translit_word.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.translit_switch = Switch(self.settings.transliteration,
                                      scale=self.s * BIGGER_ON_THE_PRAYER_STRIP)
        self.translit_switch.setParent(bar)
        self.translit_switch.setObjectName("translitSwitch")
        self.translit_switch.toggled.connect(self.set_transliteration)
        # ONLY ON A MAT WHOSE LANGUAGE CAN READ IT -- see transliteration_offered. Left out of
        # the row rather than hidden in it, because a hidden widget leaves its spacer behind
        # and the gap before the house would come out twice the width of every other gap on
        # the strip. A language change rebuilds this bar, so deciding here is enough.
        if self.transliteration_offered():
            right.addSpacing(self.px(12))
            right.addWidget(self.translit_word, 0, Qt.AlignmentFlag.AlignVCenter)
            right.addWidget(self.translit_switch, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.translit_word.hide()
            self.translit_switch.hide()
        right.addSpacing(self.px(12))
        # NOTHING AT THIS END BUT THE HOUSE. The volume went to the start of this strip at
        # 2.52 and the ring sits between the switch and the house, placed by the bar itself.
        #
        # This end of the row was empty for one release and the history is worth keeping. At
        # 2.50 Harry asked for volume in the top banner and nowhere else and, asked what that
        # meant here, chose to take the slider off -- which left no volume control anywhere on
        # the mat while a prayer was on screen, since this is the only strip showing then and
        # the 7in's bar had moved to the main strip long ago. A day later: "i want to put the
        # volume icon there, this will make it consistent across all screens." It is the same
        # key as every other strip carries, so the warning the old comment left -- that volume
        # must come back as the control the rest of the mat uses and not as something drawn
        # for this bar alone -- is honoured by there being only one such control to come back.
        # The house, last in the row and hard against the right edge -- the same place, and
        # the same button, as every other strip on the mat. See way_home_button.
        house = self.way_home_button()
        right.addWidget(house, 0, Qt.AlignmentFlag.AlignVCenter)
        grid.addLayout(right, 0, 2)
        # NOTHING IS PLACED "BETWEEN" ANY MORE. The ring was put halfway between the switch
        # and the house at 2.52 and is now dead centre, so the pair of anchors that measured
        # that gap are left empty rather than pointed at something that no longer needs them.
        # TopBar.place_between still exists and does nothing while these are None -- see the
        # note there, which records that it is unused rather than letting it look live.
        bar.between = None
        bar.before = None
        self.dot.setParent(bar)
        self.dot.show()

        self.bar = bar
        lay.addWidget(bar)

        self.progress = ProgressLine(self.px(6))
        lay.addWidget(self.progress)

        self.slide = PrayerPage(self)
        self.slide.tapped.connect(self.on_tap)
        self.slide.tasbih.tapped.connect(self.tap_bead)
        # Nothing is shown when a prayer finishes. There used to be a hadith and a passage of
        # the Qur'an for the day here, and Harry had it taken out: the mat has a Qur'an section
        # and a hadith section of its own now, so a quotation nobody asked for at the end of a
        # prayer was a page to get past rather than a page to read.
        al = QtWidgets.QVBoxLayout(self.slide.ask)
        al.addStretch(1)
        al.setContentsMargins(self.px(80), 0, self.px(80), 0)
        q = QtWidgets.QLabel(self.t("player.leave_title"))
        q.setAlignment(Qt.AlignmentFlag.AlignCenter)
        q.setWordWrap(True)
        al.addWidget(q)
        hint = QtWidgets.QLabel(self.t("player.leave_hint"))
        hint.setObjectName("askHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        al.addWidget(hint)
        al.addSpacing(self.px(28))
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        stay = no_focus(QtWidgets.QPushButton(self.t("player.stay")))
        stay.setObjectName("pill")
        stay.clicked.connect(self.slide.ask.hide)
        leave = no_focus(QtWidgets.QPushButton(self.t("player.leave")))
        leave.setObjectName("primary")
        leave.clicked.connect(self.stop)
        row.addWidget(stay)
        row.addSpacing(self.px(20))
        row.addWidget(leave)
        row.addStretch(1)
        al.addLayout(row)
        al.addStretch(1)

        lay.addWidget(self.slide, 1)
        self.update_status()
        return w

    def start(self, prayer: str, entry: UnitEntry) -> None:
        self.battery.charger.put_away()
        unit = self.content.units[entry.unit_id]
        session = PrayerSession(unit, self.content, self.school.step_overrides)
        self.session = session
        self.rooms.began(prayer, entry)
        self.prayer = prayer
        self.kind = entry.kind
        if self.counts_dhikr:
            self.slide.tasbih.show_dhikr(self.content.dhikr)   # back to 33, 33, 33
        self.title = f"{self.prayer_name(prayer)}, {self.content.unit_label(entry, self.pack, self.english)}"
        self.title_label.setText(self.title)
        # Greyed out where there is nothing to hide: Arabic only, or a language the mat has no
        # translation file for. A switch that does nothing is worse than no switch, and this
        # is the one screen where the person can see for themselves that it is off.
        self.show_the_meaning_switch()
        self.bar.place_centre()
        self.stack.setCurrentWidget(self.player)
        self.slide.set_dim(self.veil_percent())
        if self.side is not None:
            self.side.show_prayer()
            self.side.set_dim(self.side_veil_percent())
        self.show_volume()
        unit_rakats = self.content.units[entry.unit_id].rakats
        translation = self.translation
        if translation is not None and translation.intention:
            # The intention is said in the language chosen for the translation.
            intention = translation.intend(unit_rakats, entry.kind,
                                           prayer if prayer in translation.prayers else self.prayer_name(prayer))
        else:
            intention = self.t("intention", n=unit_rakats, kind=self.t(f"kind.{entry.kind}"),
                               prayer=self.prayer_name(prayer))
        steps = list(session.pages)
        if self.counts_dhikr:
            # After the salam of a fardh prayer, before the beads: astaghfirullah three times,
            # then Ayat al-Kursi. Added here rather than in the units, since the same unit can
            # be fardh or sunnah.
            for step_id in AFTER_FARDH:
                if step_id in self.content.steps:
                    steps.append(SessionPage(len(steps), StepRef(step_id),
                                             self.content.steps[step_id], steps[-1].rakat))
        self.text_pages = build_pages(steps, self.content, self.pack, self.english,
                                      intention=intention, translation=translation)
        session.set_pages([SessionPage(i, p.ref, p.step, p.rakat) for i, p in enumerate(self.text_pages)])
        self.refresh()

    def prayed_and_left(self) -> tuple[str, str] | None:
        """Left during what comes after the salaam of a fardh: the prayer itself was prayed, and has its lamp (2 January
        2027). Ninety-nine beads are a long time for a child, and it was only marked at the last of them."""
        s = self.session
        if s is None or self.rooms.praying is None or not s.pages:
            return None
        after = s.finished or s.current.ref.step_id in AFTER_FARDH
        return self.rooms.finished() if after else None

    def see_to_the_prayer(self) -> None:
        """A prayer is being left, by its own way out or by the house on the strip."""
        done = self.prayed_and_left()
        if done is not None:
            QtCore.QTimer.singleShot(0, lambda: self.ask_who_has_left(done))

    def stop(self) -> None:
        self.see_to_the_prayer()
        self.stop_audio()
        self.session = None
        self.rooms.praying = None
        if self.side is not None:
            self.side.show_idle()
        self.text_pages = []
        self.last_click = None
        self.slide.ask.hide()
        if self.prayer == TARAWEEH:            # it has no arches: home, where the next two are offered
            self.prayer = ""
            self.go_home()
        elif self.prayer:
            self.open_prayer(self.prayer)
        else:
            self.go_home()

    def picture(self, name: str) -> Path:
        """Where a posture picture lives for the figure chosen in Settings. A set that is
        short of a picture falls back to the original, so a half-finished set still works."""
        figure = self.settings.figure
        if figure and figure != "boy":
            theirs = self.assets / "postures" / figure / Path(name).name
            if theirs.is_file():
                return theirs
        return self.assets / name

    def set_figure(self, figure: str) -> None:
        self.settings.figure = figure
        self.persist()
        self.posture_modes = load_posture_modes(self.assets, figure)
        self.images = PixmapCache()          # the old figure's pictures are no longer wanted
        for view in (self.slide.posture, getattr(self.side, "posture", None)):
            if view is not None:
                view.cache = self.images
                view.modes = self.posture_modes
        if self.playing:
            self.refresh()
        elif self.side is not None:
            self.side.show_idle()

    def show_the_meaning_switch(self) -> None:
        """Put the switch in the bar the way the settings leave it, and grey it out if there
        is no meaning to be had."""
        there = self.translation is not None
        self.meaning_switch.setEnabled(there)
        self.meaning_word.setEnabled(there)
        was = self.meaning_switch.blockSignals(True)
        self.meaning_switch.setChecked(bool(self.settings.meaning) and there)
        self.meaning_switch.blockSignals(was)

    def set_meaning(self, yes: bool) -> None:
        """The switch in the prayer bar: show the meaning beside the Arabic, or don't.

        Redrawn with show_page rather than refresh, which is the whole of this method that is
        not obvious. refresh also starts the page's recitation again, so flipping the switch
        halfway through Al-Fatiha would take the reciter back to the beginning of it. The red
        word comes back by itself: follow_audio sets it sixteen times a second.
        """
        self.stir()
        self.settings.meaning = bool(yes)
        if yes:
            self.settings.transliteration = False
        self.sync_word_switches()
        self.persist()
        page = self.current_page
        if page is not None:
            self.slide.show_page(page, self.assets)

    def set_transliteration(self, yes: bool) -> None:
        """The other switch in the prayer bar: the Arabic in letters you can say.

        Harry, 4 December 2026: "only 1 can output to main display, setting one button changes
        the other automatically."

        ONE COLUMN, ONE OCCUPANT. The meaning and the transliteration want the same half of
        the screen, so turning one on turns the other off -- and BOTH OFF is allowed and
        leaves the Arabic alone, which is exactly what the meaning switch did by itself before
        there were two of them. Nothing here takes that away.
        """
        self.stir()
        self.settings.transliteration = bool(yes)
        if yes:
            self.settings.meaning = False
        self.sync_word_switches()
        self.persist()
        page = self.current_page
        if page is not None:
            self.slide.show_page(page, self.assets)

    def sync_word_switches(self) -> None:
        """Put both knobs where the settings say, without setting either of them off again.

        THE BLOCK IS NOT LOAD-BEARING, AND THE FIRST VERSION OF THIS NOTE SAID IT WAS. It
        claimed that without it the knob moving to follow would call back into the other
        setter and undo the press -- pressing Transliteration, watching Meaning go off, and
        watching Transliteration go off behind it. **Sabotaging the block changed nothing**,
        so that was wrong, and the reason is worth writing down instead: a setter only clears
        the other setting when it is turning ON (`if yes:`), and the knob that follows is
        always being turned OFF. The callback is harmless by construction.

        It stays because the callback is still waste -- a second `stir`, a second `persist`
        and a redundant redraw per press -- not because it prevents a fault. A guard that is
        described as holding something up, when it isn't, is worse than no guard: the next
        person to touch this would leave the real reason alone and trust a sentence.
        """
        for switch, state in ((getattr(self, "meaning_switch", None), self.settings.meaning),
                              (getattr(self, "translit_switch", None),
                               self.settings.transliteration)):
            if switch is None or sip_deleted(switch):
                continue
            was = switch.blockSignals(True)
            switch.setChecked(bool(state))
            switch.blockSignals(was)
            switch.update()

    @staticmethod
    def reads_latin(pack) -> bool:
        """Whether a language is written in the Latin alphabet, read off its own name.

        Every pack already says what it calls itself -- "Español", "Русский", "中文" -- and the
        letters of that name are the language's alphabet. No list of language codes to keep up
        to date and no new field: a pack added tomorrow answers for itself.
        """
        letters = [c for c in (getattr(pack, "native_name", "") or "") if c.isalpha()]
        return bool(letters) and all(unicodedata.name(c, "").startswith("LATIN")
                                     for c in letters)

    def transliteration_source(self):
        """The pack whose transliteration this mat shows, or None if it should show none.

        Harry, 5 December 2026: "wouldnt spanish / french and any language that use the same
        characters as this transliteration (english) can use the same one? if so, make it
        available."

        THIS REVERSES 2.72, WHICH GAVE THE ENGLISH ONE TO EVERY LANGUAGE. Its note said a
        Latin transliteration "is the same text whatever language the menus are in, so an
        English fallback here is a real answer", and that is only true for a reader of the
        Latin alphabet. An Arabic or Urdu mat was being offered the prayer spelled out in
        letters its reader does not need, in place of the script they already read; Russian,
        Hindi, Bengali and Chinese were being offered it in an alphabet that is not theirs --
        and the request this feature answers was for a transliteration "in their own language".

        So: a pack's own transliteration first, always. Otherwise the English one, but only
        for a language that writes in the same letters. Otherwise none, and no switch.
        """
        if getattr(self.pack, "transliteration", None):
            return self.pack
        if not self.reads_latin(self.pack):
            return None
        english = self.packs.get("en") if hasattr(self, "packs") else None
        return english if getattr(english, "transliteration", None) else None

    def transliteration_offered(self) -> bool:
        return self.transliteration_source() is not None

    def transliteration_for(self, page):
        """The page's Arabic written in letters the reader can say, line for line, and which of
        its groups to light for each Arabic word -- (lines, lights) -- or (None, None).

        THE TWO COME FROM THE SAME PACK OR NOT AT ALL. The lights are indices into one
        particular text; taking the lines from one pack and the lights from another would light
        groups by number in a line they were never worked out for. Which pack that is, and
        which languages get one at all, is transliteration_source's to decide.
        """
        pack = self.transliteration_source()
        said = getattr(pack, "transliteration", None) or {}
        if not said or not page.recitation:
            return None, None
        lines = said.get(page.recitation)
        if not lines:
            return None, None
        start = page.first_segment
        end = start + len(page.arabic)
        lights = (getattr(pack, "transliteration_lights", None) or {}).get(page.recitation)
        return lines[start:end], (lights[start:end] if lights else None)

    def transliteration_unchecked(self) -> bool:
        """Whether the transliteration on screen has been read by anybody qualified.

        ONE FIELD DECIDES IT AND NOBODY HAS TO REMEMBER ANYTHING. `reviewedBy` is None in
        every pack today. When a reviewer signs one, the notice on the prayer screen stops
        appearing for that language without a release, a flag or a conversation.
        """
        # THE SIGNATURE THAT COUNTS IS ON THE PACK THE WORDS CAME FROM. A Spanish mat shows the
        # English transliteration, so it is the English pack's reviewer who has to have read
        # it -- signing the Spanish pack's menus does not vouch for a text it does not carry.
        pack = self.transliteration_source() or self.pack
        return not (getattr(pack, "reviewed_by", None) or getattr(pack, "reviewedBy", None))

    @property
    def translation(self):
        """The meaning shown beside the Arabic during a prayer, or None for Arabic only.

        It used to be a setting of its own -- "Translation beside Arabic", a second dropdown
        next to the language one. Harry had it taken out: the mat asks which language you read
        in, and then asking again which language you would like the meaning in is the same
        question wearing a hat. One choice now drives the menus, the du'as, the sayings, the
        wu'du steps, the Qur'an and this.

        A PERSONAL translation of the chosen language wins over the public one. That is what
        the old dropdown was really for on this mat: the licensed Clear Qur'an text is keyed
        en-clear, not en, so with the dropdown gone it would have become unreachable on the
        machine of the one person who has a copy. Installing the file is now the whole of
        choosing it.
        """
        if self.settings.lang == ARABIC_ONLY:
            return None
        got = self.content.translations
        wanted = self.settings.lang
        personal = next((t for key, t in sorted(got.items())
                         if getattr(t, "personal", False) and key.split("-")[0] == wanted), None)
        return personal or got.get(wanted)

    @property
    def playing(self) -> bool:
        return self.session is not None and self.stack.currentWidget() is self.player

    @property
    def counts_dhikr(self) -> bool:
        """Only a fardh prayer ends on the beads; the sunnah, nafl and witr units do not."""
        return self.kind == "farz" and self.content.dhikr.usable

    @property
    def counting(self) -> bool:
        return self.playing and self.session.finished and self.counts_dhikr

    @property
    def current_page(self) -> TextPage | None:
        s = self.session
        if s is None or not self.text_pages:
            return None
        return self.text_pages[min(s.position, len(self.text_pages) - 1)]


    def refresh(self) -> None:
        s = self.session
        page = self.current_page
        if s is None or page is None:
            return
        self.rakat_label.setText(self.t("player.rakat", n=page.rakat, total=s.total_rakats))
        self.progress.set_value(1.0 if s.finished else s.progress)
        self.slide.show_page(page, self.assets)
        # A fardh prayer ends on the counted dhikr; everything else simply ends.
        counting = s.finished and self.counts_dhikr
        self.slide.done.setVisible(False)
        self.slide.tasbih.setVisible(counting)
        if counting:
            self.slide.tasbih.raise_()
        self.play_page(page)
        if counting:
            self.play_dhikr(self.content.dhikr.salam_key, self.slide.tasbih.salam)
        QtCore.QTimer.singleShot(0, self.preload)

    def audio_for(self, page: TextPage | None) -> Timings | None:
        """The recording for this page's recitation, if there is one and audio is switched on."""
        if page is None or not self.settings.recitation or not self.recitation.available:
            return None
        return self.timings.get(page.recitation)

    def play_page(self, page: TextPage) -> None:
        """Plays exactly the verses on this screen, then follows them word by word."""
        self.stop_audio()
        timings = self.audio_for(page)
        if timings is None or self.session is None or self.session.finished:
            return
        span = timings.span_for(page.first_segment, page.first_segment + len(page.arabic) - 1)
        # Said more than once (the X3 and X2 screens): play it that many times.
        if span is None or not self.recitation.play(timings.audio, span, times=page.repeat):
            return
        self.follow.start()

    def stop_audio(self) -> None:
        self.follow.stop()
        self.dhikr_follow.stop()
        self.dhikr_now, self.dhikr_then = None, None
        self.recitation.stop()
        self.slide.set_highlight(None)
        self.slide.tasbih.salam.set_highlight(None)
        self.slide.tasbih.tahlil.set_highlight(None)

    # The beads screen: the salam dua as it appears, a recording with every count, the tahlil
    # once the last bead is done.

    def play_dhikr(self, key: str, line=None, then=None) -> None:
        """Plays one of the dhikr recordings, lighting [line]'s words as they are said, and
        then does [then], if given, once it has finished."""
        self.stop_audio()
        timings = self.timings.get(key)
        if timings is None or not self.settings.recitation or not self.recitation.available:
            # NOTHING TO PLAY IS NOT A REASON TO STOP HERE. [then] is what comes after this
            # recitation, and with the sound off it comes now. Until 2.74 it was dropped, which
            # nobody could see -- the only [then] was the tahlil's highlight, on a mat that was
            # not playing it. Now it carries the end of the prayer as well, which must arrive
            # silent or not. Deferred, so it never runs inside the press that called this.
            if then is not None:
                QtCore.QTimer.singleShot(0, then)
            return
        span = Span(timings.segments[0].start, timings.segments[-1].end)
        if self.recitation.play(timings.audio, span):
            self.dhikr_now, self.dhikr_then = (key, line), then
            self.dhikr_follow.start()
        elif then is not None:
            QtCore.QTimer.singleShot(0, then)

    def follow_dhikr(self) -> None:
        if self.dhikr_now is None:
            self.dhikr_follow.stop()
            return
        key, line = self.dhikr_now
        position = self.recitation.position()
        if position is None and not self.recitation.busy:
            then = self.dhikr_then
            self.dhikr_follow.stop()
            self.dhikr_now, self.dhikr_then = None, None
            if line is not None:
                line.set_highlight(None)
            if then is not None:
                then()
            return
        if line is None:
            return
        # The words are split where the recording pauses but shown as one line, so count
        # through the parts to find the word's place in the line.
        timings, lit, before = self.timings[key], None, 0
        position = heard(position, timings)
        for part in range(len(timings.segments)):
            word = timings.word_at(part, position) if position is not None else None
            if word is not None:
                lit = (0, before + word)
                break
            before += len(timings.words[part])
        line.set_highlight(lit)

    def tap_bead(self) -> None:
        """A touch on the beads screen counts like the ring."""
        if self.counter_debouncer.accept(time.monotonic()):
            self.count_dhikr()

    def count_dhikr(self) -> None:
        """One count: the bead's number comes down and its recording plays. After the last
        of the ninety-nine, the tahlil is recited."""
        screen = self.slide.tasbih
        bead = screen.beads.current
        if not screen.press():
            return
        dhikr = self.content.dhikr
        then = None
        if screen.done:
            # And after the tahlil, the end of the prayer -- see end_of_salaah.
            then = lambda: self.play_dhikr(dhikr.tahlil_key, screen.tahlil,  # noqa: E731
                                           then=self.end_of_salaah)
        self.play_dhikr(dhikr.beads[bead].key, None, then)

    def follow_audio(self) -> None:
        """Colours the word being recited, sixteen times a second."""
        page = self.current_page
        timings = self.audio_for(page)
        position = self.recitation.position()
        if timings is None or position is None:
            if timings is None or not self.recitation.busy:
                self.follow.stop()           # finished; between repeats, keep watching
            self.slide.set_highlight(None)
            return
        for line in range(len(page.arabic)):
            segment = page.first_segment + line
            word = timings.word_at(segment, heard(position, timings))
            if word is not None:
                self.slide.set_highlight((line, word))
                return
        self.slide.set_highlight(None)

    def preload(self) -> None:
        """Scale the next few posture pictures while the person is reading this page."""
        s = self.session
        if s is None:
            return
        for p in self.text_pages[s.position + 1:s.position + 4]:
            self.images.get(self.picture(p.posture_image), self.slide.posture.size())

    def move(self, action: str) -> None:
        """One click steps through the prayer.

        Leaving mid-prayer: two quick clicks ask "Leave the prayer?". One more quick click
        leaves; pausing and clicking carries on where you were. A ring worn on a finger can be
        double-pressed by accident, so a stray double never loses your place. Going back from
        the first page also leaves, which covers starting the wrong prayer.
        """
        now = time.monotonic()
        if not self.playing:
            return

        # On the beads a click counts one dhikr. Counting means many clicks in a row, so the
        # double-click-to-leave gesture is off here (Menu leaves) and the guard against a
        # button sending two keys per press is as short as it can be without letting one
        # through twice. Going back steps into the prayer again, as it does anywhere else.
        if self.counting and action == NEXT:
            self.last_click = None
            if self.counter_debouncer.accept(now):
                self.count_dhikr()
            return

        if not self.debouncer.accept(now):
            return

        # Only forward clicks count towards a double, so a quick "back then forward" is safe.
        double = action == NEXT and self.last_click is not None and now - self.last_click < DOUBLE_CLICK
        self.last_click = now if action == NEXT else None

        if self.slide.ask.isVisible():
            self.last_click = None
            if double:
                self.stop()
            else:
                self.slide.ask.hide()
            return

        if double:
            self.session.back()          # undo the step the first of the two clicks took
            self.refresh()
            self.ask_leave()
            return

        if action == BACK and self.session.position == 0 and not self.session.finished:
            self.stop()
            return

        changed = self.session.next() if action == NEXT else self.session.back()
        if changed:
            self.refresh()
            # THE END, FOR A PRAYER THAT DOES NOT END ON THE BEADS. A fardh prayer's end is
            # the last of the ninety-nine -- see count_dhikr.
            if self.session is not None and self.session.finished and not self.counts_dhikr:
                self.end_of_salaah()

    def end_of_salaah(self) -> None:
        """"End of Salaah" and OK, which goes back to the prayer's own menu. 2.74.

        Harry, 9 December 2026: "at the end of prayer steps, there should be a pop up box that
        appears "End of Salaah" and button that says OK. this button will take you back the
        main prayer page you were in. so if you were reading 2 sunnah of fajr and finished, the
        popup box button would bring you back to Fajr prayer menu."

        stop() is already that road: it opens self.prayer's menu. Only once per prayer, and not
        over another box -- the shutdown question, an update -- which keep the screen.
        """
        done = self.rooms.finished() if self.session is not None else None    # the lamp, box or no box (3.38)
        if self.session is None or self.notice is not None:
            return
        if self.family.ask_who(done):     # "Who prayed?", on a mat that has a family
            return
        self.say("", title="player.end_title")
        box = self.notice
        box.finish("", self.t("player.end_ok"))
        self.end_box = box
        box.finished.connect(lambda *_: QtCore.QTimer.singleShot(0, self.leave_the_ended_prayer))
        # NOT FOR EVER (2 January 2027): a mat with a box on it does not sleep, and somebody who finishes a prayer and
        # walks away left the screens lit until the battery went. Gone with the box.
        by_itself = QtCore.QTimer(box)
        by_itself.setSingleShot(True)
        by_itself.timeout.connect(box.accept)
        by_itself.start(ASK_FOR)

    def ask_who_has_left(self, done) -> None:
        """"Who prayed?" on the page they left for, unless the mat has something else to say by now."""
        if not (self.playing or self.asleep or self.calling or self.updating or self.notice is not None):
            self.family.ask_who(done)

    def leave_the_ended_prayer(self) -> None:
        """After OK: the prayer's menu, if the prayer is still the one that ended."""
        self.end_box = None
        if self.session is not None and self.session.finished:
            self.stop()

    @property
    def ending(self) -> bool:
        box = getattr(self, "end_box", None)
        return box is not None and box is self.notice and not sip_deleted(box) and box.isVisible()

    def ask_leave(self) -> None:
        # last_click stays set, so one more quick click confirms.
        self.slide.ask.setGeometry(self.slide.rect())
        self.slide.ask.show()
        self.slide.ask.raise_()

    def on_tap(self, action: str) -> None:
        self.move(action)

    def sound_to_hold(self):
        """The player the middle button should hold, or None if there is nothing to hold.

        Two players can be sounding outside a prayer, and they are told apart by which screen
        is in front rather than by asking both: the radio is the radio screen's, and the
        recitation is the Qur'an's. A station playing while somebody reads the Qur'an would
        otherwise mean one press stopping the wrong thing.

        ALREADY HELD COUNTS, because the press that lets it go has to find it too. A player
        that is merely finished does not -- there is nothing there to pause, and a press on a
        quiet screen should do what it has always done.
        """
        # THE RADIO IS NOT HELD ANY MORE, since 2.74: its screen takes the press itself and
        # does what a touch does -- see RadioScreen.middle(), and on_button, which hands it
        # over before asking this. On the radio screen there is nothing here to hold, and the
        # recitation playing behind it is still not this press's to take.
        radio = getattr(self, "radio_screen", None)
        if radio is not None and self.showing(radio):
            return None
        said = getattr(self, "recitation", None)
        if said is not None and (said.playing or said.held):
            return said
        return None

    def showing(self, widget) -> bool:
        """Whether a widget is the one actually in front, through however many stacks."""
        return widget is not None and widget.isVisible() and not sip_deleted(widget)

    def on_button(self, action: str) -> None:
        # Asleep, a press on the ring wakes the mat and does nothing else. It used to restart
        # the idle clock and fall through to move(), which returns at once on a sleeping mat --
        # so what a child pressing the ring on a dark mat actually got was nothing at all. The
        # ring is the thing that is in their hand; it should be able to turn the mat on, the
        # same as switching it on does in on_devices. The press that turns a thing on is not
        # also a press on what it turns on, which is the rule a phone follows.
        #
        # The return is a guard rather than something you could see today: move() leaves at
        # once when no prayer is running, and sleep ends the prayer on its way out, so there
        # is currently nothing below here for a waking press to fall into. Sabotaging the
        # return changes no test, which is how that was established rather than assumed. It
        # stays because the next screen wired into on_button would be the one it mattered for.
        #
        # NOT ON A MAT WITH A BUTTON OF ITS OWN (2 January 2027): see asleep.py. Bluetooth is off while it sleeps.
        if self.asleep:
            if not self.button_wakes:
                self.wake()
            return
        # A PRESS OF THE RING WHILE THE SLEEP WARNING IS UP IS SOMEBODY BEING THERE (3.01).
        if self.warning_of_sleep:
            self.cancel_the_sleep_warning()
            return
        self.stir()
        self.rooms.stop_moving()       # the ring is a touch too, and it is not a Qt event
        # WHILE THE SHUTDOWN QUESTION IS UP, THE RING ANSWERS IT: the volume buttons step
        # through Restart app / Sleep / Yes and the middle button presses the one chosen.
        # Ahead of the volume rule below, which is the one place a volume button stops
        # meaning volume -- Harry asked for exactly that. See Notice.pick for why the first
        # step lands on the first answer and never on Yes.
        if self.answering_the_shutdown:
            self.volume_sequence.reset()
            box = self.shutdown_box
            if action in (LOUDER, QUIETER):
                box.pick(1 if action == LOUDER else -1)
                # Ten more seconds, but never past SHUTDOWN_ASK_MOST from when it opened.
                spent = int((time.monotonic() - self.shutdown_opened) * 1000)
                left = max(0, self.SHUTDOWN_ASK_MOST - spent)
                self.shutdown_countdown.start(min(self.SHUTDOWN_ASK_FOR, left))
            elif action == NEXT:
                box.commit()
            return
        # AND THE NEW-VERSION BOX (3.48), the same way, so that a press never goes through it to
        # the screen behind. Dismiss comes first round, never Yes.
        newer = self.newer_box
        if newer is not None and newer is self.notice and not sip_deleted(newer) and newer.isVisible():
            self.volume_sequence.reset()
            if action in (LOUDER, QUIETER):
                newer.pick(1 if action == LOUDER else -1)
            elif action == NEXT:
                newer.commit()
            return
        if self.family.ring(action):        # "Who prayed?" is up: up and down go along the family
            self.volume_sequence.reset()
            return
        # BEFORE EVERY SCREEN, because a volume button that works on some screens and not
        # others is a broken volume button. The ring's top and bottom are volume wherever you
        # are; only its middle is the press the screens below read.
        if action in (LOUDER, QUIETER):
            # UP AND DOWN STEER, IN A GAME THAT ASKS FOR THEM (3.24). Harry, 22 December 2026: "the
            # up & down buttons turn the volume up & down which is what it is primarily used for.
            # maybe when this game plays the ring changes and uses up & down buttons to move the
            # lamp instead." Only while the game is being played: a finished game, or any other
            # screen, has the volume back. They are not counted towards the shutdown question,
            # or left-right-left-right in a game would ask it. The call to prayer keeps them.
            steering = self.game_in_front
            if (not self.calling and steering is not None
                    and getattr(steering, "takes_the_arrows", lambda: False)()):
                self.volume_sequence.reset()
                steering.press(action)
                return
            # FOUR VOLUME PRESSES IN A ROW, each the opposite of the last, ask the question the
            # front button asks when it is held -- since 2.76. See buttons.SEQUENCE_PRESSES for
            # why it is not a hold (the ring cannot say one: a press is a finished swipe and
            # letting go is silent) and why it is four (Harry: up then down "someone could put
            # naturally and it will trigger the popup which we dont want. 4 steps is unambigous").
            #
            # THE FOUR PRESSES MUST NOT LEAVE THE SOUND ALTERED. The first three move the volume as
            # they always do, so each press is seen to work; the fourth puts it back to where the
            # first found it and asks. Up, down, up, down nets zero except at an end of the bar,
            # where it does not -- hence restoring the level rather than counting on the sum.
            #
            # EXCEPT DURING A PRAYER, my call: the README's rule is that the ring's long-hold
            # kind of press is ignored there, because asking "shut down?" in the middle of
            # somebody's sujood would be the worst moment the mat could choose. The run is not
            # even counted, so four presses made during a prayer and carried past its end are not
            # a question that arrives late. The front button still asks during a prayer.
            if self.playing:
                self.volume_sequence.reset()
            else:
                step = self.volume_sequence.feed(action, time.monotonic())
                if step == 1:
                    self.volume_before_sequence = (
                        self.settings.volume if self.settings.recitation else 0)
                elif step >= SEQUENCE_PRESSES:
                    self.set_volume(clamp_volume(self.volume_before_sequence))
                    self.show_volume()
                    popup = getattr(self, "volume_popup", None)
                    if popup is not None and not sip_deleted(popup):
                        popup.close()
                    self.ask_to_shut_down()
                    return
            self.nudge_volume(VOLUME_STEP if action == LOUDER else -VOLUME_STEP)
            return
        self.volume_sequence.reset()
        # THE MIDDLE BUTTON HOLDS THE SOUND, outside a prayer. Harry, 3 December 2026: "during
        # playback of quran or radio, the middle button does nothing, which is right but can i
        # make it stop/pause the quran and radio, pressing again will resume it."
        #
        # Outside a prayer, and that guard is the whole of why this sits here rather than
        # further down. During a prayer the middle button advances the step -- "the middle
        # button progresses steps which is great" -- and the recitation playing then belongs
        # to the step, not to the listener. self.playing is the prayer, so a prayer keeps the
        # button and everything else hands it over.
        # THE MIDDLE BUTTON STOPS THE CALL, exactly as touching Stop does. Harry, 9 December
        # 2026: "during the azaan the ring controls the volume, which is fine but the middle
        # button doesn't do anything, I want it to stop the azaan". The volume buttons are
        # handled above and keep working through the call. accept() is what Stop's own click
        # does, so the press and the finger end the call by the same road -- end_the_call.
        if action == NEXT and self.calling:
            self.call_box.accept()
            return
        # THE MIDDLE BUTTON PRESSES OK on "End of Salaah", as a finger would -- see
        # end_of_salaah. The ring is what is in the hand at the end of a prayer.
        if action == NEXT and self.ending:
            self.end_box.accept()
            return
        # THE WU'DU GUIDE TAKES THE MIDDLE BUTTON: on to the next step (3.39).
        guide = self.walks.get("wuduguide")
        if guide is not None and guide.is_open:
            guide.ring(action)
            return
        if action == NEXT and not self.playing and self.rooms.ring_in_the_room():
            return
        if not self.playing and self.rooms.ring_in_the_study(action):
            return
        if not self.playing and self.rooms.ring_in_the_house(action):
            return
        if not self.playing and self.rooms.ring_outdoors(action):
            return
        if not self.playing:
            # THE RADIO SCREEN FIRST, and as a touch rather than a pause -- see middle().
            radio = getattr(self, "radio_screen", None)
            if action == NEXT and radio is not None and self.showing(radio):
                radio.middle()
                return
            # THE KALIMA'S OWN PAGE TAKES THE PRESS FIRST, since 2.84, and as one toggle. The
            # ring reaches the mat down this road as well as down the key one in eventFilter, and
            # before this the two met: the key started the recitation and this, finding a voice
            # sounding, held it in the same breath -- so a press that was meant to start it left it
            # frozen until the touch button was pressed. Harry, 12 December 2026: "the middle
            # button does stop and play but when starting will not play until the play touch
            # button is pressed." One method, one debouncer, so a press that arrives by both roads
            # is still one press.
            if action == NEXT and self.ring_on_the_kalima():
                return
            # IN THE GAP OF LISTEN AND REPEAT nothing is sounding, so the press holds the gap
            # itself: the listener is not hurried on to the next saying (3.38).
            reader = getattr(self, "reader", None)
            if action == NEXT and reader is not None and self.showing(reader) and reader.resting > 0:
                reader.toggle_reciting()
                return
            # THE 99 NAMES BEING READ OUT are silence for most of the time, so the press goes to the story and not to
            # the player (3.62).
            story = self.topic_story()
            if action == NEXT and story and story.telling and getattr(story, "own_clock", False):
                story.press()
                return
            held = self.sound_to_hold()
            # The Qur'an page's own button and the ring do the same thing, and the mark on the button
            # follows whichever was pressed (3.48).
            if (held is not None and action == NEXT and reader is not None and self.showing(reader)
                    and reader.reciting):
                reader.toggle_reciting()
                return
            if held is not None:
                held.carry_on() if held.held else held.hold()
                return
            # THE MIDDLE BUTTON STARTS THE RECITATION WHEN NOTHING IS SOUNDING YET, since 2.75.
            # Harry, 9 December 2026: "during the recitation, the volume buttons and middle
            # button work as intended but the middle button will only work until the display
            # is pressed to play, can the middle button start to play if middle button is
            # pressed first." Until now the press had nothing to hold before the first play and
            # fell through to a screen that does nothing with it, so the ring only began to work
            # once a finger had started the recitation.
            #
            # It does exactly what touching the play button does -- start_reciting, from the top
            # of the page in front -- so the two cannot drift. After that the press is the one
            # above: pause, then resume. Only when the reader is in front, and not while it is
            # already reciting: a verse still being fetched has nothing sounding to hold, and a
            # second press must not start it over from the top of the page.
            reader = getattr(self, "reader", None)
            if (action == NEXT and reader is not None and self.showing(reader)
                    and not reader.reciting):
                reader.start_reciting()
                return
        if self.qibla_open:
            self.compass_screen.skip()             # a press always goes straight on
            return
        if self.timing_open:
            self.timing_press(action)
            return
        # The game is the screen the note above was waiting for: a press here is the whole of
        # how it is played, so it must be caught before move(), which only serves a prayer.
        playing = self.game_in_front
        if playing is not None:
            playing.press(action)
            return
        self.move(action)

    @property
    def timing_open(self) -> bool:
        return hasattr(self, "timing_screen") and self.stack.currentWidget() is self.timing_screen

    def timing_press(self, action: str) -> None:
        """The ring on the tap-along screen. Taps need to be quick, so only the short guard
        against a doubled key press applies."""
        if self.counter_debouncer.accept(time.monotonic()):
            self.timing_screen.press(action == NEXT)

    def on_devices(self, names: list) -> None:
        """The list of Bluetooth buttons the mat can see has changed.

        A NAME THAT WAS NOT THERE BEFORE WAKES THE MAT, which is Harry's: "when the mysalaah
        ring is turned [on] as it will look for the pi, could we wake it up this way also?"

        It can, and this is where: switching the ring on makes the Pi create an input device
        for it, buttons.py notices within two seconds and reports the new list, and arriving
        here is the mat being told the ring has come looking. Reaching for the ring is the
        same intention as reaching for the power button, and it saves crossing the room.

        A name APPEARING, not merely the list changing: a ring switched off, or carried out of
        range, must not wake the mat on its way out. And a ring that reconnects on its own in
        the night will light the mat up -- there is no telling that apart from somebody picking
        it up, and it costs a few minutes of screen before the idle clock puts it back to sleep.

        ONLY ON A MAT WITH NO BUTTON, since 2 January 2027. Harry: "as we have a physical button, i think we
        should lose this function of ring waking up pi to save battery". See asleep.py.
        """
        came = [n for n in names if n not in self.device_names]
        self.device_names = list(names)
        self.update_status()
        if hasattr(self, "devices_label"):
            self.devices_label.setText(self.devices_text())
        if came and self.asleep and not self.button_wakes:
            self.wake()
        self.ring_came_back()

    # The ring that is not there ---------------------------------------------------------------

    #: How long after the app starts before it looks for the ring, how long REMIND & DISMISS
    #: waits before asking again, how soon to look again when the mat was busy, and how long the
    #: question stays up unanswered. The first two are Harry's: 9 December 2026, "after 10
    #: seconds a popup should appear ... remind and dismiss ... after 60 seconds".
    RING_LOOK_AFTER = 10_000
    RING_REMIND_AFTER = 60_000
    RING_BUSY_RETRY = 5_000
    #: MY NUMBER, not his. A question nobody answers must not sit on the screen for ever: a
    #: mat with a box on it is a mat that never sleeps -- see maybe_sleep -- and a child who
    #: walks away from it would leave the panels lit all night. Unanswered, it counts as REMIND.
    RING_ASK_FOR = 30_000

    def watch_the_ring(self) -> None:
        """Start the clock for the first look. Called once, as the app comes up."""
        self.ring_dismissed = False         # DISMISS FULLY: until the app next starts
        self.ring_box = None
        self.ring_timer = QtCore.QTimer(self)
        self.ring_timer.setSingleShot(True)
        self.ring_timer.timeout.connect(self.check_the_ring)
        self.ring_timer.start(self.RING_LOOK_AFTER)

    def ring_is_missing(self) -> bool:
        """A ring this mat knows, and cannot see right now.

        A MAT THAT HAS NEVER SEEN A RING IS NOT MISSING ONE. settings.ring is written the first
        time a ring is met, so an empty one is a mat sold without a ring or one that has not
        been paired yet, and nagging it on every start would be telling a child's mat it is
        broken when it is not. That is my call and not Harry's words, and one line to undo.
        """
        return bool((self.settings.ring or "").strip()) and not self.ring_names()

    def check_the_ring(self) -> None:
        """Ask about the ring if it is missing, and the mat is in a state to be asked."""
        self.ring_timer.stop()
        if self.ring_dismissed or not self.ring_is_missing():
            return
        # NOT OVER A PRAYER, A CALL, A SLEEP OR ANOTHER QUESTION. The box is modal and a prayer
        # is the one thing on this mat that must not be interrupted by housekeeping. It is not
        # counted as a reminder: it looks again shortly, and asks when the mat is quiet.
        if self.playing or self.asleep or self.calling or self.notice is not None:
            self.ring_timer.start(self.RING_BUSY_RETRY)
            return
        self.ask_about_the_ring()

    def ask_about_the_ring(self) -> None:
        """"MySalaah ring not connected", and two ways to put it off."""
        self.say("", title="ring.missing", times=1.5)
        asked = self.notice
        self.ring_box = asked

        def later() -> None:
            self.ring_timer.start(self.RING_REMIND_AFTER)
            asked.reject()

        def never() -> None:
            self.ring_dismissed = True
            asked.reject()

        # ONE LINE OF WHAT TO DO ABOUT IT, under the heading Harry asked for. A heading that
        # only says something is wrong, to a child, is a thing to dismiss. Not a claim about
        # which button switches the ring on -- nobody has measured that -- only that it
        # reconnects itself, which buttons.py does: it looks again every two seconds.
        asked.choose(self.t("ring.missing_hint"), (
            (self.t("ring.remind").upper().replace("&", "&&"), later, False),
            (self.t("ring.dismiss").upper(), never, True),
        ))
        giving_up = QtCore.QTimer(asked)
        giving_up.setSingleShot(True)
        giving_up.timeout.connect(lambda: later() if asked is self.notice else None)
        giving_up.start(self.RING_ASK_FOR)

    # A newer version (3.48)

    #: Milliseconds: the first look, the daily one, after no internet or no answer, and while busy.
    UPDATE_LOOK_AFTER = 60_000
    UPDATE_LOOK_AGAIN = 24 * 60 * 60 * 1000
    UPDATE_TRY_AGAIN = 60 * 60 * 1000
    UPDATE_BUSY_RETRY = 30_000
    UPDATE_ASK_FOR = 30_000

    def watch_for_a_newer_version(self) -> None:
        """Harry, 27 December 2026: a box like the ring's when a new version is out, Yes or Dismiss.

        The asking is done on a plain thread that cannot hold up the screen or the closing of the
        app, and a timer looks for its answer."""
        self.newer_release = None            # found, and not yet put to anybody
        self.newer_box = None
        self.newer_answer: list = []
        self.newer_timer = QtCore.QTimer(self)
        self.newer_timer.setSingleShot(True)
        self.newer_timer.timeout.connect(self.time_to_look_for_a_newer_version)
        self.newer_listen = QtCore.QTimer(self)
        self.newer_listen.setInterval(500)
        self.newer_listen.timeout.connect(self.hear_about_a_newer_version)
        self.newer_timer.start(self.UPDATE_LOOK_AFTER)

    def time_to_look_for_a_newer_version(self) -> None:
        if self.newer_release is not None:
            return self.offer_the_newer_version()
        self.look_for_a_newer_version()

    def look_for_a_newer_version(self) -> None:
        from . import update as updater
        if self.newer_listen.isActive():
            return
        answer, url, check = self.newer_answer, self.update_url(), updater.check
        answer.clear()

        def ask() -> None:
            try:
                answer.append(check(url))
            except Exception as why:             # noqa: BLE001 - no internet is not news
                answer.append(why)
        threading.Thread(target=ask, daemon=True).start()
        self.newer_listen.start()

    def hear_about_a_newer_version(self) -> None:
        if self.newer_answer:
            self.newer_listen.stop()
            self.update_answered(self.newer_answer.pop())

    def update_answered(self, answer) -> None:
        from . import update as updater
        if isinstance(answer, Exception):
            return self.newer_timer.start(self.UPDATE_TRY_AGAIN)
        if not updater.newer(answer.version, __version__) or answer.version == self.settings.update_skipped:
            self.newer_release = None
            return self.newer_timer.start(self.UPDATE_LOOK_AGAIN)
        self.newer_release = answer
        self.offer_the_newer_version()

    def free_to_be_asked(self) -> bool:
        """Only at the front door or the five arches, with nothing sounding and no other box:
        never over a prayer, the call, a game, sleep or anything somebody has opened."""
        other = getattr(self, "online_box", None)
        return not (self.asleep or self.updating or self.calling or self.notice is not None
                    or self.battery.too_low_to_update()
                    or not self.at_rest() or self.something_is_sounding()
                    or (other is not None and not sip_deleted(other) and other.isVisible()))

    def offer_the_newer_version(self) -> None:
        release = self.newer_release
        if release is None:
            return
        if not self.free_to_be_asked():
            return self.newer_timer.start(self.UPDATE_BUSY_RETRY)
        self.say("", times=1.5)
        asked = self.newer_box = self.notice
        said = (self.t("update.offer", number=release.version, size=round(release.bytes / 1_000_000))
                if release.bytes else self.t("update.found", number=release.version))

        def dismiss() -> None:
            self.newer_release = None
            self.settings.update_skipped = release.version
            self.persist()
            self.newer_timer.start(self.UPDATE_LOOK_AGAIN)
            asked.reject()

        def yes() -> None:
            self.newer_release = None
            self.newer_timer.start(self.UPDATE_LOOK_AGAIN)
            asked.reject()
            # After the box has finished closing: see offer().
            QtCore.QTimer.singleShot(0, lambda: self.install_the_newer_version(release))

        asked.choose(said, ((self.t("update.dismiss").upper(), dismiss, True),
                            (self.t("update.yes").upper(), yes, False)))
        giving_up = QtCore.QTimer(asked)
        giving_up.setSingleShot(True)
        giving_up.timeout.connect(lambda: self.put_the_newer_version_away() if asked is self.notice else None)
        giving_up.start(self.UPDATE_ASK_FOR)

    def put_the_newer_version_away(self, again_in: int = 0) -> None:
        """Take the box down unanswered: nobody said no, so it is asked again."""
        box = getattr(self, "newer_box", None)
        if box is None or box is not self.notice or sip_deleted(box):
            return
        self.newer_timer.start(again_in or self.UPDATE_TRY_AGAIN)
        box.reject()

    def install_the_newer_version(self, release) -> None:
        if self.playing or self.calling:
            self.newer_release = release
            return self.newer_timer.start(self.UPDATE_BUSY_RETRY)
        if self.ask_a_grown_up(lambda: self.install_the_newer_version(release)):
            return
        self.apply_update(release)

    def ring_came_back(self) -> None:
        """The ring has connected while the question was on screen: take the question away.
        No reminder is set -- there is nothing left to remind anybody of."""
        box = getattr(self, "ring_box", None)
        if box is not None and box is self.notice and not sip_deleted(box) and self.ring_names():
            box.reject()

    def ring_names(self) -> list[str]:
        """The Bluetooth input devices that are a ring rather than a speaker.

        A Bluetooth speaker is an input device too: A/V Remote Control gives it play, pause and
        volume keys, so buttons.py sees it on the same bus as the ring and reports both. Until
        1.83 both names landed in one sentence under "MySalaah Ring", which is what Harry
        reported -- "when both Bluetooth devices are connected they are being displayed both on
        a single sentence". The speaker has a line of its own now, so it comes out of this one.

        Matched by name, because the name is what the two sources have in common: the kernel
        gives the input device a name and BlueZ gives the same device the same name. If no
        speaker is known -- nothing connected, or Settings not opened yet -- nothing is taken
        out, so the worst case is the old behaviour rather than a ring that has gone missing.

        A BOUND MAT SUBTRACTS NOTHING, SINCE 2.69, AND THIS IS A FAULT HARRY FOUND ON THE MAT.
        His ring was working -- driving the volume in real time -- while Settings read "Not
        connected", and it only went wrong once the Bluetooth check had run.

        The subtraction was eating the ring. `speaker_name` is set from the first connected
        device BlueZ offers as audio, and THE D01 PRO RING ADVERTISES HANDSFREE, so BlueZ
        offers the ring. 2.67 noticed half of this and fixed the half you can see -- the
        Audio / Headphones row takes its name from the PipeWire sink, which is why his read
        "XinYi" correctly in the same photograph -- but left `speaker_name` taking the BlueZ
        name. So the mat struck its own ring off its own ring list and drew a red dot beside
        a ring that was working. A half-fix is how this kind of thing survives: the visible
        half looked right and nothing was left to notice the other.

        The subtraction is also UNNECESSARY on a bound mat now. Since 2.68 a mat that knows
        its ring holds nothing else at all -- that is the whole narrowing rule in buttons.py
        -- so every name in this list is already the ring's, and there is nothing a speaker
        could have put there. Removing the step beats correcting which name it removes,
        because it takes the whole class of fault out rather than this instance of it.

        The fallback stays for a mat that has not learned a ring yet, where the narrowing does
        not apply and a speaker's media keys really can be in the list.
        """
        if (getattr(self, "settings", None) is not None
                and (self.settings.ring or "").strip()):
            return list(self.device_names)
        speaker = (getattr(self, "speaker_name", "") or "").strip()
        # Compared whole, not as a substring. An empty speaker name then matches nothing and
        # the list comes back untouched, which is what "no speaker known yet" has to do -- so
        # there is no guard above this for the empty case; it would be a line with no effect.
        # A substring test would do the opposite and drop everything, every name containing "".
        return [n for n in self.device_names if n.strip() != speaker]

    def update_status(self) -> None:
        # Both ring signs ask "is the ring here", so they count only the inputs that are not the speaker. The
        # circle this strip had until 3.66 asked "is there a button", and a speaker's keys lit it; a picture of a
        # ring cannot say that.
        ring_here = bool(self.ring_names())
        dot = getattr(self, "dot", None)
        if dot is not None and not sip_deleted(dot):
            dot.setToolTip(self.t("button.connected") if ring_here else self.t("button.disconnected"))
        self.light_the_signs()
        ring = getattr(self, "ring_dot", None)
        if ring is not None:
            ring.set_color(MINT if ring_here else BRICK)
            ring.setToolTip(self.t("button.connected") if ring_here
                            else self.t("button.disconnected"))

    def eventFilter(self, obj, ev):
        # Anything a person does puts off going to sleep. Touches and presses both, because a
        # mat may have a touchscreen, a keyboard, a Bluetooth button, or all three.
        if ev.type() in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.KeyPress,
                         QtCore.QEvent.Type.TouchBegin):
            # NOT while asleep. A touch on a sleeping mat does not wake it -- the button on the
            # box is the only way back, deliberately, so a knee on the mat cannot start the
            # thing up -- and rearming the going-to-sleep clock for a sleep it is already in
            # left a timer counting down to nothing, over and over, all night.
            if not self.asleep:
                self.stir()
        # A tap or a press during the walk into an arch cuts it short, so what was touched is
        # seen at once. The event is not swallowed: the walk is only a picture over the top, and
        # the units underneath have been live since the moment the arch was tapped.
        if self.veil.running and ev.type() in (QtCore.QEvent.Type.MouseButtonPress,
                                               QtCore.QEvent.Type.KeyPress):
            self.veil.stop()
        rooms = getattr(self, "rooms", None)
        if rooms is not None and ev.type() in (QtCore.QEvent.Type.MouseButtonPress,
                                               QtCore.QEvent.Type.KeyPress):
            rooms.stop_moving()
        if ev.type() == QtCore.QEvent.Type.KeyPress:
            key = ev.key()
            if ev.modifiers() & Qt.KeyboardModifier.ControlModifier and key == Qt.Key.Key_Q:
                QtWidgets.QApplication.instance().quit()
                return True
            if self.qibla_open:
                stand_in = getattr(self.facing.compass, "turn", None)
                if stand_in and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                    stand_in(5 if key == Qt.Key.Key_Right else -5)   # trying it without a chip
                    return True
                if key in NEXT_KEYS or key in BACK_KEYS or key == Qt.Key.Key_Escape:
                    if not ev.isAutoRepeat():
                        self.compass_screen.skip()
                    return True
            if self.timing_open and (key in NEXT_KEYS or key in BACK_KEYS or key == Qt.Key.Key_Escape):
                if not ev.isAutoRepeat():
                    if key == Qt.Key.Key_Escape:
                        self.timing_screen.leave()
                    else:
                        self.timing_press(NEXT if key in NEXT_KEYS else BACK)
                return True
            if self.game_open and (key in NEXT_KEYS or key in BACK_KEYS
                                   or key == Qt.Key.Key_Escape):
                if not ev.isAutoRepeat():
                    if key == Qt.Key.Key_Escape:
                        self.open_the_children_menu()
                    else:
                        self.game_in_front.press(NEXT if key in NEXT_KEYS else BACK)
                return True
            if (not self.playing and not self.asleep and key in NEXT_KEYS
                    and self.in_front_of_the_kalima()):
                # THE RING STARTS AND STOPS THE KALIMA, since 2.82. Harry, 12 December 2026: "in
                # each of the 6 kalima pages, I want the ring to be able to start and stop the
                # recitation." The ring's button is a NEXT key; one press, one toggle.
                if not ev.isAutoRepeat():
                    self.ring_on_the_kalima()
                return True
            if self.playing:
                if ev.isAutoRepeat() and (key in NEXT_KEYS or key in BACK_KEYS):
                    return True
                if key in NEXT_KEYS:
                    self.move(NEXT)
                    return True
                if key in BACK_KEYS:
                    self.move(BACK)
                    return True
                if key == Qt.Key.Key_Escape:
                    self.stop()
                    return True
            elif key == Qt.Key.Key_Escape and self.stack.currentWidget() is not self.home:
                self.go_home()
                return True
        return super().eventFilter(obj, ev)

    def ring_on_the_kalima(self) -> bool:
        """One ring press on a kalima page: play, pause, or carry on. True if it was one."""
        if not self.in_front_of_the_kalima():
            return False
        if self.debouncer.accept(time.monotonic()):
            (self.kalima_story().press if self.kalima_story() is not None
             else self.section_readers["kalima"].toggle_saying)()
        return True

    def in_front_of_the_kalima(self) -> bool:
        reader = getattr(self, "section_readers", {}).get("kalima")
        return (reader is not None and self.stack.currentWidget() is self.corner_page
                and self.corner_screen.currentWidget() is reader)

    # Settings

    def open_place(self) -> None:
        """Go to the postcode screen. Not while praying."""
        if self.playing or self.asleep:
            return
        if self.ask_a_grown_up(self.open_place):
            return
        self.stir()
        if getattr(self, "place_screen", None) is None:
            from .placescreen import PlaceScreen
            screen = PlaceScreen(self)
            screen.leave.clicked.connect(self.open_settings)
            screen.saved.connect(self.moved_to)
            self.place_screen = screen
            page = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.make_banner(gear=False, home=True))
            lay.addWidget(screen, 1)
            self.place_page = page
            self.stack.addWidget(page)
        self.place_screen.redraw()
        self.stack.setCurrentWidget(self.place_page)
        # BOTH FEET ARE UPDATE'S RECTANGLE since 2.74 -- the width off the real button, as
        # for Wi-Fi and Bluetooth, and the same two for each other: whichever word is longer
        # sets the width of both, so the pair stays a pair in every language.
        screen = self.place_screen
        for button in (screen.save, screen.leave):
            self.match_the_update_button(button)
        wide = max(screen.save.sizeHint().width(), screen.leave.sizeHint().width(),
                   screen.save.minimumWidth(), screen.leave.minimumWidth())
        tall = max(screen.save.sizeHint().height(), screen.leave.sizeHint().height())
        for button in (screen.save, screen.leave):
            button.setFixedSize(wide, tall)

    def moved_to(self, outward: str, latitude: float, longitude: float) -> None:
        """A postcode was kept. Everything that knows where the mat is has to be told: the
        times are worked out fresh, the strip is redrawn, and it is written down so the mat
        still knows where it is after a restart."""
        self.settings.place = outward
        self.settings.latitude = latitude
        self.settings.longitude = longitude
        self.settings.save()
        # The times cache keys on latitude and longitude, so moving invalidates it by itself.
        # Cleared anyway rather than relied on: a cache that decides for itself when it is stale
        # is exactly the thing that would show the old town's times for the rest of the day.
        self._times_key = None
        if getattr(self, "place_label", None) is not None:
            self.place_label.setText(outward)
        self.tick()
        self.open_settings()

    def match_the_update_button(self, button) -> None:
        """Make a Back button the same RECTANGLE as the Update button, not merely the same size.

        Harry, 3 December 2026: "make the back button the same rectangle when you flip
        screens." 2.68 matched the metrics -- type size, padding, corner, floor -- in the
        stylesheet, and the two still came out 214 and 196 wide, because one says UPDATE and
        the other says Back and a button is as wide as its word.

        MEASURED OFF THE REAL BUTTON, NOT PINNED TO A NUMBER, for the same reason the height
        was: 214 is the width of "UPDATE" in English at this scale and nothing else. In
        Russian it is OBNOVIT, in Urdu something else again, and a number written down here
        would be right in one language and wrong in nine. Asking the button it is matched to
        is right in all ten and follows it if it ever changes.

        Done on every opening rather than once at build time, so a language changed in
        Settings is picked up the next time the screen is reached. If the Settings page has
        not been built yet there is nothing to measure, and the button keeps its own width --
        the old behaviour, which is a button that is the right size and slightly narrow,
        rather than a crash.
        """
        other = getattr(self, "update_button", None)
        if other is None or sip_deleted(other):
            return
        # ITS OWN WIDTH ONLY WHILE IT IS ON SCREEN. A button that has never been shown is
        # 640 wide -- Qt's size for a widget nobody has laid out -- and max() took that. Every
        # caller until 2.74 reached here through Settings, so Update had always been laid out
        # first; the Location screen's feet and the call's Stop can be asked before it has,
        # and came out 640 across. Found by a screenshot, 9 December 2026.
        want = other.sizeHint().width()
        if other.isVisible():
            want = max(want, other.width())
        if want > 0:
            button.setMinimumWidth(want)

    def open_about(self) -> None:
        """The About page: what the mat is for, how it teaches, and what it does.

        2.74 left a holding page here. Harry, 9 December 2026: "put some basic information of
        the device's purpose, to help children & adults learn how to pray as well as the
        different features we have." Built once and kept, like Wi-Fi's.

        THE WORDS ARE MINE AND HIS TO CHANGE. Two short paragraphs and a list, written from
        what the app actually does -- every line of the list is a thing a person can do on the
        mat today, and none of them is a promise. They are pack strings (about.*) so that the
        nine languages that have a pack read it in their own; the nine translations are
        unreviewed, like every other string added in these releases.

        IT SCROLLS, because in a language with longer words the list does not fit under the
        heading at 1080p, and a page whose last feature is cut off by the Back button is worse
        than a bar. The bar is the same one every other list has -- same name, so same width,
        same round handle, flush with the edge.
        """
        if self.playing or self.asleep:
            return
        self.stir()
        if getattr(self, "about_page", None) is None:
            page = QtWidgets.QWidget()
            page.setObjectName("settingsRoot")
            lay = QtWidgets.QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.make_banner(gear=False, home=True))

            scroll = QtWidgets.QScrollArea()
            scroll.setObjectName("sourcesScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            inside = QtWidgets.QWidget()
            body = QtWidgets.QVBoxLayout(inside)
            body.setContentsMargins(self.px(48), self.px(24), self.px(48), self.px(24))
            body.setSpacing(self.px(14))
            self.about_title = QtWidgets.QLabel(self.t("about.title"))
            self.about_title.setObjectName("h1")
            body.addWidget(self.about_title)
            for key in ("about.purpose", "about.how"):
                para = QtWidgets.QLabel(self.t(key))
                para.setObjectName("sourceWho")
                para.setWordWrap(True)
                body.addWidget(para)
            body.addSpacing(self.px(6))
            head = QtWidgets.QLabel(self.t("about.features"))
            head.setObjectName("settingHead")
            body.addWidget(head)
            self.about_features = []
            for n in range(1, 9):
                line = QtWidgets.QLabel(f"\u2022  {self.t(f'about.f{n}')}")
                line.setObjectName("sourceWho")
                line.setWordWrap(True)
                body.addWidget(line)
                self.about_features.append(line)
            body.addStretch(1)
            scroll.setWidget(inside)
            self.about_scroll = scroll
            lay.addWidget(scroll, 1)

            # BACK WHERE UPDATE IS, since 2.77. Harry, 10 December 2026: "in the about MySalaah
            # page move BACK button to the bottom right, same place as update button in settings."
            # After the stretch, hard against the edge and the bottom: the corner, in either
            # direction of reading, which is where Update is since 3.48.
            feet = QtWidgets.QHBoxLayout()
            feet.setContentsMargins(0, self.px(14), 0, 0)
            self.about_leave = no_focus(QtWidgets.QPushButton(self.t("corner.back").upper()))
            self.about_leave.setObjectName("wayOut")
            self.about_leave.clicked.connect(self.open_settings)
            feet.addStretch(1)
            feet.addWidget(self.about_leave)
            lay.addLayout(feet)
            self.about_page = page
            self.stack.addWidget(page)
        self.about_scroll.verticalScrollBar().setValue(0)
        self.stack.setCurrentWidget(self.about_page)
        self.match_the_update_button(self.about_leave)

    def open_wifi(self) -> None:
        """Go to the Wi-Fi screen. Not while praying: the big screen is busy and the touch is
        almost certainly a stray knee."""
        if self.playing or self.asleep:
            return
        if self.ask_a_grown_up(self.open_wifi):
            return
        self.stir()
        if getattr(self, "wifi_screen", None) is None:
            from .wifiscreen import WifiScreen
            screen = WifiScreen(self)
            screen.leave.clicked.connect(self.leave_the_radio_page)
            self.wifi_screen = screen
            # The same strip as every other screen. Where you are, what is next, how loud it is
            # and the way home belong in the same place wherever you have got to -- a screen
            # without it reads as having left the app, which is the one thing this must not do.
            page = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.make_banner(gear=False, home=True))
            lay.addWidget(screen, 1)
            self.wifi_page = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(self.wifi_page)
        # AFTER the page is shown, not before. Qt applies the application stylesheet when a
        # widget is first polished, and that pass recomputes the button's minimum from the
        # sheet's own min-width -- throwing away a setMinimumWidth made a moment earlier.
        # Measured: called before this line the first opening came out 196 and every opening
        # after it 214, which is the sort of fault that looks like a race and is not.
        self.match_the_update_button(self.wifi_screen.leave)
        self.wifi_screen.match_feet()           # after Back has its width; see match_size

    def open_bluetooth(self) -> None:
        """Go to the Bluetooth screen. Not while praying: the big screen is busy and the touch
        is almost certainly a stray knee."""
        if self.playing or self.asleep:
            return
        self.stir()
        if getattr(self, "bt_screen", None) is None:
            from .btscreen import BluetoothScreen
            screen = BluetoothScreen(self)
            screen.leave.clicked.connect(self.leave_the_radio_page)
            # Connecting a speaker on that screen is the one thing that changes the circle on
            # this one, so it says so rather than leaving Settings to find out next time it
            # happens to be opened.
            screen.changed.connect(self.ask_the_speaker)
            self.bt_screen = screen
            page = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            lay.addWidget(self.make_banner(gear=False, home=True))
            lay.addWidget(screen, 1)
            self.bt_page = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(self.bt_page)
        self.match_the_update_button(self.bt_screen.leave)   # after the polish; see open_wifi
        self.bt_screen.match_feet()

    def redraw_the_battery_page(self) -> None:
        page = getattr(self, "battery_page", None)
        if page is not None and not sip_deleted(page) and self.stack.currentWidget() is page:
            page.drawn.see_which_is_on()
            page.drawn.update()

    def telling_a_story(self) -> bool:
        if self.kalima_story() is not None:
            return True
        screen = getattr(self, "topic_screen", None)
        return screen is not None and not sip_deleted(screen) and screen.story.telling

    def open_battery(self) -> None:
        """What the battery is doing, in full. See battery_page.py."""
        if self.playing or self.asleep or (self.battery.now is None and not self.battery.lost):
            return
        self.stir()
        old = getattr(self, "battery_page", None)
        page = QtWidgets.QWidget()
        page.setObjectName("settingsRoot")
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.make_banner(gear=False, home=True))
        page.drawn = battery_page.Page(self.battery)
        lay.addWidget(page.drawn, 1)
        page.leave = no_focus(QtWidgets.QPushButton(self.t("corner.back").upper()))
        page.leave.setObjectName("wayOut")
        page.leave.clicked.connect(self.go_home)
        feet = QtWidgets.QHBoxLayout()
        feet.addStretch(1)
        feet.addWidget(page.leave)
        lay.addLayout(feet)
        self.battery_page = page
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        self.match_the_update_button(page.leave)
        if old is not None and not sip_deleted(old):
            self.stack.removeWidget(old)
            old.deleteLater()

    def open_sources(self) -> None:
        """Who the words on this mat belong to, in full.

        Built fresh each time it is opened rather than once and kept. It is read off the files
        that are installed, and a mat can gain or lose a translation between one opening and
        the next -- a family putting their own Qur'an translation on it is exactly the case
        this page exists to be honest about.

        Its own row in Settings, not tucked inside an "about" box. A publisher asked how their
        work would be credited, and "two taps down a submenu" is a poor answer to give them.
        """
        if self.playing or self.asleep:
            return
        self.stir()
        from . import sources
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.make_banner(gear=False, home=True))

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("sourcesScroll")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = QtWidgets.QWidget()
        rows = QtWidgets.QVBoxLayout(inside)
        rows.setContentsMargins(self.px(40), self.px(24), self.px(40), self.px(32))
        rows.setSpacing(self.px(6))

        head = QtWidgets.QLabel(self.t("sources.title"))
        head.setObjectName("settingHead")
        head.setWordWrap(True)
        rows.addWidget(head)
        said = QtWidgets.QLabel(self.t("sources.said"))
        said.setObjectName("settingHint")
        said.setWordWrap(True)
        rows.addWidget(said)
        rows.addSpacing(self.px(16))

        for credit in sources.everything(self.assets, self.quran):
            what = QtWidgets.QLabel(credit.what + (f"  —  {self.t('sources.this_mat')}"
                                                   if credit.private else ""))
            what.setObjectName("sourceWhat")
            what.setWordWrap(True)
            rows.addWidget(what)
            who = QtWidgets.QLabel(credit.line())
            who.setObjectName("sourceWho")
            who.setWordWrap(True)
            rows.addWidget(who)
            # THE NOTE IS NOT DRAWN HERE ANY MORE, and taking it out is the point of the
            # change. `note` in a SOURCE.json is a record for whoever next imports that text
            # -- why it came through the API rather than an export, what was tried, what an
            # earlier note got wrong. On the mat it came out as paragraphs of my own
            # reasoning in the middle of a credits page: the French entry ran to nine lines
            # quoting an email and correcting itself in capitals. Harry, reading it on the
            # glass: "a lot of information that is not relevant for user to see especially
            # reasoning and internal thoughts."
            #
            # Nothing is lost. The notes stay in the files, which is where tools/check_quran
            # .py and the next importer read them; they are simply not shown to the person
            # using the mat, who is owed the attribution and not the working out.
            rows.addSpacing(self.px(12))

        rows.addSpacing(self.px(8))
        for key in ("sources.unaltered", "sources.not_endorsed"):
            small = QtWidgets.QLabel(self.t(key))
            small.setObjectName("sourceNote")
            small.setWordWrap(True)
            rows.addWidget(small)
            rows.addSpacing(self.px(6))
        rows.addStretch(1)
        scroll.setWidget(inside)
        lay.addWidget(scroll, 1)

        # AND IT TAKES ITSELF TO THE BOTTOM. Harry, 27 November 2026: "In 'where the words
        # come from' page can it auto scroll to the bottom slowly and stop."
        #
        # This page is longer than it looks -- every translation installed, each with its
        # publisher and licence -- and on a mat with no mouse the only way to reach the foot
        # of it is to keep dragging. The crawl is for the person standing in front of it
        # rather than for anybody in a hurry, and it gets out of the way the instant they take
        # hold; see TakesItselfToTheBottom.
        #
        # Kept on the page, so it dies with the page. This screen is rebuilt every time it is
        # opened and the old one deleted, so a crawl parented anywhere else would outlive the
        # thing it was scrolling.
        page.crawl = TakesItselfToTheBottom(scroll)

        if getattr(self, "sources_page", None) is not None:
            self.stack.removeWidget(self.sources_page)
            self.sources_page.deleteLater()
        self.sources_page = page
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)

    def open_settings(self) -> None:
        self.radio_came_from = None          # the Wi-Fi and Bluetooth rows come back here
        self.rooms.stop_moving()
        self.refresh_attached()
        self.ask_the_radio()
        self.ask_the_speaker()
        # EVERY TIME THE PAGE OPENS, not once when it was built. Harry, 2 December 2026: "i
        # pressed & held reset high scores button and it did reset. but now its no longer
        # there? i have scores but the button has disappeared to reset them again."
        #
        # My bug, shipped at 2.60. The button hides itself when there is nothing to reset,
        # and refresh_reset was called in exactly two places: once as the page was built, and
        # again straight after a wipe. So a wipe hid it correctly and then NOTHING told it
        # that scores had come back -- not a new record, not an initials entry, not the
        # per-row delete 2.64 added. It stayed hidden until the mat was restarted.
        #
        # Asking here rather than from each of those places is the fix that cannot rot: the
        # page cannot be looked at without the question being asked, so a future way of
        # gaining or losing a record needs no new call.
        self.refresh_reset()
        self.stack.setCurrentWidget(self.settings_screen)

    # -- the Wi-Fi circle in Settings ------------------------------------------------------

    def ask_the_radio(self) -> None:
        """Find out where the wifi stands, for the circle beside the row.

        The circle was drawn and then never told anything, so it sat red on a mat that was
        online -- which is worse than no circle, because it is a confident wrong answer.

        nmcli can take a second or two, and a Settings screen that freezes while it opens would
        be its own bug, so the asking happens on a worker thread and the circle is painted when
        the answer arrives. Only one errand is out at a time: opening Settings twice quickly
        should not start two.
        """
        if getattr(self, "wifi_errand", None):
            return
        from .network import Wifi
        from .wifiscreen import Errand
        if getattr(self, "wifi", None) is None:
            self.wifi = Wifi()
        wifi = self.wifi

        def look():
            # In this order, and no further than it needs to go: a mat with no wifi card is not
            # asked what it is joined to, and one joined to nothing is not sent looking up names.
            if not wifi.there():
                return None, False
            name = wifi.active()
            return name, bool(name) and wifi.online()

        errand = Errand(look)
        errand.done.connect(self.radio_answered)
        errand.finished.connect(self.radio_errand_finished)
        self.wifi_errand = errand
        errand.start()

    def radio_answered(self, answer) -> None:
        if isinstance(answer, Exception) or answer is None:
            answer = (None, False)
        self.show_wifi_state(*answer)

    def radio_errand_finished(self) -> None:
        # The reference goes before the thread does. Letting deleteLater run while this still
        # pointed at it is how the wifi screen used to die on its second scan.
        errand, self.wifi_errand = getattr(self, "wifi_errand", None), None
        if errand is not None:
            errand.deleteLater()

    def show_wifi_state(self, name: str | None, online: bool) -> None:
        """Green joined and reaching the world, amber joined and reaching nothing, red neither.

        Amber rather than green for the middle one because that is the state the wifi screen was
        built around: the mat sat associated to the router all evening and could not fetch a
        thing, and a green circle would have said everything was fine.
        """
        self.wifi_is = (banner_icons.OFF if not name else banner_icons.ON if online else banner_icons.HALF)
        self.light_the_signs()
        if getattr(self, "wifi_dot", None) is None:
            return
        if name is None:
            colour, said = BRICK, self.t("wifi.no_card")
            value = self.t("wifi.no_card")
        elif not name:
            colour, said = BRICK, self.t("wifi.offline")
            value = self.t("wifi.offline")
        elif not online:
            colour, said = AMBER, self.t("why.no_internet")
            # The network's name, because that is the "designated value" of this row, with the
            # amber circle beside it carrying the part the name cannot say. Writing the whole
            # sentence here instead would make this the only row whose value is a complaint.
            value = name
        else:
            colour, said = MINT, self.t("wifi.joined", name=name)
            value = name
        self.wifi_dot.set_color(colour)
        self.wifi_dot.setToolTip(said)
        if getattr(self, "wifi_value", None) is not None:
            self.wifi_value.setText(value)

    # -- the Bluetooth circle in Settings ---------------------------------------------------

    def ask_the_speaker(self) -> None:
        """Find out whether a speaker is connected, for the circle beside the row.

        The same shape as ask_the_radio and for the same reason: bluetoothctl takes a moment,
        and a Settings screen that froze while it opened would be its own bug. One errand at a
        time -- opening Settings twice quickly should not start two.
        """
        if getattr(self, "bt_errand", None):
            return
        from .bluetooth import Sound
        from .wifiscreen import Errand
        if getattr(self, "sound", None) is None:
            self.sound = Sound()
        sound = self.sound

        def look():
            # No further than it needs to go: a mat with no controller is not asked what it has
            # connected. False means "no Bluetooth on this mat", which is a different answer
            # from None, "nothing connected", and gets different words for the same red circle.
            if not sound.there():
                return False
            # AND WHERE THE SOUND IS ACTUALLY GOING, which is not the same question. `speaking`
            # returns the first CONNECTED device that looks like audio, and the D01 Pro ring
            # advertises Handsfree, so on Harry's mat it answered "D01 Pro" while the sound was
            # coming out of his XinYi -- the Bluetooth screen said so on the same morning the
            # Settings line said otherwise. The default sink is the one that can be checked
            # against what you can hear.
            return sound.speaking(), sound.sound_goes_to()

        errand = Errand(look)
        errand.done.connect(self.speaker_answered)
        errand.finished.connect(self.speaker_errand_finished)
        self.bt_errand = errand
        errand.start()

    def speaker_answered(self, answer) -> None:
        self.show_bt_state(False if isinstance(answer, Exception) else answer)

    def speaker_errand_finished(self) -> None:
        errand, self.bt_errand = getattr(self, "bt_errand", None), None
        if errand is not None:
            errand.deleteLater()

    def show_bt_state(self, speaker) -> None:
        """Green when a speaker is connected, red when not, and NAMED BY WHERE THE SOUND GOES.

        It asks what the connected thing IS, not how many there are. The ring is Bluetooth too
        and is nearly always connected; a circle that counted links would sit green on a mat
        with no speaker within a mile of it, which is a confident wrong answer.

        THE NAME COMES FROM THE DEFAULT SINK SINCE 2.67. `speaking` returns the first connected
        device that looks like audio, and the D01 Pro ring advertises Handsfree -- so Settings
        read "Audio / Headphones: D01 Pro" while the Bluetooth screen, which had always used
        the sink, read "sound is going to XinYi". Both were drawn from the mat at the same
        moment and only one of them could be checked by listening. Harry: "the audio will show
        what ever the user connects to."

        A pair or a bare answer, because the tests and the errand do not have to change
        together: (speaker, sink) is what the errand sends now, and a Speaker or None on its
        own still means what it always did.
        """
        # A Bluetooth speaker is connected: a pair or a bare answer, and neither "none" nor "no adapter".
        found = speaker[0] if isinstance(speaker, tuple) else speaker
        self.speaker_is_on = found is not None and found is not False
        self.light_the_signs()
        if getattr(self, "bt_dot", None) is None:
            return
        sink = ""
        if isinstance(speaker, tuple):
            speaker, sink = speaker
        sink = (sink or "").strip()
        if speaker is not False and sink.startswith(BUILT_IN_SINK):
            # THE MAT'S OWN SPEAKER (3.48), which the desktop calls "Built-in Audio Digital Stereo
            # (HDMI)". Green with or without the ring, which offers itself as a headset: either
            # way this is where the sound comes out, and it is working.
            colour, value = MINT, self.sink_name(sink)
            said, named = value, (speaker.name or "") if speaker is not None else ""
        elif speaker is False:
            colour, said = BRICK, self.t("bt.no_adapter")
            value, named = self.t("bt.no_adapter"), ""
        elif speaker is None:
            colour, said = BRICK, self.t("bt.off")
            value, named = self.t("bt.off"), ""
        else:
            # The sink wins when there is one: it is the thing making the noise. The connected
            # device's name is the fallback for a mat whose wpctl said nothing.
            shown = self.sink_name(sink) or speaker.shown
            colour, said = MINT, self.t("bt.connected", name=shown)
            value, named = shown, speaker.name or ""
        self.bt_dot.set_color(colour)
        self.bt_dot.setToolTip(said)
        if getattr(self, "bt_value", None) is not None:
            self.bt_value.setText(value)
        # Which speaker is connected is also what decides whether the line above this one is
        # naming a ring or naming the speaker twice, so the ring's line is rewritten from the
        # same answer rather than waiting for the next time Settings happens to be opened.
        if named != getattr(self, "speaker_name", ""):
            self.speaker_name = named
            self.refresh_attached()

    def sink_name(self, sink: str) -> str:
        """An output's name as it is said on the screen."""
        return self.t("settings.internal_speaker") if sink.startswith(BUILT_IN_SINK) else sink

    def wrappable(self, label: "QtWidgets.QLabel") -> None:
        """Let a value in the two-column block wrap, and let it give way.

        Without this the block's label column gets squeezed to nothing by a long value. A plain
        QLabel asks for its whole text on one line as a MINIMUM, so "На этом коврике нет
        Bluetooth" demanded 420 points and left the four boxes 253 to share -- which is how
        "MySalaah Ring" came out as "ySalaah Rir" in Russian, and, it turns out, had been losing
        its first and last letters in French and Portuguese since 1.83 without anybody looking.
        A wrapping label asks for one word, so the boxes get what they need and a long value
        takes a second line instead.

        One line, not two. This also set the horizontal policy to Ignored, and the four pill
        buttons had their widths pinned to their own sizeHint besides -- three fixes for one
        fault, each of which cured it on its own. Measured at 1920x1200, 1920x1080, 1280x800
        and 1024x600: with only the wrapping, nothing is clipped at any of them; with the
        wrapping taken away, Russian loses 43 points and Spanish 13. So the wrapping is the fix
        and the other two were decoration -- and worse than decoration, because while any one
        of them stood, breaking the others changed nothing and no test could tell which was
        doing the work.
        """
        label.setWordWrap(True)

    def devices_text(self) -> str:
        """The value beside the ring: whether one is there, not what it is called.

        NAMES WENT AT 2.67, AND HARRY ASKED FOR IT. The line had been printing every input
        device the mat held, which on his mat read "D01 Pro Consumer Control, D01 Pro Stylus,
        XinYi (AVRCP), XinYi Consumer Control" -- four interface names for two objects, half
        of them belonging to his speaker. "instead of showing D01, it should either say
        connected or disconnected, where as the audio will show what ever the user connects
        to", which is exactly right: the ring is the mat's own fitting and there is nothing to
        choose, while the speaker is whatever the owner picked and its name is the whole
        point.

        The names were never useful anyway. A kernel interface name is not what is written on
        the thing in a child's hand, and the two were drifting apart -- the same ring reported
        itself as one interface one evening and two the next.
        """
        # "Connected" and "Not connected" since 2.68, at Harry's asking, and both are strings
        # the mat already has in all ten languages -- the Bluetooth list uses the first and
        # the Wi-Fi screen the second, so nothing new has been invented here.
        #
        # NOT "Disconnected", which was the other candidate and is quietly wrong: it means a
        # thing that WAS connected and dropped, and a mat that has never met a ring has not
        # lost one. "Not connected" covers both.
        #
        # Worth knowing if this ever reads oddly: in French, Spanish and Urdu these words can
        # change their ending to agree with what they describe, and these two were translated
        # for a Bluetooth device and a network. They have not been looked at by anyone who
        # speaks those languages.
        return self.t("bt.this_one" if self.ring_names() else "wifi.offline")

    def refresh_attached(self) -> None:
        """Rewrite the values in the two-column block from what the mat currently has.

        One place, so the four lines cannot disagree about what is connected: whichever of them
        has just been answered, all four are written from the same reading.
        """
        if getattr(self, "devices_label", None) is not None:
            self.devices_label.setText(self.devices_text())
        if getattr(self, "place_label", None) is not None:
            self.place_label.setText(self.settings.place or "")
        self.show_whether_the_place_is_known()
        self.update_status()

    def pills(self, options: list[tuple[str, str]], current: str, on_pick) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(self.px(12))
        group = QtWidgets.QButtonGroup(row)
        for value, label in options:
            b = no_focus(QtWidgets.QPushButton(label))
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setChecked(value == current)
            group.addButton(b)
            b.clicked.connect(lambda _=False, v=value: on_pick(v))
            row.addWidget(b)
        row.addStretch(1)
        return row

    def build_settings(self) -> QtWidgets.QWidget:
        """The same black strip as the Knowledge Corner, over white, two columns.

        The strip is built here for the same reason it is built there: where you are, what is
        next, how loud it is and the way home should be in the same place on every screen. No
        cog on it -- it would be a button back to the screen you are already on.
        """
        page = QtWidgets.QWidget()
        page_lay = QtWidgets.QVBoxLayout(page)
        page_lay.setContentsMargins(0, 0, 0, 0)
        page_lay.setSpacing(0)
        page_lay.addWidget(self.make_banner(gear=False, home=True))

        w = QtWidgets.QWidget()
        w.setObjectName("settingsRoot")
        page_lay.addWidget(w, 1)
        outer = QtWidgets.QVBoxLayout(w)
        # Tighter at the top than it was: the banner above now carries the height the old head
        # row had, and on a 1920x1080 monitor the last section was six pixels below the fold.
        # The bottom margin is thin because the update button in the foot is now a block
        # rather than a strip, and a block brings its own breathing room. The 46 pixels it grew
        # by had to come from somewhere: a 1920x1080 monitor had 28 to spare and started
        # scrolling by 18, which the scroll test caught.
        # Nothing on the right and nothing at the bottom, so the Update button can sit hard
        # in the corner of the glass -- Harry: "to the bottom right completely". Everything
        # above it puts its own 48 back, which is why the margin moved rather than went.
        # THE OTHER CORNER WHERE THE PAGE READS RIGHT TO LEFT (3.48). Qt mirrors what is in a layout
        # but not its margins, so in Urdu and Arabic the button stood 48 in from the left edge.
        near, far = (0, self.px(48)) if self.pack.rtl else (self.px(48), 0)
        outer.setContentsMargins(near, self.px(12), far, 0)
        outer.setSpacing(self.px(6))

        # No cog at the top any more. It went in 1.83 -- Harry: "remove settings icon ...
        # completely. this should free up space". It was a picture of the button you had just
        # pressed to get here, so it told you where you were and did nothing, and at the size
        # it had grown to it was spending 88 points of a page that was three pixels off
        # scrolling on a 1920x1080 monitor. The cog on the main screen's banner is the one that
        # matters and is untouched; this page's banner never had one, because it would be a
        # button back to the screen you are already on.

        # The two columns go in a scroller. On a 1920x1200 screen everything fits and no
        # scrollbar appears; on a shorter screen it scrolls rather than squeezing the rows of
        # choices until their lettering loses its bottom edge.
        self.settings_scroll = QtWidgets.QScrollArea()
        self.settings_scroll.setObjectName("settingsScroll")
        self.settings_scroll.setWidgetResizable(True)
        self.settings_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.settings_scroll.viewport().setAutoFillBackground(False)
        body = QtWidgets.QWidget()
        body.setObjectName("settingsRoot")           # so it takes the same background
        columns = QtWidgets.QHBoxLayout(body)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(self.px(64))
        left = QtWidgets.QVBoxLayout()
        right = QtWidgets.QVBoxLayout()
        left.setSpacing(self.px(4))
        right.setSpacing(self.px(4))
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        self.settings_scroll.setWidget(body)
        scrolled = QtWidgets.QHBoxLayout()
        if self.pack.rtl:
            scrolled.setContentsMargins(self.px(48), 0, 0, 0)
        else:
            scrolled.setContentsMargins(0, 0, self.px(48), 0)
        scrolled.addWidget(self.settings_scroll, 1)
        outer.addLayout(scrolled, 1)

        def section(column: QtWidgets.QVBoxLayout, key: str, hint: str = "") -> None:
            # The air above a heading, 14 points until 1.78 and 6 since. The cog at the top of
            # this page doubled in size at Harry's asking and took 44 points of screen with
            # it, which on a 1920x1080 monitor is the difference between this page fitting and
            # this page scrolling -- and it was already within 28 points of scrolling before.
            # Six gaps give the 48 back. Nothing is squeezed by it: the headings, the hints and
            # the rows of choices are all the size they were, standing a little closer.
            column.addSpacing(self.px(6))
            # A HEADING MAY CARRY A QUIETER SECOND HALF, after an em dash. Only one does: the
            # community-map switch, which has to say what it shares before anybody taps it.
            # 2.22 put that in the heading itself, at Harry's choosing, because the rule on
            # this page since 2.19 is that nothing but the Arabic lettering gets a paragraph
            # of its own -- and then the whole sentence shouted at heading size.
            #
            # So the clause is dropped to hint size, which is the size of the explanation
            # under the Arabic lettering, and the two sit on one line. Harry, 12 November
            # 2026: "reduce '- approximate area only' in font size to the same as description
            # text on same page."
            #
            # RICH TEXT RATHER THAN A SECOND LABEL, so it stays one line in the layout and
            # cannot wrap away from the words it belongs to. Every pack's string is built the
            # same way, around " — ", so this finds the clause in all nine without
            # knowing a word of any of them.
            said, _, clause = self.t(key).partition(" — ")
            heading = QtWidgets.QLabel(said if not clause else
                                       f'{said}<span style="font-size:{self.px(24)}px; '
                                       f'font-weight:normal;"> — {clause}</span>')
            if clause:
                heading.setTextFormat(Qt.TextFormat.RichText)
            heading.setObjectName("settingHead")
            column.addWidget(heading)
            if hint:
                note = QtWidgets.QLabel(hint)
                note.setObjectName("settingHint")
                note.setWordWrap(True)
                column.addWidget(note)

        # Left column. No prayer times and no place here: the main screen carries both across
        # its banner, so this was saying it twice and spending the top third of the column on
        # it. Where to set the location is in the README instead.
        #
        # The school picker was the first thing in this column until 1.83. Harry: "remove ...
        # school and hanifi text option completely". There is one school on the mat --
        # assets/content/schools/hanafi.json and nothing else -- so it was a heading reading
        # "School" over a single filled circle reading "Hanafi", which asks a question with one
        # answer. The setting itself is untouched and still decides the prayer times (see the
        # `school` property); only the row that could not change it has gone. If a second school
        # is ever added, this is where its picker goes back, and school.<id> is the wording.

        # One language picker, and no second one under it. "Translation beside Arabic" used to
        # live here and it has gone: it asked the same question as this row, so the mat could
        # sit there with Urdu menus and an English meaning under the Arabic and both settings
        # would have been obeyed. This row now decides every word on the mat.
        section(left, "settings.language")
        self.language_picker = self.dropdown(self.language_choices(),
                                             self.settings.lang, self.set_lang)
        left.addWidget(self.language_picker)

        # SCREEN BRIGHTNESS, SECOND SINCE 2.74 -- under Language, above the Arabic lettering.
        # Harry, 9 December 2026: "in settings menu, move screen brightness option below
        # language and above Arabic lettering." It had been under Screen mode since 2.57, at
        # his asking then; the long note on that move is kept further down where it stood, and
        # this is the second time it has moved, both times because he asked.
        section(left, "settings.brightness")
        left.addLayout(self.brightness_slider())

        section(left, "settings.font", self.t("settings.font_hint"))
        self.font_picker = self.dropdown(
            [(key, self.t(f"font.{key}")) for key in FONTS if key in Fonts.families],
            self.settings.arabic_font, self.set_font)
        left.addWidget(self.font_picker)

        # A dropdown, like the two above it: the three choices are wordy enough that as a row of
        # circles they took a quarter of the column, and the wording made it hard to see at a
        # glance that light and dark were choices at all rather than a note about the automatic one.
        section(left, "settings.theme")
        self.theme_picker = self.dropdown(
            [(mode, self.t(f"settings.theme_{mode}")) for mode in theme.MODES],
            self.settings.theme if self.settings.theme in theme.MODES else "auto", self.set_theme)
        left.addWidget(self.theme_picker)

        # THE MOUSE POINTER ROW WAS HERE and Harry asked for it to go: "In settings page,
        # remove mouse pointer text & option." The pointer itself is unchanged -- settings.py
        # still carries `cursor` and apply_cursor still honours it on every start -- so his
        # mat looks exactly as it does today. What has gone is the way to change it from the
        # page, which means that like sleep_after it is now only reachable by editing
        # ~/.config/salaah/settings.json. Said plainly in the release note rather than left
        # for somebody to discover.

        # Who the words on the mat belong to. Its own row, named plainly, and NOT inside an
        # "about" box: the publishers whose translations these are asked how they would be
        # credited, and a credit that has to be hunted for is a poor answer to give them.
        #
        # In this column rather than in the block of things the mat is attached to, for two
        # reasons. It is not a thing with a state -- no circle, no value, it is a way in. And
        # the block was already the longer of the two columns: adding a fifth row to it put the
        # right 141 points past the left, which is the imbalance that stops the whole page
        # being set larger. Here it pays for itself; measured, the two now end 9 points apart.
        # Whether this mat appears on the community map. OFF unless somebody turns it on.
        #
        # THE HEADING SAYS WHAT THE SWITCH DOES, and that is load-bearing rather than tidy.
        # It first read "MySalaah Community" with a two-line explanation underneath saying
        # what would be shared -- which broke the page twice over. This page has a rule, from
        # Harry in 1.83 when he had the text under "Play the recitation" taken off: only the
        # Arabic lettering keeps an explanation. And measured, those two lines pushed the page
        # into scrolling on a 1080 screen in all nine languages.
        #
        # Shortening the explanation was not the fix; removing it was. A heading is one line
        # whatever it says, so moving the words INTO it costs nothing and loses nothing: a
        # parent reads the heading before deciding either way, and "Show this mat on the map"
        # answers the question that "MySalaah Community" did not.
        #
        # MOVED TO THE RIGHT COLUMN AT 2.56, which reverses where this was put when it was
        # added. The note that stood here said it belonged in the left column because the
        # right already carried the recitation, the azaan, the brightness and the rest, and
        # the left ended at the credits with room under it. That was an argument about where
        # there was SPACE.
        #
        # Harry, 26 November 2026: "move 'show on this mat on the map' option to just under
        # the call to prayer option". Which is an argument about what the thing IS, and it
        # wins: the azaan and the map switch are the two settings that reach outside the
        # house, and a parent deciding about one is deciding about the other.
        #
        # NOTHING IS SENT ANYWHERE BY THIS RELEASE. There is no service yet and no address in
        # the app -- a test greps the shipped code to keep it that way. The switch records the
        # decision and creates or destroys the mat's name on the map (salaah/onthemap.py); the
        # heartbeat that would honour it comes later.
        # BRIGHTNESS LIVES HERE AS OF 2.57, under Screen mode, and the heading is back.
        #
        # Harry, 27 November 2026: "can you move the screen brightness slider to the left of
        # the screen underneath screen mode."
        #
        # It is the right place for it on its own merits -- Screen mode and screen brightness
        # are the two settings about the screen, and they now sit together the way the
        # recitation and the call to prayer do.
        #
        # THE HEADING COMES BACK, BUT NOT FOR THE REASON I FIRST WROTE HERE. What stood here
        # said the box was leaving "the longer column", so the 21px the heading cost at 2.56
        # came back by itself. THAT WAS WRONG, and the full suite said so: at 2.56 the two
        # columns ended 9px apart -- they were as near equal as they have ever been -- so
        # moving a 112px block from one to the other is a 224px swing, and it made the LEFT
        # column the long one. Measured after the move: left 818, right 643, against a limit
        # of 128. Chinese went 7px over an 1080 screen with it.
        #
        # So the heading is affordable because WHO IS SHOWN went the other way (see the right
        # column), not because this box left a long column. Recorded as a correction rather
        # than quietly fixed: the first version of this note was a guess dressed as a
        # measurement, and it is the kind of guess that reads as fact a year later.
        #
        # The heading itself was asked for rather than assumed -- under Screen mode, a box
        # with no heading of its own reads as part of Screen mode.
        #
        # The EXPLANATION does not come back. That went because Harry said so and no amount of
        # room changes it: "no descriptive text required, leave out". What it used to say --
        # that on a monitor which refuses to dim, the picture is veiled rather than the
        # backlight lowered, so it looks dimmer and draws the same power -- is still true and
        # the mat still does not say it. settings.brightness_veil stays in the nine packs,
        # translated and unused.
        #
        # (MOVED AGAIN AT 2.74 -- the section is now built under Language; see there.)

        # NO "SOURCES" HEADING since 2.74, for the reason Reset high scores has none (see
        # below): the button's own words, "Where the words come from", say what it is. Taken
        # out to make room for About, which Harry asked for directly under Reset. Measured on a
        # 1920x1080 screen with the reset showing: Chinese had 3px of room at 2.73, About is
        # 81px in Chinese, and the page must not scroll (ResettingTheHighScoresTest). This
        # heading gave back 64 of them and the pills' padding (SET_PILL_PAD) the rest.
        # RESET HIGH SCORES. Harry, 28 November 2026: "an option in settings should be added
        # to 'reset high scores'."
        #
        # NO HEADING, AND THAT IS THE PAGE'S DOING RATHER THAN A STYLE CHOICE. Measured, the
        # left column ends at 733 against a 852 viewport in Chinese -- 119 pixels of room --
        # and a heading with a button under it is about 130. The button's own words say what
        # it is, which is more than most headings manage, so the heading is what gives way.
        #
        # IT IS HELD RATHER THAN PRESSED, and that is instead of an "are you sure" box. A
        # confirmation needs a question and two buttons: three sentences in ten packs, nine of
        # them translated by nobody qualified, to guard a child's game scores. A two-second
        # hold costs one string, cannot be done by accident, and shows what it is doing while
        # it does it. If Harry would rather it were a plain tap, that is one line.
        #
        # It is not here at all until there is something to reset -- see refresh_reset. A
        # button that does nothing is worse than no button, and on a fresh mat it would be
        # the only thing on this page that could not be used.
        self.reset_scores_button = no_focus(HoldToBeSure(self.t("settings.reset_scores")))
        self.reset_scores_button.setObjectName("pill")
        self.reset_scores_button.held.connect(self.wipe_the_high_scores)
        # BESIDE IT RATHER THAN UNDER IT: the page has no room for another row (3.25).
        self.online_button = no_focus(QtWidgets.QPushButton(self.t("challenge.online")))
        self.online_button.setObjectName("pill")
        self.online_button.clicked.connect(self.open_online_play)
        pair = QtWidgets.QHBoxLayout()
        pair.setSpacing(self.px(12))
        for each in (self.reset_scores_button, self.online_button):
            each.setProperty("paired", True)      # half a row each: less room at the sides
        pair.addWidget(self.reset_scores_button, 1)
        pair.addWidget(self.online_button, 1)
        left.addLayout(pair)
        self.refresh_reset()
        # ABOUT, under those and the same rectangle. Harry, 9 December
        # 2026: "there isn't ... an information page, we should have one, an about page, the
        # link for this could be a rectangle box like reset high scores, place it directly
        # underneath it in the same settings page. this link should point to a new information
        # page - holding page for now." A plain press, not a hold: nothing is lost by it.
        self.about_button = no_focus(QtWidgets.QPushButton(self.t("settings.about")))
        self.about_button.setObjectName("pill")
        self.about_button.clicked.connect(self.open_about)
        # AND THE PIN BESIDE IT since 27 December 2026. Harry: "split about button in half and
        # room for pin button, same button sizes as reset high scores & online play".
        self.pin_button = no_focus(QtWidgets.QPushButton(self.t("settings.pin")))
        self.pin_button.setObjectName("pill")
        self.pin_button.clicked.connect(self.open_the_pin)
        second = QtWidgets.QHBoxLayout()
        second.setSpacing(self.px(12))
        # AND THE FAMILY (2 January 2027): who uses the mat, and the parents' page. Behind the PIN.
        self.family_button = no_focus(QtWidgets.QPushButton(self.t("family.title")))
        self.family_button.setObjectName("pill")
        self.family_button.clicked.connect(self.family.open_board)
        for each in (self.about_button, self.family_button, self.pin_button):
            each.setProperty("paired", True)
            second.addWidget(each, 1)
        left.addLayout(second)
        # SWAPPED WITH RESET AT 3.26, Harry: "swap 'reset high scores' & 'where the words come
        # from' text around". Reset now sits beside Online play, and this has its own row.
        # UNDER ABOUT AND THE PIN SINCE 3.49, which changed places with it at Harry's asking.
        self.sources_button = no_focus(QtWidgets.QPushButton(self.t("sources.title")))
        self.sources_button.setObjectName("pill")
        self.sources_button.clicked.connect(self.open_sources)
        left.addWidget(self.sources_button)
        left.addStretch(1)

        # Right column
        # THE ORDER OF THIS COLUMN, SET AT 2.56. Harry: "move screen brightness option above
        # play the recitation option" and "move 'show on this mat on the map' option to just
        # under the call to prayer option". Which leaves:
        #
        #     brightness        -- the one that is nothing to do with sound
        #     recitation        -- the two that decide whether the mat makes a noise,
        #     call to prayer       together, as they have been since they were put together
        #     on the map        -- the two that reach outside the house, likewise
        #
        # Read down, it is three pairs of like with like instead of four things in the order
        # they happened to be written.
        #
        # WHO IS SHOWN LIVES IN THIS COLUMN AS OF 2.57, and it is here to pay for the
        # brightness box going the other way. Harry asked for brightness under Screen mode;
        # that is 112px off this column and onto the left one, a 224px swing from columns that
        # had ended 9px apart, and the page will not fit an 1080 screen in Chinese like that.
        # Something had to come back. Measured, this is the block that balances it: left 706,
        # right 755 in English, 733 and 824 in Chinese, against a limit of 128.
        #
        # AND IT IS THE RIGHT BLOCK ON ITS OWN MERITS, which is the only reason it is this one
        # and not Sources. Sources was the obvious candidate -- its own note says it sits on
        # the left for space rather than for sense -- but "where the words come from" belongs
        # with Language and Arabic lettering far more than it belongs beside Wi-Fi, so moving
        # it would have been the worse page as well as 10px short of balancing in Chinese.
        # What is left on the left is then one idea: how the mat reads. Language, the Arabic
        # lettering, the screen mode, the screen brightness, and whose words they are.
        #
        # Who is shown is the one setting there that was about neither words nor screen: it
        # chooses the child in the prayer-step pictures.
        if len(self.content.figures) > 1:
            section(right, "settings.figure")
            right.addLayout(self.circles(
                [(name, self.t(f"figure.{name}")) for name in self.content.figures],
                self.settings.figure, self.set_figure, across=True))

        if self.timings:
            # No explanation under it since 1.83. Harry: "remove the text under 'Play the
            # recitation' explaining, not required." It was three wrapped lines describing what
            # a switch called "Play the recitation" does, which is the kind of note that is only
            # read once and is in the way every time after.
            played = self.switch_line(
                right, "settings.recitation", self.settings.recitation,
                lambda yes: self.set_recitation("1" if yes else "0"), "recitationSwitch")
            if not self.recitation.available:
                right.addWidget(self.value_label(self.t("settings.no_player")))
            # No button for tapping the timings in: that is a job for whoever is building the
            # mat, not for whoever is praying on it. Start with --tap-timings to get at it.

        # HOW THE QUR'AN'S THIRTY PARTS ARE DIVIDED is asked in the Qur'an room now, on the 7",
        # beside the juz it is about (see Rooms.build_room). Only a mat with one screen, which
        # has no 7" to ask it on, still has the button here.
        self.juz_button = None
        if self.quran.there and self.side is None:
            self.juz_button = no_focus(QtWidgets.QPushButton(""))
            self.juz_button.setObjectName("pill")
            self.juz_button.setProperty("slim", True)
            self.juz_button.clicked.connect(self.change_the_division)
            self.say_the_division()
            if self.timings:
                played.insertWidget(1, self.juz_button)      # no room for a line of its own
            else:
                right.addWidget(self.juz_button)

        # Directly under the recitation: the two settings that decide whether the mat makes a
        # sound sit together, instead of one in each column with the page between them.
        self.switch_line(right, "settings.azaan", self.settings.azaan,
                         lambda yes: self.set_azaan("1" if yes else "0"), "azaanSwitch")

        # And directly under the call to prayer, as of 2.56. See the note where this used to
        # be, in the left column.
        # A GROWN-UP IS ASKED BEFORE IT GOES ON, never before it goes off: off is private.
        self.switch_line(right, "settings.on_the_map", self.settings.on_the_map,
                         self.set_on_the_map, "onTheMapSwitch", ask=lambda yes: yes)

        # GAME SOUNDS, under the map switch since 3.29, and set out like the three above it.
        self.switch_line(right, "settings.game_sounds", self.settings.game_sounds,
                         self.set_game_sounds, "gameSoundsSwitch")

        # HOW LONG BEFORE THE SCREENS GO OFF. It was only in settings.json until now, because
        # there was no room for it here; the switches on one line made the room.
        rest = QtWidgets.QHBoxLayout()
        rest.setSpacing(self.px(14))
        self.sleep_picker = self.dropdown(
            [(n, self.t("settings.minutes", n=n) if n else self.t("settings.never"))
             for n in sorted({*SLEEP_CHOICES, self.settings.sleep_after}, key=lambda n: n or 1e9)],
            self.settings.sleep_after, self.set_sleep_after)
        self.sleep_picker.setMinimumWidth(self.px(SLEEP_PICKER_WIDTH))
        rest.addWidget(self.line_head("settings.sleep_after"), 1)
        rest.addWidget(self.sleep_picker)
        right.addSpacing(self.px(SWITCH_AIR))
        right.addLayout(rest)

        if QIBLA:
            self.qibla_settings(right, section)

        # What the mat is attached to, in two columns: what it is on the left, what it has got
        # on the right. Harry: "i want 2 columns, on left side we will have MySalaah Ring,
        # Bluetooth, Wi-Fi, Location, on their respective right will their chosen / designated
        # value. keep the same box and text look of W-Fi button. retain the filled circles to
        # the left."
        #
        # A grid rather than four rows of boxes, because the point of the two columns is that
        # the values line up with each other -- in four separate rows each value started
        # wherever the label before it happened to end, which is the mess this replaces. The
        # four labels wear the Wi-Fi button's look because that is what Harry asked for and
        # because all four now do the same thing: they open the screen that sets that setting.
        #
        # THE RING AND BLUETOOTH BOTH OPEN THE BLUETOOTH SCREEN. The ring IS a Bluetooth
        # device, and that screen is where it is listed and where it would be reconnected, so
        # a label that looks pressable and leads nowhere seemed the worse of the two. Say the
        # word and the ring's label becomes an unpressable box in the same style.
        # More air above this than between two ordinary sections. Every other block on the page
        # is a heading with its control under it; this one has no heading, so without a gap of
        # its own the first row reads as though it belonged to the setting above it -- which on
        # the first render was "Mouse pointer", with a green circle apparently answering it.
        one = self.side is None            # its juz button has a line of this column, and Spanish has no room left
        right.addSpacing(0 if one else self.px(6))
        self.attached = QtWidgets.QGridLayout()
        self.attached.setContentsMargins(0, 0, 0, 0)
        self.attached.setHorizontalSpacing(self.px(14))
        self.attached.setVerticalSpacing(0 if one else self.px(3))
        # The value column takes the slack, so the labels stay in a column of their own width
        # instead of being pushed about by however long a network name happens to be.
        self.attached.setColumnStretch(2, 1)

        # The ring. The circle is the same green-or-red one the main screen carries in its bar,
        # so whether it is connected is read at a glance rather than off the words beside it.
        self.ring_dot = Dot(self.px(SET_DOT))
        self.ring_button = no_focus(QtWidgets.QPushButton(self.t("settings.buttons")))
        self.ring_button.setObjectName("pill")
        # IT DOES NOTHING WHEN PRESSED, SINCE 2.68. Harry: "the mysalaah button should not be
        # clickable, as the ring is encoded to bt address, the user should not be able to
        # change anything." There is nothing to choose any more -- the mat is bound to one
        # ring and refuses the rest -- so a button that opened a screen full of choices would
        # be offering a decision it will not honour.
        #
        # Nobody is stranded by this: the Audio / Headphones row below opens the same
        # Bluetooth screen, which is where a speaker would be paired anyway.
        #
        # Left LOOKING like the others on purpose. The four rows are one block and making
        # this one a plain label would break the column the values line up in, which cost
        # three fixes to get right at 1.83. It simply does not answer.
        self.ring_button.setEnabled(False)
        self.ring_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.attached.addWidget(self.ring_dot, 0, 0, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.ring_button, 0, 1, Qt.AlignmentFlag.AlignVCenter)
        self.devices_label = QtWidgets.QLabel(self.devices_text())
        self.devices_label.setObjectName("settingValue")
        self.wrappable(self.devices_label)
        self.attached.addWidget(self.devices_label, 0, 2, Qt.AlignmentFlag.AlignVCenter)
        self.attached.setRowMinimumHeight(0, self.ring_button.sizeHint().height())

        # Bluetooth. The circle answers "is there a speaker", not "is Bluetooth connected to
        # anything" -- the ring is on this adapter too and is nearly always connected.
        self.bt_dot = Dot(self.px(SET_DOT))
        self.bt_button = no_focus(QtWidgets.QPushButton(self.t("bt.row")))
        self.bt_button.setObjectName("pill")
        self.bt_button.clicked.connect(self.open_bluetooth)
        self.attached.addWidget(self.bt_dot, 1, 0, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.bt_button, 1, 1, Qt.AlignmentFlag.AlignVCenter)
        self.bt_value = QtWidgets.QLabel("")
        self.bt_value.setObjectName("settingValue")
        self.wrappable(self.bt_value)
        self.attached.addWidget(self.bt_value, 1, 2, Qt.AlignmentFlag.AlignVCenter)
        self.attached.setRowMinimumHeight(1, self.bt_button.sizeHint().height())

        # Wi-Fi. A row here rather than a box that appears over whatever is on the mat: this
        # screen shows prayer times in a room, and a dialog seizing it mid-prayer would be
        # worse than no wifi. The only thing that offers it unprompted is the line where
        # something actually failed for want of a network.
        self.wifi_dot = Dot(self.px(SET_DOT))
        self.wifi_button = no_focus(QtWidgets.QPushButton(self.t("wifi.row")))
        self.wifi_button.setObjectName("pill")
        self.wifi_button.clicked.connect(self.open_wifi)
        self.attached.addWidget(self.wifi_dot, 2, 0, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.wifi_button, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        self.wifi_value = QtWidgets.QLabel("")
        self.wifi_value.setObjectName("settingValue")
        self.wrappable(self.wifi_value)
        self.attached.addWidget(self.wifi_value, 2, 2, Qt.AlignmentFlag.AlignVCenter)
        self.attached.setRowMinimumHeight(2, self.wifi_button.sizeHint().height())

        # Where the mat is. Until this existed the coordinates were whatever was in the settings
        # file and there was no way to change them -- carry the mat anywhere and it kept showing
        # Bury's times with nothing to say so.
        #
        # THE CIRCLE ANSWERS A DIFFERENT QUESTION FROM THE THREE ABOVE IT, and that is why it
        # is here now when 2.19 said it should not be. The old reasoning was that a location is
        # not a thing that is either connected or not, so the circle would always be green and
        # would be "saying nothing in the shape of an answer". True then. Since 2.21 there IS a
        # yes-or-no fact about this row worth a glance: whether this mat's location is leaving
        # the house. Green means it is being shared with the map; red means it is not.
        #
        # Red is therefore the DEFAULT and the private state, not a fault -- which is the one
        # thing to watch, since red on the three rows above means "not connected yet" and does
        # read as a to-do. Harry asked for it this way on purpose, 12 November 2026.
        self.place_dot = Dot(self.px(SET_DOT))
        self.place_button = no_focus(QtWidgets.QPushButton(self.t("place.row")))
        self.place_button.setObjectName("pill")
        self.place_button.clicked.connect(self.open_place)
        self.attached.addWidget(self.place_dot, 3, 0, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.place_button, 3, 1, Qt.AlignmentFlag.AlignVCenter)
        self.place_label = QtWidgets.QLabel(self.settings.place or "")
        self.place_label.setObjectName("settingValue")
        self.wrappable(self.place_label)
        self.attached.addWidget(self.place_label, 3, 2, Qt.AlignmentFlag.AlignVCenter)
        self.attached.setRowMinimumHeight(3, self.place_button.sizeHint().height())
        self.show_whether_the_place_is_known()

        # PRAYER TIMES, under where the mat is (3.47): between them they say when to pray.
        self.times_dot = Dot(self.px(SET_DOT))
        self.times_dot.set_color(MINT)
        self.times_button = no_focus(QtWidgets.QPushButton(self.day_words["title"]))
        self.times_button.setObjectName("pill")
        self.times_button.clicked.connect(self.open_the_times)
        self.whose_times_label = QtWidgets.QLabel("")
        self.whose_times_label.setObjectName("settingValue")
        self.wrappable(self.whose_times_label)
        self.attached.addWidget(self.times_dot, 4, 0, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.times_button, 4, 1, Qt.AlignmentFlag.AlignVCenter)
        self.attached.addWidget(self.whose_times_label, 4, 2, Qt.AlignmentFlag.AlignVCenter)
        self.attached.setRowMinimumHeight(4, self.times_button.sizeHint().height())
        self.say_whose_times()

        for row, each in enumerate((self.ring_button, self.bt_button, self.wifi_button, self.place_button,
                                    self.times_button)):
            each.setProperty("five", True)
            self.attached.setRowMinimumHeight(row, each.sizeHint().height())
        right.addLayout(self.attached)
        right.addStretch(1)

        # No way out to the desktop: the mat is the product, and there is nothing behind it to
        # go to. Ctrl+Q still quits, for working on it (see eventFilter).
        foot = QtWidgets.QHBoxLayout()
        # The version keeps its breathing room; the button has none on the two sides that
        # face the corner, which is what puts it there. The two pixels above are all the
        # taller button left: a 1920x1080 screen had 28 pixels spare before it scrolls, and
        # a block this size spends most of them.
        foot.setContentsMargins(0, self.px(2), 0, 0)
        version = QtWidgets.QLabel(self.t("settings.version", number=__version__))
        # ITS OWN NAME, not settingValue, so it can be quieter than the values beside the
        # Ring, the audio and the wifi without taking them down with it. Harry, 12 November
        # 2026: the version should read at the size of the explanation text on this page.
        # It is the one thing on the page nobody needs until something has gone wrong.
        version.setObjectName("settingVersion")
        # ON THE BOTTOM EDGE since 2.74, not in the middle of the Update button's height --
        # Harry, 9 December 2026: "move Version text down to the bottom, there is a gap
        # showing." Centred against a 110px button it floated with a band of nothing under it.
        version.setContentsMargins(0, 0, 0, self.px(VERSION_FOOT))
        foot.addWidget(version, 0, Qt.AlignmentFlag.AlignBottom)
        # The version on the left, the button hard against the right-hand edge: the two things
        # in the foot are no longer a pair in the corner with the rest of the row empty.
        foot.addStretch(1)
        self.update_button = no_focus(QtWidgets.QPushButton(self.t("update.check")))
        self.update_button.setObjectName("updateButton")
        self.update_button.clicked.connect(self.check_for_update)
        foot.addWidget(self.update_button)
        outer.addLayout(foot)
        self.update_status()      # so the circle is the right colour the first time it is seen
        return page

    # Updating

    @property
    def root(self) -> Path:
        """The folder holding salaah/ and assets/ -- the one run.sh sits in, and the one an
        update replaces the contents of."""
        return self.assets.resolve().parent

    def update_url(self) -> str:
        from .update import DEFAULT_URL
        return self.settings.update_url or DEFAULT_URL

    def say(self, message: str, title: str = "update.title",
            times: float = SHUTDOWN_TIMES, modal: bool = True) -> None:
        """Put a message in front of the person, in a box they cannot overlook.

        The whole business of updating happens on this thread, so nothing repaints while the
        network is being waited on. Every message therefore has to be painted BEFORE the slow
        thing starts, which is what settle() ends with.

        [title] is a pack key, because this box is no longer only for updates: changing the
        language restarts the app, and announcing that under the heading "Update" would tell
        the person something that is not true.
        """
        self.close_the_explorer()      # a box under the game is a box nobody sees
        if self.notice is None:
            # [times] scales the whole box, because Notice sizes everything it draws -- the
            # border, the margins, the lettering, the buttons -- through the px it is handed.
            # So twice the size is a px that doubles, not thirty numbers to find and edit.
            px = self.px if times == 1.0 else (lambda n: self.px(n * times))
            self.notice = Notice(self, px, self.t(title))
            self.notice.setModal(modal)
            # THE BOX ITSELF IS CARRIED, not left to be worked out when the signal lands.
            # finished() can arrive after this box has already been replaced by the next one,
            # and a handler that just writes None would then forget the box that is actually
            # on screen. That is what made the update path put two notices up at once.
            box = self.notice
            box.finished.connect(lambda *_: self.notice_closed(box))
        self.notice.say(message)

    def notice_closed(self, which=None, *_) -> None:
        """A box has closed. Forget it only if it is still the one being shown."""
        if which is not None and which is not self.notice:
            return
        self.notice = None
        self.update_button.setEnabled(True)

    def done_saying(self, message: str) -> None:
        """The last word on this attempt: a message and a way out."""
        if self.notice is None:
            return self.say(message)
        self.notice.finish(message, self.t("update.close"))

    def check_for_update(self) -> None:
        """Ask what is being offered, and say so. Nothing is installed without being asked."""
        from . import update as updater
        if self.playing:
            return self.done_saying(self.t("update.not_now"))
        if self.battery.too_low_to_update():
            return self.done_saying(self.t("battery.low", percent=self.battery.now.percent))
        if self.ask_a_grown_up(self.check_for_update):
            return
        self.update_button.setEnabled(False)
        self.say(self.t("update.looking"))
        try:
            release = updater.check(self.update_url())
        except updater.Refused as why:
            return self.done_saying(self.t("update.failed", why=str(why)))
        if not updater.newer(release.version, __version__):
            return self.done_saying(self.t("update.current", number=__version__))
        self.offer(release)

    def offer(self, release) -> None:
        """A newer version exists. Say which, and what it changes, and let it be refused."""
        if self.notice is None:
            self.say("")
        self.notice.ask(self.t("update.found", number=release.version),
                        self.t("update.now"), self.t("update.later"), release.notes)
        # Taken off first, or a second press would install twice while the first is still going.
        #
        # AFTER THE DIALOG HAS FINISHED CLOSING, NOT DURING -- the same trap the shutdown
        # question was pulled out of at 2.09, written up at its own accepted.connect above,
        # and this path never got the fix. Qt emits accepted() BEFORE finished(), and
        # finished() is what clears self.notice. So apply_update ran inside accepted(), made
        # its "Getting version…" box, and THEN the late finished() set self.notice to None
        # underneath it -- leaving that box on screen with nothing holding it and every later
        # message building another box beside it rather than rewriting that one.
        #
        # Measured before this line: two notices visible at once by the restart message.
        # Harry, 25 November 2026: "there is a delay ... before a box appears saying
        # installing update. i want a box to appear during that delay."
        self.notice.accepted.connect(
            lambda: QtCore.QTimer.singleShot(0, lambda: self.apply_update(release)))

    def apply_update(self, release) -> None:
        """Download, install, restart -- saying which of the three is happening.

        THREE MESSAGES AND NOT ONE, because they are three waits of very different lengths
        and only the middle one is quick. The download is 127MB over whatever the mat's wifi
        is; the unpack and swap are local. A single "updating…" for both tells a person
        nothing about whether to worry.

        ALL OF IT ON THIS THREAD, which is why each message is painted before the work it
        describes begins -- say() ends in settle(), which ends in processEvents(). Moving the
        download to a thread would be the better answer and is a bigger change than this one:
        the whole update path, including the swap, assumes it owns the app.
        """
        from .update import Refused, install
        # 3.18: no call to prayer from here until the update has failed or the app has restarted;
        # and one already sounding is stopped, so nothing talks over the install.
        self.updating = True
        self.pulse.beat("updating")     # before the work: nothing else can be said until it is done
        if self.call_box is not None or self.call.playing:
            self.end_the_call()
        self.say(self.t("update.downloading", number=release.version))
        # THE HOURGLASS IS TURNED BY THE DOWNLOAD ITSELF. Nothing of ours can move while
        # install() has this thread, so a timer-driven spinner would be frozen for the whole
        # of it -- which reads as a crash rather than as patience. install() calls this back
        # once per 64KB lump instead, so the glass turns because bytes are arriving, and
        # stops if they stop.
        glass = self.notice.countdown if self.notice is not None else None
        if glass is not None:
            # FILLED ONCE, HERE, AND NOWHERE ELSE. One update is one fall of sand: the glass
            # is turned over at the top of this method and put away at the bottom of it, and
            # every part in between can only move it forward. Before 2.63 each part set the
            # number for itself and the handover from download to unpack rolled it back to
            # full, which read as the update starting over.
            glass.fill()
            glass.show()
        try:
            size = int(getattr(release, "bytes", 0) or 0)
            def tick(got, whole=0):
                self.pulse.beat("updating")
                if glass is not None:
                    glass.showing(got, whole or size)

            install(release, self.root, stage=self.update_stage, tick=tick)
        except Refused as why:
            # Nothing has been changed: install() only swaps once everything has checked out.
            self.put_the_glass_away()
            self.updating = False
            return self.done_saying(self.t("update.failed", why=str(why)))
        # NOTHING IS TURNING IT FROM HERE ON, so it goes. A still hourglass over "could not
        # update" or "starting the new version" is the frozen-spinner fault this was built to
        # avoid, just at the other end of the job.
        self.put_the_glass_away()
        self.say(self.t("update.restarting"))
        QtCore.QTimer.singleShot(1200, self.restart)

    def put_the_glass_away(self) -> None:
        notice = getattr(self, "notice", None)
        if notice is None or sip_deleted(notice):
            return
        glass = getattr(notice, "countdown", None)
        if glass is not None and not sip_deleted(glass):
            glass.hide()

    #: What install() calls its stages, and what the mat says while each one runs. A stage
    #: with no entry here says nothing rather than raising: an updater that grew a fourth step
    #: should not be able to take the mat down from inside a message.
    #:
    #: "checking" and "unpacking" are deliberately absent. They are real parts of the work and
    #: they move the hourglass, but the screen goes on saying "Installing update…" through
    #: both: two more sentences in nine languages, for thirteen seconds of work, none of them
    #: read by anybody qualified. What a person needs to know is whether the mat is still
    #: talking to the internet or has got what it came for, and that is what the two messages
    #: already say.
    UPDATE_STAGES = {"downloading": "update.downloading", "installing": "update.installing"}

    def update_stage(self, stage: str, release, whole: int = 0) -> None:
        """Called by install() as it moves from one part of the job to the next.

        [whole] is how much work that part holds -- bytes, mostly -- and is passed straight
        to the glass so the sand it draws is a true fraction of THAT part rather than of the
        update. The glass keeps the spans; this only names the part.
        """
        glass = getattr(getattr(self, "notice", None), "countdown", None)
        if glass is not None and not sip_deleted(glass):
            glass.working_on(stage)
        key = self.UPDATE_STAGES.get(stage)
        if key:
            self.say(self.t(key, number=release.version))

    def restart(self) -> None:
        """Stand down with the agreed code, so run.sh starts the new version -- and puts this
        one back if it will not go.

        Not quit(). A clean exit is what closing the app looks like, and run.sh rightly stops
        when that happens; an update that quit cleanly left the mat sitting on the desktop.
        """
        from .update import RESTART
        QtWidgets.QApplication.instance().exit(RESTART)

    def start_again(self) -> None:
        """Start the app over from scratch, in place, after a setting the screens are built from.

        WHY NOT rebuild(). It tears down every screen and builds new ones, and it does not get
        the memory back: measured on this machine, each language change cost about twenty
        megabytes that never returned -- 147 MB after the first build, 243 after six changes,
        347 after twelve. On a Pi with the rest of the mat running, that ends with the kernel
        killing the app, which looks from the prayer mat like the screen going out and the
        desktop coming up. Whatever is holding those screens open, a process that starts again
        does not have it, and chasing the last reference around a dozen widgets would leave the
        same trap set for the next screen that gets added.

        WHY NOT exit(RESTART). That code means one thing: an update has been installed. run.sh
        counts those, and the counting is not safe to borrow:

          * a version still on trial that exits before it has settled is taken for a version
            that died, and the guard puts the PREVIOUS one back. Settling takes ten seconds,
            so changing the language just after an update would have rolled the update back;
          * a sixth restart in one run is treated as a failure on purpose, to stop a loop. Six
            language changes in a sitting is a child playing with a dropdown, not a fault, and
            it would have reverted the version.

        And run.sh is deliberately never replaced by an update -- it is the guard -- so a new
        exit code could not have reached a mat that is already out there anyway.

        os.execv replaces this process with a new one. run.sh sees no exit at all: its loop is
        never re-entered, so nothing is counted, nothing is rolled back, and there is no cap on
        how often this can happen. The trial goes on being timed by the new process, which
        settles it as usual.
        """
        import os
        # Let go of the speaker before the process is replaced. execv keeps whatever file
        # handles were not marked close-on-exec, and a sound card still held open by a process
        # that no longer exists is the kind of thing that only shows up on the mat.
        self.hush_passages()
        self.stop_audio()
        # The settings file is what the new process reads to find out what changed, so it has
        # to be on the disk before this process stops existing. persist() has already been
        # called by the setter; this is the flush of the streams, which execv does not do.
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, [sys.executable, "-m", "salaah"] + sys.argv[1:])

    def restart_the_app(self) -> None:
        """REBOOT APP on the hold dialog: the screens put back, then the app started over.

        Harry's reason for wanting it is specific -- "if the displays messes up or glitches,
        this could relaunch the app instead" -- and that reason is why this is not simply
        start_again().

        THE DISPLAY SETUP IS RUN FIRST, and it has to be run from here. run.sh is what normally
        runs display-setup.sh before each start, and start_again() uses os.execv, which replaces
        this process without run.sh's loop ever being re-entered. So a restart through execv
        alone would start a fresh app on exactly the same muddled screens, which is the one
        thing the button is for.

        WHY NOT exit(RESTART), which would re-enter that loop and get the setup for free: see
        start_again, which gives the two reasons at length. In short, run.sh counts those exits
        -- a version still on trial that exits before it has settled is taken for one that died
        and the PREVIOUS version is put back, and a sixth in one run is treated as a loop and
        also rolled back. Neither is a thing a person pressing a button should be able to cause.

        Nothing here may stop the restart. A missing display-setup.sh is normal -- it is a file
        kept by hand and a mat may not have one -- and a failing one is still better than not
        restarting, because the right app on the wrong screens beats a glitched one. Both are
        said out loud in the log for the reason run.sh says them: a silent skip looks exactly
        like a working one.
        """
        import subprocess
        setup = self.root / "display-setup.sh"
        if setup.is_file():
            try:
                # bash, not ./ -- the file arrives from a chat or a memory stick without its
                # executable bit, which is how this spent an evening doing nothing quietly.
                done = subprocess.run(("bash", str(setup)), capture_output=True, text=True,
                                      timeout=30)
                if done.returncode != 0:
                    print(f"restart: display-setup.sh failed "
                          f"({(done.stderr or '').strip()[:200]}); restarting anyway",
                          file=sys.stderr)
            except Exception as problem:
                print(f"restart: display-setup.sh did not run ({problem}); restarting anyway",
                      file=sys.stderr)
        else:
            print("restart: no display-setup.sh, so the screens are left as they are",
                  file=sys.stderr)
        self.start_again()

    def settled(self) -> None:
        """Called once this version has run long enough to be trusted, so the guard stops
        watching it. Until this happens a restart puts the previous version back."""
        from .update import Installer
        try:
            Installer(self.root).settled()
        except OSError:
            pass

    def qibla_settings(self, right, section) -> None:
        """The Qibla rows in Settings, while the compass is switched on."""
        section(right, "settings.qibla")
        compass = self.facing.compass
        right.addWidget(self.value_label(self.t(
            "settings.qibla_bearing", degrees=f"{self.qibla_bearing():.1f}",
            compass=getattr(compass, "name", "none") if self.facing.fitted
            else self.t("settings.no_compass"))))
        right.addLayout(self.circles([("1", self.t("settings.qibla_at_start")),
                                      ("0", self.t("settings.qibla_not_at_start"))],
                                     "1" if self.settings.qibla_start else "0", self.set_qibla_start))
        # No "Show the Qibla" button: with a 7" screen the compass is already on it, Settings
        # and all, so the button only duplicated what was in front of you.

    def build_timing(self) -> QtWidgets.QWidget:
        words = TextBox(Fonts.arabic(self.settings.arabic_font), MIN_ARABIC_PX, MAX_ARABIC_PX,
                        rtl=True, weight=700, slack=0.98, by_word=True, gap=0.18)
        words.scale = self.s
        return TimingScreen(self, words)

    def open_timing(self) -> None:
        """Tap along with the ring to set the word timings: Settings, under the recitation."""
        if not self.timings:
            return
        self.timing_screen.open(0)
        self.stack.setCurrentWidget(self.timing_screen)

    def value_label(self, text: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setObjectName("settingValue")
        label.setWordWrap(True)
        return label

    def dropdown(self, options: list[tuple[str, str]], current: str,
                 on_pick) -> QtWidgets.QComboBox:
        """A picker for a list that could grow long: the translations, where circles would
        take over the page as languages are added."""
        box = no_focus(Picker(lambda: self.colours().strong))
        box.setObjectName("picker")
        for value, label in options:
            box.addItem(label, value)
            # Every language is listed under its own name, so one list holds Latin, Chinese,
            # Devanagari and Arabic at once and no single face covers it. Each row is given the
            # face its own letters need, or the ones the Pi has not got come out as boxes.
            face = QtGui.QFont(Fonts.for_text(label))
            # The OPEN list's size. A row carries its own face so that Chinese, Devanagari and
            # Arabic each get one that has their letters, and a face set here beats anything
            # the stylesheet says -- which is why making these rows bigger took both.
            face.setPixelSize(self.px(SET_PICKER_ROW_TEXT))
            box.setItemData(box.count() - 1, face, Qt.ItemDataRole.FontRole)
        # THE ROW'S HEIGHT comes from the stylesheet -- `QComboBox#picker QAbstractItemView::item
        # { min-height }`, set from SET_PICKER_ROW -- but only once the view has a plain delegate
        # on it. The popup ships with one of Qt's internal delegates, which does not read that
        # rule at all: with it the rows come out at 64px against the 102 asked for, and 59px on
        # the shorter lists.
        #
        # A size hint set on each item (SizeHintRole) was carried here for a while on the theory
        # that the stylesheet was being ignored because the rows carry their own font. It was
        # not: taking the hint out changes nothing, taking this line out drops every list back
        # to 64px. One line, and it is the difference between a row a finger can hit and one it
        # cannot.
        box.view().setItemDelegate(QtWidgets.QStyledItemDelegate(box.view()))
        # It closes itself if nobody touches it -- see ClosesWhenNobodyTouchesIt. Kept on the
        # box so it lives exactly as long as the picker does.
        box.quiet_watch = ClosesWhenNobodyTouchesIt(box)
        box.setCurrentIndex(max(0, [v for v, _ in options].index(current)
                                if current in [v for v, _ in options] else 0))
        box.activated.connect(lambda i: on_pick(box.itemData(i)))

        def follow_choice(index: int) -> None:
            """The shut box shows one row, in its own face too."""
            shown = QtGui.QFont(Fonts.for_text(box.itemText(index)))
            shown.setPixelSize(self.px(26))
            box.setFont(shown)

        box.currentIndexChanged.connect(follow_choice)
        follow_choice(box.currentIndex())
        box.setMinimumWidth(self.px(420))
        return box

    def volume_slider(self, dark: bool = False, stretch: bool = False) -> QtWidgets.QHBoxLayout:
        """How loud the recitation is, wherever it is being listened to.

        All the way down is silence, which is the same thing the prayer screen's bar means, so
        the two agree: the app has one notion of volume and every control on screen shows it.
        Every slider built here is kept in a list and moved together, so turning it down in the
        Qur'an does not leave the banner claiming it is still loud.
        """
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(self.px(8))
        bar = no_focus(QtWidgets.QSlider(Qt.Orientation.Horizontal))
        bar.setObjectName("volumeOnDark" if dark else "volume")
        bar.setRange(0, 100)
        bar.setSingleStep(5)
        bar.setPageStep(10)
        bar.setValue(self.settings.volume if self.settings.recitation else 0)
        # 240, not the 320 it was. The strip has to hold a pin, a place, five prayer times,
        # this, a Main screen button and a cog, and at 1920 that came to 54 pixels more than
        # there is in Spanish. Something had to give and for one version it was the spacing
        # between the times, which Harry saw at once: "looks like one long sentence". The
        # slider is a control and still an easy one to hit at 240; the times are the thing
        # people read, so the slider is what gives.
        # A FIXED WIDTH, unless it is to fill a span it has been given (the strip's popup,
        # since 2.74 -- see open_the_volume), in which case that width is its floor.
        if stretch:
            bar.setMinimumWidth(self.px(VOLUME_WIDTH))
            bar.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                              QtWidgets.QSizePolicy.Policy.Fixed)
        else:
            bar.setFixedWidth(self.px(VOLUME_WIDTH))
        bar.setMinimumHeight(self.px(52))       # a finger, not a mouse
        # THE FIGURE IS SHOWN IN THE POPUP AND NOWHERE ELSE, which is the third position this
        # has had and the first one that distinguishes between them:
        #
        #   before 2.50  shown on the strip, beside a slider laid along it
        #   2.50         hidden everywhere -- "the only thing on the strip nobody was
        #                reading", and the strip needed the 54 pixels for the place name
        #   2.55         shown in the popup, hidden on the strip, Harry having drawn it back
        #                in: "can you replace it with mine or something similar?"
        #
        # Both earlier positions were right about the strip, and that is the point: a figure
        # on a bar you are not looking at is clutter, and a figure on a control you opened on
        # purpose to set the volume is the answer to the question you opened it with. The
        # popup is the only slider built with dark=True, which is why that flag decides it.
        #
        # It is still BUILT in both cases, shown or not, because everything that keeps the
        # mat's sliders in step is written in terms of the pair.
        # HIDDEN WHERE IT IS NOT WANTED, AND NEVER SHOWN HERE.
        #
        # setVisible(dark) looks like the obvious way to write this and it closed the popup
        # every time it opened. This label has no parent yet -- it is added to the row a
        # dozen lines down -- and showing a widget with no parent makes it a window of its
        # own: a stray top-level label appears, takes the focus, and a Qt popup closes the
        # instant it loses the focus. The symptom was the slider vanishing before it could be
        # touched, which looks nothing like the line that caused it.
        #
        # Hiding a parentless widget is harmless; showing one is not. So the wanted case does
        # nothing at all and lets the layout show it along with everything else.
        read = QtWidgets.QLabel(f"{bar.value()}%")
        read.setObjectName("volumeReadOnDark" if dark else "volumeRead")
        # WIDE ENOUGH FOR "100%" WHATEVER IT CURRENTLY SAYS, since 2.58. The box that went
        # round this number until 2.58 had padding holding it at a near-constant width; the
        # number on its own, at twice the type size, is three or four characters wide
        # depending on the volume. The popup is as wide as its contents, so without this the
        # strip's slider changes width as you drag it -- the bar moving sideways under the
        # finger that is dragging it, which is the one thing a volume control must not do.
        #
        # Measured rather than guessed, and measured from VOLUME_READ_SIZE rather than from
        # read.font(): the stylesheet has not been applied to this label yet at this point, so
        # its font is still the window's and would measure a number half the size.
        measure = QtGui.QFont(read.font())
        measure.setPixelSize(self.px(VOLUME_READ_SIZE))
        measure.setBold(True)
        read.setMinimumWidth(QtGui.QFontMetrics(measure).horizontalAdvance("100%"))
        if not dark:
            read.hide()
        bar.valueChanged.connect(lambda v: self.volume_moved(v))
        self.volume_bars.append((bar, read))

        # A SPEAKER AT EACH END, so the line says what it is. Harry, 12 November 2026: "there
        # is no distinguishing feature of slider that tells you its a volume slider" -- quite
        # right, it was a bare line between a place name and a button, and nothing about it
        # ruled out brightness or a progress bar.
        #
        # Crossed-out on the left, loud on the right, which is the arrangement on every phone
        # and telly a family already owns. They are drawn with the SAME eleven lines as the
        # speaker on the prayer screen's volume bar (render.paint_speaker), not a second
        # drawing that would drift away from it.
        #
        # THE ROOM FOR THEM WAS MEASURED, not hoped for. The strip carries a pin, a place,
        # five prayer times, this, a Main screen button and a cog, and in 2.09 that overran at
        # 1920 in Spanish -- which is why the slider is 240 and not 320. Measured again now,
        # the slack either side of the slider is 166px in Russian, the tightest language, and
        # 222px in Chinese; two icons and their spacing come to about 88px in total, so the
        # tightest case keeps over 120px of air on each side. The slider does not have to give
        # anything up for them.
        #
        # NOT IN THE STRIP'S POPUP, SINCE 2.75. Harry, 9 December 2026: "the volume icon that
        # appears when the speaker button is pressed is too small, in fact remove it, the
        # speaker is already there, having another icon is useless, leave the slider and
        # percentage." The popup sits directly over the speaker key and is the only slider
        # built with dark=True, so it is the only one that loses them; the sliders on the
        # Settings page have no key beside them to say what they are, and keep theirs.
        if not dark:
            colour = self.colours().strong
            quiet = Speaker(self.px(34), QtGui.QColor(colour), loud=False)
            loud = Speaker(self.px(34), QtGui.QColor(colour), loud=True)
            self.speaker_icons = getattr(self, "speaker_icons", [])
            self.speaker_icons += [quiet, loud]
            row.addWidget(quiet, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(bar, 1 if stretch else 0)
            row.addWidget(loud, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            row.addWidget(bar, 1 if stretch else 0)
        # AIR BETWEEN THE SPEAKER AND THE FIGURE, since 2.58. The row's own 8px was enough
        # when the figure had a box round it, because the box's padding held them apart; with
        # the box gone and the type at twice the size the glyph and the first digit very
        # nearly touch, and read as one mark rather than two things. This is the padding the
        # box used to provide, kept, rather than the border, which was not wanted.
        row.addSpacing(self.px(12))
        row.addWidget(read)
        return row

    def volume_moved(self, volume: int) -> None:
        """One slider moved: tell the app, then bring the others with it."""
        self.set_volume(volume)
        self.show_volume()

    def set_game_sounds(self, yes: bool) -> None:
        self.settings.game_sounds = bool(yes)
        if not yes:
            self.effects.stop()
        self.persist()

    def line_head(self, key: str) -> QtWidgets.QLabel:
        """The name of a setting that has its control on the same line. The quieter half of a
        heading, after an em dash, goes underneath it: beside the switch there is no room."""
        said, _, clause = self.t(key).partition(" — ")
        head = QtWidgets.QLabel(said if not clause else
                                f'{said}<br><span style="font-size:{self.px(24)}px; '
                                f'font-weight:normal;">{clause}</span>')
        if clause:
            head.setTextFormat(Qt.TextFormat.RichText)
        head.setObjectName("settingHead")
        head.setWordWrap(True)
        return head

    def switch_line(self, column, key: str, on: bool, on_pick, name: str, ask=None):
        """A setting that is on or off: its name on the left, the switch on the right.

        The word beside the switch is kept because the mat is read from a few feet away. [ask]
        says which way needs a grown-up; until the PIN is right the switch stays where it was."""
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(self.px(14))
        knob = Switch(on, scale=self.s)
        knob.setObjectName(name)
        said = QtWidgets.QLabel(self.t("settings.on" if on else "settings.off"))
        said.setObjectName("settingValue")
        said.setAlignment(Qt.AlignmentFlag.AlignTrailing | Qt.AlignmentFlag.AlignVCenter)

        def flipped(yes: bool) -> None:
            if ask is not None and ask(yes) and self.ask_a_grown_up(lambda: knob.setChecked(yes)):
                knob.blockSignals(True)
                knob.setChecked(not yes)
                knob.blockSignals(False)
                return
            said.setText(self.t("settings.on" if yes else "settings.off"))
            on_pick(yes)
        knob.toggled.connect(flipped)
        row.addWidget(self.line_head(key), 1)
        row.addWidget(said)
        row.addWidget(knob)
        column.addSpacing(self.px(SWITCH_AIR))
        column.addLayout(row)
        return row

    def set_sleep_after(self, minutes: int) -> None:
        self.settings.sleep_after = int(minutes)
        self.saver.aside.add("sleep")
        self.persist()
        self.stir()                       # the clock that is running was set for the old answer

    def ask_a_grown_up(self, then) -> bool:
        """The PIN from Online play, before something a child should not change: joining the
        map, Wi-Fi, the location, an update. True if it was asked for; then() is called once it
        is right. False, and nothing asked, where no PIN has been chosen or it was given a
        moment ago."""
        if not self.settings.parent_pin or time.monotonic() < getattr(self, "grown_up_until", 0.0):
            return False
        from .challenge_ui import GrownUps

        def right() -> None:
            self.grown_up_until = time.monotonic() + GROWN_UP_STAYS
            then()
        box = GrownUps(self, self.px, then=right)
        self.online_box = box
        box.open()
        return True

    def circles(self, options: list[tuple[str, str]], current: str, on_pick,
                across: bool = False, per_row: int = 0) -> QtWidgets.QLayout:
        """One circle per choice, filled in solid when it is the one in use. Short choices
        (percentages, pixels) sit side by side to save room; [per_row] wraps a long row onto
        as many lines as it needs."""
        if not across:
            rows = QtWidgets.QVBoxLayout()
            rows.setSpacing(self.px(2))
        else:
            rows = QtWidgets.QGridLayout()
            rows.setHorizontalSpacing(self.px(28))
            rows.setVerticalSpacing(self.px(2))
            rows.setContentsMargins(0, 0, 0, 0)
        width = per_row or len(options)
        group = QtWidgets.QButtonGroup(rows)
        for n, (value, label) in enumerate(options):
            button = no_focus(QtWidgets.QRadioButton(label))
            button.setObjectName("choice")
            button.setChecked(value == current)
            group.addButton(button)
            button.clicked.connect(lambda _=False, v=value: on_pick(v))
            if across:
                rows.addWidget(button, n // width, n % width)
            else:
                rows.addWidget(button)
        if across:
            rows.setColumnStretch(width, 1)
        return rows


    def set_qibla_start(self, v: str) -> None:
        self.settings.qibla_start = v == "1"
        self.persist()

    def brightness_slider(self) -> QtWidgets.QHBoxLayout:
        """One bar rather than five buttons. Brightness is a continuous thing, and a monitor
        that takes real instruction can sit anywhere on the range rather than at five stops."""
        from .backlight import LEAST
        row = QtWidgets.QHBoxLayout()

        # IN A BOX, WITH A SUN AND THE FIGURE, SINCE 2.56. Harry, 26 November 2026: "i also
        # want to replace the current screen brightness slider with the new one, i have
        # enclosed 2 different theme versions."
        #
        # The two versions are one rule, the same rule his switch follows: the box is the
        # page's own paper, everything on it -- the border, the sun, the bar, the knob, the
        # figure -- is its ink. So the light page gets a white box with black lettering and
        # the dark page a black one with white, and there is one thing to keep right rather
        # than two pictures to keep in step.
        #
        # THE BOX IS WHAT MAKES THE SUN BELONG TO THE BAR. Loose on a settings page the sun
        # would read as a heading beside an unrelated slider; the border says the three of
        # them are one control, which is what his drawing says too.
        box = QtWidgets.QFrame()
        box.setObjectName("brightnessBox")
        box.setAccessibleName(self.t("settings.brightness"))
        inside = QtWidgets.QHBoxLayout(box)
        # NO VERTICAL PADDING. The bar inside is already 56px tall -- a finger, not a mouse --
        # and that height IS the box's height. Ten pixels above and below it bought nothing
        # but twenty pixels of a settings page that has to fit an 800px screen without
        # scrolling, and it very nearly did not.
        inside.setContentsMargins(self.px(22), 0, self.px(22), 0)
        inside.setSpacing(self.px(18))

        sun = QtWidgets.QLabel()
        sun.setObjectName("brightnessSun")
        sun.setPixmap(sun_face(self.px(44), theme.palette().ink))
        # KEPT, LIKE THE BANNER'S PIN. A pixmap is drawn once in the colour of the moment and
        # does not follow a stylesheet, so it has to be drawn again when the theme changes or
        # the sun stays the old theme's colour on the new theme's box.
        self.brightness_suns = getattr(self, "brightness_suns", [])
        self.brightness_suns.append(sun)
        inside.addWidget(sun, 0, Qt.AlignmentFlag.AlignVCenter)

        bar = no_focus(QtWidgets.QSlider(Qt.Orientation.Horizontal))
        bar.setObjectName("brightness")
        bar.setRange(LEAST, 100)          # never to nothing: a dark mat cannot be turned back up
        bar.setSingleStep(5)
        bar.setPageStep(10)
        bar.setValue(max(LEAST, min(100, self.saver.brightness())))
        bar.setMinimumHeight(self.px(56))     # a finger, not a mouse
        reading = QtWidgets.QLabel(f"{bar.value()}%")
        reading.setObjectName("brightnessRead")
        reading.setMinimumWidth(self.px(110))  # so the box does not twitch as the number changes
        reading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bar.valueChanged.connect(lambda v: (reading.setText(f"{v}%"), self.set_brightness(v)))
        self.brightness_bar, self.brightness_read = bar, reading
        inside.addWidget(bar, 1)
        inside.addWidget(reading, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(box, 1)
        return row

    def set_azaan(self, v: str) -> None:
        self.settings.azaan = v == "1"
        self.persist()
        if not self.settings.azaan and self.call_box is not None:
            self.call_box.accept()       # turned off while it was calling: stop calling

    def say_the_division(self) -> None:
        self.juz_button.setText(self.t(f"settings.juz_{self.rooms.division()}"))

    def change_the_division(self) -> None:
        first, second = DIVISIONS
        self.rooms.set_division(second if self.rooms.division() == first else first)
        self.say_the_division()

    def open_online_play(self) -> None:
        """Settings' "Online play": behind the grown-ups' PIN (salaah/challenge_ui.py)."""
        from .challenge_ui import GrownUps
        box = GrownUps(self, self.px)
        self.online_box = box
        box.open()

    def open_the_pin(self) -> None:
        """Settings' "Manage PIN", and a tap on the 7"'s strip about it."""
        from .challenge_ui import GrownUps
        old = getattr(self, "online_box", None)
        if old is not None and not sip_deleted(old) and old.isVisible():
            return
        box = GrownUps(self, self.px, manage=True)
        self.online_box = box
        box.open()

    # -- a forgotten PIN (salaah/pin.py) --
    def look_at_the_pin(self) -> None:
        """Every half minute: has the day gone by, and what does the 7" say about it?"""
        if self.pin_clock.look():
            self.persist()
            box = getattr(self, "online_box", None)
            if box is not None and not sip_deleted(box) and box.isVisible() \
                    and not self.settings.parent_pin and box.page in ("enter", "forgot"):
                box.reject()                 # it was asking for a PIN that is not there any more
        self.say_the_pin()

    def forget_the_pin(self) -> None:
        pins.ask(self.settings, self.pin_clock.wall(), self.pin_clock.right())
        self.persist()
        self.say_the_pin()

    def keep_the_pin(self) -> bool:
        """The right PIN, or a new one: nothing is cleared. True if it was going to be."""
        was = pins.stop(self.settings)
        if was:
            self.persist()
        self.say_the_pin()
        return was

    def say_the_pin(self) -> None:
        if self.side is None or sip_deleted(self.side):
            return
        when = self.pin_clock.when()
        if when:
            words = (self.t(when[0]).format(time=when[1]), self.t("challenge.pin_stop"))
        elif self.settings.pin_reset_at:
            words = (self.t("challenge.pin_was_reset"), "")
        else:
            words = ("", "")
        self.side.strip.say(*words)

    def end_any_challenge(self, why: str) -> None:
        """Nothing interrupts a prayer, and nothing waits on a sleeping mat (3.25)."""
        self.close_the_explorer()
        box = getattr(self, "online_box", None)
        if box is not None and not sip_deleted(box):
            box.reject()                 # the grown-ups' PIN box must not sit over the call
        game = getattr(self, "games", {}).get("starrally")
        if game is not None and not sip_deleted(game):
            game.interrupted(why)

    def set_on_the_map(self, yes: bool) -> None:
        """Agree, or stop agreeing, to this mat appearing on the community map.

        The name is made on yes and destroyed on no, rather than made once and ignored: see
        salaah/onthemap.py for why a mat that never agreed should not be carrying one.

        IF THE NAME CANNOT BE WRITTEN THE SWITCH DOES NOT GO ON. A mat that recorded yes but
        has no name on disk would invent a new one every restart and count itself again each
        time -- it would be the one mat in the world that inflates the number. Better to
        leave the switch off, which is also the answer the family already had.

        TURNING IT OFF DELETES THE ROW BEFORE IT DESTROYS THE NAME, and onthemap.stop is
        where that order is kept and explained. Turning it ON checks in straight away rather
        than waiting for the next restart, so that somebody who has just said yes sees the
        globe fill while they are still looking at it.

        BOTH HAPPEN ON A THREAD NOBODY WAITS FOR. This runs from a switch being tapped, and a
        switch that sticks for eight seconds because a hotel wifi is swallowing packets is a
        broken switch. The setting is saved immediately and the network catches up.
        """
        from . import onthemap
        if yes:
            name = onthemap.join()
            yes = name is not None
            if yes:
                here = (self.settings.latitude, self.settings.longitude)
                onthemap.in_the_background(lambda: onthemap.check_in(*here))
        else:
            # Not onthemap.leave(): see onthemap.stop for why the row goes first. The cache
            # is dropped there too, so the globe stops drawing a community this mat has left.
            onthemap.in_the_background(onthemap.stop)
        self.settings.on_the_map = yes
        self.persist()
        self.show_whether_the_place_is_known()

    def show_whether_the_place_is_known(self) -> None:
        """Paint the circle beside Location: green when the mat knows where it is.

        IT USED TO SAY WHETHER THE AREA WAS BEING SHARED, and so sat red on a mat with nothing
        wrong with it, under three circles where red means "not connected". Whether the area is
        shared is what the switch above says.

        Called from the switch and from the settings page being built, so the circle is right
        the moment the page opens rather than only after somebody touches the switch -- which
        is the bug the wifi circle had in 2.14, sitting red on a mat that was online because
        it had been drawn and then never told anything.
        """
        dot = getattr(self, "place_dot", None)
        if dot is None:
            return
        dot.set_color(MINT if self.settings.place else BRICK)

    def set_brightness(self, value: int) -> None:
        self.settings.brightness = int(value)
        self.saver.aside.add("brightness")      # Saver does not argue with a hand
        self.persist()
        self.apply_brightness()

    def veil_percent(self) -> int:
        """How dark to draw the veil on the main screen. Nothing at all when the monitor is
        doing it for real -- veiling a backlight that has already been turned down would darken
        it twice."""
        return 0 if self.backlight.available else self.side_veil_percent()

    def side_veil_percent(self) -> int:
        """How dark to draw the veil on the posture screen.

        Always in software, because that panel has no brightness of its own: it answers on the
        bus with its EDID and refuses every brightness command, even slowed right down. Judging
        this once for the whole mat was wrong -- it left the little screen glaring at full
        power beside a monitor that had properly dimmed.

        The veil is deliberately gentler than the number suggests. Matching it one for one is
        right on paper and wrong in the room: a monitor set to 40 is still fairly bright,
        because makers rarely map that scale to the light it actually emits, while a film 60%
        black is exactly 60% darker. Easing off brings the two screens back together.
        """
        return min(VEIL_MOST, int((100 - self.saver.brightness()) * VEIL_STRENGTH))

    def apply_brightness(self) -> None:
        if self.backlight.available:
            self.backlight.set(self.saver.brightness())
        self.apply_the_veils()

    def apply_the_veils(self) -> None:
        self.slide.set_dim(self.veil_percent())
        if self.side is not None:
            self.side.set_dim(self.side_veil_percent())

    def set_cursor(self, v: str) -> None:
        self.settings.cursor = v == "1"
        self.persist()
        self.apply_cursor()

    def apply_cursor(self) -> None:
        app = QtWidgets.QApplication.instance()
        if app is None:
            return
        while app.overrideCursor() is not None:
            app.restoreOverrideCursor()
        # A pointing finger when it is shown, not an arrow: everything on the mat is touched
        # rather than clicked, so a mouse stands in for a finger and should look like one.
        app.setOverrideCursor(Qt.CursorShape.PointingHandCursor if self.settings.cursor
                              else Qt.CursorShape.BlankCursor)

    def note_label(self, text: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setObjectName("note")
        label.setWordWrap(True)
        return label

    def set_recitation(self, value: str) -> None:
        self.settings.recitation = value == "1"
        self.persist()
        if not self.settings.recitation:
            self.stop_audio()
        self.show_volume()

    def remember_the_ring(self, address: str) -> None:
        """Write down the ring this mat answers to, the first time one is seen.

        ONCE, AND NEVER OVER THE TOP OF ONE. If a ring is already written down, this is a
        stale signal from a reader that started before the setting was loaded, and honouring
        it would quietly rebind the mat to whatever turned up -- which is the whole thing
        Harry asked to prevent.
        """
        address = (address or "").strip().lower()
        if not address or self.settings.ring:
            return
        self.settings.ring = address
        self.persist()

    def nudge_volume(self, by: int) -> None:
        """Move the volume by [by] points, from the ring's top and bottom buttons.

        SILENCE IS THE BOTTOM OF THE SAME BAR, not a separate state, which is what set_volume
        already means by "all the way down is silence". So the level a nudge starts from is
        the settings' volume when the recitation is on and zero when it is off: turning up
        from silence comes back quietly and one press down from the quietest is silence
        again. Reading settings.volume while silent would jump straight back to whatever it
        was before it was turned off, which is a loud surprise in a bedroom.

        No new mechanism and no new strings: set_volume is the path the slider already uses,
        and show_volume is what redraws the bar afterwards.
        """
        now = self.settings.volume if self.settings.recitation else 0
        self.set_volume(clamp_volume(now + by))
        self.show_volume()
        self.let_the_volume_be_seen()

    def let_the_volume_be_seen(self) -> None:
        """Open the slider, so a press from across the room can be WATCHED.

        Harry, 3 December 2026: "i think if it was working the volume on the screen should go
        up/down visually the same like you do when you use touch, so from afar you can press
        the volume button and the see the slider move up / down."

        He is right, and 2.66 only did half of it. show_volume moves every slider that is
        already on the screen and redraws the little arcs on the speaker key, but on a prayer
        step with the slider put away that is a few pixels of arc changing on a key in the
        corner -- invisible from a prayer mat. The press has to OPEN the thing it is moving.

        Nothing new is built for it: this is the popup the speaker key opens, closing itself
        after the same idle it always had, with show_volume restarting that idle on every
        further press so holding the button down does not shut it mid-way.
        """
        popup = getattr(self, "volume_popup", None)
        if popup is not None and not sip_deleted(popup) and popup.isVisible():
            return                      # already open, already moved, already given its time
        key = next((k for k in getattr(self, "banner_volumes", ())
                    if not sip_deleted(k) and k.isVisible()), None)
        if key is None:
            return                      # a screen with no speaker key: nothing to hang it on
        self.open_the_volume(key)
        self.show_volume()              # the slider was built a moment ago; put it where it goes

    def show_that_the_sound_is_off(self) -> None:
        """Something was asked to sound and the mat is silenced: open the volume, which is what
        has to be moved. The speaker beside it is already crossed out."""
        key = next((k for k in getattr(self, "banner_volumes", ())
                    if not sip_deleted(k) and k.isVisible()), None)
        if key is not None:
            self.open_the_volume(key)
            self.show_volume()

    def set_volume(self, volume: int) -> None:
        """The bar in the top row, which is the volume and the on-off switch in one: all the
        way down is silence. Turning it up takes effect on the next screen rather than straight
        away, so a verse being recited is not cut off part way through."""
        volume = clamp_volume(volume)
        self.settings.recitation = volume > 0
        if volume > 0:
            self.settings.volume = volume          # silence keeps the old level to come back to
            self.recitation.set_volume(volume)
            # AND THE OUTPUT ITSELF, which is what makes it take effect on sound that is
            # ALREADY PLAYING -- the radio above all, which does not stop. See audio.Output.
            # A mat with no wpctl answers False here and the players carry the level in their
            # arguments as they always did.
            self.the_output.set(volume)
        else:
            self.stop_audio()
            # AND THE RADIO, which stop_audio leaves alone because sleep calls that too, and the
            # radio plays on through sleep. The level on the output is not touched on the way to
            # silence, so a station went on playing, at the last level, from a mat turned off.
            radio = getattr(self, "radio_screen", None)
            if radio is not None and not sip_deleted(radio):
                radio.stop()
        for walk in self.walks.values():
            if walk.is_open:
                walk.game.sound.set_volume(walk.level())
        self.persist()

    def show_volume(self) -> None:
        """The bar reads silent whenever the recitation is switched off, so it never shows a
        level with nothing playing.

        AND IT DROPS THE SLIDERS WHOSE PAGE HAS GONE, which is the second most common way this
        mat has fallen over. Sixteen times in Harry's startup-error.log, from 1.66 through to
        2.05, every one of them here:

            File ".../salaah/ui.py", line 5000, in show_volume
            RuntimeError: wrapped C/C++ object of type QSlider has been deleted

        A strip is built fresh every time a page is, and the old page is thrown away with its
        slider on it -- while this list goes on holding a Python wrapper around a widget that
        Qt has already deleted. Touching one does not quietly do nothing: both bindings raise,
        and this is called from a timer and from touching a prayer's units, so it takes the
        app down from somewhere that looks nothing like the cause.

        It is the same fault, with the same cure, as forget_the_strips_that_have_gone a few
        hundred lines up -- which was written for the banner labels and never applied to the
        sliders beside them. There is no asking a dead wrapper whether it is dead, so it is
        asked to do its job and the ones that object are dropped.
        """
        loud = self.settings.volume if self.settings.recitation else 0
        # `self.volume` was the prayer strip's own VolumeBar -- a second kind of volume
        # control, on the one screen where somebody is least able to work out which kind they
        # are looking at. It went at 2.40 for the slider every other strip carries, and that
        # one keeps itself in volume_bars below. Guarded rather than assumed absent: a window
        # built before the swap, or a future screen that wants a bar of its own, still works.
        own = getattr(self, "volume", None)
        if own is not None:
            try:
                own.set_volume(loud)
            except RuntimeError:
                pass                             # the strip that owned it has been taken down
        alive = []
        for bar, read in getattr(self, "volume_bars", []):
            try:
                if bar.value() != loud:
                    was = bar.blockSignals(True)  # moving it must not look like being dragged
                    bar.setValue(loud)
                    bar.blockSignals(was)
                read.setText(f"{loud}%")
            except RuntimeError:
                continue                          # its page has gone; let it go with it
            alive.append((bar, read))
        self.volume_bars = alive
        # AND THE SPEAKER ON THE STRIP, whose arcs are now the only thing saying how loud the
        # mat is when the slider is put away. Drawn at the size the button already has, so this
        # costs nothing on a strip that has not been laid out yet -- draw_the_volume_key
        # returns on a side of nothing.
        self.banner_volumes = [k for k in getattr(self, "banner_volumes", ())
                               if not sip_deleted(k)]
        for key in self.banner_volumes:
            self.draw_the_volume_key(key, key.width())
        # The slider is open, and somebody has just moved it: give them the full four seconds
        # again rather than closing under a finger that is still deciding.
        shut = getattr(self, "volume_popup_timer", None)
        popup = getattr(self, "volume_popup", None)
        if shut is not None and popup is not None and not sip_deleted(popup) and popup.isVisible():
            shut.start(VOLUME_POPUP_IDLE)

    def set_font(self, key: str) -> None:
        self.settings.arabic_font = key
        self.persist()
        self.slide.arabic.set_family(Fonts.arabic(key))
        self.slide.parallel.set_family(Fonts.arabic(key))
        self.rooms.set_arabic(Fonts.arabic(key))
        self.setStyleSheet(self.stylesheet())   # the banner name uses it too

    # Both of these start the app over rather than rebuilding the screens in place. See
    # start_again() for why: rebuild() does not give the memory back, and enough changes in one
    # sitting ended with the mat on the desktop. The setting is written to the disk first, so
    # the new process comes up with the choice already made.

    # set_school went with the picker in 1.83. Nothing called it once the row was gone, and the
    # mat has one school. `settings.school` is still read -- see the `school` property -- so a
    # settings.json naming another one would still be obeyed if the file for it existed, which
    # is why the setting stayed and only the control that could not change it went.

    def language_choices(self) -> list[tuple[str, str]]:
        """The rows of the language picker: the packs, and Arabic on the end.

        Arabic last rather than in its alphabetical place. The six above it are the languages
        the mat is written in; this one is the mat with the writing taken away, which is a
        different kind of choice and reads better at the bottom of the list than buried
        between Chinese and English.
        """
        rows = [(p.lang, p.native_name)
                for p in sorted(self.packs.values(), key=lambda x: x.lang)
                if p.lang != ARABIC_ONLY]
        return rows + [(ARABIC_ONLY, self.t("settings.arabic_only"))]

    def set_lang(self, lang: str) -> None:
        if lang == self.settings.lang:
            return
        self.settings.lang = lang
        self.persist()
        # Said in the language being LEFT, not the one arriving. The box is up for under a
        # second and the person is reading it on their way out of a language they could read
        # well enough to find this screen with.
        self.say_and_start_again("settings.language")

    def say_and_start_again(self, title: str) -> None:
        """Tell the person the app is starting over, then do it.

        A screen that goes black and comes back on its own looks like the mat falling over --
        which is exactly what it used to be doing. One line, under the name of the setting
        that changed, and the mat is back before they have finished reading it.
        """
        self.say(self.t("settings.restarting"), title=title)
        QtCore.QTimer.singleShot(700, self.start_again)
