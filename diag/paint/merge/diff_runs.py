#!/usr/bin/env python3
"""Merge: lay two paint_bench runs of one case side by side and show where bare fabric differs.

    python diag/paint/merge/diff_runs.py <case> <out dir A> <out dir B> [x0,y0,x1,y1 as shares of the design box]

Writes diag/paint/merge/diff_<case>_<A>_vs_<B>[_crop].png: artwork | top threads A | top threads B | bare map
(grey = thread in both, red = bare only in B, blue = bare only in A, black = bare in both). Same target,
registration and top-thread simulation as paint_bench.py."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb  # noqa: E402

case_name, A, B = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
tiles, bare = [rgb], []
for d in (A, B):
    seq = [c for c in json.loads((d / (case_name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    top = pb.paint(design.shape, seq, shift)
    sim = np.empty(rgb.shape, np.uint8)
    sim[:] = pb.FABRIC
    sim[top >= 0] = np.array([c["rgb"] for c in seq], np.uint8)[top[top >= 0]]
    tiles.append(sim)
    bare.append(design & (top < 0))
    print("%-28s bare %.2f %% of the design" % (d.name, 100.0 * bare[-1].sum() / design.sum()))
m = np.full(rgb.shape, 245, np.uint8)
m[design] = (200, 200, 200)
m[bare[1] & ~bare[0]] = (230, 0, 0)
m[bare[0] & ~bare[1]] = (0, 60, 230)
m[bare[0] & bare[1]] = (0, 0, 0)
tiles.append(m)
ys, xs = np.nonzero(design)
box = [xs.min(), ys.min(), xs.max(), ys.max()]
tag = ""
if len(sys.argv) > 4:
    f = [float(v) for v in sys.argv[4].split(",")]
    w, h = box[2] - box[0], box[3] - box[1]
    box = [int(box[0] + f[0] * w), int(box[1] + f[1] * h), int(box[0] + f[2] * w), int(box[1] + f[3] * h)]
    tag = "_crop%s" % sys.argv[4].replace(",", "_").replace(".", "")
tiles = [t[box[1]:box[3], box[0]:box[2]] for t in tiles]
sheet = Image.fromarray(np.concatenate([np.pad(t, ((0, 0), (0, 8), (0, 0)), constant_values=255) for t in tiles], axis=1))
z = max(1, round(1500 / max(1, tiles[0].shape[1])))
if z > 1:
    sheet = sheet.resize((sheet.width * z, sheet.height * z), Image.NEAREST)
dest = HERE / ("diff_%s_%s_vs_%s%s.png" % (case_name, A.name, B.name, tag))
sheet.save(dest)
print("written", dest)
