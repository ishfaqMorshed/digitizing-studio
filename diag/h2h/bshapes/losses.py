"""bshapes scratch: where Digitizer's front end loses colours, edges and area, step by step.

    <ED python> diag/h2h/bshapes/losses.py saints bull thin_lines church      (needs <case>_front.pkl from q_report.py --save)

Edge length is counted on label maps at 10 px/mm (every place two different labels meet), so the steps can be
compared like with like:
  full     every real candidate colour (all k-means candidates except near-duplicates and tiny shares), majority-filtered
  palette  the colours quantize() kept (majority-filtered)            -> lost by _is_blend / max_colors
  islands  after absorb_islands                                       -> lost by merging islands under 2 mm2
  shapes   the regions that are finally stitched, painted back        -> lost by specks, halos, satinize, fabric holes
"""
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np
from shapely.ops import unary_union

sys.dont_write_bytecode = True
import bfront as bf  # noqa: E402

prep, shapes = bf.prep, bf.shapes


def edge_len(lab):
    a = (lab[:, 1:] != lab[:, :-1]).sum() + (lab[1:] != lab[:-1]).sum()
    return a / 10.0 * 0.7854          # px steps -> mm; pi/4 takes out the staircase excess of a pixel count (isotropic mean)


def paint(regs, shape):
    lab = np.full(shape, -1, np.int32)
    for r in regs:
        col, poly = r[0], r[1]
        rings = [np.round(np.asarray(poly.exterior.coords) * 10 - 0.5).astype(np.int32)]
        m = np.zeros(shape, np.uint8)
        cv2.fillPoly(m, rings, 1)
        for h in poly.interiors:
            cv2.fillPoly(m, [np.round(np.asarray(h.coords) * 10 - 0.5).astype(np.int32)], 0)
        lab[m > 0] = col
    return lab


