"""Geometry-only robustness: compare variant label maps with the reference, treating gold and orange as one class
(so the palette merge does not swamp the edge numbers) and ignoring white-vs-background.  robust2.py [enginename]"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
eng = sys.argv[1] if len(sys.argv) > 1 else "baseline"
dg = load(); P = dg.PPM
O = ROOT/"diag/vector/variants_out"/eng
labr, palr, _ = dg.read_svg(ROOT/"bench_ref/saints_vector.svg", 88, 88, set())
def canon(l):
    l = l.copy(); l[l == 4] = 3; l[l >= 100] = -1; return l
R = canon(labr)
e = np.zeros(R.shape, bool); e[:, 1:] |= R[:, 1:] != R[:, :-1]; e[1:] |= R[1:] != R[:-1]
depth = ndi.distance_transform_edt(~e)/P
n = float((R != -1).sum())
# thin gold = reference gold narrower than 0.6 mm (the keylines)
gold = labr == 3
dt = ndi.distance_transform_edt(gold)
from skimage.morphology import skeletonize
sk = skeletonize(gold)
wid = np.zeros(gold.shape); wid[sk] = 2*dt[sk]/P
thin_sk = sk & (wid < 0.6); thick_sk = sk & (wid >= 0.6)
print("reference gold: skeleton length thin(<0.6mm) %.0f mm, thick %.0f mm" % (thin_sk.sum()/P, thick_sk.sum()/P))
print("%-22s %7s %7s %7s %7s | gold keyline(<0.6mm) centreline still gold: %%" % ("variant", "diff%", ">0.15", ">0.3mm", "shift"))
for f in sorted(os.listdir(O)):
    if not f.endswith("_lab.npy"): continue
    L = np.load(O/f).astype(np.int32)
    if L.shape != R.shape: print(f, "shape mismatch", L.shape, R.shape); continue
    C = canon(L)
    best = None
    for dy in (-2,-1,0,1,2):                   # allow a 1-2 px registration slip from a different bounding box
        for dx in (-2,-1,0,1,2):
            S = np.roll(np.roll(C, dy, 0), dx, 1)
            d = (S != R).sum()
            if best is None or d < best[0]: best = (d, dy, dx)
    S = np.roll(np.roll(C, best[1], 0), best[2], 1)
    diff = S != R
    print("%-22s %7.3f %7.3f %7.3f %7.4f | %5.1f   (registration slip %d,%d px)" % (f[:-8], 100*diff.sum()/n, 100*(diff & (depth > 0.15)).sum()/n, 100*(diff & (depth > 0.3)).sum()/n,
          diff.sum()/e.sum()/P, 100*(S[thin_sk] == 3).mean(), best[1], best[2]))
