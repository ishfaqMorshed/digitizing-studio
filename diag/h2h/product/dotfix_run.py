#!/usr/bin/env python3
"""Test of a fix for the vanishing thin keyline (bull's outer red band), in memory only.

Cause found (diag/h2h/product/bull_band_debug.py): shapes.classify() calls a shape under 1 mm wide a
"small dot" (a little fill) when its bounding rectangle is roughly square - true for a full stop, but
also for a thin ring drawn round a whole design. shapes.satinize() then takes that "fill", finds no part
of it 1 mm wide, and - because the shape has no wide core - appends nothing: the shape is gone, with no
warning. Patch tried here: a "small dot" must also be small (under 4 mm2); a bigger thin shape follows the
engine's normal rule for its width (running stitch under 1 mm).

    <ED>/.venv/bin/python diag/h2h/product/dotfix_run.py bull            (customer's image -> out/h2h/x-product/dotfix)
    <ED>/.venv/bin/python diag/h2h/product/dotfix_run.py --flat bull     (Studio's flat picture -> .../hybrid_dotfix)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import run_theirs  # noqa: E402
from digitizer import shapes, threads  # noqa: E402

_classify = shapes.classify
FIXED = []


def classify_fixed(regions):
    _classify(regions)
    for r in regions:
        if r.kind == "fill" and "small dot" in r.notes and r.poly.area >= 4.0:
            r.kind = "run"
            r.notes.remove("small dot")
            r.notes.append(f"only {r.width:.1f}mm wide - sewn as running stitch")
            FIXED.append((round(r.poly.area, 1), round(r.width, 2)))
    return regions


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flat = "--flat" in sys.argv
    out = ROOT / "out" / "h2h" / "x-product" / ("hybrid_dotfix" if flat else "dotfix")
    info = json.loads((ROOT / "out" / "h2h" / "x-product" / "hybrid" / "flat_info.json").read_text()) if flat else {}
    charts = threads.Charts(ROOT / "out" / "h2h" / "x-product" / "charts-empty")
    shapes.classify = classify_fixed
    try:
        for case in common.cases(",".join(args), "theirs"):
            FIXED.clear()
            c = json.loads(json.dumps(case))
            if flat:
                c["image"] = "out/h2h/x-product/hybrid/%s_flat.png" % case["name"]
                c["theirs"]["max_colors"] = min(15, max(8, len(info[case["name"]]["colours"])))
            m = run_theirs.run(c, out, charts)
            st = m["stats"]
            print("%-10s %s: %d stitches, %d trims, %d colours, kinds %s | thin shapes rescued (area mm2, width mm): %s" % (
                case["name"], "flat" if flat else "image", st["stitches"], st["trims"], st["colors"],
                {k: v["objects"] for k, v in m["kinds"].items()}, FIXED), flush=True)
    finally:
        shapes.classify = _classify


if __name__ == "__main__":
    main()
