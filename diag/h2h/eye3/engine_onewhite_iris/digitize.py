"""eye3 scratch engine 2: the REAL Digitizing Studio engine (loaded unchanged from ../../../../digitize.py) with two
in-memory changes in the colour stage only:
 1. as engine_onewhite: palette colours closer than 12 Lab units are one thread;
 2. merge_fringe_colours: the 'no solid core' test erodes by CORE_MM instead of 0.8 % of the image size, and the
    core test is made on the design only (the page background is taken out first), so a 1.6 mm wide iris is a
    shape, not an edge fringe.  Nothing in the real engine file is touched."""
import importlib.util
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location("digitize_real_eye3b", ROOT / "digitize.py")
real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(real)
DE = 12.0
CORE_PX = 3          # at 1024 px for 99 mm this is about 0.3 mm from each side: shapes over ~0.7 mm wide keep a core


def _lab(c):
    v = cv2.cvtColor(np.uint8([[np.clip(c, 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    return np.array([v[0] * 100 / 255.0, v[1] - 128, v[2] - 128])


def merge_fringe_colours(lab, pal, max_dist=110):
    """Same rule as the engine's, with a smaller core test and the page background left out of the counts."""
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    page = np.zeros(lab.shape, bool)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page = np.isin(cc, edge[edge > 0])
    count = [int(((lab == k) & ~page).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion((lab == k) & ~page, iterations=CORE_PX).sum() > 0.12 * count[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j
    # near-identical colours are one thread
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if remap[k] != k:
            continue
        near = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] >= count[k]
                and np.linalg.norm(_lab(pal[k]) - _lab(pal[j])) < DE]
        if near:
            remap[k] = max(near, key=lambda j: count[j])
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and ((lab == k).sum() > 0)]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    print("eye3 scratch 2: palette %d -> %d: kept %s ; merged %s" % (
        len(pal), len(keep), [np.round(pal[k]).astype(int).tolist() for k in keep],
        [(np.round(pal[k]).astype(int).tolist(), "->", np.round(pal[remap[k]]).astype(int).tolist()) for k in range(len(pal)) if remap[k] != k]), flush=True)
    return lut[lab], pal[keep]


real.merge_fringe_colours = merge_fringe_colours
digitize = real.digitize
