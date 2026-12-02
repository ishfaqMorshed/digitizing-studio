"""Reviewer's split / brick check.   .venv/bin/python diag/review-foundation/brick_review.py [engine folder]

Exact inserted points: the engine is run twice per case, once as delivered and once with SPLIT_LEN
patched to 1e9 in memory (nothing else changed). Each unsplit block must be a subsequence of the
split block; the extra points are the split points. For every split stitch the position across the
column is measured in ABSOLUTE coordinates (projection on the stitch direction), so a lined-up pair
is caught whatever side the engine thinks it measured from.

Reported per case:
  - split stitches, longest stitch in plan (JSON) and in the DST, stitches over 7.0 mm in the DST;
  - neighbouring pairs (stitch index apart 1 and 2 within the same block): smallest absolute offset
    across the column as % of the column width (mean length of the two stitches); count under 6 %;
  - spacing along the column between two split points that DO line up (index apart 3)."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyembroidery as pe

sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine, run_case

LIMIT = 6.0      # % of column width, from the brief


def is_subseq(short, long):
    """-> for each stitch (i, i+1) of `short`, the list of extra points of `long` lying between."""
    j, extra, cur = 0, [], []
    it = iter(long)
    out = []
    k = 0
    for p in long:
        if k < len(short) and abs(p[0] - short[k][0]) < 1e-9 and abs(p[1] - short[k][1]) < 1e-9:
            if k > 0:
                out.append(cur)
            cur = []
            k += 1
        else:
            cur.append(p)
    return out if k == len(short) else None


def dst_steps(path):
    p = pe.read(str(path))
    steps, prev = [], None
    for x, y, c in p.stitches:
        if c & pe.COMMAND_MASK == pe.STITCH:
            if prev is not None:
                steps.append(math.hypot(x - prev[0], y - prev[1]) / 10)
            prev = (x, y)
        else:
            prev = None
    return np.array(steps)


def analyse(engine, case, **override):
    tag = Path(engine).name + ("_" + "_".join("%s%s" % kv for kv in override.items()) if override else "")
    e1 = load_engine(engine, "rev_split_on")
    _, split = run_case(e1, case, HERE / "split" / tag / "on", **override)
    e2 = load_engine(engine, "rev_split_off")
    e2.SPLIT_LEN = 1e9
    _, whole = run_case(e2, case, HERE / "split" / tag / "off", **override)
    assert len(split["colours"]) == len(whole["colours"])
    recs = []       # (colour, block, stitch index, across position abs mm, along position abs mm, length, frac from start)
    plan_long = 0.0
    n_over = 0
    for ci, (cs, cw) in enumerate(zip(split["colours"], whole["colours"])):
        assert len(cs["blocks"]) == len(cw["blocks"]), "block count differs with split off"
        for bi, (bs, bw) in enumerate(zip(cs["blocks"], cw["blocks"])):
            a = np.array(bs)
            plan_long = max(plan_long, float(np.hypot(*np.diff(a, axis=0).T).max()))
            ex = is_subseq(bw, bs)
            assert ex is not None, "unsplit block is not a subsequence of the split block (%s %d %d)" % (case, ci, bi)
            for si, pts in enumerate(ex):
                p, q = np.array(bw[si]), np.array(bw[si + 1])
                L = float(np.hypot(*(q - p)))
                if L > 6.8:
                    n_over += 1
                    # the plan is rounded to 0.01 mm, so a whole stitch of 6.80 can read 6.81-6.82 here
                    assert pts or L <= 6.83, "stitch of %.2f mm left whole" % L
                for x in pts:
                    recs.append((ci, bi, si, len(pts), p, q, np.array(x), L))
    # neighbours
    by = {}
    for r in recs:
        by.setdefault((r[0], r[1]), []).append(r)
    res = dict(case=case, split_stitches=len({(r[0], r[1], r[2]) for r in recs}), points=len(recs), plan_longest=plan_long,
               multi=sum(1 for r in recs if r[3] > 1))
    for gap in (1, 2, 3):
        offs, along = [], []
        for key, rs in by.items():
            idx = {}
            for r in rs:
                idx.setdefault(r[2], []).append(r)
            for si, ra in idx.items():
                rb = idx.get(si + gap)
                if not rb:
                    continue
                for a in ra:
                    u = (a[5] - a[4]) / a[7]                      # across-column unit vector (this stitch's direction)
                    v = np.array([-u[1], u[0]])
                    # nearest split point of the other stitch, across the column
                    d = min(abs(float((b[6] - a[6]) @ u)) for b in rb)
                    w = (a[7] + rb[0][7]) / 2
                    offs.append(100 * d / w)
                    along.append(min(abs(float((b[6] - a[6]) @ v)) for b in rb))
        res["gap%d" % gap] = (len(offs), min(offs) if offs else None, sum(1 for o in offs if o < LIMIT),
                              float(np.median(offs)) if offs else None, float(np.median(along)) if along else None)
    # fraction from one fixed absolute side (the side with the smaller projection on a fixed axis per block)
    fr = []
    for key, rs in by.items():
        u0 = (rs[0][5] - rs[0][4]) / rs[0][7]
        for r in rs:
            a, b = float(r[4] @ u0), float(r[5] @ u0)
            lo, hi = min(a, b), max(a, b)
            fr.append((float(r[6] @ u0) - lo) / (hi - lo))
    res["fracs"] = np.round(fr, 2)
    steps = dst_steps(HERE / "split" / tag / "on" / (case + ".dst"))
    res["dst_longest"] = float(steps.max()); res["dst_over7"] = int((steps > 7.0).sum()); res["dst_over68"] = int((steps > 6.85).sum())
    steps0 = dst_steps(HERE / "split" / tag / "off" / (case + ".dst"))
    res["dst_over7_unsplit"] = int((steps0 > 7.0).sum())
    res["n_over_plan_unsplit"] = n_over
    return res


if __name__ == "__main__":
    engine = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "engines/p1-foundation")
    runs = [("saints", {}), ("bull", {}), ("frog", {}), ("bull_cap", {})]
    if "--more" in sys.argv:
        runs += [("frog", dict(height_mm=95.0)), ("frog", dict(height_mm=120.0)), ("saints", dict(width_mm=110, height_mm=110)),
                 ("bull", dict(width_mm=100)), ("bull", dict(width_mm=140)), ("frog", dict(height_mm=160.0))]
    for case, ov in runs:
        r = analyse(engine, case, **ov)
        print("\n%s %s" % (case, ov or ""))
        print("  stitches over 6.8 mm before the split (plan): %d ; split stitches %d ; inserted points %d (in stitches with 2+ points: %d)"
              % (r["n_over_plan_unsplit"], r["split_stitches"], r["points"], r["multi"]))
        print("  longest stitch: plan %.2f mm, DST %.2f mm ; DST stitches > 7.0 mm: %d (unsplit run: %d) ; DST > 6.85 mm: %d"
              % (r["plan_longest"], r["dst_longest"], r["dst_over7"], r["dst_over7_unsplit"], r["dst_over68"]))
        for gap in (1, 2, 3):
            n, mn, bad, med, along = r["gap%d" % gap]
            if n:
                print("  stitches %d apart: %3d pairs, smallest across-offset %.1f %% of width, median %.1f %%, under %.0f %%: %d ; median spacing along the column %.2f mm"
                      % (gap, n, mn, med, LIMIT, bad, along))
        if len(r["fracs"]):
            vals, cnt = np.unique(np.round(r["fracs"], 2), return_counts=True)
            print("  position from one fixed absolute side: " + ", ".join("%.2f x%d" % (v, c) for v, c in zip(vals, cnt)))
