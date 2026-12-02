"""Where does the gold keyline go? Area accounting per stage, per colour."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", ROOT / "engines/baseline/digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
P = eng.PPM
lab, pal, size = eng.read_svg(ROOT / "bench_ref/saints_vector.svg", 88, 88, set())
target = lab.copy()
lab2 = eng.clean_tails(lab.copy(), len(pal))
print("size", size, "palette", pal)
for ci, c in enumerate(pal):
    a0 = (target == ci).sum() / P ** 2; a1 = (lab2 == ci).sum() / P ** 2
    lost = ((target == ci) & (lab2 != ci)).sum() / P ** 2
    comps = eng.analyse_colour(lab2, ci)
    kept = sum(x["area"] for x in comps)
    # what analyse_colour dropped: components <0.25 mm2, or thin strokes
    print("%-8s %s area %.1f  after clean_tails %.1f (removed %.1f mm2 = %.1f%%)  kept by analyse %.1f (dropped %.1f mm2 = %.1f%%)" % (
        eng.colour_name(c), c, a0, a1, lost, 100 * lost / max(a0, 1e-9), kept, a1 - kept, 100 * (a1 - kept) / max(a1, 1e-9)))
# width profile of the gold colour in the artwork
gi = [i for i, c in enumerate(pal) if eng.colour_name(c) == "yellow"][0]
m = target == gi
from skimage.morphology import skeletonize
dt = ndi.distance_transform_edt(m); sk = skeletonize(m)
w = 2 * dt[sk] / P
print("\ngold skeleton length %.0f mm; width percentiles mm: p10 %.2f p25 %.2f p50 %.2f p75 %.2f p90 %.2f" % ((sk.sum() / P,) + tuple(np.percentile(w, [10, 25, 50, 75, 90]))))
for lo, hi in ((0, .32), (.32, .5), (.5, .7), (.7, .9), (.9, 1.2), (1.2, 2), (2, 9)):
    print("   width %.2f-%.2f mm: %5.0f mm of line" % (lo, hi, ((w >= lo) & (w < hi)).sum() / P))
# thin keyline subset: components that are not halo/cross/book (med < 1.0)
cc, n = ndi.label(m, structure=np.ones((3, 3)))
thin_len = 0; rows = []
for k, sl in enumerate(ndi.find_objects(cc), 1):
    mk = cc[sl] == k
    ww = 2 * dt[sl][sk[sl] & mk] / P
    if ww.size and np.median(ww) < 1.0:
        thin_len += ww.size / P; rows.append((ww.size / P, float(np.median(ww))))
print("thin gold components (median width < 1.0): %d, total centreline %.0f mm" % (len(rows), thin_len))
np.save(ROOT / "diag/practice/gold_target.npy", m)
np.save(ROOT / "diag/practice/gold_after_tails.npy", lab2 == gi)
