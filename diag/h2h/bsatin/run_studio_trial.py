#!/usr/bin/env python3
"""bsatin: run the scratch copy of the Studio engine (diag/h2h/bsatin/studio_trial/digitize.py) on head-to-head
cases. Output: out/h2h/x-bsatin/score/ours_trial/<case>_*  (the same files run_ours.py writes)."""
import argparse, json, sys, time, io, contextlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(ROOT))
import bench
ap = argparse.ArgumentParser()
ap.add_argument("--only", default="monogram")
ap.add_argument("--area", default="")
a = ap.parse_args()
out = ROOT / "out/h2h/x-bsatin/score/ours_trial"
out.mkdir(parents=True, exist_ok=True)
eng = bench.load_module(Path(__file__).resolve().parent / "studio_trial" / "digitize.py", "digitize_trial")
if a.area:
    eng.TURN_AREA = tuple(float(v) for v in a.area.split(","))
for case in common.cases(a.only, "ours"):
    eng.TURN_LOG.clear()
    args = dict(case["ours"])
    for k in ("width_mm", "height_mm"):
        if case.get(k):
            args[k] = case[k]
    t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        eng.digitize(str(common.image_path(case)), str(out / case["name"]), **args)
    secs = round(time.time() - t0, 1)
    st = bench.dst_stats(out / (case["name"] + ".dst"))
    (out / (case["name"] + "_meta.json")).write_text(json.dumps(dict(seconds=secs, stats=st)))
    base = bench.dst_stats(ROOT / "out/h2h/ours" / (case["name"] + ".dst"))
    tried = eng.TURN_LOG
    print("%-10s trial: %d stitches %d trims %.1fs | as it is: %d stitches %d trims | shapes tried as turning columns %d, taken %d (areas %s)" % (
        case["name"], st["stitches"], st["trims"], secs, base["stitches"], base["trims"], len(tried), sum(1 for t in tried if t["ok"]),
        [round(t["area"]) for t in tried if t["ok"]][:20]), flush=True)
