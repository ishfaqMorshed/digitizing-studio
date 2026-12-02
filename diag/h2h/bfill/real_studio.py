#!/usr/bin/env python3
"""Real designs through the WHOLE Studio engine with its tatami row generator replaced in memory
(digitize.py is not touched).

    .venv/bin/python diag/h2h/bfill/real_studio.py fqs,bull [twill,hand]

Writes out/h2h/x-bfill/real/st_<variant>/<case>_stitches.json, .dst, ... (the engine's own files).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import bench
import digitize as dz
import lab_studio

REAL = common.OUT / "x-bfill" / "real"


def main():
    only = sys.argv[1]
    variants = sys.argv[2].split(",") if len(sys.argv) > 2 else ["twill", "hand"]
    for case in common.cases(only, "ours"):
        for v in variants:
            out = REAL / ("st_" + v)
            out.mkdir(parents=True, exist_ok=True)
            dz.section_points = lab_studio.section_points_variant(v)
            t0 = time.time()
            try:
                args = dict(case["ours"])
                for k in ("width_mm", "height_mm"):
                    if case.get(k):
                        args[k] = case[k]
                dz.digitize(str(common.image_path(case)), str(out / case["name"]), **args)
            finally:
                dz.section_points = lab_studio.ORIG
            secs = round(time.time() - t0, 1)
            st = bench.dst_stats(out / (case["name"] + ".dst"))
            (out / (case["name"] + "_meta.json")).write_text(json.dumps(dict(seconds=secs, stats=st)))
            print("%-8s st_%-6s stitches %6d trims %3d short %.2f%% longest %.1f  %.1fs" % (
                case["name"], v, st["stitches"], st["trims"], st["short_stitch_pct"], st["longest_stitch_mm"], secs), flush=True)


if __name__ == "__main__":
    main()
