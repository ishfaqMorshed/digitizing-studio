#!/usr/bin/env python3
"""bsatin: score a trial plan with the lead's own ruler (h2h/score.py), reading from
out/h2h/x-bsatin/score/<side>/ instead of out/h2h/<side>/. Nothing is written by the scorer.
    .venv/bin/python diag/h2h/bsatin/score_trial.py ours_trial ours monogram [tiger ...]"""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S
side, base_side = sys.argv[1], sys.argv[2]
keys = ["stitches", "trims", "satin_pct", "edge_rough_pct", "edge_scatter_mm", "edge_p95_mm", "edge_lost_pct", "edge_extra_pct", "bare_pct", "spill_pct",
        "colour_err", "short_stitch_pct", "longest_stitch_mm", "overbuilt_pct", "tiny_blocks"]
base = json.loads((ROOT / "out/h2h/metrics.json").read_text())
res = {}
for name in sys.argv[3:]:
    case = common.cases(name)[0]
    keep = common.OUT
    common.OUT = ROOT / "out/h2h/x-bsatin/score"
    t0 = time.time()
    try:
        m, _frame = S.score(case, side)
    finally:
        common.OUT = keep
    b = base.get(name, {}).get(base_side, {})
    res[name] = dict(trial={k: m.get(k) for k in keys}, base={k: b.get(k) for k in keys})
    print("%s (%.0fs)" % (name, time.time() - t0))
    for k in keys:
        print("   %-18s as it is %-8s trial %-8s" % (k, b.get(k), m.get(k)))
(ROOT / "out/h2h/x-bsatin" / ("score_%s.json" % side)).write_text(json.dumps(res, indent=1))
