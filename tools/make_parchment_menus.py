#!/usr/bin/env python3
"""Cut the coloured menu films so the parchment shows between the tiles (3.09).

The five coloured menus were drawn on black: black between the tiles, black cards, white frames.
On the parchment the black BETWEEN the tiles must go; the cards stay black (Harry's tile art is
drawn for black) and the white frame becomes the gold-brown #986C28.

    python3 tools/make_parchment_menus.py [--only knowledge-menu] [--quality 88]

Writes assets/<menu>/menu-parchment.webp beside menu-colour.gif, animated WebP with alpha, the
same frames and timing. Per frame:
  * the cards are cut from the touch boxes in menu.json (rounded corners); outside them is ground
    -> transparent
  * the white frame becomes gold-brown, its soft edge turned into alpha so there is no fringe
  * everything else (card interiors, the animated art) is untouched
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence
from scipy import ndimage as ndi

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MENUS = ("knowledge-menu", "duas-menu", "hadith-menu", "children", "knowledge")
GOLD = np.array([0x98, 0x6C, 0x28], np.float32)
RADIUS = 34               # the corner radius of a card, measured off the drawing
GROW = 0                  # the card is cut this much outside the touch box, for a pulsing frame
RING_IN, RING_OUT = 16, 8 # how far in from the card's edge the frame can reach, and how far out


THICK = 9                 # the frame's width, measured off the drawing


def card_masks(boxes: dict, size: tuple) -> tuple[np.ndarray, np.ndarray]:
    """(the cards, the frames) as 0..1 antialiased masks over a whole menu sheet.

    The cards are cut from the touch boxes in menu.json, which were measured off the drawing and
    sit exactly on the frames' outer edge. An earlier version found the ground by flooding the
    black from the picture's edge; Harry's frames are not all closed -- a few have a notch at a
    corner -- so the flood ran in and emptied the cards. The boxes cannot leak, and the frame is
    drawn again from them in gold-brown, which also closes those notches.
    """
    from PIL import ImageDraw
    k = 3
    w, h = size
    outer = Image.new("L", (w * k, h * k), 0)
    inner = Image.new("L", (w * k, h * k), 0)
    do, di = ImageDraw.Draw(outer), ImageDraw.Draw(inner)
    for left, top, right, bottom in boxes.values():
        do.rounded_rectangle((left * k, top * k, (right + 1) * k - 1, (bottom + 1) * k - 1),
                             radius=RADIUS * k, fill=255)
        di.rounded_rectangle(((left + THICK) * k, (top + THICK) * k, (right + 1 - THICK) * k - 1,
                              (bottom + 1 - THICK) * k - 1), radius=(RADIUS - THICK) * k, fill=255)
    o = np.asarray(outer.resize((w, h), Image.LANCZOS), np.float32) / 255.0
    i = np.asarray(inner.resize((w, h), Image.LANCZOS), np.float32) / 255.0
    return o, np.clip(o - i, 0, 1)


def cut(rgb: np.ndarray, masks: tuple) -> np.ndarray:
    card, frame = masks
    h, w, _ = rgb.shape
    inside = card > 0.5
    lum = rgb.max(axis=2).astype(np.float32) / 255.0
    band = ndi.binary_dilation(inside, iterations=RING_OUT) & ~ndi.binary_erosion(inside, iterations=RING_IN)
    out = np.empty((h, w, 4), np.uint8)
    out[..., :3] = rgb
    # the original frame (it pulses on a few tiles): from white to gold-brown by how lit each pixel
    # is, so its edges blend into the black card instead of leaving a white fringe
    lit = band & (lum > 0.02)
    out[..., :3][lit] = (GOLD[None, :] * lum[lit][:, None]).astype(np.uint8)
    # then the frame drawn from the boxes over it, which is what closes a notch
    rgb2 = out[..., :3].astype(np.float32)
    out[..., :3] = (rgb2 * (1 - frame[..., None]) + GOLD[None, None, :] * frame[..., None]).astype(np.uint8)
    alpha = card.copy()
    # a frame that pulses past the card: its coverage becomes alpha, so it fades out on the
    # parchment rather than ending in a hard edge
    over = lit & ~inside
    out[..., :3][over] = GOLD.astype(np.uint8)
    alpha[over] = np.maximum(alpha[over], np.clip(lum[over] * 1.1, 0, 1))
    out[..., 3] = np.round(alpha * 255).astype(np.uint8)
    out[..., :3][out[..., 3] == 0] = 0
    return out


def convert(menu: str, quality: int) -> Path:
    src = ASSETS / menu / "menu-colour.gif"
    dst = ASSETS / menu / "menu-parchment.webp"
    im = Image.open(src)
    spec = json.loads((ASSETS / menu / "menu.json").read_text(encoding="utf-8"))
    boxes = spec.get("boxes") or spec.get("tiles")
    masks = card_masks(boxes, im.size)
    frames, durations = [], []
    for fr in ImageSequence.Iterator(im):
        durations.append(fr.info.get("duration", 80))
        frames.append(Image.fromarray(cut(np.array(fr.convert("RGB")), masks), "RGBA"))
    frames[0].save(dst, format="WEBP", save_all=True, append_images=frames[1:], duration=durations,
                   loop=0, quality=quality, method=4, lossless=False, exact=True)
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--quality", type=int, default=88)
    a = ap.parse_args()
    for m in ([a.only] if a.only else MENUS):
        d = convert(m, a.quality)
        print(f"{d.relative_to(ASSETS)}  {d.stat().st_size/1e6:.2f} MB")
