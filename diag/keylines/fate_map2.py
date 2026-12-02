#!/usr/bin/env python3
"""Fate map for the experiment engine (has MIXED / DROPPED / DEBUG_PARTS):
fate_map2.py <engine_dir> <case> <colour_hex> <out.png> [x0 y0 x1 y1]"""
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
S = dict(target=None, lab=None, pal=None, pieces=[], dropped=None, cur=None)
eng.DEBUG_PARTS = []
oc = eng.clean_tails
def clean_tails(lab, ncol):
    S["target"] = lab.copy(); out = oc(lab, ncol); S["lab"] = out.copy(); return out
eng.clean_tails = clean_tails
orr = eng.read_svg
def read_svg(*a, **k):
    r = orr(*a, **k); S["pal"] = r[1]; return r
eng.read_svg = read_svg
oan = eng.analyse_colour
def analyse_colour(lab, ci, fillable=None):
    n0 = len(eng.DROPPED)
    r = oan(lab, ci, fillable)
    for x in r: x["_ci"] = ci
    if S["dropped"] is None: S["dropped"] = {}
    S["dropped"].setdefault(ci, []).extend(eng.DROPPED[n0:])
    return r
eng.analyse_colour = analyse_colour
oss = eng.stroke_stitches
def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, **kw):
    n0 = len(eng.DEBUG_PARTS)
    b = oss(mask, dt, fab, as_run, fine, min_hw, off, mixed, **kw)
    S["cur"]["kind"] = "mixed" if mixed else ("run" if as_run else ("fine" if fine else ("minw" if min_hw > 0.5 and S["cur"]["med"] < 0.9 else "satin")))
    S["cur"]["parts"] = eng.DEBUG_PARTS[n0:]
    return b
eng.stroke_stitches = stroke_stitches
ost = eng.stitch_colour
def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    items = []
    for c in comps:
        S["cur"] = dict(ci=c.get("_ci", S.get("pass_ci")), sl=c["sl"], m=c["m"], med=c["med"], kind="solid", parts=[], key=c.get("key"), stroke=c["stroke"])
        it = ost([c], later, fab, angle, warnings, name, text_reset)
        S["cur"]["blocks"] = sum(len(b) for b in it)
        S["pieces"].append(S["cur"]); items.extend(it)
    return items
eng.stitch_colour = stitch_colour
tmp = ROOT / "diag/keylines/tmp_fate"; tmp.mkdir(exist_ok=True, parents=True)
eng.digitize(str(ROOT / case["image"]), str(tmp / case_name), **case["args"])
pal = S["pal"]
ci = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], want)))
tgt = S["target"] == ci
COL = dict(tails=(0, 0, 255), hair=(255, 0, 255), run=(255, 128, 0), fine=(0, 170, 0), minw=(0, 200, 200),
           satin=(0, 90, 0), solid=(90, 90, 90), other=(230, 230, 0), mixed=(250, 235, 150))
Z = 3
img = np.full(tgt.shape + (3,), 255, np.uint8)
img[S["target"] != -1] = (232, 232, 232)
img[tgt] = COL["other"][::-1]
stats = {}
for pc in S["pieces"]:
    if pc["ci"] != ci: continue
    sub = img[pc["sl"]]; sub[pc["m"] & tgt[pc["sl"]]] = COL[pc["kind"]][::-1]
    stats[pc["kind"]] = stats.get(pc["kind"], 0) + pc["m"].sum() / PPM ** 2
    stats["n_" + pc["kind"]] = stats.get("n_" + pc["kind"], 0) + 1
# several analyse rounds append to dropped; paint whatever was dropped in the first round (before reassignment)
for sl, m in (S["dropped"] or {}).get(ci, []):
    sub = img[sl]; sub[m & tgt[sl] & (sub == np.array(COL["other"][::-1])).all(axis=2)] = COL["hair"][::-1]
tails = tgt & (S["lab"] != ci)
img[tails] = COL["tails"][::-1]
stats["tails"] = tails.sum() / PPM ** 2
stats["dropped"] = (img == np.array(COL["hair"][::-1])).all(axis=2).sum() / PPM ** 2
stats["unassigned"] = (img == np.array(COL["other"][::-1])).all(axis=2).sum() / PPM ** 2
img = cv2.resize(img, None, fx=Z, fy=Z, interpolation=cv2.INTER_NEAREST)
sat_len = run_len = 0.0
for pc in S["pieces"]:
    if pc["ci"] != ci: continue
    for a, sat in pc["parts"]:
        pts = np.round(a[:, :2] * PPM * Z).astype(np.int32)
        L = float(np.hypot(*np.diff(a[:, :2], axis=0).T).sum())
        if sat: sat_len += L
        else: run_len += L
        cv2.polylines(img, [pts], False, (0, 110, 0) if sat else (0, 100, 255), 3 if sat else 2)
stats["mixed_satin_mm"], stats["mixed_run_mm"] = sat_len, run_len
print({k: round(float(v), 2) for k, v in stats.items()})
if crop:
    x0, y0, x1, y1 = [int(v * PPM * Z) for v in crop]
    img = img[y0:y1, x0:x1]
if img.shape[1] > 1900:
    f = 1900 / img.shape[1]; img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
cv2.imwrite(outpng, img)
print("legend: pale yellow=keyline (mixed) area with dark-green centreline = satin section, orange centreline = run section; "
      "blue=clean_tails; magenta=dropped; orange fill=run piece; green=fine satin; cyan=min-width satin; dark green fill=normal satin; grey=solid; bright yellow=unassigned")
