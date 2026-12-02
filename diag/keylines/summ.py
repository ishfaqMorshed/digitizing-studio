#!/usr/bin/env python3
"""Summarise a trace json: summ.py <trace.json> [colour index for detail]"""
import json, sys
from collections import Counter, defaultdict
R = json.loads(open(sys.argv[1]).read())
detail = int(sys.argv[2]) if len(sys.argv) > 2 else None
pal = R["pal"]
print("palette:", {i: "#%02x%02x%02x" % tuple(c) for i, c in enumerate(pal)})
print("clean_tails mm2 (lost, gained):", R["tails"])
last = max(p["round"] for p in R["pieces"])
P = [p for p in R["pieces"] if p["round"] == last]
print("\nper colour, final analyse round:")
for ci in range(len(pal)):
    pp = [p for p in P if p["ci"] == ci]
    kept = [p for p in pp if p["fate"] == "kept"]
    st = [p for p in kept if p["stroke"]]
    so = [p for p in kept if not p["stroke"]]
    dr = [p for p in pp if p["fate"] == "dropped_hairline"]
    ti = [p for p in pp if p["fate"].startswith("tiny")]
    print("  colour %d %s: connected comps %d | stroke pieces %d (area %.1f mm2, length %.0f mm) | solid pieces %d (area %.1f) | "
          "DROPPED hairline %d (area %.2f mm2, length %.1f mm) | tiny dropped %d (area %.2f)"
          % (ci, "#%02x%02x%02x" % tuple(pal[ci]), len({p["comp"] for p in pp}), len(st), sum(p["area"] for p in st),
             sum(p["length"] for p in st), len(so), sum(p["area"] for p in so), len(dr), sum(p["area"] for p in dr),
             sum(p["length"] for p in dr), len(ti), sum(p["area"] for p in ti)))
print("\nstitched pieces per pass:")
by = defaultdict(list)
for s in R["stitched"]:
    by[(s["pass_no"], s["name"])].append(s)
for (pn, name), ss in sorted(by.items()):
    st = [s for s in ss if s["stroke"]]
    lk = [p for p in R["passes"] if p["pass_no"] == pn]
    print("  pass %d %-8s pieces %3d  strokes %3d [run %d, fine-satin %d, thin-satin(min width) %d, normal satin %d]  solids %3d | "
          "stitches %5d | blocks before link %s after %s"
          % (pn, name, len(ss), len(st), sum(s["as_run"] for s in st), sum(s["fine"] and not s["as_run"] for s in st),
             sum(s["thin"] and not s["fine"] and not s["as_run"] for s in st), sum(not s["thin"] for s in st),
             len(ss) - len(st), sum(s["stitches"] for s in ss), lk[0]["before"] if lk else "-", lk[0]["after"] if lk else "-"))
if detail is not None:
    print("\nDETAIL colour", detail)
    for p in P:
        if p["ci"] == detail:
            b = [round(v, 1) for v in p["bbox"]]
            if p["fate"].startswith("tiny"):
                print("   comp %3d TINY area %.2f bbox %s" % (p["comp"], p["area"], b)); continue
            print("   comp %3d %-16s %-6s area %6.2f med %.2f p10 %.2f p90 %.2f len %5.1f bbox %s"
                  % (p["comp"], p["fate"], "stroke" if p["stroke"] else "solid", p["area"], p["med"], p["p10"], p["p90"], p["length"], b))
    name = None
    print("  stitched:")
    for s in R["stitched"]:
        if tuple(pal[detail]) and s.get("name") and s["pass_no"] in {pn for (pn, nm), ss in by.items()}:
            pass
    print(R["sheet"])
