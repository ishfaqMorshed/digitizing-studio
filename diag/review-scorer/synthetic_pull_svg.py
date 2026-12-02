"""Reviewer: pull table bias measured through the REAL path: an SVG with bars of exact width, rasterised by
the frozen reader (bench_ref/digitize.py read_svg), satin stitches of exact length written here, read by
qa.pull_from_plan. Reading minus truth = the scorer's bias against the vector artwork."""
import math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
OUT = Path(__file__).resolve().parent
W = (0.5, 0.85, 1.1, 1.35, 1.75, 2.5, 3.7, 5.5)
def card(ang):
    """8 bars 26 mm long, centres 9 mm apart, all turned by ang about the card centre; frame marks fix the extent."""
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    rot = lambda x, y: (50 + (x - 50) * ca - (y - 50) * sa, 50 + (x - 50) * sa + (y - 50) * ca)
    paths, cols = [], []
    for i, w in enumerate(W):
        cy = 14 + 9.5 * i
        q = [rot(37, cy - w / 2), rot(63, cy - w / 2), rot(63, cy + w / 2), rot(37, cy + w / 2)]
        paths.append('<path d="M%s Z" fill="#c80000"/>' % " L".join("%.4f %.4f" % p for p in q))
        cols.append((w, rot(50, cy)))
    # four corner dots so the bounding box is exactly 0..100 at every angle
    for x, y in ((0, 0), (99, 0), (0, 99), (99, 99)):
        paths.append('<path d="M%d %d L%d %d L%d %d L%d %d Z" fill="#0000c8"/>' % (x, y, x + 1, y, x + 1, y + 1, x, y + 1))
    svg = '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">\n%s\n</svg>\n' % "\n".join(paths)
    p = OUT / ("syn_card_%d.svg" % ang)
    p.write_text(svg)
    return p, cols, (ca, sa)
def satin(c, d, n, length, stitch_len, pair=0.4):
    pts = []
    for i in range(int(length / (pair / 2)) + 1):
        pts.append(tuple(np.array(c) + np.array(d) * (-length / 2 + i * pair / 2) + np.array(n) * (1 if i % 2 == 0 else -1) * stitch_len / 2))
    return [list(map(float, p)) for p in pts]
print("reading minus truth, mm per side, by drawn width %s" % (W,))
allerr = []
for c_true in (0.0, 0.13, 0.25, 0.40):
    for ang in (0, 20, 45, 70, 90):
        svg, cols, (ca, sa) = card(ang)
        lab, pal, size = ref.read_svg(svg, 100, 100, set())
        k = [i for i, c in enumerate(pal) if c[0] > 150][0]
        off = 2.0                                   # read_svg pads 2 mm; the box starts at 0,0 in the SVG
        cells = []
        for w, (cx, cy) in cols:
            blk = satin((cx + off, cy + off), (ca, sa), (-sa, ca), 22, w + 2 * c_true)
            plan = qa.Plan([dict(rgb=pal[k], blocks=[blk])], np.zeros(2), pal)
            t = qa.pull_from_plan(lab, plan, P)
            got = [(x["n"], x.get("over_median"), x["drawn_mm"]) for x in t["bins"] if x["n"]]
            best = max(got) if got else None
            if best and best[1] is not None:
                cells.append("%+.2f" % (best[1] - c_true)); allerr.append(best[1] - c_true)
            else:
                cells.append(" none")
        print("  true %+.2f angle %2d: %s" % (c_true, ang, "  ".join(cells)))
a = np.array(allerr)
print("bias over %d readings: median %+.3f, mean %+.3f, range %+.2f to %+.2f mm per side" % (len(a), np.median(a), a.mean(), a.min(), a.max()))
