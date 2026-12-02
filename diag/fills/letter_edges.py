#!/usr/bin/env python3
"""Who draws the edge of the silver letters in the stitch-out? Walk the simulated silver region's
boundary (inside the artwork's letter area) and record which object lies on the other side of it.
Usage: letter_edges.py <capture tag> <case> <colour index of the letters>"""
import sys
from pathlib import Path
import numpy as np
from collections import Counter
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
tag, case, ci = sys.argv[1], sys.argv[2], int(sys.argv[3])
cap, lab, pal, shift, ppm = A.load(tag, case)
top = A.bench.simulate(lab.shape, cap["colours"], shift, pal, ppm)
kind = np.load(ROOT / "diag" / "fills" / ("kind_%s_%s.npy" % (tag, case)))
KN = {0: "none", 1: "tatami", 2: "blob satin", 3: "line satin", 4: "link"}
sil = top == ci
ring = ndi.binary_dilation(sil, iterations=1) & ~sil            # 1 px outside the stitched silver
near_art = ndi.binary_dilation(lab == ci, iterations=int(0.8 * ppm))
ring &= near_art
names = {-1: "fabric"}
for i, c in enumerate(pal): names[i] = "#%02x%02x%02x" % tuple(c)
cnt = Counter()
for y, x in zip(*np.nonzero(ring)):
    cnt[(names[int(top[y, x])], KN[int(kind[y, x])])] += 1
tot = sum(cnt.values())
print("stitched outline of colour %s: %.0f mm" % (names[ci], tot / ppm))
for k, v in cnt.most_common(8):
    print("   %5.1f%%  bounded by %-8s %s" % (100 * v / tot, k[0], k[1]))
# and the silver side itself: what kind of object is the silver at its own boundary
inner = sil & ndi.binary_dilation(~sil, iterations=1) & near_art
c2 = Counter(KN[int(k)] for k in kind[inner])
print("   the silver thread at that outline is:", {k: "%.0f%%" % (100 * v / inner.sum()) for k, v in c2.most_common()})
