"""Dump the baseline's pieces for a case: per colour, stroke/solid, area, widths. Picture of black pieces."""
import sys, json, importlib.util
import numpy as np, cv2
from scipy import ndimage as ndi
from PIL import Image
eng = sys.argv[3] if len(sys.argv) > 3 else "engines/baseline"
spec = importlib.util.spec_from_file_location("dg", eng + "/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
case, size = sys.argv[1], float(sys.argv[2])
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
c = cases[case]
kw = dict(width_mm=size, height_mm=size) if (c.get("width_mm") and c.get("height_mm")) else (dict(height_mm=size) if c.get("height_mm") else dict(width_mm=size))
lab, pal, _ = dg.read_svg("out/bench/baseline/%s_vector.svg" % case, kw.get("width_mm"), kw.get("height_mm"), set())
lab = dg.clean_tails(lab, len(pal))
lum = lambda q: 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]
tot = (lab != -1).sum() / P**2
rng = np.random.RandomState(1)
img = np.full(lab.shape + (3,), 255, np.uint8)
for ci, q in enumerate(pal):
    comps = dg.analyse_colour(lab, ci)
    a = (lab == ci).sum() / P**2
    st = [x for x in comps if x["stroke"]]; so = [x for x in comps if not x["stroke"]]
    print("%d %-10s #%02x%02x%02x lum %5.1f area %7.1f (%4.1f%%)  strokes %d (%.0f mm2)  solids %d (%.0f mm2)" % (
        ci, dg.colour_name(q), q[0], q[1], q[2], lum(q), a, 100 * a / tot, len(st), sum(x["area"] for x in st), len(so), sum(x["area"] for x in so)))
    for x in sorted(comps, key=lambda x: -x["area"])[:40]:
        if x["area"] >= 3:
            print("     %-6s area %6.1f med %.2f p90 %.2f len %.1f  bbox y%d x%d" % ("stroke" if x["stroke"] else "solid", x["area"], x["med"], x["p90"], x["length"], x["sl"][0].start // P, x["sl"][1].start // P))
    if lum(q) < 40:
        for x in comps:
            col = (rng.randint(60, 255), rng.randint(0, 120), rng.randint(60, 255)) if x["stroke"] else (0, rng.randint(90, 255), rng.randint(0, 120))
            img[x["sl"]][x["m"]] = col
    else:
        img[lab == ci] = (0.5 * np.array(q) + 127).astype(np.uint8)
Image.fromarray(img[::2, ::2]).save("diag/spike/pieces_%s_%g.png" % (case, size))
