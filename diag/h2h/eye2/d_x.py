#!/usr/bin/env python3
"""Digitizer experiments WITHOUT touching its folder: the real package is imported read-only and single
functions are wrapped at run time (monkey-patch). Runs a case the way h2h/run_theirs.py does and writes the
result under out/h2h/x-eye2/<variant>/. Run with the Digitizer's Python and PYTHONDONTWRITEBYTECODE=1.

    <ED>/.venv/bin/python -B diag/h2h/eye2/d_x.py --variant d_fix --only thin_lines --fix dot,sliver,halo,rails

Fixes (each wraps one function of the real package):
  dot     shapes.classify: a "small dot" must be small (longest side of its bounding rectangle under 3 mm);
          a long thin shape 0.6-1.0 mm wide is a running-stitch line, as the rule one line below already says
  sliver  shapes.satinize: a shape that the cut-up leaves with no wide core and no stroke is kept as it was
          (today it is dropped without a warning)
  halo    shapes.drop_halos: an area in the background colour does not count as "another colour to hug"
          (thin lettering standing on enclosed background is not a colour fringe)
  rails   satin._rail_branches: a two-rail column whose stitches come out longer than the column is wide
          (over 1.5 x width + 0.3 mm, the limit the single-column path already uses) is refused
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import math
import pyembroidery as pe
from digitizer import export, prep, project, satin, shapes, stitches, threads
from digitizer.pipeline import analyse

STATE = {"background": None, "log": []}


def install(fixes):
    if "halo" in fixes or "dot" in fixes:
        q0 = prep.quantize

        def quantize(*a, **k):
            labels, palette, background = q0(*a, **k)
            STATE["background"] = background
            return labels, palette, background
        prep.quantize = quantize
    if "dot" in fixes:
        c0 = shapes.classify

        def classify(regions):
            c0(regions)
            for r in regions:
                if r.kind == "fill" and "small dot" in r.notes:
                    rect = r.poly.minimum_rotated_rectangle
                    xs, ys = rect.exterior.coords.xy
                    long_side = max(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))
                    if long_side > 3.0:
                        r.kind = "run"
                        r.notes.remove("small dot")
                        r.notes.append(f"only {r.width:.1f}mm wide - sewn as running stitch")
                        STATE["log"].append("dot->run: %.1f mm long, %.2f mm wide" % (long_side, r.width))
            return regions
        shapes.classify = classify
    if "halo" in fixes:
        h0 = shapes.drop_halos

        def drop_halos(regions):
            bg = STATE["background"]
            real = [r for r in regions if r.color != bg]
            kept, removed = h0(real)
            if "counter" in FIXES:
                # a small shape that lies INSIDE a hole of another shape is a counter (the hole of an R, an A,
                # an O filled with the colour behind the letter), not a fringe along its outside: keep it
                from shapely.geometry import Polygon
                back = []
                for r in real:
                    if any(r is k for k in kept):
                        continue
                    pt = r.poly.representative_point()
                    if any(o is not r and o.color != r.color and any(Polygon(h).contains(pt) for h in o.poly.interiors) for o in real):
                        back.append(r)
                kept += back
                removed -= len(back)
                STATE["log"].append("counter: %d small shapes inside a letter's hole kept (were removed as halos)" % len(back))
            STATE["log"].append("halo: %d removed (background-coloured neighbours not counted)" % removed)
            return kept + [r for r in regions if r.color == bg], removed
        shapes.drop_halos = drop_halos
    if "sliver" in fixes:
        s0 = shapes.satinize

        def satinize(regions):
            out = s0(regions)
            for r in regions:
                if any(o is r for o in out):
                    continue
                got = sum(o.poly.intersection(r.poly).area for o in out if o.color == r.color and o.poly.intersects(r.poly))
                if got < 0.5 * r.poly.area:
                    if r.width < shapes.RUN_MAX_WIDTH:
                        r.kind = "run"
                    out.append(r)
                    STATE["log"].append("sliver: kept a %.0f mm2 shape %.2f mm wide that satinize dropped (as %s)" % (r.poly.area, r.width, r.kind))
            return out
        shapes.satinize = satinize
    if "turn" in fixes:
        f0 = stitches.fill_paths

        def fill_paths(poly, angle, spacing, step, max_join=None, split=None, pull=0.0):
            """Row turns without the tiny stitch: where one row ends and the next begins less than 0.35 mm
            away, running back the other way, the two needle points become one, half-way (as the Studio's
            tatami does: the two passes share their end point)."""
            out = []
            for path in f0(poly, angle, spacing, step, max_join, split, pull):
                if len(path) < 4 or not step:
                    out.append(path)
                    continue
                q = [path[0]]
                i = 1
                n = len(path)
                while i < n:
                    a, b = path[i - 1], path[i]
                    if 1 <= i - 1 and i + 1 < n and math.dist(a, b) < 0.35:
                        p0, p3 = q[-2] if len(q) >= 2 else None, path[i + 1]
                        if p0 is not None:
                            v1 = (a[0] - p0[0], a[1] - p0[1])
                            v2 = (p3[0] - b[0], p3[1] - b[1])
                            l1, l2 = math.hypot(*v1), math.hypot(*v2)
                            if l1 >= 0.6 and l2 >= 0.6 and (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2) < -0.9:
                                q[-1] = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                                STATE["turns"] = STATE.get("turns", 0) + 1
                                i += 1
                                continue
                    q.append(b)
                    i += 1
                out.append(q)
            return out
        stitches.fill_paths = fill_paths
    if "rails" in fixes:
        r0 = satin._rail_branches

        def _rail_branches(poly, lines, width, s):
            res = r0(poly, lines, width, s)
            lim = min(s.satin_split + 1, width * 1.5 + 0.3)
            good = []
            for br in res:
                top = br["top"]
                L = sorted(math.dist(a, b) for a, b in zip(top, top[1:]))
                if L and L[int(0.9 * (len(L) - 1))] > lim:
                    STATE["log"].append("rails: refused a column with 90%% of its stitches up to %.1f mm (limit %.1f, width %.1f)" % (L[int(0.9 * (len(L) - 1))], lim, width))
                    continue
                good.append(br)
            return good
        satin._rail_branches = _rail_branches


FIXES = set()


def novoid(proj, max_width=4.5):
    """A fill is not cut away under narrow satin / run shapes (lettering, keylines) that are sewn later on top
    of it: the hole in the fill is closed when at least 80 % of it is covered by such shapes (their own holes,
    the letter counters, count as covered: the fill then shows through them)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    objs = proj["objects"]
    pos = {o["id"]: i for i, o in enumerate(objs)}
    tops = []
    for o in objs:
        if o["kind"] in ("satin", "run") and o.get("width", 99) <= max_width and len(o.get("shell", [])) >= 3:
            tops.append((pos[o["id"]], o["color"], Polygon(o["shell"]).buffer(0)))
    for o in objs:
        if o["kind"] != "fill" or not o.get("holes"):
            continue
        keep, closed = [], 0
        for h in o["holes"]:
            hp = Polygon(h).buffer(0)
            cover = [g for i, c, g in tops if i > pos[o["id"]] and c != o["color"] and g.intersects(hp)]
            if cover and unary_union(cover).intersection(hp).area >= 0.8 * hp.area:
                closed += 1
            else:
                keep.append(h)
        if closed:
            o["holes"] = keep
            STATE["log"].append("novoid: fill %s keeps stitching under %d later satin shapes" % (o["id"], closed))


