#!/usr/bin/env python3
"""Border-first underlay, as the hand digitizer's file in "T4 Plant Hire Video.mp4" lays it (owner's video, 2 Dec 2026):
every object starts with a running stitch just inside its own outline, then its tatami or zig-zag underlay, then the top
stitches. The outline run holds the fabric where the edge will be, so the top stitches land on the shape.

    .venv/bin/python diag/h2h/lead/make_underlay.py <source digitize.py> <target digitize.py>

  1. Fills: an edge run round the outline AND every hole of 1 mm2 or more, for every fill of EDGE_RUN_MIN or more
     (was: outline only, fills over 40 mm2 only).
  2. Satin columns EDGE_WALK_MIN wide or wider: an edge walk along both sides before the zig-zag underlay (was: zig-zag
     only). Narrower columns keep their centre run or zig-zag.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''UNDERLAY_SPACING, UNDERLAY_STITCH = 1.9, 3.5''', '''UNDERLAY_SPACING, UNDERLAY_STITCH = 1.9, 3.5
EDGE_RUN_MIN = 6.0      # mm2: every fill this big or bigger starts with a run just inside its outline and round its holes
EDGE_RUN_INSET = 0.5    # mm inside the drawn edge (the top stitches and their pull compensation cover it)
EDGE_RUN_STITCH = 2.0   # mm, so the run follows the curves of a small shape
EDGE_WALK_MIN = 3.0     # mm: a satin column this wide or wider gets an edge walk along both sides before its zig-zag
EDGE_WALK_INSET = 0.4   # mm inside each edge of the column''')

# ------------------------------------------------------------------ 1. fills
rep('''        elif p.area > 40:                                   # edge-run underlay
            inner = polys_of(p.buffer(-0.5))
            if inner:
                seq.append([run_points(list(max(inner, key=lambda g: g.area).exterior.coords), 2.5)])''',
    '''        elif p.area >= EDGE_RUN_MIN:                        # edge-run underlay round the outline and every hole
            for q in sorted(polys_of(p.buffer(-EDGE_RUN_INSET)), key=lambda g: -g.area):
                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area >= 1.0]:
                    seq.append([run_points(list(ring.coords), EDGE_RUN_STITCH)])''')

# ------------------------------------------------------------------ 2. satin columns
rep('''def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,''',
    '''def edge_walk(a, inset=EDGE_WALK_INSET):
    """Underlay of a wide satin column: a run along one edge, EDGE_WALK_INSET inside it, from the start of centre line
    a (rows x, y, half-width in mm) to its end, then along the other edge back to the start."""
    a = np.asarray(a, float)
    if len(a) < 2:
        return []
    r = resample(a, 0.2)
    t = np.gradient(r[:, :2], axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    off = np.maximum(r[:, 2] - inset, 0.2)[:, None]
    left, right = r[:, :2] + nrm * off, r[:, :2] - nrm * off
    return run_points(left, 2.0) + run_points(right[::-1], 2.0)


def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,''')
rep('''        if 2 * float(np.median(a[:, 2])) > 1.6:
            return run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6)     # zigzag underlay
        return run_points(a, 2.0)                                           # centre-run underlay''',
    '''        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return edge_walk(a) + satin_along(a, 3.0, 0, 0.6)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6)     # zigzag underlay
        return run_points(a, 2.0)                                           # centre-run underlay''')
rep('''        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6)     # zigzag''',
    '''        if 2 * float(np.median(seg[:, 2])) >= EDGE_WALK_MIN:                 # edge walk, then zig-zag
            return edge_walk(seg) + satin_along(seg, 3.0, 0, 0.6)
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6)     # zigzag''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
