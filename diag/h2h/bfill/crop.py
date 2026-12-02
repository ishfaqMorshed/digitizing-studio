#!/usr/bin/env python3
"""Close-ups of any number of stitch plans, drawn with the SAME thread renderer (Digitizer's TrueView) in the
frame of one head-to-head case. One process, no worker pool (workers=1), only the stitches near the crop.

  <ED python> diag/h2h/bfill/crop.py --case fqs --out out/h2h/x-bfill/fqs_f.png --box 10,5,22,15 --zoom 60 \
        --plan "Studio=ours" --plan "Digitizer=theirs" --plan "diag=x-bfill/diag@theirs" [--needles] [--art]

--box  x0,y0,x1,y1 in mm of the scoring frame (out/h2h/frames/<case>.json), or --fbox as fractions of the design box.
--plan LABEL=SIDE[@FRAME_SIDE]   SIDE is a folder under out/h2h holding <case>_stitches.json; FRAME_SIDE says whose
        scale and shift to use (default: SIDE itself).
--needles  adds a second row: bare needle points (dots) and stitches (thin lines) - the stagger pattern as data.
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 30), "white")
    out.paste(im, (0, 30))
    ImageDraw.Draw(out).text((6, 3), text, fill="black", font=ImageFont.load_default(size=20))
    return out


def row(tiles, gap=8):
    out = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0))
        x += t.width + gap
    return out


def stack(rows, gap=8):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), "white")
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def load_plan(case, side, frame_side, frame, box, pad=1.5, mirror=False, rgb=None):
    f = common.OUT / side / (case + "_stitches.json")
    sc, (sx, sy) = frame["sides"][frame_side]["scale"], frame["sides"][frame_side]["shift"]
    x0, y0, x1, y1 = box
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = []
        for b in c["blocks"]:
            if len(b) < 2:
                continue
            a = np.array(b, float) * sc + (sx, sy)
            if mirror:
                a[:, 0] = x0 + x1 - a[:, 0]
            near = (a[:, 0] > x0 - pad) & (a[:, 0] < x1 + pad) & (a[:, 1] > y0 - pad) & (a[:, 1] < y1 + pad)
            if not near.any():
                continue
            # keep only the stretches of the run that come near the crop (plus one stitch either side)
            keep = near.copy()
            keep[:-1] |= near[1:]
            keep[1:] |= near[:-1]
            i = 0
            while i < len(a):
                if keep[i]:
                    j = i
                    while j + 1 < len(a) and keep[j + 1]:
                        j += 1
                    if j > i:
                        sews.append([(float(x), float(y)) for x, y in a[i:j + 1]])
                    i = j + 1
                else:
                    i += 1
        if sews:
            out.append((tuple(rgb) if rgb else tuple(int(v) for v in c["rgb"]), sews))
    return out


def needle_plot(plan, box, z, cloth):
    x0, y0, x1, y1 = box
    ss = 2
    W, H = int((x1 - x0) * z) * ss, int((y1 - y0) * z) * ss
    im = Image.new("RGB", (W, H), (250, 250, 250))
    d = ImageDraw.Draw(im)
    for rgb, sews in plan:
        dark = sum(rgb) < 380
        line = tuple(int(v * 0.6 + 100) for v in rgb) if dark else tuple(int(v * 0.75) for v in rgb)
        for sw in sews:
            pts = [((x - x0) * z * ss, (y - y0) * z * ss) for x, y in sw]
            d.line(pts, fill=line, width=max(1, int(0.05 * z * ss)))
    for rgb, sews in plan:
        for sw in sews:
            r = max(2.0, 0.09 * z * ss)
            for x, y in sw:
                px, py = (x - x0) * z * ss, (y - y0) * z * ss
                d.ellipse((px - r, py - r, px + r, py + r), fill=(200, 30, 30))
    return im.resize((W // ss, H // ss), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--box", default="")
    ap.add_argument("--fbox", default="")
    ap.add_argument("--zoom", type=float, default=40.0)
    ap.add_argument("--plan", action="append", default=[])
    ap.add_argument("--needles", action="store_true")
    ap.add_argument("--art", action="store_true")
    ap.add_argument("--thread-mm", type=float, default=None)
    ap.add_argument("--mirror", action="store_true", help="also draw every plan flipped left-right (same light): shows what the light direction does")
    ap.add_argument("--rgb", default="", help="draw every thread in this colour, r,g,b")
    ap.add_argument("--frame", default="", help="frame json to use instead of out/h2h/frames/<case>.json")
    a = ap.parse_args()
    frame = json.loads((Path(a.frame) if a.frame else common.OUT / "frames" / (a.case + ".json")).read_text())
    rgb = tuple(int(v) for v in a.rgb.split(",")) if a.rgb else None
    ppm = frame["ppm"]
    if a.fbox:
        fx0, fy0, fx1, fy1 = [float(v) for v in a.fbox.split(",")]
        bx0, by0, bx1, by1 = frame["ink_box_mm"]
        box = (bx0 + fx0 * (bx1 - bx0), by0 + fy0 * (by1 - by0), bx0 + fx1 * (bx1 - bx0), by0 + fy1 * (by1 - by0))
    else:
        box = tuple(float(v) for v in a.box.split(","))
    x0, y0, x1, y1 = box
    z = min(a.zoom, 1800.0 / max(x1 - x0, y1 - y0))
    w, h = int((x1 - x0) * z), int((y1 - y0) * z)
    plans = []
    for spec in a.plan:
        lab, side = spec.split("=", 1)
        side, _, fs = side.partition("@")
        plans.append((lab, load_plan(a.case, side, fs or side, frame, box, rgb=rgb)))
        if a.mirror:
            plans.append((lab + " (flipped left-right)", load_plan(a.case, side, fs or side, frame, box, mirror=True, rgb=rgb)))
    base = next((p for _, p in plans if p), None)
    cloth = ed_render.fabric_for(base) if base else ed_render.FABRIC
    tiles, tiles2 = [], []
    if a.art:
        art = Image.open(str(a.frame).replace(".json", "_art.png") if a.frame else common.OUT / "frames" / (a.case + "_art.png")).convert("RGB")
        t = art.crop((int(x0 * ppm), int(y0 * ppm), int(x1 * ppm), int(y1 * ppm))).resize((w, h), Image.LANCZOS)
        tiles.append(label(t, "Artwork"))
        if a.needles:
            tiles2.append(label(t, "Artwork"))
    for lab, plan in plans:
        img = trueview.render_blocks(plan, z, x0, y0, h, w, cloth, thread_mm=a.thread_mm, workers=1) if plan else np.full((h, w, 3), 255, np.uint8)
        tiles.append(label(Image.fromarray(img), lab))
        if a.needles:
            tiles2.append(label(needle_plot(plan, box, z, cloth), lab + " - needle points"))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    (stack([row(tiles), row(tiles2)]) if a.needles else row(tiles)).save(out)
    print("wrote", out, "box mm", [round(v, 2) for v in box], "zoom", z)


if __name__ == "__main__":
    main()
