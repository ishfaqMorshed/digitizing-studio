#!/usr/bin/env python3
"""eye3: the lead's edge_lost_pct, split by thread colour (same code path as h2h/score.py edges()).
  .venv/bin/python diag/h2h/eye3/edge_lost_by_colour.py <case> <side> [stitches.json]"""
import json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common, score
PPM, MATCH = score.PPM, score.MATCH
name, side = sys.argv[1], sys.argv[2]
path = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "out/h2h" / side / (name + "_stitches.json")
case = common.cases(name)[0]
rgb, ink, foot, fabric = score.target(case)
fr = json.loads((ROOT / "out/h2h/frames" / (name + ".json")).read_text())["sides"][side]
seq = [c for c in json.loads(path.read_text())["colours"] if c["blocks"]]
top = score.paint(ink.shape, seq, fr["scale"], np.array(fr["shift"]))
cols, key_of = [], {}
for c in seq:
    k = tuple(c["rgb"])
    if k not in key_of:
        key_of[k] = len(cols); cols.append(c.get("art_rgb", c["rgb"]))
pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
lab = score.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
pal = score.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
fabric_like = [k for k in range(len(cols)) if np.linalg.norm(pal[k] - pal[-1]) < 10]
near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
for k in fabric_like:
    near[near == k] = len(cols); T = np.where(T == k, -1, T)
ideal = score.smooth_labels([near == k for k in range(len(pal))], 0.15 * PPM)
ideal[ideal == len(cols)] = -1
ideal[~foot] = -1
ker3 = np.ones((3, 3), np.uint8)
tot_l = tot_n = 0
print("%s %s  (threads left out as fabric-like: %s)" % (name, side, [cols[k] for k in fabric_like]))
for k in range(len(cols)):
    I, M = ideal == k, T == k
    if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
        print("   %-18s artwork area %7.1f mm2, stitched on top %7.1f mm2  -> not compared" % (cols[k], I.sum() / PPM**2, M.sum() / PPM**2)); continue
    mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
    ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
    to_m = ndi.distance_transform_edt(~mb) / PPM
    lost = int((to_m[ib] > MATCH).sum())
    tot_l += lost; tot_n += int(ib.sum())
    print("   %-18s artwork area %7.1f mm2, stitched on top %7.1f mm2, artwork edge %6.0f mm, lost %5.1f%%" % (
        cols[k], I.sum() / PPM**2, M.sum() / PPM**2, ib.sum() / PPM, 100.0 * lost / max(1, ib.sum())))
print("   all colours: lost %.2f%%" % (100.0 * tot_l / max(1, tot_n)))
