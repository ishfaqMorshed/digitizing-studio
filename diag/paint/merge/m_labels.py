#!/usr/bin/env python3
"""Merge step 3, measurement only: three ways to give every pixel a thread, compared on the texture measure.

    python diag/paint/merge/m_labels.py [NAME=value ...]

  view    nearest thread of the picture under the viewing blur (paint-colour's way)
  median  nearest thread of the picture after an edge-keeping median of 0.2 mm radius (paint-layers' way)
  sharp   nearest thread of every pixel as it is
For each: mm of tone boundary per mm2 in fur and in lettering of muuu at 127 mm (percentiles), and how much of
each region lies at or above some candidate limits. The palette is the engine's own (paint_palette)."""
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
for a in sys.argv[1:]:
    k, v = a.split("=")
    setattr(eng, k, float(v) if "." in v else int(v))
PPM = eng.PPM
image = str(ROOT / "samples" / "muuu_input.png")
rgb, design = eng.paint_load(image, 127, 127)
w = design.astype(np.float32)
view = cv2.GaussianBlur(rgb * w[..., None], (0, 0), eng.PAINT_VIEW * PPM) / np.maximum(cv2.GaussianBlur(w, (0, 0), eng.PAINT_VIEW * PPM), 1e-3)[..., None]
px = eng.paint_lab(view)[design]
step = max(1, len(px) // eng.PAINT_SAMPLE)
cen = eng.paint_palette(px[::step], step / PPM ** 2)
idx = ndi.distance_transform_edt(~design, return_distances=False, return_indices=True)
med = cv2.medianBlur(np.clip(rgb, 0, 255).astype(np.uint8)[idx[0], idx[1]], 2 * int(round(0.2 * PPM)) + 1)
maps = {}
for name, pic in (("view", view), ("median", med), ("sharp", rgb)):
    m = np.full(design.shape, eng.BG, np.int32)
    m[design] = eng.paint_nearest(eng.paint_lab(pic)[design], cen)
    maps[name] = m
ys, xs = np.nonzero(design)
x0, y0, W, H = xs.min(), ys.min(), np.ptp(xs) + 1, np.ptp(ys) + 1
REG = dict(fur_cow=(0.12, 0.5, 0.5, 0.8), fur_dog=(0.6, 0.55, 0.9, 0.85), let_name=(0.3, 0.0, 0.56, 0.17), let_muuu=(0.70, 0.04, 0.97, 0.24), let_hi=(0.02, 0.1, 0.16, 0.3))
LIM = (2.0, 2.5, 3.0, 3.5, 4.0, 4.8, 5.5)
print("%d threads; texture in mm of boundary per mm2: percentiles 10 / 25 / 50 / 75 / 90, then share at or above %s" % (len(cen), " / ".join("%.1f" % v for v in LIM)))
for name, m in maps.items():
    edge = np.zeros(m.shape, np.float32)
    edge[:, 1:] += (m[:, 1:] != m[:, :-1]) & (m[:, 1:] >= 0) & (m[:, :-1] >= 0)
    edge[1:] += (m[1:] != m[:-1]) & (m[1:] >= 0) & (m[:-1] >= 0)
    dens = cv2.GaussianBlur(edge, (0, 0), eng.PAINT_TEXTURE_R * PPM) * PPM
    for reg, (a, b, c, d) in REG.items():
        box = (slice(int(y0 + b * H), int(y0 + d * H)), slice(int(x0 + a * W), int(x0 + c * W)))
        v = dens[box][design[box]]
        print("  %-6s %-9s %5.2f %5.2f %5.2f %5.2f %5.2f   " % ((name, reg) + tuple(np.percentile(v, (10, 25, 50, 75, 90)))) + " ".join("%3.0f%%" % (100 * (v >= t).mean()) for t in LIM))
