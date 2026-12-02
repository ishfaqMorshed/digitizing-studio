"""Reviewer: how close saints gold and orange are to the fringe-merge cliff on every saints copy.
For each of the two inks: share of it that survives the erosion (FRINGE_CORE_SHARE = 0.12 decides 'has a core'),
and what merge_fringe_colours WOULD do if the ink had no core (ring shares, shade test)."""
import sys, glob
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load, flat_mask, fmt
dg = load("engines/p1b-palette")
files = [ROOT/"samples/saints_input.png"] + sorted((ROOT/"diag/vector/variants").glob("saints*")) + sorted((HERE/"real").glob("saints*"))
print("%-28s %-22s %-22s %s" % ("copy", "gold core share", "orange core share", "if gold had no core"))
worst = 9
for f in files:
    rgb, alpha = dg.load_image(str(f)); flat = flat_mask(rgb); pal = dg.detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
    idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True); lab = lab[idx[0], idx[1]]
    r = max(2, int(round(0.008*max(lab.shape))))
    g = int(np.argmin(np.linalg.norm(pal - np.array([253, 190, 12.]), axis=1))); o = int(np.argmin(np.linalg.norm(pal - np.array([254, 160, 11.]), axis=1)))
    if g == o: print("%-28s gold and orange are ONE palette entry" % f.name); continue
    cs = lambda k: ndi.binary_erosion(lab == k, iterations=r).sum()/max(1, (lab == k).sum())
    m = lab == g; body = ndi.binary_opening(m)
    ring = lab[ndi.binary_dilation(body, iterations=r) & ~m]; share = np.bincount(ring, minlength=len(pal))/max(1, ring.size)
    bigger = (lab == o).sum() > m.sum()
    verdict = "orange holds %.0f%% of gold's ring, orange is %s: %s" % (100*share[o], "larger" if bigger else "smaller", "MERGED into orange as a shade" if (bigger and share[o] >= dg.FRINGE_RING_SHARE) else "kept")
    worst = min(worst, cs(g))
    print("%-28s %-22s %-22s %s" % (f.name, "%.3f (r=%d px)" % (cs(g), r), "%.3f" % cs(o), verdict), flush=True)
print("lowest gold core share: %.3f against the limit %.2f" % (worst, dg.FRINGE_CORE_SHARE))
