#!/usr/bin/env python3
"""A line that runs out to a point is stitched to a point (8 Dec 2026). Applies to an engine that has make_across.py.

    .venv/bin/python diag/h2h/lead/make_tips.py <source digitize.py> <target digitize.py>

A satin line is never stitched narrower than MIN_OUTLINE (1.1 mm). That is right for an even line, but it also held a
tapering end at 1.1 mm all the way to its tip: a swoosh's tail, a hair spike or a whisker ended as a blunt bar, a third
of its length wider than drawn. A digitizer runs a tapering column out to a point: the stitches get shorter with the
shape (Wilcom and Hatch do this in every column tool; the trade guides put the narrowest satin at 0.8 to 1.0 mm for a
whole line and accept the last few shorter stitches of a point).

tip_floor(): at a FREE end of a line, the stretch from the tip inwards over which the drawn width keeps growing and is
still under the minimum is a taper. There the satin follows the drawing down to TIP_FLOOR (0.5 mm, the width fine
detail is already stitched at) instead of holding the minimum. An even thin line is not a taper (its width does not
grow), and neither is a rounded end (shorter than TIP_MIN): both are stitched exactly as before. The zig-zag underlay
under a taper narrows with it, so it stays inside the satin.

Nothing has been sewn; judged on the thread pictures and paint_bench.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''ACROSS_MIN = 3.0 ''', '''TIP_FLOOR = 0.5           # mm: where a line runs out to a point the satin follows it down to this width, not to MIN_OUTLINE
TIP_MIN = 1.5             # mm: a taper shorter than this is a rounded end and is stitched as before
TIP_GROW = 0.04           # mm of half-width a taper gains over TIP_MIN of its length; less is an even line
ACROSS_MIN = 3.0 ''')

rep('''def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,
                taper=(False, False), key_min=None, avoid=None, bridge=False, reach=None):
''', '''def tip_floor(dr, step, point, min_hw):
    """The least half-width (mm) at each point of a satin column whose free ends may run out to a point.
    dr: the drawn half-width along the column, `step` mm apart. point: (start is a free end, end is a free end).
    From a free tip inwards, while the drawn width keeps growing and is still under the minimum, the line is a taper
    and may be stitched as narrow as TIP_FLOOR; the limit rises back to the minimum over the last TIP_MIN of it."""
    n = len(dr)
    floor = np.full(n, float(min_hw))
    k = max(1, int(round(TIP_MIN / step)))
    for end, on in enumerate(point):
        if not on or n <= k:
            continue
        d = dr if end == 0 else dr[::-1]             # from the tip inwards
        ok = np.zeros(n, bool)
        ok[:n - k] = (d[:n - k] <= min_hw) & (d[k:] >= d[:n - k] + TIP_GROW)
        z = n if ok.all() else int(np.argmin(ok))    # how far the taper runs from the tip
        if z * step < TIP_MIN:
            continue
        f = np.interp(np.arange(z), [0, max(z - k, 0), z], [TIP_FLOOR / 2, TIP_FLOOR / 2, min_hw])
        if end == 0:
            floor[:z] = np.minimum(floor[:z], f)
        else:
            floor[n - z:] = np.minimum(floor[n - z:], f[::-1])
    return floor


def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,
                taper=(False, False), key_min=None, avoid=None, bridge=False, reach=None, point=(False, False)):
''')

rep('''    hw = np.clip(r[:, 2], min_hw, MAX_SATIN / 2 + 0.5)
    raw = [np.minimum(r[:, 2], MAX_SATIN / 2 + 0.5)] * 2
''', '''    floor = min_hw                                  # the least half-width: lower where a free end runs out to a point
    if (point[0] or point[1]) and min_hw > TIP_FLOOR / 2:
        floor = tip_floor(r[:, 2], fine_step, point, min_hw)
    hw = np.clip(r[:, 2], floor, MAX_SATIN / 2 + 0.5)
    raw = [np.minimum(r[:, 2], MAX_SATIN / 2 + 0.5)] * 2
''')

rep('''        left, right = (np.maximum(sd + comp, min_hw) * width_scale - inset for sd in raw)
''', '''        left, right = (np.maximum(sd + comp, floor) * width_scale - inset for sd in raw)
''')

# stroke_stitches: both passes are told which ends of the branch are free
rep('''    def out_pass(a):
        if as_run or fine:
            return stage_mark(run_points(a, 1.0), 1)
        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return stage_mark(edge_walk(a), 0) + stage_mark(satin_along(a, 3.0, 0, 0.6), 1)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return stage_mark(run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6), 1)     # zigzag underlay
        return stage_mark(run_points(a, 2.0), 1)                                           # centre-run underlay

    def back_pass(a):
        if as_run:
            return stage_mark(run_points(a, 1.0), 2)
        return stage_mark(satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                                      bold=fab.get("bold", 0.0)), 2)
''', '''    def out_pass(a, pt):
        if as_run or fine:
            return stage_mark(run_points(a, 1.0), 1)
        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return stage_mark(edge_walk(a), 0) + stage_mark(satin_along(a, 3.0, 0, 0.6, point=pt), 1)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return stage_mark(run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6, point=pt), 1)     # zigzag underlay
        return stage_mark(run_points(a, 2.0), 1)                                           # centre-run underlay

    def back_pass(a, pt):
        if as_run:
            return stage_mark(run_points(a, 1.0), 2)
        return stage_mark(satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                                      bold=fab.get("bold", 0.0), point=pt), 2)
''')

rep('''            out.extend(out_pass(fwd))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            out.extend(back_pass(fwd[::-1]))
''', '''            out.extend(out_pass(fwd, (deg[n] == 1, deg[other] == 1)))      # which ends of this branch are free
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            out.extend(back_pass(fwd[::-1], (deg[other] == 1, deg[n] == 1)))
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
