#!/usr/bin/env python3
"""For thin artwork of one colour that is NOT that colour in the simulation: was it never stitched,
or stitched and then covered by a later pass?   why_lost.py <bench_out> <case> <hex> [maxw]"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
def load(p, n):
    s = importlib.util.spec_from_file_location(n, str(p)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
bench = load(ROOT / "bench.py", "bench"); ref = load(ROOT / "bench_ref/digitize.py", "refd")
out, case_name, hexc = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
ppm = ref.PPM
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (case.get("vector", case["name"]) + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
data = json.loads((out / (case_name + "_stitches.json")).read_text()); seq = data["colours"]
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
want = tuple(int(hexc.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
ci = bench.nearest(pal, want)
thin = np.load(str(ROOT / "diag/keylines" / ("thin_%s_%s.npy" % (case_name, "%02x%02x%02x" % tuple(pal[ci])))))
dt = ndi.distance_transform_edt(lab == ci)
from skimage.morphology import skeletonize
sk = skeletonize(thin)
# local width for every thin pixel = width at nearest skeleton pixel
idx = ndi.distance_transform_edt(~sk, return_distances=False, return_indices=True)
wloc = 2 * dt[idx[0], idx[1]] / ppm
top = bench.simulate(lab.shape, seq, shift, pal, ppm)
own = np.zeros(lab.shape, bool); last_own = -1
r = int(0.2 * ppm); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
for n, c in enumerate(seq):
    if bench.nearest(pal, c["rgb"]) != ci: continue
    layer = np.zeros(lab.shape, np.uint8)
    for b in c["blocks"]:
        cv2.polylines(layer, [np.round((np.array(b) + shift) * ppm).astype(np.int32)], False, 1, thickness=2)
    own |= cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0; last_own = n
lost = thin & (top != ci)
print("thin %s: %.1f mm2; lost %.1f mm2 (%.1f%%): never stitched %.1f mm2, stitched then covered by a later pass %.1f mm2"
      % (hexc, thin.sum() / ppm ** 2, lost.sum() / ppm ** 2, 100 * lost.sum() / thin.sum(), (lost & ~own).sum() / ppm ** 2, (lost & own).sum() / ppm ** 2))
for lo, hi in ((0, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 9)):
    sel = thin & (wloc >= lo) & (wloc < hi)
    s2 = sk & (wloc >= lo) & (wloc < hi)
    print("   artwork width %.1f-%.1f: area %.1f mm2, area recall %.0f%%; centreline %.0f mm, centreline within 0.15 mm of own thread %.0f%%"
          % (lo, hi, sel.sum() / ppm ** 2, 100 * (sel & (top == ci)).sum() / max(sel.sum(), 1), s2.sum() / ppm,
             100 * (s2 & ndi.binary_dilation(top == ci, iterations=int(0.15 * ppm))).sum() / max(s2.sum(), 1)))
