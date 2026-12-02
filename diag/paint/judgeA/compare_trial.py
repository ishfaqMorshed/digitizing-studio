#!/usr/bin/env python3
"""Judge A: artwork, paint-colour, paint-layers and the merge trial side by side.
    python compare_trial.py <case> <name> fx0 fy0 fx1 fy1 [trial folder]"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
case_name, name = sys.argv[1], sys.argv[2]
fx0, fy0, fx1, fy1 = [float(v) for v in sys.argv[3:7]]
trial = sys.argv[7] if len(sys.argv) > 7 else "judgeA-merge-trial-ramp28"
ENG = [("paint-colour", "judgeA-paint-colour"), ("paint-layers", "judgeA-paint-layers"), ("TRIAL: layers plan + colour palette (%s)" % trial.replace("judgeA-merge-trial-", ""), trial)]
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
ys, xs = np.nonzero(design)
h, w = design.shape
tiles = []
for label, folder in ENG:
    pv = Image.open(ROOT / "out" / "paint" / folder / (case_name + "_paint_render.png")).convert("RGB")
    k = pv.width / w
    bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
    bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
    if not tiles:
        tiles.append(("artwork", Image.fromarray(rgb).resize(pv.size, Image.LANCZOS).crop(bb)))
    tiles.append((label, pv.crop(bb)))
W = 1000
scaled = [(l, im.resize((W, int(round(im.height * W / im.width))), Image.LANCZOS)) for l, im in tiles]
H = scaled[0][1].height
sheet = Image.new("RGB", (2 * W + 24, 2 * (H + 30) + 8), "white")
dr = ImageDraw.Draw(sheet); font = ImageFont.load_default(size=20)
for i, (l, im) in enumerate(scaled):
    x, y = 8 + (i % 2) * (W + 8), 4 + (i // 2) * (H + 30)
    dr.text((x + 2, y), l, fill="black", font=font); sheet.paste(im, (x, y + 26))
dest = Path(__file__).resolve().parent / ("trial_%s_%s.png" % (case_name, name))
sheet.save(dest); print(dest, sheet.size)
