import json, sys
from pathlib import Path
sys.path.insert(0, "diag/sequencing")
import exposure
tags = sys.argv[1].split(",")
cases = ["saints", "bull", "frog", "bull_cap"]
print("%-9s %-22s | %s" % ("tag", "opts", " | ".join("%-38s" % c for c in cases)))
print("%-9s %-22s | %s" % ("", "", " | ".join("%-38s" % "trims cc  within exact  expo/travel sec" for c in cases)))
for t in tags:
    d = Path("out/bench") / ("x-sequencing" + ("-" + t if t else ""))
    m = json.loads((d / "metrics.json").read_text())
    opts = (d / "OPTS.txt").read_text().strip() if (d / "OPTS.txt").exists() else "(all on)"
    cells = []
    for c in cases:
        x = m[c]
        if "error" in x:
            cells.append("ERROR " + x["error"][:30]); continue
        n, tot, worst = exposure.analyse(d, c)
        cells.append("%3d  %d  %6.2f %6.2f %5.1f/%-6.0f %4.1f" % (x["trims"], x["colour_changes"], x["match_within_tol_pct"], x["exact_match_pct"], tot["exposed"], sum(tot.values()), x["seconds"]))
    print("%-9s %-22s | %s" % (t or "ALL", opts[:22], " | ".join("%-38s" % c for c in cells)))
