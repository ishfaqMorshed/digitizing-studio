#!/usr/bin/env python3
"""Run a Digitizing Studio engine on the head-to-head cases. Run with this folder's Python:

    .venv/bin/python h2h/run_ours.py [--engine .] [--only tiger,fqs] [--out out/h2h/ours]

Per case: <case>_stitches.json, <case>.dst, <case>_worksheet.json (the engine's own files) and <case>_meta.json.
"""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ROOT))
import bench


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(common.ROOT))
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(common.OUT / "ours"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    engine = Path(a.engine).resolve()
    sys.path.insert(0, str(engine))
    eng = bench.load_module(engine / "digitize.py", "digitize")
    for case in common.cases(a.only, "ours"):
        t0 = time.time()
        try:
            args = dict(case["ours"])
            for k in ("width_mm", "height_mm"):
                if case.get(k):
                    args[k] = case[k]
            eng.digitize(str(common.image_path(case)), str(out / case["name"]), **args)
            secs = round(time.time() - t0, 1)
            st = bench.dst_stats(out / (case["name"] + ".dst"))
            sheet = json.loads((out / (case["name"] + "_worksheet.json")).read_text())
            meta = dict(seconds=secs, stats=st, warnings=sheet.get("warnings", []), notes=sheet.get("notes", []))
            print("%-12s %6d stitches %4d trims %2d colour changes  %5.1fs" % (
                case["name"], st["stitches"], st["trims"], st["colour_changes"], secs), flush=True)
        except BaseException as e:
            traceback.print_exc()
            meta = dict(error="%s: %s" % (type(e).__name__, e), seconds=round(time.time() - t0, 1))
            print("%-12s ERROR %s: %s" % (case["name"], type(e).__name__, e), flush=True)
        (out / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
