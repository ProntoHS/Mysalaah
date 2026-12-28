"""The small things that move on a special day's home page: steam, a flame, stars, clouds, the river, balloons (3.49).

Harry's pictures are stills. What moves was lifted off them, and is drawn over them here: a picture is painted once and
kept, and only the few places in it where something moves are painted again (see [places]). Everything is slow and small.
Nothing here makes a sound, asks for anything, or means anything: a page without it says exactly the same.

assets/special-days/life/life.json says what is in each picture. All of it is in the picture's own points, 1920 x 1080.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .qt import QtCore, QtGui, Qt

EVERY = 90                      # milliseconds from one drawing to the next: eleven a second
TURN = 2 * math.pi


def wave(t: float, seconds: float, start: float = 0.0) -> float:
    return math.sin(TURN * t / seconds + start)


def flicker(t: float, beat: float = 1.0) -> float:
    """0 to 1, the way a small flame does it: never twice the same, never sudden."""
    t *= beat
    return .5 + .22 * wave(t, 1.9) + .16 * wave(t, .83, 1.0) + .12 * wave(t, 3.7, 2.0)


class Life:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        try:
            self.scenes = json.loads((self.folder / "life.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.scenes = {}                     # the pictures are whole without it
        self.scene, self.things, self._art = "", [], {}

    def show(self, scene: str) -> None:
        if scene == self.scene:
            return
        self.scene, self.things, self._art = scene, self.scenes.get(scene, []), {}
        for thing in self.things:
            name = thing.get("sprite")
            if name and name not in self._art:
                self._art[name] = QtGui.QPixmap(str(self.folder / f"{name}.webp"))
        self.things = [q for q in self.things if "sprite" not in q or not self._art[q["sprite"]].isNull()]

    # ---- where ----
    def places(self, t: float) -> list[QtCore.QRectF]:
        """Every place in the picture that is not as it was: what has to be painted again."""
        out = []
        for q in self.things:
            out += getattr(self, "_where_" + q["kind"])(q, t)
        return out

    def _where_stars(self, q, t):
        return [QtCore.QRectF(x - 13, y - 13, 26, 26) for x, y, _ in q["at"]]

    def _where_glow(self, q, t):
        (x, y), (rx, ry) = q["at"], q["r"]
        return [QtCore.QRectF(x - rx, y - ry, 2 * rx, 2 * ry)]

    def _where_flame(self, q, t):
        art, s, (x, y) = self._art[q["sprite"]], q["size"], q["at"]
        w, h = art.width() * s * 1.5, art.height() * s * 1.25
        return [QtCore.QRectF(x - w / 2, y - h, w, h + 8)]

    def _where_steam(self, q, t):
        (x, y), (w, h), s = q["at"], q["cell"], q["size"]
        return [QtCore.QRectF(x, y, w * s, h * s)]

    def _where_cloud(self, q, t):
        art, (x, y), swing = self._art[q["sprite"]], q["at"], q["swing"]
        return [QtCore.QRectF(x - swing - 1, y - 1, art.width() + 2 * swing + 2, art.height() + 2)]

    def _where_glints(self, q, t):
        return [QtCore.QRectF(x - n / 2 - 7, y - 4, n + 14, 8) for x, y, n, *_ in q["at"]]

    def _where_balloon(self, q, t):
        art, (x, y), tie, knot = self._art[q["sprite"]], q["at"], q["tie"], q["knot"]
        left, right = min(tie[0], knot[0]) - 24, max(tie[0], knot[0]) + 24
        return [QtCore.QRectF(x - 16, y - 12, art.width() + 32, art.height() + 24),
                QtCore.QRectF(left, knot[1] - 12, right - left, tie[1] - knot[1] + 16)]

    def _where_birds(self, q, t):
        # where they were a moment ago as well: they are the only thing here that travels
        out = []
        for when in (t, t - EVERY / 1000 * 1.0, t - EVERY / 1000 * 3):
            at = self._birds(q, when)
            if at:
                xs, ys = [b[0] for b in at], [b[1] for b in at]
                out.append(QtCore.QRectF(min(xs) - 22, min(ys) - 18, max(xs) - min(xs) + 44, max(ys) - min(ys) + 36))
        return out

    # ---- what ----
    def paint(self, p: QtGui.QPainter, t: float) -> None:
        """[p] is in the picture's own points."""
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        for q in self.things:
            p.save()
            getattr(self, "_draw_" + q["kind"])(p, q, t)
            p.restore()

    def _round(self, colour: str, w: int, h: int) -> QtGui.QPixmap:
        """A soft round light, kept: a gradient is dear to draw eleven times a second."""
        key = f"{colour} {w} {h}"
        if key not in self._art:
            art = QtGui.QPixmap(w, h)
            art.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(art)
            p.scale(w / 100, h / 100)
            light, c = QtGui.QRadialGradient(50, 50, 50), QtGui.QColor(colour)
            for at, alpha in ((0, 255), (.18, 200), (.45, 80), (.75, 16), (1, 0)):
                light.setColorAt(at, QtGui.QColor(c.red(), c.green(), c.blue(), alpha))
            p.fillRect(QtCore.QRectF(0, 0, 100, 100), light)
            p.end()
            self._art[key] = art
        return self._art[key]

    def _draw_stars(self, p, q, t):
        art = self._round("#eaf4ff", 24, 24)
        for n, (x, y, size) in enumerate(q["at"]):
            p.setOpacity(.10 + .62 * max(0.0, wave(t, 4.1 + 1.7 * (n % 5), 2.4 * n)) ** 2)
            r = 7 + 5 * size
            p.drawPixmap(QtCore.QRectF(x - r, y - r, 2 * r, 2 * r).intersected(QtCore.QRectF(x - 13, y - 13, 26, 26)), art,
                         QtCore.QRectF(art.rect()))

    def _draw_glow(self, p, q, t):
        (x, y), (rx, ry) = q["at"], q["r"]
        p.setOpacity(q["low"] + (q["high"] - q["low"]) * flicker(t, q["beat"]))
        p.drawPixmap(QtCore.QPointF(x - rx, y - ry), self._round(q["colour"], round(2 * rx), round(2 * ry)))

    def _draw_flame(self, p, q, t):
        art, s = self._art[q["sprite"]], q["size"]
        p.translate(*q["at"])
        p.shear(.10 * wave(t, 2.3) + .05 * wave(t, .91, 1), 0)
        p.scale(s * (1 + .03 * wave(t, 1.1)), s * (.95 + .13 * flicker(t, 1.6)))
        p.drawPixmap(QtCore.QPointF(-art.width() / 2, -art.height() + 5), art)

    def _draw_steam(self, p, q, t):
        w, h = q["cell"]
        n = int(t * 1000 / EVERY) % q["frames"]
        p.setOpacity(q["most"])
        p.translate(*q["at"])
        p.scale(q["size"], q["size"])
        p.drawPixmap(QtCore.QRectF(0, 0, w, h), self._art[q["sprite"]],
                     QtCore.QRectF(n % q["across"] * w, n // q["across"] * h, w, h))

    def _draw_cloud(self, p, q, t):
        x, y = q["at"]
        p.drawPixmap(QtCore.QPointF(x + q["swing"] * wave(t, q["beat"]), y), self._art[q["sprite"]])

    def _draw_glints(self, p, q, t):
        colour = QtGui.QColor(q["colour"])
        for x, y, n, start, seconds in q["at"]:
            far = (t / seconds + start) % 1                    # down the river, and gone before it starts again
            colour.setAlphaF(q["most"] * math.sin(math.pi * far) ** 2)
            p.setPen(QtGui.QPen(colour, 1.1 + n / 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            line = QtGui.QPainterPath(QtCore.QPointF(x - n / 2 + 8 * far - 4, y))
            line.quadTo(x + 8 * far - 4, y - n * .07, x + n / 2 + 8 * far - 4, y + n * .03)
            p.drawPath(line)

    def _draw_balloon(self, p, q, t):
        art, (x, y), (kx, ky), (tx, ty) = self._art[q["sprite"]], q["at"], q["knot"], q["tie"]
        start = q["phase"]
        dx = 8.5 * wave(t, 7.4, start) + 2.5 * wave(t, 3.9, start * 2)
        dy = 3.0 * wave(t, 5.3, start + 1)
        lean = .16 * dx                                        # degrees, about its own middle
        cx, cy = x + art.width() / 2, y + art.height() / 2
        turn = QtGui.QTransform()
        turn.translate(cx + dx, cy + dy)
        turn.rotate(lean)
        end = turn.map(QtCore.QPointF(kx - cx, ky - cy))
        line = QtGui.QPainterPath(end)
        line.cubicTo(end.x() + q["bow"], end.y() + (ty - ky) * .35, tx + q["bow"] * 1.6 - dx * .5, ty - (ty - ky) * .3, tx, ty)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for colour, width in ((q["shade"], 2.3), (q["string"], 1.3)):
            p.setPen(QtGui.QPen(QtGui.QColor(colour), width))
            p.drawPath(line)
        p.setTransform(turn, True)
        p.drawPixmap(QtCore.QPointF(-art.width() / 2, -art.height() / 2), art)

    @staticmethod
    def _birds(q, t):
        """Five of them, over the far side of the town, and then the sky to itself for a while. [(x, y, wing)]."""
        across, quiet = 52.0, 38.0
        far = (t + 30) % (across + quiet) / across
        if not 0 <= far <= 1:
            return []
        y0, y1 = q["y"]
        out = []
        for n, (dx, dy) in enumerate(((0, 0), (-34, 15), (-62, -9), (-88, 22), (-116, 4))):
            x = -30 + (1920 + 180) * far + dx
            y = y0 + (y1 - y0) * far + dy + 5 * wave(t, 6.1, n) - 16 * math.sin(math.pi * far)
            glide = max(0.0, wave(t, 5.0, n * 1.3))            # some of the time they only glide
            out.append((x, y, wave(t, .62, n * 1.7) * (1 - .8 * glide)))
        return out

    def _draw_birds(self, p, q, t):
        p.setPen(QtGui.QPen(QtGui.QColor(q["ink"]), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        s = q["size"]
        for x, y, wing in self._birds(q, t):
            up = 5.5 * wing + 2
            for side in (-1, 1):
                line = QtGui.QPainterPath(QtCore.QPointF(x, y))
                line.quadTo(x + side * 5 * s, y - up - 2.5, x + side * 11 * s, y - up * .55 + 1)
                p.drawPath(line)
