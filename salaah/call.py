"""The call to prayer, on the screen as well as out of the speaker.

Five times a day the mat says it is time. It used to do that with a box carrying the name of
the prayer and a button to stop it. This shows the call itself: the muezzin, the words being
called, and what they mean -- so a boy who hears the adhan every day can read along with it and
come to know it, which is the whole point of the mat.

Three parts, each honest about what it is:

  * adhan.json -- the lines of the call, in Arabic, with the meaning in every language the app
    speaks. Drafted, and carrying reviewed: false until a reader of Arabic has been over it.
  * times.json -- where each line falls in a particular recording, measured off the recording
    by tools/build_azaan_times.py. A recording with no entry here simply shows the words
    without lighting them, which is the right way round: no red beats red in the wrong place.
  * this file -- the box, which knows how to show either.
"""
from __future__ import annotations

import json
from pathlib import Path

from .filmsheet import film_now
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from .render import Fonts, TextBox
from .theme import COLOUR, palette

# The called words are the point of the box, and they were coming out at eighteen pixels on the
# 7" screen -- readable at arm's length and not from across a room, which is where somebody
# stands when the call goes off. The size is not chosen here: each line is drawn as large as its
# row is tall, so the way to make the words bigger is to give the rows more height. That is what
# the numbers below are for. The cap is only a backstop now, high enough never to be what
# decides.
ARABIC_FLOOR, ARABIC_CAP = 22, 110
#: The prayer's name on the 7in, as a multiple of the 44px it was. Three times since 2.84: Harry, 12
#: December 2026, "make the prayer title on the small screen above the animated gif 3x bigger &
#: bold letters." Shrunk to fit where a long name in a long language would not, never below 44.
TITLE_TIMES = 3
BRICK = "#A63D33"


def call_colours() -> tuple[str, str, str]:
    """The call's ground, its lettering, and its quieter lettering, in the theme the mat is on.

    Until 3.11 the call was black with white lettering whatever the theme. Harry, 19 December
    2026: "when azan plays, it currently outputs to a black screen regardless of what theme it is
    on, I want the background to be the theme its on. the font colours will have to change so it
    stands out against its theme." So the ground is the theme's paper and the words its ink; the
    dark theme is what it always was.
    """
    c = palette()
    return c.paper, c.ink, c.soft


#: The size the prayer's title is drawn at (3.29): the artwork brief's own.
TITLE_ART = (1136, 360)

#: The name in the mat's own language, under the calligraphy.
NAME_PX = 56


def title_picture(assets, prayer: str) -> Path:
    """The prayer's name in calligraphy, drawn for the theme the mat is on."""
    c = palette()
    mode = "dark" if c.dark else "colour" if c is COLOUR else "light"
    return Path(assets) / "azaan" / "titles" / f"title-{prayer}-{mode}.png"


class TitleArt(QtWidgets.QWidget):
    """The title picture, as large as the space it is given and never out of shape."""

    def __init__(self, picture: QtGui.QPixmap):
        super().__init__()
        self.picture = picture

    def paintEvent(self, _):
        fitted = self.picture.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QtCore.QRect((self.width() - fitted.width()) // 2,
                                  (self.height() - fitted.height()) // 2,
                                  fitted.width(), fitted.height()), self.picture)


