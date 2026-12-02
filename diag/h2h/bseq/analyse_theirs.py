#!/usr/bin/env python3
"""Exact trim attribution for Digitizer from its own per-object record (out/h2h/x-bseq/theirs_<case>_objects.json)."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib
res = {}
for case in sys.argv[1:]:
    D = json.loads((lib.X / ("theirs_%s_objects.json" % case)).read_text())
    objs = D["objects"]
    n_tr = between = inside = colour = joined = joined_walk = 0
    walks = walk_mm = links = link_mm = 0
    long_links = []
    prev_rgb, prev_end = None, None
    between_d, inside_d = [], []
    worst = []
    for o in objs:
        ins = 0
        for k, r in enumerate(o["runs"]):
            pts, lab = r["pts"], r["lab"]
            if r["trim"]:
                n_tr += 1
                if k == 0:
                    if prev_rgb is not None and o["rgb"] != prev_rgb:
                        colour += 1
                    elif prev_rgb is None:
                        pass                                      # the very first run
                    else:
                        between += 1
                        between_d.append(math.dist(prev_end, pts[0]))
                else:
                    inside += 1
                    ins += 1
                    inside_d.append(math.dist(prev_end, pts[0]))
            elif k == 0:
                joined += 1
                joined_walk += int("walk" in lab[:12])
            # walks and plain links inside this run
            i = 1
            while i < len(pts):
                if lab[i] in ("walk", "link"):
                    j = i
                    L = 0.0
                    while j < len(pts) and lab[j] == lab[i]:
                        L += math.dist(pts[j - 1], pts[j])
                        j += 1
                    if lab[i] == "walk":
                        walks += 1; walk_mm += L
                    else:
                        links += 1; link_mm += L
                        if L > 2.05:
                            long_links.append(round(L, 2))
                    i = j
                else:
                    i += 1
            prev_end = pts[-1]
        prev_rgb = o["rgb"]
        worst.append((ins, o["id"], o["kind"], o["area"]))
    worst.sort(reverse=True)
    kinds = {}
    for o in objs:
        k = kinds.setdefault(o["kind"], dict(objects=0, inside_trims=0, runs=0))
        k["objects"] += 1; k["runs"] += len(o["runs"]); k["inside_trims"] += sum(1 for r in o["runs"][1:] if r["trim"])
    b = lambda d, lo, hi: sum(1 for v in d if lo <= v < hi)
    out = dict(trims_total=D["stats"]["trims"], runs_with_trim=n_tr, objects=len(objs), colour_starts=colour + 1,
               between_objects=between, between_lt3=b(between_d, 0, 3), between_3_10=b(between_d, 3, 10), between_ge10=b(between_d, 10, 1e9),
               inside_object=inside, inside_lt3=b(inside_d, 0, 3), inside_3_10=b(inside_d, 3, 10), inside_ge10=b(inside_d, 10, 1e9),
               objects_joined_without_trim=joined, of_which_by_hidden_walk=joined_walk,
               hidden_walks=walks, hidden_walk_mm=round(walk_mm), plain_links=links, plain_link_mm=round(link_mm), plain_links_over_2mm=len(long_links),
               kinds=kinds, most_inside_trims=worst[:6], dropped_specks=D["dropped"], merged_flecks=D["simplified"], text_lines=D["text_lines"])
    res[case] = out
    print("==", case)
    for k, v in out.items():
        print("   %-28s %s" % (k, v))
(lib.X / "theirs_attribution.json").write_text(json.dumps(res, indent=1))
