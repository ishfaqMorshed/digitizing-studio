#!/usr/bin/env python3
"""vdigitizer (checker): score my result folders with the harness's own ruler (h2h/score.py: score()), into MY files.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 .venv/bin/python diag/h2h/vdigitizer/vscore.py --sides blend,shapes [--cases a,b] [--reuse theirs]

Reads  out/h2h/x-vdigitizer/<side>/<case>_stitches.json (+ .dst)
Writes out/h2h/x-vdigitizer/metrics.json and out/h2h/x-vdigitizer/frames/<case>.json (+ <case>_art.png).
The lead's out/h2h/metrics.json and out/h2h/frames are only read (their 'ours', 'theirs', 'hand' rows are copied in so that
tables and render labels can show them next to mine). Extra columns of my own, read from the DST the same way
bench.dst_stats does: short_n (stitches under 0.5 mm), under03_pct, zero_n (under 0.05 mm), steps_n.
"""
import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

REAL = common.OUT
MY = REAL / "x-vdigitizer"
common.OUT = MY                     # score() looks for <OUT>/<side>/<case>_stitches.json
import numpy as np  # noqa: E402
import pyembroidery as pe  # noqa: E402
import score as S  # noqa: E402


def sha(f):
    import hashlib
    return hashlib.sha1(f.read_bytes()).hexdigest() if f.exists() else None


def dst_extra(path):
    p = pe.read(str(path))
    steps, prev = [], None
    for x, y, c in p.stitches:
        if c & pe.COMMAND_MASK == pe.STITCH:
            if prev is not None:
                steps.append(math.hypot(x - prev[0], y - prev[1]) / 10)
            prev = (x, y)
        else:
            prev = None
    s = np.array(steps) if steps else np.array([0.0])
    return dict(steps_n=int(len(s)), short_n=int((s < 0.5).sum()), under03_pct=round(100 * float((s < 0.3).mean()), 2), zero_n=int((s < 0.05).sum()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sides", required=True)
    ap.add_argument("--cases", default="")
    ap.add_argument("--reuse", default="", help="use the scale and shift of this side (already in my frames) instead of fitting")
    a = ap.parse_args()
    (MY / "frames").mkdir(parents=True, exist_ok=True)
    mfile = MY / "metrics.json"
    results = json.loads(mfile.read_text()) if mfile.exists() else {}
    lead = json.loads((REAL / "metrics.json").read_text())
    for case in common.cases(a.cases):
        name = case["name"]
        real = json.loads((REAL / "frames" / (name + ".json")).read_text())
        ff = MY / "frames" / (name + ".json")
        fr = json.loads(ff.read_text()) if ff.exists() else real
        for k, v in real["sides"].items():
            fr["sides"].setdefault(k, v)
        art = MY / "frames" / (name + "_art.png")
        if not art.exists():
            shutil.copy(REAL / "frames" / (name + "_art.png"), art)
        row = results.setdefault(name, {})
        for k, v in lead.get(name, {}).items():
            row.setdefault(k, v)
        for side in a.sides.split(","):
            if not (MY / side / (name + "_stitches.json")).exists():
                continue
            t0 = time.time()
            same = side != "base" and all(sha(MY / side / (name + e)) == sha(MY / "base" / (name + e)) for e in ("_stitches.json", ".dst")
                                          if (MY / "base" / (name + e)).exists()) and (MY / "base" / (name + ".dst")).exists()
            if same and "base" in row and "base" in fr["sides"] and not a.reuse:      # byte-identical to my baseline run: same numbers
                row[side] = dict(row["base"], same_as_base=True)
                fr["sides"][side] = fr["sides"]["base"]
                print("%-12s %-12s identical to my baseline run" % (name, side), flush=True)
                ff.write_text(json.dumps(fr, indent=1))
                mfile.write_text(json.dumps(results, indent=1))
                continue
            try:
                m, frame = S.score(case, side, fr["sides"].get(a.reuse) if a.reuse else None)
                m.update(dst_extra(MY / side / (name + ".dst")))
            except BaseException as e:
                import traceback
                traceback.print_exc()
                m, frame = dict(error="scoring failed: %s: %s" % (type(e).__name__, e)), None
            row[side] = m
            if frame:
                fr["sides"][side] = frame
            print("%-12s %-12s %s  (%.0fs)" % (name, side, m.get("error") or "  ".join("%s=%s" % (c[:14], m.get(c)) for c in (
                "threads", "stitches", "trims", "bare_pct", "edge_lost_pct", "short_stitch_pct", "edge_wobble_mm", "colour_err_art")), time.time() - t0), flush=True)
            ff.write_text(json.dumps(fr, indent=1))
            mfile.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
