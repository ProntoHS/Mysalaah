#!/usr/bin/env python3
"""Draws the game sounds (3.27) into assets/sfx. Made here from sums, so there is nothing to licence.

    python3 tools/make_sfx.py
"""
import math
import pathlib
import random
import struct
import wave

OUT = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sfx"
OUT.mkdir(parents=True, exist_ok=True)
R=44100; random.seed(1)
def save(name, s):
    name = OUT / name
    peak=max(abs(v) for v in s); n=len(s)
    with wave.open(str(name),"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(R)
        w.writeframes(b"".join(struct.pack("<h",int(v/peak*26000*min(1,i/90,(n-i)/400))) for i,v in enumerate(s)))
def tone(sec, f, decay=0.0, square=False):
    out=[]; ph=0.0
    for i in range(int(R*sec)):
        t=i/R; ph+=2*math.pi*(f(t) if callable(f) else f)/R
        v=math.sin(ph)
        if square: v=max(-0.6,min(0.6,v*3))
        out.append(v*math.exp(-decay*t))
    return out
gap=lambda s:[0.0]*int(R*s)
save("paddle.wav", tone(0.07,460,28,True))
save("finish.wav", tone(0.14,660,8)+gap(0.05)+tone(0.14,660,8)+gap(0.05)+tone(0.5,880,5))
z=tone(0.22,lambda t:1800*math.exp(-9*t)+180,9)
save("laser.wav", [v+random.uniform(-.12,.12)*math.exp(-20*i/R) for i,v in enumerate(z)])
save("right.wav", tone(0.09,880,10)+tone(0.22,1320,12))
save("wrong.wav", tone(0.28,lambda t:190-160*t,5,True))

# 3.28: a tile moved, a thing picked up on the way to the mosque, and the three-second jingle.
save("tile.wav", tone(0.05, lambda t: 900 - 5000 * t, 45))
save("collect.wav", tone(0.07, 1046.5, 14) + tone(0.18, 1568.0, 14))


def bells(notes, seconds):
    """Soft struck notes, each ringing on over the next."""
    out = [0.0] * int(R * seconds)
    for start, f, length, loud in notes:
        for i in range(int(R * length)):
            at = int(R * start) + i
            if at >= len(out):
                break
            t = i / R
            v = math.sin(2 * math.pi * f * t) + 0.3 * math.sin(4 * math.pi * f * t) * math.exp(-3 * t)
            out[at] += loud * v * math.exp(-2.6 * t) * min(1.0, t * 200)
    return out


save("jingle.wav", bells([(0.00, 523.25, 1.0, 1.0), (0.22, 659.25, 1.0, 1.0), (0.44, 783.99, 1.0, 1.0),
                          (0.66, 1046.5, 1.2, 1.0), (1.10, 880.00, 1.0, 0.9), (1.32, 987.77, 1.0, 0.9),
                          (1.60, 1046.5, 1.4, 1.0), (1.60, 783.99, 1.4, 0.7), (1.60, 659.25, 1.4, 0.7),
                          (1.60, 523.25, 1.4, 0.7)], 3.0))
