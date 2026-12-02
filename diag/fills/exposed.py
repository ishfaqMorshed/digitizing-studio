#!/usr/bin/env python3
"""Edges of the finished design that are DRAWN BY a fill (no line on top of them): for every
boundary between two thread colours in the benchmark simulation, the object stitched later owns the
edge. Reports the length owned by tatami / blob satin / line satin, and for tatami how much of it
runs within 20 degrees of the stitch rows (where row ends step along the edge).
Usage: exposed.py <capture tag> <case>"""
import sys, pickle, math
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
tag, case = sys.argv[1], sys.argv[2]
cap, lab, pal, shift, ppm = A.load(tag, case)
seq = cap["colours"]
act = [p for p in cap["passes"] if p["objs"]]
pidx = np.full(lab.shape, -1, np.int16); kind = np.zeros(lab.shape, np.uint8); ang = np.zeros(lab.shape, np.float32)
for n, (p, c) in enumerate(zip(act, seq)):
    fin = A.cover(lab.shape, c["blocks"], shift, ppm)
    pidx[fin] = n; kind[fin] = 4
    for o in p["objs"]:
        k = {"tatami": 1, "blob": 2, "stroke": 3}[o["kind"]]
        cv = A.cover(lab.shape, o["blocks"], shift, ppm)
        kind[cv] = np.maximum(kind[cv], k) if False else k
        if k == 1:
            ang[cv] = o["angle"]
top = np.full(lab.shape, -1, np.int32)
for n, c in enumerate(seq):
    top[pidx == n] = A.bench.nearest(pal, c["rgb"])
# smooth edge direction from the gradient of each colour region
res = {1: [0.0, 0.0, 0.0], 2: [0.0, 0.0, 0.0], 3: [0.0, 0.0, 0.0], 4: [0.0, 0.0, 0.0]}
by_col = {}
for dy, dx in ((0, 1), (1, 0)):
    a = top[:top.shape[0] - dy, :top.shape[1] - dx]; b = top[dy:, dx:]
    diff = a != b
    pa = pidx[:top.shape[0] - dy, :top.shape[1] - dx]; pb = pidx[dy:, dx:]
    ys, xs = np.nonzero(diff)
    for y, x in zip(ys, xs):
        if pa[y, x] >= pb[y, x]:
            oy, ox = y, x
        else:
            oy, ox = y + dy, x + dx
        k = int(kind[oy, ox])
        if k == 0:
            continue
        res[k][0] += 1
        if k == 1:
            by_col.setdefault(int(top[oy, ox]), [0, 0, []])[0] += 1
# tangent direction for tatami-owned edges via structure tensor of the owner mask
own_t = np.zeros(lab.shape, bool)
for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
    sh = np.roll(top, (dy, dx), axis=(0, 1)); shp = np.roll(pidx, (dy, dx), axis=(0, 1))
    own_t |= (top != sh) & (pidx >= shp) & (kind == 1)
tot = par = 0.0
for ci in np.unique(top[own_t]):
    m = ndi.gaussian_filter((top == ci).astype(np.float32), 0.25 * ppm)
    gy, gx = np.gradient(m)
    sel = own_t & (top == ci)
    tang = (np.degrees(np.arctan2(gy[sel], gx[sel])) + 90 - ang[sel]) % 180
    rel = np.minimum(tang, 180 - tang)
    L = sel.sum() / ppm / 1.27          # 4-connected boundary pixels over-count a diagonal by ~27%
    tot += L; par += (rel < 20).sum() / ppm / 1.27
    print("   tatami-drawn edge of #%02x%02x%02x: %.0f mm, within 20 deg of rows %.0f mm (%.0f%%)" % (*pal[ci], L, (rel < 20).sum() / ppm / 1.27, 100 * (rel < 20).mean()))
s = sum(v[0] for v in res.values())
print("%s %s: colour-to-colour edges in the stitch-out owned by: tatami %.0f%%, blob satin %.0f%%, line satin %.0f%%, travel/link %.0f%%" % (tag, case, 100 * res[1][0] / s, 100 * res[2][0] / s, 100 * res[3][0] / s, 100 * res[4][0] / s))
print("   tatami-drawn edges total %.0f mm, of which %.0f mm (%.0f%%) lie within 20 deg of the rows" % (tot, par, 100 * par / max(tot, 1e-9)))
