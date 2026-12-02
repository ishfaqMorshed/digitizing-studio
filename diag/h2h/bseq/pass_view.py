#!/usr/bin/env python3
"""Draw ONE colour pass of a plan in sewing order: every block in its own rainbow colour (blue = first, red = last),
numbered at its start, jumps between blocks as thin black arrows.
    .venv/bin/python diag/h2h/bseq/pass_view.py <side> <case> <pass number, 1-based> [--scale 10] [--crop x0,y0,x1,y1]"""
import argparse, sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
ap = argparse.ArgumentParser()
ap.add_argument("side"); ap.add_argument("case"); ap.add_argument("pass_no", type=int)
ap.add_argument("--scale", type=float, default=10); ap.add_argument("--crop", default=""); ap.add_argument("--tag", default="")
ap.add_argument("--nonum", action="store_true")
a = ap.parse_args()
plan = lib.load_plan(a.side, a.case)
allp = np.vstack([b for c in plan for b in c["blocks"]])
lo, hi = allp.min(0) - 2, allp.max(0) + 2
if a.crop:
    f = [float(v) for v in a.crop.split(",")]
    span = hi - lo
    lo, hi = lo + span * np.array(f[:2]), lo + span * np.array(f[2:])
S = a.scale
W, H = int((hi[0] - lo[0]) * S), int((hi[1] - lo[1]) * S)
img = np.full((H, W, 3), 255, np.uint8)
for p, c in enumerate(plan):            # other passes pale grey
    if p != a.pass_no - 1:
        for b in c["blocks"]:
            cv2.polylines(img, [np.round((b - lo) * S).astype(np.int32)], False, (232, 232, 232), max(1, int(0.2 * S)), cv2.LINE_AA)
blocks = plan[a.pass_no - 1]["blocks"]
n = len(blocks)
for k, b in enumerate(blocks):
    hsv = np.uint8([[[int(120 * (1 - k / max(1, n - 1))), 230, 220]]])
    col = tuple(int(v) for v in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])
    cv2.polylines(img, [np.round((b - lo) * S).astype(np.int32)], False, col, max(1, int(0.18 * S)), cv2.LINE_AA)
P = lambda q: tuple(int(v) for v in np.round((np.asarray(q) - lo) * S))
for k, (u, v) in enumerate(zip(blocks, blocks[1:])):
    cv2.arrowedLine(img, P(u[-1]), P(v[0]), (0, 0, 0), 1, cv2.LINE_AA, tipLength=0.04)
if not a.nonum:
    for k, b in enumerate(blocks):
        cv2.putText(img, str(k + 1), P(b[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
out = lib.X / ("%s_%s_pass%d%s.png" % (a.case, a.side, a.pass_no, "_" + a.tag if a.tag else ""))
cv2.imwrite(str(out), img)
print(out, "blocks", n, "stitches", sum(len(b) for b in blocks))
