#!/usr/bin/env python3
"""For every tatami polygon: number of sections, travel links made during the top layer, and how much
of that travel lies on rows already stitched (it stays visible on top of the fill).  travel.py [outdir] [engine]"""
import importlib.util, pickle, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "diag/lettering/out_baseline")
engine = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "engines/baseline")
spec = importlib.util.spec_from_file_location("eng", engine / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
fab = dict(eng.FABRICS["fleece"]); fab["pull"] += 0.05
log = []
orig_route = eng.Router.route
def route(self, a, b):
    out = orig_route(self, a, b)
    if out is not None and self.filled.any() and FLAG[0]:
        pts = np.array([a] + list(out))
        seg = np.hypot(*np.diff(pts, axis=0).T)
        # sample the path, count the length lying on already-stitched rows
        n_on = 0.0
        for p, q, L in zip(pts, pts[1:], seg):
            k = max(1, int(L / 0.2))
            t = (np.arange(k) + 0.5) / k
            xy = p + (q - p) * t[:, None]
            px = self._px(xy)
            h, w = self.filled.shape
            ok = (px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] >= 0) & (px[:, 1] < h)
            on = np.zeros(k, bool); on[ok] = self.filled[px[ok, 1], px[ok, 0]] > 0
            n_on += L * on.mean()
            if CUR[0] is not None:                      # inside the real shape (not the hidden under-lap ring)
                m, off = CUR[0]
                r = np.round(xy[:, 1] * 16).astype(int) - off[0]; c = np.round(xy[:, 0] * 16).astype(int) - off[1]
                okk = (r >= 0) & (r < m.shape[0]) & (c >= 0) & (c < m.shape[1])
                ins = np.zeros(k, bool); ins[okk] = m[r[okk], c[okk]]
                VIS[0] += L * (on & ins).mean()
        log.append((float(seg.sum()), n_on))
    elif out is None and self.filled.any() and FLAG[0]:
        log.append((None, None))
    return out
eng.Router.route = route
FLAG = [False]; CUR = [None]; VIS = [0.0]
from scipy import ndimage as ndi
orig_fp = eng.fill_points
def fp(poly, angle, spacing, L, start, router, mark=False):
    FLAG[0] = mark
    try:
        return orig_fp(poly, angle, spacing, L, start, router, mark)
    finally:
        FLAG[0] = False
eng.fill_points = fp
orig_bs = eng.build_sections
nsec = []
def bs(rows):
    s = orig_bs(rows); nsec.append(len([x for x in s if x])); return s
eng.build_sections = bs
tot = defaultdict(lambda: [0, 0, 0, 0.0, 0.0, 0])
word = {2: "S", 7: "T", 6: "R", 4: "Y", 5: "B", 3: "K", 9: "S-top", 10: "S-bot", 14: "A", 8: "I", 11: "N-left", 12: "N-right", 13: "T", 15: "S"}
print("piece  letter   poly_area holes  top-sections  travel-links  travel_mm  of-which-on-finished-rows_mm  trims")
for i, p in enumerate(REC["pieces"]):
    for s in p["sub"]:
        if s["kind"] != "tatami":
            continue
        log.clear(); nsec.clear(); VIS[0] = 0.0
        CUR[0] = (ndi.binary_erosion(p["m"], iterations=3), (p["sl"][0].start, p["sl"][1].start))
        blocks = eng.tatami(s["poly"], p["angle"], fab)
        links = [l for l in log if l[0] is not None]
        fails = sum(1 for l in log if l[0] is None)
        t = tot[(p["pas"], p["name"])]
        t[0] += 1; t[1] += nsec[-1]; t[2] += len(links); t[3] += sum(l[0] for l in links); t[4] += sum(l[1] for l in links); t[5] += VIS[0]
        if p["pas"] == 1:
            own = eng.mask_to_polys(p["m"], (p["sl"][0].start, p["sl"][1].start))
            n_own = sum(len([x for x in orig_bs(eng.row_segments(eng.affinity.rotate(q, -p["angle"], origin=(0, 0)), fab["fill"])) if x]) for q in own)
            extra = "   ungrown letter polygon: %d sections, %d holes" % (n_own, sum(len(q.interiors) for q in own))
            print("  %3d  %-8s %7.1f   %3d    %3d          %3d        %6.1f     %6.1f           %d" % (
                i, word.get(i, "?"), s["area"], s["holes"], nsec[-1], len(links), sum(l[0] for l in links), sum(l[1] for l in links), 0) + "   VISIBLE inside letter: %.1f mm" % VIS[0] + extra)
print("\nper pass: polygons, top sections, travel links, travel mm, on finished rows mm, trims inside fills")
for k in sorted(tot):
    t = tot[k]
    print("  pass %d %-7s polys %2d sections %3d links %3d travel %6.1f mm  on-top %6.1f mm  visible-inside-shape %.1f mm" % (k[0], k[1], *t))
