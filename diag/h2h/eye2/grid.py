#!/usr/bin/env python3
"""Draw the artwork frame with a grid of ink-box fractions, so crops can be chosen exactly."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"
dst = OUT / "x-eye2"
dst.mkdir(parents=True, exist_ok=True)
for name in sys.argv[1:]:
    frame = json.loads((OUT / "frames" / (name + ".json")).read_text())
    ppm = frame["ppm"]
    x0, y0, x1, y1 = frame["ink_box_mm"]
    for side in ("art", "ours", "theirs"):
        if side == "art":
            im = Image.open(OUT / "frames" / (name + "_art.png")).convert("RGB")
            k = ppm
        else:
            p = OUT / "pairs" / ("%s_%s.png" % (name, side))
            if not p.exists():
                continue
            im = Image.open(p).convert("RGB")
            k = im.width / (frame["shape"][1] / ppm)
        d = ImageDraw.Draw(im)
        f = ImageFont.load_default(size=max(12, int(k * 1.3)))
        for i in range(0, 21):
            fr = i / 20.0
            X = (x0 + fr * (x1 - x0)) * k
            Y = (y0 + fr * (y1 - y0)) * k
            col = (255, 0, 255) if i % 2 == 0 else (0, 200, 255)
            w = 2 if i % 2 == 0 else 1
            d.line([(X, y0 * k), (X, y1 * k)], fill=col, width=w)
            d.line([(x0 * k, Y), (x1 * k, Y)], fill=col, width=w)
            if i % 2 == 0:
                d.text((X + 2, y0 * k - k * 1.6), "%.1f" % fr, fill=(200, 0, 200), font=f)
                d.text((x0 * k - k * 3.2, Y - k * 0.8), "%.1f" % fr, fill=(200, 0, 200), font=f)
        im.save(dst / ("%s_grid_%s.png" % (name, side)))
        print(dst / ("%s_grid_%s.png" % (name, side)), im.size)
