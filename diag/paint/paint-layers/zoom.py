"""Scratch: stitches over the tone map (as read back from the vector), zoomed. zoom.py <run prefix> x0 y0 x1 y1 (mm in the stitch-plan frame)"""
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
src = ROOT / sys.argv[1]
x0, y0, x1, y1 = (float(v) for v in sys.argv[2:6])
lab, pal, _ = eng.read_svg(str(src) + "_vector.svg", 127, 127, set())
d = json.loads(open(str(src) + "_stitches.json").read())
Z = 40
P = eng.PPM
crop = lab[int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
img = Image.fromarray(cols[crop + 1]).resize((int((x1 - x0) * Z), int((y1 - y0) * Z)), Image.NEAREST)
img = Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), 0.45)
dr = ImageDraw.Draw(img)
for col in d["colours"]:
    for b in col["blocks"]:
        a = np.array(b)
        if a[:, 0].max() < x0 or a[:, 0].min() > x1 or a[:, 1].max() < y0 or a[:, 1].min() > y1:
            continue
        dr.line([((x - x0) * Z, (y - y0) * Z) for x, y in b], fill=tuple(int(v * 0.8) for v in col["rgb"]), width=2)
img.save(ROOT / "diag/paint/paint-layers/zoom.png")
print(img.size)
