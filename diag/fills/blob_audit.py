#!/usr/bin/env python3
"""Audit of blob_satin objects, replaying its own geometry: stitch-length spread, rows where the
satin bridges a gap (row cut into 2+ pieces but stitched as one span), edge parallel to stitches,
and how much wider than its own core the grown shape + pull makes each stitch.
Usage: blob_audit.py <capture tag> <case...>"""
import sys, pickle, math, importlib.util
from pathlib import Path
import numpy as np
from shapely import wkb, affinity
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", ROOT / "engines" / "baseline" / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
tag = sys.argv[1]
for case in sys.argv[2:]:
    cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (tag, case)), "rb"))
    N = 0; bridged_rows = 0; bridged_mm = 0.0; maxgap = 0.0; nb = 0; par = 0.0; per = 0.0; cv = []; angs = []; over6 = 0; tot = 0; concave = 0
    for n, p in enumerate(cap["passes"]):
        fab = p["fab"]
        for o in p["objs"]:
            if o["kind"] != "blob":
                continue
            poly = wkb.loads(o["poly"]); N += 1
            rect = poly.minimum_rotated_rectangle
            c = list(rect.exterior.coords)
            e1, e2 = eng.dist(c[0], c[1]), eng.dist(c[1], c[2])
            a, b = (c[0], c[1]) if e1 >= e2 else (c[1], c[2])
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) - 90
            rp = affinity.rotate(poly, -ang, origin=(0, 0))
            rows = [r for r in eng.row_segments(rp, fab["spacing"] / 2, 0.15) if r[2]]
            multi = [r for r in rows if len(r[2]) > 1]
            if multi:
                nb += 1
                bridged_rows += len(multi)
                for _, _, s in multi:
                    g = sum(s[i + 1][0] - s[i][1] for i in range(len(s) - 1))
                    bridged_mm += g; maxgap = max(maxgap, g)
            pts = np.array(o["blocks"][0]); L = np.hypot(*np.diff(pts, axis=0).T)
            top = L[-len(rows):] if len(rows) < len(L) else L
            cv.append(float(np.std(top) / max(np.mean(top), 1e-9)))
            over6 += int((L > 6).sum()); tot += len(L)
            if poly.area / poly.convex_hull.area < 0.8:
                concave += 1
            # edge parallel to the stitch direction (stitches run along x in the rotated frame)
            cc = np.array(rp.exterior.coords); d = np.diff(cc, axis=0)
            rel = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
            rel = np.minimum(rel, 180 - rel)
            LL = np.hypot(d[:, 0], d[:, 1])
            par += LL[rel < 20].sum(); per += LL.sum()
            angs.append(round((ang + 90) % 180))
    print("%s: %d blob satins | %d of them bridge a gap on some rows: %d rows, %.1f mm of thread floating over a gap, widest gap %.1f mm | "
          "stitch length varies inside a blob: median CV %.2f | edge within 20 deg of the stitches: %.0f of %.0f mm (%.0f%%) | "
          "%d shapes fill <80%% of their convex hull | stitches over 6 mm: %d of %d | stitch directions used: %s"
          % (case, N, nb, bridged_rows, bridged_mm, maxgap, float(np.median(cv)) if cv else 0, par, per, 100 * par / max(per, 1e-9), concave, over6, tot, sorted(angs)))
