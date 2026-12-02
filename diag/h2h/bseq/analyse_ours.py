#!/usr/bin/env python3
"""Exact trim attribution for Studio from the instrumented run (out/h2h/x-bseq/ours_inst/<case>_items.json)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
res = {}
tag = ""
args = [a for a in sys.argv[1:] if not a.startswith("--tag=")]
for a in sys.argv[1:]:
    if a.startswith("--tag="):
        tag = "_" + a.split("=", 1)[1]
for case in args:
    D = json.loads((lib.X / ("ours_inst" + tag) / (case + "_items.json")).read_text())
    tot = dict(shapes=0, joins=0, linked=0, link_mm=0.0, trims_between=0, trims_inside=0, linked_between=0, linked_inside=0)
    bd, idn = [], []
    small = dict(lt0_8=0, lt2=0, lt4=0)
    kinds = {}
    trim_kind = {}
    tiny_to = 0
    unl_lt2 = unl_lt3 = 0
    per_pass = []
    for p in D["passes"]:
        items = p["items"]
        tot["shapes"] += len(items)
        for it in items:
            k = kinds.setdefault(it["kind"], dict(shapes=0, blocks=0, stitches=0))
            k["shapes"] += 1; k["blocks"] += it["blocks"]; k["stitches"] += it["stitches"]
            if it["area"] < 0.8: small["lt0_8"] += 1
            if it["area"] < 2.0: small["lt2"] += 1
            if it["area"] < 4.0: small["lt4"] += 1
        pp = dict(name=p["name"], shapes=len(items), joins=len(p["joins"]), linked=0, trims_between=0, trims_inside=0)
        for j in p["joins"]:
            tot["joins"] += 1
            same = j["frm"] is not None and j["to"] is not None and j["frm"][0] == j["to"][0]
            if j["linked"]:
                tot["linked"] += 1; tot["link_mm"] += j["len"]; pp["linked"] += 1
                tot["linked_inside" if same else "linked_between"] += 1
            else:
                tot["trims_inside" if same else "trims_between"] += 1
                pp["trims_inside" if same else "trims_between"] += 1
                (idn if same else bd).append(j["jump"])
                kd = items[j["to"][0]]["kind"] if j["to"] else "?"
                tk = trim_kind.setdefault(kd, dict(between=0, inside=0))
                tk["inside" if same else "between"] += 1
                if j["jump"] <= 2.0: unl_lt2 += 1
                if j["jump"] < 3.0: unl_lt3 += 1
        per_pass.append(pp)
    b = lambda d, lo, hi: sum(1 for v in d if lo <= v < hi)
    out = dict(seconds=D["seconds"], same_plan=D["same_plan_as_lead"], shapes=tot["shapes"], joins_tried=tot["joins"], linked=tot["linked"],
               linked_between_shapes=tot["linked_between"], linked_inside_shape=tot["linked_inside"], link_mm=round(tot["link_mm"]),
               trims_between_shapes=tot["trims_between"], between_lt3=b(bd, 0, 3), between_3_10=b(bd, 3, 10), between_ge10=b(bd, 10, 1e9),
               trims_inside_shape=tot["trims_inside"], inside_lt3=b(idn, 0, 3), inside_3_10=b(idn, 3, 10), inside_ge10=b(idn, 10, 1e9),
               unlinked_jump_le2=unl_lt2, unlinked_jump_lt3=unl_lt3,
               shapes_under_0_8mm2=small["lt0_8"], shapes_under_2mm2=small["lt2"], shapes_under_4mm2=small["lt4"],
               kinds=kinds, trims_by_kind_of_next_shape=trim_kind, fill_travel_runs=len(D["fill_travel"]),
               fill_travel_mm=round(sum(sum(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 for (x0, y0), (x1, y1) in zip(t, t[1:])) for t in D["fill_travel"])),
               per_pass=per_pass)
    res[case] = out
    print("==", case)
    for k, v in out.items():
        if k == "per_pass":
            for pp in v:
                print("      pass %-12s shapes %4d joins %4d linked %4d trims between %4d inside %4d" % (pp["name"], pp["shapes"], pp["joins"], pp["linked"], pp["trims_between"], pp["trims_inside"]))
        else:
            print("   %-28s %s" % (k, v))
(lib.X / ("ours_attribution%s.json" % tag)).write_text(json.dumps(res, indent=1))
