"""What does the analysis stage throw away before any stitch is made?  dropped.py <case> [engine]"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
name = sys.argv[1]; engine = sys.argv[2] if len(sys.argv) > 2 else "engines/baseline"
dg = load(engine); PPM = dg.PPM
case = CASES[name]
vec = ROOT/"bench_ref"/(case.get("vector", name) + "_vector.svg")
lab_t, pal, size = dg.read_svg(vec, case["args"].get("width_mm"), case["args"].get("height_mm"), set())
lab = dg.clean_tails(lab_t, len(pal))
ct = lab != lab_t
print("%s: clean_tails changed %.3f mm2 (%.3f%% of design)" % (name, ct.sum()/PPM**2, 100*ct.sum()/(lab_t != -1).sum()))
lbl, n = ndi.label(ct)
for i, sl in enumerate(ndi.find_objects(lbl), 1):
    m = lbl[sl] == i
    if m.sum()/PPM**2 > 0.2:
        print("   tail %.2f mm2 at (%.1f, %.1f) mm: colour %s -> %s" % (m.sum()/PPM**2, (sl[1].start+sl[1].stop)/2/PPM, (sl[0].start+sl[0].stop)/2/PPM,
              pal[np.bincount(lab_t[sl][m]+1).argmax()-1], pal[np.bincount(lab[sl][m]+1).argmax()-1]))
kept = np.full(lab.shape, -2, np.int32)     # -2 = not in any piece, 0 = solid, 1 = stroke
pic = np.full(lab.shape + (3,), 255, np.uint8)
rows = []
for ci in range(len(pal)):
    if not (lab == ci).any(): continue
    # replicate analyse_colour but record the reason for every loss
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    tiny_area = 0.0; tiny_n = 0; hair_area = 0.0; hair = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = dg.padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum()/PPM**2
        if area < 0.25:
            tiny_area += area; tiny_n += 1; continue
        m0 = m
        if area >= 12: m = dg.fill_thin_holes(m, lab[sl], None)
        for x in dg.split_comp(m, sl, lab.shape):
            if x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32):
                hair_area += (x["m"] & (lab[x["sl"]] == ci)).sum()/PPM**2
                hair.append((round(x["length"], 1), round(x["med"], 2), round((x["sl"][1].start+x["sl"][1].stop)/2/PPM, 1), round((x["sl"][0].start+x["sl"][0].stop)/2/PPM, 1)))
                continue
            sub = kept[x["sl"]]; sub[x["m"] & (lab[x["sl"]] == ci)] = 1 if x["stroke"] else 0
    tot = (lab == ci).sum()/PPM**2
    lost = ((lab == ci) & (kept == -2)).sum()/PPM**2
    strokes = ((lab == ci) & (kept == 1)).sum()/PPM**2
    print("  colour %-16s area %8.1f mm2 | not stitched at all %7.2f mm2 (%5.2f%%) : specks<0.25mm2 %d pcs %.2f mm2, hairline-drop %d pcs %.2f mm2, rest (split_comp leftovers) %.2f | as line work %.1f mm2" % (
        pal[ci], tot, lost, 100*lost/tot, tiny_n, tiny_area, len(hair), hair_area, lost - tiny_area - hair_area, strokes))
    for h in sorted(hair, reverse=True)[:12]:
        print("       dropped hairline: length %.1f mm, median width %.2f mm at (%.1f, %.1f)" % h)
    c = np.array(pal[ci], float)
    pic[(lab == ci) & (kept == 0)] = (0.45*c + 0.55*255).astype(np.uint8)
    pic[(lab == ci) & (kept == 1)] = (0.25*c + 0.75*np.array([0, 90, 255])).astype(np.uint8)
    pic[(lab == ci) & (kept == -2)] = (230, 0, 160)
Image.fromarray(pic).save(ROOT/"diag/vector"/("%s_dropped.png" % name))
np.save(ROOT/"diag/vector"/("%s_kept.npy" % name), kept)
