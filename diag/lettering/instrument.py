#!/usr/bin/env python3
"""Run an engine on one bench case while recording what every piece becomes (hooks only; the engine's
own stitch_colour does the work, one piece at a time, so any engine copy can be instrumented).

  [LX=flags] python diag/lettering/instrument.py [engine_dir] [case] [outdir]

Writes <outdir>/pieces.pkl : per piece  pas, name, stroke, area, med, p10, p90, length, sl, m, method,
blocks, sub (stitched polygons with kind), grown (mask)  + the label maps.
"""
import importlib.util, json, pickle, sys
from collections import Counter
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
engine = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "engines/baseline").resolve()
case_name = sys.argv[2] if len(sys.argv) > 2 else "saints"
outdir = Path(sys.argv[3] if len(sys.argv) > 3 else ROOT / "diag/lettering/out_baseline")
outdir.mkdir(parents=True, exist_ok=True)

spec = importlib.util.spec_from_file_location("eng", engine / "digitize.py")
eng = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eng)
PPM = eng.PPM

REC = dict(pieces=[], passes=[], lab=None, pal=None)
state = dict(n=0, rec=None, patch=False)
o_blob, o_tat, o_stroke, o_patch, o_polys, o_stitch, o_clean = (eng.blob_satin, eng.tatami, eng.stroke_stitches,
                                                                eng.uncovered_patches, eng.mask_to_polys, eng.stitch_colour, eng.clean_tails)


def clean_tails(lab, ncol):
    out = o_clean(lab, ncol)
    REC["lab_before_clean"], REC["lab"] = lab.copy(), out.copy()
    return out


def sub_entry(poly, kind, blocks):
    rect = poly.minimum_rotated_rectangle
    cc = list(rect.exterior.coords)
    e1, e2 = eng.dist(cc[0], cc[1]), eng.dist(cc[1], cc[2])
    return dict(kind=kind, area=poly.area, short=min(e1, e2), long=max(e1, e2), holes=len(poly.interiors), nblocks=len(blocks), poly=poly)


def blob_satin(poly, fab):
    b = o_blob(poly, fab)
    r = state["rec"]
    if r is not None and b:
        (r["patch_sub"] if state["patch"] else r["sub"]).append(sub_entry(poly, "blob_satin", b))
    return b


def tatami(poly, angle, fab):
    b = o_tat(poly, angle, fab)
    r = state["rec"]
    if r is not None:
        (r["patch_sub"] if state["patch"] else r["sub"]).append(sub_entry(poly, "tatami", b))
    return b


def stroke_stitches(mask, dt, fab, as_run, fine=False, *a, **k):
    b = o_stroke(mask, dt, fab, as_run, fine, *a, **k)
    r = state["rec"]
    if r is not None:
        r["method"] = "run" if as_run else ("fine-satin" if fine else "satin")
        r["stroke_ok"] = bool(b)
    return b


def uncovered_patches(*a, **k):
    state["patch"] = True
    try:
        return o_patch(*a, **k)
    finally:
        state["patch"] = False


def mask_to_polys(mask, off=(0, 0)):
    r = state["rec"]
    if r is not None and not state["patch"] and r.get("grown") is None and mask.shape == r["m"].shape:
        r["grown"] = np.asarray(mask).astype(bool).copy()
    return o_polys(mask, off)


def stitch_colour(comps, later, fab, angle, warnings, name, *a, **k):
    pn = state["n"]
    state["n"] += 1
    REC["passes"].append(dict(n=pn, name=name, angle=angle, later=later.copy(), ncomps=len(comps)))
    items = []
    for c in comps:
        rec = dict(pas=pn, name=name, stroke=bool(c["stroke"]), area=float(c["area"]), med=float(c["med"]), p10=float(c["p10"]),
                   p90=float(c["p90"]), length=float(c["length"]), sl=c["sl"], m=c["m"], outer=c.get("outer"), method="", grown=None,
                   angle=angle, sub=[], patch_sub=[])
        state["rec"] = rec
        it = o_stitch([c], later, fab, angle, warnings, name, *a, **k)
        state["rec"] = None
        if rec["sub"]:
            kinds = "+".join(sorted({s["kind"] for s in rec["sub"]}))
            rec["method"] = (rec["method"] + "->" if rec["method"] else "") + kinds
        rec["blocks"] = [b for blocks in it for b in blocks]
        rec["nblocks"] = len(rec["blocks"])
        REC["pieces"].append(rec)
        items.extend(it)
    return items


eng.blob_satin, eng.tatami, eng.stroke_stitches, eng.uncovered_patches = blob_satin, tatami, stroke_stitches, uncovered_patches
eng.mask_to_polys, eng.stitch_colour, eng.clean_tails = mask_to_polys, stitch_colour, clean_tails

cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases.json").read_text())}
case = cases[case_name]
import os
if os.environ.get("SIZE"):                      # optional: same case at another size
    for k in ("width_mm", "height_mm"):
        if case["args"].get(k):
            case["args"][k] = float(os.environ["SIZE"])
sheet = eng.digitize(str(ROOT / case["image"]), str(outdir / case_name), **case["args"])
REC["sheet"] = sheet
with open(outdir / "pieces.pkl", "wb") as f:
    pickle.dump(REC, f)

print("passes:")
for p in REC["passes"]:
    ps = [x for x in REC["pieces"] if x["pas"] == p["n"]]
    cnt = Counter(x["method"] for x in ps)
    print("  pass %d %-8s angle %4d pieces %3d area %.0f  %s" % (p["n"], p["name"], p["angle"], len(ps), sum(x["area"] for x in ps), dict(cnt)))
print("stitches", sheet["stitches"], "trims", sheet["trims"], "colour changes", sheet["colour_changes"])
