"""Challenge mode's screens (3.25): what lies over Star Rally's pitch while two mats find each
other, and the grown-ups' box in Settings that switches it on.

The words come from the language packs and the one picture from assets/challenge/; everything
else is drawn by Qt in the theme's own colours.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time

from .qt import QtCore, QtGui, QtWidgets, Qt, Signal
from . import pin as pins
from .render import Fonts
from .theme import mode as theme_mode, palette

#: The pitch's own colours, so a menu reads as part of the game.
GROUND = {"colour": ("#0F2A33", "#FDF8EC"), "night": ("#0F2A33", "#FDF8EC"), "light": ("#FFFFFF", "#000000"),
          "dark": ("#000000", "#FFFFFF")}
GROUND["night"] = GROUND["colour"]
ART = {"colour": "waiting.webp", "night": "waiting.webp", "light": "waiting-mono.webp", "dark": "waiting-mono-white.webp"}
ART["night"] = ART["colour"]
CODE_LENGTH = 6
PIN_LENGTH = 4
PIN_TRIES = 5
PIN_LOCK = 60.0
GROWN_UPS_SIZE = 1.4       # the PIN and switches box in Settings (3.26)


def seal(pin: str) -> str:
    """The PIN as it is kept: salted and hashed, so settings.json does not spell it out."""
    salt = os.urandom(8)
    return salt.hex() + "$" + hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 20000).hex()


#: A file of this name on the SD card, put there from any computer, forgets the grown-ups' PIN
#: when the mat next starts. The PIN keeps a child out of a page; whoever can take the card out
#: is not who it is for.
FORGET = "/boot/firmware/salaah-forget-pin.txt"


def forget_from_the_card(settings, path=FORGET) -> str:
    """Forget the PIN if the card says so, and switch online play off with it, as on a new mat.
    Returns a line for the log, or "". Never stops the mat starting."""
    try:
        when = os.stat(path).st_mtime
    except OSError:
        return ""
    # The app may not be allowed to delete from this part of the card. So it remembers which
    # file it has obeyed, or the same one would throw away the new PIN at every start.
    if when != settings.pin_forgotten:
        pins.forget(settings)
        settings.pin_forgotten = when
        settings.save()
        said = "pin: forgotten, because the card said so"
    else:
        said = ""
    try:
        os.remove(path)
    except OSError:
        pass
    return said


def opens(pin: str, sealed: str) -> bool:
    try:
        salt, want = sealed.split("$", 1)
        got = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 20000).hex()
    except ValueError:
        return False
    return hmac.compare_digest(got, want)


def lettering(win, widget, size: int, bold: bool, ink: str, extra: str = "") -> None:
    """A face and size that can write the widget's words in the mat's language."""
    text = widget.text()
    family = Fonts.arabic("noto") if win.pack.lang == "ur" else Fonts.for_text(text)
    font = QtGui.QFont(family)
    font.setPixelSize(max(8, size))
    font.setBold(bold)
    widget.setFont(font)
    widget.setStyleSheet(f"font-size: {max(8, size)}px; font-weight: {'bold' if bold else 'normal'}; "
                         f"font-family: '{family}'; color: {ink}; {extra}")


def button(text: str, press, name: str = "") -> QtWidgets.QPushButton:
    w = QtWidgets.QPushButton(text)
    w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    w.setObjectName(name)
    w.clicked.connect(lambda _=False: press())
    return w


class Keypad(QtWidgets.QWidget):
    """Digits, a rub-out and OK. Laid left to right in every language, as a telephone is."""

    entered = Signal(str)

    def __init__(self, length: int, ok: str, hidden: bool = False):
        super().__init__()
        self.length, self.hidden = length, hidden
        self.value = ""
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.shown = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.shown)
        grid = QtWidgets.QGridLayout()
        box.addLayout(grid)
        self.keys: dict[str, QtWidgets.QPushButton] = {}
        for i, key in enumerate(("1", "2", "3", "4", "5", "6", "7", "8", "9", "<", "0", "ok")):
            face = {"<": "\u232b", "ok": ok}.get(key, key)
            w = button(face, lambda key=key: self.press(key), "key")
            self.keys[key] = w
            grid.addWidget(w, i // 3, i % 3)
        self.clear()

    def clear(self) -> None:
        self.value = ""
        self.show_value()

    def show_value(self) -> None:
        filled = ["\u25cf"] * len(self.value) if self.hidden else list(self.value)
        self.shown.setText(" ".join(filled + ["_"] * (self.length - len(self.value))))
        self.keys["ok"].setEnabled(len(self.value) == self.length)

    def press(self, key: str) -> None:
        if key == "<":
            self.value = self.value[:-1]
        elif key == "ok":
            if len(self.value) == self.length:
                self.entered.emit(self.value)
            return
        elif len(self.value) < self.length:
            self.value += key
        self.show_value()

    def dress(self, win, px, ink: str, ground: str) -> None:
        lettering(win, self.shown, px(72), True, ink)
        for key, w in self.keys.items():
            lettering(win, w, px(36 if key == "ok" else 48), True, ink,
                      f"background: {ground}; border: {px(3)}px solid {ink}; "
                      f"border-radius: {px(14)}px;")
            w.setFixedSize(px(150), px(100))


class Overlay(QtWidgets.QWidget):
    """One page at a time over the pitch. ``page`` says which; ``buttons`` what can be pressed."""

    def __init__(self, screen):
        super().__init__(screen)
        self.screen = screen
        self.win = screen.win
        self.setObjectName("challengeOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.page = ""
        self.detail = ""
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self.pad: Keypad | None = None
        self.movie = None
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()

    def px(self, n: float) -> int:
        """A size on a 1920x1080 pitch, on this screen."""
        return max(1, round(n * min(self.screen.width() / 1920, self.screen.height() / 1080)))

    def clear(self) -> None:
        if self.movie is not None:
            self.movie.stop()
            self.movie = None
        self.pad = None
        self.buttons = {}
        while self.layout_.count():
            item = self.layout_.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def close_page(self) -> None:
        self.clear()
        self.page = self.detail = ""
        self.hide()
        self.screen.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)

    def show_page(self, page: str, detail: str = "") -> None:
        t, screen = self.win.t, self.screen
        self.clear()
        self.page, self.detail = page, detail
        # The pitch takes fingers for its paddles. With a menu up it must not, or they never
        # arrive at the buttons as presses.
        screen.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, False)
        ground, ink = GROUND[theme_mode()]
        self.setStyleSheet(f"QWidget#challengeOverlay {{ background: {ground}; }}")
        self.setGeometry(screen.rect())
        px = self.px
        self.layout_.setSpacing(px(22))

        def words(text: str, size: int, bold: bool = True):
            w = QtWidgets.QLabel(text, alignment=Qt.AlignmentFlag.AlignCenter)
            w.setWordWrap(True)
            w.setMinimumWidth(px(1200))
            lettering(self.win, w, px(size), bold, ink)
            self.layout_.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
            return w

        def press(key: str, label: str, does, loud: bool = False):
            w = button(label, does)
            face, back = (ground, ink) if loud else (ink, ground)
            lettering(self.win, w, px(44), True, face,
                      f"background: {back}; border: {px(3)}px solid {ink}; "
                      f"border-radius: {px(18)}px; padding: {px(16)}px {px(48)}px;")
            w.setMinimumWidth(px(640))
            self.layout_.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
            self.buttons[key] = w
            return w

        def picture(high: int):
            path = screen.win.assets / "challenge" / ART[theme_mode()]
            if not path.is_file():
                return
            w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            movie = QtGui.QMovie(str(path))
            movie.setScaledSize(QtCore.QSize(px(high * 16 / 9), px(high)))
            w.setMovie(movie)
            w.setFixedSize(px(high * 16 / 9), px(high))
            movie.start()
            self.movie = movie
            self.layout_.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)

        if page == "choose":
            words(t("challenge.title"), 64)
            press("host", t("challenge.make"), screen.make_a_code)
            press("join", t("challenge.enter"), lambda: self.show_page("enter"))
            if self.win.settings.online_find:
                press("find", t("challenge.find"), screen.find_a_player)
            press("back", t("challenge.back"), screen.close_challenge)
        elif page == "leave":              # Close, in the middle of a game (3.39)
            words(t("starrally.stop_playing"), 64)
            press("carry_on", t("starrally.carry_on"), screen.carry_on, loud=True)
            press("exit", t("starrally.back"), screen.leave.emit)
        elif page == "enter":
            words(t("challenge.type"), 48)
            self.pad = Keypad(CODE_LENGTH, t("challenge.ok"))
            self.pad.dress(self.win, px, ink, ground)
            self.pad.entered.connect(screen.join_with)
            self.layout_.addWidget(self.pad, 0, Qt.AlignmentFlag.AlignHCenter)
            press("back", t("challenge.back"), lambda: self.show_page("choose"))
        elif page in ("connecting", "code", "finding"):
            if page == "code":
                words(t("challenge.tell"), 44)
                code = words(detail[:3] + " " + detail[3:], 110)
                code.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            words(t({"connecting": "challenge.connecting", "code": "challenge.waiting",
                     "finding": "challenge.looking"}[page]), 40, False)
            picture(420)
            press("cancel", t("challenge.cancel"), screen.close_challenge)
        elif page == "joined_host":
            words(t("challenge.joined_host"), 64)
            picture(360 if screen.match is not None and screen.match.both_can else 420)
            if screen.match is not None and screen.match.both_can:
                # 3.39: this mat's lantern, then either game. An older mat gets the one it knows.
                press("together", t("challenge.play_together"), screen.play_together, loud=True)
                press("play", t("challenge.play_match"), screen.play_the_friend, loud=True)
            else:
                press("play", t("challenge.play"), screen.play_the_friend, loud=True)
            press("cancel", t("challenge.cancel"), screen.close_challenge)
        elif page == "joined_guest":
            words(t("challenge.joined_guest"), 56)
            picture(420)
            press("cancel", t("challenge.cancel"), screen.close_challenge)
        elif page == "over":
            words(t("challenge." + detail), 56)
            if detail == "nobody":
                press("computer", t("challenge.computer"), screen.play_the_computer, loud=True)
            press("back", t("challenge.back"), screen.close_challenge)
        self.show()
        self.raise_()


class GrownUps(QtWidgets.QDialog):
    """Settings' "Online play": the PIN, then the two switches. With ``manage``, "Manage PIN": the
    PIN, then changing it or turning it off.

    ``page`` is one of new, again, enter, switches; manage, off (are you sure?), gone (it is off);
    forgot (it can be cleared in a day: see pin.py).
    """

    def __init__(self, window, px, clock=time.monotonic, then=None, manage=False, why=""):
        super().__init__(window)
        self.why = why              # with no PIN yet: what it is wanted for, under "Choose a PIN"
        self.manage = manage
        self.then = then            # with this, the right PIN calls it instead of showing the switches
        # 40% BIGGER THAN IT WAS FIRST DRAWN (3.26), everything in it together.
        self.win, self.clock = window, clock
        outer, px = px, lambda n: outer(n * GROWN_UPS_SIZE)
        self.px = px
        self.first = ""
        self.setModal(True)
        self.setObjectName("grownups")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        c = palette()
        self.ground, self.ink = c.paper, c.ink
        self.setStyleSheet(f"QDialog#grownups {{ background: {c.paper}; border: {px(3)}px solid "
                           f"{c.ink}; border-radius: {px(20)}px; }}")
        self.box = QtWidgets.QVBoxLayout(self)
        self.box.setContentsMargins(px(44), px(30), px(44), px(30))
        self.box.setSpacing(px(14))
        self.title = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.said = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        self.said.setWordWrap(True)
        self.pad = Keypad(PIN_LENGTH, window.t("challenge.ok"), hidden=True)
        self.pad.entered.connect(self.pin)
        self.switches: dict[str, QtWidgets.QPushButton] = {}
        for w in (self.title, self.said, self.pad):
            self.box.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        for key in ("online_play", "online_find"):
            w = button("", lambda key=key: self.flip(key))
            self.switches[key] = w
            self.box.addWidget(w)
        # What a page of Manage PIN offers: up to two buttons, and what each does.
        self.choices = [button("", lambda n=n: self.chose(n)) for n in (0, 1)]
        self.offered: tuple = ()
        for w in self.choices:
            self.box.addWidget(w)
        self.done_button = button(window.t("challenge.done"), self.leave)
        self.box.addWidget(self.done_button)
        self.forgot_button = button(window.t("challenge.pin_forgot"), lambda: self.turn_to("forgot"))
        self.box.addWidget(self.forgot_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.page = "enter" if window.settings.parent_pin else "new"
        self.retell()

    # KEPT ON THE WINDOW, NOT THE BOX: closing the box and opening it again used to give five
    # more tries, and four figures do not last long against that.
    @property
    def tries(self) -> int:
        return getattr(self.win, "pin_tries", 0)

    @tries.setter
    def tries(self, n: int) -> None:
        self.win.pin_tries = n

    @property
    def locked_until(self) -> float:
        return getattr(self.win, "pin_locked_until", 0.0)

    @locked_until.setter
    def locked_until(self, when: float) -> None:
        self.win.pin_locked_until = when

    def pin(self, value: str) -> None:
        t = self.win.t
        if self.page == "new":
            self.first, self.page = value, "again"
            self.retell()
        elif self.page == "again":
            if value == self.first:
                self.win.settings.parent_pin = seal(value)
                self.win.keep_the_pin()
                self.win.persist()
                if self.then is not None:               # it was asked for by a page that needs one: on to it
                    self.accept()
                    return self.then()
                self.page = "manage" if self.manage else "switches"
                self.retell(t("challenge.pin_saved") if self.manage else "")
            else:
                self.page = "new"
                self.retell(t("challenge.pin_differ"))
        elif self.page == "enter":
            if self.clock() < self.locked_until:
                self.retell(t("challenge.wait"))
            elif opens(value, self.win.settings.parent_pin):
                self.tries = 0
                kept = self.win.keep_the_pin()          # it is not forgotten after all
                if self.then is not None:
                    self.accept()
                    return self.then()
                self.page = "manage" if self.manage else "switches"
                self.retell(t("challenge.pin_kept") if kept else "")
            else:
                self.tries += 1
                if self.tries >= PIN_TRIES:
                    self.tries, self.locked_until = 0, self.clock() + PIN_LOCK
                self.retell(t("challenge.wait" if self.clock() < self.locked_until
                              else "challenge.pin_wrong"))

    # ---- Manage PIN, and a forgotten one ----
    def turn_to(self, page: str) -> None:
        self.page = page
        self.retell()

    def leave(self) -> None:
        """Back, or Done. From the two questions it goes back to what was asked from."""
        back = {"forgot": "enter", "off": "manage"}.get(self.page)
        self.turn_to(back) if back else self.accept()

    def turn_off(self) -> None:
        pins.forget(self.win.settings)
        self.win.keep_the_pin()
        self.win.persist()
        self.turn_to("gone")

    def clear_it_tomorrow(self) -> None:
        self.win.forget_the_pin()
        self.turn_to("enter")

    def chose(self, n: int) -> None:
        if n < len(self.offered):
            self.offered[n][1]()

    def counting(self) -> str:
        """When a forgotten PIN goes and how to stop it, or "" while nothing is counting."""
        when = self.win.pin_clock.when()
        t = self.win.t
        return f"{t(when[0]).format(time=when[1])} {t('challenge.pin_stop')}" if when else ""

    def flip(self, key: str) -> None:
        if self.page != "switches":
            return
        setattr(self.win.settings, key, not getattr(self.win.settings, key))
        self.win.persist()
        self.retell()

    def retell(self, said: str = "") -> None:
        t, px, ink = self.win.t, self.px, self.ink
        switching = self.page == "switches"
        typing = self.page in ("new", "again", "enter")
        if not said:
            said = {"enter": self.counting(), "forgot": t("challenge.pin_forgot_what"),
                    "off": t("challenge.pin_off_what"),
                    "new": t(self.why) if self.why else t("challenge.pin_what") if self.manage else ""}.get(self.page, "")
            if self.page in ("forgot", "off") and self.win.family.family.children:
                said += " " + t("family.pin_wipes")     # see pin.forget
        self.title.setText(t({"new": "challenge.pin_new", "again": "challenge.pin_again",
                              "enter": "challenge.pin_enter",
                              "switches": "challenge.grownups", "manage": "settings.pin",
                              "off": "challenge.pin_off_sure", "gone": "challenge.pin_is_off",
                              "forgot": "challenge.pin_forgot"}[self.page]))
        self.said.setText(said)
        self.said.setVisible(bool(said))
        self.pad.clear()
        self.pad.setVisible(typing)
        settings = self.win.settings
        for key, label in (("online_play", "challenge.allow"), ("online_find", "challenge.allow_find")):
            w = self.switches[key]
            w.setText(f"{t(label)}: {t('settings.on' if getattr(settings, key) else 'settings.off')}")
            w.setVisible(switching and (key == "online_play" or settings.online_play))
        self.offered = {
            "manage": (("challenge.pin_change", lambda: self.turn_to("new")),
                       ("challenge.pin_off", lambda: self.turn_to("off"))),
            "off": (("challenge.pin_off", self.turn_off),),
            "forgot": (("challenge.pin_clear", self.clear_it_tomorrow),)}.get(self.page, ())
        for n, w in enumerate(self.choices):
            w.setVisible(n < len(self.offered))
            if n < len(self.offered):
                w.setText(t(self.offered[n][0]))
        self.done_button.setText(t("challenge.done") if self.page in ("switches", "manage", "gone")
                                 else t("challenge.back"))
        # NOT ON A MAT WITH ONE SCREEN: what keeps it honest is the 7" saying so all day.
        self.forgot_button.setVisible(self.page == "enter" and self.win.side is not None
                                      and not self.win.settings.pin_clears_at)
        lettering(self.win, self.forgot_button, px(26), False, ink,
                  f"background: transparent; border: none; text-decoration: underline; padding: {px(6)}px;")
        lettering(self.win, self.title, px(36), True, ink)
        lettering(self.win, self.said, px(28), False, ink)
        for w in [*self.switches.values(), *self.choices, self.done_button]:
            lettering(self.win, w, px(30), True, ink,
                      f"background: {self.ground}; border: {px(3)}px solid {ink}; "
                      f"border-radius: {px(12)}px; padding: {px(12)}px {px(34)}px;")
        self.title.setMinimumWidth(px(620))
        self.said.setFixedWidth(px(620))
        # As tall as its words: left to the box, a second line was taken out of the keypad.
        self.said.setMinimumHeight(0)            # or it answers with the height it had before
        self.said.setMaximumHeight(16777215)
        self.said.setFixedHeight(self.said.heightForWidth(px(620)) if said else 0)
        self.pad.dress(self.win, lambda n: px(n * 0.6), ink, self.ground)
        self.box.activate()
        self.adjustSize()
        if self.isVisible():                     # the pages are not all as tall as each other
            self.move(self.win.mapToGlobal(self.win.rect().center()) - self.rect().center())
