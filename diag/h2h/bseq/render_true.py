#!/usr/bin/env python3
"""Realistic close-ups (Digitizer's TrueView renderer, the same one the lead's render_pair.py uses) of ANY result
folders under out/h2h, side by side in the lead's frame. Run with Digitizer's Python and -B:

    <ED>/.venv/bin/python -B diag/h2h/bseq/render_true.py <case> <label=folder> [...] --crop name=fx0,fy0,fx1,fy1 [--zoom 30]

folders ours / theirs use the lead's frame (out/h2h/frames/<case>.json); experiment folders use the frame saved by
score_x.py (out/h2h/x-bseq/frames_x/<case>__<folder>.json). Writes out/h2h/x-bseq/<case>__<name>.png."""
import argparse, json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview
ap = argparse.ArgumentParser()
ap.add_argument("case"); ap.add_argument("runs", nargs="+"); ap.add_argument("--crop", required=True); ap.add_argument("--zoom", type=float, default=30.0)
a = ap.parse_args()
frame = json.loads((common.OUT / "frames" / (a.case + ".json")).read_text())
ppm = frame["ppm"]
name, box = a.crop.split("=")
fx0, fy0, fx1, fy1 = [float(v) for v in box.split(",")]
x0, y0, x1, y1 = frame["ink_box_mm"]
cx0, cy0, cx1, cy1 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0), x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
z = min(a.zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
art = Image.open(common.OUT / "frames" / (a.case + "_art.png")).convert("RGB")
def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 34), "white"); out.paste(im, (0, 34))
    ImageDraw.Draw(out).text((8, 4), text, fill="black", font=ImageFont.load_default(size=20)); return out
tiles = [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
cloth = None
for run in a.runs:
    lab, folder = run.rsplit("=", 1)
    if folder in frame["sides"]:
        fr = frame["sides"][folder]
    else:
        fr = json.loads((common.OUT / "x-bseq" / "frames_x" / ("%s__%s.json" % (a.case, folder.replace("/", "_")))).read_text())
    sc, (sx, sy) = fr["scale"], fr["shift"]
    plan = []
    for c in json.loads((common.OUT / folder / (a.case + "_stitches.json")).read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            plan.append((tuple(int(v) for v in c["rgb"]), sews))
    cloth = cloth or ed_render.fabric_for(plan)
    tiles.append(label(Image.fromarray(trueview.render_blocks(plan, z, cx0, cy0, h, w, cloth)), lab))
W = sum(t.width for t in tiles) + 10 * (len(tiles) - 1)
out = Image.new("RGB", (W, max(t.height for t in tiles)), "white")
x = 0
for t in tiles:
    out.paste(t, (x, 0)); x += t.width + 10
f = common.OUT / "x-bseq" / ("%s__%s.png" % (a.case, name))
out.save(f)
print(f, out.size)
