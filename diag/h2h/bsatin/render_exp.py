#!/usr/bin/env python3
"""bsatin: draw several stitch plans that share ONE coordinate frame side by side with the Embroidery
Digitizer's thread renderer (one process, no worker pool). Boxes are in that frame's mm.

    <ED>/.venv/bin/python diag/h2h/bsatin/render_exp.py --out tiger_railfix \
        --plan "Digitizer now=out/h2h/theirs/tiger_stitches.json" --plan "trial=out/h2h/x-bsatin/exp_railfix/tiger_stitches.json" \
        --box cheek=0,44,20,66 [--zoom 40] [--scale "label=sc,sx,sy"]

--scale maps a plan into the frame (x*sc+sx, y*sc+sy), e.g. to lay a Studio plan over a Digitizer one.
Writes out/h2h/x-bsatin/<out>__<box>.png
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--plan", action="append", default=[])
    ap.add_argument("--box", action="append", default=[])
    ap.add_argument("--scale", action="append", default=[])
    ap.add_argument("--zoom", type=float, default=40.0)
    a = ap.parse_args()
    scales = {s.split("=")[0]: [float(v) for v in s.split("=")[1].split(",")] for s in a.scale}
    plans = []
    for p in a.plan:
        label, path = p.split("=", 1)
        sc, sx, sy = scales.get(label, [1.0, 0.0, 0.0])
        d = json.loads((ROOT / path).read_text())
        blocks = [(tuple(int(v) for v in c["rgb"]), [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]) for c in d["colours"]]
        plans.append((label, [b for b in blocks if b[1]]))
    cloth = ed_render.fabric_for(plans[0][1])
    for spec in a.box:
        name, v = spec.split("=")
        x0, y0, x1, y1 = [float(q) for q in v.split(",")]
        z = min(a.zoom, 1500.0 / max(x1 - x0, y1 - y0, 1.0))
        w, h = int((x1 - x0) * z), int((y1 - y0) * z)
        tiles = []
        for label, blocks in plans:
            near = [(rgb, [sw for sw in sews if any(x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3 for x, y in sw)]) for rgb, sews in blocks]
            near = [b for b in near if b[1]]
            im = Image.fromarray(trueview.render_blocks(near, z, x0, y0, h, w, cloth, workers=1))
            t = Image.new("RGB", (w, h + 34), "white")
            t.paste(im, (0, 34))
            ImageDraw.Draw(t).text((8, 4), label, fill="black", font=ImageFont.load_default(size=22))
            tiles.append(t)
        out = Image.new("RGB", (sum(t.width for t in tiles) + 10 * (len(tiles) - 1), tiles[0].height), "white")
        x = 0
        for t in tiles:
            out.paste(t, (x, 0))
            x += t.width + 10
        f = ROOT / "out/h2h/x-bsatin" / ("%s__%s.png" % (a.out, name))
        out.save(f)
        print(f, out.size)


if __name__ == "__main__":
    main()
