#!/usr/bin/env python3
"""Merge step 1, measurement only: how many mm2 of design does each test order have at small sizes?
    python diag/paint/merge/m_area.py
Uses the engine's own paint_load (the design = pixels at least half opaque, at the ordered size)."""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402
eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
for image, key, sizes in (("samples/muuu_input.png", "width_mm", (1.0, 2.0, 2.5, 3.0, 4.0, 5.0, 8.0, 10.0, 12.0, 15.0, 20.0, 30.0, 60.0)),
                          ("samples/muuu_title.png", "width_mm", (2.0, 4.0, 8.0, 12.0, 15.0, 20.0, 45.0)),
                          ("samples/muuu_dog.png", "height_mm", (1.0, 2.0, 3.0, 5.0, 8.0, 10.0, 12.0, 15.0, 20.0)),
                          ("samples/muuu_dog.png", "width_mm", (8.0, 40.0)),
                          ("samples/muuu_onwhite.jpg", "width_mm", (2.0, 4.0, 8.0, 10.0, 15.0))):
    for v in sizes:
        kw = dict(width_mm=None, height_mm=None)
        kw[key] = v
        if image.endswith("muuu_input.png") or image.endswith(".jpg"):
            kw = dict(width_mm=v, height_mm=v)          # the muuu orders give both sides
        rgb, design = eng.paint_load(str(ROOT / image), kw["width_mm"], kw["height_mm"])
        ys, xs = np.nonzero(design)
        print("%-18s %-10s %5.1f  box %5.1f x %5.1f mm  design %8.1f mm2" % (Path(image).name, key, v, (np.ptp(xs) + 1) / eng.PPM, (np.ptp(ys) + 1) / eng.PPM, design.sum() / eng.PPM ** 2))
