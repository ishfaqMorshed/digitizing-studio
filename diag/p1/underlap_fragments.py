"""Grown polygons that contain none of the drawn shape (pure under-lap, cut off from their piece).
    python diag/p1/underlap_fragments.py <engine> [case ...]"""
import sys, tempfile
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, CASES, ROOT

eng = load(sys.argv[1])
orig = eng.stitch_solid
rows = []
def ss(c, later, fab, angle, ker):
    blocks, kind = orig(c, later, fab, angle, ker)
    m, sl = c["m"], c["sl"]; off = (sl[0].start, sl[1].start)
    grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
    drawn = eng.mask_to_polys(m, off)
    for poly in eng.mask_to_polys(grown, off):
        if poly.area >= 0.25 and not any(q.intersects(poly) for q in drawn):
            b = eng.blob_satin(poly, fab) if c["area"] < 120 else None
            n = sum(len(x) for x in (b or eng.tatami(poly, angle, fab)))
            rows.append((poly.area, "blob" if b else "tatami", n, poly.centroid.coords[0], c["area"]))
    return blocks, kind
eng.stitch_solid = ss
for case in sys.argv[2:] or list(CASES):
    rows.clear()
    with tempfile.TemporaryDirectory() as tmp:
        eng.digitize(str(ROOT / CASES[case]["image"]), str(Path(tmp) / case), **CASES[case]["args"])
    print("%s %s: %d pure under-lap fragments, %.1f mm2, %d stitches" % (sys.argv[1], case, len(rows), sum(r[0] for r in rows), sum(r[2] for r in rows)))
    for r in rows:
        print("    %.2f mm2 %-6s %3d stitches at (%.1f, %.1f), piece area %.1f" % (r[0], r[1], r[2], *r[3], r[4]))
