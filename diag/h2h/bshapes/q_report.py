"""Print, for each case, what Digitizer's quantize() does with every k-means candidate colour and why.
usage: <ED python> diag/h2h/bshapes/q_report.py saints bull [--verify] [--max-colors 12]
"""
import argparse
import json
import pickle
import time

import numpy as np

import bfront as bf

ap = argparse.ArgumentParser()
ap.add_argument("cases", nargs="+")
ap.add_argument("--verify", action="store_true")
ap.add_argument("--max-colors", type=int, default=None)
ap.add_argument("--upto", default="satinize")
ap.add_argument("--save", action="store_true")
a = ap.parse_args()

for name in a.cases:
    case = bf.case_by_name(name)
    t0 = time.time()
    res = bf.front_end(case, max_colors=a.max_colors, verify=a.verify, upto=a.upto)
    q = res["qlog"]
    print("=" * 100)
    print("%s  %.1f x %.1f mm  mm/px %.4f  work %s  smooth_mm %.3f  max_colors %d  k=%d  flat sample share %.2f  (%.1fs)" % (
        name, res["w_mm"], res["h_mm"], res["mm_per_px"], res["work_wh"], res["smooth"], res["max_colors"], q["k"], q["flat_share"], time.time() - t0))
    if a.verify:
        print("  replica identical to pipeline.analyse:", res.get("verified"), res.get("an_counts"))
    for d in q["decisions"]:
        print("  cand %2d %s Lab(%5.1f %5.1f %5.1f) share %7.4f  %-5s %s" % (d["i"], d["rgb"], *d["lab"], d["share"], d["verdict"], d["why"]))
    pal = res["palette"]
    lab = res["labels"]
    tot = float((lab >= 0).sum())
    print("  final palette (background label %s):" % res["background"])
    for i, c in enumerate(pal):
        print("    %d %s  %5.1f%% of stitched area" % (i, bf.hexof(c), 100 * (lab == i).sum() / max(tot, 1)))
    if a.upto != "trace":
        kinds = {}
        for r in res.get("regions", []):
            kinds[r.kind] = kinds.get(r.kind, 0) + 1
        print("  specks dropped (<%.1f mm2): %d   halos dropped: %d   background areas left as fabric: %d, stitched: %d   islands absorbed: %d" % (
            bf.shapes.MIN_AREA_MM2, res["dropped_specks"], len(res.get("halos", [])), len(res.get("bg_left_as_fabric", [])), res.get("bg_stitched", 0), res["simplified"]))
        print("  regions:", kinds, " text lines:", len(res.get("text", [])))
    if a.save:
        keep = {k: v for k, v in res.items() if k not in ("regions", "text", "settings")}
        if "regions" in res:
            keep["regions"] = [(r.color, r.poly, r.kind, r.width, getattr(r, "text_line", None), list(r.notes)) for r in res["regions"]]
        with open(bf.OUT / (name + ("_c%d" % a.max_colors if a.max_colors else "") + "_front.pkl"), "wb") as f:
            pickle.dump(keep, f)
