"""Abrupt changes of stitched width along plain line (away from junctions and ends).
    python diag/outlines/widthjump.py <pickle> <colour>"""
import pickle, sys
from collections import defaultdict
import numpy as np
PPM = 16

def run(path, colour, verbose=True):
    rec = pickle.load(open(path, "rb"))
    tot = n = jumps = 0
    where = []
    widths = []
    for p in rec["passes"]:
        if p["name"] != colour:
            continue
        for si in p["strokes"]:
            s = rec["strokes"][si]
            if s["as_run"] or s["fine"]:
                continue
            o = s["off"]
            deg = defaultdict(int)
            for u, v, _ in s.get("branches", []):
                deg[u] += 1; deg[v] += 1
            ends = np.array([((c + o[1]) / PPM, (r + o[0]) / PPM) for (r, c), d in deg.items() if d != 2]).reshape(-1, 2)
            for sa in s.get("satin", []):
                if not sa["top"] or len(sa["pts"]) < 8:
                    continue
                pts = np.array(sa["pts"])
                L = np.hypot(*np.diff(pts, axis=0).T)
                mid = (pts[:-1] + pts[1:]) / 2
                de = np.min(np.hypot(*(mid[:, None, :] - ends[None]).transpose(2, 0, 1)), axis=1) if len(ends) else np.full(len(mid), 99.0)
                plain = de > 2.5
                d = np.abs(L[2:] - L[:-2])
                ok = plain[2:] & plain[:-2]
                j = ok & (d > 0.5)
                jumps += int(j.sum()); n += int(ok.sum())
                widths.extend(L[plain].tolist())
                for q in mid[2:][j]:
                    where.append((round(float(q[0]), 1), round(float(q[1]), 1)))
    w = np.array(widths)
    if verbose:
        print("%s %s: plain-line satin stitches %d; width steps > 0.5 mm between next-but-one stitches: %d (%.2f%%)"
              % (path, colour, n, jumps, 100 * jumps / max(n, 1)))
        print("   stitch length on plain line: p5 %.2f p25 %.2f median %.2f p75 %.2f p95 %.2f" % tuple(np.percentile(w, [5, 25, 50, 75, 95])))
        h, _ = np.histogram(w, bins=[0, 0.9, 1.3, 1.7, 2.1, 2.5, 3.5, 9])
        print("   histogram <0.9:%d 0.9-1.3:%d 1.3-1.7:%d 1.7-2.1:%d 2.1-2.5:%d 2.5-3.5:%d >3.5:%d" % tuple(h))
    return jumps, n, where

if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
