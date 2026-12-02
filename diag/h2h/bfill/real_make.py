#!/usr/bin/env python3
"""Real designs through the WHOLE Digitizer engine with the fill row-turn switched (in memory only).

    <ED python> diag/h2h/bfill/real_make.py fqs,badge,bull [asis,shared,...]

Writes out/h2h/x-bfill/real/<variant>/<case>_stitches.json, .dst, _meta.json (the form h2h/score.py reads).
Extra variants:
    shared_clean   shared row ends + needle points closer than 0.3 mm merged after sequencing (joins between
                   pieces no longer put two penetrations in one hole) + lock stitches 0.7 mm instead of 0.5 mm
    hybrid[_clean] the link stitch between rows is kept only where it is 0.5 mm or longer
    pack           hybrid_clean + the hidden-walk planner (pipeline.Hider) draws stitching 0.8 mm wide instead of 0.5
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edlib
from edlib import common, pipeline, stitches, threads

import numpy as np

REAL = common.OUT / "x-bfill" / "real"
ORIG_LOCK = stitches.lock


def lock_clean(path, tie_in=True, tie_off=True, length=0.7):
    """Lock stitches of 0.7 mm on a run whose doubled needle points were merged first."""
    out = [path[0]]
    for p in path[1:]:
        if math.dist(out[-1], p) >= 0.3:
            out.append(p)
    if len(out) == 1 and len(path) > 1:
        out.append(path[-1])
    elif len(out) > 1 and out[-1] != path[-1]:
        # keep the true end point: move the last kept point onto it if it is closer than 0.3 mm
        if math.dist(out[-1], path[-1]) < 0.3:
            out[-1] = path[-1]
    return ORIG_LOCK(out, tie_in, tie_off, length)


def main():
    only = sys.argv[1]
    variants = sys.argv[2].split(",") if len(sys.argv) > 2 else ["asis", "shared"]
    charts = threads.Charts(common.OUT / "x-bfill" / "thread-charts")
    for case in common.cases(only, "theirs"):
        for v in variants:
            turn = "shared" if v.startswith("shared") else ("hybrid" if v.startswith("hybrid") or v == "pack" else v)
            edlib.install(turn)
            if v.endswith("_clean") or v == "pack":
                stitches.lock = lock_clean
            H0 = pipeline.Hider.__init__
            if v == "pack":   # the walk planner draws the stitching 0.8 mm wide instead of 0.5 (it no longer has the edge links to lean on)
                pipeline.Hider.__init__ = lambda self, tops, line_w=0.8, margin=0.4: H0(self, tops, line_w, margin)
            try:
                an, proj, job, secs = edlib.run_case(case, charts)
            finally:
                edlib.uninstall()
                stitches.lock = ORIG_LOCK
                pipeline.Hider.__init__ = H0
            edlib.write_plan(an, proj, job, REAL / v, case["name"], secs)
            L = np.array([x[3] for x in edlib.dst_lengths(job)])
            print("%-8s %-13s stitches %6d  trims %3d  under 0.5 mm %5.2f %%  under 0.3 mm %5.2f %%  zero %4d  longest %.2f  %.1fs" % (
                case["name"], v, job.stats["stitches"], job.stats["trims"], 100 * (L < 0.5).mean(), 100 * (L < 0.3).mean(),
                int((L < 1e-9).sum()), L.max(), secs), flush=True)


if __name__ == "__main__":
    main()
