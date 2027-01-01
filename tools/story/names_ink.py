"""Which dots of the long picture of the 99 names are lettering, so that Story mode can turn it red as it is said.

    python3 tools/story/names_ink.py

Run on a computer, never on the mat, and again whenever 99-names.png is drawn anew. It reads the picture and tiles.json and
writes ink.png beside them: as large as the picture, white where there is ink and black where there is not. The saying at the
top, and in every tile the Arabic and the meaning; not the number, and not the coloured label. The night picture is the same
drawing, so it serves for both. It prints where each word of the saying stands, for story.json.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[2] / "assets" / "content" / "topics" / "names"
INK = np.array([0x21, 0x44, 0x3D], float)
LINES = ((52, 160), (160, 232), (232, 305))         # the three lines of the saying, from top to bottom
LABEL = 126, 174                                    # from where to where the coloured label is, in every tile
SPACE = 9                                           # dots between two words at least; between two letters there are fewer


def ink(part):
    """0 on the paper, 1 in the lettering. The paper is whatever is pale round it."""
    paper = np.percentile(part.reshape(-1, 3), 90, axis=0)
    way = paper - INK
    return np.clip(((paper - part) @ way) / (way @ way) * 1.12 - .06, 0, 1)


def main():
    picture = np.asarray(Image.open(HERE / "99-names.png").convert("RGB"), float)
    grid, mask = json.loads((HERE / "tiles.json").read_text(encoding="utf-8"))["all"], np.zeros(picture.shape[:2])
    words = []
    for top, bottom in LINES:
        part = ink(picture[top:bottom, 300:1760])
        part[part < .25] = 0                        # the clouds in the paper
        mask[top:bottom, 300:1760] = part
        there, start, gap = (part > .5).any(axis=0), None, 99
        for x, dark in enumerate([*there, *[False] * 60]):
            if dark:
                start, gap = (x if start is None else start), 0
            elif start is not None:
                gap += 1
                if gap > SPACE:
                    words.append([300 + start - 3, top, x - gap + 1 - start + 6, bottom - top])
                    start = None
    n = 0
    for y, high in grid["rows"]:
        for x, wide in grid["cols"]:
            n += 1
            if n > 99:
                break
            tile = picture[y:y + high, x:x + wide]
            mask_tile = np.zeros((high, wide))
            first, last = LABEL
            part = ink(tile)
            mask_tile[12:first, 58:-12] = part[12:first, 58:-12]
            mask_tile[last:-12, 12:-12] = part[last:-12, 12:-12]
            mask_tile[mask_tile < .12] = 0
            mask[y:y + high, x:x + wide] = mask_tile
    Image.fromarray((mask * 255).round().astype(np.uint8)).save(HERE / "ink.png", optimize=True)
    print(len(words), json.dumps(words))


if __name__ == "__main__":
    main()
