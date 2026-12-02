#!/usr/bin/env python3
"""vdigitizer hybrid (a): Studio's stitch stage fed with Digitizer's shapes. My own hand-over.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 .venv/bin/python diag/h2h/vdigitizer/hyb_a.py tiger,frog [--from base]

Input : out/h2h/x-vdigitizer/<from>/<case>_shapes.json  (Digitizer's shapes after its halo and background decisions and
        its lettering step, BEFORE satinize; written by vd.py from the untouched engine)
Step 1: the shapes are written as an SVG in millimetres, largest first, each grown 0.05 mm (Digitizer traces through pixel
        centres, half a 0.1 mm pixel inside the drawn edge), filled with Digitizer's artwork colour.
Step 2: Studio's unchanged digitize() stitches that SVG with the case's own machine / placement / fabric settings. No size
        is passed: the SVG is in mm, so nothing is rescaled.
Output: out/h2h/x-vdigitizer/s_on_d/  (Studio's own files + <case>_meta.json)
"""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common  # noqa: E402
import bench  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

MY = common.OUT / "x-vdigitizer"
src = "base"
if "--from" in sys.argv:
    src = sys.argv[sys.argv.index("--from") + 1]
out = MY / ("s_on_d" if src == "base" else "s_on_d_" + src)
out.mkdir(parents=True, exist_ok=True)
eng = bench.load_module(ROOT / "digitize.py", "digitize")


def polys(g):
    return [g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon"]


for name in sys.argv[1].split(","):
    case = common.cases(name)[0]
    S = json.loads((MY / src / (name + "_shapes.json")).read_text())
    regs = sorted(S["regions"], key=lambda r: -r["area"])
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">' % (S["w_mm"], S["h_mm"], S["w_mm"], S["h_mm"])]
    n = 0
    for r in regs:
        g = Polygon(r["shell"], r["holes"]).buffer(0.05, join_style=2)
        for p in polys(g):
            d = ""
            for ring in [p.exterior] + list(p.interiors):
                d += "M" + " L".join("%.3f %.3f" % (x, y) for x, y in list(ring.coords)[:-1]) + " Z "
            lines.append('<path d="%s" fill="#%02x%02x%02x" fill-rule="evenodd"/>' % (d.strip(), *r["rgb"]))
            n += 1
    lines.append("</svg>")
    svg = out / (name + "_digitizer_shapes.svg")
    svg.write_text("\n".join(lines) + "\n")
    args = dict(case["ours"])
    t0 = time.time()
    try:
        eng.digitize(str(svg), str(out / name), **args)
        st = bench.dst_stats(out / (name + ".dst"))
        sheet = json.loads((out / (name + "_worksheet.json")).read_text())
        meta = dict(seconds=round(time.time() - t0, 1), stats=st, shapes=n, notes=sheet.get("notes", []), warnings=sheet.get("warnings", []))
        print("%-10s Studio stitch stage on %d Digitizer shapes: %d stitches, %d trims, %d colour changes, %.1fs" % (
            name, n, st["stitches"], st["trims"], st["colour_changes"], time.time() - t0), flush=True)
    except BaseException as e:
        import traceback
        traceback.print_exc()
        meta = dict(error="%s: %s" % (type(e).__name__, e))
        print("%-10s ERROR %s" % (name, meta["error"]), flush=True)
    (out / (name + "_meta.json")).write_text(json.dumps(meta, indent=1))
