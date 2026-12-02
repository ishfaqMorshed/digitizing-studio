#!/usr/bin/env python3
"""Break the benchmark's 'wrong' pixels down by (artwork colour -> thread on top), using the
benchmark's own simulation. Usage: confusion.py <bench out dir> <case>"""
import importlib.util, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zoom

spec = importlib.util.spec_from_file_location("bench", ROOT / "bench.py")
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)


def analyse(outdir, case):
    lab, pal, seq, shift, ppm = zoom.load_case(outdir, case)
    top = bench.simulate(lab.shape, seq, shift, pal, ppm)
    design = lab != -1
    edges = np.zeros(lab.shape, bool)
    edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edges[1:] |= lab[1:] != lab[:-1]
    depth = ndi.distance_transform_edt(~edges) / ppm
    return lab, pal, seq, shift, ppm, top, design, depth


if __name__ == "__main__":
    lab, pal, seq, shift, ppm, top, design, depth = analyse(sys.argv[1], sys.argv[2])
    names = {-1: "fabric"}
    for i, c in enumerate(pal):
        names[i] = "#%02x%02x%02x" % tuple(c)
    n = design.sum()
    print("design area %.0f mm2" % (n / ppm ** 2))
    rows = []
    for a in range(-1, len(pal)):
        for b in range(-1, len(pal)):
            if a == b:
                continue
            m = (lab == a) & (top == b)
            if m.sum() == 0:
                continue
            rows.append((m.sum() / ppm ** 2, (m & (depth > 0.3)).sum() / ppm ** 2, (m & (depth > 0.6)).sum() / ppm ** 2, names[a], names[b]))
    rows.sort(reverse=True)
    print("%-10s -> %-10s  %8s %10s %10s" % ("artwork", "on top", "mm2", ">0.3mm", ">0.6mm"))
    for r in rows[:25]:
        print("%-10s -> %-10s  %8.1f %10.2f %10.2f" % (r[3], r[4], r[0], r[1], r[2]))
    print("total wrong %.1f mm2, beyond 0.3: %.1f mm2 (%.2f%%)" % (sum(r[0] for r in rows if r[3] != "fabric"),
          sum(r[1] for r in rows if r[3] != "fabric"), 100 * sum(r[1] for r in rows if r[3] != "fabric") / (n / ppm ** 2)))
