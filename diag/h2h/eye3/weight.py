#!/usr/bin/env python3
"""eye3: how heavy is a stitch plan?  stitches, thread length, covered area, stitches and thread per covered mm2,
share of the covered area lying under 2+, 3+, 4+ passes of thread colour stops / heavy cells.
  .venv/bin/python diag/h2h/eye3/weight.py <stitches.json> [...]
"""
import json, math, sys
import numpy as np, cv2
PPM = 8
for f in sys.argv[1:]:
    d = json.load(open(f))
    pts = np.vstack([np.array(b) for c in d["colours"] for b in c["blocks"] if len(b) > 1])
    x0, y0 = pts.min(0) - 2
    W, H = int((pts[:, 0].max() - x0 + 2) * PPM), int((pts[:, 1].max() - y0 + 2) * PPM)
    cover = np.zeros((H, W), np.uint8)
    length = np.zeros((H, W), np.float32)
    n = 0; total = 0.0; lens = []
    for c in d["colours"]:
        for b in c["blocks"]:
            a = np.array(b, float)
            if len(a) < 2:
                continue
            n += len(a) - 1
            seg = np.hypot(*np.diff(a, axis=0).T)
            lens.append(seg)
            total += seg.sum()
            p = np.round((a - [x0, y0]) * PPM).astype(np.int32)
            cv2.polylines(cover, [p], False, 1, thickness=max(1, int(0.4 * PPM)))
            mid = ((a[:-1] + a[1:]) / 2 - [x0, y0]) * PPM
            xi = np.clip(mid[:, 0].astype(int), 0, W - 1); yi = np.clip(mid[:, 1].astype(int), 0, H - 1)
            np.add.at(length, (yi, xi), seg)
    lens = np.concatenate(lens)
    area = cover.sum() / PPM**2
    # thread per mm2 in 1 mm cells
    cell = cv2.resize(length, (W // PPM, H // PPM), interpolation=cv2.INTER_AREA) * PPM * PPM   # mm of thread per mm2
    cov_cell = cv2.resize(cover.astype(np.float32), (W // PPM, H // PPM), interpolation=cv2.INTER_AREA) > 0.5
    v = cell[cov_cell]
    print("%s\n   stitches %d, thread %.1f m, covered area %.0f mm2 (%.1f cm2), %.2f stitches per covered mm2, %.1f mm thread per mm2 (median cell %.1f)" % (
        f, n, total / 1000, area, area / 100, n / area, total / area, np.median(v)))
    print("   1 mm cells with more than 8 / 12 / 16 / 24 mm of thread per mm2: %.0f%% / %.0f%% / %.0f%% / %.0f%%   stitch length median %.2f mm, under 1 mm: %.1f%%, under 0.5 mm: %.1f%%" % (
        100 * (v > 8).mean(), 100 * (v > 12).mean(), 100 * (v > 16).mean(), 100 * (v > 24).mean(), np.median(lens), 100 * (lens < 1).mean(), 100 * (lens < 0.5).mean()))
