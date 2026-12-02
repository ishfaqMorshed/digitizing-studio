import sys, pickle
from pathlib import Path
import numpy as np
from shapely import wkb
ROOT = Path(__file__).resolve().parents[2]
for case in ("saints", "bull", "frog", "bull_cap"):
    cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (sys.argv[1], case)), "rb"))
    print("==", case)
    for n, p in enumerate(cap["passes"]):
        for kind in ("blob", "tatami", "stroke"):
            L = []
            for o in p["objs"]:
                if o["kind"] != kind: continue
                for b in o["blocks"]:
                    a = np.array(b)
                    if len(a) > 1: L.extend(np.hypot(*np.diff(a, axis=0).T))
            L = np.array(L)
            if len(L) and ((L > 7).sum() or kind == "blob"):
                print("  pass %d %-8s %-6s stitches %5d  >7mm %3d  >5mm %4d  max %.1f  median %.1f  <1mm %d" % (n, p["name"], kind, len(L), (L > 7).sum(), (L > 5).sum(), L.max(), np.median(L), (L<1).sum()))
        for o in p["objs"]:
            if o["kind"] == "blob":
                a = np.array(o["blocks"][0]); L = np.hypot(*np.diff(a, axis=0).T)
                poly = wkb.loads(o["poly"])
                if (L > 7).sum():
                    print("      blob area %.1f mm2 centroid (%.1f, %.1f): %d stitches, %d over 7 mm, max %.1f; hull ratio %.2f" % (poly.area, poly.centroid.x, poly.centroid.y, len(L), (L > 7).sum(), L.max(), poly.area / poly.convex_hull.area))
