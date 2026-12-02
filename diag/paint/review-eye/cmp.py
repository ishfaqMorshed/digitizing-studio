#!/usr/bin/env python3
"""Eye review: the same piece of the picture from the artwork, the current engine, paint-colour, paint-layers and
the merged engine (my own run in out/paint/review-eye), side by side.  Adapted from diag/paint/judgeA/compare.py.

    python diag/paint/review-eye/cmp.py <case> <name> <fx0> <fy0> <fx1> <fy1> [--cols 3] [--width 660] [--kind render|preview]

Several boxes in one process:  cmp.py <case> --many name:fx0,fy0,fx1,fy1 name:...
Output: diag/paint/review-eye/cmp_<case>_<name>.png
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

ENGINES = [("current engine (satin)", "satin"), ("paint-colour", "paint-colour"), ("paint-layers", "paint-layers"),
           ("MERGED engine (engines/paint)", "review-eye")]


def sheet(case, rgb, design, name, box, cols, W, kind, engines):
    ys, xs = np.nonzero(design)
    h, w = design.shape
    fx0, fy0, fx1, fy1 = box
    tiles = []
    for label, folder in engines:
        f = ROOT / "out" / "paint" / folder / (case["name"] + ("_paint_render.png" if kind == "render" else "_preview.png"))
        if not f.exists():
            print("missing", f)
            continue
        pv = Image.open(f).convert("RGB")
        k = pv.width / w
        bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
        bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
        if not tiles:
            tiles.append(("artwork", Image.fromarray(rgb).resize(pv.size, Image.LANCZOS).crop(bb)))
        tiles.append((label, pv.crop(bb)))
    scaled = [(label, im.resize((W, int(round(im.height * W / im.width))), Image.LANCZOS)) for label, im in tiles]
    H = scaled[0][1].height
    rows = (len(scaled) + cols - 1) // cols
    out = Image.new("RGB", (cols * W + (cols + 1) * 8, rows * (H + 30) + 8), "white")
    dr = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=20)
    for i, (label, im) in enumerate(scaled):
        x = 8 + (i % cols) * (W + 8)
        y = 4 + (i // cols) * (H + 30)
        dr.text((x + 2, y), label, fill="black", font=font)
        out.paste(im, (x, y + 26))
    dest = Path(__file__).resolve().parent / ("cmp_%s_%s.png" % (case["name"], name))
    out.save(dest)
    print(dest.name, out.size, "mm per panel width: %.1f" % ((fx1 - fx0) * (xs.max() - xs.min()) / pb.PPM))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("name", nargs="?")
    ap.add_argument("box", nargs="*", type=float)
    ap.add_argument("--many", nargs="*", default=[])
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--width", type=int, default=660)
    ap.add_argument("--kind", default="render")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == a.case][0]
    rgb, design = pb.target(case)
    engines = [e for e in ENGINES if not a.only or e[1] in a.only.split(",")]
    jobs = [(a.name, a.box)] if a.name else []
    for m in a.many:
        n, b = m.split(":")
        jobs.append((n, [float(v) for v in b.split(",")]))
    for n, b in jobs:
        sheet(case, rgb, design, n, b, a.cols, a.width, a.kind, engines)


if __name__ == "__main__":
    main()
