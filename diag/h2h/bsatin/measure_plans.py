#!/usr/bin/env python3
"""bsatin: the same satin ruler on three sources: Digitizer plans, Studio plans, the hand-digitized bull.
    .venv/bin/python diag/h2h/bsatin/measure_plans.py"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
res = {}


def plan_runs(blocks):
    runs, n_all = [], 0
    for b in blocks:
        n_all += len(b) - 1
        runs += S.satin_runs(b)
    return runs, n_all


def do(name, blocks):
    runs, n_all = plan_runs(blocks)
    s = S.summarise2(runs)
    s["all_stitches"] = n_all
    s["satin_share"] = round(100.0 * s.get("stitches", 0) / max(1, n_all), 1)
    res[name] = s
    S.show(name, s)
    print("%-22s satin share of all stitches %.1f%% (%d of %d)" % ("", s["satin_share"], s.get("stitches", 0), n_all))


for case in ["tiger", "saints", "monogram", "frog", "bull"]:
    for side, label in (("theirs", "Digitizer"), ("ours", "Studio")):
        f = ROOT / "out/h2h" / side / (case + "_stitches.json")
        if not f.exists():
            continue
        plan = S.load_plan(f)
        do("%s %s" % (label, case), [b for _rgb, _n, bl in plan for b in bl])
man = S.read_dst(ROOT / "samples/manual_bull/bull_manual.dst")
do("Hand-digitized bull", [b for bl in man for b in bl])
(ROOT / "out/h2h/x-bsatin/measure_plans.json").write_text(json.dumps(res, indent=1))
