#!/usr/bin/env python3
"""Check of the lead's edge_scatter_mm. The scorer's signed distance to the artwork edge has no zero level: a stitched
edge pixel just inside the drawn shape reads -1/16 mm and one just outside +1/16 mm (a jump of two steps), so an edge
that sits ON the artwork edge is scored as more scattered than one that sits a little outside it. This redoes the
number for every design with the half-step taken out (inside: -(d - 0.5), outside: +(d - 0.5)), and adds the mean
absolute deviation and the standard deviation, which do not depend on where the median falls.
    .venv/bin/python diag/h2h/aself/scatter_recheck.py [case,case]"""
import json, sys
from pathlib import Path
import cv2, numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h")); sys.path.insert(0, str(ROOT))
import common, score as S
PPM = S.PPM
only = sys.argv[1] if len(sys.argv) > 1 else ""
out = {}
print("%-12s %-7s %8s %10s %10s %8s %8s" % ("design", "side", "scorer", "corrected", "mean|dev|", "sd", "offset"))
for case in common.cases(only):
    name = case["name"]
    ff = common.OUT / "frames" / (name + ".json")
    if not ff.exists():
        continue
    fr = json.loads(ff.read_text())["sides"]
    rgb, ink, foot, fabric = S.target(case)
    for side in ("ours", "theirs"):
        f = common.OUT / side / (name + "_stitches.json")
        if side not in fr or not f.exists():
            continue
        seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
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
        ker3 = np.ones((3, 3), np.uint8)
        s1, s2 = [], []
        for k in range(len(cols)):
            I, M = ideal == k, T == k
            if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
                continue
            din, dout = ndi.distance_transform_edt(I), ndi.distance_transform_edt(~I)
            phi = (dout - din) / PPM
            phi2 = np.where(I, -(din - 0.5), dout - 0.5) / PPM
            mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
            ok = mb & (np.abs(phi) <= S.MATCH)
            s1.append(phi[ok]); s2.append(phi2[ok])
        if not s1:
            continue
        s1, s2 = np.concatenate(s1), np.concatenate(s2)
        sc = lambda s: 1.4826 * float(np.median(np.abs(s - np.median(s))))
        row = dict(scorer=round(sc(s1), 3), corrected=round(sc(s2), 3), mean_abs=round(float(np.abs(s2 - np.median(s2)).mean()), 3),
                   sd=round(float(s2.std()), 3), offset=round(float(np.median(s2)), 3))
        out.setdefault(name, {})[side] = row
        print("%-12s %-7s %8.3f %10.3f %10.3f %8.3f %+8.3f" % (name, side, row["scorer"], row["corrected"], row["mean_abs"], row["sd"], row["offset"]), flush=True)
(ROOT / "out" / "h2h" / "x-aself" / "scatter_recheck.json").write_text(json.dumps(out, indent=1))
for key in ("scorer", "corrected", "mean_abs", "sd"):
    w = [0, 0, 0]
    for n, v in out.items():
        if "ours" in v and "theirs" in v:
            a, b = v["ours"][key], v["theirs"][key]
            w[0 if a < b else 1 if b < a else 2] += 1
    print("%-10s better on: Studio %d | Digitizer %d | tie %d" % (key, *w))
