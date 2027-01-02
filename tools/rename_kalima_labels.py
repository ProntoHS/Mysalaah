"""Run once (January 2027): "Tayyabah" and "Shahadat" on the picture of the six kalima become "Tayyibah" and "Shahadah", as on
their pages, where the label is in Latin letters. The line under each name is left as it was. The files keep their names.

    python3 tools/rename_kalima_labels.py assets/content/topics/kalima/menu/labels Inter-Bold.otf
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

folder, face = Path(sys.argv[1]), sys.argv[2]
for stem, was, now in (("tayyabah", "Tayyabah", "Tayyibah"), ("shahadat", "Shahadat", "Shahadah")):
    for lang in ("en", "es", "fr", "pt"):
        path = folder / f"{stem}.{lang}.png"
        dots = np.asarray(Image.open(path).convert("RGBA")).copy()
        rows = np.where(dots[..., 3].max(1) > 8)[0]
        first = np.split(rows, np.where(np.diff(rows) > 1)[0] + 1)[0]
        top, foot = first[0], first[-1]
        seen = dots[top:foot + 1]
        across = np.where(seen[..., 3].max(0) > 8)[0]
        ink = tuple(int(v) for v in np.median(seen[seen[..., 3] > 250][:, :3], axis=0))
        # the size at which the old word is as wide as it is on the label
        size = min(range(16, 48), key=lambda s: abs(ImageFont.truetype(face, s).getbbox(was)[2] - ImageFont.truetype(face, s).getbbox(was)[0]
                                                    - (across[-1] - across[0] + 1)))
        font = ImageFont.truetype(face, size)
        left, up, right, _ = font.getbbox(now)
        dots[top:foot + 1] = 0
        out = Image.fromarray(dots)
        layer = Image.new("L", out.size, 0)
        ImageDraw.Draw(layer).text(((out.width - (right - left)) / 2 - left, top - font.getbbox(was)[1]), now, fill=255, font=font)
        out.paste(Image.new("RGBA", out.size, ink + (255,)), (0, 0), layer)
        out.save(path)
        print(path.name, size)
