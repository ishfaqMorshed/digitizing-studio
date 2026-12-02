#!/usr/bin/env python3
"""Experiments on Digitizer WITHOUT touching its folder: the real package is imported read-only and single functions
are replaced in memory. Run with Digitizer's Python and -B:

    <ED>/.venv/bin/python -B diag/h2h/bseq/exp_theirs.py <variant> case [case ...]

Variants (letters, any combination; "base" = unchanged, to prove the harness repeats the lead's result):
  L  outline last   shapes.color_order: a colour that was put FIRST only because its outline encloses the others
                    (line work round everything: its own area is under half of what its outer outlines enclose)
                    is moved to the END, so the outline is sewn on top of the fill edges
  Z  no double needle points  pipeline.sequence_items output: a point that repeats the one before it (a join where
                    the next path starts exactly where the last ended) is dropped before the lock stitches go on
Writes out/h2h/x-bseq/theirs_<variant>/<case>_stitches.json, .dst, _meta.json (same form as h2h/run_theirs.py).
"""
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import pyembroidery as pe
from shapely.geometry import Polygon
from shapely.ops import unary_union
from digitizer import export, pipeline, prep, project, shapes, stitches, threads
from digitizer.pipeline import analyse

variant = sys.argv[1]
OUT = ROOT / "out" / "h2h" / "x-bseq" / ("theirs_" + variant)
OUT.mkdir(parents=True, exist_ok=True)
LOG = {}

if "L" in variant:
    _order = shapes.color_order

    def color_order(regions, n_colors):
        order = _order(regions, n_colors)
        moved = []
        for c in list(order[:-1]):
            regs = [r for r in regions if r.color == c]
            own = unary_union([r.poly for r in regs]).area
            shell = unary_union([Polygon(r.poly.exterior) for r in regs]).area
            others = unary_union([r.poly for r in regions if r.color != c])
            inside = others.intersection(unary_union([Polygon(r.poly.exterior) for r in regs])).area / max(others.area, 1e-9)
            if own < 0.5 * shell and inside > 0.6 and order.index(c) == 0:
                order.remove(c)
                order.append(c)
                moved.append(c)
        LOG["moved_last"] = moved
        return order
    shapes.color_order = color_order

if "Z" in variant:
    _lock = stitches.lock

    def lock(path, tie_in=True, tie_off=True, length=0.5):
        out = [path[0]]
        for p in path[1:]:
            if math.dist(out[-1], p) >= 0.05:
                out.append(p)
        LOG["dropped_points"] = LOG.get("dropped_points", 0) + len(path) - len(out)
        return _lock(out if len(out) > 1 else list(path), tie_in, tie_off, length)
    stitches.lock = lock


def run(case):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    LOG.clear()
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, threads.Charts(OUT / "thread-charts"))
    job = project.build(proj, project.Cache())
    secs = round(time.time() - t0, 1)
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        name = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=name,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (OUT / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(OUT / (case["name"] + ".dst")), export.file_settings("dst", an.mach, 3))
    (OUT / (case["name"] + "_meta.json")).write_text(json.dumps(dict(seconds=secs, stats=job.stats, log={k: (v if not isinstance(v, list) else [int(x) for x in v]) for k, v in LOG.items()},
                                                                      order=[c["name"] for c in colours]), indent=1))
    ref = ROOT / "out" / "h2h" / "theirs" / (case["name"] + "_stitches.json")
    same = None
    if ref.exists():
        a = [c["blocks"] for c in json.loads(ref.read_text())["colours"]]
        same = a == [c["blocks"] for c in colours]
    print("%-10s %5.1fs stitches %d trims %d colours %s  same plan as the lead's: %s  %s" % (
        case["name"], secs, job.stats["stitches"], job.stats["trims"], [c["name"].split(" ", 2)[-1] for c in colours], same, dict(LOG)), flush=True)


if __name__ == "__main__":
    for case in common.cases(",".join(sys.argv[2:]), "theirs"):
        run(case)
