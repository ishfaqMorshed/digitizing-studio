#!/usr/bin/env python3
"""Merge step 3, measurement only: the threads the colour stage loads for an order (stage 1 only, no stitches).
    python diag/paint/merge/m_threads.py <image> <width mm or -> <height mm or -> [...more triples]"""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402
eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
a = sys.argv[1:]
for image, w, h in zip(a[0::3], a[1::3], a[2::3]):
    lab, pal, drawn = eng.paint_colours(str(ROOT / image), None if w == "-" else float(w), None if h == "-" else float(h))
    plab = eng.paint_lab(pal)
    area = np.bincount(lab[lab >= 0], minlength=len(pal)) / eng.PPM ** 2
    print("%s %s x %s: %d threads: " % (Path(image).name, w, h, len(pal)) + "  ".join(
        "#%02x%02x%02x L%.0f %.0f mm2" % (tuple(int(v) for v in pal[i]) + (plab[i][0], area[i])) for i in np.argsort(-plab[:, 0])))
