#!/usr/bin/env python3
"""The scorer's edge_scatter (signed distance of every stitched edge pixel to the artwork's own edge of that colour),
split by region, with the scorer's own code path (16 px/mm, whole-pixel distances) AND the plain numbers behind it.
    .venv/bin/python diag/h2h/aself/scatter_split.py fqs ours theirs --box F=0,0,0.25,0.76 ..."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h")); sys.path.insert(0, str(ROOT))
import common, score as S
PPM = S.PPM
name = sys.argv[1]
case = common.cases(name)[0]
rgb, ink, foot, fabric = S.target(case)
ys, xs = np.nonzero(ink)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
boxes, sides = {"all": (0, 0, 1, 1)}, []
a = sys.argv[2:]
i = 0
while i < len(a):
    if a[i] == "--box":
        k, v = a[i + 1].split("="); boxes[k] = tuple(float(t) for t in v.split(",")); i += 2
    else:
        sides.append(a[i]); i += 1
fr = json.loads((common.OUT / "frames" / (name + ".json")).read_text())["sides"]
for side in sides:
    seq = [c for c in json.loads((common.OUT / side / (name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    top = S.paint(ink.shape, seq, fr[side]["scale"], np.array(fr[side]["shift"]))
    cols, key_of = [], {}
    for c in seq:
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols); cols.append(c.get("art_rgb", c["rgb"]))
    pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
    T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
    lab = S.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    fabric_like = [k for k in range(len(cols)) if np.linalg.norm(pal[k] - pal[-1]) < 10]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    for k in fabric_like:
        near[near == k] = len(cols); T = np.where(T == k, -1, T)
    ideal = S.smooth_labels([near == k for k in range(len(pal))], 0.15 * PPM)
    ideal[ideal == len(cols)] = -1; ideal[~foot] = -1
    Smap = np.full(ink.shape, np.nan, np.float32)
    ker3 = np.ones((3, 3), np.uint8)
    for k in range(len(cols)):
        I, M = ideal == k, T == k
        if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
            continue
        phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / PPM
        mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
        ok = mb & (np.abs(phi) <= S.MATCH)
        Smap[ok] = phi[ok]
    print(side)
    for bname, (fx0, fy0, fx1, fy1) in boxes.items():
        sl = (slice(int(y0 + fy0 * (y1 - y0)) - 8, int(y0 + fy1 * (y1 - y0)) + 8), slice(int(x0 + fx0 * (x1 - x0)) - 8, int(x0 + fx1 * (x1 - x0)) + 8))
        s = Smap[sl]; s = s[np.isfinite(s)]
        if s.size == 0: continue
        med = np.median(s); dev = np.abs(s - med)
        vals, counts = np.unique(np.round(s * PPM).astype(int), return_counts=True)
        hist = {int(v): round(100 * c / s.size) for v, c in zip(vals, counts) if c / s.size >= 0.03}
        print("   %-6s n %6d  median %+.3f  scatter(1.4826*MAD) %.3f  mean|dev| %.3f  sd %.3f  p95 %.3f   share of edge px by distance in 1/16 mm steps: %s" % (
            bname, s.size, med, 1.4826 * np.median(dev), dev.mean(), s.std(), np.percentile(dev, 95), hist))
