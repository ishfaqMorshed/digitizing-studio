#!/usr/bin/env python3
"""Thread laid per mm2 of fabric, from a stitch plan: python density.py <stitches.json> [...]
1 mm cells; prints the share of covered cells over 16, 20 and 25 mm of thread per mm2, the 99th percentile and the
maximum, and needle penetrations per mm2 (99th percentile, maximum, cells with 12 or more)."""
import json
import sys
import numpy as np

for f in sys.argv[1:]:
    d = json.load(open(f))
    pts = [np.array(b, float) for c in d["colours"] for b in c["blocks"] if len(b) > 1]
    allp = np.vstack(pts)
    x0, y0 = allp.min(axis=0) - 1
    W, H = (np.ceil(allp.max(axis=0) - [x0, y0]) + 2).astype(int)
    length = np.zeros((H, W))
    holes = np.zeros((H, W))
    for b in pts:
        seg = np.diff(b, axis=0)
        ln = np.hypot(seg[:, 0], seg[:, 1])
        n = np.maximum(1, np.ceil(ln / 0.25).astype(int))
        for (a, s, l, k) in zip(b[:-1], seg, ln, n):
            t = (np.arange(k) + 0.5) / k
            xs = (a[0] + s[0] * t - x0).astype(int)
            ys = (a[1] + s[1] * t - y0).astype(int)
            np.add.at(length, (ys, xs), l / k)
        np.add.at(holes, ((b[:, 1] - y0).astype(int), (b[:, 0] - x0).astype(int)), 1)
    cov = length > 0.5
    v = length[cov]
    h = holes[cov]
    print("%-70s cells %5d | thread mm/mm2: >16 %.2f%%  >20 %.2f%%  >25 %.2f%%  p99 %.1f  max %.1f | holes/mm2: p99 %.0f max %.0f  >=12: %.2f%%  >=20: %d cells" % (
        f[-70:], cov.sum(), 100 * (v > 16).mean(), 100 * (v > 20).mean(), 100 * (v > 25).mean(), np.percentile(v, 99), v.max(),
        np.percentile(h, 99), h.max(), 100 * (h >= 12).mean(), int((h >= 20).sum())))
