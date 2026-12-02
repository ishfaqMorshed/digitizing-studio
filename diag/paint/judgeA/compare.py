#!/usr/bin/env python3
"""Judge A: the same piece of the picture from every engine, side by side.

    python diag/paint/judgeA/compare.py <case> <name> <fx0> <fy0> <fx1> <fy1> [--cols 3] [--width 680]

Cuts the box (fractions of the design's bounding box, as in cases_paint.json) out of the artwork and out of
<case>_paint_render.png of the current engine and of the four prototypes (my own runs in out/paint/judgeA-*),
and tiles them with a label each: artwork, satin (current), paint-colour, paint-flatten, paint-layers,
paint-lettering.  Output: diag/paint/judgeA/cmp_<case>_<name>.png
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb          # noqa: E402

ENGINES = [("current engine (satin)", "satin"), ("paint-colour", "judgeA-paint-colour"), ("paint-flatten", "judgeA-paint-flatten"),
           ("paint-layers", "judgeA-paint-layers"), ("paint-lettering", "judgeA-paint-lettering")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case"); ap.add_argument("name")
    ap.add_argument("box", nargs=4, type=float)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--width", type=int, default=680)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == a.case][0]
    rgb, design = pb.target(case)
    ys, xs = np.nonzero(design)
    h, w = design.shape
    tiles = []
    fx0, fy0, fx1, fy1 = a.box
    want = [e for e in ENGINES if not a.only or e[1].replace("judgeA-", "") in a.only.split(",")]
    first = None
    for label, folder in want:
        f = ROOT / "out" / "paint" / folder / (a.case + "_paint_render.png")
        if not f.exists():
            continue
        pv = Image.open(f).convert("RGB")
        k = pv.width / w
        bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
        bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
        if first is None:
            art = Image.fromarray(rgb).resize(pv.size, Image.LANCZOS).crop(bb)
            tiles.append(("artwork", art))
            first = True
        tiles.append((label, pv.crop(bb)))
    W = a.width
    scaled = []
    for label, im in tiles:
        H = int(round(im.height * W / im.width))
        scaled.append((label, im.resize((W, H), Image.LANCZOS)))
    H = scaled[0][1].height
    cols = a.cols
    rows = (len(scaled) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * W + (cols + 1) * 8, rows * (H + 30) + 8), "white")
    dr = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for i, (label, im) in enumerate(scaled):
        x = 8 + (i % cols) * (W + 8)
        y = 4 + (i // cols) * (H + 30)
        dr.text((x + 2, y), label, fill="black", font=font)
        sheet.paste(im, (x, y + 26))
    dest = Path(__file__).resolve().parent / ("cmp_%s_%s.png" % (a.case, a.name))
    sheet.save(dest)
    print(dest, sheet.size, "mm per panel width: %.1f" % ((fx1 - fx0) * (xs.max() - xs.min()) / pb.PPM))


if __name__ == "__main__":
    main()
