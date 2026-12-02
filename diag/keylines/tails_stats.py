#!/usr/bin/env python3
"""What does clean_tails remove? tails_stats.py <trace_dir> [case]  (uses lab_before_tails.npy / lab_after_tails.npy)"""
import sys, json
import numpy as np
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
PPM = 16
d = sys.argv[1]
a, b = np.load(d + "/lab_before_tails.npy"), np.load(d + "/lab_after_tails.npy")
ch = a != b
print("changed px area mm2:", round(ch.sum() / PPM ** 2, 2))
for k in np.unique(a[ch]):
    m = a == k
    dt = ndi.distance_transform_edt(m)
    lb, n = ndi.label(ch & m, structure=np.ones((3, 3)))
    rows = []
    for i, sl in enumerate(ndi.find_objects(lb), 1):
        p = lb[sl] == i
        sk = skeletonize(p)
        w = 2 * dt[sl][sk] / PPM
        to = np.unique(b[sl][p], return_counts=True)
        rows.append(dict(area=round(p.sum() / PPM ** 2, 2), length=round(sk.sum() / PPM, 1), wmed=round(float(np.median(w)), 2) if w.size else 0,
                         wmax=round(float(w.max()), 2) if w.size else 0, x=round(sl[1].start / PPM, 1), y=round(sl[0].start / PPM, 1),
                         given_to={int(t): int(c) for t, c in zip(*to)}))
    rows.sort(key=lambda r: -r["length"])
    print("colour", int(k), "pieces removed:", n, "total area", round(sum(r["area"] for r in rows), 2), "total length", round(sum(r["length"] for r in rows), 1))
    L = np.array([r["length"] for r in rows]); W = np.array([r["wmed"] for r in rows])
    print("  length mm: min %.1f median %.1f max %.1f ; median width mm: min %.2f median %.2f max %.2f" % (L.min(), np.median(L), L.max(), W.min(), np.median(W), W.max()))
    print("  pieces with median width >= 0.3 mm:", int((W >= 0.3).sum()), " >= 0.4:", int((W >= 0.4).sum()), " length>=5mm:", int((L >= 5).sum()))
    for r in rows[:12]:
        print("   ", r)
