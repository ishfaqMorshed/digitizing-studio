#!/usr/bin/env python3
"""bsatin: why a barb of tiger o31 gets no stitches. Recomputes the rail path for one region with the
Digitizer's own functions (imported read-only) and prints what rail_crossings does in the cell nearest a point."""
import json, sys, math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
import numpy as np
import shapely
from shapely.geometry import Polygon, LineString, Point
from digitizer import satin, stitches

case, oid, px, py = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
r = next(r for r in t["regions"] if r["id"] == oid)
poly = Polygon(r["shell"], r.get("rings", [])).buffer(0)
width = r["width"]
s = stitches.Settings.build(t["settings"]["fabric"], False)
lines = satin.centre_lines(poly, width, keep_barbs=True)
lines = [l for l in lines if l[1] or l[2] or LineString(l[0]).length >= 0.6 * width] or lines
cells = satin.branch_cells(poly, [l for l, _a, _b in lines]) if len(lines) > 1 else [poly]
# the line whose free tip is nearest the given point
best = min(range(len(lines)), key=lambda i: min(math.dist(lines[i][0][0], (px, py)), math.dist(lines[i][0][-1], (px, py))))
pts, fa, fb = lines[best]
cell = cells[best]
print("region", oid, "width", width, "lines", len(lines), "chosen line", best, "len %.2f" % LineString(pts).length, "free", fa, fb,
      "cell area", None if cell is None else round(cell.area, 2))
spine = satin._extend(pts, width * 0.8, True, True)
line = LineString(spine)
print("spine length %.2f (centre %.2f + 2 x %.2f extension)" % (line.length, LineString(pts).length, width * 0.8))
ring = np.asarray(shapely.segmentize(cell.exterior, 0.1).coords)[:-1]
u = shapely.line_locate_point(line, shapely.points(ring))
i0, i1 = int(np.argmin(u)), int(np.argmax(u))
print("u range %.2f..%.2f ; end points of the two sides: i0 at (%.2f, %.2f) i1 at (%.2f, %.2f)" % (u[i0], u[i1], *ring[i0], *ring[i1]))
tip = pts[0] if math.dist(pts[0], (px, py)) < math.dist(pts[-1], (px, py)) else pts[-1]
print("barb tip of the centre line at (%.2f, %.2f); located at u=%.2f on the spine" % (tip[0], tip[1], line.project(Point(tip))))
runs = satin.rail_crossings(cell, spine)
print("runs:", [len(x) for x in runs])
for run in runs:
    a = np.array([c[0] for c in run]); b = np.array([c[1] for c in run])
    mid = (a + b) / 2
    print("   run from mid (%.2f, %.2f) to (%.2f, %.2f), stitch length %.2f..%.2f" % (*mid[0], *mid[-1], np.hypot(*(a - b).T).min(), np.hypot(*(a - b).T).max()))
# how many ring points share the top values of u (they all project past the end of the line)
print("ring points with u within 0.01 of max:", int((u > u[i1] - 0.01).sum()), "of", len(u), "; with u within 0.01 of min:", int((u < u[i0] + 0.01).sum()))
# the far point of the cell from the tip, to see where the cell reaches
d = np.hypot(*(ring - np.array(tip)).T)
print("cell reaches %.2f mm from the barb tip; cell bounds" % d.max(), [round(v, 2) for v in cell.bounds])
out = dict(cell=[list(map(float, p)) for p in ring], spine=[list(map(float, p)) for p in spine], i0=list(map(float, ring[i0])), i1=list(map(float, ring[i1])),
           runs=[[[list(c[0]), list(c[1])] for c in run] for run in runs])
(ROOT / "out/h2h/x-bsatin" / ("%s_%s_barb_debug.json" % (case, oid))).write_text(json.dumps(out))
