#!/usr/bin/env python3
"""How much centreline does skeleton_branches' spur pruning remove, per pass? (baseline engine, saints)"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from collections import defaultdict
from skimage.morphology import skeletonize
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", str(ROOT / "engines/baseline/digitize.py"))
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == sys.argv[1]][0]
cur = dict(name=None, n=-1); R = defaultdict(lambda: [0, 0, 0, 0])
osb = eng.skeleton_branches
def sb(mask, dt, min_spur=0):
    br = osb(mask, dt, min_spur)
    full = int(skeletonize(mask).sum()); kept = len({p for _, _, path in br for p in path})
    key = (cur["n"], cur["name"], "fine" if min_spur else "long")
    R[key][0] += full; R[key][1] += kept; R[key][2] += 1; R[key][3] += len(br)
    return br
eng.skeleton_branches = sb
ost = eng.stitch_colour
def st(comps, later, fab, angle, warnings, name, text_reset=False):
    cur["n"] += 1; cur["name"] = name
    return ost(comps, later, fab, angle, warnings, name, text_reset)
eng.stitch_colour = st
tmp = ROOT / "diag/keylines/tmp_fate"
eng.digitize(str(ROOT / case["image"]), str(tmp / case["name"]), **case["args"])
for k, (full, kept, n, nb) in sorted(R.items()):
    print("pass %d %-8s %-4s strokes %3d branches %3d  skeleton %.1f mm -> kept after pruning %.1f mm (pruned %.1f mm, %.1f%%)"
          % (k[0], k[1], k[2], n, nb, full / eng.PPM, kept / eng.PPM, (full - kept) / eng.PPM, 100 * (full - kept) / max(full, 1)))
