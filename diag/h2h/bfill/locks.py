#!/usr/bin/env python3
"""Tie-in / tie-off in the DST files: for every continuous run (thread between two trims or colour changes)
is there a lock at its start and at its end, how many stitches, how long?

    .venv/bin/python diag/h2h/bfill/locks.py

A lock = within the first (last) 5 stitches the needle doubles back (two consecutive stitches in opposite
directions, both at most 1.3 mm long).
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hist

ROOT = hist.ROOT


def lock_at(L, u, idx):
    """idx: the stitch indices to look at (start or end window). Returns list of lock stitch lengths."""
    out = set()
    for a, b in zip(idx, idx[1:]):
        if L[a] <= 1.3 and L[b] <= 1.3 and L[a] > 1e-9 and L[b] > 1e-9 and float(u[a] @ u[b]) < -0.7:
            out.add(a)
            out.add(b)
    return [float(L[i]) for i in sorted(out)]


def analyse(path):
    p, rs = hist.runs(path)
    n_in = n_out = 0
    lens_in, lens_out, cnt_in, cnt_out = [], [], [], []
    for run in rs:
        v = np.diff(run, axis=0)
        L = np.hypot(v[:, 0], v[:, 1])
        u = v / np.maximum(L, 1e-9)[:, None]
        n = len(L)
        a = lock_at(L, u, list(range(0, min(5, n))))
        b = lock_at(L, u, list(range(max(0, n - 5), n)))
        if a:
            n_in += 1
            lens_in += a
            cnt_in.append(len(a))
        if b:
            n_out += 1
            lens_out += b
            cnt_out.append(len(b))
    q = lambda x: [round(float(np.percentile(x, k)), 2) for k in (10, 50, 90)] if x else None
    return dict(runs=len(rs), tie_in=n_in, tie_off=n_out, tie_in_pct=round(100.0 * n_in / len(rs), 1), tie_off_pct=round(100.0 * n_out / len(rs), 1),
                tie_in_stitches_median=float(np.median(cnt_in)) if cnt_in else 0, tie_off_stitches_median=float(np.median(cnt_out)) if cnt_out else 0,
                tie_in_len_p10_50_90=q(lens_in), tie_off_len_p10_50_90=q(lens_out),
                lock_stitches_under_05_pct=round(100.0 * float(np.mean(np.array(lens_in + lens_out) < 0.5)), 1) if lens_in + lens_out else None)


def main():
    files = [("hand bull", ROOT / "samples/manual_bull/bull_manual.dst")]
    for case in ("fqs", "bull", "saints", "tiger", "badge"):
        files.append(("studio " + case, hist.OUT / "ours" / (case + ".dst")))
        files.append(("digitizer " + case, hist.OUT / "theirs" / (case + ".dst")))
    res = {}
    for name, f in files:
        r = analyse(f)
        res[name] = r
        print("%-17s runs %4d  tie-in %5.1f %% (%.0f st, len %s)  tie-off %5.1f %% (%.0f st, len %s)  lock stitches under 0.5 mm: %s %%" % (
            name, r["runs"], r["tie_in_pct"], r["tie_in_stitches_median"], r["tie_in_len_p10_50_90"], r["tie_off_pct"], r["tie_off_stitches_median"],
            r["tie_off_len_p10_50_90"], r["lock_stitches_under_05_pct"]))
    (ROOT / "diag/h2h/bfill/locks.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
