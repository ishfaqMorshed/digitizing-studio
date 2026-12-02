#!/usr/bin/env python3
"""bsatin: trial changes to the Embroidery Digitizer, applied in memory only (the package on disk is not
touched). Each trial re-runs analyse -> project -> build through trace_satin.py and writes its own trace
and stitch plan under out/h2h/x-bsatin/exp_<trial>/.

    nice -n 10 <ED>/.venv/bin/python diag/h2h/bsatin/exp_digitizer.py --exp railfix --only tiger

Trials:
  railfix    rail_crossings: a pair of rail points must straddle the centre line (along the centre line's own
             length); where it does not, the stitch is cast straight across the centre line instead
  tips       finish_satin: crossings narrower than 0.45 mm at the two ends of a column are dropped
  railfix+tips
  smalltext  classify: only a real dot (under 2.5 mm2) is a 'small dot'; a stroke from 0.7 mm wide is satin
  bigtext    lettering.unify: a line stays satin when its widest letter is up to 9 mm (split satin's own limit)
  stripe     split_satin_plan: a compact shape (solidity >= 0.85) is sewn as ONE satin across its long axis
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import trace_satin as T          # wraps the logging functions and imports the package

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from digitizer import satin, shapes, stitches, lettering, pipeline, project

ROOT = HERE.parents[3]


# ------------------------------------------------------------------ railfix
def rail_crossings_fixed(cell, spine, step=0.05, _core=None):
    """Copy of satin.rail_crossings (satin.py:469-555) with ONE addition, marked NEW."""
    line = LineString(spine)
    ring = np.asarray(shapely.segmentize(cell.exterior, 0.1).coords)[:-1]
    if len(ring) < 6 or line.length < 0.2:
        return []
    u = shapely.line_locate_point(line, shapely.points(ring))
    n = len(ring)
    i0, i1 = int(np.argmin(u)), int(np.argmax(u))

    def chain(direction):
        idx, k = [i0], i0
        while k != i1:
            k = (k + direction) % n
            idx.append(k)
        pts = ring[idx]
        uu = np.maximum.accumulate(u[idx])
        uu = uu + np.arange(len(uu)) * 1e-9
        arc = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        return pts, uu, arc

    A, B = chain(1), chain(-1)
    lo, hi = u[i0], u[i1]
    if hi - lo < 0.2:
        return []
    ts = np.arange(lo, hi, step)

    def at(c, tt):
        pts, uu, arc = c
        s_ = np.interp(tt, uu, arc)
        x = np.interp(s_, arc, pts[:, 0]); y = np.interp(s_, arc, pts[:, 1])
        return np.column_stack([x, y])

    pa, pb = at(A, ts), at(B, ts)
    mid = (pa + pb) / 2
    d = np.gradient(mid, axis=0)
    left_first = ((pa - mid)[:, 0] * -d[:, 1] + (pa - mid)[:, 1] * d[:, 0]).mean() >= 0
    if not left_first:
        pa, pb = pb, pa
    segs = shapely.linestrings(np.stack([pa, pb], axis=1))
    ok = shapely.covers(cell.buffer(0.15), segs) | (np.hypot(*(pa - pb).T) < 0.15)
    # NEW: along the centre line's own length (not its run-on ends) a pair must straddle the centre line;
    # a pair that lies somewhere else in the cell (the rails were split at the wrong end) is cast afresh
    if _core is not None:
        c_lo, c_hi = _core
        centre = shapely.line_interpolate_point(line, ts)
        off = shapely.distance(segs, centre)
        inside = shapely.covers(cell, centre)
        stray = (ts >= c_lo) & (ts <= c_hi) & inside & (off > 0.3)
        STATS["stray_pairs"] += int(stray.sum())
        STATS["pairs"] += len(ts)
        ok = ok & ~stray
    if not ok.all():
        x0, y0, x1, y1 = cell.bounds
        reach = math.hypot(x1 - x0, y1 - y0)
        for i in np.nonzero(~ok)[0]:
            tt = ts[i]
            p0, p1 = line.interpolate(max(0.0, tt - 0.3)), line.interpolate(min(line.length, tt + 0.3))
            tx, ty = p1.x - p0.x, p1.y - p0.y
            tl = math.hypot(tx, ty)
            if tl == 0:
                continue
            c = line.interpolate(tt)
            nx, ny = -ty / tl, tx / tl
            hit = cell.intersection(LineString([(c.x - nx * reach, c.y - ny * reach), (c.x + nx * reach, c.y + ny * reach)]))
            for g in getattr(hit, "geoms", [hit]):
                if isinstance(g, LineString) and not g.is_empty and g.distance(c) < 0.05:
                    (ax, ay), (bx, by) = g.coords[0], g.coords[-1]
                    if (ax - c.x) * nx + (ay - c.y) * ny < 0:
                        (ax, ay), (bx, by) = (bx, by), (ax, ay)
                    if math.dist(pa[i], (bx, by)) + math.dist(pb[i], (ax, ay)) < math.dist(pa[i], (ax, ay)) + math.dist(pb[i], (bx, by)):
                        (ax, ay), (bx, by) = (bx, by), (ax, ay)
                    pa[i], pb[i], ok[i] = (ax, ay), (bx, by), True
                    break
    runs, cur, last = [], [], None
    for a, b, k in zip(pa, pb, ok):
        c = ((float(a[0]), float(a[1])), (float(b[0]), float(b[1])))
        if not k or (last is not None and max(math.dist(c[0], last[0]), math.dist(c[1], last[1])) > 1.0):
            if len(cur) >= 4:
                runs.append(cur)
            cur = [] if not k else [c]
        else:
            cur.append(c)
        last = c if k else None
    if len(cur) >= 4:
        runs.append(cur)
    return runs


STATS = dict(stray_pairs=0, pairs=0, tip_crossings_dropped=0)


def rail_branches_fixed(poly, lines, width, s):
    """Copy of satin._rail_branches (satin.py:424-439); passes the centre line's own extent to rail_crossings."""
    cells = satin.branch_cells(poly, [l for l, _a, _b in lines]) if len(lines) > 1 else [poly]
    result, total = [], 0
    for (pts, free_a, free_b), cell in zip(lines, cells):
        if cell is None:
            continue
        ext = width * 0.8
        core = (ext, ext + LineString(pts).length) if len(pts) >= 3 else None
        for cross in rail_crossings_fixed(cell, satin._extend(pts, ext, True, True), _core=core):
            top, sel = satin.finish_satin(cross, s, s.satin_line(width))
            total += len(cross)
            if len(top) >= 4:
                result.append({"centre": [tuple(p) for p in LineString(pts).coords], "top": top,
                               "crossings": sel, "free": (free_a, free_b)})
    return result


