"""C1 under three readings of 'pieces of area >= 4 mm2': (a) non-stroke pieces from analyse_colour,
(b) all pieces from analyse_colour, (c) whole connected components. Lists every pair that triggers."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
r = int(1.5 * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
def ring_counts(lab, masks, b, ncol):
    cnt = np.zeros(ncol + 1)
    for full in masks:
        ys, xs = np.nonzero(full)
        s2 = (slice(max(0, ys.min() - r - 2), ys.max() + r + 3), slice(max(0, xs.min() - r - 2), xs.max() + r + 3))
        mm = full[s2]
        ring = (cv2.dilate(mm.astype(np.uint8), ker) > 0) & ~mm
        v = lab[s2][ring]; v = v[v != b]
        cnt += np.bincount(v + 1, minlength=ncol + 1)
    return cnt
def run(case, size=None):
    c = dict(cases[case])
    if size:
        if c.get("width_mm") and c.get("height_mm"): c["width_mm"] = c["height_mm"] = size
        elif c.get("height_mm"): c["height_mm"] = size
        else: c["width_mm"] = size
    lab, pal, _ = dg.read_svg("bench_ref/%s_vector.svg" % c.get("vector", case), c.get("width_mm"), c.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal))
    names = [dg.colour_name(q)[:6] + "#%02x%02x%02x" % tuple(q) for q in pal]
    comps = {b: dg.analyse_colour(lab, b) for b in range(len(pal))}
    def full(x):
        f = np.zeros(lab.shape, bool); f[x["sl"]] = x["m"]; return f
    readings = {}
    readings["a non-stroke pieces"] = {b: [full(x) for x in comps[b] if not x["stroke"] and x["area"] >= 4] for b in comps}
    readings["b all pieces"] = {b: [full(x) for x in comps[b] if x["area"] >= 4] for b in comps}
    cc_masks = {}
    for b in range(len(pal)):
        cc, n = ndi.label(lab == b, structure=np.ones((3, 3)))
        sizes = ndi.sum(lab == b, cc, range(1, n + 1))
        cc_masks[b] = [cc == (k + 1) for k in range(n) if sizes[k] >= 4 * P * P]
    readings["c connected shapes"] = cc_masks
    print("\n== %s %s" % (case, "@%g mm" % size if size else ""))
    for name, masks in readings.items():
        share = {b: ring_counts(lab, masks[b], b, len(pal)) for b in masks}
        trig = []
        for b in share:
            tb = share[b].sum()
            if not tb: continue
            for a in share:
                if a == b: continue
                s = share[b][a + 1] / tb
                ta = share[a].sum(); rev = share[a][b + 1] / ta if ta else 0.0
                if s >= 0.55 and rev < 0.55:
                    trig.append("%s>%s (%.2f, rev %.2f)" % (names[a], names[b], s, rev))
        print("   reading %-20s triggers: %s" % (name, "; ".join(trig) if trig else "none"))
for a in sys.argv[1:]:
    if ":" in a:
        n, s = a.split(":"); run(n, float(s))
    else: run(a)
