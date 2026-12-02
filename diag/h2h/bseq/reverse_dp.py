#!/usr/bin/env python3
"""Same order, each block allowed to be sewn from either end: how many trims become a move of 2 mm or less
(a plain join by Digitizer's own rule)?  Dynamic programme over the two directions of every block, per colour.
Also: the number of trims where the two blocks come within 2 mm of each other somewhere (an upper bound for what
better start and end points could give)."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
D = json.loads((lib.X / "trim_causes.json").read_text())
res = {}
print("%-11s %-2s %6s %10s %12s %12s %14s" % ("design", "", "mid", "jump<=2 now", "after flips", "gap<=2 mm", "gap<=0.6 mm"))
for case in sys.argv[1:] or list(D):
    for side in ("ours", "theirs"):
        if side not in D.get(case, {}):
            continue
        plan = lib.load_plan(side, case)
        now = flips = mid = 0
        for c in plan:
            bl = c["blocks"]
            if len(bl) < 2:
                continue
            mid += len(bl) - 1
            S = [b[0] for b in bl]; E = [b[-1] for b in bl]
            d = lambda p, q: float(np.hypot(*(p - q)))
            now += sum(1 for k in range(1, len(bl)) if d(E[k - 1], S[k]) <= 2.0)
            best = [0, 0]                                   # block k sewn forward / backward
            for k in range(1, len(bl)):
                nb = [0, 0]
                for f in (0, 1):
                    ent = E[k] if f else S[k]
                    nb[f] = max(best[g] + (1 if d((S[k - 1] if g else E[k - 1]), ent) <= 2.0 else 0) for g in (0, 1))
                best = nb
            flips += max(best)
        rows = [r for r in D[case][side]["trims"] if r["cause"] != "colour"]
        g2 = sum(1 for r in rows if r["gap"] <= 2.0); g06 = sum(1 for r in rows if r["gap"] <= 0.6)
        res.setdefault(case, {})[side] = dict(mid=mid, now=now, after_flips=flips, gap_le2=g2, gap_le06=g06)
        print("%-11s %-2s %6d %10d %12d %12d %14d" % (case, "S" if side == "ours" else "D", mid, now, flips, g2, g06))
(lib.X / "reverse_dp.json").write_text(json.dumps(res, indent=1))
