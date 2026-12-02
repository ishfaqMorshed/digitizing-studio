#!/usr/bin/env python3
"""Checker's picture: artwork | side A | side B with the common thread renderer, ONE process (workers=1).
   <ED python> mypair.py <case> <width_mm or 0> <sideA> <sideB> <out.png> [k] [fx0,fy0,fx1,fy1]
Registers each plan on the artwork with the lead's own register() (nothing stored in out/h2h/frames)."""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h")); sys.path.insert(0, str(ROOT))
import common, score as S
sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render, trueview
case = [c for c in json.loads((ROOT / "h2h" / "cases.json").read_text()) if c["name"] == sys.argv[1]][0]
w = float(sys.argv[2])
if w:
    case = dict(case, width_mm=w, height_mm=None)
sides, out = sys.argv[3:5], sys.argv[5]
k = float(sys.argv[6]) if len(sys.argv) > 6 else 14.0
box = [float(v) for v in sys.argv[7].split(",")] if len(sys.argv) > 7 else [0, 0, 1, 1]
rgb, ink, foot, fabric = S.target(case)
ys, xs = np.nonzero(ink)
x0, y0, x1, y1 = xs.min() / S.PPM, ys.min() / S.PPM, (xs.max() + 1) / S.PPM, (ys.max() + 1) / S.PPM
cx0, cy0, cx1, cy1 = x0 + box[0] * (x1 - x0) - 1, y0 + box[1] * (y1 - y0) - 1, x0 + box[2] * (x1 - x0) + 1, y0 + box[3] * (y1 - y0) + 1
W, H = int((cx1 - cx0) * k), int((cy1 - cy0) * k)
def lab(im, t):
    o = Image.new("RGB", (im.width, im.height + 30), "white"); o.paste(im, (0, 30))
    ImageDraw.Draw(o).text((6, 4), t, fill="black", font=ImageFont.load_default(size=18)); return o
tiles = [lab(Image.fromarray(rgb).crop((int(cx0 * S.PPM), int(cy0 * S.PPM), int(cx1 * S.PPM), int(cy1 * S.PPM))).resize((W, H), Image.LANCZOS), "Artwork %s %.0f mm wide" % (case["name"], x1 - x0))]
plans = []
for side in sides:
    seq = [c for c in json.loads((common.OUT / side / (case["name"] + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    sc, sh, iou = S.register(ink, foot, seq)
    plans.append([(tuple(int(v) for v in c.get("art_rgb", c["rgb"])), [[(x * sc + sh[0], y * sc + sh[1]) for x, y in b] for b in c["blocks"] if len(b) > 1]) for c in seq])
cloth = ed_render.fabric_for(plans[-1])
for side, plan in zip(sides, plans):
    tiles.append(lab(Image.fromarray(trueview.render_blocks(plan, k, cx0, cy0, H, W, cloth, workers=1)), side + " (threads in artwork colours)"))
strip = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), tiles[0].height), "white")
x = 0
for t in tiles:
    strip.paste(t, (x, 0)); x += t.width + 8
strip.save(out); print(out, strip.size)
