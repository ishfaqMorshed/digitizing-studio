#!/usr/bin/env python3
"""Draw where the trims are: the stitch plan pale, every jump between two blocks as a line from where the
thread is cut (dot) to where the needle goes down again (arrow head), coloured by cause.

    .venv/bin/python diag/h2h/bseq/trim_map.py tiger [--crop x0,y0,x1,y1 (fractions of the picture)] [--tag name]

Writes out/h2h/x-bseq/<case>_trimmap[_tag].png  (left: Studio, right: Digitizer).
Colours: red = tiny block (12 stitches or fewer), orange = inside one shape, blue = new shape under 3 mm,
green = new shape 3 to 10 mm, purple = new shape 10 mm or more, black = colour change.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

COL = {"colour": (0, 0, 0), "tiny": (0, 0, 230), "inside": (0, 140, 255), "new<3": (230, 120, 0), "new3-10": (0, 160, 0),
       "new>=10": (170, 0, 170)}   # BGR


def panel(side, case, S, crop, title):
    plan = lib.load_plan(side, case)
    rows = json.loads((lib.X / "trim_causes.json").read_text())[case][side]["trims"]
    pts = np.vstack([b for c in plan for b in c["blocks"]])
    lo, hi = pts.min(0) - 2, pts.max(0) + 2
    if crop:
        span = hi - lo
        lo, hi = lo + span * np.array(crop[:2]), lo + span * np.array(crop[2:])
    W, H = int((hi[0] - lo[0]) * S), int((hi[1] - lo[1]) * S)
    img = np.full((H, W, 3), 255, np.uint8)
    P = lambda q: tuple(int(v) for v in np.round((np.asarray(q, float) - lo) * S))
    for c in plan:
        col = tuple(int(255 - (255 - v) * 0.30) for v in c["rgb"][::-1])
        if min(col) > 235:
            col = (225, 225, 225)
        for b in c["blocks"]:
            cv2.polylines(img, [np.round((b - lo) * S).astype(np.int32)], False, col, max(1, int(0.25 * S)), cv2.LINE_AA)
    n = 0
    for r in rows:
        a, b = r["a"], r["b"]
        if not (lo[0] <= a[0] <= hi[0] and lo[1] <= a[1] <= hi[1]) and not (lo[0] <= b[0] <= hi[0] and lo[1] <= b[1] <= hi[1]):
            continue
        n += 1
        col = COL[r["cause"]]
        cv2.arrowedLine(img, P(a), P(b), col, max(1, int(0.12 * S)), cv2.LINE_AA, tipLength=min(0.3, 1.2 / max(r["jump"], 0.1)))
        cv2.circle(img, P(a), max(2, int(0.22 * S)), col, -1, cv2.LINE_AA)
        if r["cause"] == "tiny":
            cv2.circle(img, P(b), max(4, int(0.6 * S)), col, max(1, int(0.08 * S)), cv2.LINE_AA)
    bar = np.full((34, W, 3), 255, np.uint8)
    cv2.putText(bar, "%s: %d trims in view" % (title, n), (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2, cv2.LINE_AA)
    return np.vstack([bar, img])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--crop", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--scale", type=float, default=0)
    ap.add_argument("--sides", default="ours,theirs")
    a = ap.parse_args()
    crop = [float(v) for v in a.crop.split(",")] if a.crop else None
    S = a.scale or (22 if crop else 9)
    panels = [panel(s, a.case, S, crop, lib.SIDES[s]) for s in a.sides.split(",")]
    h = max(p.shape[0] for p in panels)
    panels = [np.vstack([p, np.full((h - p.shape[0], p.shape[1], 3), 255, np.uint8)]) for p in panels]
    gap = np.full((h, 16, 3), 160, np.uint8)
    out = panels[0]
    for p in panels[1:]:
        out = np.hstack([out, gap, p])
    f = lib.X / ("%s_trimmap%s.png" % (a.case, "_" + a.tag if a.tag else ""))
    cv2.imwrite(str(f), out)
    print(f)


if __name__ == "__main__":
    main()
