"""eye3 scratch engine: the REAL Digitizing Studio engine (../../../../digitize.py, loaded unchanged) with ONE
in-memory change: after the palette is detected, two palette colours closer than DE Lab units are one thread
(the smaller joins the larger). Purpose: test whether the tiger's two near-identical whites
(#fdfbf8 and #f4eedd, 8.7 Lab apart) are what costs it trims.  Nothing in the real engine file is touched."""
import importlib.util
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location("digitize_real_eye3", ROOT / "digitize.py")
real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(real)
DE = 12.0
_sep = real.separate_colours


def _lab(c):
    v = cv2.cvtColor(np.uint8([[np.clip(c, 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    return np.array([v[0] * 100 / 255.0, v[1] - 128, v[2] - 128])


def separate_colours(rgb, alpha):
    lab, pal = _sep(rgb, alpha)
    count = [(lab == k).sum() for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        near = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] >= count[k]
                and np.linalg.norm(_lab(pal[k]) - _lab(pal[j])) < DE]
        if near:
            remap[k] = max(near, key=lambda j: count[j])
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k]
    index = {k: i for i, k in enumerate(keep)}
    out = lab.copy()
    for k in range(len(pal)):
        out[lab == k] = index[remap[k]]
    print("eye3 onewhite: palette %d -> %d colours; merged: %s" % (
        len(pal), len(keep), [(np.round(pal[k]).astype(int).tolist(), "->", np.round(pal[remap[k]]).astype(int).tolist()) for k in range(len(pal)) if remap[k] != k]), flush=True)
    return out, pal[keep]


real.separate_colours = separate_colours
digitize = real.digitize