def use_railfix():
    inner = rail_branches_fixed

    def w(poly, lines, width, s):                 # keep the trace's logging
        out = inner(poly, lines, width, s)
        if T.STACK:
            T.STACK[-1]["rail"] = dict(lines_in=len(lines), branches_out=len(out))
            T.STACK[-1]["cell_lines"] = [[[round(float(x), 2), round(float(y), 2)] for x, y in l[0]] for l in lines]
        return out
    satin._rail_branches = w


# ------------------------------------------------------------------ tips
def use_tips(min_w=0.45):
    _finish = satin.finish_satin

    def finish(crossings, s, spacing):
        c = list(crossings)
        a = 0
        while a < len(c) - 4 and math.dist(c[a][0], c[a][1]) < min_w:
            a += 1
        b = len(c)
        while b > a + 4 and math.dist(c[b - 1][0], c[b - 1][1]) < min_w:
            b -= 1
        STATS["tip_crossings_dropped"] += len(c) - (b - a)
        return _finish(c[a:b], s, spacing)
    satin.finish_satin = finish


# ------------------------------------------------------------------ smalltext
def use_smalltext(run_max=0.7, dot_area=2.5):
    def classify(regions):
        """Copy of shapes.classify (shapes.py:208-227) with two changes: a 'small dot' must also be small in
        area, and the running-stitch limit is run_max instead of RUN_MAX_WIDTH (1.0)."""
        for r in regions:
            r.width = shapes.max_width(r.poly)
            rect = r.poly.minimum_rotated_rectangle
            xs, ys = rect.exterior.coords.xy
            sides = sorted(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))
            dot = sides[1] < 2.5 * max(sides[0], 0.1) and r.poly.area < dot_area
            if r.width < shapes.RUN_MAX_WIDTH and dot and r.width >= 0.6:
                r.kind = "fill"
                r.notes.append("small dot")
            elif r.width < run_max:
                r.kind = "run"
                r.notes.append(f"only {r.width:.1f}mm wide - sewn as running stitch")
            elif r.width <= shapes.SATIN_MAX_WIDTH:
                r.kind = "satin"
                r.angle = shapes.long_axis_angle(r.poly) + 90.0
            else:
                r.kind = "fill"
        return regions
    shapes.classify = classify
    # the build re-derives nothing from classify, but the project keeps kind per object; nothing else to patch


