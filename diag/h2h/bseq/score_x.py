#!/usr/bin/env python3
"""Score an experiment folder with the lead's neutral scorer (h2h/score.py, imported, nothing of the lead's is written).
    .venv/bin/python diag/h2h/bseq/score_x.py <folder under out/h2h, e.g. x-bseq/ours_inst_TJSA> case [case ...]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common, score
side = sys.argv[1]
base = json.loads((ROOT / "out/h2h/metrics.json").read_text())
keys = ["stitches", "trims", "tiny_blocks", "colour_changes", "edge_scatter_mm", "edge_rough_pct", "edge_lost_pct", "bare_pct", "spill_pct", "colour_err", "ssim", "short_stitch_pct", "overbuilt_pct"]
out = {}
f = ROOT / "out/h2h/x-bseq" / ("score_%s.json" % side.replace("/", "_"))
if f.exists():
    out = json.loads(f.read_text())
print("%-11s %-22s " % ("design", "run") + " ".join("%9s" % k[:9] for k in keys))
for case in common.cases(",".join(sys.argv[2:])):
    m, fr = score.score(case, side)
    out[case["name"]] = m
    if fr:
        fd = ROOT / "out/h2h/x-bseq/frames_x"
        fd.mkdir(exist_ok=True)
        (fd / ("%s__%s.json" % (case["name"], side.replace("/", "_")))).write_text(json.dumps(fr))
    f.write_text(json.dumps(out, indent=1))
    for label, mm in (("Studio as delivered", base[case["name"]].get("ours", {})), (side.split("/")[-1], m), ("Digitizer as delivered", base[case["name"]].get("theirs", {}))):
        print("%-11s %-22s " % (case["name"], label[:22]) + " ".join("%9s" % mm.get(k) for k in keys), flush=True)
