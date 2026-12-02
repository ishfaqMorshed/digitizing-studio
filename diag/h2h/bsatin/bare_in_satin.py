#!/usr/bin/env python3
"""bsatin: thread-free patches inside the Digitizer's own satin regions (lower bound: every stitch of the
region, underlay included, is painted 0.5 mm wide; a patch counts when a 0.3 mm disc fits in it and it is
at least 0.3 mm2). Uses only the trace."""
import json, sys
from pathlib import Path
import numpy as np
import cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
K = 12  # px per mm
res = {}
for case in sys.argv[1:] or ["tiger", "saints", "monogram", "frog", "bull"]:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    tot_area = tot_bare = 0.0
    rows = []
    for r in t["regions"]:
        if r["kind"] != "satin":
            continue
        x0, y0, x1, y1 = r["bounds"]
        ox, oy = x0 - 1, y0 - 1
        W, H = int((x1 - x0 + 2) * K) + 1, int((y1 - y0 + 2) * K) + 1
        P = lambda pts: np.round((np.array(pts) - (ox, oy)) * K).astype(np.int32)
        m = np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [P(r["shell"])], 1)
        for h in r.get("rings", []):
            cv2.fillPoly(m, [P(h)], 0)
        cov = np.zeros((H, W), np.uint8)
        for _k, p in r["paths"]:
            if len(p) > 1:
                cv2.polylines(cov, [P(p)], False, 1, thickness=int(round(0.5 * K)))
        bare = (m > 0) & (cov == 0)
        rad = int(round(0.15 * K))
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1))
        bare = cv2.morphologyEx(bare.astype(np.uint8), cv2.MORPH_OPEN, ker) > 0
        lbl, n = ndi.label(bare)
        patches = []
        for j, sl in enumerate(ndi.find_objects(lbl), 1):
            a = float((lbl[sl] == j).sum()) / K ** 2
            if a >= 0.3:
                cy, cx = ndi.center_of_mass(lbl == j)
                patches.append((round(a, 2), round(cx / K + ox, 1), round(cy / K + oy, 1)))
        b = sum(p[0] for p in patches)
        tot_area += r["area"]; tot_bare += b
        if patches:
            rows.append((b, r["id"], r["path"], r["width"], r["area"], sorted(patches, reverse=True)[:6]))
    rows.sort(reverse=True)
    print("%s: satin regions %.0f mm2, bare patches %.1f mm2 (%.2f%%) in %d regions" % (case, tot_area, tot_bare, 100 * tot_bare / max(tot_area, 1e-9), len(rows)))
    for b, oid, path, w, a, ps in rows[:8]:
        print("    %-4s %-15s w=%.2f area=%7.1f bare %.2f mm2 (%.1f%%)  biggest (mm2, x, y): %s" % (oid, path, w, a, b, 100 * b / a, ps[:4]))
    res[case] = dict(satin_area=round(tot_area, 1), bare=round(tot_bare, 2), pct=round(100 * tot_bare / max(tot_area, 1e-9), 2),
                     regions=[dict(id=o, path=p, bare=round(b, 2), patches=ps) for b, o, p, w, a, ps in rows])
(ROOT / "out/h2h/x-bsatin/bare_in_satin.json").write_text(json.dumps(res, indent=1))
