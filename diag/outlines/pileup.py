"""Needle pile-ups: how many penetrations of one colour pass fall inside a 0.5 mm circle.
    python diag/outlines/pileup.py <stitches.json> [name-filter]
"""
import json, sys
import numpy as np
from scipy.spatial import cKDTree
from scipy import ndimage as ndi

def pile(path, name=None, r=0.25, verbose=True):
    d = json.load(open(path))
    out = []
    for pi, c in enumerate(d["colours"]):
        if name and c["name"] != name:
            continue
        pts = np.array([p for b in c["blocks"] for p in b])
        if len(pts) < 2:
            continue
        tr = cKDTree(pts)
        cnt = np.array([len(x) for x in tr.query_ball_point(pts, r)])
        # cluster the hot points (>= 8 in the circle) into distinct spots
        hot = pts[cnt >= 8]
        spots = []
        if len(hot):
            t2 = cKDTree(hot)
            seen = np.zeros(len(hot), bool)
            for i in np.argsort(-cnt[cnt >= 8]):
                if seen[i]:
                    continue
                grp = t2.query_ball_point(hot[i], 1.0)
                seen[grp] = True
                spots.append((hot[i][0], hot[i][1], int(cnt[cnt >= 8][i])))
        out.append((pi, c["name"], len(pts), int(cnt.max()), len(spots), spots))
        if verbose:
            print("pass %d %-10s points %5d  max in 0.5mm circle %2d  spots with >=8: %d" % (pi, c["name"], len(pts), cnt.max(), len(spots)))
            for s in sorted(spots, key=lambda s: -s[2])[:8]:
                print("      (%.1f, %.1f) x%d" % s)
    return out

if __name__ == "__main__":
    pile(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
