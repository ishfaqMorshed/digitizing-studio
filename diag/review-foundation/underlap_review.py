"""Reviewer: does blob_satin stack pull on top of the under-lap?  (p1, bull and saints)
blob_satin is wrapped in memory to record (grown polygon, drawn core, stitches). For every top
stitch end: reach = distance of the needle point outside the DRAWN core. Without stacking the reach
is at most max(under-lap already there, pull + bold) (+ the MIN_SATIN pad on slivers); with stacking
it would be under-lap + pull + bold. The same wrapper run with the core withheld shows the stacked
value for comparison."""
import sys
from pathlib import Path
import numpy as np
from shapely.geometry import Point
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine, run_case

def run(case, withhold):
    eng = load_engine(ROOT / "engines/p1-foundation", "ul_%s_%d" % (case, withhold))
    o = eng.blob_satin
    rec = []
    def bs(poly, fab, core=None):
        res = o(poly, fab, None if withhold else core)
        if res and core is not None and not core.is_empty:
            pts = res[0]
            step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
            n_top = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
            top = pts[len(pts) - n_top:]
            L = [((a[0]-b[0])**2 + (a[1]-b[1])**2) ** 0.5 for a, b in zip(top, top[1:])]
            for p in top:
                rec.append((core.distance(Point(p)), poly.exterior.distance(Point(p)) * (1 if not poly.contains(Point(p)) else -1),
                            float(eng.pull_comp(np.median(L), fab["pull"])) + fab.get("bold", 0.0), fab["overlap"]))
        return res
    eng.blob_satin = bs
    run_case(eng, case, HERE / "underlap" / ("%s_%d" % (case, withhold)))
    return np.array(rec)

for case in ("bull", "saints"):
    for withhold in (0, 1):
        r = run(case, withhold)
        reach, beyond_grown, p, ov = r.T
        lim = np.maximum(ov, p) + 0.12            # pixel-centre tracing and simplify(0.05) tolerance
        print("%-7s %-22s ends %5d | reach outside drawn shape: median %.2f  p95 %.2f  max %.2f mm | ends beyond max(under-lap %.2f, pull+bold %.2f)+0.12: %4d | ends past the grown edge by > 0.05: %d"
              % (case, "core WITHHELD (stacked)" if withhold else "as delivered", len(r), np.median(reach), np.percentile(reach, 95), reach.max(),
                 ov[0], np.median(p), int((reach > lim).sum()), int((beyond_grown > 0.05).sum())))