def run(name):
    res = pickle.load(open(bf.OUT / (name + "_front.pkl"), "rb"))
    q = res["qlog"]
    lab, tm = q["lab"], res["tmask"]
    dec = {d["i"]: d for d in q["decisions"]}
    real = [d["i"] for d in q["decisions"] if d["verdict"] == "keep" or d["why"].startswith(("_is_blend", "max_colors"))]
    full = prep.majority_filter(prep.nearest_centre(lab, q["centres"][real]), len(real)).copy()
    full[tm] = -1
    pal_map = q["labels_majority"].copy()
    bg = res["background"]
    outside = res["labels_q"] == -1
    # make the fabric the same label everywhere so only design edges are counted
    full_bgidx = real.index(q["sel"][bg]) if bg is not None else None
    for m in (full, pal_map):
        m[outside] = -1
    L_full, L_pal = edge_len(full), edge_len(pal_map)
    L_isl = edge_len(res["labels"])
    drawn = float((res["labels_q"] >= 0).sum()) / 100.0
    print("=" * 100)
    print("%s   drawn area %.0f mm2 (everything that is not outside background)" % (name, drawn))
    lost_cols = [d for d in q["decisions"] if d["why"].startswith(("_is_blend", "max_colors"))]
    for d in lost_cols:
        a = float((full == real.index(d["i"])).sum()) / 100.0
        print("  colour %s dropped (%s): %.1f mm2 = %.1f%% of the drawn area repainted in another colour" % (d["rgb"], d["why"].split(":")[0], a, 100 * a / drawn))
    # islands
    changed = (res["labels_q"] != res["labels"])
    n, comp, stats, _ = cv2.connectedComponentsWithStats(changed.astype(np.uint8), connectivity=4)
    areas = stats[1:, cv2.CC_STAT_AREA] / 100.0
    print("  absorb_islands: %d merged (engine count %d), %.1f mm2 = %.2f%% of drawn area; sizes: <0.2 mm2 %d, 0.2-0.8 %d, 0.8-2 %d" % (
        len(areas), res["simplified"], areas.sum(), 100 * areas.sum() / drawn, (areas < 0.2).sum(), ((areas >= 0.2) & (areas < 0.8)).sum(), (areas >= 0.8).sum()))
    if res["simplified"]:
        by = {}
        lq = res["labels_q"]
        for c in range(len(res["palette"])):
            by[bf.hexof(res["palette"][c])] = round(float((changed & (lq == c)).sum()) / 100.0, 1)
        print("     by colour (mm2):", by)
    sp = res["tlog"]["specks"]
    print("  trace: %d specks under %.1f mm2 dropped (%.1f mm2), %d holes under %.1f mm2 filled (%.1f mm2)" % (
        len(sp), shapes.MIN_AREA_MM2, sum(a for _c, a, _p in sp), len(res["tlog"]["holes_dropped"]), shapes.MIN_HOLE_MM2, sum(a for _c, a, _p in res["tlog"]["holes_dropped"])))
    if "halos" not in res:
        return
    hal = res["halos"]
    # which neighbour made it a halo: the background-coloured area, or a thread colour?
    cls = res["classified"]
    on_bg = 0
    for c, p, k, w in hal:
        hug = p.buffer(0.35)
        t_bg = sum(hug.intersection(o[1]).area for o in cls if o[0] == bg and o[1].area > 4 * p.area and o[0] != c)
        t_th = sum(hug.intersection(o[1]).area for o in cls if o[0] != bg and o[0] != c and o[1].area > 4 * p.area)
        if t_th <= 0.5 * p.area and t_bg + t_th > 0.5 * p.area:
            on_bg += 1
    print("  drop_halos: %d shapes removed (%.1f mm2); %d of them only 'hug' the background-coloured area (i.e. small shapes standing on fabric)" % (
        len(hal), sum(p.area for _c, p, _k, _w in hal), on_bg))
    fab = res["bg_left_as_fabric"]
    print("  enclosed background: %d area(s) left as fabric (%.1f mm2), %d stitched" % (len(fab), sum(p.area for _c, p, _k, _w in fab), res["bg_stitched"]))
    pre = res["pre_satinize"]
    final = res["regions"]
    fin_by = {}
    for r in final:
        fin_by.setdefault(r[0], []).append(r[1])
    fin_u = {c: unary_union(ps) for c, ps in fin_by.items()}
    gone = []
    for r in pre:
        cov = fin_u[r[0]].intersection(r[1]).area / r[1].area if r[0] in fin_u else 0.0
        if cov < 0.5:
            gone.append((r, cov))
    print("  satinize: %d shape(s) vanish (%.1f mm2 = %.2f%% of drawn area)" % (len(gone), sum(r[1].area for r, _ in gone), 100 * sum(r[1].area for r, _ in gone) / drawn))
    for r, cov in gone:
        rag = r[1].length ** 2 / (4 * np.pi * r[1].area)
        print("     %s %s area %.1f mm2 widest %.2f mm raggedness %.0f bounds %s notes %s" % (bf.hexof(res["palette"][r[0]]), r[2], r[1].area, r[3], rag, tuple(round(v, 1) for v in r[1].bounds), r[5]))
    runs = [r for r in final if r[2] == "run"]
    dots = [r for r in pre if "small dot" in r[5]]
    print("  run rule (< %.1f mm): %d shapes sewn as running stitch, drawn area %.1f mm2 = %.2f%% of drawn area, outline length %.0f mm" % (
        shapes.RUN_MAX_WIDTH, len(runs), sum(r[1].area for r in runs), 100 * sum(r[1].area for r in runs) / drawn, sum(r[1].length for r in runs)))
    print("  'small dot' rule: %d shapes; of these %d are larger than 3 mm across (not dots): %s" % (
        len(dots), sum(1 for r in dots if max(r[1].bounds[2] - r[1].bounds[0], r[1].bounds[3] - r[1].bounds[1]) > 3.0),
        [(round(r[1].area, 1), round(r[3], 2)) for r in dots if max(r[1].bounds[2] - r[1].bounds[0], r[1].bounds[3] - r[1].bounds[1]) > 3.0]))
    shp = paint([r for r in final if r[2] != "run"], res["labels"].shape)
    L_shp = edge_len(shp)
    print("  edge length (mm): all real colours %.0f -> kept palette %.0f (%.0f%%) -> after islands %.0f (%.0f%%) -> stitched shapes without runs %.0f (%.0f%%)" % (
        L_full, L_pal, 100 * L_pal / L_full, L_isl, 100 * L_isl / L_full, L_shp, 100 * L_shp / L_full))
    bare_cols = sum(a for _c, a, _p in sp) + sum(p.area for _c, p, _k, _w in hal) + sum(r[1].area for r, _ in gone)
    print("  area that gets no stitches at all: specks + halos + satinize-dropped = %.1f mm2 = %.2f%% of drawn area (runs cover only a thread's width of their %.1f mm2)" % (
        bare_cols, 100 * bare_cols / drawn, sum(r[1].area for r in runs)))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        run(n)
