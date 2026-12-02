#!/usr/bin/env python3
"""Cross-tab of out/h2h/x-bseq/hidden_travel.json: trim cause x could-it-be-hidden, and per colour pass."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
D = json.loads((lib.X / "hidden_travel.json").read_text())
kinds = ["plain", "straight", "route15", "route40", "none"]
res = {}
for case in sys.argv[1:] or list(D):
    for side in ("ours", "theirs"):
        if side not in D.get(case, {}):
            continue
        rows = D[case][side]
        print("== %s / %s: %d mid-colour trims" % (case, lib.SIDES[side], len(rows)))
        for key in ("any", "dark"):
            print("  cover = %s" % key)
            for grp, f in (("tiny", lambda r: r["cause"] == "tiny"), ("inside", lambda r: r["cause"] == "inside"),
                           ("new shape", lambda r: r["cause"].startswith("new")), ("ALL", lambda r: True)):
                rr = [r for r in rows if f(r)]
                v = [sum(1 for r in rr if r[key] == k) for k in kinds]
                print("    %-10s %4d : " % (grp, len(rr)) + "  ".join("%s %3d" % (k, x) for k, x in zip(kinds, v)))
                res.setdefault(case, {}).setdefault(side, {}).setdefault(key, {})[grp] = dict(zip(kinds, v))
        if "-p" in sys.argv:
            pass
        ps = sorted({r["p"] for r in rows})
        print("  per pass (any):  " + "; ".join("p%d %d/%d" % (p + 1, sum(1 for r in rows if r["p"] == p and r["any"] in ("plain", "straight", "route15")),
                                                               sum(1 for r in rows if r["p"] == p)) for p in ps))
        print("  per pass (dark): " + "; ".join("p%d %d/%d" % (p + 1, sum(1 for r in rows if r["p"] == p and r["dark"] in ("plain", "straight", "route15")),
                                                               sum(1 for r in rows if r["p"] == p)) for p in ps))
(lib.X / "hidden_xtab.json").write_text(json.dumps(res, indent=1))
