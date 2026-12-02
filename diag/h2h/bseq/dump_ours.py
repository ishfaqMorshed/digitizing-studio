#!/usr/bin/env python3
"""Run Studio (digitize.py loaded read-only, functions wrapped in memory) and record what the plan alone does not
show: which shape every block comes from, which joins the Linker made, and every travel run laid inside a fill.

    .venv/bin/python diag/h2h/bseq/dump_ours.py tiger monogram [--engine path/to/digitize.py] [--tag name]

Writes out/h2h/x-bseq/ours_inst[_tag]/<case>_* (the engine's own files) and <case>_items.json.
The wrappers change nothing: the stitch plan is compared with out/h2h/ours/<case>_stitches.json at the end.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import bench

X = ROOT / "out" / "h2h" / "x-bseq"


def kind_of(c):
    if c.get("band"):
        return "keyline band"
    if c.get("ground"):
        return "ground"
    if c.get("whole"):
        return "letter on ground"
    return "line" if c["stroke"] else "solid"


def instrument(eng, log):
    sc, oi, Linker, Router = eng.stitch_colour, eng.order_items, eng.Linker, eng.Router
    dist = eng.dist
    cur = {}

    def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
        items, meta = [], []
        for c in comps:                                   # one shape at a time: the same result, but we learn which is which
            got = sc([c], later, fab, angle, warnings, name, text_reset, ctx)
            for blocks in got:
                items.append(blocks)
                meta.append(dict(kind=kind_of(c), area=round(float(c["area"]), 2), med=round(float(c["med"]), 2),
                                 length=round(float(c["length"]), 1), blocks=len(blocks), stitches=sum(len(b) for b in blocks)))
        cur.clear()
        cur.update(name=name, items=items, meta=meta)
        return items

    def order_items(items, pos):
        ident = {id(b): (i, k) for i, it in enumerate(items) for k, b in enumerate(it)}
        blocks, pos2 = oi(items, pos)
        cur["order"] = [ident[id(b)] for b in blocks]
        cur["ident"] = ident
        return blocks, pos2

    def link_blocks(blocks, own, cover):
        ident = cur.get("ident", {})
        src = [ident.get(id(b)) for b in blocks]
        rec = dict(name=cur.get("name"), items=cur.get("meta", []), joins=[], groups=[])
        if len(blocks) < 2:
            rec["groups"] = [[src[0]]] if blocks else []
            log["passes"].append(rec)
            return blocks
        lk, out, groups = Linker(own, cover), [blocks[0]], [[src[0]]]
        for i, b in enumerate(blocks[1:], 1):
            a = out[-1][-1]
            link = lk.route(a, b[0])
            j = dict(jump=round(dist(a, b[0]), 2), frm=src[i - 1], to=src[i], linked=link is not None,
                     a=[round(a[0], 2), round(a[1], 2)], b=[round(b[0][0], 2), round(b[0][1], 2)])
            if link is None:
                out.append(b)
                groups.append([src[i]])
            else:
                poly = [a] + list(link)
                j["len"] = round(sum(dist(p, q) for p, q in zip(poly, poly[1:])), 2)
                j["pts"] = [[round(p[0], 2), round(p[1], 2)] for p in poly]
                out[-1] = out[-1] + link[:-1] + b
                groups[-1].append(src[i])
            rec["joins"].append(j)
        rec["groups"] = groups
        log["passes"].append(rec)
        return out

    route0 = Router.route

    def route(self, a, b):
        r = route0(self, a, b)
        if r is not None and dist(a, b) >= 0.5:
            poly = [a] + list(r)
            log["fill_travel"].append([[round(p[0], 2), round(p[1], 2)] for p in poly])
        elif r is None:
            log["fill_travel_failed"].append([round(dist(a, b), 2), [round(a[0], 2), round(a[1], 2)], [round(b[0], 2), round(b[1], 2)]])
        return r

    eng.stitch_colour, eng.order_items, eng.link_blocks = stitch_colour, order_items, link_blocks
    Router.route = route


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--engine", default=str(ROOT / "digitize.py"))
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    out = X / ("ours_inst" + ("_" + a.tag if a.tag else ""))
    out.mkdir(parents=True, exist_ok=True)
    eng = bench.load_module(Path(a.engine), "digitize_inst")
    log = dict(passes=[], fill_travel=[], fill_travel_failed=[])
    instrument(eng, log)
    for case in common.cases(",".join(a.cases), "ours"):
        log["passes"], log["fill_travel"], log["fill_travel_failed"] = [], [], []
        args = dict(case["ours"])
        for k in ("width_mm", "height_mm"):
            if case.get(k):
                args[k] = case[k]
        import os
        if os.environ.get("BSEQ_NOBASE"):          # test: the engine's own switch, never lay one colour under the whole design
            args["base_fill"] = False
        t0 = time.time()
        sheet = eng.digitize(str(common.image_path(case)), str(out / case["name"]), **args)
        secs = round(time.time() - t0, 1)
        same = None
        ref = ROOT / "out" / "h2h" / "ours" / (case["name"] + "_stitches.json")
        if ref.exists():
            same = json.loads(ref.read_text())["colours"] == json.loads((out / (case["name"] + "_stitches.json")).read_text())["colours"]
        (out / (case["name"] + "_items.json")).write_text(json.dumps(dict(seconds=secs, same_plan_as_lead=same, **log)))
        joins = [j for p in log["passes"] for j in p["joins"]]
        print("%-10s %5.1fs  stitches %d trims %d  same plan as the lead's: %s  shapes %d  joins tried %d linked %d  fill travel runs %d failed %d" % (
            case["name"], secs, sheet["stitches"], sheet["trims"], same, sum(len(p["items"]) for p in log["passes"]),
            len(joins), sum(1 for j in joins if j["linked"]), len(log["fill_travel"]), len(log["fill_travel_failed"])), flush=True)


if __name__ == "__main__":
    main()
