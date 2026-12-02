#!/usr/bin/env python3
"""bsatin: run the Embroidery Digitizer the way its app does (analyse -> project -> build) and record,
for every region, which satin path it took and why. Nothing in the Digitizer folder is written; the
package is imported read-only and a few functions are wrapped in memory to log what they return.

    nice -n 10 <ED>/.venv/bin/python diag/h2h/bsatin/trace_satin.py --only fqs,saints

Writes out/h2h/x-bsatin/<case>_trace.json
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import numpy as np
from shapely.geometry import LineString
from digitizer import prep, project, threads, stitches, satin, shapes, lettering
from digitizer.pipeline import analyse

OUT = ROOT / "out" / "h2h" / "x-bsatin"
OUT.mkdir(parents=True, exist_ok=True)

REC = {}
STACK = []

_centre_lines = satin.centre_lines
_satin_branch = satin.satin_branch
_rail_branches = satin._rail_branches
_rail_crossings = satin.rail_crossings
_satin_paths = satin.satin_paths
_gaps = satin.gaps
_region_paths = stitches.region_paths
_split_at_corners = satin.split_at_corners


def w_centre_lines(poly, width, keep_barbs=False):
    out = _centre_lines(poly, width, keep_barbs)
    if STACK:
        STACK[-1]["lines"].append(dict(keep_barbs=bool(keep_barbs), n=len(out),
                                       total=round(sum(LineString(l).length for l, _a, _b in out), 2),
                                       free=[[bool(a), bool(b)] for _l, a, b in out]))
    return out


def branch_reasons(poly, pts, free, width, s, max_len, whole=None):
    """Counting copy of the sampling loop of satin.satin_branch (satin.py:283-324): why each cross line is dropped."""
    whole = whole if whole is not None else poly
    spacing = s.satin_line(width)
    line = LineString(satin._extend(pts, width * 0.6, *free))
    n = max(2, int(line.length / min(spacing / 2, 0.1)))
    reach = width * 1.5 + 1
    last_ang = None
    c = dict(samples=n + 1, outside=0, too_short=0, too_long=0, diagonal=0, fan=0, ok=0, in_extension=0)
    ext = width * 0.6
    for i in range(n + 1):
        d = line.length * i / n
        p = line.interpolate(d)
        a, b = line.interpolate(max(0, d - 0.4)), line.interpolate(min(line.length, d + 0.4))
        tx, ty = b.x - a.x, b.y - a.y
        tl = math.hypot(tx, ty)
        if tl == 0:
            continue
        in_ext = (free[0] and d < ext) or (free[1] and d > line.length - ext)
        nx, ny = -ty / tl, tx / tl
        cross = LineString([(p.x - nx * reach, p.y - ny * reach), (p.x + nx * reach, p.y + ny * reach)])
        hit = poly.intersection(cross)
        piece = None
        for g in getattr(hit, "geoms", [hit]):
            if isinstance(g, LineString) and g.distance(p) < 0.05:
                piece = g
                break
        if piece is None:
            c["outside"] += 1
            c["in_extension"] += in_ext
            continue
        if piece.length < 0.2:
            c["too_short"] += 1
            c["in_extension"] += in_ext
            continue
        if piece.length > max_len:
            c["too_long"] += 1
            continue
        local = 2 * whole.boundary.distance(p)
        if piece.length > local * 1.2 + 0.2:
            c["diagonal"] += 1
            c["in_extension"] += in_ext
            continue
        ang = math.atan2(piece.coords[-1][1] - piece.coords[0][1], piece.coords[-1][0] - piece.coords[0][0])
        if last_ang is not None and not s.puff:
            turn = abs((ang - last_ang + math.pi / 2) % math.pi - math.pi / 2)
            if turn > math.radians(30):
                last_ang = ang
                c["fan"] += 1
                continue
        last_ang = ang
        c["ok"] += 1
    return c


def w_satin_branch(poly, pts, free, width, s, max_len, whole=None):
    out = _satin_branch(poly, pts, free, width, s, max_len, whole)
    if STACK:
        top, rej, ok, sel = out
        STACK[-1]["branch"] = dict(rej=int(rej), ok=int(ok), top=len(top), max_len=round(float(max_len), 2),
                                   share=round(rej / max(1, rej + ok), 3), free=[bool(free[0]), bool(free[1])],
                                   why=branch_reasons(poly, pts, free, width, s, max_len, whole))
    return out


def w_rail_crossings(cell, spine, step=0.05):
    runs = _rail_crossings(cell, spine, step)
    if STACK:
        STACK[-1].setdefault("rail_cells", []).append(dict(runs=len(runs), crossings=[len(r) for r in runs],
                                                          spine=round(LineString(spine).length, 2)))
    return runs


_branch_cells = satin.branch_cells


def w_branch_cells(poly, lines, res=10, seam=0.2):
    cells = _branch_cells(poly, lines, res, seam)
    if STACK:
        STACK[-1]["cells"] = [None if c is None else [[round(x, 2), round(y, 2)] for x, y in c.exterior.coords] for c in cells]
    return cells


def w_rail_branches(poly, lines, width, s):
    out = _rail_branches(poly, lines, width, s)
    if STACK:
        STACK[-1]["rail"] = dict(lines_in=len(lines), branches_out=len(out))
        STACK[-1]["cell_lines"] = [[[round(float(x), 2), round(float(y), 2)] for x, y in l[0]] for l in lines]
    return out


def w_satin_paths(poly, width, s, max_len=None):
    sub = dict(lines=[], branch=None, rail=None)
    STACK.append(sub)
    try:
        out = _satin_paths(poly, width, s, max_len)
    finally:
        STACK.pop()
    sub["n_out"] = len(out) if out else 0
    REC["satin_paths"] = sub
    return out


def w_gaps(poly, branches, spacing):
    out = _gaps(poly, branches, spacing)
    REC["gaps"] = dict(n=len(out), area=round(sum(g.area for g in out), 3), share=round(sum(g.area for g in out) / max(poly.area, 1e-9), 4),
                       spots=[[round(g.centroid.x, 2), round(g.centroid.y, 2), round(g.area, 2)] for g in out])
    return out


satin.centre_lines = w_centre_lines
satin.satin_branch = w_satin_branch
satin._rail_branches = w_rail_branches
satin.branch_cells = w_branch_cells
satin.rail_crossings = w_rail_crossings
satin.satin_paths = w_satin_paths
satin.gaps = w_gaps

REGIONS = []


def w_region_paths(region, s):
    global REC
    REC = {}
    t0 = time.time()
    out = _region_paths(region, s)
    poly = region.poly
    o = getattr(region, "obj", None) or {}
    rec = dict(id=o.get("id"), kind=region.kind, color=o.get("color"), width=round(float(region.width), 3),
               area=round(poly.area, 2), perim=round(poly.length, 2),
               ragged=round(poly.length ** 2 / (4 * math.pi * max(poly.area, 1e-9)), 1),
               bounds=[round(v, 2) for v in poly.bounds], centroid=[round(poly.centroid.x, 2), round(poly.centroid.y, 2)],
               holes=len(poly.interiors), notes=list(o.get("notes", [])), text_line=o.get("text_line"),
               angle=round(float(region.angle), 1), secs=round(time.time() - t0, 2),
               shell=[[round(x, 2), round(y, 2)] for x, y in poly.exterior.coords],
               rings=[[[round(x, 2), round(y, 2)] for x, y in h.coords] for h in poly.interiors])
    if region.kind == "satin" and not getattr(region, "rails", None) and not getattr(region, "line", None):
        sat = getattr(region, "_satin", "unset")
        spl = getattr(region, "_split", "unset")
        if getattr(region, "satin_mode", "turning") == "fixed":
            path = "fixed"
        elif sat not in ("unset", None):
            sp = REC.get("satin_paths") or {}
            path = "turning-single" if (sp.get("rail") is None) else "turning-rail"
            rec["branches"] = [dict(n_cross=len(b["crossings"]), n_top=len(b["top"]), centre_len=round(LineString(b["centre"]).length, 2),
                                    free=[bool(b["free"][0]), bool(b["free"][1])],
                                    centre=[[round(float(x), 2), round(float(y), 2)] for x, y in b["centre"]],
                                    widths=[round(float(np.percentile([math.dist(l, r) for l, r in b["crossings"]], q)), 2) for q in (5, 50, 95)])
                               for b in sat[0]]
            rec["patch_holes"] = len(sat[1])
        elif spl not in ("unset", None):
            path = "split"
            rec["pieces"] = [dict(area=round(g.area, 2), angle=round(float(a), 1)) for g, a in spl]
        else:
            path = "tatami-fallback"
        rec["path"] = path
        rec["satin_paths"] = REC.get("satin_paths")
        rec["gaps"] = REC.get("gaps")
        rec["spacing"] = round(s.satin_line(region.width), 4)
        rec["pull"] = round(s.satin_pull(region.width), 3)
        rec["tier"] = int(s.satin_tier(region.width))
        rec["route"] = bool(getattr(region, "route_data", None))
    elif region.kind == "fill":
        rec["path"] = "flow-fill" if getattr(region, "_flow", None) else "fill"
    else:
        rec["path"] = region.kind
    rec["paths"] = [[k, [[round(float(x), 3), round(float(y), 3)] for x, y in p]] for k, p in out]
    REGIONS.append(rec)
    return out


stitches.region_paths = w_region_paths


def run(case):
    global REGIONS
    REGIONS = []
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    s = an.settings
    ana = []
    for r in an.regions:
        ana.append(dict(kind=r.kind, width=round(float(r.width), 3), area=round(r.poly.area, 2), notes=list(r.notes),
                        text_line=getattr(r, "text_line", None), centroid=[round(r.poly.centroid.x, 2), round(r.poly.centroid.y, 2)]))
    charts = threads.Charts(OUT / "thread-charts")
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    secs = round(time.time() - t0, 1)
    frame = json.loads((common.OUT / "frames" / (case["name"] + ".json")).read_text())
    out = dict(case=case["name"], seconds=secs, stats=job.stats, size_mm=[round(an.w_mm, 2), round(an.h_mm, 2)],
               settings=dict(fabric=s.fabric, satin_split=s.satin_split, pull=s.pull, push_comp=s.push_comp, tier_up=s.tier_up,
                             density_scale=s.density_scale, short_trigger=s.short_trigger, short_inset=s.short_inset,
                             fill_spacing=s.fill_spacing, fill_stitch=s.fill_stitch, min_stitch=s.min_stitch),
               text_lines=[[dict(width=round(r.width, 2), kind=r.kind) for r in line] for line in an.text],
               analysis_regions=ana, regions=REGIONS, frame=frame["sides"].get("theirs"), ink_box_mm=frame["ink_box_mm"])
    (OUT / (case["name"] + "_trace.json")).write_text(json.dumps(out))
    kinds = {}
    for r in REGIONS:
        k = kinds.setdefault(r["path"], [0, 0])
        k[0] += 1
        k[1] += sum(len(p) for _k, p in r["paths"])
    print("%-12s %6d stitches %4d trims  %5.1fs  %s" % (case["name"], job.stats["stitches"], job.stats["trims"], secs, kinds), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="fqs")
    a = ap.parse_args()
    for case in common.cases(a.only, "theirs"):
        run(case)


if __name__ == "__main__":
    main()
