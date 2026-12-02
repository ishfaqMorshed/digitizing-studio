#!/usr/bin/env python3
"""Per-pass block statistics from a stitch plan: blocks_stats.py <stitches.json>"""
import json, sys, math
import numpy as np
d = json.load(open(sys.argv[1]))
tot = 0
for n, c in enumerate(d["colours"]):
    B = c["blocks"]; tot += len(B)
    ns = [len(b) for b in B]
    L = np.concatenate([np.hypot(*np.diff(np.array(b), axis=0).T) for b in B])
    gaps = [math.dist(B[i][-1], B[i + 1][0]) for i in range(len(B) - 1)]
    g = np.array(gaps) if gaps else np.array([0.0])
    print("pass %d %-10s #%02x%02x%02x blocks(trims) %3d | stitches %5d | blocks<=12 st: %2d, <=30 st: %2d | stitch len <0.6mm: %4.1f%%, <1.0mm: %4.1f%% | jumps between blocks: <2mm %d, <4mm %d, median %.1f mm"
          % (n, c["name"], *c["rgb"], len(B), sum(ns), sum(1 for x in ns if x <= 12), sum(1 for x in ns if x <= 30),
             100 * (L < 0.6).mean(), 100 * (L < 1.0).mean(), int((g < 2).sum()) if gaps else 0, int((g < 4).sum()) if gaps else 0, float(np.median(g))))
print("total blocks", tot)
