#!/usr/bin/env python3
"""Per letter: how much of the letter is lost to other threads, edge bias and raggedness; per counter: art vs stitched size.
   lettershape.py [outdir]"""
import pickle, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "diag/lettering/out_baseline")
sim = np.load(outdir / "sim.npz")
target, top = sim["target"], sim["top"]
P = 16
SIL, BLK, YEL = 1, 0, 3
names = {-1: "bare", 0: "black", 1: "silver", 2: "red", 3: "yellow", 4: "orange", 5: "grey", 6: "cream"}
cc, n = ndi.label(target == SIL, structure=np.ones((3, 3)))
rows = []
for k, sl in enumerate(ndi.find_objects(cc), 1):
    m = cc == k
    a = m.sum() / P ** 2
    if a < 20:
        continue
    rows.append(((sl[0].start + sl[0].stop) / 2 / P, (sl[1].start + sl[1].stop) / 2 / P, k, a, sl))
rows.sort(key=lambda r: (round(r[0] / 12), r[1]))
word = "STORYBOOKSAINTS"
print("letter  art_mm2  lost_mm2 (%)  to_black to_yellow bare | edge: mean inward shift mm, raggedness (std) mm, p95 inward mm")
tl = tot = 0
for (cy, cx, k, a, sl), ch in zip(rows, word):
    m = cc == k
    lost = m & (top != SIL)
    tb, ty, tbare = (lost & (top == BLK)).sum() / P ** 2, (lost & (top == YEL)).sum() / P ** 2, (lost & (top == -1)).sum() / P ** 2
    # signed edge shift: for boundary pixels of the stitched silver (within the letter's neighbourhood), distance to art boundary
    pad = tuple(slice(max(0, s.start - 3 * P), s.stop + 3 * P) for s in sl)
    mm, tt = m[pad], (top[pad] == SIL)
    near = ndi.binary_dilation(mm, iterations=int(0.8 * P))
    st = tt & near
    din = ndi.distance_transform_edt(mm) / P          # depth inside art letter
    dout = ndi.distance_transform_edt(~mm) / P
    sb = st & ~ndi.binary_erosion(st)                 # stitched silver boundary pixels
    signed = np.where(mm[sb], din[sb], -dout[sb])     # + = boundary lies inside the art letter (letter shrunk)
    print("  %s    %6.1f   %5.1f (%4.1f%%)   %5.1f   %5.1f  %4.1f |  %+.2f   %.2f   %.2f" % (
        ch, a, lost.sum() / P ** 2, 100 * lost.sum() / m.sum(), tb, ty, tbare, signed.mean(), signed.std(), np.percentile(signed, 95)))
    tl += lost.sum() / P ** 2; tot += a
print("all letters: art %.0f mm2, lost %.1f mm2 = %.1f%%" % (tot, tl, 100 * tl / tot))

# counters: enclosed black holes inside silver letters in the art
print("\ncounters (black holes inside a silver letter + its keyline): art area, stitched black area in the same neighbourhood, width/height art vs stitched")
letters = ndi.binary_dilation((target == SIL) | (target == YEL), iterations=1)
allsil = (target == SIL) | (target == YEL)
holes, nh = ndi.label(ndi.binary_fill_holes(allsil) & ~allsil)
hrows = []
for k, sl in enumerate(ndi.find_objects(holes), 1):
    h = holes == k
    if h.sum() / P ** 2 < 0.5 or (target[h] == BLK).mean() < 0.9:
        continue
    cy, cx = (sl[0].start + sl[0].stop) / 2 / P, (sl[1].start + sl[1].stop) / 2 / P
    if not (22 < cy < 62):
        continue
    hrows.append((cy, cx, k, sl, h))
hrows.sort(key=lambda r: (round(r[0] / 12), r[1]))
for cy, cx, k, sl, h in hrows:
    pad = tuple(slice(max(0, s.start - 2 * P), s.stop + 2 * P) for s in sl)
    hh = h[pad]
    reg = ndi.binary_dilation(hh, iterations=int(1.5 * P))
    sb, ns = ndi.label((top[pad] == BLK) & reg)
    # stitched blob = the black component overlapping the hole most
    if ns == 0:
        print("  counter at (%.0f,%.0f): art %.1f mm2 -> NOT STITCHED" % (cx, cy, h.sum() / P ** 2)); continue
    best = max(range(1, ns + 1), key=lambda j: ((sb == j) & hh).sum())
    s = sb == best
    touches = (s & ~ndi.binary_erosion(reg)).any()
    ys, xs = np.nonzero(hh); ys2, xs2 = np.nonzero(s)
    print("  counter at (%4.0f,%4.0f): art %5.1f mm2 %4.1fx%4.1f mm -> stitched %5.1f mm2 %4.1fx%4.1f mm (%+.0f%%)%s  fill-test: area<4:%s  thin<2.6:%s (max inscribed %.1f mm)" % (
        cx, cy, hh.sum() / P ** 2, np.ptp(xs) / P, np.ptp(ys) / P, s.sum() / P ** 2, np.ptp(xs2) / P, np.ptp(ys2) / P,
        100 * (s.sum() / hh.sum() - 1), " [merges with outside black]" if touches else "",
        hh.sum() / P ** 2 < 4, 2 * ndi.distance_transform_edt(np.pad(hh, 1)).max() / P < 2.6, 2 * ndi.distance_transform_edt(np.pad(hh, 1)).max() / P))
