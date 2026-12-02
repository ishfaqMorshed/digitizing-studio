"""Scratch: why do exposure.py (engine-labelled links) and qa.py disagree? explore_conn2.py <run> <case>"""
import sys, json
sys.path.insert(0, "."); sys.path.insert(0, "diag/sequencing")
import numpy as np, cv2
from scipy import ndimage as ndi
from pathlib import Path
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = 16
run, case = sys.argv[1], sys.argv[2]
c = qa.load_cases()[case]
lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
data = json.loads(open("%s/%s_stitches.json" % (run, case)).read())
shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
plan = qa.Plan(data["colours"], shift, pal)
seqmap = qa.stitch_sim(lab.shape, plan, P)
col_of = np.concatenate([plan.col, [-1]])
top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
segs = json.loads((Path(run) / (case + "_segs.json")).read_text())
# replicate exposure.py's exposed samples (engine frame == stitches.json frame)
allp = np.vstack([np.array(pts) for ps in segs for blk in ps for _, pts in blk])
W, H = int((allp[:, 0].max() + 3) * P), int((allp[:, 1].max() + 3) * P)
px = lambda pts: np.round(np.array(pts) * P).astype(np.int32)
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
layers = []
for ps in segs:
    layer = np.zeros((H, W), np.uint8)
    for blk in ps:
        for k, pts in blk:
            if k == "s": cv2.polylines(layer, [px(pts)], False, 1, thickness=2)
    layers.append(cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0)
later = [None] * len(segs); acc = np.zeros((H, W), bool)
for n in range(len(segs) - 1, -1, -1):
    later[n] = acc.copy(); acc |= layers[n]
tot = dict(n=0, tol=0, own_under=0, covered_by_stitch=0, mine=0)
for n, ps in enumerate(segs):
    flat = [(k, pts) for blk in ps for k, pts in blk]
    tlast = np.zeros((H, W), np.int32); tfirst = np.zeros((H, W), np.int32); th = int(round(0.35 * P))
    for t, (k, pts) in enumerate(flat, 1):
        if k == "s": cv2.polylines(tlast, [px(pts)], False, t, thickness=th)
    for t in range(len(flat), 0, -1):
        k, pts = flat[t - 1]
        if k == "s": cv2.polylines(tfirst, [px(pts)], False, t, thickness=th)
    ci = bench.nearest(pal, data["colours"][n]["rgb"])
    far = ndi.distance_transform_edt(lab != ci) / P > qa.TOL
    for t, (k, pts) in enumerate(flat, 1):
        if k != "l": continue
        a = np.array(pts, float); seg = np.hypot(*np.diff(a, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)])
        if cum[-1] < 1e-6: continue
        s = np.arange(0.025, cum[-1], 0.05); xs, ys = np.interp(s, cum, a[:, 0]), np.interp(s, cum, a[:, 1])
        ix, iy = np.clip(np.round(xs * P).astype(int), 0, W - 1), np.clip(np.round(ys * P).astype(int), 0, H - 1)
        lat = later[n][iy, ix]; oa = ~lat & (tlast[iy, ix] > t); oo = ~lat & ~oa & (tfirst[iy, ix] > 0) & (tfirst[iy, ix] < t)
        ex = ~lat & ~oa & ~oo
        if not ex.any(): continue
        # the same points in the reference raster frame
        jx = np.clip(np.round((xs[ex] + shift[0]) * P).astype(int), 0, lab.shape[1] - 1); jy = np.clip(np.round((ys[ex] + shift[1]) * P).astype(int), 0, lab.shape[0] - 1)
        tot["n"] += ex.sum()
        near_own = ~far[jy, jx]
        under_own = col_of[seqmap[jy, jx]] == ci
        tot["tol"] += near_own.sum()
        tot["own_under"] += (~near_own & under_own).sum()
        tot["mine"] += (~near_own & ~under_own).sum()
print(run, {k: round(v * 0.05, 1) for k, v in tot.items()})
print("  n = exposure.py exposed mm; tol = of those within 0.3 mm of own-colour artwork; own_under = of the rest, stitch sim has own thread there; mine = left")
