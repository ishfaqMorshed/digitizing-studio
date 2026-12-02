#!/usr/bin/env python3
"""bsatin: turn boxes given in Digitizer mm into --crop options for h2h/render_pair.py.
    crops.py tiger ear=4,2,24,24 cheek=0,44,20,66 ...   (or name=oNN[:margin] for a region's box)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
case = sys.argv[1]
t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
sc, (sx, sy) = t["frame"]["scale"], t["frame"]["shift"]
X0, Y0, X1, Y1 = t["ink_box_mm"]
out = []
for spec in sys.argv[2:]:
    name, v = spec.split("=")
    if v.startswith("o"):
        oid, _, m = v.partition(":")
        m = float(m or 1.5)
        r = next(r for r in t["regions"] if r["id"] == oid)
        x0, y0, x1, y1 = r["bounds"]
        x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
    else:
        x0, y0, x1, y1 = [float(q) for q in v.split(",")]
    fx = lambda x: round(((x * sc + sx) - X0) / (X1 - X0), 4)
    fy = lambda y: round(((y * sc + sy) - Y0) / (Y1 - Y0), 4)
    out.append("--crop bsatin_%s=%s,%s,%s,%s" % (name, fx(x0), fy(y0), fx(x1), fy(y1)))
print(" ".join(out))
