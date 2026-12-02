"""Per connected shape: the numbers a satin-or-fill rule could use."""
import sys, importlib.util, json
import numpy as np
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
case = sys.argv[1]
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
c = cases[case]
vec = "bench_ref/%s_vector.svg" % c.get("vector", case)
lab, pal, _ = dg.read_svg(vec, c.get("width_mm"), c.get("height_mm"), set())
lab = dg.clean_tails(lab, len(pal))
rows = []
for ci in range(len(pal)):
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = dg.padded(sl, lab.shape); m = cc[sl] == k
        a = m.sum() / P ** 2
        if a < 4: continue
        mf = dg.fill_thin_holes(m, lab[sl], None) if a >= 12 else m
        x = dg.measure(mf)
        if x is None: continue
        wmax = 2 * x["dt"].max() / P
        br = dg.skeleton_branches(mf, x["dt"], 0)
        deg = {}
        for u, v, p in br:
            deg[u] = deg.get(u, 0) + 1; deg[v] = deg.get(v, 0) + 1
        nj = sum(1 for d in deg.values() if d >= 3); ntip = sum(1 for d in deg.values() if d == 1)
        # share of skeleton length where local width > 4.5 / 5.5 / 6.5
        sk = dg.skeletonize(mf); w = 2 * x["dt"][sk] / P
        holes = ndi.label(ndi.binary_fill_holes(mf) & ~mf)[1]
        ys, xs = np.nonzero(m)
        rows.append((ci, a, x["med"], x["p90"], wmax, x["length"], nj, ntip, float((w > 4.5).mean()), float((w > 5.5).mean()), holes,
                     (sl[1].start + xs.mean()) / P, (sl[0].start + ys.mean()) / P, dg.is_linework(x)))
print("%s: colour  area   med   p90  wmax  length  junc tips  >4.5  >5.5 holes   centre(mm)   linework  area/wmax^2  len/med" % case)
for r in sorted(rows, key=lambda r: (r[0], -r[1])):
    print("  %-22s %6.1f %5.2f %5.2f %5.2f %7.1f %4d %4d %5.2f %5.2f %4d   (%5.1f,%5.1f)  %-5s %7.1f %7.1f"
          % (str(pal[r[0]]), r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12], r[13], r[1] / r[4] ** 2, r[5] / r[2]))
