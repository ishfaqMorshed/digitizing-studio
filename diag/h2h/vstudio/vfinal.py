#!/usr/bin/env python3
"""checker vstudio: the final table, all 16 designs: stitches / trims / bare % / edge wobble mm for Studio now, Studio with
the rules that passed (safe), Studio with all six as proposed (all6) and Digitizer. From out/h2h/x-vstudio/metrics.json
(Digitizer re-scored by me with the same functions when present, else the lead's out/h2h/metrics.json)."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
M = json.loads((ROOT / "out/h2h/x-vstudio/metrics.json").read_text())
L = json.loads((ROOT / "out/h2h/metrics.json").read_text())
cols = [("base", "Studio now"), ("safe", "Studio + rules that passed"), ("all6", "Studio + all six as proposed"), ("theirs", "Digitizer")]
f = lambda m: "%6s %4s %5s %6s" % (m.get("stitches"), m.get("trims"), m.get("bare_pct"), m.get("edge_wobble_mm"))
print("%-12s" % "design" + "".join("| %-28s" % c[1] for c in cols))
print("%-12s" % "" + "".join("| %-28s" % "stitch trim bare%  wobble" for c in cols))
tot = {c[0]: [0, 0] for c in cols}
wins = {c[0]: [0, 0] for c in cols}
for name in M["base"]:
    row = "%-12s" % name
    T = M.get("theirs", {}).get(name) or L[name]["theirs"]
    for v, _ in cols:
        m = T if v == "theirs" else M[v][name]
        row += "| %-28s" % f(m)
        tot[v][0] += m["stitches"]; tot[v][1] += m["trims"]
        if v != "theirs":
            wins[v][0] += m["stitches"] <= T["stitches"]; wins[v][1] += m["trims"] <= T["trims"]
    print(row)
print("%-12s" % "TOTAL" + "".join("| %6d %4d %-16s" % (tot[v][0], tot[v][1], "") for v, _ in cols))
for v, n in cols[:3]:
    print("%s: at or below Digitizer on stitches in %d of 16 designs, on trims in %d of 16" % (n, wins[v][0], wins[v][1]))
