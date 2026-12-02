#!/usr/bin/env python3
"""Realistic close-up (benchmark renderer) of a region, artwork left, stitch-out right.
Usage: real.py <bench out dir> <case> x0 y0 x1 y1 out.png [scale=40] [passes]"""
import sys, importlib.util
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zoom
outdir, case = sys.argv[1], sys.argv[2]
x0, y0, x1, y1 = map(float, sys.argv[3:7])
out = sys.argv[7]
s = float(sys.argv[8]) if len(sys.argv) > 8 else 40
sel = None if len(sys.argv) <= 9 or sys.argv[9] == "all" else {int(v) for v in sys.argv[9].split(",")}
lab, pal, seq, shift, ppm = zoom.load_case(outdir, case)
cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
W, H = int((x1 - x0) * s), int((y1 - y0) * s)
art = Image.fromarray(cols[lab + 1][int(y0 * ppm):int(y1 * ppm), int(x0 * ppm):int(x1 * ppm)]).resize((W, H), Image.NEAREST)
ss = 2
img = Image.new("RGB", (W * ss, H * ss), (221, 221, 221))
d = ImageDraw.Draw(img)
k = s * ss
w_out, w_in = max(2, round(0.44 * k)), max(1, round(0.26 * k))
for n, c in enumerate(seq):
    if sel is not None and n not in sel:
        continue
    rgb = c["rgb"]
    dark, light = tuple(int(v * 0.80) for v in rgb), tuple(min(255, int(v * 0.97 + 8)) for v in rgb)
    for b in c["blocks"]:
        a = (np.array(b) + shift - [x0, y0]) * k
        if a[:, 0].max() < -50 or a[:, 0].min() > W * ss + 50 or a[:, 1].max() < -50 or a[:, 1].min() > H * ss + 50:
            continue
        pts = [tuple(p) for p in a]
        for p, q in zip(pts, pts[1:]):
            d.line([p, q], fill=dark, width=w_out)
            d.line([p, q], fill=light, width=w_in)
img = img.resize((W, H), Image.LANCZOS)
sheet = Image.new("RGB", (2 * W + 10, H), "white")
sheet.paste(art, (0, 0)); sheet.paste(img, (W + 10, 0))
sheet.save(out)
print("wrote", out, sheet.size)
