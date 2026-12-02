#!/usr/bin/env python3
"""Write the Embroidery Digitizer's analysed shapes (before any stitches) as a plain SVG in mm, so the Studio
stitch stage can be run on them (checker's own version of the cross test).  <ED python> dump_svg.py <case> <out.svg>"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
from digitizer import prep
from digitizer.pipeline import analyse
case = common.cases(sys.argv[1])[0]
img = common.image_path(case)
rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
t = case["theirs"]
an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
rows = []
for c in an.order:                                   # the Digitizer's own colour order, first sewn first
    for r in an.regions:
        if r.color != c:
            continue
        polys = getattr(r.poly, "geoms", [r.poly])
        d = ""
        for p in polys:
            for ring in [p.exterior] + list(p.interiors):
                pts = list(ring.coords)
                d += "M " + " L ".join("%.3f %.3f" % (x, y) for x, y in pts[:-1]) + " Z "
        rows.append('<path fill="#%02x%02x%02x" fill-rule="evenodd" d="%s"/>' % (tuple(int(v) for v in an.palette[c]) + (d,)))
Path(sys.argv[2]).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">\n%s\n</svg>\n' % (
    an.w_mm, an.h_mm, an.w_mm, an.h_mm, "\n".join(rows)))
print(sys.argv[1], "regions", len(an.regions), "colours", len(an.order), "->", sys.argv[2])
