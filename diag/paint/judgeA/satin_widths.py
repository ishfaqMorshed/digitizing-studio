#!/usr/bin/env python3
"""Judge A: how wide are the satin columns?  Histogram of zig-zag stitch lengths (a stitch that reverses at
both ends), per engine and per pass, from <case>_stitches.json.   python satin_widths.py <case>"""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
ENG = [("satin", "satin"), ("colour", "judgeA-paint-colour"), ("flatten", "judgeA-paint-flatten"), ("layers", "judgeA-paint-layers"), ("lettering", "judgeA-paint-lettering")]
BINS = [0.0, 0.25, 0.5, 0.7, 0.9, 1.0, 1.5, 3.0, 5.0, 7.5]

def zig(b):
    a = np.array(b, float)
    if len(a) < 4:
        return np.zeros(0)
    v = np.diff(a, axis=0); L = np.hypot(v[:, 0], v[:, 1]); ok = L > 1e-6
    u = np.zeros_like(v); u[ok] = v[ok] / L[ok, None]
    rev = (u[:-1] * u[1:]).sum(axis=1) < -0.5
    mid = np.zeros(len(L), bool); mid[1:-1] = rev[:-1] & rev[1:]
    return L[mid]

case = sys.argv[1]
detail = len(sys.argv) > 2
print("zig-zag stitches by length (mm):  " + "  ".join("%.2f-%.2f" % (BINS[i], BINS[i + 1]) for i in range(len(BINS) - 1)))
for name, folder in ENG:
    f = ROOT / "out" / "paint" / folder / (case + "_stitches.json")
    if not f.exists():
        continue
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    tot = np.zeros(len(BINS) - 1, int); allst = 0
    rows = []
    for i, c in enumerate(seq):
        z = np.concatenate([zig(b) for b in c["blocks"]] + [np.zeros(0)])
        h = np.histogram(z, BINS)[0]
        tot += h; allst += sum(len(b) for b in c["blocks"])
        rows.append((i, "#%02x%02x%02x" % tuple(c["rgb"]), sum(len(b) for b in c["blocks"]), h))
    print("%-10s %6d stitches | %s | under 0.7 mm: %d (%.1f %% of all stitches), 0.7-1.0: %d (%.1f %%)" % (
        name, allst, " ".join("%7d" % v for v in tot), tot[1] + tot[2], 100.0 * (tot[1] + tot[2]) / allst, tot[3] + tot[4], 100.0 * (tot[3] + tot[4]) / allst))
    if detail:
        for i, hx, st, h in rows:
            print("     pass %2d %s %6d | %s" % (i, hx, st, " ".join("%7d" % v for v in h)))
