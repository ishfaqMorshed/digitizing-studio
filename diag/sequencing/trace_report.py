import pickle, sys, math
import numpy as np
from collections import Counter
case = sys.argv[1]
tr = pickle.load(open("diag/sequencing/trace/%s_trace.pkl" % case, "rb"))
def dist(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])
print("outline flags:", {tr["pal"][k]: v for k, v in tr["outline"].items()})
print("total area mm2:", {tr["pal"][k]: round(v, 1) for k, v in tr["total"].items()})
tot_items = tot_pre = tot_fin = 0
for n, (p, links) in enumerate(zip(tr["passes"], tr["links"])):
    comps = p["comps"]
    kinds = Counter(("outer" if c["outer"] else "stroke") if c["stroke"] else "solid" for c in comps)
    n_item_blocks = [len(it) for it in p["items"]]
    multi = [(p["item_comp"][i], len(it)) for i, it in enumerate(p["items"]) if len(it) > 1]
    fin = p.get("final", [])
    tot_items += len(p["items"]); tot_pre += len(p["ordered"]); tot_fin += len(fin)
    print("\npass %d %-8s %s comps=%d %s  items=%d  blocks_before_link=%d  after_link=%d  (linked %d of %d gaps)" % (
        n, p["name"], tuple(p["rgb"]), len(comps), dict(kinds), len(p["items"]), len(p["ordered"]), len(fin),
        sum(1 for l in links if l["linked"]), len(links)))
    if multi:
        print("   items with >1 block (comp idx, nblocks):", multi, " extra blocks inside items:", sum(k - 1 for _, k in multi))
    reasons = Counter()
    for l in links:
        if l["linked"]:
            reasons["linked"] += 1
        elif l["forbidden"]:
            key = "forbidden:" + ("start " if l["forb_start"] else "") + ("end " if l["forb_end"] else "") + ("mid" if l["forb_mid"] else "")
            reasons[key] += 1
        elif l["own_mm"] > 6:
            reasons["own>6mm"] += 1
        elif l["length"] > 15:
            reasons["len>15mm"] += 1
        else:
            reasons["?"] += 1
    print("   link outcomes:", dict(reasons))
    for l in links:
        if not l["linked"]:
            print("      trim gap %.1f mm  forb(start/mid/end)=%d/%d/%d own=%.1fmm routelen=%.1f  a=(%.1f,%.1f) b=(%.1f,%.1f)" % (
                l["d"], l["forb_start"], l["forb_mid"], l["forb_end"], l["own_mm"], l["length"], l["a"][0], l["a"][1], l["b"][0], l["b"][1]))
print("\nTOTAL items=%d blocks_before_link=%d final=%d" % (tot_items, tot_pre, tot_fin))
