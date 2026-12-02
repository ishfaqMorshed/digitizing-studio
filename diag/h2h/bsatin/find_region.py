import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
case, x, y = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
try:
    from shapely.geometry import Polygon, Point
    have = True
except Exception:
    have = False
for r in t["regions"]:
    b = r["bounds"]
    if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
        inside = ""
        if have:
            inside = Polygon(r["shell"], r.get("rings", [])).buffer(0).contains(Point(x, y))
        print(r["id"], r["kind"], r["path"], "w=%.2f" % r["width"], "area=%.1f" % r["area"], r["color"], "bounds", b, "inside", inside)
