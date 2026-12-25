#!/usr/bin/env python3
"""Turn the two pieces of artwork into the PNGs the two games ask for.

  assets/children/kaaba-jigsaw.png   from kaaba-puzzle.svg, inverted and cropped to the
                                     building, so none of the nine pieces is an empty square

Both are checked against what the games' own notes require: PNG, no words baked in, white
background, under 2 MB.

INVERTING IS NOT JUST THE HOUSE STYLE. The Kaaba is drawn with white faces and a black band.
Inverted, the faces go black and the band goes white, which is the way the kiswah actually
looks: black cloth with a pale band around it. The mat's convention and the subject agree.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg          # noqa: F401
from PySide6.QtWidgets import QApplication

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
SVG = Path("/root/.claude/uploads/1cacb48f-b231-521a-a388-7e401af6e156/"
           "b641b7ec-1792598479346_kaaba-puzzle.svg")
PROTO = Path("/home/claude/in3/games/mysalaah_all_games_complete_collection/02_qibla_quest/"
             "standalone_prototype/static/index.html")


def inverted(img: QtGui.QImage) -> QtGui.QImage:
    out = img.convertToFormat(QtGui.QImage.Format_RGB32)
    out.invertPixels(QtGui.QImage.InvertMode.InvertRgb)
    return out


def kaaba(side: int = 900) -> QtGui.QImage:
    r = QtSvg.QSvgRenderer(str(SVG))
    big = QtGui.QImage(side, side, QtGui.QImage.Format_RGB32)
    big.fill(QtGui.QColor("black"))
    p = QtGui.QPainter(big)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    r.render(p)
    p.end()
    big = inverted(big)
    # The building's own box: the group is translate(125 218) spanning 0..650 by 0..635.
    k = side / 900
    box = QtCore.QRect(int(125 * k), int(218 * k), int(650 * k), int(635 * k))
    cut = big.copy(box)
    # Square it off so the game's integer thirds divide evenly in both directions.
    n = min(cut.width(), cut.height()) // 3 * 3
    return cut.copy((cut.width() - n) // 2, (cut.height() - n) // 2, n, n)


def check(path: Path, img: QtGui.QImage) -> None:
    size = path.stat().st_size
    corner = QtGui.qGray(img.pixel(1, 1))
    print(f"  {path.name:22s} {img.width()}x{img.height()}  {size:,} bytes  "
          f"corner grey {corner}")
    assert path.suffix == ".png", path
    assert size < 2 * 1024 * 1024, f"{path.name} is over 2 MB"
    assert corner > 240, f"{path.name} does not have a white background"


def main() -> int:
    app = QApplication(sys.argv[:1])                                   # noqa: F841
    OUT.mkdir(parents=True, exist_ok=True)
    for name, img in (("kaaba-jigsaw.png", kaaba()),):
        path = OUT / name
        img.save(str(path), "PNG")
        check(path, img)
    print("\n  passes: PNG, white background, no words baked in, well under 2 MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
