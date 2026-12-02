#!/usr/bin/env python3
"""bsatin: crop fractions (for h2h/render_pair.py --crop) round a Digitizer region or a box given in Digitizer mm.
    crop_for.py tiger o34 [margin_mm]        crop_for.py tiger box x0 y0 x1 y1"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
case = sys.argv[1]
t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
sc, (sx, sy) = t["frame"]["scale"], t["frame"]["shift"]
X0, Y0, X1, Y1 = t["ink_box_mm"]
if sys.argv[2] == "box":
    x0, y0, x1, y1 = [float(v) for v in sys.argv[3:7]]
    name = sys.argv[7] if len(sys.argv) > 7 else "box"
else:
    r = next(r for r in t["regions"] if r["id"] == sys.argv[2])
    m = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5
    x0, y0, x1, y1 = r["bounds"]
    x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
    name = sys.argv[2]
fx = lambda x: round(((x * sc + sx) - X0) / (X1 - X0), 4)
fy = lambda y: round(((y * sc + sy) - Y0) / (Y1 - Y0), 4)
print("--crop bsatin_%s=%s,%s,%s,%s" % (name, fx(x0), fy(y0), fx(x1), fy(y1)), "  # %.1f x %.1f mm" % (x1 - x0, y1 - y0))
