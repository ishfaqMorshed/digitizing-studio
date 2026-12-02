#!/usr/bin/env python3
"""Stitch-length histograms over the DST files (what a machine would get) for both tools and the
hand-digitized bull.  .venv/bin/python diag/h2h/bfill/hist.py
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyembroidery as pe

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"
BINS = [0, 0.3, 0.5, 1, 2, 4, 7, 99]
NAMES = ["<0.3", "0.3-0.5", "0.5-1", "1-2", "2-4", "4-7", ">7"]


def runs(path):
    """Continuous needle runs of a DST: list of Nx2 arrays in mm (y down as stored)."""
    p = pe.read(str(path))
    out, cur = [], []
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10.0, y / 10.0))
        else:
            if len(cur) > 1:
                out.append(np.array(cur))
            cur = []
    if len(cur) > 1:
        out.append(np.array(cur))
    return p, out


def lengths(rs):
    return np.concatenate([np.hypot(*np.diff(r, axis=0).T) for r in rs]) if rs else np.zeros(0)


def main():
    rows = {}
    files = [("hand bull", ROOT / "samples/manual_bull/bull_manual.dst")]
    for case in ("fqs", "bull", "saints", "tiger", "badge"):
        files.append(("studio " + case, OUT / "ours" / (case + ".dst")))
        files.append(("digitizer " + case, OUT / "theirs" / (case + ".dst")))
    print("%-18s %7s  " % ("file", "stitch") + "  ".join("%8s" % n for n in NAMES) + "   <0.5 %   zero")
    for name, f in files:
        p, rs = runs(f)
        L = lengths(rs)
        h, _ = np.histogram(L, BINS)
        zero = int((L < 1e-9).sum())
        rows[name] = dict(stitch_segments=int(len(L)), hist={n: int(v) for n, v in zip(NAMES, h)},
                          pct={n: round(100.0 * v / len(L), 2) for n, v in zip(NAMES, h)},
                          short_pct=round(100.0 * float((L < 0.5).mean()), 2), zero=zero, runs=len(rs))
        print("%-18s %7d  " % (name, len(L)) + "  ".join("%8s" % ("%d" % v) for v in h) + "   %6.2f   %d" % (100.0 * (L < 0.5).mean(), zero))
        print("%-18s %7s  " % ("", "%") + "  ".join("%8.2f" % (100.0 * v / len(L)) for v in h))
    (ROOT / "diag/h2h/bfill/hist.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
