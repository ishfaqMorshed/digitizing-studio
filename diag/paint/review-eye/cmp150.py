#!/usr/bin/env python3
"""Eye review: the 150 mm order (reviewer B's stress case muuu_150) from the current engine and paint-layers (reviewer B's
runs in diag/paint/judgeB/stress/) and from the merged engine (my run in diag/paint/review-eye/stress/paint).
    python diag/paint/review-eye/cmp150.py name:fx0,fy0,fx1,fy1 ..."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
case = dict(name="muuu_150", image="samples/muuu_input.png", args=dict(width_mm=150, height_mm=150))
SRC = [("current engine (satin), 150 mm", ROOT / "diag/paint/judgeB/stress/satin"), ("paint-layers, 150 mm", ROOT / "diag/paint/judgeB/stress/paint-layers"),
       ("MERGED engine, 150 mm", HERE / "stress/paint")]
rgb, design = pb.target(case)
ys, xs = np.nonzero(design); h, w = design.shape
for job in sys.argv[1:]:
    name, b = job.split(":"); fx0, fy0, fx1, fy1 = [float(v) for v in b.split(",")]
    tiles = []
    for label, d in SRC:
        pv = Image.open(d / "muuu_150_paint_render.png").convert("RGB")
        k = pv.width / w
        bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
        bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
        if not tiles:
            tiles.append(("artwork", Image.fromarray(rgb).resize(pv.size, Image.LANCZOS).crop(bb)))
        tiles.append((label, pv.crop(bb)))
    W = 1000
    sc = [(l, im.resize((W, int(round(im.height * W / im.width))), Image.LANCZOS)) for l, im in tiles]
    H = sc[0][1].height
    out = Image.new("RGB", (2 * W + 24, 2 * (H + 30) + 8), "white")
    dr = ImageDraw.Draw(out); font = ImageFont.load_default(size=20)
    for i, (l, im) in enumerate(sc):
        x = 8 + (i % 2) * (W + 8); y = 4 + (i // 2) * (H + 30)
        dr.text((x + 2, y), l, fill="black", font=font); out.paste(im, (x, y + 26))
    out.save(HERE / ("cmp_muuu_150_%s.png" % name)); print("cmp_muuu_150_%s.png" % name, out.size)
