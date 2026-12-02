"""Reviewer: qa.py pull table on synthetic satin columns with a known answer.
The drawn bar is rasterised the way the reference does it (cv2.fillPoly of the polygon in px = mm * PPM),
so the test does not add a pixel of its own. Stitch spacing is given per same-side pair (0.40 = baseline)."""
import math, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
PAL = [(200, 0, 0), (0, 0, 200)]
def bar(shape, c, ang, length, width):
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    d, n = np.array([ca, sa]), np.array([-sa, ca])
    poly = np.array([np.array(c) + d * a * length / 2 + n * b * width / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [np.round(poly * P).astype(np.int32)], 1)
    return m > 0
def satin(c, ang, length, stitch_len, pair=0.4, split=None):
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    d, n = np.array([ca, sa]), np.array([-sa, ca])
    pts = []
    for i in range(int(length / (pair / 2)) + 1):
        p = np.array(c) + d * (-length / 2 + i * pair / 2) + n * (1 if i % 2 == 0 else -1) * stitch_len / 2
        if split and pts:
            q = np.array(pts[-1]); pts.append(tuple(q + (p - q) * split[i % len(split)]))
        pts.append(tuple(p))
    return [list(map(float, p)) for p in pts]
shape = (int(40 * P), int(40 * P))
W = (0.5, 0.85, 1.1, 1.35, 1.75, 2.5, 3.7, 5.5)
def read(w, ang, c, **kw):
    lab = np.full(shape, -1, np.int32); lab[bar(shape, (20, 20), ang, 26, w)] = 0
    blk = satin((20, 20), ang, 22, w + 2 * c, **kw)
    plan = qa.Plan([dict(rgb=PAL[0], blocks=[blk])], np.zeros(2), PAL)
    t = qa.pull_from_plan(lab, plan, P)
    got = [(x["drawn_mm"], x["n"], x.get("over_median")) for x in t["bins"] if x["n"]]
    return got, len(blk) - 1, np.bincount(plan.kind, minlength=3).tolist(), t["satin_stitches"], t["dropped_at_junctions"]
print("A. straight columns, pair spacing 0.40: reading minus truth (mm), by drawn width", W)
worst = 0
for c in (0.0, 0.13, 0.25, 0.40):
    for ang in (0, 17, 30, 45, 90):
        cells = []
        for w in W:
            got, n, kinds, meas, drop = read(w, ang, c)
            best = max(got, key=lambda g: g[1]) if got else None
            if best and best[2] is not None:
                cells.append("%+.2f" % (best[2] - c)); worst = max(worst, abs(best[2] - c))
            else:
                cells.append("none(%d/%d)" % (meas, n))
        print("   true %+.2f angle %2d: %s" % (c, ang, "  ".join(cells)))
print("   worst absolute error where a reading was given: %.2f mm" % worst)
print("\nB. the same 2.5 mm column (true +0.13) with other stitch settings")
for label, w, kw in (("pair spacing 0.36", 2.5, dict(pair=0.36)), ("pair spacing 0.40", 2.5, dict(pair=0.40)), ("pair spacing 0.50", 2.5, dict(pair=0.50)),
                     ("pair spacing 0.60", 2.5, dict(pair=0.60)), ("pair spacing 0.66", 2.5, dict(pair=0.66)), ("pair spacing 0.70", 2.5, dict(pair=0.70)),
                     ("pair spacing 0.60 on a 1.1 mm column", 1.1, dict(pair=0.60)), ("pair spacing 0.70 on a 1.1 mm column", 1.1, dict(pair=0.70)),
                     ("5.5 mm column, every stitch split at 38/50/62 %", 5.5, dict(pair=0.40, split=(0.38, 0.5, 0.62)))):
    got, n, kinds, meas, drop = read(w, 0, 0.13, **kw)
    print("   %-48s stitches %4d  run/satin/fill %-14s measured %4d  dropped %3d  bins %s" % (label, n, kinds, meas, drop, got))
