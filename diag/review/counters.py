"""If the silver letters are stitched on top as satin with package 1's pull rule (per side = min(fabric pull, 0.15*width);
saints runs at fleece 0.35 + bold 0.05 = 0.40), what happens to the drawn counters and the gaps between letters?
The benchmark simulation has no pull model, so the stitched edge is what gets scored."""
import importlib.util, numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
lab, pal, _ = dg.read_svg("bench_ref/saints_vector.svg", 88, 88, set())
B = [i for i, q in enumerate(pal) if tuple(q) == (206, 206, 206)][0]
A = [i for i, q in enumerate(pal) if tuple(q) == (0, 0, 0)][0]
G = [i for i, q in enumerate(pal) if tuple(q) == (253, 190, 12)][0]
s = lab == B
# local width of the silver at each silver pixel = 2*dt at the nearest skeleton pixel
dt = ndi.distance_transform_edt(s)
sk = dg.skeletonize(s)
idx = ndi.distance_transform_edt(~sk, return_distances=False, return_indices=True)
w = 2 * dt[idx[0], idx[1]] / P
print("silver: median local width on skeleton %.2f mm, p10 %.2f, p90 %.2f" % tuple(np.percentile(2 * dt[sk] / P, [50, 10, 90])))
comp = np.minimum(0.40, 0.15 * w)        # per-side growth at every silver pixel
print("pull per side on silver area: median %.2f mm, share of area at the full 0.40: %.0f%%" % (np.median(comp[s]), 100 * (comp[s] >= 0.399).mean()))
# grow silver by its local comp: union over a few radii
grown = s.copy()
for r_mm in (0.1, 0.2, 0.3, 0.4):
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(r_mm * P)) + 1,) * 2)
    grown |= cv2.dilate((s & (comp >= r_mm - 1e-6)).astype(np.uint8), ker) > 0
# counters = holes of each silver letter (fill_holes of silver minus silver), as drawn
holes, n = ndi.label(ndi.binary_fill_holes(s) & ~s)
print("counters (holes in silver) >= 1.5 mm2:")
for k, sl in enumerate(ndi.find_objects(holes), 1):
    h = holes == k
    a = h.sum() / P**2
    if a < 1.5: continue
    blackpart = (h & (lab == A)).sum() / P**2
    th = 2 * ndi.distance_transform_edt(h[sl]).max() / P
    left = (h & ~grown).sum() / P**2
    leftblack = (h & ~grown & (lab == A)).sum() / P**2
    ys, xs = np.nonzero(h)
    print("   at (%4.1f,%4.1f) mm: drawn hole %5.1f mm2 (black %5.1f, max thickness %.2f mm) -> open after silver pull %5.1f mm2 (%+.0f%%); black part %+.0f%%" % (
        xs.mean() / P, ys.mean() / P, a, blackpart, th, left, 100 * (left - a) / a, 100 * (leftblack - blackpart) / max(blackpart, 1e-6)))
# gold keyline round the letters: how much of the drawn gold lies under the grown silver
g = lab == G
near = cv2.dilate(s.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(1.2 * P) + 1,) * 2)) > 0
gk = g & near
print("gold within 1.2 mm of silver (the keyline): %.0f mm2; covered by the pull-grown silver edge: %.0f mm2 (%.0f%%)" % (
    gk.sum() / P**2, (gk & grown).sum() / P**2, 100 * (gk & grown).sum() / gk.sum()))
print("silver area drawn %.0f mm2 -> stitched %.0f mm2 (%+.0f%%)" % (s.sum() / P**2, grown.sum() / P**2, 100 * (grown.sum() - s.sum()) / s.sum()))
