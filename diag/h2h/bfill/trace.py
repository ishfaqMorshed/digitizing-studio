#!/usr/bin/env python3
"""Where do the stitches under 0.5 mm sit? One neutral, geometry-only classifier applied to the DST of
Studio, Digitizer and the hand-digitized bull (no engine labels: see trace_ed.py for Digitizer's own labels).

    .venv/bin/python diag/h2h/bfill/trace.py

Classes for a short stitch (length < 0.5 mm in the DST), tested in this order:
  zero          zero length after DST rounding (two needle penetrations in the same 0.1 mm cell)
  lock          one of the first / last 4 stitches of a run, where the needle comes back to a point it just left
  row_turn      a short stitch BETWEEN two long (>= 1 mm) stitches that run in opposite directions:
                the edge stitch that links one fill row to the next
  narrow_zigzag part of a zig-zag whose neighbours are short too: a satin column under about 1 mm wide, a point or a tip
  row_remnant   in line with a long (>= 1.5 mm) neighbour: the short first / last stitch of a fill row or a split
  run_curve     everything else: running stitch on tight curves, travel, joins between pieces
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hist

ROOT = hist.ROOT
ORDER = ["zero", "lock", "row_turn", "narrow_zigzag", "row_remnant", "run_curve"]


def classify_run(run, short=0.5):
    """-> list of (stitch index, length, class) for the short stitches of one run."""
    v = np.diff(run, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    n = len(L)
    u = v / np.maximum(L, 1e-9)[:, None]
    out = []
    for i in np.nonzero(L < short)[0]:
        if L[i] < 1e-9:
            out.append((int(i), 0.0, "zero"))
            continue
        # lock: near a run end and the path doubles back onto a point it just left
        near_end = i < 4 or i >= n - 4
        back = False
        for a, b in ((i, i + 2), (i - 1, i + 1)):
            if 0 <= a and b <= n and np.hypot(*(run[b] - run[a])) < 0.051:
                back = True
        if near_end and back:
            out.append((int(i), float(L[i]), "lock"))
            continue
        # skip over zero-length neighbours when looking at what comes before / after
        p = i - 1
        while p >= 0 and L[p] < 1e-9:
            p -= 1
        q = i + 1
        while q < n and L[q] < 1e-9:
            q += 1
        has_p, has_q = p >= 0, q < n
        cpq = float(u[p] @ u[q]) if has_p and has_q else 0.0
        cp = float(u[p] @ u[i]) if has_p else 0.0
        cq = float(u[i] @ u[q]) if has_q else 0.0
        if has_p and has_q and L[p] >= 1.0 and L[q] >= 1.0 and cpq < -0.8:
            cls = "row_turn"
        elif (has_p and cp < -0.5 and L[p] < 1.0) or (has_q and cq < -0.5 and L[q] < 1.0) or \
                (has_p and has_q and cp < -0.5 and cq < -0.5):
            cls = "narrow_zigzag"
        elif (has_p and cp > 0.9 and L[p] >= 1.5) or (has_q and cq > 0.9 and L[q] >= 1.5):
            cls = "row_remnant"
        else:
            cls = "run_curve"
        out.append((int(i), float(L[i]), cls))
    return out


def trace(path):
    p, rs = hist.runs(path)
    total = sum(len(r) - 1 for r in rs)
    c5, c3 = Counter(), Counter()
    for r in rs:
        for _i, ln, cls in classify_run(r):
            c5[cls] += 1
            if ln < 0.3:
                c3[cls] += 1
    return total, c5, c3


def main():
    files = [("hand bull", ROOT / "samples/manual_bull/bull_manual.dst")]
    for case in ("fqs", "bull", "saints", "tiger", "badge"):
        files.append(("studio " + case, hist.OUT / "ours" / (case + ".dst")))
        files.append(("digitizer " + case, hist.OUT / "theirs" / (case + ".dst")))
    res = {}
    print("%-18s %6s %6s   " % ("file", "all", "<0.5") + " ".join("%13s" % c for c in ORDER) + "    (share of ALL stitches, %)")
    for name, f in files:
        total, c5, c3 = trace(f)
        n5 = sum(c5.values())
        res[name] = dict(stitches=total, short=n5, short_pct=round(100.0 * n5 / total, 2),
                         by_class={c: c5.get(c, 0) for c in ORDER}, by_class_pct_of_all={c: round(100.0 * c5.get(c, 0) / total, 2) for c in ORDER},
                         under_03_by_class={c: c3.get(c, 0) for c in ORDER})
        print("%-18s %6d %6d   " % (name, total, n5) + " ".join("%6d %5.2f%%" % (c5.get(c, 0), 100.0 * c5.get(c, 0) / total) for c in ORDER))
    (ROOT / "diag/h2h/bfill/trace.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