# ------------------------------------------------------------------ bigtext
def use_bigtext(limit=9.0):
    def unify(regions, s):
        """Copy of lettering.unify (lettering.py:87-105); a letter classed 'fill' only because it is wider than
        7 mm counts as satin when it is no wider than `limit` and split satin (or turning satin) takes it."""
        lines = lettering.text_lines(regions)
        for gi, line in enumerate(lines):
            def can(r):
                if r.kind == "satin":
                    return bool(stitches.satin_plan(r, s) or stitches.split_satin_plan(r, s))
                if r.kind == "fill" and shapes.SATIN_MAX_WIDTH < r.width <= limit:
                    return bool(stitches.satin_plan(r, s) or stitches.split_satin_plan(r, s))
                return False
            if all(can(r) for r in line):
                method = "satin"
                for r in line:
                    if r.kind != "satin":
                        r.kind = "satin"
                        r.angle = shapes.long_axis_angle(r.poly) + 90.0
            else:
                method = "fill"
                angle = lettering._best_angle([r.poly for r in line], s.fill_spacing)
                for r in line:
                    r.kind, r.angle = "fill", angle
            for r in line:
                r.text_line = gi
                r.notes.append(f"lettering line {gi + 1}: {method}")
        return lines
    lettering.unify = unify
    pipeline.lettering.unify = unify


# ------------------------------------------------------------------ stripe
def use_stripe(solidity=0.85):
    _plan = stitches.split_satin_plan

    def plan(region, s):
        if getattr(region, "_split", "unset") != "unset":
            return region._split
        poly = region.poly
        if 0.8 <= region.width <= stitches.SPLIT_SATIN_MAX and poly.area / max(poly.convex_hull.area, 1e-9) >= solidity:
            region._split = [(poly, region.angle)]
            STATS["one_piece"] = STATS.get("one_piece", 0) + 1
            return region._split
        return _plan(region, s)
    stitches.split_satin_plan = plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--only", default="tiger")
    a = ap.parse_args()
    for e in a.exp.split("+"):
        dict(railfix=use_railfix, tips=use_tips, smalltext=use_smalltext, bigtext=use_bigtext, stripe=use_stripe)[e]()
    out = ROOT / "out" / "h2h" / "x-bsatin" / ("exp_" + a.exp.replace("+", "_"))
    out.mkdir(parents=True, exist_ok=True)
    T.OUT = out
    _from = project.from_analysis
    plans = {}

    def keep_plan(an, img, charts=None):
        proj = _from(an, img, charts)
        plans["proj"] = proj
        plans["an_mach"] = an.mach
        return proj
    project.from_analysis = keep_plan
    _build = project.build

    def build(proj, cache=None, count_only=False):
        job = _build(proj, cache, count_only)
        plans["job"] = job
        return job
    project.build = build
    import common
    for case in common.cases(a.only, "theirs"):
        for k in STATS:
            STATS[k] = 0
        T.run(case)
        job, proj = plans["job"], plans["proj"]
        thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
        colours = [dict(rgb=[int(v) for v in rgb_], blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews])
                   for rgb_, sews in job.blocks]
        (out / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
        # the same files the head-to-head runner writes, so the lead's scorer can read the trial
        import pyembroidery as pe
        from digitizer import export
        sdir = ROOT / "out" / "h2h" / "x-bsatin" / "score" / ("theirs_" + a.exp.replace("+", "_"))
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
        pe.write(export.to_pattern(job), str(sdir / (case["name"] + ".dst")), export.file_settings("dst", plans["an_mach"], 3))
        (sdir / (case["name"] + "_meta.json")).write_text(json.dumps(dict(seconds=0, stats=job.stats)))
        L = np.concatenate([np.hypot(*np.diff(np.array(b), axis=0).T) for c in colours for b in c["blocks"] if len(b) > 1])
        print("   %s: stats %s | under 0.5 mm %.2f%% | over 7 mm %d | %s" % (case["name"], job.stats, 100 * float((L < 0.5).mean()), int((L > 7).sum()), dict(STATS)), flush=True)


if __name__ == "__main__":
    main()
