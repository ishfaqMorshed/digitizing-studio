#!/usr/bin/env python3
"""The scorer's edge wobble, split by region of the design (boxes given as fractions of the artwork's ink box) and
by thread, so one can see WHICH stitching makes the number.

    .venv/bin/python diag/h2h/aself/wobble_split.py fqs name=plan.json[@frame.json] ... --box big=0,0,1,0.76 --box text=0,0.78,1,1
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score as S

PPM = S.PPM


def wobble_map(T, n_labels):
    """Per edge pixel: distance to the smoothed outline of its own thread shape (the scorer's wobble, kept as a map)."""
    r = max(1, int(round(0.25 * PPM)))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    ker3 = np.ones((3, 3), np.uint8)
    small = int(0.5 * PPM * PPM)

    def small_parts(mask):
        lab, _ = ndi.label(mask)
        size = np.bincount(lab.ravel())
        pick = size < small
        pick[0] = False
        pick[np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))] = False
        return pick[lab]
    out = np.full(T.shape, np.nan, np.float32)
    lab_of = np.full(T.shape, -1, np.int32)
    for k in range(n_labels):
        M = T == k
        if M.sum() < PPM * PPM:
            continue
        M1 = M | small_parts(~M)
        M1 = M1 & ~small_parts(M1)
        sm = cv2.morphologyEx(cv2.morphologyEx(M1.astype(np.uint8), cv2.MORPH_CLOSE, disk), cv2.MORPH_OPEN, disk).astype(bool)
        if not sm.any():
            continue
        sb = sm & ~cv2.erode(sm.astype(np.uint8), ker3).astype(bool)
        to_sb = ndi.distance_transform_edt(~sb) / PPM
        mb = M1 & ~cv2.erode(M1.astype(np.uint8), ker3).astype(bool)
        ok = mb & (to_sb <= 0.5)
        out[ok] = to_sb[ok]
        lab_of[ok] = k
    return out, lab_of


def main():
    name = sys.argv[1]
    case = common.cases(name)[0]
    rgb, ink, foot, fabric = S.target(case)
    ys, xs = np.nonzero(ink)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    boxes = {"all": (0, 0, 1, 1)}
    args = sys.argv[2:]
    plans = []
    i = 0
    while i < len(args):
        if args[i] == "--box":
            k, v = args[i + 1].split("=")
            boxes[k] = tuple(float(t) for t in v.split(","))
            i += 2
        else:
            plans.append(args[i])
            i += 1
    for spec in plans:
        pname, path = spec.split("=")
        frame = None
        if "@" in path:
            path, fpath = path.split("@")
            fj = json.loads(Path(fpath).read_text())
            frame = fj["sides"][pname] if "sides" in fj and pname in fj["sides"] else fj
        seq = [c for c in json.loads(Path(path).read_text())["colours"] if c["blocks"]]
        if frame is None:
            scale, shift, _ = S.register(ink, foot, seq)
        else:
            scale, shift = frame["scale"], np.array(frame["shift"])
        top = S.paint(ink.shape, seq, scale, shift)
        cols, key_of = [], {}
        for c in seq:
            k = tuple(c["rgb"])
            if k not in key_of:
                key_of[k] = len(cols)
                cols.append(c.get("art_rgb", c["rgb"]))
        pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
        T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
        pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
        for k in range(len(cols)):
            if np.linalg.norm(pal[k] - pal[-1]) < 10:
                T = np.where(T == k, -1, T)
        W, L = wobble_map(T, len(cols))
        print("%s  (%d threads)" % (pname, len(cols)))
        for bname, (fx0, fy0, fx1, fy1) in boxes.items():
            sl = (slice(int(y0 + fy0 * (y1 - y0)) - 8, int(y0 + fy1 * (y1 - y0)) + 8), slice(int(x0 + fx0 * (x1 - x0)) - 8, int(x0 + fx1 * (x1 - x0)) + 8))
            w = W[sl]
            v = w[np.isfinite(w)]
            if v.size == 0:
                continue
            per = []
            for k in range(len(cols)):
                vk = w[np.isfinite(w) & (L[sl] == k)]
                if vk.size:
                    per.append("%s: %.3f (%d px)" % (cols[k], vk.mean(), vk.size))
            print("   %-10s wobble mean %.3f  p95 %.3f  share of edge over 0.1 mm %.1f%%  edge px %6d   %s" % (
                bname, v.mean(), np.percentile(v, 95), 100 * (v > 0.1).mean(), v.size, "; ".join(per)))


if __name__ == "__main__":
    main()
