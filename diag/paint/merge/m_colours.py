#!/usr/bin/env python3
"""Merge step 3, measurement only (stage 1, no stitches): what the colour stage hands the stitch plan.

    python diag/paint/merge/m_colours.py [NAME=value ...] [--case muuu_127] [--view]

Prints the thread palette (Lab, mm2), the Lab distance between near threads, the texture measure in fur and in
lettering (percentiles of mm of tone boundary per mm2, the quantity PAINT_TEXTURE cuts), and the tone ramps the
plan would chain at several values of PAINT_RAMP_STEP. NAME=value sets an engine constant for this run only.
Texture is measured as the engine does, on the colour map before the viewing blur; --view measures it on the
blurred map that gets stitched instead (the comparison that led to the engine's choice).
Regions (shares of the design box of the muuu artwork): fur = cow body and dog body, lettering = Name and Muuu."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
args = [a for a in sys.argv[1:] if "=" in a]
case_name = sys.argv[sys.argv.index("--case") + 1] if "--case" in sys.argv else "muuu_127"
for a in args:
    k, v = a.split("=")
    setattr(eng, k, float(v) if "." in v else int(v))
case = [c for c in json.loads((ROOT / "bench_ref" / "cases_paint.json").read_text()) if c["name"] == case_name][0]
PPM = eng.PPM
image = str(ROOT / case["image"])
w_mm, h_mm = case["args"].get("width_mm"), case["args"].get("height_mm")
lab, pal, drawn = eng.paint_colours(image, w_mm, h_mm)
plab = eng.paint_lab(pal)
design = lab != eng.BG
n = len(pal)
area = np.bincount(lab[design], minlength=n) / PPM ** 2
print("%s %s: %d threads" % (case_name, " ".join(args), n))
order = np.argsort(-plab[:, 0])
for i in order:
    print("  %2d #%02x%02x%02x  L %5.1f a %6.1f b %6.1f  chroma %5.1f  %8.1f mm2" % ((i,) + tuple(int(v) for v in pal[i]) + tuple(plab[i]) + (float(np.hypot(plab[i][1], plab[i][2])), area[i])))
dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
pairs = sorted((dE[i, j], i, j) for i in range(n) for j in range(i + 1, n) if dE[i, j] < 34)
print("  near pairs (Lab distance): " + ", ".join("%d-%d %.1f" % (i, j, d) for d, i, j in pairs))


def density(m):
    edge = np.zeros(m.shape, np.float32)
    edge[:, 1:] += (m[:, 1:] != m[:, :-1]) & (m[:, 1:] >= 0) & (m[:, :-1] >= 0)
    edge[1:] += (m[1:] != m[:-1]) & (m[1:] >= 0) & (m[:-1] >= 0)
    return cv2.GaussianBlur(edge, (0, 0), eng.PAINT_TEXTURE_R * PPM) * PPM


dens = density(lab if "--view" in sys.argv else drawn)
ys, xs = np.nonzero(design)
x0, y0, W, H = xs.min(), ys.min(), np.ptp(xs) + 1, np.ptp(ys) + 1
REG = dict(fur_cow=(0.12, 0.5, 0.5, 0.8), fur_dog=(0.6, 0.55, 0.9, 0.85), let_name=(0.3, 0.0, 0.56, 0.17), let_muuu=(0.70, 0.04, 0.97, 0.24),
           let_hi=(0.02, 0.1, 0.16, 0.3)) if "dog" not in case_name and "title" not in case_name else dict(all=(0, 0, 1, 1))
print("  texture (mm of boundary per mm2%s), percentiles 10 / 25 / 50 / 75 / 90 and share at or above 3.0 / 2.5 / 2.0 / 1.5:" % (", blurred map" if "--view" in sys.argv else ""))
for name, (a, b, c, d) in REG.items():
    box = (slice(int(y0 + b * H), int(y0 + d * H)), slice(int(x0 + a * W), int(x0 + c * W)))
    v = dens[box][design[box]]
    print("    %-9s %5.2f %5.2f %5.2f %5.2f %5.2f   %4.0f%% %4.0f%% %4.0f%% %4.0f%%" % ((name,) + tuple(np.percentile(v, (10, 25, 50, 75, 90))) + tuple(100 * (v >= t).mean() for t in (3.0, 2.5, 2.0, 1.5))))
simple = eng.paint_simplify(lab, pal, drawn)
area_s = np.bincount(simple[simple != eng.BG], minlength=n) / PPM ** 2
for step in (22, 24, 26, 28, 30):
    eng.PAINT_RAMP_STEP = float(step)
    print("  ramp step %d: drawn map %s | simplified map %s" % (step, [sorted(int(round(plab[i][0])) for i in r) for r in eng.paint_ramps(lab, plab, area)],
                                                              [sorted(int(round(plab[i][0])) for i in r) for r in eng.paint_ramps(simple, plab, area_s)]))
