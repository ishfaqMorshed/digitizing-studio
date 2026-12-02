"""Per-letter table of Digitizer's lettering decisions: width, kind from classify, whether a satin plan
exists, the line's method. usage: <ED python> letters.py fqs [ymin ymax]  (mm in Digitizer's frame)"""
import sys
import bfront as bf
from digitizer import lettering, shapes, stitches

name = sys.argv[1]
ylo, yhi = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (-1e9, 1e9)
case = bf.case_by_name(name)
res = bf.front_end(case, upto="order")
regs, s = res["regions"], res["settings"]
before = {id(r): (r.kind, r.width) for r in regs}
cand = [r for r in regs if r.kind in ("satin", "fill") and lettering._letter_like(r)]
lines = lettering.text_lines(regs)
line_of = {id(r): i for i, ln in enumerate(lines) for r in ln}
plan = {}
for r in regs:
    if r.kind == "satin":
        plan[id(r)] = ("turning" if stitches.satin_plan(r, s) else ("split" if stitches.split_satin_plan(r, s) else "NONE"))
text = lettering.unify(regs, s)
print("%s: %d regions, %d text lines; RUN_MAX_WIDTH %.1f, SATIN_MAX_WIDTH %.1f; fabric %s" % (name, len(regs), len(text), shapes.RUN_MAX_WIDTH, shapes.SATIN_MAX_WIDTH, s.fabric))
for i, ln in enumerate(lines):
    hs = [r.poly.bounds[3] - r.poly.bounds[1] for r in ln]
    print("  line %d: %d letters, height %.1f-%.1f mm, widths %.2f-%.2f, method: %s" % (i + 1, len(ln), min(hs), max(hs), min(r.width for r in ln), max(r.width for r in ln),
          [n for n in ln[0].notes if n.startswith("lettering")]))
print("  %-3s %-7s %-7s %6s %6s %6s %5s %-8s %-6s %-7s %s" % ("#", "x", "y", "h", "w", "width", "asp", "classify", "line", "satin?", "final / notes"))
rows = sorted([r for r in regs if ylo <= r.poly.centroid.y <= yhi], key=lambda r: (round(r.poly.bounds[1] / 3), r.poly.bounds[0]))
for k, r in enumerate(rows):
    x0, y0, x1, y1 = r.poly.bounds
    rect = r.poly.minimum_rotated_rectangle
    xs, ys = rect.exterior.coords.xy
    import math
    sides = sorted(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))
    print("  %-3d %-7.1f %-7.1f %6.2f %6.2f %6.2f %5.1f %-8s %-6s %-7s %s %s" % (k, x0, y0, y1 - y0, x1 - x0, before[id(r)][1], sides[1] / max(sides[0], 0.1), before[id(r)][0],
          line_of.get(id(r), "-"), plan.get(id(r), "-"), r.kind, [n for n in r.notes if not n.startswith("lettering")]))