class Adhan:
    """The words of the call, and where they fall in the recordings there are timings for."""

    def __init__(self, assets: Path):
        self.folder = Path(assets) / "content" / "azaan"
        self._words: dict | None = None
        self._times: dict | None = None

    def _read(self, name: str) -> dict:
        try:
            return json.loads((self.folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @property
    def words(self) -> dict:
        if self._words is None:
            self._words = self._read("adhan.json")
        return self._words

    @property
    def times(self) -> dict:
        if self._times is None:
            self._times = self._read("times.json")
        return self._times

    @property
    def there(self) -> bool:
        return bool(self.words.get("lines"))

    @property
    def reviewed(self) -> bool:
        """Whether a reader of Arabic has been over the words. Nothing is hidden when this is
        false -- it is here so the file, and anyone reading the code, can say where it stands."""
        return bool(self.words.get("reviewed", False))

    def picture(self) -> Path:
        return self.folder.parent.parent / "azaan" / "muezzin.png"

    def film(self) -> Path:
        """The moving muezzin, if there is one. The still is what shows when there is not.

        The colour theme has its own: Harry drew the boy again in colour, singing into a
        microphone with the notes coming off it. Nothing here inverts the muezzin on either
        screen -- he has always been drawn on his own black ground -- so the coloured one needs
        only to be found, not handled.
        """
        return film_now(self.folder.parent.parent / "azaan" / "muezzin.gif")

    def line(self, key: str) -> dict:
        for row in self.words.get("lines", []):
            if row.get("key") == key:
                return row
        return {}

    def order(self, recording: str) -> list[str]:
        """The keys of the lines called, in order, for this recording.

        From the timings when there are some, and otherwise from which call it is -- Fajr by
        its file name, the ordinary call for everything else. So the words are shown in the
        right order whether or not the recording has been measured.
        """
        known = self.times.get(recording)
        if known:
            return [row["key"] for row in known.get("lines", [])]
        which = "fajr" if "fajr" in recording else "ordinary"
        return list(self.words.get("calls", {}).get(which, []))

    def shown(self, recording: str) -> list[str]:
        """The distinct lines to put on screen, in the order they are first called."""
        seen, out = set(), []
        for key in self.order(recording):
            if key not in seen:
                seen.add(key)
                out.append(key)
        return out

    def at(self, recording: str, seconds: float) -> tuple[str, int] | None:
        """Which line is being called and which of its words, or None between lines.

        None is a real answer, not a failure: the muezzin breathes between the lines, and
        nothing should be lit while he does.
        """
        known = self.times.get(recording)
        if not known:
            return None
        when = seconds * 1000.0
        for row in known.get("lines", []):
            if row["start"] <= when < row["end"]:
                for i, (a, b) in enumerate(row.get("words", [])):
                    if a <= when < b:
                        return row["key"], i
                return row["key"], -1        # in the line, between two of its words
        return None

    def measured(self, recording: str) -> bool:
        return bool(self.times.get(recording))


def keyed(pix: "QtGui.QPixmap", colour: str) -> "QtGui.QPixmap":
    """White-on-black becomes `colour`-on-clear: brightness is turned into opacity."""
    grey = pix.toImage().convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
    out = QtGui.QImage(pix.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QtGui.QColor(colour))
    out.setAlphaChannel(grey)
    return QtGui.QPixmap.fromImage(out)


class Drawing(QtWidgets.QWidget):
    """A line drawing painted in one colour, keeping its shape.

    The picture is black lines on nothing, which is invisible on the black box it sits in. Only
    its shape matters, so it is used as a stencil and filled with whatever colour is wanted --
    and it stays the shape it was drawn, whatever shape the box it is given turns out to be.
    """

    def __init__(self, path: Path, colour: str = "#FFFFFF", film: Path | None = None):
        super().__init__()
        self.picture = QtGui.QPixmap(str(path)) if Path(path).is_file() else QtGui.QPixmap()
        self.colour = colour
        # A moving muezzin if there is one. It is drawn on its own black ground rather than
        # used as a stencil: it is a film, not a shape, and filling it with one colour would
        # flatten every frame to the same silhouette.
        self.film: QtGui.QMovie | None = None
        #: Whether the film is the coloured one, drawn on black: it cannot be keyed, so off the dark
        #: theme it sits on a black card.
        self.film_on_black = film is not None and "colour" in Path(film).stem
        #: 3.14: the film drawn for the parchment has a see-through ground of its own and its own
        #: colours (the boy and his alcove, nothing round them), so it is drawn exactly as it is.
        self.film_as_drawn = film is not None and "parchment" in Path(film).stem
        if film is not None and Path(film).is_file():
            movie = QtGui.QMovie(str(film))
            if movie.isValid() and movie.frameCount() > 1:
                movie.setParent(self)
                # A bound method, not a lambda. A lambda holding this widget is just a Python
                # object as far as Qt is concerned, so the connection outlives the widget: a
                # frame arriving while the call box is being taken down repainted something
                # whose C++ half had already gone, and one of the two Qt kits died on it. A
                # bound method of a QObject is tied to that object, and Qt drops the
                # connection when it goes.
                movie.frameChanged.connect(self.next_frame)
                self.film = movie
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Expanding)

    @property
    def there(self) -> bool:
        return self.film is not None or not self.picture.isNull()

    @property
    def moving(self) -> bool:
        return self.film is not None and self.film.state() == QtGui.QMovie.MovieState.Running

    def next_frame(self, _frame: int) -> None:
        self.update()

    def start(self) -> None:
        if self.film is not None:
            self.film.start()

    def stop(self) -> None:
        if self.film is not None:
            self.film.stop()

    def showEvent(self, ev):
        self.start()
        super().showEvent(ev)

    def hideEvent(self, ev):
        # Whenever it goes off screen, not only when the call box is dismissed. A film left
        # running is a timer asking a hidden widget to repaint five times a second -- on the Pi
        # that is the processor woken for nobody, and when the widget is on its way out it is a
        # crash. Which is what happened: the box in one test was closed by the window going
        # away rather than by its own button, and the next test died with it.
        self.stop()
        super().hideEvent(ev)

    def paintEvent(self, _):
        if self.film is not None:
            frame = self.film.currentPixmap()
            if not frame.isNull():
                fitted = frame.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation)
                p = QtGui.QPainter(self)
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                x, y = (self.width() - fitted.width()) // 2, (self.height() - fitted.height()) // 2
                if palette().dark:
                    p.drawPixmap(x, y, fitted)
                elif self.film_on_black or self.film_as_drawn:
                    # 3.11: the call is on the theme's own ground now, and the coloured boy was drawn on
                    # black, so he keeps it: his film is an opaque black card of its own, like the
                    # welcome screen's, and is drawn as it is.
                    p.drawPixmap(x, y, fitted)
                else:
                    # The black-and-white boy is white line on black. The brightness of each point
                    # becomes how much of the theme's ink is laid down, so he is drawn in ink on the
                    # paper and keeps every frame's own shape.
                    p.drawPixmap(x, y, keyed(fitted, palette().ink))
                return
        if self.picture.isNull():
            return
        fitted = self.picture.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        stencil = QtGui.QPixmap(fitted.size())
        stencil.fill(Qt.GlobalColor.transparent)
        ink = QtGui.QPainter(stencil)
        ink.drawPixmap(0, 0, fitted)
        ink.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceIn)
        ink.fillRect(stencil.rect(), QtGui.QColor(self.colour))
        ink.end()
        p = QtGui.QPainter(self)
        p.drawPixmap((self.width() - fitted.width()) // 2,
                     (self.height() - fitted.height()) // 2, stencil)


class _Watch(QtCore.QObject):
    """Calls a function whenever the widget it is installed on is resized or shown."""

    def __init__(self, then):
        super().__init__()
        self.then = then

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show):
            self.then()
        return False


