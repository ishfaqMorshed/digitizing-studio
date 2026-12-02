#!/usr/bin/env python3
"""Does Digitizer give the same numbers on this Mac as its history records for the Windows PC?

History (CLAUDE.md, PROJECT_HISTORY.md section 6, left chest, Tajima): tiger 124 thread cuts with
the one-go outline route, 119 with the old order; needle travel 1,400 mm against 1,467; the saved
Tiger design had 30,589 stitches (card info written on the Windows PC on 2026-11-05).

Same measurement as devtools/cmp4.py (copied here, absolute paths, nothing written into the
Digitizer folder), for the tiger only, route off then on, plus a rebuild of the Windows-made
Tiger.edp. Imports the real package read-only.
"""
import json
import math
import sys
import time
from pathlib import Path

ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
from digitizer import pipeline, project, stitches  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / "out" / "h2h" / "x-product"


def measure(job, proj):
    runs = [p for oid in proj["sequence"] if oid in job.objects for _t, p, *_ in job.objects[oid]["sewn"]]
    D = [math.dist(x[-1], y[0]) for x, y in zip(runs, runs[1:])]
    return dict(stitches=job.stats["stitches"], cuts=job.stats["trims"], over10=sum(x > 10 for x in D),
                over25=sum(x > 25 for x in D), travel_mm=round(sum(D)))


def main():
    res = {"defaults": dict(ROUTE_SATIN=getattr(stitches, "ROUTE_SATIN", None),
                            ROUTE_CHOICE=getattr(pipeline, "ROUTE_CHOICE", None), PLAN_STYLE=getattr(pipeline, "PLAN_STYLE", None))}
    print("defaults:", res["defaults"], flush=True)
    art = ED / "showcase" / "ismail-logos" / "artwork" / "tiger.png"
    default_route = stitches.ROUTE_SATIN
    for routed in (False, True):
        stitches.ROUTE_SATIN = routed
        pipeline._PLANS.clear()
        an = pipeline.analyse(art, "left-chest", "tajima")
        proj = project.from_analysis(an, art)
        t = time.time()
        job = project.build(proj, project.Cache())
        m = measure(job, proj)
        m["build_s"] = round(time.time() - t, 1)
        res["route" if routed else "old"] = m
        print("tiger %-5s %s" % ("route" if routed else "old", m), flush=True)
    stitches.ROUTE_SATIN = default_route
    pipeline._PLANS.clear()
    proj = project.load_file(ED / "output" / "app" / "projects" / "Tiger.edp")
    job = project.build(proj, project.Cache())
    res["Tiger.edp rebuilt on Mac"] = measure(job, proj)
    print("Tiger.edp (made on Windows, 30,589 stitches there) rebuilt here:", res["Tiger.edp rebuilt on Mac"], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mac_repro.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
