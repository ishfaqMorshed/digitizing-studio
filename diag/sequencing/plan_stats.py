import json, sys, math
import numpy as np
from pathlib import Path
d = Path(sys.argv[1])
cases = sys.argv[2].split(",") if len(sys.argv) > 2 else ["saints", "bull", "frog", "bull_cap"]
def dist(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])
for case in cases:
    data = json.loads((d / (case + "_stitches.json")).read_text())
    print("=== %s  passes=%d" % (case, len(data["colours"])))
    tot = 0
    for n, c in enumerate(data["colours"]):
        bl = c["blocks"]
        gaps = [dist(a[-1], b[0]) for a, b in zip(bl, bl[1:])]
        st = [len(b) for b in bl]
        g = np.array(gaps) if gaps else np.array([0.0])
        tot += len(bl)
        print("  pass %d %-10s rgb=%-16s blocks=%3d stitches=%6d  tiny(<30st)=%2d  gaps: n=%d <2mm=%d <5mm=%d <10mm=%d <15mm=%d  med=%.1f max=%.1f sum=%.0f" % (
            n, c["name"], tuple(c["rgb"]), len(bl), sum(st), sum(1 for s in st if s < 30), len(gaps),
            (g < 2).sum() if gaps else 0, (g < 5).sum() if gaps else 0, (g < 10).sum() if gaps else 0, (g < 15).sum() if gaps else 0,
            np.median(g), g.max(), g.sum()))
    print("  total blocks", tot)
