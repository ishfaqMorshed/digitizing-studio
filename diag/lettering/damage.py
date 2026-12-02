#!/usr/bin/env python3
"""Attribute every wrong / bare pixel of the stitch-out to the piece (and stitch method) responsible.
   python diag/lettering/damage.py [outdir]
Same simulation as bench.py (polyline thickness 2 + 0.2 mm closing per pass), but per piece."""
import pickle, sys
from collections import defaultdict
from pathlib import Path
import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "diag/lettering/out_baseline")
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
PPM, TOL = 16, 0.3
target, lab, pieces = REC["lab_before_clean"], REC["lab"], REC["pieces"]
H, W = lab.shape
r = int(0.2 * PPM)
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))

pass_ci = {}
for p in pieces:
    v = lab[p["sl"]][p["m"]]
    v = v[v >= 0]
    if v.size:
        pass_ci.setdefault(p["pas"], int(np.bincount(v).argmax()))

top = np.full((H, W), -1, np.int32)        # colour index on top
top_piece = np.full((H, W), -1, np.int32)
foot = {}
npass = max(p["pas"] for p in pieces) + 1
for pn in range(npass):
    layer_all = np.zeros((H, W), np.uint8)
    owner = np.full((H, W), -1, np.int32)
    for i, p in enumerate(pieces):
        if p["pas"] != pn or not p["blocks"]:
            continue
        layer = np.zeros((H, W), np.uint8)
        for b in p["blocks"]:
            cv2.polylines(layer, [np.round(np.array(b) * PPM).astype(np.int32)], False, 1, thickness=2)
        layer_all |= layer
        f = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0
        foot[i] = f
        owner[f] = i
    f_all = cv2.morphologyEx(layer_all, cv2.MORPH_CLOSE, ker) > 0   # as the bench does it (whole pass at once)
    idx = ndi.distance_transform_edt(owner < 0, return_distances=False, return_indices=True)
    own_full = owner[idx[0], idx[1]]
    top[f_all] = pass_ci[pn]
    top_piece[f_all] = own_full[f_all]

design = target != -1
wrong = design & (top != target) & (top != -1)
bare = design & (top == -1)
spill = ~design & (top != -1)
edges = np.zeros(target.shape, bool)
edges[:, 1:] |= target[:, 1:] != target[:, :-1]
edges[1:] |= target[1:] != target[:-1]
depth = ndi.distance_transform_edt(~edges) / PPM
n = float(design.sum())
print("exact %.2f  within-tol %.2f  bare %.2f  (bench baseline: 86.81 / 98.64 / 0.35)" % (
    100 * (1 - (wrong | bare).sum() / n), 100 * (1 - ((wrong | bare) & (depth > TOL)).sum() / n), 100 * bare.sum() / n))

names = {ci: None for ci in range(8)}
for p in pieces:
    names[pass_ci[p["pas"]]] = p["name"]
names[1], names[6] = "silver", "cream"

bad = wrong & (depth > TOL)
print("\nwrong beyond tol: %.1f mm2 total; bare %.1f mm2 (beyond tol %.1f)" % (bad.sum() / PPM ** 2, bare.sum() / PPM ** 2, (bare & (depth > TOL)).sum() / PPM ** 2))
# by (top colour over target colour)
tab = defaultdict(float)
for tc in range(7):
    for gc in range(7):
        a = (bad & (top == tc) & (target == gc)).sum() / PPM ** 2
        if a > 0.3:
            tab[(names[tc], names[gc])] = a
print("\nwrong>tol by (thread on top -> artwork colour), mm2:")
for k, a in sorted(tab.items(), key=lambda kv: -kv[1]):
    print("   %-8s over %-8s %6.1f" % (k[0], k[1], a))

by_method, by_piece = defaultdict(float), defaultdict(float)
ids, cnt = np.unique(top_piece[bad], return_counts=True)
for i, c in zip(ids, cnt):
    by_piece[int(i)] = c / PPM ** 2
    by_method[(pieces[i]["name"], pieces[i]["method"])] += c / PPM ** 2
print("\nwrong>tol by method of the piece on top, mm2:")
for k, a in sorted(by_method.items(), key=lambda kv: -kv[1])[:20]:
    print("   %-8s %-20s %6.1f" % (k[0], k[1], a))
print("\ntop 25 pieces:")
for i, a in sorted(by_piece.items(), key=lambda kv: -kv[1])[:25]:
    p = pieces[i]
    sl = p["sl"]
    print("   piece %3d pass %d %-7s %-18s area %6.1f med %.2f len %5.1f at (%.0f,%.0f)mm  wrong %.1f mm2" % (
        i, p["pas"], p["name"], p["method"], p["area"], p["med"], p["length"],
        (sl[1].start + sl[1].stop) / 2 / PPM, (sl[0].start + sl[0].stop) / 2 / PPM, a))

# bare: which colour was supposed to be there, and was the pixel in any piece?
pid = np.full(lab.shape, -1, np.int32)
for i, p in enumerate(pieces):
    pid[p["sl"]][p["m"]] = i
print("\nbare fabric by artwork colour (mm2), and how much of it was never assigned to any piece:")
for gc in range(7):
    b = bare & (target == gc)
    if b.sum():
        print("   %-8s %5.1f   unassigned %5.1f" % (names[gc], b.sum() / PPM ** 2, (b & (pid < 0)).sum() / PPM ** 2))
print("\npixels of each colour never assigned to a piece (dropped by filters), mm2:")
for gc in range(7):
    u = (lab == gc) & (pid < 0)
    print("   %-8s %6.1f of %7.1f" % (names[gc], u.sum() / PPM ** 2, (lab == gc).sum() / PPM ** 2))
np.savez_compressed(outdir / "sim.npz", top=top, top_piece=top_piece, bad=bad, bare=bare, target=target)
