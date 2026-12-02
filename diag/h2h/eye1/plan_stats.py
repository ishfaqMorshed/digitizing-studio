#!/usr/bin/env python3
"""eye1: per-colour numbers of a stitch plan (out/h2h/<side>/<case>_stitches.json), read-only.

    .venv/bin/python diag/h2h/eye1/plan_stats.py <case> [--blocks]
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def seglens(b):
    a = np.array(b, float)
    if len(a) < 2:
        return np.zeros(0)
    v = np.diff(a, axis=0)
    return np.hypot(v[:, 0], v[:, 1])


def satin_flags(b):
    """True for every stitch that sits in a zig-zag run (same rule as h2h/score.py satin_share)."""
    a = np.array(b, float)
    if len(a) < 3:
        return np.zeros(max(0, len(a) - 1), bool)
    v = np.diff(a, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    cosang = (v[:-1] * v[1:]).sum(axis=1) / np.maximum(L[:-1] * L[1:], 1e-9)
    rev = (cosang < -0.80) & (L[:-1] >= 0.8) & (L[1:] >= 0.8)
    out = np.zeros(len(L), bool)
    run, start = 0, 0
    for i, flag in enumerate(list(rev) + [False]):
        if flag:
            if run == 0:
                start = i
            run += 1
        else:
            if run >= 4:
                out[start:start + run + 1] = True
            run = 0
    return out


def main():
    case = sys.argv[1]
    show_blocks = "--blocks" in sys.argv
    for side in ("ours", "theirs"):
        f = ROOT / "out" / "h2h" / side / (case + "_stitches.json")
        if not f.exists():
            continue
        plan = json.loads(f.read_text())
        print("==== %s  %s" % (case, {"ours": "STUDIO", "theirs": "DIGITIZER"}[side]))
        tot = 0
        for ci, c in enumerate(plan["colours"]):
            blocks = [b for b in c["blocks"] if len(b) > 1]
            L = np.concatenate([seglens(b) for b in blocks]) if blocks else np.zeros(0)
            S = np.concatenate([satin_flags(b) for b in blocks]) if blocks else np.zeros(0, bool)
            tot += len(L)
            print("  %2d %-22s rgb=%-16s art=%-16s blocks=%3d stitches=%6d satin=%5.1f%% short<0.5=%5.1f%% (n=%d) >7mm=%d  med=%.2f p95=%.2f max=%.2f" % (
                ci, str(c.get("name"))[:22], c.get("rgb"), c.get("art_rgb"), len(blocks), len(L), 100 * S.mean() if len(S) else 0,
                100 * (L < 0.5).mean() if len(L) else 0, int((L < 0.5).sum()), int((L > 7).sum()),
                float(np.median(L)) if len(L) else 0, float(np.percentile(L, 95)) if len(L) else 0, float(L.max()) if len(L) else 0))
            if show_blocks:
                for bi, b in enumerate(blocks):
                    a = np.array(b, float)
                    l = seglens(b)
                    s = satin_flags(b)
                    print("        blk %3d n=%5d  x %.1f..%.1f  y %.1f..%.1f  satin=%3.0f%%  short=%d  med=%.2f max=%.2f" % (
                        bi, len(l), a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max(), 100 * s.mean() if len(s) else 0,
                        int((l < 0.5).sum()), float(np.median(l)), float(l.max())))
        print("  total stitches", tot)


if __name__ == "__main__":
    main()
