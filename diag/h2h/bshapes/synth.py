"""bshapes scratch: synthetic checks of Digitizer's real functions (imported read-only).
 1. prep.majority_filter: how thin a line survives.
 2. shapes._smooth_ring (+ _to_mm, simplify): what happens to corners, spikes and small dots, for clean art
    (smooth 0.2 mm) and for low-resolution art (smooth 0.45 and 0.8 mm)."""
import math
import sys
sys.dont_write_bytecode = True
import bfront as bf
import cv2
import numpy as np
from shapely.geometry import Point, Polygon

prep, shapes = bf.prep, bf.shapes

print("1. majority_filter (sigma 1.6 px = 0.16 mm): does a straight line of this width survive?")
for neighbours in ("same colour both sides", "two different colours"):
    out = []
    for w in (1, 2, 3, 4):
        lab = np.zeros((60, 120), np.int32)
        if neighbours.startswith("two"):
            lab[30:] = 2
        lab[30 - w // 2:30 - w // 2 + w] = 1
        f = prep.majority_filter(lab, 3)
        cols = (f == 1).any(axis=0)[20:100]
        out.append("%.1f mm: %s" % (w / 10, "kept (%.1f mm wide)" % ((f == 1)[:, 60].sum() / 10) if cols.all() else ("broken" if cols.any() else "erased")))
    print("   %-24s %s" % (neighbours, " | ".join(out)))


def trace_mask(mask, smooth, src_px=0.1):
    cnts, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cnts, key=len)
    return Polygon(shapes._to_mm(shapes._smooth_ring(c, smooth, src_px))).buffer(0).simplify(0.03, preserve_topology=True)


def raster(poly, size_mm=14, ss=8):
    """Unbiased mask at 10 px/mm: drawn 8x finer, a pixel is 'in' when at least half of it is covered
    (what area-resampling an anti-aliased image and taking the nearest colour does)."""
    n = size_mm * 10 * ss
    m = np.zeros((n, n), np.uint8)
    cv2.fillPoly(m, [np.round(np.asarray(poly.exterior.coords) * 10 * ss - 0.5).astype(np.int32)], 1)
    cov = m.reshape(size_mm * 10, ss, size_mm * 10, ss).mean(axis=(1, 3))
    return (cov >= 0.5).astype(np.uint8)


print("2. _smooth_ring on drawn shapes (10 px/mm). 'cut' = how far the traced outline stays away from the true corner point.")
print("   %-34s %10s %10s %10s" % ("shape", "smooth 0.2", "0.45", "0.8"))
tests = []
sq = Polygon([(3, 3), (10, 3), (10, 10), (3, 10)])
tests.append(("square 7 mm: 90 deg corner", sq, (3, 3)))
for deg in (60, 30, 15):
    L = 8.0
    h = L * math.tan(math.radians(deg / 2))
    tri = Polygon([(2, 7), (2 + L, 7 - h), (2 + L, 7 + h)])
    tests.append(("spike, tip angle %d deg" % deg, tri, (2, 7)))
oct_ = Polygon([(7 + 4 * math.cos(math.radians(a)), 7 + 4 * math.sin(math.radians(a))) for a in range(0, 360, 45)])
tests.append(("octagon: 135 deg corner (45 turn)", oct_, (11, 7)))
hexd = Polygon([(7 + 4 * math.cos(math.radians(a)), 7 + 4 * math.sin(math.radians(a))) for a in range(0, 360, 30)])
tests.append(("12-gon: 150 deg corner (30 turn)", hexd, (11, 7)))
for name, poly, corner in tests:
    row = []
    for sm in (0.2, 0.45, 0.8):
        t = trace_mask(raster(poly), sm, sm / 0.9)
        row.append("%.2f mm" % t.exterior.distance(Point(corner)))
    print("   %-34s %10s %10s %10s" % (name, *row))
print("   small round dots: traced area as a share of the drawn area (and the half-pixel shrink alone)")
for d in (0.8, 1.2, 2.0, 4.0):
    disc = Point(7, 7).buffer(d / 2, 64)
    row = []
    for sm in (0.2, 0.45, 0.8):
        t = trace_mask(raster(disc), sm, sm / 0.9)
        row.append("%3.0f%%" % (100 * t.area / disc.area))
    print("   %-34s %10s %10s %10s   (shrink by 0.05 mm alone: %.0f%%)" % ("dot %.1f mm across" % d, *row, 100 * (d / 2 - 0.05) ** 2 / (d / 2) ** 2))
print("   straight stroke: traced width for a drawn width (max inscribed circle, as classify measures it)")
for w in (0.6, 0.8, 1.0, 1.2, 1.5):
    bar = Polygon([(2, 7 - w / 2), (12, 7 - w / 2), (12, 7 + w / 2), (2, 7 + w / 2)])
    row = []
    for sm in (0.2, 0.45, 0.8):
        t = trace_mask(raster(bar), sm, sm / 0.9)
        row.append("%.2f mm" % shapes.max_width(t))
    print("   %-34s %10s %10s %10s" % ("stroke drawn %.1f mm wide" % w, *row))

print("3. the same shapes through majority_filter first (as quantize does), then traced at smooth 0.2 mm")
print("   %-34s %14s %14s" % ("shape", "trace only", "vote + trace"))
for name, poly, corner in tests:
    m = raster(poly)
    a = trace_mask(m, 0.2).exterior.distance(Point(corner))
    mv = prep.majority_filter(m.astype(np.int32), 2)
    b = trace_mask(mv, 0.2).exterior.distance(Point(corner))
    print("   %-34s %11.2f mm %11.2f mm" % (name, a, b))
for d in (0.8, 1.2, 2.0):
    disc = Point(7, 7).buffer(d / 2, 64)
    m = raster(disc)
    mv = prep.majority_filter(m.astype(np.int32), 2)
    a = trace_mask(m, 0.2).area / disc.area
    b = trace_mask(mv, 0.2).area / disc.area if mv.any() else 0.0
    print("   %-34s %13.0f%% %13.0f%%" % ("dot %.1f mm across (area kept)" % d, 100 * a, 100 * b))
for w in (0.3, 0.4, 0.6, 1.0):
    bar = Polygon([(2, 7 - w / 2), (12, 7 - w / 2), (12, 7 + w / 2), (2, 7 + w / 2)])
    m = raster(bar)
    mv = prep.majority_filter(m.astype(np.int32), 2)
    t = trace_mask(mv, 0.2) if mv.any() else None
    print("   %-34s %14s %11s" % ("stroke drawn %.1f mm: length kept" % w, "%.1f of 10 mm" % (trace_mask(m, 0.2).bounds[2] - trace_mask(m, 0.2).bounds[0]),
                                  ("%.1f of 10 mm" % (t.bounds[2] - t.bounds[0])) if t is not None else "erased"))
