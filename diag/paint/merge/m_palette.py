#!/usr/bin/env python3
"""Merge step 3, measurement only: the thread palette of the muuu artwork at several ordered sizes, and how it
is reached (the merges paint_palette makes, in order, with the distance of each).

    python diag/paint/merge/m_palette.py <size mm> [NAME=value ...] [image]"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
size = float(sys.argv[1])
image = "samples/muuu_input.png"
for a in sys.argv[2:]:
    if "=" in a:
        k, v = a.split("=")
        setattr(eng, k, float(v) if "." in v else int(v))
    else:
        image = a
PPM = eng.PPM
rgb, design = eng.paint_load(str(ROOT / image), size, size)
w = design.astype(np.float32)
view = cv2.GaussianBlur(rgb * w[..., None], (0, 0), eng.PAINT_VIEW * PPM) / np.maximum(cv2.GaussianBlur(w, (0, 0), eng.PAINT_VIEW * PPM), 1e-3)[..., None]
px = eng.paint_lab(view)[design]
step = max(1, len(px) // eng.PAINT_SAMPLE)
px, mm2 = np.ascontiguousarray(px[::step], np.float32), step / PPM ** 2
# the same steps as paint_palette, with a log
k = int(min(eng.PAINT_SEEDS, max(1, len(px) // 50)))
cv2.setRNGSeed(11)
_, lbl, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2), 3, cv2.KMEANS_PP_CENTERS)
n = np.bincount(lbl.ravel(), minlength=k).astype(np.float64)
cen, n = cen[n > 0].astype(np.float64), n[n > 0]
hexs = lambda c: "#%02x%02x%02x" % tuple(int(v) for v in eng.paint_rgb(np.asarray(c, np.float32)))
print("%s at %g mm: %d seeds" % (image, size, len(cen)))
wgt = np.array([eng.PAINT_L_WEIGHT, 1.0, 1.0])
while len(cen) > 1:
    d = np.linalg.norm((cen[:, None] - cen[None]) * wgt, axis=2)
    np.fill_diagonal(d, np.inf)
    small = np.nonzero(n * mm2 < eng.PAINT_MIN_COLOUR)[0]
    if len(small):
        i = int(small[np.argmin(n[small])]); j = int(np.argmin(d[i])); why = "under %g mm2" % eng.PAINT_MIN_COLOUR
    else:
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        if d[i, j] >= eng.PAINT_MERGE_DE and len(cen) <= eng.PAINT_MAX_THREADS:
            break
        why = "nearest pair" + (" (over the thread limit)" if d[i, j] >= eng.PAINT_MERGE_DE else "")
    print("  %2d left: %s (%.1f mm2, L %.0f) into %s (%.1f mm2, L %.0f), distance %.1f: %s" % (len(cen), hexs(cen[i]), n[i] * mm2, cen[i][0], hexs(cen[j]), n[j] * mm2, cen[j][0], d[i, j], why))
    cen[j] = (cen[i] * n[i] + cen[j] * n[j]) / (n[i] + n[j])
    n[j] += n[i]
    cen, n = np.delete(cen, i, axis=0), np.delete(n, i)
print("  final %d: " % len(cen) + "  ".join("%s L%.0f %.0f mm2" % (hexs(c), c[0], a * mm2) for c, a in sorted(zip(cen, n), key=lambda t: -t[0][0])))
