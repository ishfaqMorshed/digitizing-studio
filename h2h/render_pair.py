#!/usr/bin/env python3
"""Draw both engines' stitch plans with ONE renderer, in ONE frame, so they can be compared like for like.

The renderer is the Embroidery Digitizer's TrueView thread renderer (digitizer/trueview.py); the frame,
scale and shift of each plan come from score.py (out/h2h/frames/<case>.json). Run with the Embroidery
Digitizer's Python, after score.py:

    <ED>/.venv/bin/python h2h/render_pair.py [--only tiger,fqs] [--k 12] [--zoom 30]

Writes into out/h2h/pairs/:
  <case>_sheet.png          artwork | Digitizing Studio | Embroidery Digitizer   (k px per mm)
  <case>_ours.png, <case>_theirs.png   the two renders on their own
  <case>__<crop>.png        close-ups: artwork, Studio, Digitizer side by side   (zoom px per mm)
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

NAMES = {"ours": "Digitizing Studio", "theirs": "Embroidery Digitizer"}


def blocks_of(case, side, frame):
    f = common.OUT / side / (case + "_stitches.json")
    if side not in frame["sides"] or not f.exists():
        return None
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


def label(im, text, sub=""):
    bar = 54 if sub else 34
    out = Image.new("RGB", (im.width, im.height + bar), "white")
    out.paste(im, (0, bar))
    d = ImageDraw.Draw(out)
    d.text((8, 4), text, fill="black", font=ImageFont.load_default(size=22))
    if sub:
        d.text((8, 31), sub, fill=(70, 70, 70), font=ImageFont.load_default(size=16))
    return out


def row(tiles, gap=10):
    h = max(t.height for t in tiles)
    out = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), h), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0))
        x += t.width + gap
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--k", type=float, default=12.0)
    ap.add_argument("--zoom", type=float, default=30.0)
    ap.add_argument("--crop", action="append", default=[], help="extra close-up: name=fx0,fy0,fx1,fy1 (fractions of the design box)")
    ap.add_argument("--crops-only", action="store_true", help="skip the full sheets")
    ap.add_argument("--sides", default="ours,theirs", help="result folders under out/h2h to draw, in order")
    ap.add_argument("--suffix", default="", help="added to the output file names (use with --sides)")
    a = ap.parse_args()
    extra = {c.split("=")[0]: [float(v) for v in c.split("=")[1].split(",")] for c in a.crop}
    pairs = common.OUT / "pairs"
    pairs.mkdir(parents=True, exist_ok=True)
    mfile = common.OUT / "metrics.json"
    metrics = json.loads(mfile.read_text()) if mfile.exists() else {}
    seen = set()
    for case in common.cases(a.only):
        name = case["name"]
        ff = common.OUT / "frames" / (name + ".json")
        if not ff.exists() or name in seen:
            continue
        seen.add(name)
        frame = json.loads(ff.read_text())
        ppm = frame["ppm"]
        Hmm, Wmm = frame["shape"][0] / ppm, frame["shape"][1] / ppm
        art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")
        sides = a.sides.split(",")
        plans = {s: blocks_of(name, s, frame) for s in sides}
        base = plans.get("theirs") or next((v for v in plans.values() if v), None)
        if not base:
            continue
        cloth = ed_render.fabric_for(base)
        k = min(a.k, 2000.0 / max(Hmm, Wmm))
        H, W = int(Hmm * k), int(Wmm * k)
        tiles = [] if a.crops_only else [label(art.resize((W, H), Image.LANCZOS), "Artwork", "%.0f x %.0f mm" % (
            frame["ink_box_mm"][2] - frame["ink_box_mm"][0], frame["ink_box_mm"][3] - frame["ink_box_mm"][1]))]
        for side in sides:
            if not plans[side] or a.crops_only:
                continue
            im = Image.fromarray(trueview.render_blocks(plans[side], k, 0.0, 0.0, H, W, cloth))
            im.save(pairs / ("%s_%s.png" % (name, side)))
            m = metrics.get(name, {}).get(side, {})
            sub = "%s stitches, %s trims, %s colour stops" % (m.get("stitches", "?"), m.get("trims", "?"),
                                                              (m.get("colour_changes", 0) + 1) if "colour_changes" in m else "?")
            tiles.append(label(im, NAMES.get(side, side), sub))
        if tiles:
            row(tiles).save(pairs / (name + a.suffix + "_sheet.png"))
        x0, y0, x1, y1 = frame["ink_box_mm"]
        crops = extra if a.crops_only else dict(frame.get("crops", {}), **extra)
        for cname, (fx0, fy0, fx1, fy1) in crops.items():
            cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
            cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
            z = min(a.zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
            w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
            ctiles = [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
            for side in sides:
                if plans[side]:
                    ctiles.append(label(Image.fromarray(trueview.render_blocks(plans[side], z, cx0, cy0, h, w, cloth)), NAMES.get(side, side)))
            row(ctiles).save(pairs / ("%s%s__%s.png" % (name, a.suffix, cname)))
        print("%-12s sheet and %d close-ups" % (name, len(frame.get("crops", {}))), flush=True)


if __name__ == "__main__":
    main()
