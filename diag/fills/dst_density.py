#!/usr/bin/env python3
"""Thread density of any DST on a 1 mm grid (same rule as bench.density, but the 'design' is every
cell holding at least 2.5 mm of thread, so files can be compared without a reference vector)."""
import sys, math
import numpy as np, pyembroidery as pe
for path in sys.argv[1:]:
    p = pe.read(path)
    segs, prev = [], None
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            if prev is not None:
                segs.append((prev[0], prev[1], x / 10, y / 10))
            prev = (x / 10, y / 10)
        else:
            prev = None
    s = np.array(segs)
    x0, y0 = s[:, [0, 2]].min() - 1, s[:, [1, 3]].min() - 1
    ww, hh = int(s[:, [0, 2]].max() - x0 + 2), int(s[:, [1, 3]].max() - y0 + 2)
    thread = np.zeros((hh, ww))
    L = np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1])
    for (ax, ay, bx, by), l in zip(s, L):
        if l <= 0: continue
        n = max(1, int(l / 0.25)); t = (np.arange(n) + 0.5) / n
        np.add.at(thread, ((ay + (by - ay) * t - y0).astype(int), (ax + (bx - ax) * t - x0).astype(int)), l / n)
    ins = thread >= 2.5
    t = thread[ins]
    print("%s: stitches %d, >7mm %d, max stitch %.1f | cells %d, median %.1f, p90 %.1f, p99 %.1f mm/mm2, >16: %.2f%%, >12: %.2f%%, total thread %.0f mm"
          % (path.split("/")[-1], len(L), (L > 7).sum(), L.max(), ins.sum(), np.median(t), np.percentile(t, 90), np.percentile(t, 99), 100 * (t > 16).mean(), 100 * (t > 12).mean(), L.sum()))
