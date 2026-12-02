"""Review check: package 4 step C1 enclosure rule and package 3 'key' flag, on all four cases.
Uses the baseline engine's own analysis (read_svg -> clean_tails -> analyse_colour)."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
for case in sys.argv[1:]:
    c = cases[case]
    vec = "bench_ref/%s_vector.svg" % c.get("vector", case)
    lab, pal, _ = dg.read_svg(vec, c.get("width_mm"), c.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal))
    names = ["%s#%02x%02x%02x" % ((dg.colour_name(q),) + tuple(q)) for q in pal]
    comps = {ci: dg.analyse_colour(lab, ci) for ci in range(len(pal)) if (lab == ci).any()}
    total = {ci: sum(x["area"] for x in cc) for ci, cc in comps.items()}
    design = (lab != -1).sum() / P ** 2
    print("\n==== %s  design %.0f mm2" % (case, design))
    for ci, cc in comps.items():
        st = sum(x["area"] for x in cc if x["stroke"])
        print("  %-16s area %7.1f  stroke share %.2f  pieces %d (strokes %d)  base-eligible %s" % (
            names[ci], total[ci], st / max(total[ci], 1e-9), len(cc), sum(x["stroke"] for x in cc),
            total[ci] >= 0.40 * design and lum(pal[ci]) > 40))
    # C1: share of the 1.5 mm ring round colour B's non-stroke pieces >= 4 mm2 that belongs to each other colour
    r = int(1.5 * P)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    share = {}
    for b, cc in comps.items():
        cnt = np.zeros(len(pal) + 1)
        for x in cc:
            if x["stroke"] or x["area"] < 4:
                continue
            m = x["m"]; sl = x["sl"]
            mp = np.pad(m, r); labp = np.pad(lab[sl], r, constant_values=-1)
            # pad with real canvas where possible
            s2 = tuple(slice(max(0, a.start - r), min(n, a.stop + r)) for a, n in zip(sl, lab.shape))
            mm = np.zeros((s2[0].stop - s2[0].start, s2[1].stop - s2[1].start), bool)
            mm[sl[0].start - s2[0].start: sl[0].start - s2[0].start + m.shape[0], sl[1].start - s2[1].start: sl[1].start - s2[1].start + m.shape[1]] = m
            ring = (cv2.dilate(mm.astype(np.uint8), ker) > 0) & ~mm
            v = lab[s2][ring]
            v = v[v != b]
            cnt += np.bincount(v + 1, minlength=len(pal) + 1)
        share[b] = cnt
    print("  C1 enclosure (ring 1.5 mm round non-stroke pieces >= 4 mm2). share incl. fabric / excl. fabric")
    for b in share:
        tot, totd = share[b].sum(), share[b][1:].sum()
        if tot == 0: continue
        for a in range(len(pal)):
            if a == b or share[b][a + 1] == 0: continue
            s1, s2_ = share[b][a + 1] / tot, share[b][a + 1] / max(totd, 1)
            # reverse
            rt, rtd = share.get(a, np.zeros(1)).sum(), share.get(a, np.zeros(2))[1:].sum()
            rev = share[a][b + 1] / rt if (a in share and rt) else 0.0
            flag = "ENCLOSES" if (s1 >= 0.55 and rev < 0.55) else ("encloses(excl fabric)" if (s2_ >= 0.55 and rev < 0.55) else "")
            if s1 > 0.15:
                print("    %-16s around %-16s : %.2f / %.2f   reverse %.2f  %s" % (names[a], names[b], s1, s2_, rev, flag))
    # package 3 step 3: key = stroke with med < 0.9 whose 3-px ring holds >= 2 other labels with >= 20% each; outer excluded
    print("  KEY flag (stroke, med < 0.9, two other labels >= 20%% in the 3 px ring, not outer):")
    for ci, cc in comps.items():
        nk = ak = lk = 0; no = 0; ns = 0; widths = []
        for x in cc:
            if not x["stroke"]: continue
            ns += 1
            ring = ndi.binary_dilation(x["m"], iterations=3) & ~x["m"]
            v = lab[x["sl"]][ring]
            outer = bool(x["length"] >= 20 and (v == -1).mean() >= 0.35)
            if outer: no += 1; continue
            if x["med"] >= 0.9: continue
            v2 = v[v != ci]
            # variant A: fabric counts as a label; variant B: it does not
            u, n = np.unique(v2, return_counts=True)
            if (n >= 0.2 * v2.size).sum() >= 2:
                nk += 1; ak += x["area"]; lk += x["length"]; widths.append(x["med"])
        if ns:
            print("    %-16s strokes %3d  outer %d  key %3d  key area %6.1f mm2  key length %6.1f mm  med widths %s" % (
                names[ci], ns, no, nk, ak, lk, np.round(sorted(widths), 2).tolist()[:12]))
