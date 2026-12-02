"""Package 4 step C2 ground mask on saints (A = black, B = silver): how many connected pieces, how wide,
and what the under-lap (0.8 mm beneath later colours) does to it. Also the 'holes' the letters leave."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
from PIL import Image
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
lab, pal, _ = dg.read_svg("bench_ref/saints_vector.svg", 88, 88, set())
names = [dg.colour_name(q) + "#%02x%02x%02x" % tuple(q) for q in pal]
A = [i for i, q in enumerate(pal) if tuple(q) == (0, 0, 0)][0]
B = [i for i, q in enumerate(pal) if tuple(q) == (206, 206, 206)][0]
disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * P)) + 1,) * 2)
isB = lab == B
near = cv2.dilate(isB.astype(np.uint8), disc(1.2)) > 0
T = isB | (near & (lab != A) & (lab != -1))
C = cv2.morphologyEx(T.astype(np.uint8), cv2.MORPH_CLOSE, disc(1.5)) > 0
comps = dg.analyse_colour(lab, A)
solidA = dg.paste(lab.shape, [x for x in comps if not x["stroke"]])
ground = ((lab == A) & C) | solidA
print("black total %.0f mm2; ground by C2 %.0f mm2 (of which baseline 'solid' pieces %.0f); black left as line work %.0f" % (
    (lab == A).sum() / P**2, ground.sum() / P**2, solidA.sum() / P**2, ((lab == A) & ~ground).sum() / P**2))
lbl, n = ndi.label(ground, structure=np.ones((3, 3)))
areas = np.sort(ndi.sum(ground, lbl, range(1, n + 1)) / P**2)[::-1]
print("ground connected pieces: %d ; >=0.25 mm2: %d ; >=4 mm2: %d ; areas of largest 12: %s" % (n, (areas >= 0.25).sum(), (areas >= 4).sum(), np.round(areas[:12], 1).tolist()))
print("pieces under 4 mm2 hold %.1f mm2 in %d pieces" % (areas[areas < 4].sum(), (areas < 4).sum()))
# width of the ground: share of area narrower than 1.0 / 1.5 / 2.6 mm (opening test)
for w in (1.0, 1.5, 2.6):
    op = cv2.morphologyEx(ground.astype(np.uint8), cv2.MORPH_OPEN, disc(w / 2)) > 0
    print("  ground area narrower than %.1f mm: %.0f mm2 (%.0f%%)" % (w, (ground & ~op).sum() / P**2, 100 * (ground & ~op).sum() / ground.sum()))
# after under-lap 0.8 mm beneath everything that is not ground and not fabric (later colours)
later = (lab != -1) & ~ground
grown = (cv2.dilate(ground.astype(np.uint8), disc(0.8)) > 0) & (ground | later)
lbl2, n2 = ndi.label(grown, structure=np.ones((3, 3)))
ar2 = np.sort(ndi.sum(grown, lbl2, range(1, n2 + 1)) / P**2)[::-1]
print("after 0.8 mm under-lap: %.0f mm2 in %d pieces (>=4 mm2: %d); largest %s" % (grown.sum() / P**2, n2, (ar2 >= 4).sum(), np.round(ar2[:8], 1).tolist()))
holes, nh = ndi.label(ndi.binary_fill_holes(grown) & ~grown)
ha = ndi.sum(np.ones_like(holes), holes, range(1, nh + 1)) / P**2
th = [2 * ndi.distance_transform_edt(np.pad(holes[sl] == k, 1)).max() / P for k, sl in enumerate(ndi.find_objects(holes), 1)]
th = np.array(th)
print("holes left in the grown ground: %d ; fill_thin_holes would close (area<4 or thickness<2.6): %d ; stay open: %d" % (nh, ((ha < 4) | (th < 2.6)).sum(), ((ha >= 4) & (th >= 2.6)).sum()))
print("   hole thickness (mm) sorted:", np.round(np.sort(th), 2).tolist())
# tatami sections at -45 for the grown ground: count via the engine's own row/section code on each polygon
nsec = 0; nrows = 0
for poly in dg.mask_to_polys(grown):
    if poly.area < 0.25: continue
    from shapely import affinity
    rp = affinity.rotate(poly, 45, origin=(0, 0))
    secs = [s for s in dg.build_sections(dg.row_segments(rp, 0.38)) if s]
    nsec += len(secs); nrows += sum(len(s) for s in secs)
print("tatami sections for the grown ground at one angle: %d (rows %d, mean rows per section %.1f)" % (nsec, nrows, nrows / max(nsec, 1)))
img = np.full(lab.shape + (3,), 255, np.uint8)
img[lab != -1] = (225, 225, 225); img[isB] = (170, 170, 170); img[grown] = (255, 150, 0); img[ground] = (0, 0, 0)
Image.fromarray(img[::2, ::2]).save("diag/review/ground_saints.png")

# alternative: ONE ground under the whole lettering panel (letters and keyline stitched fully on top)
panel = (ground | T | ((lab != -1) & C)) & (lab != -1)
panel = cv2.morphologyEx(panel.astype(np.uint8), cv2.MORPH_OPEN, disc(0.5)) > 0
lbl3, n3 = ndi.label(panel, structure=np.ones((3, 3)))
ar3 = np.sort(ndi.sum(panel, lbl3, range(1, n3 + 1)) / P**2)[::-1]
nsec3 = nrows3 = 0
for poly in dg.mask_to_polys(panel):
    if poly.area < 0.25: continue
    rp = affinity.rotate(poly, 45, origin=(0, 0))
    secs = [s for s in dg.build_sections(dg.row_segments(rp, 0.38)) if s]
    nsec3 += len(secs); nrows3 += sum(len(s) for s in secs)
print("\nFULL PANEL alternative: %.0f mm2 in %d pieces (>=4 mm2: %d), largest %s; tatami sections %d (rows %d, mean %.1f rows/section)" % (
    panel.sum() / P**2, n3, (ar3 >= 4).sum(), np.round(ar3[:6], 1).tolist(), nsec3, nrows3, nrows3 / max(nsec3, 1)))
print("   knocked-out + 0.8 under-lap ground: %.0f mm2 ; full panel: %.0f mm2 ; extra %.0f mm2 = about %.0f stitches at 1.25 st/mm2" % (
    grown.sum() / P**2, panel.sum() / P**2, (panel.sum() - grown.sum()) / P**2, 1.25 * (panel.sum() - grown.sum()) / P**2))
img[panel & ~ground & ~grown] = (120, 170, 255)
Image.fromarray(img[::2, ::2]).save("diag/review/ground_saints.png")

# how much of each lighter colour would lie on the black under-lap ring of a ground stitched first
print("\nShare of each colour's drawn area that lies over the 0.8 mm black under-lap of a ground stitched FIRST:")
for k, q in enumerate(pal):
    if k == A: continue
    m = lab == k
    print("   %-8s#%02x%02x%02x  %5.1f%% of %6.0f mm2" % ((dg.colour_name(q),) + tuple(q) + (100 * (m & grown).sum() / max(m.sum(), 1), m.sum() / P**2)))
