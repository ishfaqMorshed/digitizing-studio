"""Scratch: run one case through my engine and draw the stitch plan large, joining runs in magenta (shown part) /
green (hidden or on own colour), block starts circled. Usage: view.py [case] [x0 y0 x1 y1 in mm ...]"""
import sys, json, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
eng.DEBUG = True
eng.PAINT_LOG = []
case = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
c = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text())}[case]
out = ROOT / "diag/paint/paint-layers/run" / case
out.parent.mkdir(exist_ok=True)
t0 = time.time()
sheet = eng.digitize(str(ROOT / c["image"]), str(out), **c["args"])
print("seconds %.1f  stitches %d  trims %d" % (time.time() - t0, sheet["stitches"], sheet["trims"]))
d = json.loads(open(str(out) + "_stitches.json").read())
S = 20
pts = np.vstack([np.array(b) for col in d["colours"] for b in col["blocks"]])
W, H = int(pts[:, 0].max() * S) + 40, int(pts[:, 1].max() * S) + 40
img = Image.new("RGB", (W, H), (221, 221, 221))
dr = ImageDraw.Draw(img)
for col in d["colours"]:
    for b in col["blocks"]:
        dr.line([(x * S, y * S) for x, y in b], fill=tuple(col["rgb"]), width=7)
tot_flat = tot_tex = 0
for rgb, link, flat, tex in eng.PAINT_LOG:
    tot_flat += flat; tot_tex += tex
    dr.line([(x * S, y * S) for x, y in link], fill=(255, 0, 255) if (flat + tex) > 0.2 else (0, 220, 0), width=3)
for i, col in enumerate(d["colours"]):
    for b in col["blocks"]:
        x, y = b[0]
        dr.ellipse([x * S - 9, y * S - 9, x * S + 9, y * S + 9], outline=(255, 255, 0), width=3)
print("joins %d, shown on flat %.1f mm, shown in texture %.1f mm, joins that show %d" % (
    len(eng.PAINT_LOG), tot_flat, tot_tex, sum(1 for r in eng.PAINT_LOG if r[2] + r[3] > 0.2)))
boxes = [float(v) for v in sys.argv[2:]]
if not boxes:
    boxes = [22, 40, 62, 75, 0, 0, 62, 36, 62, 52, 104, 86]
for i in range(0, len(boxes), 4):
    x0, y0, x1, y1 = (int(v * S) for v in boxes[i:i + 4])
    img.crop((x0, y0, x1, y1)).save(ROOT / ("diag/paint/paint-layers/view_%d.png" % (i // 4)))
