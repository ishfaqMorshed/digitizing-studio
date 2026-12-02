#!/usr/bin/env python3
"""Fix step: crop pictures side by side.  fx_crop.py <out.png> <fx0,fy0,fx1,fy1> <width px> <picture> [picture ...]
The box is in fractions of each picture's non-background bounding box (background = the colour of its top-left pixel)."""
import sys
import numpy as np
from PIL import Image

dest, box, W = sys.argv[1], [float(v) for v in sys.argv[2].split(",")], int(sys.argv[3])
tiles = []
for f in sys.argv[4:]:
    a = np.asarray(Image.open(f).convert("RGB"))
    ys, xs = np.nonzero((np.abs(a.astype(int) - a[0, 0].astype(int)).sum(axis=2) > 12))
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = a.shape[:2]
    c = Image.fromarray(a[int(box[1] * h):int(box[3] * h), int(box[0] * w):int(box[2] * w)])
    tiles.append(c.resize((W, int(c.height * W / c.width)), Image.LANCZOS))
out = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), max(t.height for t in tiles)), "white")
x = 0
for t in tiles:
    out.paste(t, (x, 0))
    x += t.width + 8
out.save(dest)
print(dest, out.size)
