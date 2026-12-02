"""Line widths in the SOURCE (measured at native resolution, upsampled x4 coverage-correct) versus the reference VECTOR."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from skimage.morphology import skeletonize
dg = load(); P = dg.PPM
d = np.load(ROOT/"diag/vector/saints_labels.npz"); labs, labv, palv = d["labs"], d["labv"], d["palv"]
bins = [0, 0.15, 0.25, 0.35, 0.5, 0.7, 0.9, 1.1, 1.5, 2.5, 99]
def hist(m):
    dt = ndi.distance_transform_edt(m); sk = skeletonize(m)
    w = 2*dt[sk]/P - 1.0/P          # EDT of a k-pixel-wide line gives (k+1)/2 at the centre -> subtract one pixel
    h, _ = np.histogram(w, bins)
    return h/P, np.median(w), w
print("centreline length (mm) by width band; 'src' = separate_colours label map resampled to 16 px/mm, 'vec' = reference vector")
print("%-16s %-4s" % ("colour", "") + "".join("%9s" % ("<%.2f" % b) for b in bins[1:-1]) + "%9s" % ">=2.5")
for k, c in enumerate(palv):
    for tag, L in (("src", labs), ("vec", labv)):
        h, med, w = hist(L == k)
        print("%-16s %-4s" % (tuple(int(v) for v in c), tag) + "".join("%9.1f" % v for v in h))
# black keyline between letters and the gold/silver: width of black where it is line-like (<1.6mm)
for tag, L in (("src", labs), ("vec", labv)):
    m = L == 0
    dt = ndi.distance_transform_edt(m); sk = skeletonize(m); w = 2*dt[sk]/P - 1.0/P
    sel = w < 1.6
    print("black line work (<1.6 mm wide) %s: length %.0f mm, median width %.3f mm, mean %.3f mm" % (tag, sel.sum()/P, np.median(w[sel]), w[sel].mean()))
# paired comparison: at the vector's gold skeleton points, what is the source width at the same place?
g_s, g_v = labs == 3, labv == 3
dts, dtv = ndi.distance_transform_edt(g_s), ndi.distance_transform_edt(g_v)
sk = skeletonize(g_v)
wv = 2*dtv[sk]/P - 1.0/P
# source width at nearest source-gold skeleton point within 0.3 mm
sks = skeletonize(g_s)
idx = ndi.distance_transform_edt(~sks, return_distances=True, return_indices=True)
dist, (iy, ix) = idx[0], idx[1]
ys, xs = np.nonzero(sk)
near = dist[ys, xs] < 0.3*P
ws = 2*dts[iy[ys, xs], ix[ys, xs]]/P - 1.0/P
print("gold: %d%% of vector centreline has a source centreline within 0.3 mm" % (100*near.mean()))
for lo, hi in ((0, 0.25), (0.25, 0.5), (0.5, 0.8), (0.8, 1.2), (1.2, 2.5)):
    s = near & (ws >= lo) & (ws < hi)
    if s.sum(): print("   source width %.2f-%.2f mm (%.0f mm of line): vector is wider by median %+.3f mm (mean %+.3f)" % (lo, hi, s.sum()/P, np.median(wv[s]-ws[s]), (wv[s]-ws[s]).mean()))
# and black
b_s, b_v = labs == 0, labv == 0
dts, dtv = ndi.distance_transform_edt(b_s), ndi.distance_transform_edt(b_v)
sk = skeletonize(b_v); sks = skeletonize(b_s)
dist, (iy, ix) = ndi.distance_transform_edt(~sks, return_distances=True, return_indices=True)
ys, xs = np.nonzero(sk); near = dist[ys, xs] < 0.3*P
wv = 2*dtv[sk]/P - 1.0/P; ws = 2*dts[iy[ys, xs], ix[ys, xs]]/P - 1.0/P
for lo, hi in ((0.3, 0.6), (0.6, 0.9), (0.9, 1.3), (1.3, 2.0)):
    s = near & (ws >= lo) & (ws < hi)
    if s.sum(): print("   black source width %.2f-%.2f mm (%.0f mm of line): vector differs by median %+.3f mm (mean %+.3f)" % (lo, hi, s.sum()/P, np.median(wv[s]-ws[s]), (wv[s]-ws[s]).mean()))
