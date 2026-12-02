#!/usr/bin/env python3
"""bsatin: how often each satin path was taken, and why the simpler one was turned down."""
import json, sys
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[3]
cases = sys.argv[1:] or ["fqs", "saints", "tiger", "monogram", "bull", "text_lowres", "frog"]
tot = defaultdict(lambda: [0, 0])
why = defaultdict(int)
allst = 0
for case in cases:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    per = defaultdict(lambda: [0, 0, []])
    for r in t["regions"]:
        n = sum(len(p) for _k, p in r["paths"])
        allst += n
        per[r["path"]][0] += 1
        per[r["path"]][1] += n
        per[r["path"]][2].append(r["width"])
        tot[r["path"]][0] += 1
        tot[r["path"]][1] += n
        if r["kind"] != "satin":
            continue
        sp = r.get("satin_paths") or {}
        lines = sp.get("lines") or []
        g = (r.get("gaps") or {}).get("share")
        if r["path"] == "turning-single":
            why["single: one centre line, <=18% of crossings rejected"] += 1
        elif r["path"] == "turning-rail":
            if lines and lines[0]["n"] > 1:
                why["rail: shape has several centre lines (joints / barbs)"] += 1
            elif sp.get("branch"):
                why["rail: one centre line but more than 18 pct of crossings rejected"] += 1
            else:
                why["rail: other"] += 1
        elif r["path"] == "split":
            if not sp.get("branch") and not sp.get("rail"):
                why["split: centre line shorter than 1.2 x width (stubby shape)"] += 1
            elif g is not None and g > 0.12:
                why["split: 12 pct gap rule after " + ("single" if not sp.get("rail") else "rail")] += 1
            else:
                why["split: other"] += 1
        elif r["path"] == "tatami-fallback":
            why["tatami fallback"] += 1
    print(case, "total", t["stats"]["stitches"])
    for k, (c, n, ws) in sorted(per.items()):
        print("   %-16s regions %3d  stitches %6d (%4.1f%%)  width %.2f-%.2f" % (k, c, n, 100 * n / max(1, sum(v[1] for v in per.values())), min(ws), max(ws)))
print("ALL")
for k, (c, n) in sorted(tot.items()):
    print("   %-16s regions %3d  stitches %6d (%4.1f%% of path stitches)" % (k, c, n, 100 * n / allst))
for k, v in sorted(why.items()):
    print("   %3d  %s" % (v, k))
