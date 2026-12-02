#!/usr/bin/env python3
"""Classify every trim of a stitch plan by what caused it (neutral: plans only, same rule for both tools).

    .venv/bin/python diag/h2h/bseq/classify.py saints frog tiger monogram [--sides ours,theirs]

A trim sits in front of every block except the first; it is put down to the block that FOLLOWS it:
  colour      the block starts a new thread colour
  tiny        the block has 12 stitches or fewer
  inside      the block lies in the same connected stitched shape (same colour pass) as the block before it
  new<3       another shape, needle jump under 3 mm      new3-10   3 to 10 mm      new>=10   10 mm or more
plus 1 trim at the very end of the design. "jump" = end of the block before -> start of this block;
"gap" = smallest distance between the stitching of the two blocks.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

TINY = 12


def shape_labels(plan, cv):
    """Per colour pass: connected components of its stitched area (0.4 mm thread, 0.2 mm gaps closed)."""
    out = []
    for c in plan:
        m = cv.zeros()
        for b in c["blocks"]:
            cv.draw(m, b, 1, 0.4)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, lib.disc(0.2))
        lab, n = ndi.label(m, structure=np.ones((3, 3)))
        out.append(lab)
    return out


def block_shape(lab, cv, pts):
    v = cv.sample(lab, lib.resample(pts, 0.3))
    v = v[v > 0]
    return int(np.bincount(v).argmax()) if v.size else 0


def classify(side, case, folder=None):
    plan = lib.load_plan(side, case, folder)
    cv = lib.Canvas(plan)
    labs = shape_labels(plan, cv)
    blocks = lib.flat(plan)
    for b in blocks:
        b["shape"] = block_shape(labs[b["p"]], cv, b["pts"])
        b["n"] = len(b["pts"])
    rows = []
    for prev, b in zip(blocks, blocks[1:]):
        jump = float(np.hypot(*(b["pts"][0] - prev["pts"][-1])))
        gap = lib.min_gap(prev["pts"], b["pts"])
        if b["p"] != prev["p"]:
            cause = "colour"
        elif b["n"] <= TINY:
            cause = "tiny"
        elif b["shape"] and b["shape"] == prev["shape"]:
            cause = "inside"
        elif jump < 3:
            cause = "new<3"
        elif jump < 10:
            cause = "new3-10"
        else:
            cause = "new>=10"
        rows.append(dict(i=b["i"], p=b["p"], cause=cause, jump=round(jump, 2), gap=round(gap, 2), n=b["n"], n_prev=prev["n"],
                         same_shape=bool(b["shape"] and b["shape"] == prev["shape"]),
                         a=[round(float(v), 2) for v in prev["pts"][-1]], b=[round(float(v), 2) for v in b["pts"][0]]))
    return plan, blocks, rows


CAUSES = ["colour", "tiny", "inside", "new<3", "new3-10", "new>=10"]


def summary(rows):
    s = {c: sum(1 for r in rows if r["cause"] == c) for c in CAUSES}
    s["end"] = 1
    s["total"] = len(rows) + 1
    mid = [r for r in rows if r["cause"] != "colour"]
    s["mid_jump<2"] = sum(1 for r in mid if r["jump"] <= 2.0)
    s["mid_jump<3"] = sum(1 for r in mid if r["jump"] < 3.0)
    s["mid_gap<0.6"] = sum(1 for r in mid if r["gap"] <= 0.6)
    s["mid_gap<2_but_jump>=3"] = sum(1 for r in mid if r["gap"] < 2.0 and r["jump"] >= 3.0)
    s["tiny_jump<3"] = sum(1 for r in rows if r["cause"] == "tiny" and r["jump"] < 3)
    s["after_tiny"] = sum(1 for r in mid if r["n_prev"] <= TINY and r["cause"] != "tiny")
    s["jump_mm_total"] = round(sum(r["jump"] for r in rows), 0)
    s["jump_mm_median_mid"] = round(float(np.median([r["jump"] for r in mid])), 1) if mid else 0
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--sides", default="ours,theirs")
    a = ap.parse_args()
    lib.X.mkdir(parents=True, exist_ok=True)
    out = {}
    cols = CAUSES + ["end", "total", "mid_jump<2", "mid_jump<3", "mid_gap<0.6", "mid_gap<2_but_jump>=3", "after_tiny", "jump_mm_total"]
    print("%-10s %-9s " % ("design", "tool") + " ".join("%8s" % c[:8] for c in cols))
    for case in a.cases:
        for side in a.sides.split(","):
            try:
                _, _, rows = classify(side, case)
            except FileNotFoundError:
                continue
            s = summary(rows)
            out.setdefault(case, {})[side] = dict(summary=s, trims=rows)
            print("%-10s %-9s " % (case, lib.SIDES[side]) + " ".join("%8s" % s[c] for c in cols), flush=True)
    f = lib.X / "trim_causes.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    old.update(out)
    f.write_text(json.dumps(old))


if __name__ == "__main__":
    main()
