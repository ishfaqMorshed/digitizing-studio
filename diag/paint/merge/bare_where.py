#!/usr/bin/env python3
"""Merge: where is the bare fabric of a paint_bench run? By distance from the silhouette and by the artwork's
own lightness there, for one or two runs of one case.

    python diag/paint/merge/bare_where.py <case> <out dir> [<out dir B>]"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb  # noqa: E402

case_name = sys.argv[1]
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
L = pb.to_lab(rgb)[..., 0]
inside = ndi.distance_transform_edt(design) / pb.PPM
n = float(design.sum())
print("%-22s %7s | %8s %8s %8s | %8s %8s %8s" % (case_name, "bare %", "rim<0.3", "0.3-0.6", ">0.6 mm", "L<40", "L 40-70", "L>70"))
for d in sys.argv[2:]:
    d = Path(d)
    seq = [c for c in json.loads((d / (case_name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    bare = design & (pb.paint(design.shape, seq, shift) < 0)
    pc = lambda m: 100.0 * float((bare & m).sum()) / n
    print("%-22s %7.2f | %8.2f %8.2f %8.2f | %8.2f %8.2f %8.2f" % (d.name, pc(design), pc(inside <= 0.3), pc((inside > 0.3) & (inside <= 0.6)), pc(inside > 0.6),
                                                             pc(L < 40), pc((L >= 40) & (L <= 70)), pc(L > 70)))
