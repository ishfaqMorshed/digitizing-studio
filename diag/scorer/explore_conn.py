"""Scratch: where is the exposed run thread? Draws it on the artwork. explore_conn.py <run> <case>"""
import sys, json
sys.path.insert(0, ".")
import numpy as np, cv2
from scipy import ndimage as ndi
from PIL import Image
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
run, case = sys.argv[1], sys.argv[2]
c = qa.load_cases()[case]
lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
data = json.loads(open("%s/%s_stitches.json" % (run, case)).read())
shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
plan = qa.Plan(data["colours"], shift, pal)
seqmap = qa.stitch_sim(lab.shape, plan, P)
ys, xs = np.where(lab != -1); origin = (xs.min() / P, ys.min() / P)
r = qa.connectors(lab, plan, seqmap, pal, P, ref, origin)
print(json.dumps({k: v for k, v in r.items()}, indent=1))
print("kinds: run %d satin %d fill %d" % ((plan.kind == 0).sum(), (plan.kind == 1).sum(), (plan.kind == 2).sum()))
# picture
cols = np.array([(221, 221, 221)] + [tuple(x) for x in pal], np.uint8)
col_of = np.concatenate([plan.col, [-1]])
img = cols[col_of[seqmap] + 1].copy()
img = (0.5 * img + 0.5 * 255).astype(np.uint8)
h, w = lab.shape
far = {}
for i in np.nonzero(plan.kind == 0)[0]:
    L = plan.len[i]
    if L < 1e-6: continue
    k = int(plan.col[i])
    if k not in far: far[k] = ndi.distance_transform_edt(lab != k) / P > qa.TOL
    n = max(1, int(round(L / 0.1))); t = (np.arange(n) + 0.5) / n
    x = plan.a[i, 0] + (plan.b[i, 0] - plan.a[i, 0]) * t; y = plan.a[i, 1] + (plan.b[i, 1] - plan.a[i, 1]) * t
    ix = np.clip(np.round(x * P).astype(int), 0, w - 1); iy = np.clip(np.round(y * P).astype(int), 0, h - 1)
    ex = (seqmap[iy, ix] < i) & (col_of[seqmap[iy, ix]] != k) & far[k][iy, ix]
    for xx, yy in zip(ix[ex], iy[ex]):
        cv2.circle(img, (int(xx), int(yy)), 4, (255, 0, 255), -1)
Image.fromarray(img).save("diag/scorer/conn_%s_%s.png" % (run.replace("/", "_"), case))
