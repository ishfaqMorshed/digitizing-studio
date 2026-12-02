#!/usr/bin/env python3
"""bsatin: does the Digitizer open the spacing where a column of a wide region gets narrow? (it sets spacing
from the region's widest point). Same-edge gap by local stitch length, per region width class."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
for case in ["tiger", "saints"]:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    rows = {}
    for r in t["regions"]:
        if r["kind"] != "satin" or not r["path"].startswith("turning"):
            continue
        cls = "region width >= 3 mm (spacing %.3f)" % r["spacing"] if r["width"] >= 3 else "region width < 1.5 mm (spacing %.3f)" % r["spacing"] if r["width"] < 1.5 else None
        if cls is None:
            continue
        for k, p in r["paths"]:
            if k != "top" or len(p) < 6:
                continue
            a = np.array(p)
            L = np.hypot(*np.diff(a, axis=0).T)
            g = np.hypot(*(a[2:] - a[:-2]).T)          # same-edge gap at needle point i+1.. uses stitches i, i+1
            loc = np.minimum(L[:-1], L[1:])
            for lo, hi in ((0, 1.0), (1.0, 1.5), (1.5, 3), (3, 9)):
                m = (loc >= lo) & (loc < hi)
                rows.setdefault((cls, "%.1f-%.1f" % (lo, hi)), []).extend(g[m].tolist())
    print(case)
    for (cls, b), v in sorted(rows.items()):
        v = np.array(v)
        print("   %-42s local stitch %-8s n=%6d  same-edge gap median %.3f mm" % (cls, b, len(v), float(np.median(v))))
    for oid in ("o44", "o49", "o50"):
        r = next((r for r in t["regions"] if r["id"] == oid), None)
        if r and r.get("branches"):
            w = [b["widths"] for b in r["branches"]]
            tops = np.concatenate([np.hypot(*np.diff(np.array(p), axis=0).T) for k, p in r["paths"] if k == "top"])
            print("   %s w=%.2f pull %.2f/side: drawn column width p5/50/95 per branch %s -> stitch length median %.2f" % (oid, r["width"], r["pull"], w[:3], float(np.median(tops))))
