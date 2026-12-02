#!/usr/bin/env python3
"""Artwork | preview | wrong-pixel map for a region.  sidebyside.py outdir preview.png name x0 y0 x1 y1 [zoom]"""
import pickle, sys
from pathlib import Path
import numpy as np
from PIL import Image
outdir, pv, name = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
x0, y0, x1, y1 = map(float, sys.argv[4:8])
z = int(sys.argv[8]) if len(sys.argv) > 8 else 3
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
sim = np.load(outdir / "sim.npz")
target = sim["target"]
pal = {-1: (221, 221, 221), 0: (0, 0, 0), 1: (206, 206, 206), 2: (234, 1, 12), 3: (253, 190, 12), 4: (254, 160, 11), 5: (101, 101, 100), 6: (255, 233, 179)}
cols = np.array([pal[k] for k in range(-1, 7)], np.uint8)
art = cols[target + 1]
top = cols[sim["top"] + 1]
d = (0.35 * art + 0.65 * 255).astype(np.uint8)
d[(sim["top"] != target) & (target != -1) & (sim["top"] != -1)] = (255, 170, 0)
d[sim["bad"]] = (230, 0, 160)
d[sim["bare"]] = (0, 110, 255)
P = 16
box = (int(x0 * P), int(y0 * P), int(x1 * P), int(y1 * P))
s = 14
pvim = Image.open(pv).crop((int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)))
w, h = int((x1 - x0) * s * z), int((y1 - y0) * s * z)
ims = [Image.fromarray(a).crop(box).resize((w, h), Image.NEAREST) for a in (art,)] + [pvim.resize((w, h), Image.LANCZOS)] + \
      [Image.fromarray(a).crop(box).resize((w, h), Image.NEAREST) for a in (top, d)]
sheet = Image.new("RGB", (2 * w + 6, 2 * h + 6), "white")
for i, im in enumerate(ims):
    sheet.paste(im, ((i % 2) * (w + 6), (i // 2) * (h + 6)))
sheet.save(outdir / ("sbs_%s.png" % name))
print(sheet.size)
