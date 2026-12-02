#!/usr/bin/env python3
"""Per colour pass of a plan: thread, blocks, stitches, trims by cause, jump travel."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
D = json.loads((lib.X / "trim_causes.json").read_text())
for case in sys.argv[1:]:
    for side in ("ours", "theirs"):
        if side not in D.get(case, {}):
            continue
        plan = lib.load_plan(side, case)
        rows = D[case][side]["trims"]
        print("== %s / %s" % (case, lib.SIDES[side]))
        for p, c in enumerate(plan):
            rr = [r for r in rows if r["p"] == p and r["cause"] != "colour"]
            cnt = {}
            for r in rr:
                k = r["cause"] if r["cause"] != "inside" else ("in<3" if r["jump"] < 3 else "in3-10" if r["jump"] < 10 else "in>=10")
                cnt[k] = cnt.get(k, 0) + 1
            n = sum(len(b) for b in c["blocks"])
            print("  pass %d  #%02x%02x%02x %-28s blocks %4d  stitches %6d  jump %6.0f mm  %s" % (
                p + 1, *c["rgb"], c["name"][:28], len(c["blocks"]), n, sum(r["jump"] for r in rr), cnt))
