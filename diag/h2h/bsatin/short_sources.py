#!/usr/bin/env python3
"""bsatin: where the Digitizer's stitches under 0.5 mm come from (per region path type and layer),
counted on the paths before sequencing (ties and hidden walks come on top of these)."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
for case in sys.argv[1:] or ["tiger", "saints", "monogram", "frog", "bull", "fqs", "text_lowres"]:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    tab, tot, tot_short = {}, 0, 0
    for r in t["regions"]:
        for k, p in r["paths"]:
            a = np.array(p)
            if len(a) < 2:
                continue
            L = np.hypot(*np.diff(a, axis=0).T)
            key = (r["path"], k)
            v = tab.setdefault(key, [0, 0, 0])
            v[0] += len(L); v[1] += int((L < 0.5).sum()); v[2] += int((L < 0.3).sum())
            tot += len(L); tot_short += int((L < 0.5).sum())
    plan = json.loads((ROOT / "out/h2h/theirs" / (case + "_stitches.json")).read_text())
    PL = np.concatenate([np.hypot(*np.diff(np.array(b), axis=0).T) for c in plan["colours"] for b in c["blocks"] if len(b) > 1])
    print("%s: paths %d stitches, %d under 0.5 mm (%.1f%%); final plan %d stitches, %d under 0.5 mm (%.1f%%), under 0.3: %.1f%%" % (
        case, tot, tot_short, 100 * tot_short / tot, len(PL), int((PL < 0.5).sum()), 100 * (PL < 0.5).mean(), 100 * (PL < 0.3).mean()))
    for key, (n, s5, s3) in sorted(tab.items(), key=lambda kv: -kv[1][1]):
        if s5:
            print("    %-16s %-8s stitches %6d  <0.5mm %5d (%4.1f%% of its own, %4.1f%% of all short)  <0.3mm %5d" % (key[0], key[1], n, s5, 100 * s5 / n, 100 * s5 / max(1, tot_short), s3))
