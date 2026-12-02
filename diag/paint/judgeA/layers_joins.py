#!/usr/bin/env python3
"""Judge A: how much joining run does paint-layers lay, and how much of it shows?
Runs engines/paint-layers once on muuu_127 with its own PAINT_LOG switched on (the engine's debug list of
every joining run with the mm it shows) and prints totals. Output goes to out/paint/judgeA-paint-layers/joinlog."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines" / "paint-layers" / "digitize.py", "digitize")
eng.PAINT_LOG = []
case = [c for c in json.loads((ROOT / "bench_ref" / "cases_paint.json").read_text()) if c["name"] == sys.argv[1]][0]
out = ROOT / "out" / "paint" / "judgeA-paint-layers" / "joinlog" / case["name"]
eng.digitize(str(ROOT / case["image"]), str(out), **case["args"])
log = eng.PAINT_LOG
tot = bare = tone = 0.0
by = {}
n_show = 0
for rgb, pts, b, t in log:
    a = np.array(pts, float)
    L = float(np.hypot(*np.diff(a, axis=0).T).sum()) if len(a) > 1 else 0.0
    tot += L; bare += b; tone += t
    n_show += (t > 0.5)
    k = "#%02x%02x%02x" % tuple(int(v) for v in rgb)
    d = by.setdefault(k, [0, 0.0, 0.0, 0.0]); d[0] += 1; d[1] += L; d[2] += b; d[3] += t
print("%s: joining runs %d, total length %.0f mm, shown on a different colour %.0f mm, shown on a neighbouring shade (in texture) %.0f mm, runs showing over 0.5 mm: %d" % (case["name"], len(log), tot, bare, tone, n_show))
for k, (n, L, b, t) in by.items():
    print("   %s  runs %4d  length %6.0f mm  on other colour %5.0f mm  on near shade %6.0f mm" % (k, n, L, b, t))
json.dump([dict(rgb=[int(v) for v in r], pts=[[float(x), float(y)] for x, y in p], bare=b, tone=t) for r, p, b, t in log], open(str(out) + "_joins.json", "w"))
