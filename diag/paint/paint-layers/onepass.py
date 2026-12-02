"""Scratch: draw the blocks of one pass, each block in its own colour, over a pale picture of everything else."""
import sys, json, colorsys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[3]
src = sys.argv[1]
which = [int(v) for v in sys.argv[2].split(",")]
d = json.loads((ROOT / (src + "_stitches.json")).read_text())
S = 10
pts = np.vstack([np.array(b) for c in d["colours"] for b in c["blocks"]])
W, H = int(pts[:, 0].max() * S) + 20, int(pts[:, 1].max() * S) + 20
for w in which:
    img = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    for c in d["colours"]:
        pale = tuple(int(200 + v * 0.2) for v in c["rgb"])
        for b in c["blocks"]:
            dr.line([(x * S, y * S) for x, y in b], fill=pale, width=3)
    blocks = d["colours"][w - 1]["blocks"]
    sizes = sorted((len(b) for b in blocks))
    print("pass", w, d["colours"][w - 1]["name"], "blocks", len(blocks), "sizes", sizes[:40], "...")
    for i, b in enumerate(blocks):
        col = tuple(int(v * 255) for v in colorsys.hsv_to_rgb((i * 0.381966) % 1.0, 1.0, 0.75))
        dr.line([(x * S, y * S) for x, y in b], fill=col, width=3)
        x, y = b[0]
        dr.ellipse([x * S - 7, y * S - 7, x * S + 7, y * S + 7], outline=(0, 0, 0), width=2)
    img.resize((W // 2, H // 2), Image.LANCZOS).save(ROOT / ("diag/paint/paint-layers/onepass_%d.png" % w))
