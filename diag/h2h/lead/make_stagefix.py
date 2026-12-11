#!/usr/bin/env python3
"""Process record: the satin of line work was labelled "underlay" (8 Dec 2026). Labels only, no stitch moves.
Applies to an engine that already has make_reopen.py.

    .venv/bin/python diag/h2h/lead/make_stagefix.py <source digitize.py> <target digitize.py>

A line network is stitched out and back: the underlay run goes out along a branch, the branches beyond it are
stitched, and the satin comes back over the run. el_close() labelled every point that had no mark with the stage of
the next marked point ("an unmarked point before a marked one is a link into that run"), which holds for a fill
(outline, underlay, top, in that order) but not here: the satin of one branch is followed by the underlay run of the
next, so it was recorded as underlay. On the angry duck (40 mm) the black face outline had 379 "underlay" points that
are satin (82-89 % zig-zag reversals) and 57 "top" points.

What that did: the process view showed the wrong step, and element_report drew that satin at full length instead of
as sewn (shorter by its pull compensation), so line work was judged wider than it is.

  1. The satin (or second run) that comes back along a branch is marked as top stitching where it is made:
     stroke_stitches, mixed_stitches (keylines), letter_satin and small_letter_runs.
  2. A top mark never replaces a run or underlay mark on the same needle point (a satin that ends exactly on the
     run beneath it).
  3. A keyline's run under a satin stretch is underlay; it had no mark at all and was counted as top.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''def stage_mark(pts, stage):
    """Record that these needle points are an outline run (0) or underlay (1); whatever else an element sews is its top."""
    for p in pts:
        PENDING[_key(p)] = stage
    return pts
''', '''def stage_mark(pts, stage):
    """Record that these needle points are an outline run (0), underlay (1) or top stitching (2). Top stitching needs
    no mark where it comes last (a fill: outline, underlay, top); line work that is stitched out and back marks it,
    because there the satin of one branch is followed by the underlay run of the next. A top mark never replaces a
    run's mark on the same point."""
    for p in pts:
        if stage == 2:
            PENDING.setdefault(_key(p), 2)
        else:
            PENDING[_key(p)] = stage
    return pts
''')

# stroke_stitches: the satin (or the second run) coming back along a branch
rep('''    def back_pass(a):
        if as_run:
            return run_points(a, 1.0)
        return satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                           bold=fab.get("bold", 0.0))
''', '''    def back_pass(a):
        if as_run:
            return stage_mark(run_points(a, 1.0), 2)
        return stage_mark(satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                                      bold=fab.get("bold", 0.0)), 2)
''')

# mixed_stitches (keylines): the run under a satin stretch is underlay, everything else is top
rep('''            out.extend(run_points(fwd, 2.0 if sat else KEY_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, off=off, bold=fab.get("bold", 0.0),
                                       taper=(tb, ta), key_min=KEY_MIN, avoid=avoid))
            else:
                out.extend(run_points(fwd[::-1], KEY_RUN))
''', '''            out.extend(stage_mark(run_points(fwd, 2.0), 1) if sat else stage_mark(run_points(fwd, KEY_RUN), 2))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(stage_mark(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, off=off,
                                                  bold=fab.get("bold", 0.0), taper=(tb, ta), key_min=KEY_MIN, avoid=avoid), 2))
            else:
                out.extend(stage_mark(run_points(fwd[::-1], KEY_RUN), 2))
''')

# letter_satin: the satin of a column, stitched after the columns that join under it
rep('''            tops.append(top)
            out.extend(top)
''', '''            tops.append(top)
            out.extend(stage_mark(top, 2))
''')

# small_letter_runs: the narrow satin or second run coming back along a letter's stroke
rep('''                if satin:
                    out.extend(satin_along(fwd[::-1], fab["spacing"], 0.0, min_hw=0.25, bold=fab.get("bold", 0.0)))
                else:
                    out.extend(corner_run(fwd[::-1, :2], step))
''', '''                if satin:
                    out.extend(stage_mark(satin_along(fwd[::-1], fab["spacing"], 0.0, min_hw=0.25, bold=fab.get("bold", 0.0)), 2))
                else:
                    out.extend(stage_mark(corner_run(fwd[::-1, :2], step), 2))
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
