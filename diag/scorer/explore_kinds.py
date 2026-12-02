"""Scratch: picture of stitch kinds (run red, satin blue, fill green). explore_kinds.py <run> <case> [x0 y0 x1 y1 mm]"""
import sys, json
sys.path.insert(0, ".")
import numpy as np
from PIL import Image, ImageDraw
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
run, case = sys.argv[1], sys.argv[2]
c = qa.load_cases()[case]
lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
data = json.loads(open("%s/%s_stitches.json" % (run, case)).read())
shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
plan = qa.Plan(data["colours"], shift, pal)
box = [float(v) for v in sys.argv[3:7]] if len(sys.argv) > 6 else [0, 0, lab.shape[1] / P, lab.shape[0] / P]
S = 1400 / (box[2] - box[0])
img = Image.new("RGB", (1400, int((box[3] - box[1]) * S)), "white"); d = ImageDraw.Draw(img)
colr = {0: (230, 0, 0), 1: (40, 80, 255), 2: (0, 150, 60)}
for k in (2, 1, 0):
    for i in np.nonzero(plan.kind == k)[0]:
        a, b = plan.a[i], plan.b[i]
        d.line([((a[0] - box[0]) * S, (a[1] - box[1]) * S), ((b[0] - box[0]) * S, (b[1] - box[1]) * S)], fill=colr[k], width=2 if k else 3)
img.save("diag/scorer/kinds_%s_%s.png" % (run.replace("/", "_"), case))
for k, nm in ((0, "run"), (1, "satin"), (2, "fill")):
    s = plan.kind == k
    print("%-5s %6d stitches %8.0f mm, median length %.2f" % (nm, s.sum(), plan.len[s].sum(), np.median(plan.len[s]) if s.any() else 0))
