#!/usr/bin/env python3
"""Run Digitizer (read-only import, exactly as h2h/run_theirs.py does) and dump what the plan alone does not show:
every object with its kind, and its stitching as the machine sews it, each stitch labelled
top / underlay / walk (hidden move) / link (plain join).  Run with Digitizer's own Python and -B:

    <ED>/.venv/bin/python -B diag/h2h/bseq/dump_theirs.py tiger monogram

Writes out/h2h/x-bseq/theirs_<case>_objects.json. Nothing is written into the Digitizer folder.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import prep, project, threads
from digitizer.pipeline import analyse
from shapely.geometry import Polygon

X = ROOT / "out" / "h2h" / "x-bseq"
X.mkdir(parents=True, exist_ok=True)
import os
SUFFIX = ""
if os.environ.get("BSEQ_L"):          # the outline-last test of exp_theirs.py, to label its stitches too
    from shapely.ops import unary_union
    from digitizer import shapes
    SUFFIX = "_L"
    _order = shapes.color_order

    def color_order(regions, n_colors):
        order = _order(regions, n_colors)
        for c in list(order[:-1]):
            regs = [r for r in regions if r.color == c]
            own = unary_union([r.poly for r in regs]).area
            shell_u = unary_union([Polygon(r.poly.exterior) for r in regs])
            others = unary_union([r.poly for r in regions if r.color != c])
            inside = others.intersection(shell_u).area / max(others.area, 1e-9)
            if own < 0.5 * shell_u.area and inside > 0.6 and order.index(c) == 0:
                order.remove(c)
                order.append(c)
        return order
    shapes.color_order = color_order


def run(case):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    charts = threads.Charts(X / "thread-charts")
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    cols = {c["id"]: c["rgb"] for c in proj["colors"]}
    objs = []
    for oid in proj["sequence"]:
        o = next(x for x in proj["objects"] if x["id"] == oid)
        info = job.objects.get(oid)
        if not info:
            continue
        poly = Polygon(o["shell"], o.get("holes", []))
        runs = []
        for (trim, pts, walks), kinds in zip(info.get("sewn", []), info.get("sewn_kinds", [])):
            lab = ["link"] * len(pts)
            for i0, i1, k in kinds:
                for i in range(i0 + 1, i1 + 1):
                    lab[i] = k
            for s0, e0 in walks:
                for i in range(s0 + 1, min(e0, len(pts) - 1) + 1):
                    lab[i] = "walk"
            runs.append(dict(trim=bool(trim), pts=[[round(float(x), 3), round(float(y), 3)] for x, y in pts], lab=lab))
        objs.append(dict(id=oid, kind=o["kind"], rgb=cols[o["color"]], text_line=o.get("text_line"), width=o.get("width"),
                         area=round(poly.area, 2), bounds=[round(v, 2) for v in poly.bounds], notes=o.get("notes", []),
                         after=info.get("after"), runs=runs))
    out = dict(case=case["name"], seconds=round(time.time() - t0, 1), stats=job.stats, order=[list(map(int, an.palette[c])) for c in an.order],
               dropped=an.dropped, simplified=getattr(an, "simplified", 0), text_lines=len(an.text), warnings=job.warnings, objects=objs,
               blocks=[[len(sw) for sw in sews] for _rgb, sews in job.blocks])
    (X / ("theirs_%s%s_objects.json" % (case["name"], SUFFIX))).write_text(json.dumps(out))
    kinds = {}
    for o in objs:
        kinds[o["kind"]] = kinds.get(o["kind"], 0) + 1
    print("%-10s %5.1fs trims %d objects %d %s dropped %d simplified %d text lines %d" % (
        case["name"], out["seconds"], job.stats["trims"], len(objs), kinds, out["dropped"], out["simplified"], out["text_lines"]), flush=True)


if __name__ == "__main__":
    for case in common.cases(",".join(sys.argv[1:]), "theirs"):
        run(case)
