#!/usr/bin/env python3
"""vdigitizer: how does a DST turn its fill rows? My own reading of the stitch file, nothing from the studies.

    .venv/bin/python diag/h2h/vdigitizer/turns.py samples/manual_bull/bull_manual.dst out/h2h/theirs/bull.dst out/h2h/ours/bull.dst

A 'row stitch' is a stitch of 1.5 mm or more. A TURN in a fill is two row stitches, one before and one after, that run in
opposite directions (cosine under -0.8), each of them followed/preceded by another row stitch in its own direction (so
satin zig-zag, where every stitch reverses, is not counted), with at most 3 shorter stitches between them. Per turn:
  between = number of short stitches between the two rows (0 = the rows share ONE needle point)
  gap     = distance between the end point of the row before and the start point of the row after
  across  = distance between the two rows measured square to them (the row pitch)
"""
import math
import sys
from collections import Counter

import numpy as np
import pyembroidery as pe

LONG = 1.5


def runs_of(path):
    pat = pe.read(str(path))
    runs, cur, block = [], [], 0
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10.0, y / 10.0))
            continue
        if len(cur) > 2:
            runs.append((block, np.array(cur)))
        cur = []
        if c in (pe.COLOR_CHANGE, pe.STOP):
            block += 1
    if len(cur) > 2:
        runs.append((block, np.array(cur)))
    return runs


def analyse(path):
    turns = []
    n_st = 0
    for block, p in runs_of(path):
        v = np.diff(p, axis=0)
        L = np.hypot(v[:, 0], v[:, 1])
        n_st += len(L)
        u = v / np.maximum(L, 1e-9)[:, None]
        long_ = L >= LONG
        i = 0
        n = len(L)
        while i < n - 1:
            if not long_[i]:
                i += 1
                continue
            j = i + 1
            while j < n and not long_[j] and j - i - 1 < 3:
                j += 1
            if j < n and long_[j] and float(u[i] @ u[j]) < -0.8:
                before_ok = i >= 1 and long_[i - 1] and float(u[i - 1] @ u[i]) > 0.9
                after_ok = j + 1 < n and long_[j + 1] and float(u[j] @ u[j + 1]) > 0.9
                if before_ok and after_ok:
                    a, b = p[i + 1], p[j]            # end of the row before, start of the row after
                    d = b - a
                    across = abs(float(d[0] * -u[i][1] + d[1] * u[i][0]))
                    turns.append(dict(block=block, between=j - i - 1, gap=float(np.hypot(*d)), across=across,
                                      shorts=[float(x) for x in L[i + 1:j]], at=(float(a[0]), float(a[1]))))
            i = j if j > i else i + 1
    return turns, n_st


def report(path):
    turns, n_st = analyse(path)
    print("\n%s   %d stitches, %d fill-row turns found" % (path, n_st, len(turns)))
    if not turns:
        return
    for blk in sorted({t["block"] for t in turns}) + ["all"]:
        T = [t for t in turns if blk == "all" or t["block"] == blk]
        k = Counter(t["between"] for t in T)
        shared = k.get(0, 0)
        links = [s for t in T for s in t["shorts"]]
        gaps = np.array([t["gap"] for t in T if t["between"] > 0]) if len(T) > shared else np.array([0.0])
        acr = np.median([t["across"] for t in T])
        row = "   colour block %-3s %5d turns: ONE shared needle point %5d (%5.1f %%), with 1 stitch between %4d, with 2-3 between %3d;  row pitch (median) %.2f mm" % (
            blk, len(T), shared, 100.0 * shared / len(T), k.get(1, 0), k.get(2, 0) + k.get(3, 0), acr)
        if links:
            l = np.array(links)
            row += ";  stitches between rows: median %.2f mm, under 0.3 mm %d, 0.3-0.5 mm %d, 0.5 mm+ %d" % (
                float(np.median(l)), int((l < 0.3).sum()), int(((l >= 0.3) & (l < 0.5)).sum()), int((l >= 0.5).sum()))
        print(row)


if __name__ == "__main__":
    for f in sys.argv[1:]:
        report(f)
