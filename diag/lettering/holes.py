#!/usr/bin/env python3
"""Holes closed by fill_thin_holes: what is inside, and is that detail really stitched later (on top)?  holes.py [outdir]"""
import pickle, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "diag/lettering/out_baseline2")
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
P = 16
lab, pieces = REC["lab"], REC["pieces"]
names = {0: "black", 1: "silver", 2: "red", 3: "yellow", 4: "orange", 5: "grey", 6: "cream", -1: "bg"}
pass_ci = {}
for p in pieces:
    v = lab[p["sl"]][p["m"]]; v = v[v >= 0]
    if v.size: pass_ci.setdefault(p["pas"], int(np.bincount(v).argmax()))
# own-colour map of piece index (pieces of the hole's own colour)
own = np.full(lab.shape, -1, np.int32)
for i, p in enumerate(pieces):
    ci = pass_ci[p["pas"]]
    sub = own[p["sl"]]
    sub[p["m"] & (lab[p["sl"]] == ci)] = i
tot = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
rows = []
for i, p in enumerate(pieces):
    if p["stroke"] or p["m"].shape == lab.shape:
        continue
    ci = pass_ci[p["pas"]]
    foreign = p["m"] & (lab[p["sl"]] != ci)
    if not foreign.any():
        continue
    hl, n = ndi.label(foreign)
    for k in range(1, n + 1):
        h = hl == k
        a = h.sum() / P ** 2
        if a < 0.3:
            continue
        inside = lab[p["sl"]][h]
        hc = int(np.bincount(inside[inside >= 0]).argmax()) if (inside >= 0).any() else -1
        ow = own[p["sl"]][h]
        later = np.array([pieces[j]["pas"] > p["pas"] for j in ow[ow >= 0]])
        a_later = later.sum() / P ** 2
        a_earlier = (~later).sum() / P ** 2
        a_none = (ow < 0).sum() / P ** 2
        t = tot[(names[ci], names[hc])]
        t[0] += 1; t[1] += a_later; t[2] += a_earlier; t[3] += a_none
        ys, xs = np.nonzero(h)
        rows.append((a_earlier + a_none, i, p["pas"], names[ci], names[hc], a, a_later, a_earlier, a_none,
                     (p["sl"][1].start + xs.mean()) / P, (p["sl"][0].start + ys.mean()) / P))
print("fill colour <- hole colour : holes closed, mm2 where the detail IS stitched later / was stitched EARLIER (now buried) / is never stitched")
for k, t in sorted(tot.items(), key=lambda kv: -(kv[1][2] + kv[1][3])):
    print("  %-7s <- %-7s  n=%2d   later %5.1f   earlier(buried) %5.1f   never %5.1f" % (*k, *t))
print("worst holes:")
for r in sorted(rows, reverse=True)[:12]:
    print("  piece %3d pass %d %-6s hole of %-6s %5.1f mm2: later %.1f earlier %.1f never %.1f at (%.0f,%.0f)" % r[1:])
