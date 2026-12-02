#!/usr/bin/env python3
"""Close-ups of experiment variants beside the two current results, with the same thread renderer and frame
as h2h/render_pair.py (the Digitizer's TrueView, imported read-only). Run with the Digitizer's Python.

    <ED>/.venv/bin/python -B diag/h2h/eye2/render_x.py --case brew --variants nobase --zoom 30 \
        --crop tag=fx0,fy0,fx1,fy1 [--crop ...]  [--sides ours,theirs]
A variant is a folder out/h2h/x-eye2/<variant>/ holding <case>_stitches.json and metrics.json (frame of the case).
Writes out/h2h/x-eye2/<case>__<variants>__<tag>.png
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

X = common.OUT / "x-eye2"


def blocks(path, sc, sh):
    out = []
    for c in json.loads(Path(path).read_text())["colours"]:
        sews = [[(x * sc + sh[0], y * sc + sh[1]) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 34), "white")
    out.paste(im, (0, 34))
    ImageDraw.Draw(out).text((8, 4), text, fill="black", font=ImageFont.load_default(size=22))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--variants", default="")
    ap.add_argument("--sides", default="ours,theirs")
    ap.add_argument("--zoom", type=float, default=30.0)
    ap.add_argument("--crop", action="append", default=[])
    ap.add_argument("--no-art", action="store_true")
    a = ap.parse_args()
    name = a.case
    frame = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    ppm = frame["ppm"]
    art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")
    plans = []
    names = {"ours": "Studio now", "theirs": "Digitizer now"}
    sides = [s for s in a.sides.split(",") if s]
    if "ours" in sides:
        f = frame["sides"]["ours"]
        plans.append((names["ours"], blocks(common.OUT / "ours" / (name + "_stitches.json"), f["scale"], f["shift"])))
    for v in [v for v in a.variants.split(",") if v]:
        fr = json.loads((X / v / "metrics.json").read_text())[name]["frame"]
        plans.append((v, blocks(X / v / (name + "_stitches.json"), fr["scale"], fr["shift"])))
    if "theirs" in sides:
        f = frame["sides"]["theirs"]
        plans.append((names["theirs"], blocks(common.OUT / "theirs" / (name + "_stitches.json"), f["scale"], f["shift"])))
    cloth = ed_render.fabric_for(plans[-1][1])
    x0, y0, x1, y1 = frame["ink_box_mm"]
    for spec in a.crop:
        tag, vals = spec.split("=")
        fx0, fy0, fx1, fy1 = [float(v) for v in vals.split(",")]
        cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
        cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        z = min(a.zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
        w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
        tiles = [] if a.no_art else [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
        for lab, pl in plans:
            tiles.append(label(Image.fromarray(trueview.render_blocks(pl, z, cx0, cy0, h, w, cloth)), lab))
        out = Image.new("RGB", (sum(t.width for t in tiles) + 10 * (len(tiles) - 1), max(t.height for t in tiles)), "white")
        x = 0
        for t in tiles:
            out.paste(t, (x, 0))
            x += t.width + 10
        p = X / ("%s__%s__%s.png" % (name, a.variants.replace(",", "+") or "now", tag))
        out.save(p)
        print(p, out.size)


if __name__ == "__main__":
    main()
