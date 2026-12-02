"""Reviewer: brick check on the 30 blob fuzz cards (many more long stitches than the benchmark cases:
bars up to 7.8 mm, slanted and tapering columns). Same method as brick_review.py: exact inserted
points from a split-on / split-off pair, neighbour offsets ACROSS the column in absolute coordinates."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine
from brick_review import is_subseq
OUT = HERE / "fuzz2"
FAB = ["twill", "pique", "cap", "fleece", "towel"]
on = load_engine(ROOT / "engines/p1-foundation", "bf_on")
off = load_engine(ROOT / "engines/p1-foundation", "bf_off"); off.SPLIT_LEN = 1e9
tot = dict(split=0, pairs1=0, bad1=0, pairs2=0, bad2=0, multi=0, longest=0.0)
mins, worst = [], []
for i in range(30):
    p = OUT / ("blob_%02d.svg" % i); fabric, bold = FAB[i % 5], [0.0, 0.05, 0.3][i % 3]
    plans = []
    for tag, eng in (("on", on), ("off", off)):
        o = OUT / ("brick_" + tag) / p.stem
        eng.digitize(str(p), str(o), fabric=fabric, machine="Tajima", bold=bold)
        plans.append(json.loads(Path(str(o) + "_stitches.json").read_text()))
    for ci, (cs, cw) in enumerate(zip(plans[0]["colours"], plans[1]["colours"])):
        for bi, (bs, bw) in enumerate(zip(cs["blocks"], cw["blocks"])):
            ex = is_subseq(bw, bs)
            assert ex is not None
            a = np.array(bs); tot["longest"] = max(tot["longest"], float(np.hypot(*np.diff(a, axis=0).T).max()))
            idx = {}
            for si, pts in enumerate(ex):
                if pts:
                    P0, P1 = np.array(bw[si]), np.array(bw[si + 1])
                    idx[si] = (P0, P1, [np.array(x) for x in pts])
                    tot["split"] += 1; tot["multi"] += len(pts) > 1
            for si, (P0, P1, pts) in idx.items():
                L = float(np.hypot(*(P1 - P0))); u = (P1 - P0) / L
                for gap in (1, 2):
                    if si + gap in idx:
                        Q0, Q1, qts = idx[si + gap]; L2 = float(np.hypot(*(Q1 - Q0)))
                        u2 = (Q1 - Q0) / L2
                        if abs(float(u @ u2)) < 0.9:          # not the same column (stitch direction turned)
                            continue
                        d = min(abs(float((q - x) @ u)) for x in pts for q in qts) / ((L + L2) / 2) * 100
                        tot["pairs%d" % gap] += 1
                        if d < 6.0:
                            tot["bad%d" % gap] += 1; worst.append((round(d, 1), p.name, ci, bi, si, gap, round(L, 2), round(L2, 2)))
                        mins.append(d)
print("30 fuzz cards: split stitches %d (with 2+ inserted points: %d), longest plan stitch %.2f mm" % (tot["split"], tot["multi"], tot["longest"]))
print("neighbouring split stitches (1 apart): %d pairs, lined up (< 6 %% of width): %d" % (tot["pairs1"], tot["bad1"]))
print("next-but-one split stitches (2 apart): %d pairs, lined up (< 6 %% of width): %d" % (tot["pairs2"], tot["bad2"]))
print("smallest offset %.1f %%, 1st percentile %.1f %%, median %.1f %%" % (min(mins), np.percentile(mins, 1), np.median(mins)))
for w in sorted(worst)[:12]:
    print("   lined up: offset %s %% in %s colour %d block %d stitch %d (gap %d), lengths %s / %s mm" % w)
