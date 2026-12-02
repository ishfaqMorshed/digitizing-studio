#!/usr/bin/env python3
"""Task d: where do Studio's fragments (trims, tiny blocks) come from? The scratch copy of the engine is run with
counters hung on its stages; nothing in the engine's logic is changed.

    .venv/bin/python diag/h2h/aself/d_fragments.py church [tiger]

Stages counted:
  source     connected colour islands in the label map stage 1 makes from the customer's picture (source pixels)
  work       the same after the vector round trip, at 16 px/mm (what stage 2 starts from)
  pieces     what analyse_colour keeps (>= 0.25 mm2, hairlines dropped), by size
  stitched   runs of stitches made per piece (stroke / blob satin / fill)
  linked     runs left after Linker joined what it could hide
  final      runs in the file (= trims), and how many have 12 stitches or fewer
"""
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import bench
import common

BINS = [0.25, 0.8, 2.0, 4.0, 12.0, 1e9]
BIN_NAMES = ["0.25-0.8", "0.8-2", "2-4", "4-12", "over 12"]


def hist(areas):
    a = np.asarray(areas, float)
    return {n: int(((a >= lo) & (a < hi)).sum()) for n, lo, hi in zip(BIN_NAMES, BINS[:-1], BINS[1:])}


def main(name):
    D = bench.load_module(Path(__file__).resolve().parent / "digitize_x.py", "digitize_x")
    case = common.cases(name, "ours")[0]
    log = dict(pieces=[], items=[], link=[])

    sep = D.separate_colours

    def separate(rgb, alpha):
        lab, pal = sep(rgb, alpha)
        ys, xs = np.where(lab != D.BG)
        w, h = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
        wm, hm = case.get("width_mm"), case.get("height_mm")
        mm = min(wm / w, hm / h) if (wm and hm) else (wm / w if wm else hm / h)
        tot, small = 0, []
        for k in range(len(pal)):
            cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
            if n:
                sizes = np.bincount(cc.ravel())[1:] * mm * mm
                tot += n
                small += sizes.tolist()
        s = np.array(small)
        log["source"] = dict(colours=len(pal), islands=tot, under_0_25=int((s < 0.25).sum()), **hist(s), px_per_mm=round(1 / mm, 1))
        return lab, pal
    D.separate_colours = separate

    rd = D.read_svg

    def read(path, w, h, warnings):
        lab, pal, size = rd(path, w, h, warnings)
        tot, small = 0, []
        for k in range(len(pal)):
            cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
            if n:
                small += (np.bincount(cc.ravel())[1:] / D.PPM ** 2).tolist()
                tot += n
        s = np.array(small)
        log["work"] = dict(colours=len(pal), islands=tot, under_0_25=int((s < 0.25).sum()), **hist(s))
        return lab, pal, size
    D.read_svg = read

    ac = D.analyse_colour
    runs = [0]

    def analyse(lab, ci, fillable=None, hosts=None, whole=False):
        out = ac(lab, ci, fillable, hosts, whole)
        if runs[0] == 0:
            log.setdefault("first_pass", []).extend((ci, x["area"], bool(x["stroke"]), x["med"], x["length"]) for x in out)
        log["pieces_last"] = log.get("pieces_last", [])
        return out
    D.analyse_colour = analyse

    sc = D.stitch_colour

    def stitch(comps, later, fab, angle, warnings, name_, text_reset=False, ctx=None):
        items = sc(comps, later, fab, angle, warnings, name_, text_reset, ctx)
        kinds = Counter()
        for c in comps:
            kinds["ground" if c.get("ground") else "letter" if c.get("whole") else "band" if c.get("band") else "line" if c["stroke"] else "solid"] += 1
        sizes = [c["area"] for c in comps]
        nb = [len(it) for it in items]
        tiny = sum(1 for it in items for b in it if len(b) <= 12)
        log["items"].append(dict(colour=name_, pieces=len(comps), kinds=dict(kinds), piece_sizes=hist(sizes), items=len(items), runs=int(sum(nb)),
                                 runs_per_item_max=max(nb) if nb else 0, tiny_runs=tiny,
                                 lines_under_2mm2=int(sum(1 for c in comps if c["stroke"] and c["area"] < 2.0)),
                                 solids_under_2mm2=int(sum(1 for c in comps if not c["stroke"] and c["area"] < 2.0))))
        return items
    D.stitch_colour = stitch

    lb = D.link_blocks

    def link(blocks, own, cover):
        out = lb(blocks, own, cover)
        log["link"].append((len(blocks), len(out)))
        return out
    D.link_blocks = link

    out = ROOT / "out" / "h2h" / "x-aself" / "frag"
    out.mkdir(parents=True, exist_ok=True)
    args = dict(case["ours"])
    for k in ("width_mm", "height_mm"):
        if case.get(k):
            args[k] = case[k]
    t0 = time.time()
    sheet = D.digitize(str(common.image_path(case)), str(out / name), **args)
    plan = json.loads((out / (name + "_stitches.json")).read_text())
    print("\n===== %s: %d stitches, %d trims, %.1fs" % (name, sheet["stitches"], sheet["trims"], time.time() - t0))
    print("source  :", log.get("source"))
    print("work    :", log.get("work"))
    print("per pass (in sewing order):")
    for it, (before, after) in zip(log["items"], log["link"] + [(None, None)] * 99):
        print("   %-8s pieces %4d %s sizes %s -> runs %4d (tiny %3d) -> after linking %s   [lines under 2 mm2: %d, solids under 2 mm2: %d]" % (
            it["colour"], it["pieces"], it["kinds"], it["piece_sizes"], it["runs"], it["tiny_runs"], after, it["lines_under_2mm2"], it["solids_under_2mm2"]))
    sizes = [len(b) for c in plan["colours"] for b in c["blocks"]]
    tiny = [np.array(b) for c in plan["colours"] for b in c["blocks"] if len(b) <= 12]
    ext = np.array([np.ptp(b, axis=0).max() for b in tiny]) if tiny else np.array([0.0])
    path = np.array([np.hypot(*np.diff(b, axis=0).T).sum() for b in tiny]) if tiny else np.array([0.0])
    print("final   : runs %d, tiny (<= 12 stitches) %d; a tiny run is %.1f mm across (median; 90%% under %.1f mm) and holds %.1f mm of thread (median)" % (
        len(sizes), len(tiny), np.median(ext), np.percentile(ext, 90), np.median(path)))
    tot_items = sum(i["pieces"] for i in log["items"])
    print("          pieces stitched %d; runs before linking %d; after linking %d" % (tot_items, sum(i["runs"] for i in log["items"]), sum(a for _, a in log["link"])))
    (out / (name + "_fragments.json")).write_text(json.dumps(dict(source=log.get("source"), work=log.get("work"), passes=log["items"], link=log["link"],
                                                                trims=sheet["trims"], stitches=sheet["stitches"]), indent=1))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        main(n)
