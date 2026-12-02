#!/usr/bin/env python3
"""List the worst spots where a given kind of object put the wrong thread on top.
Usage: spots.py <engine> <case> <kind 1 tatami|2 blob|3 stroke|4 link> [artcolour index] [topcolour index]"""
import sys, importlib.util
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
engine, case, k = sys.argv[1], sys.argv[2], int(sys.argv[3])
cap, lab, pal, shift, ppm = A.load(engine, case)
top = A.bench.simulate(lab.shape, cap["colours"], shift, pal, ppm)
kind = np.load(ROOT / "diag" / "fills" / ("kind_%s_%s.npy" % (engine, case)))
edges = np.zeros(lab.shape, bool)
edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
edges[1:] |= lab[1:] != lab[:-1]
depth = ndi.distance_transform_edt(~edges) / ppm
m = (lab != -1) & (top != lab) & (top != -1) & (kind == k)
if len(sys.argv) > 4: m &= lab == int(sys.argv[4])
if len(sys.argv) > 5: m &= top == int(sys.argv[5])
deep = m & (depth > 0.3)
lbl, n = ndi.label(m)
rows = []
for i, sl in enumerate(ndi.find_objects(lbl), 1):
    mm = lbl[sl] == i
    d = (deep[sl] & mm).sum() / ppm ** 2
    if d > 0.15:
        rows.append((d, mm.sum() / ppm ** 2, depth[sl][mm].max(), sl[1].start / ppm, sl[0].start / ppm, sl[1].stop / ppm, sl[0].stop / ppm))
rows.sort(reverse=True)
print("pal", list(enumerate(pal)))
print("beyond0.3  total   maxdepth   bbox(mm) x0 y0 x1 y1")
for r in rows[:20]:
    print("%7.2f %7.2f %7.2f     %.1f %.1f %.1f %.1f" % r)
