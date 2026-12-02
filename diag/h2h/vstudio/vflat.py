#!/usr/bin/env python3
"""checker vstudio: the flat-guard cases (bench_ref/cases.json + the identity cases of cases_holdout.json) through the
scratch engine WITH the results kept, so that a changed case can be measured and drawn before and after.
flat_guard.py itself only says identical / DIFFERENT (it works in a temporary folder).

    VSTUDIO=... .venv/bin/python diag/h2h/vstudio/vflat.py <variant> [--only saints_70,bull_80] [--score]

Writes out/h2h/x-vstudio/flat/<variant>/<case>_* and, with --score, out/h2h/x-vstudio/flat_metrics.json
({variant: {case: metrics}}, scored with the functions of h2h/score.py against the case's own artwork and size).
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import bench
import common
import flat_guard
import score

OUT = common.OUT / "x-vstudio"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant")
    ap.add_argument("--only", default="")
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    out = OUT / "flat" / a.variant
    out.mkdir(parents=True, exist_ok=True)
    ref = json.loads((ROOT / "bench_ref" / "flat_guard.json").read_text())
    engine = ROOT / "diag" / "h2h" / "vstudio" / "engine"
    eng = None if a.no_run else bench.load_module(engine / "digitize.py", "digitize")
    mf = OUT / "flat_metrics.json"
    M = json.loads(mf.read_text()) if mf.exists() else {}
    M.setdefault(a.variant, {})
    bad = 0
    for case in flat_guard.cases():
        name = case["name"]
        if only and name not in only:
            continue
        t0 = time.time()
        if eng:
            eng.digitize(str(ROOT / case["image"]), str(out / name), **case["args"])
            (out / (name + "_meta.json")).write_text(json.dumps(dict(seconds=round(time.time() - t0, 1))))
        h = hashlib.sha256((out / (name + "_stitches.json")).read_bytes()).hexdigest()
        st = bench.dst_stats(out / (name + ".dst"))
        same = h == ref.get(name)
        bad += not same
        line = "%-14s %-9s %6d stitches %4d trims %2d colour changes" % (name, "identical" if same else "DIFFERENT", st["stitches"], st["trims"], st["colour_changes"])
        if a.score:
            m, frame = score.score(dict(case), "x-vstudio/flat/" + a.variant)
            m["sha"], m["identical_to_frozen"], m["frame"] = h, same, frame
            M[a.variant][name] = m
            line += "  bare=%s wobble=%s lost=%s extra=%s colour_err_art=%s" % (m.get("bare_pct"), m.get("edge_wobble_mm"), m.get("edge_lost_pct"), m.get("edge_extra_pct"), m.get("colour_err_art"))
            mf.write_text(json.dumps(M, indent=1))
        print(line, flush=True)
    print("%d case(s) changed" % bad)


if __name__ == "__main__":
    main()
