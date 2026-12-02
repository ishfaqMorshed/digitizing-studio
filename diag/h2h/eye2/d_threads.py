#!/usr/bin/env python3
"""For each artwork colour of a case: the thread the Digitizer chose from its built-in Brother chart, and the
five nearest threads of that chart by the Digitizer's own colour distance (read-only import)."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import numpy as np
from digitizer import threads

ch = threads.Charts(common.OUT / "x-eye2" / "thread-charts")
chart = ch.get("Brother")
print("Brother chart: %d threads" % len(chart))
labs = threads._lab(np.array([threads._rgb(t["hex"]) for t in chart], float))
for name in sys.argv[1:]:
    d = json.loads((common.OUT / "theirs" / (name + "_stitches.json")).read_text())
    seen = []
    for c in d["colours"]:
        if c["art_rgb"] in seen:
            continue
        seen.append(c["art_rgb"])
    print("==", name)
    arts = np.array(seen, float)
    cost = np.linalg.norm(threads._lab(arts)[:, None] - labs[None], axis=2)
    chosen = {tuple(c["art_rgb"]): c["name"] for c in d["colours"]}
    for i, a in enumerate(seen):
        order = np.argsort(cost[i])[:5]
        pick = chosen[tuple(a)]
        d_pick = [cost[i][j] for j, t in enumerate(chart) if ("Brother %s %s" % (t["code"], t["name"])) == pick]
        print("   artwork %-16s chosen: %-28s (distance %s) | nearest: %s" % (
            a, pick, "%.1f" % d_pick[0] if d_pick else "?", ", ".join("%s %s %.1f" % (chart[j]["code"], chart[j]["name"], cost[i][j]) for j in order)))
