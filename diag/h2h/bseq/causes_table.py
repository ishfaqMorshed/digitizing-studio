#!/usr/bin/env python3
"""Print the trim-cause table (from out/h2h/x-bseq/trim_causes.json) with 'inside one shape' split by jump length."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
D = json.loads((lib.X / "trim_causes.json").read_text())
cases = sys.argv[1:] or list(D)
hdr = ["colour", "tiny", "in<3", "in3-10", "in>=10", "new<3", "new3-10", "new>=10", "end", "TOTAL", "jump<=2", "gap<=0.6", "gap<2&jump>=3", "jump mm"]
print("%-9s %-9s " % ("design", "tool") + " ".join("%8s" % h for h in hdr))
res = {}
for case in cases:
    for side in ("ours", "theirs"):
        if side not in D.get(case, {}):
            continue
        rows = D[case][side]["trims"]
        c = lambda f: sum(1 for r in rows if f(r))
        mid = [r for r in rows if r["cause"] != "colour"]
        v = [c(lambda r: r["cause"] == "colour"), c(lambda r: r["cause"] == "tiny"),
             c(lambda r: r["cause"] == "inside" and r["jump"] < 3), c(lambda r: r["cause"] == "inside" and 3 <= r["jump"] < 10),
             c(lambda r: r["cause"] == "inside" and r["jump"] >= 10),
             c(lambda r: r["cause"] == "new<3"), c(lambda r: r["cause"] == "new3-10"), c(lambda r: r["cause"] == "new>=10"), 1, len(rows) + 1,
             sum(1 for r in mid if r["jump"] <= 2.0), sum(1 for r in mid if r["gap"] <= 0.6),
             sum(1 for r in mid if r["gap"] < 2 and r["jump"] >= 3), round(sum(r["jump"] for r in rows))]
        res.setdefault(case, {})[side] = dict(zip(hdr, v))
        print("%-9s %-9s " % (case, lib.SIDES[side]) + " ".join("%8s" % x for x in v))
(lib.X / "trim_causes_table.json").write_text(json.dumps(res, indent=1))
