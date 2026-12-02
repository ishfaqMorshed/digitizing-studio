"""Blob satin audit: stitched row widths per blob.  python diag/p1/blob_rows.py <engine> <case> [...]"""
import sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, CASES, ROOT

eng = load(sys.argv[1])
orig = eng.blob_satin
log = []
def blob(poly, fab, *a, **kw):
    res = orig(poly, fab, *a, **kw)
    if res:
        pts = np.array(res[0]); step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
        rows = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
        top = pts[len(pts) - rows:]
        L = np.hypot(*np.diff(top, axis=0).T)
        core = a[0] if a else kw.get("core")
        log.append((poly.area, core.area if core is not None else float("nan"), len(L), float(np.median(L)), float(L.min()), int((L < 0.5).sum()), int((L < 1.0).sum()), poly.centroid.coords[0]))
    return res
eng.blob_satin = blob
for case in sys.argv[2:]:
    log.clear()
    with tempfile.TemporaryDirectory() as tmp:
        eng.digitize(str(ROOT / CASES[case]["image"]), str(Path(tmp) / case), **CASES[case]["args"])
    L = np.array([r[:7] for r in log])
    print("%s %s: %d blob satins, %d top stitches, %d under 0.5 mm, %d under 1.0 mm; blobs whose MEDIAN stitch is under 0.5: %d, under 1.0: %d"
          % (sys.argv[1], case, len(L), L[:, 2].sum(), L[:, 5].sum(), L[:, 6].sum(), (L[:, 3] < 0.5).sum(), (L[:, 3] < 1.0).sum()))
    for r in sorted(log, key=lambda r: -r[5])[:8]:
        print("    grown %.2f mm2 (drawn %.2f)  stitches %3d  median %.2f  min %.2f  under 0.5: %d  at (%.1f, %.1f)" % (r[0], r[1], r[2], r[3], r[4], r[5], *r[7]))
