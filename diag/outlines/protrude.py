"""Where do the satin needle points land relative to the artwork edge, and where are the outliers?
    python diag/outlines/protrude.py <pickle> <colour>
"""
import pickle
import sys
from collections import defaultdict

import numpy as np
from scipy import ndimage as ndi

PPM = 16


def analyse(path, colour, verbose=True):
    rec = pickle.load(open(path, "rb"))
    lab = rec["lab_raw"]
    seq_names = [p["name"] for p in rec["passes"]]
    # palette index of this colour: the label under most of this colour's stroke masks
    rows = []
    for p in rec["passes"]:
        if p["name"] != colour:
            continue
        for si in p["strokes"]:
            s = rec["strokes"][si]
            if s["as_run"]:
                continue
            o = s["off"]
            m = s["mask"]
            sub = lab[o[0]:o[0] + m.shape[0], o[1]:o[1] + m.shape[1]]
            ci = np.bincount(sub[m][sub[m] >= 0]).argmax()
            own = lab == ci
            dout = ndi.distance_transform_edt(~own) / PPM
            din = ndi.distance_transform_edt(own) / PPM
            deg = defaultdict(int)
            for u, v, _ in s.get("branches", []):
                deg[u] += 1
                deg[v] += 1
            junc = np.array([((c + o[1]) / PPM, (r + o[0]) / PPM) for (r, c), d in deg.items() if d >= 3]).reshape(-1, 2)
            free = np.array([((c + o[1]) / PPM, (r + o[0]) / PPM) for (r, c), d in deg.items() if d == 1]).reshape(-1, 2)
            for sa in s.get("satin", []):
                if not sa["top"] or len(sa["pts"]) < 2:
                    continue
                pts = np.array(sa["pts"])
                ix = np.clip(np.round(pts * PPM).astype(int), 0, [lab.shape[1] - 1, lab.shape[0] - 1])
                sd = dout[ix[:, 1], ix[:, 0]] - din[ix[:, 1], ix[:, 0]]       # + outside, - inside
                dj = np.min(np.hypot(*(pts[:, None, :] - junc[None]).transpose(2, 0, 1)), axis=1) if len(junc) else np.full(len(pts), 99.0)
                df = np.min(np.hypot(*(pts[:, None, :] - free[None]).transpose(2, 0, 1)), axis=1) if len(free) else np.full(len(pts), 99.0)
                ln = np.hypot(*np.diff(pts, axis=0).T)
                ln = np.concatenate([ln, ln[-1:]])
                for q, a, b, c, l in zip(pts, sd, dj, df, ln):
                    rows.append((q[0], q[1], a, b, c, s["fab"]["pull"], si, l, sa["min_hw"]))
    R = np.array(rows)
    if verbose and len(R):
        sd, dj, df, pull = R[:, 2], R[:, 3], R[:, 4], R[0, 5]
        print("%s %s: %d satin needle points, pull %.2f" % (path, colour, len(R), pull))
        print("  signed distance from artwork edge (+ outside): p5 %.2f  p25 %.2f  median %.2f  p75 %.2f  p95 %.2f  max %.2f"
              % tuple(np.percentile(sd, [5, 25, 50, 75, 95, 100])))
        for th in (pull + 0.25, pull + 0.5, 1.0):
            far = sd > th
            nj, nf = (far & (dj < 2.0)).sum(), (far & (dj >= 2.0) & (df < 2.0)).sum()
            print("  beyond %.2f mm outside: %4d points (%.1f%%)  near a junction %d, near a free end %d, elsewhere %d"
                  % (th, far.sum(), 100 * far.mean(), nj, nf, far.sum() - nj - nf))
        deep = sd < -0.35
        print("  more than 0.35 mm short of the edge (inside): %d (%.1f%%), near a junction %d, near free end %d"
              % (deep.sum(), 100 * deep.mean(), (deep & (dj < 2.0)).sum(), (deep & (dj >= 2.0) & (df < 2.0)).sum()))
        nearj, away = dj < 1.5, (dj > 3.0) & (df > 3.0)
        print("  satin stitch length: near junction (<1.5mm) median %.2f p90 %.2f max %.2f | plain line median %.2f p90 %.2f max %.2f"
              % (np.median(R[nearj, 7]) if nearj.any() else 0, np.percentile(R[nearj, 7], 90) if nearj.any() else 0,
                 R[nearj, 7].max() if nearj.any() else 0, np.median(R[away, 7]), np.percentile(R[away, 7], 90), R[away, 7].max()))
    return rec, R


if __name__ == "__main__":
    analyse(sys.argv[1], sys.argv[2])
