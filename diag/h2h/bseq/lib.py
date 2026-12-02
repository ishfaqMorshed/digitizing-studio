"""Shared helpers for the bseq (sewing order / trims / file hygiene) investigation.
Everything here reads the neutral stitch plans in out/h2h/<side>/<case>_stitches.json:
{"colours": [{"rgb", "name", "blocks": [[[x_mm, y_mm], ...], ...]}]}  (one block = one run between trims)."""
import json
import math
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"
X = OUT / "x-bseq"
R = 10                      # raster px per mm used by every test in this folder
SIDES = {"ours": "Studio", "theirs": "Digitizer"}


def lum(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def load_plan(side, case, folder=None):
    """-> list of passes: dict(rgb, name, blocks=[Nx2 float array])"""
    f = (Path(folder) if folder else OUT / side) / (case + "_stitches.json")
    out = []
    for c in json.loads(f.read_text())["colours"]:
        bl = [np.asarray(b, float) for b in c["blocks"] if len(b) > 1]
        if bl:
            out.append(dict(rgb=[int(v) for v in c["rgb"]], name=c.get("name", ""), blocks=bl,
                            art_rgb=[int(v) for v in c.get("art_rgb", c["rgb"])]))
    return out


def flat(plan):
    """-> list of dict(i, p (pass index), k (index in pass), rgb, pts) in sewing order"""
    out = []
    for p, c in enumerate(plan):
        for k, b in enumerate(c["blocks"]):
            out.append(dict(i=len(out), p=p, k=k, rgb=c["rgb"], pts=b))
    return out


class Canvas:
    def __init__(self, plan, pad=3.0, res=R):
        pts = np.vstack([b for c in plan for b in c["blocks"]])
        self.res = res
        self.org = pts.min(0) - pad
        self.w = int(math.ceil((pts[:, 0].max() + pad - self.org[0]) * res)) + 1
        self.h = int(math.ceil((pts[:, 1].max() + pad - self.org[1]) * res)) + 1

    def px(self, pts):
        return np.round((np.asarray(pts, float) - self.org) * self.res).astype(np.int32)

    def zeros(self, dtype=np.uint8):
        return np.zeros((self.h, self.w), dtype)

    def draw(self, mask, pts, val=1, mm=0.4):
        cv2.polylines(mask, [self.px(pts)], False, val, thickness=max(1, int(round(mm * self.res))))

    def sample(self, mask, pts):
        q = self.px(pts)
        x = np.clip(q[:, 0], 0, self.w - 1)
        y = np.clip(q[:, 1], 0, self.h - 1)
        return mask[y, x]


def disc(r_mm, res=R):
    r = max(1, int(round(r_mm * res)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def resample(pts, step=0.3):
    pts = np.asarray(pts, float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    if cum[-1] < 1e-9:
        return pts[:1]
    n = max(1, int(round(cum[-1] / step)))
    t = np.linspace(0, cum[-1], n + 1)
    return np.stack([np.interp(t, cum, pts[:, 0]), np.interp(t, cum, pts[:, 1])], axis=1)


def seg_lengths(pts):
    d = np.diff(np.asarray(pts, float), axis=0)
    return np.hypot(d[:, 0], d[:, 1])


def min_gap(a, b):
    """Smallest distance (mm) between the stitching of two blocks (sampled every 0.4 mm)."""
    from scipy.spatial import cKDTree
    A, B = resample(a, 0.4), resample(b, 0.4)
    d, _ = cKDTree(A).query(B, k=1)
    return float(d.min())
