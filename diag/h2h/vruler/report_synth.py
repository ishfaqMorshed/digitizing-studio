#!/usr/bin/env python3
"""Print measured-vs-truth for the synthetic plans.  report_synth.py <json> [metric ...] [--variants a,b] [--only x,y]"""
import json, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
opt = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
res = json.load(open(args[0]))
key = "old" if "old" in res[0] else "new"
cols = args[1:] or ["fit_scale", "edge_offset_mm", "edge_scatter_mm", "edge_p95_mm", "edge_wobble_mm", "edge_wobble_p95_mm", "edge_rough2_pct", "edge_rough_pct",
                    "pinholes_per_cm2", "edge_extra_pct", "edge_lost_pct", "bare_pct", "spill_pct", "colour_err_art", "wrong_pct_art", "ssim_art"]
var = set(opt.get("variants", "").split(",")) - {""}
only = set(opt.get("only", "").split(",")) - {""}
print("%-13s %-13s" % ("case", "variant") + "".join("%-17s" % c.replace("edge_", "e_")[:16] for c in cols))
for r in res:
    if (var and r["variant"] not in var) or (only and r["name"] not in only):
        continue
    m, t = r[key], r["truth"]
    if "error" in m:
        print("%-13s %-13s ERROR %s" % (r["name"], r["variant"], m["error"])); continue
    row = "%-13s %-13s" % (r["name"], r["variant"][:13])
    for c in cols:
        v, tv = m.get(c), t.get(c, "")
        row += "%-17s" % ("%s (%s)" % ("-" if v is None else v, "?" if tv is None else tv))[:17]
    print(row)
print("\n(measured (truth); '?' = truth not fixed for this plan, blank = no claim)")
