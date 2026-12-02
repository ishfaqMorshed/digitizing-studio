#!/usr/bin/env python3
"""Guard for flat artwork: work on complex artwork must leave flat logos EXACTLY as they are.

    python flat_guard.py --engine engines/<name>            check an engine against the frozen stitch plans
    python flat_guard.py --engine engines/<name> --freeze   (maintainer only) store this engine's plans as the reference

Runs every case of bench_ref/cases.json and the flat cases of bench_ref/cases_holdout.json through the
engine and compares the SHA-256 of each stitch plan (<case>_stitches.json) with bench_ref/flat_guard.json.
A stitch plan is the full list of needle points in order, so "same hash" means the machine file is the
same stitch for stitch. Two hold-out cases are deliberately left out of the identity check because their
input is degraded artwork (saints_half, saints_jpg75): for those use
    python bench_holdout.py --engine engines/<name> --out out/holdout/<name> --only saints_half,saints_jpg75
and compare with the reference numbers (they may change, they must not get worse).
Exit code 0 only if every case is identical.
"""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import bench

ROOT = Path(__file__).resolve().parent
REF = ROOT / "bench_ref"
LOOSE = {"saints_half", "saints_jpg75"}


def cases():
    out = list(json.loads((REF / "cases.json").read_text()))
    out += [c for c in json.loads((REF / "cases_holdout.json").read_text()) if c["name"] not in LOOSE]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    engine = Path(a.engine).resolve()
    sys.path.insert(0, str(engine))
    eng = bench.load_module(engine / "digitize.py", "digitize")
    only = {x for x in a.only.split(",") if x}
    ref_file = REF / "flat_guard.json"
    ref = json.loads(ref_file.read_text()) if ref_file.exists() else {}
    got, bad = {}, 0
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases():
            if only and case["name"] not in only:
                continue
            try:
                eng.digitize(str(ROOT / case["image"]), str(Path(tmp) / case["name"]), **case["args"])
                got[case["name"]] = hashlib.sha256((Path(tmp) / (case["name"] + "_stitches.json")).read_bytes()).hexdigest()
            except BaseException as e:
                got[case["name"]] = "ERROR %s: %s" % (type(e).__name__, e)
            if not a.freeze:
                same = got[case["name"]] == ref.get(case["name"])
                bad += not same
                print("%-14s %s" % (case["name"], "identical" if same else "DIFFERENT  (%s)" % got[case["name"]][:60]))
    if a.freeze:
        ref.update(got)
        ref_file.write_text(json.dumps(ref, indent=1))
        print("frozen %d stitch plans from %s" % (len(got), engine))
        return 0
    print("\n%s" % ("ALL IDENTICAL: flat artwork is untouched" if not bad else "%d case(s) changed: flat artwork must stay stitch-for-stitch the same" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
