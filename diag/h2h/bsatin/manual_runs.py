#!/usr/bin/env python3
"""bsatin: the zig-zag runs of the hand-digitized bull one by one: which are dense satin, which are open zig-zag."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
man = S.read_dst(ROOT / "samples/manual_bull/bull_manual.dst")
runs, nall = [], 0
for ci, bl in enumerate(man):
    for b in bl:
        nall += len(b) - 1
        for r in S.satin_runs(b):
            r["colour"] = ci
            runs.append(r)
print("colours", len(man), "blocks", sum(len(b) for b in man), "stitches", nall, "zig-zag runs", len(runs))
dense, open_ = [], []
for r in runs:
    es = S.edge_stats(r)
    g = float(np.median(es["gaps"])) if len(es["gaps"]) else 9
    L = np.asarray(r["lengths"])
    (dense if g <= 0.62 else open_).append(r)
    r["g"] = g
print("dense runs (median edge gap <= 0.62 mm):", len(dense), "stitches", sum(len(r["lengths"]) for r in dense))
print("open runs:", len(open_), "stitches", sum(len(r["lengths"]) for r in open_), "median gaps", sorted(round(r["g"], 2) for r in open_))
S.show("Hand bull dense satin", S.summarise2(dense))
S.show("Hand bull open zig-zag", S.summarise2(open_))
# width classes of the dense satin
for lo, hi in ((0, 1.5), (1.5, 3), (3, 5), (5, 13)):
    sel = [r for r in dense if lo <= float(np.median(r["lengths"])) < hi]
    if sel:
        s = S.summarise2(sel)
        print("  dense runs with median stitch %.1f-%.1f mm: runs %d stitches %d, edge gap p50 %.3f, outer tip p50 %s, jitter p50/90 %s" % (
            lo, hi, len(sel), s["stitches"], s["edge_gap_p5_25_50_75_95_99"][2], s.get("tip_outer_p5_50_95_99", [0, 0])[1], s["edge_jitter_p50_90_99"][:2]))
d = S.summarise2(dense)
(ROOT / "out/h2h/x-bsatin/manual_dense.json").write_text(json.dumps(d, indent=1))
# split stitches: how are they split (parts and the position of the split point)
pos = []
for bl in man:
    for b in bl:
        p, th = S.throws(b)
        for a, bb, n, l in th:
            if n == 2 and 5.0 < l < 13:
                first = float(np.hypot(*(p[a + 1] - p[a])))
                pos.append((round(l, 2), round(first / l, 2)))
print("two-part throws 5-13 mm:", len(pos), "split position (share of length) percentiles", [round(float(np.percentile([q[1] for q in pos], k)), 2) for k in (5, 25, 50, 75, 95)] if pos else None,
      "lengths", [round(float(np.percentile([q[0] for q in pos], k)), 2) for k in (5, 50, 95)] if pos else None)
