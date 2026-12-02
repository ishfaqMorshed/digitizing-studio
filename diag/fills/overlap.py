#!/usr/bin/env python3
"""How much do fill objects of different passes overlap each other (the under-lap), and what is on
top there in the end? Usage: overlap.py <capture tag> <case>"""
import sys, pickle
from pathlib import Path
import numpy as np, cv2
from shapely import wkb
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
tag, case = sys.argv[1], sys.argv[2]
cap, lab, pal, shift, ppm = A.load(tag, case)
top = A.bench.simulate(lab.shape, cap["colours"], shift, pal, ppm)
import os
kf = ROOT / "diag" / "fills" / ("kind_%s_%s.npy" % (tag, case))
if not kf.exists():
    os.system('"%s" "%s" %s %s > /dev/null' % (sys.executable, ROOT / "diag" / "fills" / "attribute.py", tag, case))
kind = np.load(kf)
count = np.zeros(lab.shape, np.uint8)
act = [p for p in cap["passes"] if p["objs"]]
for p in act:
    m = np.zeros(lab.shape, np.uint8)
    for o in p["objs"]:
        if o["kind"] not in ("tatami", "blob"):
            continue
        poly = wkb.loads(o["poly"])
        px = lambda a: np.round((np.array(a) + shift) * ppm * 16).astype(np.int32)
        tmp = np.zeros(lab.shape, np.uint8)
        for g in getattr(poly, "geoms", [poly]):
            cv2.fillPoly(tmp, [px(g.exterior.coords)], 1, shift=4)
            for r in g.interiors:
                cv2.fillPoly(tmp, [px(r.coords)], 0, shift=4)
        m |= tmp
    count += m
design = lab != -1
n = design.sum()
two = count >= 2; three = count >= 3
print("%s %s: fill polygons cover %.0f mm2; two or more fills stacked on %.0f mm2 (%.1f%% of the design), three or more on %.1f mm2"
      % (tag, case, (count >= 1).sum() / ppm**2, two.sum() / ppm**2, 100 * two.sum() / n, three.sum() / ppm**2))
print("   of the stacked area: a line satin ends up on top of %.0f mm2 (fill+fill+line = 3 layers), a fill is on top of %.0f mm2"
      % ((two & (kind == 3)).sum() / ppm**2, (two & ((kind == 1) | (kind == 2))).sum() / ppm**2))
