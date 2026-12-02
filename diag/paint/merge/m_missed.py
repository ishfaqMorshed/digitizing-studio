#!/usr/bin/env python3
"""Merge step 3, measurement only: does the first sorting of colours (24 k-means seeds) miss a small strong colour?
    python diag/paint/merge/m_missed.py <size mm> [image] [height-only]
Prints how far the design's pixels lie from their nearest seed (Lab), and what colours the far ones have."""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
size = float(sys.argv[1])
image = sys.argv[2] if len(sys.argv) > 2 else "samples/muuu_input.png"
PPM = eng.PPM
rgb, design = eng.paint_load(str(ROOT / image), size, None if len(sys.argv) > 3 else size)
w = design.astype(np.float32)
view = cv2.GaussianBlur(rgb * w[..., None], (0, 0), eng.PAINT_VIEW * PPM) / np.maximum(cv2.GaussianBlur(w, (0, 0), eng.PAINT_VIEW * PPM), 1e-3)[..., None]
px = eng.paint_lab(view)[design]
step = max(1, len(px) // eng.PAINT_SAMPLE)
px, mm2 = np.ascontiguousarray(px[::step], np.float32), step / PPM ** 2
k = int(min(eng.PAINT_SEEDS, max(1, len(px) // 50)))
cv2.setRNGSeed(11)
_, lbl, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2), 3, cv2.KMEANS_PP_CENTERS)
d = np.sqrt(((px[:, None, :] - cen[None]) ** 2).sum(axis=2).min(axis=1))
print("%s at %g mm: %d sample pixels of %.4f mm2; distance to the nearest seed: median %.1f, 90 %% %.1f, 99 %% %.1f, 99.9 %% %.1f, max %.1f" % (
    image, size, len(px), mm2, np.median(d), np.percentile(d, 90), np.percentile(d, 99), np.percentile(d, 99.9), d.max()))
for t in (12, 15, 18, 20, 22, 25):
    far = px[d > t]
    if len(far) == 0:
        print("  further than %d: none" % t)
        continue
    cv2.setRNGSeed(3)
    kk = min(4, len(far))
    _, l2, c2 = cv2.kmeans(far, kk, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.2), 3, cv2.KMEANS_PP_CENTERS)
    n2 = np.bincount(l2.ravel(), minlength=kk)
    print("  further than %d: %.1f mm2; as up to 4 groups: " % (t, len(far) * mm2) + ", ".join(
        "#%02x%02x%02x L%.0f a%.0f b%.0f %.1f mm2" % (tuple(int(v) for v in eng.paint_rgb(c)) + tuple(c) + (n * mm2,)) for c, n in sorted(zip(c2, n2), key=lambda t: -t[1])))
