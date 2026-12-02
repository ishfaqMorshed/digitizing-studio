#!/usr/bin/env python3
"""Trace what happens to thin details of each colour through the engine.

usage: trace.py <engine_dir> <case> <outdir>
Monkeypatches the engine (does not edit it) and records:
  - pixels removed by clean_tails per colour
  - every piece from split_comp, incl. those dropped by the hairline rule in analyse_colour
  - per piece in stitch_colour: stroke/thin/fine/as_run, blocks, stitches
  - blocks before/after link_blocks per pass
"""
import importlib.util, json, sys, math
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
engine, case_name, outdir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
outdir.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location("eng", str(ROOT / engine / "digitize.py"))
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
PPM = eng.PPM
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]

REC = dict(tails={}, pieces=[], stitched=[], passes=[], calls=0)
STATE = dict(analyse_round=0, pal=None)

orig_clean = eng.clean_tails
def clean_tails(lab, ncol):
    out = orig_clean(lab, ncol)
    ch = lab != out
    for k in range(ncol):
        lost = ((lab == k) & ch).sum() / PPM ** 2
        gained = ((out == k) & ch).sum() / PPM ** 2
        REC["tails"][k] = (round(float(lost), 2), round(float(gained), 2))
    np.save(outdir / "lab_before_tails.npy", lab); np.save(outdir / "lab_after_tails.npy", out)
    return out
eng.clean_tails = clean_tails

orig_split = eng.split_comp
def analyse_colour(lab, ci, fillable=None):
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    rnd = STATE["analyse_round"]
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = eng.padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            REC["pieces"].append(dict(round=rnd, ci=ci, comp=k, fate="tiny<0.25mm2", area=round(float(area), 3),
                                      bbox=[sl[1].start / PPM, sl[0].start / PPM, sl[1].stop / PPM, sl[0].stop / PPM]))
            continue
        if area >= 12:
            m = eng.fill_thin_holes(m, lab[sl], fillable)
        for x in orig_split(m, sl, lab.shape):
            dropped = bool(x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32))
            ys, xs = np.nonzero(x["m"])
            s = x["sl"]
            REC["pieces"].append(dict(round=rnd, ci=ci, comp=k, fate="dropped_hairline" if dropped else "kept",
                                      stroke=bool(x["stroke"]), area=round(float(x["area"]), 2), med=round(x["med"], 2),
                                      p10=round(x["p10"], 2), p90=round(x["p90"], 2), length=round(x["length"], 1),
                                      comp_area=round(float(area), 2),
                                      bbox=[(s[1].start + xs.min()) / PPM, (s[0].start + ys.min()) / PPM,
                                            (s[1].start + xs.max()) / PPM, (s[0].start + ys.max()) / PPM]))
            if not dropped:
                x["_id"] = len(REC["pieces"]) - 1
                comps.append(x)
    return comps
eng.analyse_colour = analyse_colour

orig_stitch = eng.stitch_colour
def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    items = []
    for c in comps:
        it = orig_stitch([c], later, fab, angle, warnings, name, text_reset)
        thin = c["med"] < 0.9
        fine = thin and c["length"] < 20
        as_run = c["med"] < (eng.MIN_SATIN if fine else 0.7)
        ys, xs = np.nonzero(c["m"]) if c["m"].shape != later.shape or True else (np.array([0]), np.array([0]))
        s = c["sl"]
        nb = sum(len(b) for b in it)
        ns = sum(len(p) for b in it for p in b)
        REC["stitched"].append(dict(pass_no=REC["calls"], name=name, stroke=bool(c["stroke"]), outer=bool(c.get("outer", False)),
                                    area=round(float(c["area"]), 2), med=round(float(c["med"]), 2), p90=round(float(c["p90"]), 2),
                                    length=round(float(c["length"]), 1),
                                    thin=bool(thin and c["stroke"]), fine=bool(fine and c["stroke"]), as_run=bool(as_run and c["stroke"]),
                                    blocks=nb, stitches=ns,
                                    bbox=[round((s[1].start + xs.min()) / PPM, 1), round((s[0].start + ys.min()) / PPM, 1),
                                          round((s[1].start + xs.max()) / PPM, 1), round((s[0].start + ys.max()) / PPM, 1)]))
        items.extend(it)
    REC["calls"] += 1
    return items
eng.stitch_colour = stitch_colour

orig_link = eng.link_blocks
def link_blocks(blocks, own, cover):
    out = orig_link(blocks, own, cover)
    REC["passes"].append(dict(pass_no=REC["calls"] - 1, before=len(blocks), after=len(out)))
    return out
eng.link_blocks = link_blocks

orig_read = eng.read_svg
def read_svg(*a, **k):
    r = orig_read(*a, **k)
    STATE["pal"] = r[1]
    return r
eng.read_svg = read_svg

# count analyse rounds: analyse_all is nested; bump round whenever colour 0 is analysed again
orig_an = eng.analyse_colour
def an(lab, ci, fillable=None):
    if ci == 0:
        STATE["analyse_round"] += 1
    return orig_an(lab, ci, fillable)
eng.analyse_colour = an

sheet = eng.digitize(str(ROOT / case["image"]), str(outdir / case_name), **case["args"])
REC["pal"] = [list(map(int, c)) for c in STATE["pal"]]
REC["sheet"] = {k: sheet[k] for k in ("stitches", "trims", "colour_changes", "warnings", "notes")}
(outdir / (case_name + "_trace.json")).write_text(json.dumps(REC, indent=1))
print("palette:", REC["pal"])
print("clean_tails (mm2 lost, gained) per colour:", REC["tails"])
last = max(p["round"] for p in REC["pieces"])
print("analyse rounds:", last)
print("\nPIECES in final analyse round (thin ones: med<1.3 or dropped):")
for p in REC["pieces"]:
    if p["round"] != last:
        continue
    if p["fate"] != "kept" or (p.get("stroke") and p["med"] < 1.3):
        print(" ", p)
print("\nSTITCHED per piece (strokes only):")
for s in REC["stitched"]:
    if s["stroke"]:
        print(" ", s)
print("\nlink_blocks per pass:", REC["passes"])
print(REC["sheet"])
