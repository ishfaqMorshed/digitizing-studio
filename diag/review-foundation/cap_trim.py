"""Reviewer: where does the extra bull_cap trim come from? Runs p1 on bull_cap as delivered and with
the cap fabric's pull put back to 0.30 IN MEMORY (attribution only), and reports blocks per colour,
kinds of the item records, and where the extra block lies."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine, run_case

def run(tag, cap_pull=None, engine="engines/p1-foundation"):
    eng = load_engine(ROOT / engine, "cap_" + tag)
    if cap_pull is not None:
        eng.FABRICS["cap"]["pull"] = cap_pull
    kinds = []
    if hasattr(eng, "stitch_solid"):
        o = eng.stitch_colour
        def sc(*a, **k):
            items = o(*a, **k)
            kinds.append([(it["kind"], len(it["blocks"]), sorted(it)) for it in items])
            return items
        eng.stitch_colour = sc
    patches = []
    op = eng.uncovered_patches
    def up(m, blocks, fab, off=(0, 0)):
        r = op(m, blocks, fab, off)
        patches.append(len(r))
        return r
    eng.uncovered_patches = up
    sheet, plan = run_case(eng, "bull_cap", HERE / "cap" / tag)
    return sheet, plan, kinds, patches

res = {t: run(t, p, e) for t, p, e in (("baseline", None, "engines/baseline"), ("p1", None, "engines/p1-foundation"), ("p1_cap030", 0.30, "engines/p1-foundation"))}
for t, (sheet, plan, kinds, patches) in res.items():
    print("%-10s trims %d  blocks per colour %s  patch blocks from uncovered_patches %s" % (t, sheet["trims"], [(c["name"], len(c["blocks"])) for c in plan["colours"]], patches))
    for k in kinds:
        from collections import Counter
        print("            item kinds:", dict(Counter(x[0] for x in k)), "record keys:", k[0][2] if k else None)
# where is the block that p1 has and p1_cap030 has not
a, b = res["p1"][1], res["p1_cap030"][1]
for ca, cb in zip(a["colours"], b["colours"]):
    if len(ca["blocks"]) != len(cb["blocks"]):
        starts_b = {tuple(np.round(x[0], 1)) for x in cb["blocks"]}
        for blk in ca["blocks"]:
            arr = np.array(blk)
            if tuple(np.round(blk[0], 1)) not in starts_b:
                print("   extra/changed %s block: %d points, bbox x %.1f-%.1f y %.1f-%.1f mm (canvas), centre %s" % (ca["name"], len(blk), arr[:, 0].min(), arr[:, 0].max(), arr[:, 1].min(), arr[:, 1].max(), a["centre"]))
