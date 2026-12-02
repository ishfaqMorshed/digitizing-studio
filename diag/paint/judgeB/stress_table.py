#!/usr/bin/env python3
"""Judge B: one table of every stress result in diag/paint/judgeB/stress/."""
import glob
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = {}
for f in sorted(glob.glob(str(HERE / "stress" / "*" / "*.json"))):
    if f.endswith(("_stitches.json", "_worksheet.json")):
        continue
    d = json.load(open(f))
    rows[(d["engine"], d["case"])] = d
engs = ["satin", "paint-colour", "paint-flatten", "paint-layers", "paint-lettering"]
cases = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] != "-v" else sorted({c for _, c in rows})
for c in cases:
    print("==", c)
    for e in engs:
        d = rows.get((e, c))
        if not d:
            print("  %-16s (no result)" % e)
            continue
        s = d.get("score") or {}
        base = [n[:60] for n in (d.get("notes") or []) if "Base layer" in n or "Ground:" in n]
        mode = "PAINT" if any("omplex artwork" in n or "Painted artwork" in n for n in (d.get("notes") or [])) else "flat "
        print("  %-16s %-10s %s %6.1fs %5.0fMB size %sx%s st %s trims %s cc %s thr %s blocks %s tiny %s longest %s over7 %s | colour_err %s wrong %s lost %s bare %s spill %s overbuilt %s | plan %s %s" % (
            e, d["status"], mode, d.get("seconds", 0), d.get("peak_rss_mb", 0), d.get("width_mm"), d.get("height_mm"), d.get("stitches"), d.get("trims"),
            d.get("colour_changes"), d.get("threads"), d.get("blocks"), d.get("tiny_blocks"), d.get("longest_stitch_mm"),
            d.get("stitches_over_7mm"), s.get("colour_err"), s.get("wrong_pct"), s.get("main_lost"), s.get("bare_pct"),
            s.get("spill_pct"), s.get("overbuilt_pct"), d.get("plan_sha"), base or "", ) + "  warnings %d" % len(d.get("warnings") or []))
        if d["status"] != "ok":
            print("        ", (d.get("message") or "")[:400])
        if d.get("score_error"):
            print("         score error:", d["score_error"])
        if "-v" in sys.argv:
            for w in d.get("warnings") or []:
                print("         warning:", w[:160])
