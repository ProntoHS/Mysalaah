#!/usr/bin/env python3
"""Prepares the turning globe (3.00) and works out where things are on it.

    python3 tools/build_globe.py "earth turn kaaba.mp4"

Needs ffmpeg, OpenCV, NumPy and SciPy.

Harry's 3.00 globe is a 12 second, 360 frame, 1080x1080 film of the earth turning once, with the
Kaaba drawn on it as a badge. This tool

  1. measures it -- the outline of the globe (a circle), and the badge, tracked on the frames
     where it is well in view, fitted to a sphere for the tilt and the longitude facing us;
  2. cuts every third frame (so 120 frames and exactly 3 degrees each), crops so the globe has the
     same size and place in the picture as the one it replaces (radius 0.414, centred), makes
     everything outside the globe transparent so it sits on any theme, and writes globe.gif
     and globe.json into assets/world.

The earth turns east, so a place drifts to the RIGHT as it turns and per_frame is negative.
The older film turned the other way.
"""
from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "world"
MECCA = (21.4225, 39.8262)
SIDE = 600          # what the globe ships at
STEP = 3            # every third frame of the film


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def measure(source: Path, work: Path) -> dict:
    frames = work / "full"
    frames.mkdir()
    ffmpeg("-i", source, "-vf", "scale=720:720", frames / "%03d.png")
    files = sorted(glob.glob(str(frames / "*.png")))
    first = cv2.imread(files[0])
    hsv = cv2.cvtColor(first, cv2.COLOR_BGR2HSV)
    contours, _ = cv2.findContours((hsv[..., 1] > 60).astype(np.uint8), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_NONE)
    (cx, cy), radius = cv2.minEnclosingCircle(max(contours, key=cv2.contourArea))

    # The badge on frame 0 is the template; it is a white disc, so mask it to its own ellipse.
    h, w = 39, 26
    x, y = 572 - w // 2, 302 - h // 2            # where it is on frame 0 at 720px
    template = first[y:y + h, x:x + w].copy()
    mask = np.zeros((h, w), np.uint8)
    cv2.ellipse(mask, (w // 2, h // 2), (w // 2 - 3, h // 2 - 3), 0, 0, 360, 255, -1)
    seen = []
    for i, name in enumerate(files):
        shot = cv2.imread(name)
        score = cv2.matchTemplate(shot, template, cv2.TM_CCOEFF_NORMED, mask=cv2.merge([mask] * 3))
        _, best, _, at = cv2.minMaxLoc(np.nan_to_num(score))
        if best > 0.8:                           # only where the match is certain
            seen.append((i, at[0] + w / 2, at[1] + h / 2))
    obs = np.array(seen, float)
    f = np.where(obs[:, 0] > 180, obs[:, 0] - 360, obs[:, 0])     # the loop wraps
    lat, lon = np.radians(MECCA[0]), np.radians(MECCA[1])

    def residual(p):
        tilt, start = p
        gap = lon - (start - np.radians(1) * f)                    # one degree a frame
        px = cx + radius * np.cos(lat) * np.sin(gap)
        py = cy - radius * (np.cos(tilt) * np.sin(lat) - np.sin(tilt) * np.cos(lat) * np.cos(gap))
        return np.concatenate([px - obs[:, 1], py - obs[:, 2]])

    fit = least_squares(residual, [0.39, -0.49])
    res = residual(fit.x)
    rms = float(np.sqrt((res ** 2).mean()))
    print(f"circle ({cx:.1f}, {cy:.1f}) r {radius:.1f};  tilt {np.degrees(fit.x[0]):.2f}  "
          f"start {np.degrees(fit.x[1]):.2f};  {len(obs)} frames, rms {rms:.2f}px")
    if rms > 2:
        raise SystemExit("the badge does not move like a point on a turning sphere")
    return {"cx": cx / 720, "cy": cy / 720, "r": radius / 720,
            "tilt": float(np.degrees(fit.x[0])), "start": float(np.degrees(fit.x[1])), "rms": rms,
            "frames": len(obs)}


def build(source: Path, out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        m = measure(source, work)
        # Crop a square around the globe so its radius is 0.414 of the picture and it is centred.
        crop = round(2 * m["r"] * 1080 / 0.8278)
        left, top = round(m["cx"] * 1080 - crop / 2), round(m["cy"] * 1080 - crop / 2)
        cut = work / "cut"
        cut.mkdir()
        ffmpeg("-i", source, "-vf",
               f"select='not(mod(n,{STEP}))',crop={crop}:{crop}:{left}:{top},scale={SIDE}:{SIDE}:flags=lanczos",
               "-vsync", "0", cut / "%03d.png")
        scale = SIDE / crop
        centre = ((m["cx"] * 1080 - left) * scale, (m["cy"] * 1080 - top) * scale)
        radius = m["r"] * 1080 * scale
        yy, xx = np.mgrid[0:SIDE, 0:SIDE]
        alpha = (np.hypot(xx - centre[0], yy - centre[1]) <= radius + 0.5).astype(np.uint8) * 255
        for name in sorted(glob.glob(str(cut / "*.png"))):
            shot = cv2.imread(name)
            cv2.imwrite(name, cv2.merge([shot[..., 0], shot[..., 1], shot[..., 2], alpha]))
        out.mkdir(parents=True, exist_ok=True)
        ffmpeg("-framerate", 10, "-i", cut / "%03d.png", "-vf",
               "split[a][b];[a]palettegen=reserve_transparent=1:stats_mode=full[p];"
               "[b][p]paletteuse=dither=bayer:bayer_scale=5:alpha_threshold=128:diff_mode=rectangle",
               "-loop", 0, out / "globe.gif")
        frames = len(glob.glob(str(cut / "*.png")))
    (out / "globe.json").write_text(json.dumps({
        "about": ("Where things are on the turning globe. Measured by tools/build_globe.py from the "
                  "film itself: the outline gives the circle, and the Kaaba badge drawn onto it "
                  "gives the tilt and the turning. Fractions of the picture. per_frame is "
                  "negative: the earth turns east, so places drift to the right."),
        "centre": [round(centre[0] / SIDE, 6), round(centre[1] / SIDE, 6)],
        "radius": round(radius / SIDE, 6),
        "tilt": round(m["tilt"], 3), "start": round(m["start"], 3),
        "per_frame": -float(STEP), "frames": frames,
        "fit_rms_px": round(m["rms"], 2), "fitted_over_frames": m["frames"],
    }, indent=2) + "\n", encoding="utf-8")
    print(f"-> {out / 'globe.gif'} ({(out / 'globe.gif').stat().st_size / 1e6:.1f} MB, {frames} frames)")


def main() -> int:
    ap = argparse.ArgumentParser(prog="build_globe")
    ap.add_argument("source", type=Path, help="the turning earth, as supplied (mp4)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    build(args.source, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
