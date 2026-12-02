#!/usr/bin/env python3
"""Where do the stitches under 0.5 mm in a stitch plan come from, and what does the edge look like without the
fill-row link stitches?  Works on the delivered plans only (no engine is run).

    .venv/bin/python diag/h2h/vcritic/nolinks.py fqs badge ...

A 'link' is a stitch under 0.5 mm whose two neighbours are both 1 mm or longer and run in opposite directions
(a fill row ends, the needle steps along the edge, the next row runs back).
Writes out/h2h/x-vcritic/nolinks/<case>_stitches.json: the Digitizer plan with each link removed (the next row starts
from the previous row's end point, the way a shared needle point works), to be measured with myscore.py thick.
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"


def classify(b):
    a = np.array(b, float)
    v = np.diff(a, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    kinds = np.full(len(L), "", dtype=object)
    for i in np.nonzero(L < 0.5)[0]:
        if L[i] < 0.005:
            kinds[i] = "zero"
            continue
        p = i - 1
        while p >= 0 and L[p] < 0.005:
            p -= 1
        n = i + 1
        while n < len(L) and L[n] < 0.005:
            n += 1
        if p < 0 or n >= len(L):
            kinds[i] = "run end"
            continue
        cos_pn = float((v[p] * v[n]).sum() / max(L[p] * L[n], 1e-9))
        if L[p] >= 1.0 and L[n] >= 1.0 and cos_pn < -0.5:
            kinds[i] = "link"
        elif (L[p] >= 1.0) != (L[n] >= 1.0):
            kinds[i] = "next to one long stitch"
        elif L[p] >= 1.0 and L[n] >= 1.0:
            kinds[i] = "between long stitches, same way"
        else:
            kinds[i] = "among short stitches"
    return L, kinds


def main():
    out = OUT / "x-vcritic" / "nolinks"
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    for name in sys.argv[1:]:
        for side in ("theirs", "ours"):
            plan = json.loads((OUT / side / (name + "_stitches.json")).read_text())
            tot = short = 0
            count = {}
            new_cols = []
            removed = 0
            for c in plan["colours"]:
                nb = []
                for b in c["blocks"]:
                    if len(b) < 3:
                        nb.append(b)
                        tot += max(0, len(b) - 1)
                        continue
                    L, kinds = classify(b)
                    tot += len(L)
                    short += int((L < 0.5).sum())
                    for k in kinds[kinds != ""]:
                        count[k] = count.get(k, 0) + 1
                    drop = {int(i) + 1 for i in np.nonzero(kinds == "link")[0]}       # drop the far end of each link
                    removed += len(drop)
                    nb.append([p for j, p in enumerate(b) if j not in drop])
                new_cols.append(dict(c, blocks=nb))
            res.setdefault(name, {})[side] = dict(stitches=tot, under_05=short, under_05_pct=round(100.0 * short / max(1, tot), 2), kinds=count,
                                                  link_share_of_short_pct=round(100.0 * count.get("link", 0) / max(1, short), 1))
            print("%-12s %-7s %6d stitches, %5d under 0.5 mm (%.2f %%): %s  -> links are %.1f %% of the short stitches" % (
                name, side, tot, short, 100.0 * short / max(1, tot), dict(sorted(count.items(), key=lambda t: -t[1])), 100.0 * count.get("link", 0) / max(1, short)))
            if side == "theirs":
                (out / (name + "_stitches.json")).write_text(json.dumps(dict(colours=new_cols)))
                (out / "frame_from.txt").write_text("theirs")
                left = sum(max(0, len(b) - 1) for c in new_cols for b in c["blocks"])
                print("             without links: %d stitches (%.1f %% fewer)" % (left, 100.0 * (tot - left) / max(1, tot)))
    (OUT / "x-vcritic" / "short_sources.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
