#!/usr/bin/env python3
"""bsatin: line drawing of the Digitizer's stitches for one or more regions (from trace_satin.py output),
so the structure can be read: outline grey, cells blue, centre lines green, underlay orange, top stitches
black with red needle points. Not a thread simulation.

    plot_region.py tiger --ids o34 [--ppm 50] [--box x0,y0,x1,y1] [--name tag] [--no-under]
Writes out/h2h/x-bsatin/<case>__<name>.png
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--ids", default="")
    ap.add_argument("--box", default="")
    ap.add_argument("--ppm", type=float, default=50.0)
    ap.add_argument("--name", default="")
    ap.add_argument("--no-under", action="store_true")
    ap.add_argument("--no-cells", action="store_true")
    ap.add_argument("--dots", type=float, default=1.6)
    ap.add_argument("--dir", default="")
    a = ap.parse_args()
    t = json.loads((ROOT / "out/h2h/x-bsatin" / a.dir / (a.case + "_trace.json")).read_text())
    ids = [x for x in a.ids.split(",") if x]
    regs = [r for r in t["regions"] if r["id"] in ids] if ids else []
    if a.box:
        x0, y0, x1, y1 = [float(v) for v in a.box.split(",")]
        if not ids:
            regs = [r for r in t["regions"] if not (r["bounds"][2] < x0 or r["bounds"][0] > x1 or r["bounds"][3] < y0 or r["bounds"][1] > y1)]
    else:
        x0 = min(r["bounds"][0] for r in regs) - 1
        y0 = min(r["bounds"][1] for r in regs) - 1
        x1 = max(r["bounds"][2] for r in regs) + 1
        y1 = max(r["bounds"][3] for r in regs) + 1
    k = min(a.ppm, 1900.0 / max(x1 - x0, y1 - y0))
    W, H = int((x1 - x0) * k) + 1, int((y1 - y0) * k) + 1
    im = Image.new("RGB", (W, H + 30), "white")
    d = ImageDraw.Draw(im)
    P = lambda p: ((p[0] - x0) * k, (p[1] - y0) * k + 30)
    for r in regs:
        d.line([P(p) for p in r["shell"]], fill=(170, 170, 170), width=2)
        for h in r.get("rings", []):
            d.line([P(p) for p in h], fill=(170, 170, 170), width=2)
    for r in regs:
        sp = r.get("satin_paths") or {}
        if not a.no_cells and r.get("path", "").startswith("turning"):
            for c in sp.get("cells") or []:
                if c:
                    d.line([P(p) for p in c], fill=(120, 170, 255), width=1)
        for kind, p in r["paths"]:
            if kind == "underlay" and not a.no_under and len(p) > 1:
                d.line([P(q) for q in p], fill=(255, 150, 30), width=1)
        for kind, p in r["paths"]:
            if kind == "top" and len(p) > 1:
                d.line([P(q) for q in p], fill=(0, 0, 0), width=1)
                rr = a.dots
                for q in p:
                    x, y = P(q)
                    d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(220, 0, 0))
        for b in r.get("branches") or []:
            if len(b.get("centre", [])) > 1:
                d.line([P(q) for q in b["centre"]], fill=(0, 160, 60), width=2)
    # 5 mm scale bar
    d.line([(10, 20), (10 + 5 * k, 20)], fill=(0, 0, 0), width=3)
    d.text((16 + 5 * k, 6), "5 mm   %s %s  (%.0f px/mm)" % (a.case, ",".join(r["id"] + ":" + r.get("path", "") for r in regs[:6]), k),
           fill=(0, 0, 0), font=ImageFont.load_default(size=16))
    name = a.name or ("_".join(ids) if ids else "box")
    out = ROOT / "out/h2h/x-bsatin" / ("%s__%s.png" % (a.case, name))
    im.save(out)
    print(out, im.size)


if __name__ == "__main__":
    main()
