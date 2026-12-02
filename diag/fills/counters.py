#!/usr/bin/env python3
"""Small enclosed dark shapes (letter counters, gaps between letters): artwork area vs area the
black thread ends up covering in the benchmark simulation.  Usage: counters.py <engine> <case> <colour index>"""
import sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
engine, case, ci = sys.argv[1], sys.argv[2], int(sys.argv[3])
cap, lab, pal, shift, ppm = A.load(engine, case)
top = A.bench.simulate(lab.shape, cap["colours"], shift, pal, ppm)
kind = np.load(ROOT / "diag" / "fills" / ("kind_%s_%s.npy" % (engine, case)))
KN = {0: "none", 1: "tatami", 2: "blob", 3: "stroke", 4: "link"}
lbl, n = ndi.label(lab == ci)
tl, tn = ndi.label(top == ci)
rows = []
for i, sl in enumerate(ndi.find_objects(lbl), 1):
    m = lbl[sl] == i
    a = m.sum() / ppm ** 2
    if not (1.0 <= a <= 60):
        continue
    pad = int(1.5 * ppm)
    s2 = tuple(slice(max(0, s.start - pad), min(N, s.stop + pad)) for s, N in zip(sl, lab.shape))
    m2 = lbl[s2] == i
    near = ndi.binary_dilation(m2, iterations=int(1.2 * ppm))
    st = (top[s2] == ci) & near
    # count only stitched pixels connected to this shape
    k = kind[s2][st & m2]
    kk = KN[int(np.bincount(k).argmax())] if k.size else "none"
    inter = (st & m2).sum() / ppm ** 2
    width = 2 * ndi.distance_transform_edt(m2).max() / ppm
    grow = (st.sum() / ppm ** 2 - a) / max(1e-6, (m2 & ~ndi.binary_erosion(m2)).sum() / ppm)
    rows.append((a, st.sum() / ppm ** 2, st.sum() / ppm ** 2 / a, inter / a, width, grow, kk, (sl[1].start + sl[1].stop) / 2 / ppm, (sl[0].start + sl[0].stop) / 2 / ppm))
print("art_mm2 stitched_mm2 ratio covered  maxwidth  mean_growth_mm kind   centre")
for r in sorted(rows, key=lambda r: -r[2]):
    print("%6.1f %8.1f %8.2f %6.2f %8.1f %10.2f     %-7s (%.0f, %.0f)" % r)
tot_a = sum(r[0] for r in rows); tot_s = sum(r[1] for r in rows)
print("n=%d  total art %.1f mm2  stitched %.1f mm2  (+%.0f%%)" % (len(rows), tot_a, tot_s, 100 * (tot_s / tot_a - 1)))
