"""Enclosure shares with more digits, plus a variant that counts only the WIDE part of A
(A opened with a 1.3 mm radius disc = locally at least 2.6 mm wide), as a candidate correction."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
def run(case, size=None):
    c = dict(cases[case])
    if size:
        if c.get("height_mm") and not c.get("width_mm"): c["height_mm"] = size
        elif c.get("width_mm") and c.get("height_mm"): c["width_mm"] = c["height_mm"] = size
        else: c["width_mm"] = size
    vec = "bench_ref/%s_vector.svg" % c.get("vector", case)
    lab, pal, _ = dg.read_svg(vec, c.get("width_mm"), c.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal))
    names = [dg.colour_name(q) + "#%02x%02x%02x" % tuple(q) for q in pal]
    r = int(1.5 * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    ro = int(1.3 * P); kero = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * ro + 1, 2 * ro + 1))
    thick = np.zeros(lab.shape, bool)
    for k in range(len(pal)):
        thick |= cv2.morphologyEx((lab == k).astype(np.uint8), cv2.MORPH_OPEN, kero) > 0
    share, share_t = {}, {}
    for b in range(len(pal)):
        comps = dg.analyse_colour(lab, b)
        cnt = np.zeros(len(pal) + 1); cnt_t = np.zeros(len(pal) + 1)
        for x in comps:
            if x["stroke"] or x["area"] < 4: continue
            full = np.zeros(lab.shape, bool); full[x["sl"]] = x["m"]
            ys, xs = np.nonzero(full)
            s2 = (slice(max(0, ys.min() - r - 2), ys.max() + r + 3), slice(max(0, xs.min() - r - 2), xs.max() + r + 3))
            mm = full[s2]
            ring = (cv2.dilate(mm.astype(np.uint8), ker) > 0) & ~mm
            v = lab[s2][ring]; t = thick[s2][ring]
            ok = v != b
            cnt += np.bincount(v[ok] + 1, minlength=len(pal) + 1)
            cnt_t += np.bincount(v[ok & t] + 1, minlength=len(pal) + 1)
        share[b], share_t[b] = cnt, cnt_t
    print("\n== %s %s" % (case, ("@%s mm" % size) if size else ""))
    for b in range(len(pal)):
        tot = share[b].sum()
        if not tot: continue
        for a in range(len(pal)):
            if a == b: continue
            s = share[b][a + 1] / tot; st = share_t[b][a + 1] / tot
            ra = share[a].sum(); rev = share[a][b + 1] / ra if ra else 0.0; revt = share_t[a][b + 1] / ra if ra else 0.0
            if s >= 0.45:
                print("   %-15s around %-15s plan rule %.3f (reverse %.3f) -> %-9s | wide-A only %.3f (reverse %.3f) -> %s" % (
                    names[a], names[b], s, rev, "TRIGGER" if s >= 0.55 and rev < 0.55 else "no", st, revt, "TRIGGER" if st >= 0.55 and revt < 0.55 else "no"))
for a in sys.argv[1:]:
    if ":" in a:
        n, s = a.split(":"); run(n, float(s))
    else:
        run(a)
