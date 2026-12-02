#!/usr/bin/env python3
"""Score a variant folder out/h2h/x-eye2/<variant>/ with the harness's scorer (read-only import) and print it
beside the two current results. Run with this folder's .venv python.   --base ours|theirs"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score as S

KEYS = ["stitches", "trims", "colour_changes", "bare_pct", "edge_extra_pct", "edge_lost_pct", "edge_rough_pct", "edge_scatter_mm",
        "colour_err_art", "enclosed_bg_stitched_pct", "overbuilt_pct", "satin_pct", "short_stitch_pct", "longest_stitch_mm", "stitches_over_7mm", "tiny_blocks"]
ap = argparse.ArgumentParser()
ap.add_argument("--variant", required=True)
ap.add_argument("--only", required=True)
a = ap.parse_args()
out = common.OUT / "x-eye2" / a.variant
mfile = out / "metrics.json"
res = json.loads(mfile.read_text()) if mfile.exists() else {}
base = json.loads((common.OUT / "metrics.json").read_text())
for case in common.cases(a.only):
    name = case["name"]
    m, frame = S.score(case, "x-eye2/" + a.variant)
    res[name] = dict(metrics=m, frame=frame)
    mfile.write_text(json.dumps(res, indent=1))
    print("== %s  variant %s" % (name, a.variant))
    print("   %-26s %10s %10s %10s" % ("", "Studio now", "Digit. now", a.variant))
    for k in KEYS:
        print("   %-26s %10s %10s %10s" % (k, base[name]["ours"].get(k), base[name]["theirs"].get(k), m.get(k)))
