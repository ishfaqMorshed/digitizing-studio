#!/usr/bin/env python3
"""Artwork next to the corrected ruler's cut into colours, for several cases: view_classes.py case [case ...] -> out/h2h/x-vruler/view/classes_<n>.jpg"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score2 as S
cases = {c["name"]: c for c in json.loads((S.ROOT / "h2h" / "cases.json").read_text())}
tiles = []
for n in sys.argv[1:]:
    art = S.Art(cases[n], verbose=True)
    H, W = art.shape
    cls = np.empty((H, W, 3), np.uint8); cls[:] = (235, 235, 235)
    for k in range(art.K):
        cls[art.A == k] = art.class_rgb[k]
    yy, xx = np.nonzero(art.encl); h = ((yy + xx) // 6) % 2 == 0
    cls[yy[h], xx[h]] = (150, 150, 150)
    for img, t in ((art.rgb, n + " artwork"), (cls, "%d colours, %.0f mm2 drawn, %.0f mm2 enclosed page colour (hatched)" % (art.K, art.drawn.sum() / S.G ** 2, art.encl.sum() / S.G ** 2))):
        im = Image.fromarray(img); im.thumbnail((900, 700))
        o = Image.new("RGB", (900, 726), "white"); o.paste(im, (0, 26)); ImageDraw.Draw(o).text((4, 3), t, fill="black", font=ImageFont.load_default(size=16)); tiles.append(o)
sheet = Image.new("RGB", (1808, 726 * (len(tiles) // 2)), "white")
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % 2) * 908, (i // 2) * 726))
d = S.MINE / "view"; d.mkdir(exist_ok=True, parents=True)
f = d / ("classes_%s.jpg" % "_".join(sys.argv[1:])[:60]); sheet.save(f, quality=85); print(f)
