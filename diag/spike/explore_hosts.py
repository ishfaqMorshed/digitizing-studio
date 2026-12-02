"""Exploration: for every lighter shape, how much of its rim lies on dark SOLID pieces / on dark strokes."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
sys.argv = [sys.argv[0]] + sys.argv[1:]
import importlib
sys.path.insert(0, "diag/spike")
import ground_rule as gr
dg = gr.dg; P = dg.PPM
def run(case, size, A_name="black", rim_mm=1.0):
    lab, pal, comps, base = gr.load(case, size)
    lums = [dg.luminance(q) for q in pal]
    A = min(comps, key=lambda c: lums[c])
    solid = np.zeros(lab.shape, bool); stroke = np.zeros(lab.shape, bool)
    for x in comps[A]:
        (stroke if x["stroke"] else solid)[x["sl"]] |= x["m"]
    r = int(rim_mm * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    print("\n== %s @ %g: dark colour %s; rim %.1f mm" % (case, size, dg.colour_name(pal[A]), rim_mm))
    rows = []
    for cj in comps:
        if cj == A or cj == base or lums[cj] < lums[A] + 40: continue
        L, n = ndi.label(lab == cj, structure=np.ones((3, 3)))
        for k, sl in enumerate(ndi.find_objects(L), 1):
            sl = dg.padded(sl, lab.shape, r + 2)
            m = L[sl] == k
            a = m.sum() / P**2
            if a < 4: continue
            rim = (cv2.dilate(m.astype(np.uint8), ker) > 0) & ~m
            v = lab[sl][rim]
            other = rim & (lab[sl] != cj)
            den = max(other.sum(), 1)
            rows.append((dg.colour_name(pal[cj])[:6], a, sl[1].start // P, sl[0].start // P, (solid[sl] & rim).sum() / den, (stroke[sl] & rim).sum() / den, (lab[sl][rim] == -1).sum() / den))
    for rw in sorted(rows, key=lambda t: -t[4]):
        print("   %-6s %6.1f mm2 at x%2d y%2d  rim on dark solid %.2f  on dark stroke %.2f  fabric %.2f" % rw)
for a in sys.argv[1:]:
    n, s = a.split(":"); run(n, float(s))
