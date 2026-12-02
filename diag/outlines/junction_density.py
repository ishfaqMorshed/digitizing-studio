"""Thread build-up of line work at junction nodes versus along the plain line.
    python diag/outlines/junction_density.py <pickle> <colour>
"""
import pickle, sys
from collections import defaultdict
import numpy as np
from scipy import ndimage as ndi
PPM = 16

def run(path, colour, verbose=True):
    rec = pickle.load(open(path, "rb"))
    lab = rec["lab_raw"]
    H, W = lab.shape
    cell = 0.5
    hh, ww = int(H / PPM / cell) + 1, int(W / PPM / cell) + 1
    res = []
    for p in rec["passes"]:
        if p["name"] != colour:
            continue
        for si in p["strokes"]:
            s = rec["strokes"][si]
            if s["as_run"] or not s.get("blocks"):
                continue
            o = s["off"]
            deg = defaultdict(int)
            for u, v, _ in s.get("branches", []):
                deg[u] += 1; deg[v] += 1
            junc = [((c + o[1]) / PPM, (r + o[0]) / PPM, s["dt"][r, c] / PPM) for (r, c), d in deg.items() if d >= 3]
            if not junc:
                continue
            thread = np.zeros((hh, ww))
            for b in s["blocks"]:
                a = np.array(b)
                seg = np.diff(a, axis=0); L = np.hypot(seg[:, 0], seg[:, 1])
                for i in np.nonzero(L > 0)[0]:
                    n = max(1, int(L[i] / 0.1)); t = (np.arange(n) + 0.5) / n
                    px = a[i, 0] + seg[i, 0] * t; py = a[i, 1] + seg[i, 1] * t
                    np.add.at(thread, (np.clip((py / cell).astype(int), 0, hh - 1), np.clip((px / cell).astype(int), 0, ww - 1)), L[i] / n)
            thread /= cell * cell
            # cells well inside the line: centre within the stroke mask eroded slightly
            yy, xx = np.mgrid[0:hh, 0:ww]
            cx, cy = (xx + 0.5) * cell, (yy + 0.5) * cell
            mfull = np.zeros(lab.shape, bool); m = s["mask"]
            mfull[o[0]:o[0] + m.shape[0], o[1]:o[1] + m.shape[1]] = m
            inner = ndi.binary_erosion(mfull, iterations=2)
            ins = inner[np.clip((cy * PPM).astype(int), 0, H - 1), np.clip((cx * PPM).astype(int), 0, W - 1)]
            dj = np.full((hh, ww), 99.0)
            for jx, jy, jr in junc:
                dj = np.minimum(dj, np.hypot(cx - jx, cy - jy))
            near, far = ins & (dj < 1.0), ins & (dj > 3.0)
            if near.sum() and far.sum():
                res.append((si, len(junc), float(np.median(thread[far])), float(np.median(thread[near])), float(np.percentile(thread[near], 90)), float(thread[near].max())))
    if verbose:
        for r in res:
            print("  stroke %3d junctions %2d: thread mm/mm2 plain line median %.1f | within 1 mm of a junction median %.1f p90 %.1f max %.1f" % r)
    return res

if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
