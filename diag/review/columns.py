"""Package 4 step D column rule, evaluated per colour on every case and at other sizes.
Piece = connected shape of one colour (fill_thin_holes applied when >= 12 mm2), as diag/lead/shapes.py does.
suitable: p90 <= 6.0, share of skeleton wider than 4.5 mm <= 0.25, length >= 4*p90, area >= 4."""
import sys, json, importlib.util
import numpy as np
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
def run(case, size=None):
    c = dict(cases[case])
    if size:
        if c.get("width_mm") and c.get("height_mm"): c["width_mm"] = c["height_mm"] = size
        elif c.get("height_mm"): c["height_mm"] = size
        else: c["width_mm"] = size
    lab, pal, _ = dg.read_svg("bench_ref/%s_vector.svg" % c.get("vector", case), c.get("width_mm"), c.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal))
    print("\n== %s %s" % (case, "@%g mm" % size if size else ""))
    for ci in range(len(pal)):
        cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
        suit = non = line = 0.0; ns = nn = 0; detail = []
        for k, sl in enumerate(ndi.find_objects(cc), 1):
            sl = dg.padded(sl, lab.shape); m = cc[sl] == k
            a = m.sum() / P ** 2
            if a < 0.25: continue
            mf = dg.fill_thin_holes(m, lab[sl], None) if a >= 12 else m
            x = dg.measure(mf)
            if x is None: continue
            if dg.is_linework(x):
                line += a; continue
            sk = dg.skeletonize(mf); w = 2 * x["dt"][sk] / P
            ok = x["p90"] <= 6.0 and (w > 4.5).mean() <= 0.25 and x["length"] >= 4 * x["p90"] and a >= 4
            if ok: suit += a; ns += 1
            else: non += a; nn += 1
            if a >= 15: detail.append("%s%.0fmm2 p90=%.1f wide=%.2f L/p90=%.1f" % ("+" if ok else "-", a, x["p90"], (w > 4.5).mean(), x["length"] / max(x["p90"], 1e-6)))
        tot = suit + non
        if tot > 0:
            print("  %-10s#%02x%02x%02x non-line area %7.1f  suitable share %.2f (%d ok / %d not)  -> %s   line area %.0f" % (
                (dg.colour_name(pal[ci]),) + tuple(pal[ci]) + (tot, suit / tot, ns, nn, "COLUMNS" if suit / tot >= 0.70 else "fills", line)))
            if len(sys.argv) > 2 and sys.argv[-1] == "-v":
                for d in detail: print("        ", d)
args = [a for a in sys.argv[1:] if a != "-v"]
for a in args:
    if ":" in a:
        n, s = a.split(":"); run(n, float(s))
    else: run(a)
