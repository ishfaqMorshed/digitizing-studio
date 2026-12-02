#!/usr/bin/env python3
"""Who is responsible for bare fabric? A bare pixel lying inside the polygon of a fill object of its
own colour is the fill's fault (rows did not reach it); otherwise the area was left to line work.
Usage: bare_src.py <capture tag> <case>"""
import sys, pickle
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from shapely import wkb
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
tag, case = sys.argv[1], sys.argv[2]
cap, lab, pal, shift, ppm = A.load(tag, case)
top = A.bench.simulate(lab.shape, cap["colours"], shift, pal, ppm)
bare = (lab != -1) & (top == -1)
n = (lab != -1).sum()
masks = {"tatami": np.zeros(lab.shape, np.uint8), "blob": np.zeros(lab.shape, np.uint8)}
act = [p for p in cap["passes"] if p["objs"]]
for p, c in zip(act, cap["colours"]):
    ci = A.bench.nearest(pal, c["rgb"])
    for o in p["objs"]:
        if o["kind"] not in masks:
            continue
        poly = wkb.loads(o["poly"])
        tmp = np.zeros(lab.shape, np.uint8)
        px = lambda a: np.round((np.array(a) + shift) * ppm * 16).astype(np.int32)
        for g in getattr(poly, "geoms", [poly]):
            cv2.fillPoly(tmp, [px(g.exterior.coords)], 1, shift=4)
            for r in g.interiors:
                cv2.fillPoly(tmp, [px(r.coords)], 0, shift=4)
        masks[o["kind"]][(tmp > 0) & (lab == ci)] = 1
t, b = bare & (masks["tatami"] > 0), bare & (masks["blob"] > 0) & ~(masks["tatami"] > 0)
rest = bare & ~t & ~b
print("%s %s: bare %.1f mm2 (%.2f%%): inside a tatami polygon of the same colour %.1f mm2 (%.2f%%), inside a blob-satin polygon %.1f mm2 (%.2f%%), "
      "in areas given to line work or to nothing %.1f mm2 (%.2f%%)" % (tag, case, bare.sum() / ppm**2, 100 * bare.sum() / n, t.sum() / ppm**2, 100 * t.sum() / n,
      b.sum() / ppm**2, 100 * b.sum() / n, rest.sum() / ppm**2, 100 * rest.sum() / n))
edges = np.zeros(lab.shape, bool); edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]; edges[1:] |= lab[1:] != lab[:-1]
depth = ndi.distance_transform_edt(~edges) / ppm
if t.any():
    print("   tatami-bare depth from the artwork edge: median %.2f mm, p95 %.2f mm; share touching the outer silhouette %.0f%%"
          % (np.median(depth[t]), np.percentile(depth[t], 95), 100 * (ndi.binary_dilation(lab == -1, iterations=6) & t).sum() / t.sum()))
