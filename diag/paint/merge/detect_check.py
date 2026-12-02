#!/usr/bin/env python3
"""Merge: the switch of the merged engine on every file reviewer B's detect_all.py tested (the originals and the
degraded copies in diag/paint/judgeB/degraded), compared with what detect.json records for paint-colour, whose
detector it is. No flat file may be taken for painted.

    python diag/paint/merge/detect_check.py [engines/paint]"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

eng = bench.load_module(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "engines/paint") / "digitize.py", "digitize")
rows = json.loads((ROOT / "diag" / "paint" / "judgeB" / "detect.json").read_text())
n = dict(flat=0, painted=0, ambig=0)
wrong_flat, missed, differ, lowest = [], [], [], (9.0, "")
for r in rows:
    m = eng.paint_measure(*eng.load_image(str(ROOT / r["file"])))
    n[r["kind"]] += 1
    ref = r["paint-colour"]
    if abs(m["flat"] - ref["flat"]) > 1e-6 or abs(m["fit"] - ref["fit"]) > 1e-6 or abs(m["kept"] - ref["kept"]) > 1e-6 or m["painted"] != ref["on"]:
        differ.append(r["file"])
    if r["kind"] == "flat":
        if m["painted"]:
            wrong_flat.append(r["file"])
        margin = max(m["flat"] - eng.PAINT_FLAT_MAX, m["fit"] - eng.PAINT_FIT_MAX, m["kept"] - eng.PAINT_KEPT_MAX)
        lowest = min(lowest, (margin, r["file"]))
    if r["kind"] == "painted" and not m["painted"]:
        missed.append(r["file"])
print("files: %d flat, %d painted, %d ambiguous" % (n["flat"], n["painted"], n["ambig"]))
print("flat files taken for painted: %d %s" % (len(wrong_flat), wrong_flat))
print("nearest flat file to switching: %s, %.3f above its nearest limit" % (lowest[1], lowest[0]))
print("painted files not recognised (they take the flat path): %d %s" % (len(missed), [Path(f).name for f in missed]))
print("files where the three measures or the decision differ from paint-colour's in detect.json: %d %s" % (len(differ), differ))
