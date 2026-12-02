#!/usr/bin/env python3
"""Trims per design from out/h2h/metrics.json plus block counts from the stitch plans."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
M = json.loads((ROOT / "out/h2h/metrics.json").read_text())
cases = [c["name"] for c in json.loads((ROOT / "h2h/cases.json").read_text())]
src = {c["name"]: c["from"] for c in json.loads((ROOT / "h2h/cases.json").read_text())}
def plan(side, case):
    f = ROOT / "out/h2h" / side / (case + "_stitches.json")
    if not f.exists():
        return None
    return [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
print("%-12s %-9s | %7s %5s %6s %6s %5s %5s | %7s %5s %6s %6s %5s %5s" % ("design", "artwork", "S.st", "S.trm", "S./1k", "S.blk", "S.col", "S.tny", "D.st", "D.trm", "D./1k", "D.blk", "D.col", "D.tny"))
rows = {}
for case in cases:
    r = [case, src[case]]
    for side in ("ours", "theirs"):
        m = M.get(case, {}).get(side)
        p = plan(side, case)
        if not m or "trims" not in m or p is None:
            r += [None] * 6
            continue
        nb = sum(len(c["blocks"]) for c in p)
        r += [m["stitches"], m["trims"], round(1000.0 * m["trims"] / m["stitches"], 1), nb, len(p), m["tiny_blocks"]]
    rows[case] = r
    f = lambda v: "-" if v is None else str(v)
    print("%-12s %-9s | %7s %5s %6s %6s %5s %5s | %7s %5s %6s %6s %5s %5s" % tuple(f(v) for v in r))
(ROOT / "out/h2h/x-bseq/trim_table.json").write_text(json.dumps(rows, indent=1))
