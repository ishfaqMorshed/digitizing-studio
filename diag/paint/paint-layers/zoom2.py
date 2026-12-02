"""Scratch: one pass's needle points (dots) over the tone map. zoom2.py <run prefix> <pass> x0 y0 x1 y1"""
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
src = ROOT / sys.argv[1]
w = int(sys.argv[2])
x0, y0, x1, y1 = (float(v) for v in sys.argv[3:7])
lab, pal, _ = eng.read_svg(str(src) + "_vector.svg", 127, 127, set())
d = json.loads(open(str(src) + "_stitches.json").read())
Z, P = 60, eng.PPM
crop = lab[int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
img = Image.fromarray(cols[crop + 1]).resize((int((x1 - x0) * Z), int((y1 - y0) * Z)), Image.NEAREST)
img = Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), 0.5)
dr = ImageDraw.Draw(img)
col = d["colours"][w - 1]
for b in col["blocks"]:
    a = np.array(b)
    if a[:, 0].max() < x0 or a[:, 0].min() > x1 or a[:, 1].max() < y0 or a[:, 1].min() > y1:
        continue
    pts = [((x - x0) * Z, (y - y0) * Z) for x, y in b]
    dr.line(pts, fill=(255, 0, 0), width=1)
    for i, (x, y) in enumerate(pts):
        if 0 <= x < img.width and 0 <= y < img.height:
            dr.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(0, 0, 160))
img.save(ROOT / "diag/paint/paint-layers/zoom2.png")
print(img.size, col["name"], col["rgb"])