class CallBox(QtWidgets.QDialog):
    """The box that comes up when the call is made.

    Black with a white border, like the app's other notices and for the same reason: the call
    is not part of the prayer screen, and it should not look as though it is. The muezzin on
    the left, the lines of the call on the right, each with its meaning underneath, and the
    word being called in red.
    """

    LINE_TICK = 50       # ms; how often the red moves, matching the Qur'an screen

    def __init__(self, window, prayer: str, recording: str, adhan: Adhan):
        super().__init__(window)
        self.win = window
        self.adhan = adhan
        self.recording = recording
        px = window.px
        self.setObjectName("callBox")
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        # THE MUEZZIN GOES ON THE 7in WHERE THERE IS ONE, and the words get this screen to
        # themselves. Harry, 12 November 2026: "could the gif be moved to the 7" posture
        # screen instead. this way the text / translation will have the main screen to
        # itself."
        #
        # It is free to take: the 7in shows postures during a prayer and the Knowledge Corner
        # between them, and the call comes BEFORE the prayer, so at that moment the small
        # screen is doing nothing anybody is watching.
        #
        # Checked rather than assumed, because the thing that would sink it is not obvious:
        # this dialog is MODAL, and a modal dialog blocks input to every other window in the
        # application. Input, not painting -- the event loop keeps running and the 7in's
        # timers keep firing, which was measured on a window with the call box up before any
        # of this was built. Nothing on the companion is pressable anyway.
        #
        # A ONE-SCREEN MAT KEEPS THE MUEZZIN HERE. Moving him to a screen that does not exist
        # would simply lose him, and a mat with one display would have gone from a picture and
        # the words to the words alone without anybody asking for that.
        self.small = getattr(window, "side", None)
        self.companion = self.small_screen_panel(prayer) if self.small is not None else None

        # BIGGER WORDS WHERE THERE IS ROOM FOR THEM, and the room is the title row rather
        # than the muezzin's old column. Harry asked for the text to "take advantage of extra
        # space", and the obvious reading -- the width the picture gave back -- turns out to
        # buy nothing: the Arabic is set one line to a row and sized to the HEIGHT of its row,
        # and it was already at its 110px ceiling with 1,852px of width it could not use.
        #
        # What did free up is vertical: "TIME TO PRAY" and the prayer's name are off this
        # screen, which is about 70px spread over six rows. So the ceiling goes up, which lets
        # the rows actually take it, and the meanings -- 26px drawing 318px of line in a
        # 1,852px space -- come up with them. On a one-screen mat none of that room exists and
        # both stay where they were.
        cap = ARABIC_CAP + (26 if self.companion is not None else 0)
        meaning = 40 if self.companion is not None else 26

        # No rounded corners and no border: it covers the screen, so there is no edge for them
        # to sit on and a white line down the side of a full screen is just a white line.
        ground, ink, soft = call_colours()
        self.setStyleSheet(f"""
            QDialog#callBox {{ background:{ground}; }}
            QDialog#callBox QLabel {{ color:{ink}; background:transparent; }}
            QLabel#callTitle {{ font-size:{px(52)}px; font-weight:bold; }}
            QLabel#callMeaning {{ font-size:{px(meaning)}px; color:{soft}; }}
            QDialog#callBox QPushButton {{ background:{BRICK}; color:#FFFFFF; border:none;
                                           border-radius:0px; font-size:{px(28)}px;
                                           font-weight:bold; }}
            QDialog#callBox QPushButton:pressed {{ background:#8E342C; }}
            /* STOP WEARS THE UPDATE BUTTON'S METRICS since 2.74 -- Harry, 9 December 2026:
               "make stop button upper case and same size as update button on settings page
               but keep location top right." The numbers are #updateButton's in ui.py, and
               size_the_stop() then takes the width off the real Update button. */
            QDialog#callBox QPushButton#callStop {{ font-size:{px(40)}px;
                                                   padding:{px(8)}px {px(43)}px;
                                                   border-radius:0px;
                                                   min-height:{px(90)}px;
                                                   min-width:{px(110)}px; }}
        """)

        outer = QtWidgets.QVBoxLayout(self)
        # TIGHTER AT THE TOP WHEN STOP SHARES THE TITLE'S ROW (one screen, no 7in), since
        # 2.74. Stop is now UPDATE's rectangle -- 89px tall at 1280x720 against the old square's
        # 73 -- and in this layout it sits in the title row, so the row grew by 16px and seven
        # lines of the call each gave up two: 28px lettering became 27, under the floor
        # CalledWordsTest keeps. The top margin and the gap under the row give it back. With
        # the 7in, Stop floats and none of this applies.
        alone = self.companion is None
        outer.setContentsMargins(px(34), px(6 if alone else 20), px(34), px(18))
        outer.setSpacing(px(2 if alone else 10))

        # The title, and Stop in the corner beside it.
        #
        # The call fills the screen now rather than sitting in a box in the middle of it, and
        # a button at the bottom of a full screen is a long way from a thumb. Top right, square
        # and large: it is the only thing on this screen to press, and the one moment somebody
        # wants it is the moment the mat has started calling out loud in a quiet house.
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(px(16))
        # "TIME TO PRAY" HAS GONE, at Harry's asking: the mat has just called the azaan out
        # loud in the house, so a line of screen saying it is time to pray is telling somebody
        # something they have already been told, in the only words on the screen that are not
        # the call itself.
        #
        # The prayer's name goes with the muezzin to the 7in where there is one, so this
        # screen is the words and the Stop button and nothing else. Where there is no 7in the
        # name stays here, because otherwise nothing on the mat would say which prayer it is.
        if self.companion is None:
            head = QtWidgets.QLabel(window.t(f"prayer.{prayer}"))
            head.setObjectName("callTitle")
            head.setWordWrap(True)
            top.addWidget(head, 1)
            top.addWidget(self.make_stop(), 0, Qt.AlignmentFlag.AlignTop)
            outer.addLayout(top)
        else:
            # NO ROW FOR STOP WHEN IT IS THE ONLY THING IN ONE. With the name and the muezzin
            # gone to the 7in, a row holding one button in the corner was 120px of height for
            # 120px of button -- and height is the ONLY thing the words are short of.
            #
            # That is worth saying plainly, because the obvious reading of "the picture has
            # gone, so there is more room" is wrong. The Arabic is set one line to a row and
            # sized to the HEIGHT of its row: measured against the published 2.22, taking the
            # muezzin off this screen moved the rows not one pixel -- 98px before and 98px
            # after -- because the 550px it gave back was width the words already had too much
            # of. The meanings could have grown, but only by taking that height off the
            # Arabic, which is the wrong way round on the one screen where the Arabic IS the
            # point.
            #
            # So the button floats in the corner instead and the words get the whole height.
            # The lines keep a margin either side as wide as the button, so a long line cannot
            # run under it -- symmetric, so the text stays centred, and affordable because
            # width is the one thing there is plenty of.
            # STOP IS BACK IN THE TOP RIGHT CORNER, since 2.89, floating over the words rather
            # than taking a row. Harry, 13 December 2026: "move the stop button back to top right
            # of screen during azan, I want the words to use as much of display." 2.84 had put
            # it in a centred row of its own across the top, which is a row of height the words
            # then did not have. Only the FIRST line of the call is ever level with it, so only
            # that line keeps clear of the button (see below); every other line has the whole
            # width.
            self.make_stop().setParent(self)
            self.stop_button.raise_()


        body = QtWidgets.QHBoxLayout()
        body.setSpacing(px(32))
        self.drawing = Drawing(adhan.picture(), film=adhan.film())
        if not self.drawing.there:
            self.drawing.hide()
        elif self.companion is None:
            # ONE SCREEN: the muezzin stays here beside the words, as he always did.
            self.drawing.setMinimumWidth(px(220))
            body.addWidget(self.drawing, 2)

        lines = QtWidgets.QVBoxLayout()
        # Tight. Every pixel not spent between the rows is a pixel the words are drawn at, seven
        # times over, and a meaning belongs against the line it translates rather than floating
        # between two of them.
        lines.setSpacing(px(2))
        self.boxes: dict[str, TextBox] = {}
        lang = self.meaning_language()
        # Each line sits in a row of its own so that the ones level with the floating Stop can be
        # held in from either side (keep_clear_of_stop), and the rest have the whole width.
        self.rows: list[tuple] = []
        for key in adhan.shown(recording):
            row = adhan.line(key)
            arabic = TextBox(Fonts.arabic(window.settings.arabic_font),
                             ARABIC_FLOOR, cap, rtl=True, by_word=True, one_line=True)
            arabic.scale = window.s
            arabic.grow = True          # the word being called is drawn 15% bigger (3.26)
            arabic.set_lines([row.get("arabic", "")])
            arabic.setMinimumHeight(px(52))
            self.boxes[key] = arabic

            # No meaning at all when the mat is set to Arabic only -- the call is the one
            # screen where the Arabic is the whole point, and a line of English under each
            # one is exactly what that setting says not to show.
            said = QtWidgets.QLabel(row.get("text", {}).get(lang, "") if lang else "")
            said.setObjectName("callMeaning")
            said.setVisible(bool(lang))
            said.setWordWrap(True)
            said.setAlignment(Qt.AlignmentFlag.AlignCenter)
            said.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang == "ur"
                                    else Qt.LayoutDirection.LeftToRight)
            said.setContentsMargins(0, 0, 0, px(8))     # the gap goes below the pair, not inside it
            for part, share in ((arabic, 3), (said, 0)):
                row_box = QtWidgets.QHBoxLayout()
                row_box.setContentsMargins(0, 0, 0, 0)
                row_box.addWidget(part)
                lines.addLayout(row_box, share)
                self.rows.append((row_box, part))
        if self.companion is not None:
            # A small margin either side, so the words keep a hair clear of the screen's edge.
            # The room for Stop is kept only by the lines level with it (keep_clear_of_stop).
            lines.setContentsMargins(self.win.px(24), 0, self.win.px(24), 0)
        body.addLayout(lines, 5)
        outer.addLayout(body, 1)

        # Nothing along the bottom any more: Stop has gone to the top right, where the thumb
        # is, and the room it leaves goes to the lines of the call.

        self.follow = QtCore.QTimer(self)
        self.follow.setInterval(self.LINE_TICK)
        self.follow.timeout.connect(self.tick)
        if adhan.measured(recording):
            self.follow.start()

    def small_screen_panel(self, prayer: str) -> QtWidgets.QWidget:
        """What the 7" shows while the call is being made: the prayer, then the muezzin.

        The name centred along the top and the picture directly under it, which is the order
        Harry asked for and the order they are read in -- which prayer, then the man calling
        it. Nothing else: no Stop (it is on the big screen, under the hand that would reach
        for it) and no words of the call (they are on the big screen too, at a size that
        wants the room).

        Built here rather than in side.py for the same reason a game's companion is: the
        screen is lent, not handed over, and the thing that knows what to put on it is the
        thing that borrowed it.
        """
        px = self.win.px
        panel = QtWidgets.QWidget()
        panel.setObjectName("callCompanion")
        ground, ink, _soft = call_colours()
        panel.setStyleSheet(f"""
            QWidget#callCompanion {{ background:{ground}; }}
            QWidget#callCompanion QLabel {{ color:{ink}; background:transparent; }}
            QLabel#callCompanionTitle {{ font-size:{px(TITLE_TIMES * 44)}px; font-weight:bold; }}
            QLabel#callCompanionName {{ font-size:{px(NAME_PX)}px; font-weight:bold; }}
        """)
        column = QtWidgets.QVBoxLayout(panel)
        column.setContentsMargins(px(16), px(14), px(16), px(16))
        column.setSpacing(px(10))

        # THE TITLE IS A PICTURE since 3.29: Harry, "i wanto create a set of 5 titles, one for
        # each prayer and for the 3 themes". The calligraphy says which prayer it is in Arabic
        # and the mat's own language says it underneath. Without the picture, the name in
        # large type, as it was.
        art = QtGui.QPixmap(str(title_picture(self.win.assets, prayer)))
        self.title_art = None if art.isNull() else TitleArt(art)
        self.companion_title = None
        self.companion_title_px = 0
        name = self.win.t(f"prayer.{prayer}")
        if self.title_art is not None:
            column.addWidget(self.title_art, 0)
            if getattr(self.win.pack, "lang", "en") != "ar":      # or it says it twice
                under = QtWidgets.QLabel(name)
                under.setObjectName("callCompanionName")
                under.setAlignment(Qt.AlignmentFlag.AlignCenter)
                under.setWordWrap(True)
                column.addWidget(under, 0)
        else:
            said = QtWidgets.QLabel(name)
            said.setObjectName("callCompanionTitle")
            said.setAlignment(Qt.AlignmentFlag.AlignCenter)
            said.setWordWrap(True)
            column.addWidget(said, 0)
            self.companion_title = said
        # Fitted whenever the panel's size is known or changes: the picture to its width, and
        # three times the old type is wider than some names in some languages are allowed.
        self.companion_watch = _Watch(lambda: self.fit_the_companion_title())
        panel.installEventFilter(self.companion_watch)

        self.companion_drawing = Drawing(self.adhan.picture(), film=self.adhan.film())
        if self.companion_drawing.there:
            column.addWidget(self.companion_drawing, 1)
        else:
            self.companion_drawing.hide()
            column.addStretch(1)
        return panel

    def fit_the_companion_title(self) -> None:
        """The prayer's name as large as three times its old size, or smaller where it would
        take more than a third of the small screen or break a word across two lines."""
        label = getattr(self, "companion_title", None)
        panel = getattr(self, "companion", None)
        if panel is None or panel.width() <= 0:
            return
        art = getattr(self, "title_art", None)
        if art is not None:
            width = max(1, panel.width() - self.win.px(32))
            art.setFixedHeight(min(round(width * TITLE_ART[1] / TITLE_ART[0]),
                                   max(1, panel.height() // 4)))
        if label is None:
            return
        text = label.text()
        width = max(1, panel.width() - self.win.px(32))
        allowed = max(1, panel.height() // 3)
        top, floor = self.win.px(TITLE_TIMES * 44), self.win.px(44)
        font = QtGui.QFont(label.font())
        font.setBold(True)
        size = top
        while size > floor:
            font.setPixelSize(size)
            metrics = QtGui.QFontMetrics(font)
            box = metrics.boundingRect(QtCore.QRect(0, 0, width, 10 ** 5),
                                       int(Qt.TextFlag.TextWordWrap), text)
            widest_word = max((metrics.horizontalAdvance(w) for w in text.split()), default=0)
            if box.height() <= allowed and widest_word <= width:
                break
            size -= max(1, self.win.px(2))
        size = max(size, floor)
        if self.companion_title_px != size:
            self.companion_title_px = size
            label.setStyleSheet(f"font-size:{size}px; font-weight:bold;")

    def lend_the_small_screen(self) -> None:
        """Put the companion on the 7" and start its film."""
        if self.companion is None:
            return
        # NOTHING STARTS THE FILM HERE, and that is not an oversight. Drawing starts itself
        # on show and stops itself on hide, which is deliberate and documented where it is
        # written: a film must stop when the widget goes off screen however that happens, not
        # only when a particular button is pressed. Mounting the companion shows it, and
        # handing the screen back hides it.
        #
        # It had an explicit start() and stop() around this until a sabotage run put the lie
        # to them: breaking the start changed nothing anybody could observe, because the
        # widget had already done it. A line that cannot be seen to matter is worse than no
        # line, since the next person to read it believes it is holding something up.
        self.small.show_call(self.companion)

    def give_the_small_screen_back(self) -> None:
        """Hand the 7" back to whatever it was showing, and stop the film with it.

        STOPPING IT MATTERS MORE THAN IT LOOKS. A film left running is a timer waking the Pi
        ten times a second to repaint a widget nobody can see, and this mat calls five times
        a day for months at a stretch -- which is the same reason ui.let_go_of_the_box exists
        at all.
        """
        if self.companion is None:
            return
        self.small.show_idle()

    def meaning_language(self) -> str:
        """The interface language if the call has been translated into it, English if not, and
        "" -- no meaning under the lines -- when the mat is set to Arabic only."""
        from .ui import ARABIC_ONLY
        wanted = getattr(self.win.pack, "lang", "en")
        if wanted == ARABIC_ONLY:
            return ""
        rows = self.adhan.words.get("lines", [])
        have = all(row.get("text", {}).get(wanted) for row in rows) if rows else False
        return wanted if have else "en"

    def tick(self) -> None:
        """Move the red onto the word being called."""
        clock = getattr(self.win.call, "position", None)
        position = clock() if callable(clock) else None
        if position is None:
            return self.clear()
        where = self.adhan.at(self.recording, position)
        for key, box in self.boxes.items():
            if where is not None and where[0] == key and where[1] >= 0:
                box.set_highlight((0, where[1]))
            else:
                box.set_highlight(None)

    def clear(self) -> None:
        for box in self.boxes.values():
            box.set_highlight(None)

    def fit(self) -> None:
        """The WHOLE screen, banner and all (3.19).

        It was "the whole screen but the strip across the top" from 1.69, on Harry's own words:
        "full screen BUT retain the top banner only". On 21 December 2026 he reversed it: "I can
        see some of the top banner peeking out, make it full screen completely." So the call
        covers the window edge to edge. The banner is not needed during it: the call is what the
        mat is doing, and the prayer it is for is on the small screen (or, on a one-screen mat,
        in the title row here).
        """
        parent = self.parentWidget()
        if parent is None:
            return
        self.resize(parent.width(), parent.height())
        self.move(parent.x(), parent.y())

    def make_stop(self) -> QtWidgets.QPushButton:
        """The one thing on this screen to press, built once wherever it ends up living."""
        # UPPER CASE, like UPDATE, which is the button this one is now matched to. Done here
        # rather than in ten packs, so it is upper case in every language that has a case and
        # untouched in the five scripts that have none.
        self.stop_button = QtWidgets.QPushButton(self.win.t("call.stop").upper())
        self.stop_button.setObjectName("callStop")
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_button.clicked.connect(self.accept)
        return self.stop_button

    def put_the_stop_in_the_corner(self) -> None:
        """Top right, a margin in from both edges (2.89; it had a row of its own from 2.84).

        The corner a thumb reaches for, and the one moment anybody wants it is the moment the mat
        has started calling out loud in a quiet house. Floats over the words; only used where the
        words have the screen to themselves. With the muezzin here the button sits in the title
        row as it always did.
        """
        if self.companion is None:
            return
        gap = self.win.px(20)
        self.stop_button.move(self.width() - self.stop_button.width() - gap, gap)
        self.stop_button.raise_()

    def keep_clear_of_stop(self) -> None:
        """Hold in, from both sides, the lines that are level with the floating Stop and no others.

        Symmetrically, so the words stay centred on the screen. Which lines those are depends on
        how tall they come out, which depends on how the meanings wrap, which depends on whether
        they were held in -- so it settles the layout and looks again, a few times at most.
        """
        if self.companion is None or not getattr(self, "rows", None):
            return
        room = self.stop_size().width() + self.win.px(20) + self.win.px(24)
        for _ in range(3):
            self.layout().activate()
            bottom = self.stop_button.y() + self.stop_button.height()
            changed = False
            for row_box, part in self.rows:
                if part.isHidden():
                    continue
                level = part.mapTo(self, QtCore.QPoint(0, 0)).y() < bottom
                want = (room, 0, room, 0) if level else (0, 0, 0, 0)
                now = row_box.contentsMargins()
                if (now.left(), now.top(), now.right(), now.bottom()) != want:
                    row_box.setContentsMargins(*want)
                    changed = True
            if not changed:
                break
        self.layout().activate()

    def stop_size(self) -> QtCore.QSize:
        """Update's rectangle, or the button's own if its word needs more."""
        from .ui import sip_deleted        # here, not at the top: ui imports this module
        own = self.stop_button.sizeHint()
        wide, tall = own.width(), max(self.win.px(110), own.height())
        other = getattr(self.win, "update_button", None)
        if other is not None and not sip_deleted(other):
            wide = max(wide, other.sizeHint().width())
            tall = max(tall, other.sizeHint().height())
        return QtCore.QSize(wide, tall)

    def size_the_stop(self) -> None:
        """Stop is the Update button's rectangle, measured off the real one.

        IT WAS A SQUARE until 2.74, sized against the title beside it -- "Stop is a square, and
        a big one." Harry asked for it to match UPDATE instead, so this reverses that: the
        stylesheet gives it UPDATE's type, padding and 110 floor, and the width is taken from
        the Update button itself when Settings has been built (window.match_the_update_button
        is the same rule the Wi-Fi and Bluetooth Back buttons already follow). Before Settings
        exists it keeps the width its own word asks for, which is the same size in English.
        """
        want = self.stop_size()
        wide, tall = want.width(), want.height()
        # FIXED, not a minimum: the button floats outside any layout, so nothing else would
        # ever give it a size, and a bare QPushButton left to itself comes out 640x480.
        if self.stop_button.size() != QtCore.QSize(wide, tall):
            self.stop_button.setFixedSize(wide, tall)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.size_the_stop()
        self.put_the_stop_in_the_corner()
        self.keep_clear_of_stop()

    def showEvent(self, ev):
        self.fit()
        self.size_the_stop()
        self.put_the_stop_in_the_corner()
        self.keep_clear_of_stop()
        self.drawing.start()
        # The two screens come up together: the words here, the muezzin on the 7in.
        self.lend_the_small_screen()
        super().showEvent(ev)

    def done(self, result):
        self.follow.stop()
        self.drawing.stop()          # nothing to repaint for once the call is over
        self.give_the_small_screen_back()
        super().done(result)
