"""The small screen of Light the Letters, in the look of the other games: what is asked, a big button to hear it
again, the whole alphabet with the letters that are lit, and the two ways to play."""
from __future__ import annotations

from .qt import QtCore, QtGui, QtWidgets, Qt
from .render import Fonts
from .star_rally_side import Speaker, Tile, colours, face, fit
from .theme import mode as theme_mode


class Board(QtWidgets.QWidget):
    """The twenty-eight letters, from the right as they are read. One that is lit is gold. Touch one to hear it."""
    ACROSS = 7

    def __init__(self, screen):
        super().__init__()
        self.screen = screen
        self.down = None
        self.setMinimumHeight(screen.win.side_px(4 * 68))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def box(self, i: int) -> QtCore.QRectF:
        gap = self.screen.win.side_px(8)
        w, h = (self.width() + gap) / self.ACROSS, (self.height() + gap) / 4
        return QtCore.QRectF(self.width() + gap - (i % self.ACROSS + 1) * w, i // self.ACROSS * h, w - gap, h - gap)

    def which(self, at):
        from .light_letters import LETTERS
        return next((i for i in range(len(LETTERS)) if self.box(i).contains(at)), None)

    def mousePressEvent(self, event):
        from .light_letters import LETTERS
        self.down = self.which(event.position())
        if self.down is not None:
            self.screen.hear(LETTERS[self.down])
        self.update()

    def mouseReleaseEvent(self, _event):
        self.down = None
        self.update()

    def paintEvent(self, _):
        from .light_letters import LETTERS
        c, px, plain = colours(), self.screen.win.side_px, theme_mode() not in ("colour", "night")
        p = QtGui.QPainter(self)
        p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        font = QtGui.QFont(Fonts.families.get("arabic") or Fonts.for_panel(LETTERS[1]))
        font.setPixelSize(100)
        font.setBold(True)
        for i, letter in enumerate(LETTERS):
            box = self.box(i)
            lit = letter in self.screen.game.lit
            back = QtGui.QColor(c["ink"] if plain and lit else "#e9ab3c" if lit else c["box"])
            ink = QtGui.QColor(c["bg"] if plain and lit else "#2c1a08" if lit else c["ink"])
            if i == self.down:
                back = back.darker(115)
            p.setPen(QtGui.QPen(QtGui.QColor(c["line"]), px(2)))
            p.setBrush(back)
            p.drawRoundedRect(box, px(12), px(12))
            path = QtGui.QPainterPath()
            path.addText(0, 0, font, letter)
            r = path.boundingRect()
            k = min(.46 * box.height() / 46, .66 * box.width() / max(1, r.width()), .70 * box.height() / max(1, r.height()))
            p.save()
            p.translate(box.center())
            p.scale(k, k)
            p.translate(-r.center())
            p.fillPath(path, ink)
            p.restore()
        p.end()


class Panel(QtWidgets.QWidget):
    def __init__(self, screen):
        super().__init__()
        self.screen, self.win = screen, screen.win
        self.setObjectName("lightLettersCompanion")
        side = self.win.side_px
        whole = QtWidgets.QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        self.bar = QtWidgets.QWidget()
        self.bar.setObjectName("lightLettersBar")
        self.bar.setFixedHeight(side(96))
        top = QtWidgets.QHBoxLayout(self.bar)
        top.setContentsMargins(side(18), 0, 0, 0)
        top.setSpacing(0)
        self.title = self.label("gameTitle", False)
        self.speaker = Speaker(self.win)
        self.speaker.clicked.connect(lambda _=False: self.retell())
        top.addSpacing(side(78))
        top.addWidget(self.title, 1)
        top.addWidget(self.speaker)
        whole.addWidget(self.bar)
        inside = QtWidgets.QVBoxLayout()
        inside.setContentsMargins(side(26), side(10), side(26), side(18))
        inside.setSpacing(side(10))
        whole.addLayout(inside, 1)
        self.question = self.label("gameStatus")
        self.name_shown = self.label("lettersName", False)
        self.name_shown.setFixedHeight(side(100))
        self.status = self.label("gameStatus")
        self.status.setFixedHeight(side(60))
        for w in (self.question, self.name_shown, self.status):
            inside.addWidget(w)
        self.again_button = Tile(self.win, "go", 84, 36, screen.say_again)
        inside.addWidget(self.again_button)
        self.board = Board(screen)
        inside.addWidget(self.board, 1)
        from .light_letters import FIND, HOW_MANY, LEARN
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(side(12))
        self.learn_button = Tile(self.win, "box", 74, 28, lambda: screen.choose_mode(LEARN))
        self.find_button = Tile(self.win, "box", 74, 28, lambda: screen.choose_mode(FIND))
        row.addWidget(self.learn_button, 1)
        row.addWidget(self.find_button, 1)
        inside.addLayout(row)
        self.many_row = QtWidgets.QWidget()
        many = QtWidgets.QHBoxLayout(self.many_row)
        many.setContentsMargins(0, 0, 0, 0)
        many.setSpacing(side(12))
        self.many_words = self.label("gameStatus")
        many.addWidget(self.many_words, 5)
        self.many_buttons = [Tile(self.win, "box", 66, 34, lambda n=n: screen.choose_many(n)) for n in range(len(HOW_MANY))]
        for w in self.many_buttons:
            many.addWidget(w, 2)
        keep = self.many_row.sizePolicy()
        keep.setRetainSizeWhenHidden(True)        # so that the alphabet does not change size
        self.many_row.setSizePolicy(keep)
        inside.addWidget(self.many_row)
        foot = QtWidgets.QHBoxLayout()
        foot.setSpacing(side(12))
        self.new_button = Tile(self.win, "go", 74, 28, screen.start_again)
        self.exit_button = Tile(self.win, "leave", 74, 28, screen.leave.emit)
        foot.addWidget(self.new_button, 1)
        foot.addWidget(self.exit_button, 1)
        inside.addLayout(foot)

    @staticmethod
    def label(name: str, wrap: bool = True):
        w = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        w.setObjectName(name)
        w.setWordWrap(wrap)
        w.setMinimumWidth(1)
        return w

    def dress(self, w, words: str, size: int, tone: str, bold: bool = True, wide: int = 0) -> None:
        w.setText(words)
        px = self.win.side_px
        font = fit(self.win, words, px(size), px(wide), bold) if wide else face(self.win, words, px(size), bold)
        w.setFont(font)
        w.setStyleSheet(f"color: {colours()[tone]}; background: transparent; border: none; font-size: {font.pixelSize()}px; "
                        f"font-weight: {600 if bold else 500}; font-family: '{font.family()}';")

    def retell(self) -> None:
        from .light_letters import CATCHES, FIND, HOW_MANY
        t, s, game = self.win.t, self.screen, self.screen.game
        finding = game.mode == FIND
        shown = "" if game.finished else game.target if finding and s.said != "right" else s.named
        self.dress(self.title, t("lightletters.title"), 40, "barink", wide=390)
        self.dress(self.question, t("lightletters.all_lit" if game.finished else "lightletters.question" if finding else "lightletters.touch"),
                   30, "accent")
        self.dress(self.name_shown, s.letter_name(shown), 84, "ink", wide=540)
        if game.finished:
            line = ""
        elif not self.win.effects.allowed:
            line = t("lightletters.quiet")
        elif s.said == "wrong":
            line = t("lightletters.wrong", name=s.letter_name(s.named)) if s.named != game.target else ""
        elif game.big:
            line = t("lightletters.boss", at=str(game.catches), of=str(CATCHES))
        elif s.said == "right":
            line = t("lightletters.right")
        else:
            line = t("lightletters.instruction") if finding else ""
        self.dress(self.status, line, 25, "ink", False)
        self.again_button.say(t("lightletters.again"))
        plain = theme_mode() not in ("colour", "night")
        chosen = lambda words, on: f"\u2022 {words} \u2022" if plain and on else words      # these have no blue one
        self.learn_button.say(chosen(t("lightletters.learn"), not finding))
        self.find_button.say(chosen(t("lightletters.find"), finding))
        self.many_row.setVisible(finding)
        self.dress(self.many_words, t("lightletters.lanterns"), 25, "accent")
        for n, w in enumerate(self.many_buttons):
            w.say(chosen(str(HOW_MANY[n]), n == game.many))
            w.kind = "match" if n == game.many else "box"
            w.update()
        for w, on in ((self.find_button, finding), (self.learn_button, not finding)):
            w.kind = "match" if on else "box"
            w.update()
        self.new_button.say(t("praise.new_game"))
        self.exit_button.say(t("starrally.back"))
        self.board.update()

    def follow_theme(self) -> None:
        c, side, plain = colours(), self.win.side_px, theme_mode() not in ("colour", "night")
        under = f"border-bottom: {side(3)}px solid {c['line']};" if plain else ""
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#lightLettersCompanion {{ background: {c['bg']}; }} QWidget#lightLettersBar {{ background: {c['bar']}; {under} }}")
        self.retell()
