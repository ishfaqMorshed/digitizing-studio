#!/usr/bin/env python3
"""Independent measurement of thin-detail fidelity, using bench.py's own reference raster and simulation.
kl_measure.py <bench_out_dir> <case> [max_width_mm=1.3]
For every colour: the THIN part of the artwork (local width < max_width) -> length, width histogram,
recall in the stitch simulation (is that thread on top there?), and what is on top instead."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
ROOT = Path(__file__).resolve().parents[2]
def load(p, n):
    s = importlib.util.spec_from_file_location(n, str(p)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
bench = load(ROOT / "bench.py", "bench"); ref = load(ROOT / "bench_ref/digitize.py", "refd")
out, case_name = Path(sys.argv[1]), sys.argv[2]
maxw = float(sys.argv[3]) if len(sys.argv) > 3 else 1.3
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
ppm = ref.PPM
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (case.get("vector", case["name"]) + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
data = json.loads((out / (case_name + "_stitches.json")).read_text())
seq = data["colours"]
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
top = bench.simulate(lab.shape, seq, shift, pal, ppm)
names = ["#%02x%02x%02x" % tuple(c) for c in pal]
r = int(round(maxw / 2 * ppm))
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
res = {}
for ci in range(len(pal)):
    m = lab == ci
    if not m.any(): continue
    thick = cv2.dilate(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, ker), np.ones((5, 5), np.uint8)) > 0
    thin = m & ~thick
    # keep thin pieces at least 2 mm long (drop corner slivers of thick shapes)
    lb, n = ndi.label(thin, structure=np.ones((3, 3)))
    keep = np.zeros_like(thin)
    for k, sl in enumerate(ndi.find_objects(lb), 1):
        p = lb[sl] == k
        if np.hypot(*p.shape) >= 2.0 * ppm and p.sum() >= 0.3 * ppm ** 2:
            keep[sl] |= p
    thin = keep
    if thin.sum() < 2 * ppm ** 2: continue
    dt = ndi.distance_transform_edt(m)
    sk = skeletonize(thin)
    w = 2 * dt[sk] / ppm
    hist = np.histogram(w, bins=[0, 0.3, 0.5, 0.7, 0.9, 1.1, 9])[0]
    on = top[thin]
    rec = (on == ci).mean()
    inst = {("bare" if k < 0 else names[k]): round(100 * float((on == k).mean()), 1) for k in np.unique(on) if k != ci}
    # recall by centreline length: skeleton pixels where own thread is on top
    rec_len = (top[sk] == ci).mean()
    # continuity: number of separate runs of covered centreline vs number of artwork thin pieces
    n_art = ndi.label(thin, structure=np.ones((3, 3)))[1]
    cov = thin & (top == ci)
    n_cov = ndi.label(cov, structure=np.ones((3, 3)))[1]
    res[names[ci]] = dict(thin_area_mm2=round(thin.sum() / ppm ** 2, 1), centreline_mm=round(sk.sum() / ppm, 1),
                          width_hist_mm={"<0.3": int(hist[0]), "0.3-0.5": int(hist[1]), "0.5-0.7": int(hist[2]), "0.7-0.9": int(hist[3]), "0.9-1.1": int(hist[4]), ">1.1": int(hist[5])},
                          width_median=round(float(np.median(w)), 2),
                          recall_area_pct=round(100 * float(rec), 1), recall_centreline_pct=round(100 * float(rec_len), 1),
                          on_top_instead_pct=inst, artwork_pieces=int(n_art), stitched_fragments=int(n_cov))
    np.save(str(ROOT / "diag/keylines" / ("thin_%s_%s.npy" % (case_name, names[ci][1:]))), thin)
for k, v in res.items():
    wh = v["width_hist_mm"]; tot = max(1, sum(wh.values()))
    v["width_hist_pct"] = {a: round(100 * b / tot) for a, b in wh.items()}; del v["width_hist_mm"]
    print(k, json.dumps(v))
