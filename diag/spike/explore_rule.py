"""Exploration: candidate measures for the per-piece ground rule, on any case/size."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
lum = lambda q: 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]
disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * P)) + 1,) * 2)
def run(case, size, R=3.0):
    c = cases[case]
    kw = dict(width_mm=size, height_mm=size) if (c.get("width_mm") and c.get("height_mm")) else (dict(height_mm=size) if c.get("height_mm") else dict(width_mm=size))
    lab, pal, _ = dg.read_svg("out/bench/baseline/%s_vector.svg" % c["name"], kw.get("width_mm"), kw.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal))
    design = lab != -1
    tot = design.sum() / P**2
    comps = {ci: dg.analyse_colour(lab, ci) for ci in range(len(pal))}
    total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
    base = max(total, key=total.get)
    base = base if (total[base] >= 0.40 * tot and lum(pal[base]) > 40) else None
    print("\n== %s @ %g mm  (base %s)" % (case, size, base))
    cc = {}
    for ci in range(len(pal)):
        cc[ci] = ndi.label(lab == ci, structure=np.ones((3, 3)))[0]
    pad = int((R + 1) * P)
    for ci in range(len(pal)):
        if ci == base: continue
        for x in comps[ci]:
            if x["stroke"] or x["area"] < 8: continue
            sl = dg.padded(x["sl"], lab.shape, pad)
            m = np.zeros((sl[0].stop - sl[0].start, sl[1].stop - sl[1].start), np.uint8)
            m[x["sl"][0].start - sl[0].start:x["sl"][0].stop - sl[0].start, x["sl"][1].start - sl[1].start:x["sl"][1].stop - sl[1].start] = x["m"]
            mp = np.pad(m, pad)
            E = (cv2.morphologyEx(mp, cv2.MORPH_CLOSE, disc(R)) > 0)[pad:-pad, pad:-pad]
            E = ndi.binary_fill_holes(E)
            L = lab[sl]
            lumL = np.array([lum(q) for q in pal] + [0.0])[L]          # BG -> index -1 -> 0
            lighter = (L != -1) & (L != ci) & (lumL > lum(pal[ci]) + 40) & (L != (base if base is not None else -9))
            carried = (E & ~(m > 0) & lighter).sum() / P**2
            # ring: share of the single largest lighter connected shape
            ring = (cv2.dilate(m, np.ones((7, 7), np.uint8)) > 0) & ~(m > 0)
            best = 0.0
            for cj in range(len(pal)):
                if cj == ci or lum(pal[cj]) <= lum(pal[ci]): continue
                v = cc[cj][sl][ring]; v = v[v > 0]
                if v.size:
                    best = max(best, np.bincount(v).max() / ring.sum())
            bgshare = (L[ring] == -1).mean()
            print("  %-8s#%02x%02x%02x piece %6.1f mm2 (med %.1f) at y%2d x%2d  carried %6.1f  ratio %.2f  inside-one %.2f  fabric %.2f" % (
                dg.colour_name(pal[ci])[:8], *pal[ci], x["area"], x["med"], x["sl"][0].start // P, x["sl"][1].start // P, carried, carried / x["area"], best, bgshare))
for a in sys.argv[1:]:
    n, s = a.split(":"); run(n, float(s))