def run(case, out, charts):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, charts)
    if "novoid" in FIXES:
        novoid(proj)
    job = project.build(proj, project.Cache())
    secs = round(time.time() - t0, 1)
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        name = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=name,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out / (case["name"] + ".dst")), export.file_settings("dst", an.mach, 3))
    kinds = {}
    for o in proj["objects"]:
        k = kinds.setdefault(o["kind"], dict(objects=0, stitches=0))
        k["objects"] += 1
        k["stitches"] += int(job.objects.get(o["id"], {}).get("stitches", 0))
    meta = dict(seconds=secs, stats=job.stats, warnings=job.warnings, kinds=kinds, log=STATE["log"])
    (out / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--only", required=True)
    ap.add_argument("--fix", default="")
    a = ap.parse_args()
    out = common.OUT / "x-eye2" / a.variant
    out.mkdir(parents=True, exist_ok=True)
    FIXES.update(f for f in a.fix.split(",") if f)
    install(FIXES)
    charts = threads.Charts(out / "thread-charts")
    for case in common.cases(a.only, "theirs"):
        STATE["log"] = []
        m = run(case, out, charts)
        st = m["stats"]
        print("%-12s %6d stitches %4d trims  %5.1fs  kinds %s" % (case["name"], st["stitches"], st["trims"], m["seconds"], {k: v["objects"] for k, v in m["kinds"].items()}))
        for line in m["log"]:
            print("     ", line)
        if STATE.get("turns"):
            print("      turn: %d row turns sewn without the tiny stitch" % STATE["turns"])
            STATE["turns"] = 0
        print("      warnings:", m["warnings"])


if __name__ == "__main__":
    main()
