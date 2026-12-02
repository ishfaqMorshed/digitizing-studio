"""eye3 scratch engine 3: the REAL Digitizing Studio engine (loaded unchanged from ../../../../digitize.py) with ONE
in-memory change: merge_fringe_colours makes its 'has this colour a solid core anywhere?' test on the design only
(pixels of the page background, i.e. the border colour connected to the border, are left out of the counts).
Same erosion radius and same merge distance as the engine.  Nothing in the real engine file is touched."""
import importlib.util
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[4]
_spec = importlib.util.spec_from_file_location("digitize_real_eye3c", ROOT / "digitize.py")
real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(real)


def merge_fringe_colours(lab, pal, max_dist=110):
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    page = np.zeros(lab.shape, bool)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page = np.isin(cc, edge[edge > 0])
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [int(((lab == k) & ~page).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion((lab == k) & ~page, iterations=r).sum() > 0.12 * count[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and (lab == k).sum() > 0]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    print("eye3 pagefix: palette %d -> %d; merged %s" % (len(pal), len(keep), [(np.round(pal[k]).astype(int).tolist(), "->", np.round(pal[remap[k]]).astype(int).tolist()) for k in range(len(pal)) if remap[k] != k]), flush=True)
    return lut[lab], pal[keep]


real.merge_fringe_colours = merge_fringe_colours
digitize = real.digitize
