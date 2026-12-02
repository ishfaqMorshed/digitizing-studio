#!/usr/bin/env python3
"""Run ONLY the Digitizer's analyse step (read-only import) on one case and list what it decided per shape.
Run with the Digitizer's Python and PYTHONDONTWRITEBYTECODE=1. Writes nothing into the Digitizer folder."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import numpy as np
from digitizer import prep, shapes
from digitizer.pipeline import analyse

name = sys.argv[1]
case = [c for c in common.cases(name)][0]
img = common.image_path(case)
rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
t = case["theirs"]
print("source image", rgb.shape, "ink px", ink_w, ink_h, "mm per px %.4f" % mm, "-> px per mm %.2f" % (1 / mm))
an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
print("size mm %.1f x %.1f  dropped %s inner %s simplified %s" % (an.w_mm, an.h_mm, an.dropped, an.inner, an.simplified))
print("palette", [tuple(int(v) for v in p) for p in an.palette], "order", an.order)
print("warnings", an.warnings)
print("text lines", len(an.text))
for i, r in enumerate(an.regions):
    b = r.poly.bounds
    print("  %2d colour %d kind %-5s width %5.2f area %7.1f angle %6.1f text_line %s box x %.1f..%.1f y %.1f..%.1f  %s" % (
        i, r.color, r.kind, r.width, r.poly.area, r.angle, getattr(r, "text_line", None), b[0], b[2], b[1], b[3], "; ".join(r.notes)))
lab = an.labels
print("label map", lab.shape, "values", {int(v): int((lab == v).sum()) for v in np.unique(lab)})
