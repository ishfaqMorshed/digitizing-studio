#!/usr/bin/env python3
"""Merge: what the painted plan decided, read from the worksheets of a paint_bench run.

    python diag/paint/merge/show_plan.py out/paint/paint [case ...]

Prints per case: notes, warnings, the tone ramps with their base and ground, and every pass in stitch order
(thread, CIE L, base or not, pieces, blocks, pieces left out, mm2 of fill)."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np


def lab_of(rgb):
    v = cv2.cvtColor(np.array([[rgb]], np.uint8), cv2.COLOR_RGB2LAB).astype(float)[0, 0]
    return v[0] * 100 / 255, v[1] - 128, v[2] - 128


out = Path(sys.argv[1])
for f in sorted(out.glob("*_worksheet.json")):
    case = f.name[:-len("_worksheet.json")]
    if sys.argv[2:] and case not in sys.argv[2:]:
        continue
    d = json.loads(f.read_text())
    print("===== %s: %s stitches, %s trims, %s colour changes, %d threads" % (
        case, d["stitches"], d["trims"], d["colour_changes"], len({c["hex"] for c in d["colours"]})))
    for n in d["notes"]:
        print("  note: " + n)
    for w in d["warnings"]:
        print("  WARNING: " + w)
    for r in d["decisions"]:
        if r["kind"] == "paint ramp":
            print("  ramp base=%s ground=%s mm2: %s" % (r.get("base_rgb", r.get("base")), r.get("ground_mm2"),
                                                     " ".join("#%02x%02x%02x(L%.0f)" % (tuple(c) + (lab_of(c)[0],)) for c in r["rgb"])))
        elif r["kind"] == "paint pass":
            print("  pass %-8s #%02x%02x%02x L%3.0f a%4.0f b%4.0f %-4s pieces=%4d blocks=%4d left_out=%3d fill=%7.1f" % (
                (r["colour"],) + tuple(r["rgb"]) + lab_of(r["rgb"]) + ("BASE" if r["base"] else "", r["pieces"], r["blocks"], r["left_out"], r["fill_mm2"])))
        else:
            print("  " + json.dumps(r))
