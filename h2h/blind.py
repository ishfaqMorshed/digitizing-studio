#!/usr/bin/env python3
"""Blind pictures of the two tools' results: the same renderer, the same frame, the same colours, and no names.

For every design the two stitch plans are shown as "A" and "B" in an order that differs from design to
design. Every thread is drawn in the artwork colour it stands for, so the thread chart installed on this
computer plays no part. Run with the Embroidery Digitizer's Python:

    <ED>/.venv/bin/python h2h/blind.py build                               all designs -> out/h2h/blind/
    <ED>/.venv/bin/python h2h/blind.py crop <case> <name> fx0,fy0,fx1,fy1  one more close-up (fractions of the design box)

Files: out/h2h/blind/<case>_sheet.png (artwork | A | B) and close-ups <case>__<name>.png (artwork | A | B).
Reviewers: look only at the pictures in out/h2h/blind/. Do not open this script or any other result folder.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

OUT = common.OUT / "blind"
STANDARD = {"centre": [0.28, 0.28, 0.72, 0.72], "top_left": [0.0, 0.0, 0.42, 0.42], "bottom_right": [0.58, 0.58, 1.0, 1.0],
            "middle_band": [0.05, 0.38, 0.95, 0.62]}


def order(case):
    flip = int(hashlib.sha256(("thread-7:" + case).encode()).hexdigest(), 16) % 2
    return ("theirs", "ours") if flip else ("ours", "theirs")


def blocks_of(case, side, frame):
    f = common.OUT / side / (case + "_stitches.json")
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c.get("art_rgb", c["rgb"])), sews))
    return out


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 40), "white")
    out.paste(im, (0, 40))
    ImageDraw.Draw(out).text((8, 5), text, fill="black", font=ImageFont.load_default(size=26))
    return out


def row(tiles, gap=10):
    out = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0))
        x += t.width + gap
    return out


def load(case):
    frame = json.loads((common.OUT / "frames" / (case + ".json")).read_text())
    art = Image.open(common.OUT / "frames" / (case + "_art.png")).convert("RGB")
    a, b = order(case)
    plans = [blocks_of(case, a, frame), blocks_of(case, b, frame)]
    cloth = ed_render.fabric_for(blocks_of(case, "theirs", frame))
    return frame, art, plans, cloth


def crop(case, name, box, zoom=40.0, loaded=None):
    frame, art, plans, cloth = loaded or load(case)
    ppm = frame["ppm"]
    x0, y0, x1, y1 = frame["ink_box_mm"]
    cx0, cy0 = x0 + box[0] * (x1 - x0), y0 + box[1] * (y1 - y0)
    cx1, cy1 = x0 + box[2] * (x1 - x0), y0 + box[3] * (y1 - y0)
    z = min(zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
    w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
    tiles = [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
    for tag, plan in zip("AB", plans):
        tiles.append(label(Image.fromarray(trueview.render_blocks(plan, z, cx0, cy0, h, w, cloth, workers=1)), tag))
    OUT.mkdir(parents=True, exist_ok=True)
    row(tiles).save(OUT / ("%s__%s.png" % (case, name)))


def build(only=""):
    OUT.mkdir(parents=True, exist_ok=True)
    for c in common.cases(only):
        case = c["name"]
        if c.get("only"):
            continue
        loaded = load(case)
        frame, art, plans, cloth = loaded
        ppm = frame["ppm"]
        Hmm, Wmm = frame["shape"][0] / ppm, frame["shape"][1] / ppm
        k = min(12.0, 2000.0 / max(Hmm, Wmm))
        H, W = int(Hmm * k), int(Wmm * k)
        tiles = [label(art.resize((W, H), Image.LANCZOS), "Artwork  (%s, %.0f x %.0f mm)" % (
            case, frame["ink_box_mm"][2] - frame["ink_box_mm"][0], frame["ink_box_mm"][3] - frame["ink_box_mm"][1]))]
        for tag, plan in zip("AB", plans):
            tiles.append(label(Image.fromarray(trueview.render_blocks(plan, k, 0.0, 0.0, H, W, cloth, workers=1)), tag))
        row(tiles).save(OUT / (case + "_sheet.png"))
        for name, box in dict(STANDARD, **frame.get("crops", {})).items():
            crop(case, name, box, loaded=loaded)
        print("%-12s done" % case, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["build", "crop"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--zoom", type=float, default=40.0)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.mode == "build":
        build(a.only)
    else:
        case, name, box = a.args[0], a.args[1], [float(v) for v in a.args[2].split(",")]
        crop(case, name, box, a.zoom)
        print(OUT / ("%s__%s.png" % (case, name)))


if __name__ == "__main__":
    main()
