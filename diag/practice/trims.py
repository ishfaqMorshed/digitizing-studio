"""Trim audit: the gap each trim jumps over, per pass; and how many trims a 'no trim under X mm' rule would save."""
import json, sys, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out/bench/baseline"
for case in (sys.argv[2].split(",") if len(sys.argv) > 2 else ["saints", "bull", "frog", "bull_cap"]):
    d = json.loads((out / (case + "_stitches.json")).read_text())
    gaps, per = [], []
    for n, c in enumerate(d["colours"], 1):
        g = [math.dist(a[-1], b[0]) for a, b in zip(c["blocks"], c["blocks"][1:])]
        gaps += g
        tiny = sum(1 for b in c["blocks"] if len(b) < 30)
        per.append("%d:%s blocks %d (gaps <2mm %d, <4mm %d; blocks under 30 stitches %d)" % (n, c["name"], len(c["blocks"]), sum(x < 2 for x in g), sum(x < 4 for x in g), tiny))
    gaps = np.array(gaps) if gaps else np.array([0.0])
    nb = sum(len(c["blocks"]) for c in d["colours"])
    print("%s: blocks(trims) %d, passes %d, threads %d; same-colour gaps: n %d  <1mm %d  <2mm %d  <3mm %d  <5mm %d  median %.1f mm" % (
        case, nb, len(d["colours"]), len({tuple(c["rgb"]) for c in d["colours"]}), len(gaps), (gaps < 1).sum(), (gaps < 2).sum(), (gaps < 3).sum(), (gaps < 5).sum(), np.median(gaps)))
    for p in per:
        print("    " + p)
