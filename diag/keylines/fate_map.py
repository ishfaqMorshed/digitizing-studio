#!/usr/bin/env python3
"""Fate map for one colour: fate_map.py <engine_dir> <case> <colour_hex> <out.png> [x0 y0 x1 y1 mm crop]
Paints every pixel of that colour in the artwork (as read from the vector) by what the engine does with it."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
engine, case_name, hexc, outpng = sys.argv[1:5]
crop = [float(v) for v in sys.argv[5:9]] if len(sys.argv) >= 9 else None
spec = importlib.util.spec_from_file_location("eng", str(ROOT / engine / "digitize.py"))
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
PPM = eng.PPM
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
want = tuple(int(hexc.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
S = dict(target=None, lab=None, pal=None, fates=[], round=0)
oc = eng.clean_tails
def clean_tails(lab, ncol):
    S["target"] = lab.copy(); out = oc(lab, ncol); S["lab"] = out.copy(); return out
eng.clean_tails = clean_tails
orr = eng.read_svg
def read_svg(*a, **k):
    r = orr(*a, **k); S["pal"] = r[1]; return r
eng.read_svg = read_svg
osplit = eng.split_comp
def analyse_colour(lab, ci, fillable=None):
    if ci == 0: S["round"] += 1
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = eng.padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            S["fates"].append((S["round"], ci, "tiny", sl, m)); continue
        if area >= 12:
            m = eng.fill_thin_holes(m, lab[sl], fillable)
        for x in osplit(m, sl, lab.shape):
            if x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32):
                S["fates"].append((S["round"], ci, "hair", x["sl"], x["m"])); continue
            x["_fid"] = len(S["fates"])
            S["fates"].append([S["round"], ci, "kept", x["sl"], x["m"]])
            comps.append(x)
    return comps
eng.analyse_colour = analyse_colour
ost = eng.stitch_colour
def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    for c in comps:
        if "_fid" not in c: continue
        f = S["fates"][c["_fid"]]
        if c["stroke"]:
            thin = c["med"] < 0.9; fine = thin and c["length"] < 20
            as_run = c["med"] < (eng.MIN_SATIN if fine else 0.7)
            f[2] = "run" if as_run else ("fine" if fine else ("minw" if thin else "satin"))
        else:
            f[2] = "solid"
    return ost(comps, later, fab, angle, warnings, name, text_reset)
eng.stitch_colour = stitch_colour
tmp = ROOT / "diag/keylines/tmp_fate"; tmp.mkdir(exist_ok=True, parents=True)
eng.digitize(str(ROOT / case["image"]), str(tmp / case_name), **case["args"])
pal = S["pal"]
ci = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], want)))
tgt = S["target"] == ci
COL = dict(tails=(0, 0, 255), hair=(255, 0, 255), tiny=(255, 128, 255), run=(255, 128, 0), fine=(0, 170, 0), minw=(0, 200, 200),
           satin=(0, 90, 0), solid=(90, 90, 90), kept=(0, 0, 0), other=(200, 200, 0))
img = np.full(tgt.shape + (3,), 255, np.uint8)
img[S["target"] != -1] = (232, 232, 232)
fate = np.full(tgt.shape, "", dtype=object)
img[tgt] = COL["other"][::-1]
stats = {}
last = S["round"]
for rnd, c, f, sl, m in S["fates"]:
    if rnd != last or c != ci: continue
    sub = img[sl]; sub[m] = COL[f][::-1]
    stats[f] = stats.get(f, 0) + m.sum() / PPM ** 2
tails = tgt & (S["lab"] != ci)
img[tails] = COL["tails"][::-1]
stats["tails"] = tails.sum() / PPM ** 2
stats["TOTAL_artwork"] = tgt.sum() / PPM ** 2
print({k: round(float(v), 2) for k, v in stats.items()})
if crop:
    x0, y0, x1, y1 = [int(v * PPM) for v in crop]
    img = img[y0:y1, x0:x1]
z = max(1, int(round(1600 / img.shape[1])))
if z > 1: img = cv2.resize(img, None, fx=z, fy=z, interpolation=cv2.INTER_NEAREST)
elif img.shape[1] > 1800: img = cv2.resize(img, None, fx=1800 / img.shape[1], fy=1800 / img.shape[1], interpolation=cv2.INTER_AREA)
cv2.imwrite(outpng, img)
np.save(str(tmp / (case_name + "_target.npy")), S["target"]); np.save(str(tmp / (case_name + "_lab.npy")), S["lab"])
print("legend BGR->RGB: blue=removed by clean_tails, magenta=hairline-dropped, pink=tiny-dropped, orange=run stitch, green=fine satin, cyan=min-width satin, dark green=normal satin, grey=solid/fill, yellow=in artwork but unassigned")
