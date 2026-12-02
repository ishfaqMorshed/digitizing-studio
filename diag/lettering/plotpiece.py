#!/usr/bin/env python3
"""Plot the stitches of given pieces over the artwork.  plotpiece.py outdir name x0 y0 x1 y1 zoom id[,id...] """
import pickle, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
outdir, name = Path(sys.argv[1]), sys.argv[2]
x0, y0, x1, y1 = map(float, sys.argv[3:7])
z = int(sys.argv[7])
ids = [int(v) for v in sys.argv[8].split(",")] if len(sys.argv) > 8 and sys.argv[8] != "all" else None
passes = [int(v) for v in sys.argv[9].split(",")] if len(sys.argv) > 9 else None
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
target = REC["lab_before_clean"]
pal = {-1: (221, 221, 221), 0: (60, 60, 60), 1: (206, 206, 206), 2: (234, 120, 120), 3: (253, 215, 110), 4: (254, 190, 100), 5: (130, 130, 130), 6: (255, 240, 200)}
cols = np.array([pal[k] for k in range(-1, 7)], np.uint8)
P = 16
S = P * z
art = Image.fromarray(cols[target + 1]).crop((int(x0 * P), int(y0 * P), int(x1 * P), int(y1 * P)))
art = art.resize((art.width * z, art.height * z), Image.NEAREST)
d = ImageDraw.Draw(art)
palette = [(0, 90, 255), (255, 0, 200), (0, 170, 60), (255, 90, 0), (120, 0, 200), (0, 180, 200)]
k = 0
for i, p in enumerate(REC["pieces"]):
    if ids is not None and i not in ids:
        continue
    if passes is not None and p["pas"] not in passes:
        continue
    sl = p["sl"]
    cx, cy = (sl[1].start + sl[1].stop) / 2 / P, (sl[0].start + sl[0].stop) / 2 / P
    if ids is None and not (x0 - 5 < cx < x1 + 5 and y0 - 5 < cy < y1 + 5):
        continue
    col = palette[k % len(palette)]
    k += 1
    for b in p["blocks"]:
        pts = [((x - x0) * S, (y - y0) * S) for x, y in b]
        d.line(pts, fill=col, width=1)
        for q in pts:
            d.ellipse([q[0] - 1.5, q[1] - 1.5, q[0] + 1.5, q[1] + 1.5], fill=col)
    if p.get("grown") is not None:
        pass
art.save(outdir / ("st_%s.png" % name))
print(art.size)
