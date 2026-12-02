#!/usr/bin/env python3
"""How does the hand-digitized bull turn its tatami rows?  .venv/bin/python diag/h2h/bfill/hand_rows.py [dst] [--dump N]

Finds the tatami passes in a DST (runs of in-line stitches), then for every row end prints / measures:
the last stitch of the row, any stitch(es) between the rows, the first stitch of the next row, the angle
between the two rows and the row pitch.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hist

ROOT = hist.ROOT


def turns(run, min_row=2.5, cos_inline=0.94):
    """Row turns in one continuous run.
    A 'row' = a maximal chain of stitches that keep their direction (cos > cos_inline between neighbours)
    and is at least min_row mm long from first to last needle point.
    Returns rows [(i0, i1)] as point indices, and for consecutive rows the link stitches between them."""
    v = np.diff(run, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    u = v / np.maximum(L, 1e-9)[:, None]
    rows, i, n = [], 0, len(L)
    while i < n:
        j = i
        while j + 1 < n and L[j + 1] > 1e-9 and L[j] > 1e-9 and float(u[j] @ u[j + 1]) > cos_inline:
            j += 1
        if math.dist(run[i], run[j + 1]) >= min_row:
            rows.append((i, j + 1))            # point indices i .. j+1
        i = j + 1
    return rows, L, u


def analyse(path, dump=0):
    p, rs = hist.runs(path)
    out = dict(file=str(path), runs=len(rs))
    link_n, link_len, turn_cos, pitch, row_len, st_len, first_len, last_len = [], [], [], [], [], [], [], []
    slant = []
    shown = 0
    pairs = 0
    for ri, run in enumerate(rs):
        rows, L, u = turns(run)
        for (a0, a1), (b0, b1) in zip(rows, rows[1:]):
            da, db = run[a1] - run[a0], run[b1] - run[b0]
            ca = float(da @ db / (np.hypot(*da) * np.hypot(*db)))
            if ca > -0.90:                      # not a back-and-forth pair (a corner, a travel run ...)
                continue
            n_link = b0 - a1                    # stitches between the last point of row A and the first point of row B
            if n_link > 3:
                continue
            pairs += 1
            link_n.append(n_link)
            if n_link:
                link_len += [float(x) for x in L[a1:b0]]
            turn_cos.append(ca)
            # pitch: distance of row B's far end from the line of row A
            ua = da / np.hypot(*da)
            na = np.array([-ua[1], ua[0]])
            pitch.append(abs(float((run[b1] - run[a0]) @ na)))
            slant.append(abs(float((run[b0] - run[a1]) @ na)))      # how far apart the two rows are AT the turn
            row_len.append(float(np.hypot(*da)))
            st_len += [float(x) for x in L[a0:a1]]
            last_len.append(float(L[a1 - 1]))
            first_len.append(float(L[b0]))
            if shown < dump and n_link in (0, 1) and np.hypot(*da) > 8:
                shown += 1
                i0, i1 = max(a0, a1 - 3), min(b1, b0 + 3)
                print("run %d  turn at point %d (%d link stitch%s):" % (ri, a1, n_link, "" if n_link == 1 else "es"))
                for k in range(i0, i1):
                    tag = "row A" if k < a1 else ("LINK " if k < b0 else "row B")
                    print("   %s  (%.1f, %.1f) -> (%.1f, %.1f)   len %.2f  dir %6.1f deg" % (
                        tag, run[k][0], run[k][1], run[k + 1][0], run[k + 1][1], L[k], math.degrees(math.atan2(v2(run, k)[1], v2(run, k)[0]))))
    q = lambda a, ps=(10, 50, 90): [round(float(np.percentile(a, x)), 2) for x in ps] if len(a) else None
    link_n = np.array(link_n)
    out.update(turns=pairs,
               link_stitch_count_share={str(k): round(float((link_n == k).mean()), 3) for k in range(0, 4)} if pairs else {},
               link_len_p10_50_90=q(link_len), pitch_far_end_p10_50_90=q(pitch), gap_at_turn_p10_50_90=q(slant),
               row_len_p10_50_90=q(row_len), stitch_len_in_rows_p10_50_90=q(st_len),
               last_stitch_p10_50_90=q(last_len), first_stitch_p10_50_90=q(first_len),
               turn_angle_deg_p10_50_90=q([180 - math.degrees(math.acos(max(-1, min(1, c)))) for c in turn_cos]))
    return out


def v2(run, k):
    return run[k + 1] - run[k]


if __name__ == "__main__":
    dump = int(sys.argv[sys.argv.index("--dump") + 1]) if "--dump" in sys.argv else 0
    args = [a for a in sys.argv[1:] if a.endswith(".dst")]
    files = args or [str(ROOT / "samples/manual_bull/bull_manual.dst")]
    for f in files:
        print(json.dumps(analyse(f, dump), indent=1))
