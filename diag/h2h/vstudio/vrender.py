#!/usr/bin/env python3
"""checker vstudio: draw stitch plans side by side with the ONE common thread renderer (Digitizer's TrueView), each
plan in the frame my own scoring gave it (out/h2h/x-vstudio/frames.json). Run with Digitizer's Python and -B so
nothing is written into its folder:

    <ED>/.venv/bin/python -B diag/h2h/vstudio/vrender.py --case tiger --sides base,r4page,theirs --tag r4
         [--sheet] [--crop name=fx0,fy0,fx1,fy1 ...] [--std-crops] [--k 10] [--zoom 24] [--cloth auto|light|dark]

Writes out/h2h/x-vstudio/pics/<case>__<tag>_sheet.png and <case>__<tag>__<crop>.png (artwork first, then the sides).
Always one process (workers=1): the renderer's own process pool is not used.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

OUT = common.OUT / "x-vstudio"
NAMES = {"base": "Studio now", "theirs": "Digitizer", "ours": "Studio now (lead's folder)", "hand": "Hand-digitized"}


def folder(side):
    return common.OUT / side if side in ("ours", "theirs", "hand") else OUT / side


def plan(case, side, frame):
    f = folder(side) / (case + "_stitches.json")
    if frame is None or not f.exists():
        return None
    sc, (sx, sy) = frame["scale"], frame["shift"]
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
    ap.add_argument("--case", required=True)
    ap.add_argument("--sides", required=True)
    ap.add_argument("--tag", default="v")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--std-crops", action="store_true", help="also the close-ups listed for the case in h2h/cases.json")
    ap.add_argument("--crop", action="append", default=[])
    ap.add_argument("--k", type=float, default=10.0)
    ap.add_argument("--zoom", type=float, default=24.0)
    ap.add_argument("--cloth", default="auto")
    ap.add_argument("--no-art", action="store_true")
    a = ap.parse_args()
    name = a.case
    lead = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    mine = json.loads((OUT / "frames.json").read_text())
    metrics = json.loads((OUT / "metrics.json").read_text())
    ppm = lead["ppm"]
    Hmm, Wmm = lead["shape"][0] / ppm, lead["shape"][1] / ppm
    art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")
    sides = a.sides.split(",")
    plans = {}
    for s in sides:
        fr = mine.get(s, {}).get(name) or lead["sides"].get(s)
        plans[s] = plan(name, s, fr)
        if plans[s] is None:
            print("no plan or frame for", s, name)
    first = next(v for v in plans.values() if v)
    cloth = ed_render.fabric_for(first) if a.cloth == "auto" else (ed_render.DARK_FABRIC if a.cloth == "dark" else ed_render.FABRIC)
    pics = OUT / "pics"
    pics.mkdir(parents=True, exist_ok=True)

    def sub(s):
        m = metrics.get(s, {}).get(name, {})
        if "stitches" not in m:
            return ""
        return "%s stitches, %s trims, %s colour stops" % (m["stitches"], m["trims"], m.get("colour_changes", 0) + 1)

    if a.sheet:
        k = min(a.k, 1800.0 / max(Hmm, Wmm))
        H, W = int(Hmm * k), int(Wmm * k)
        tiles = [] if a.no_art else [label(art.resize((W, H), Image.LANCZOS), "Artwork", "%.0f x %.0f mm" % (
            lead["ink_box_mm"][2] - lead["ink_box_mm"][0], lead["ink_box_mm"][3] - lead["ink_box_mm"][1]))]
        for s in sides:
            if plans[s]:
                im = Image.fromarray(trueview.render_blocks(plans[s], k, 0.0, 0.0, H, W, cloth, workers=1))
                tiles.append(label(im, NAMES.get(s, "Studio + " + s), sub(s)))
        f = pics / ("%s__%s_sheet.png" % (name, a.tag))
        row(tiles).save(f)
        print(f)
    crops = dict(lead.get("crops", {})) if a.std_crops else {}
    crops.update({c.split("=")[0]: [float(v) for v in c.split("=")[1].split(",")] for c in a.crop})
    x0, y0, x1, y1 = lead["ink_box_mm"]
    for cname, (fx0, fy0, fx1, fy1) in crops.items():
        cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
        cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        z = min(a.zoom, 1400.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
        w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
        tiles = [] if a.no_art else [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
        for s in sides:
            if plans[s]:
                tiles.append(label(Image.fromarray(trueview.render_blocks(plans[s], z, cx0, cy0, h, w, cloth, workers=1)),
                                   NAMES.get(s, "Studio + " + s)))
        f = pics / ("%s__%s__%s.png" % (name, a.tag, cname))
        row(tiles).save(f)
        print(f)


if __name__ == "__main__":
    main()
