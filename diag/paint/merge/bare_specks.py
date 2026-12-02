#!/usr/bin/env python3
"""Merge: which colours of the engine's own tone map end up without thread? Works in the engine's frame: the tone
map is read back from the run's vector, the stitch plan is drawn over it as match_report does.

    python diag/paint/merge/bare_specks.py <out dir> <case> [width_mm] [height_mm]

Prints the bare area inside the design (more than 0.3 mm from the silhouette) by the colour drawn there and by
the width of the bare patch, and the largest patches."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / "engines" / "paint" / "digitize.py", "digitize")
PPM = eng.PPM
out, case = Path(sys.argv[1]), sys.argv[2]
args = [c for c in json.loads((ROOT / "bench_ref" / "cases_paint.json").read_text()) if c["name"] == case][0]["args"]
lab, pal, _ = eng.read_svg(out / (case + "_vector.svg"), args.get("width_mm"), args.get("height_mm"), set())
seq = json.loads((out / (case + "_stitches.json")).read_text())["colours"]
top = np.full(lab.shape, -1, np.int32)
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
for i, c in enumerate(seq):
    layer = np.zeros(lab.shape, np.uint8)
    for b in c["blocks"]:
        cv2.polylines(layer, [np.round(np.array(b) * PPM).astype(np.int32)], False, 1, thickness=2)
    top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = i
design = lab != eng.BG
inside = ndi.distance_transform_edt(design) / PPM
bare = design & (top < 0)
n = float(design.sum())
print("%s %s: bare %.2f %% of the tone map, %.2f %% more than 0.3 mm inside" % (out.name, case, 100 * bare.sum() / n, 100 * (bare & (inside > 0.3)).sum() / n))
deep = bare & (inside > 0.3)
plab = eng.paint_lab(pal)
for k in np.argsort(-np.bincount(lab[deep], minlength=len(pal)))[:8]:
    a = (deep & (lab == k)).sum() / PPM ** 2
    if a > 0:
        print("  colour #%02x%02x%02x L%3.0f: %6.1f mm2 bare (of %7.1f mm2 drawn)" % (tuple(int(v) for v in pal[k]) + (plab[k][0], a, (lab == k).sum() / PPM ** 2)))
cc, m = ndi.label(deep, structure=np.ones((3, 3)))
size = np.bincount(cc.ravel())[1:] / PPM ** 2
wid = 2 * ndi.maximum(ndi.distance_transform_edt(deep), cc, range(1, m + 1)) / PPM
print("  patches: %d; under 0.5 mm wide %.1f mm2, 0.5-1.0 mm %.1f mm2, over 1.0 mm %.1f mm2" % (
    m, size[wid < 0.5].sum(), size[(wid >= 0.5) & (wid < 1.0)].sum(), size[wid >= 1.0].sum()))
for j in np.argsort(-size)[:8]:
    sl = ndi.find_objects(cc)[j]
    here = lab[sl][cc[sl] == j + 1]
    ring = ndi.binary_dilation(cc == j + 1, iterations=3)[sl] & ~(cc[sl] == j + 1)
    print("  patch %5.2f mm2, %.2f mm wide at (%.1f, %.1f) mm: drawn %s, thread round it %s" % (
        size[j], wid[j], sl[1].start / PPM, sl[0].start / PPM,
        ["#%02x%02x%02x" % tuple(int(v) for v in pal[k]) for k in np.unique(here)],
        sorted({"#%02x%02x%02x" % tuple(seq[t]["rgb"]) for t in np.unique(top[sl][ring]) if t >= 0})))
