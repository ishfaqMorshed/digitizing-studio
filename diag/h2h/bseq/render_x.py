#!/usr/bin/env python3
"""Simple thread picture of several stitch plans of one design side by side (same frame, same drawing rule).
    .venv/bin/python diag/h2h/bseq/render_x.py <case> <label=folder> [<label=folder> ...] [--crop x0,y0,x1,y1] [--scale 12] [--tag t]
folder is under out/h2h (e.g. ours, theirs, x-bseq/ours_inst_TJS)."""
import argparse, sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
ap = argparse.ArgumentParser()
ap.add_argument("case"); ap.add_argument("runs", nargs="+")
ap.add_argument("--crop", default=""); ap.add_argument("--scale", type=float, default=12); ap.add_argument("--tag", default="")
ap.add_argument("--bg", default="60,60,64")
a = ap.parse_args()
bg = tuple(int(v) for v in a.bg.split(","))
panels = []
for run in a.runs:
    label, folder = run.rsplit("=", 1)
    plan = lib.load_plan("x", a.case, lib.OUT / folder)
    pts = np.vstack([b for c in plan for b in c["blocks"]])
    c0 = (pts.min(0) + pts.max(0)) / 2
    if not panels:
        half = (pts.max(0) - pts.min(0)) / 2 + 2
    lo, hi = c0 - half, c0 + half                      # every plan centred in the same frame
    if a.crop:
        f = [float(v) for v in a.crop.split(",")]
        span = hi - lo
        lo, hi = lo + span * np.array(f[:2]), lo + span * np.array(f[2:])
    S = a.scale * 2
    W, H = int((hi[0] - lo[0]) * S), int((hi[1] - lo[1]) * S)
    img = np.full((H, W, 3), bg[::-1], np.uint8)
    w_out, w_in = max(2, round(0.44 * S)), max(1, round(0.26 * S))
    n = t = 0
    for c in plan:
        rgb = c["rgb"]
        dark = tuple(int(v * 0.78) for v in rgb[::-1]); light = tuple(min(255, int(v * 0.97 + 8)) for v in rgb[::-1])
        for b in c["blocks"]:
            q = np.round((b - lo) * S).astype(np.int32)
            cv2.polylines(img, [q], False, dark, w_out, cv2.LINE_AA)
            cv2.polylines(img, [q], False, light, w_in, cv2.LINE_AA)
            n += len(b); t += 1
    img = cv2.resize(img, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    bar = np.full((30, img.shape[1], 3), 255, np.uint8)
    cv2.putText(bar, "%s: %d blocks (trims), %d points" % (label, t, n), (6, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    panels.append(np.vstack([bar, img]))
h = max(p.shape[0] for p in panels)
panels = [np.vstack([p, np.full((h - p.shape[0], p.shape[1], 3), 255, np.uint8)]) for p in panels]
out = panels[0]
for p in panels[1:]:
    out = np.hstack([out, np.full((h, 10, 3), 255, np.uint8), p])
f = lib.X / ("%s_render%s.png" % (a.case, "_" + a.tag if a.tag else ""))
cv2.imwrite(str(f), out)
print(f, out.shape)
