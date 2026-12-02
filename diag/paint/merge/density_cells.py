#!/usr/bin/env python3
"""Merge: what is stacked in the overbuilt cells (over 16 mm of thread per mm2) of a paint_bench run?
    python diag/paint/merge/density_cells.py <case> <out dir>
Prints how the overbuilt cells split by the number of passes that put at least 2 mm of thread there, the mean
thread per pass kind in them, and a sample of cells with their thread by pass (in stitch order)."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb  # noqa: E402

case_name, d = sys.argv[1], Path(sys.argv[2])
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
PPM = pb.PPM
seq = [c for c in json.loads((d / (case_name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
shift, _ = pb.register(design, seq)
hh, ww = int(np.ceil(design.shape[0] / PPM)), int(np.ceil(design.shape[1] / PPM))
per = np.zeros((len(seq), hh, ww))
for k, c in enumerate(seq):
    for b in c["blocks"]:
        a = np.array(b) + shift
        seg = np.diff(a, axis=0)
        L = np.hypot(seg[:, 0], seg[:, 1])
        for i in np.nonzero(L > 0)[0]:
            n = max(1, int(L[i] / 0.25))
            t = (np.arange(n) + 0.5) / n
            np.add.at(per[k], (np.clip((a[i, 1] + seg[i, 1] * t).astype(int), 0, hh - 1), np.clip((a[i, 0] + seg[i, 0] * t).astype(int), 0, ww - 1)), L[i] / n)
inside = cv2.resize(design.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
tot = per.sum(axis=0)
over = inside & (tot > 16)
print("%s %s: %d overbuilt cells of %d (%.2f %%); median thread in a cell %.1f mm" % (d.name, case_name, over.sum(), inside.sum(), 100.0 * over.sum() / inside.sum(), np.median(tot[inside])))
layers = (per[:, over] >= 2.0).sum(axis=0)
print("  passes with 2 mm or more of thread in an overbuilt cell: " + ", ".join("%d passes: %d cells" % (k, (layers == k).sum()) for k in range(1, 7) if (layers == k).any()))
print("  mean thread in the overbuilt cells by pass (stitch order): " + ", ".join("#%02x%02x%02x %.1f" % (tuple(c["rgb"]) + (per[k][over].mean(),)) for k, c in enumerate(seq)))
ys, xs = np.nonzero(over)
rng = np.random.default_rng(3)
for j in rng.choice(len(ys), size=min(12, len(ys)), replace=False):
    y, x = ys[j], xs[j]
    print("  cell (%3d, %3d) mm, %.1f mm: " % (x, y, tot[y, x]) + ", ".join("#%02x%02x%02x %.1f" % (tuple(seq[k]["rgb"]) + (per[k, y, x],)) for k in range(len(seq)) if per[k, y, x] >= 0.5))
