#!/usr/bin/env python3
"""Merge: where does thread pile up? Thread length per 1 mm cell (the benchmark's own measure: over 16 mm per
mm2 counts as overbuilt) for one or more paint_bench runs of one case, side by side.

    python diag/paint/merge/density_map.py <case> <out dir> [<out dir> ...]

Writes diag/paint/merge/density_<case>.png: white = under 8, yellow = 8-16, red = over 16 mm of thread per mm2.
Prints per run the overbuilt share and how much of it lies under each thread colour (the top thread there)."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb  # noqa: E402

case_name = sys.argv[1]
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
PPM = pb.PPM
tiles = []
for d in sys.argv[2:]:
    d = Path(d)
    seq = [c for c in json.loads((d / (case_name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    hh, ww = int(np.ceil(design.shape[0] / PPM)), int(np.ceil(design.shape[1] / PPM))
    thread = np.zeros((hh, ww))
    per = []
    for c in seq:
        t = np.zeros((hh, ww))
        for b in c["blocks"]:
            a = np.array(b) + shift
            seg = np.diff(a, axis=0)
            L = np.hypot(seg[:, 0], seg[:, 1])
            for i in np.nonzero(L > 0)[0]:
                n = max(1, int(L[i] / 0.25))
                k = (np.arange(n) + 0.5) / n
                np.add.at(t, (np.clip((a[i, 1] + seg[i, 1] * k).astype(int), 0, hh - 1), np.clip((a[i, 0] + seg[i, 0] * k).astype(int), 0, ww - 1)), L[i] / n)
        per.append(t)
        thread += t
    inside = cv2.resize(design.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
    over = inside & (thread > 16)
    print("%-26s overbuilt %.2f %% of %d cells; thread in those cells by pass:" % (d.name, 100.0 * over.sum() / inside.sum(), inside.sum()))
    for c, t in zip(seq, per):
        if t[over].sum() > 0.03 * thread[over].sum():
            print("    #%02x%02x%02x %-8s %5.1f %% of the thread there (in %d of the %d cells it touches)" % (
                tuple(c["rgb"]) + (c.get("name", ""), 100.0 * t[over].sum() / thread[over].sum(), int((t[over] > 0).sum()), int((t > 0).sum()))))
    img = np.full((hh, ww, 3), 245, np.uint8)
    img[inside] = (255, 255, 255)
    img[inside & (thread > 8)] = (250, 215, 60)
    img[over] = (215, 30, 30)
    tiles.append(np.pad(cv2.resize(img, (ww * 6, hh * 6), interpolation=cv2.INTER_NEAREST), ((0, 0), (0, 12), (0, 0)), constant_values=255))
Image.fromarray(np.concatenate(tiles, axis=1)).save(HERE / ("density_%s.png" % case_name))
print("written", HERE / ("density_%s.png" % case_name))
