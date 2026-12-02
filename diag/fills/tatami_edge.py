#!/usr/bin/env python3
"""Edge fidelity of each tatami fill against ITS OWN polygon (so sequencing does not matter):
how much of the polygon the top rows leave uncovered, and how far that reaches in from the edge,
split by the angle between the edge and the stitch rows.
Usage: tatami_edge.py <engine> <case>"""
import sys, pickle, math
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from shapely import wkb
ROOT = Path(__file__).resolve().parents[2]
engine, case = sys.argv[1], sys.argv[2]
cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (engine, case)), "rb"))
PPM = 32
tot = dict(par=[0, 0, 0.0], obl=[0, 0, 0.0], perp=[0, 0, 0.0])
print("pass colour   area  angle secs  perim  uncovered_mm2  mean_gap_mm  worst_mm  spill_mm2 | uncovered by edge class (parallel<20 / oblique / >60 deg): boundary mm, uncovered mm2")
for n, p in enumerate(cap["passes"]):
    for o in p["objs"]:
        if o["kind"] != "tatami":
            continue
        poly = wkb.loads(o["poly"])
        tops = [f for f in o["fills"] if f["top"]]
        if not tops:
            continue
        ang = tops[0]["angle"]
        minx, miny, maxx, maxy = poly.bounds
        ox, oy = minx - 1.5, miny - 1.5
        W, H = int((maxx - minx + 3) * PPM), int((maxy - miny + 3) * PPM)
        m = np.zeros((H, W), np.uint8)
        px = lambda a: np.round((np.array(a) - [ox, oy]) * PPM * 16).astype(np.int32)
        for g in getattr(poly, "geoms", [poly]):
            cv2.fillPoly(m, [px(g.exterior.coords)], 1, shift=4)
            for r in g.interiors:
                cv2.fillPoly(m, [px(r.coords)], 0, shift=4)
        layer = np.zeros((H, W), np.uint8)
        for f in tops:
            for b in f["blocks"]:
                cv2.polylines(layer, [np.round((np.array(b) - [ox, oy]) * PPM).astype(np.int32)], False, 1, thickness=int(0.125 * PPM))
        r = int(0.2 * PPM)
        cov = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
        m = m > 0
        dt = ndi.distance_transform_edt(m) / PPM
        unc = m & ~cov
        spill = cov & ~m
        # edge normal from the gradient of a smoothed signed distance; rows run along `ang`
        sd = ndi.gaussian_filter(dt - ndi.distance_transform_edt(~m) / PPM, 0.15 * PPM)
        gy, gx = np.gradient(sd)
        nang = np.degrees(np.arctan2(gy, gx))                     # normal direction
        tang = (nang + 90 - ang) % 180                             # edge tangent relative to rows
        rel = np.minimum(tang, 180 - tang)                         # 0 = edge parallel to rows
        band = m & (dt <= 1.5 / PPM * 1.0 + 1.0 / PPM)             # boundary pixels (about 1 px ring)
        cls = np.where(rel < 20, 0, np.where(rel < 60, 1, 2))
        per = [(band & (cls == k)).sum() / PPM for k in range(3)]
        un = [(unc & (cls == k)).sum() / PPM ** 2 for k in range(3)]
        perim = poly.length
        for k, key in enumerate(("par", "obl", "perp")):
            tot[key][0] += per[k]; tot[key][2] += un[k]
        print("%d %-8s %6.1f %5d %4d %6.1f %10.2f %10.3f %9.2f %9.2f | %5.0f %5.2f / %5.0f %5.2f / %5.0f %5.2f" % (
            n, p["name"], poly.area, ang, len(tops[0]["sections"]), perim, unc.sum() / PPM ** 2, unc.sum() / PPM ** 2 / perim,
            dt[unc].max() if unc.any() else 0, spill.sum() / PPM ** 2, per[0], un[0], per[1], un[1], per[2], un[2]))
print("TOTAL by edge class: ", {k: "boundary %.0f mm, uncovered %.1f mm2, mean gap %.3f mm" % (v[0], v[2], v[2] / max(v[0], 1e-9)) for k, v in tot.items()})
