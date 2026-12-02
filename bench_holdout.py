#!/usr/bin/env python3
"""Hold-out runs: the cases of bench_ref/cases_holdout.json, scored by bench.py's own functions.

    python bench_holdout.py --engine engines/<name> --out out/holdout/<name> [--only saints_70,bull_80]
                            [--main out/bench/<name>]

bench.py reads its case list from bench_ref/cases.json only; this wrapper runs the hold-out list
through the same engine call and the same bench.score(), and writes the same files into --out
(metrics.json, <case>_bench_preview.png, <case>_bench_match.png, close-ups <case>__<crop>.png), so
qa.py --run <out> works on the result. Nothing is tuned on these cases: they exist to catch rules
that only work for one artwork at one size.

On top of the benchmark columns it runs three checks that need no threshold:
  input    the input file is the frozen copy (SHA-256 stored in the case list);
  threads  the stitch plan uses as many thread colours as the reference artwork has colours;
  text     (case saints_text) wording that cannot be re-set is IGNORED WITH A WARNING: the worksheet
           carries a warning about it and the stitch plan is identical to a run without the option.
With --main (a bench.py run of the same engine) it also prints how far each case that names a main
case in its "like" field (rotated, half-size, JPEG, text) moved from it.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import bench

ROOT = Path(__file__).resolve().parent
REF = ROOT / "bench_ref"
CASES = REF / "cases_holdout.json"
DELTA_COLS = ["match_within_tol_pct", "exact_match_pct", "bare_fabric_pct", "stitches", "trims", "colour_changes", "blocks", "threads"]
TEXT_WORDS = ("text", "wording", "lettering")      # a worksheet warning about the unused wording contains one of these


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def plan_of(path):
    d = json.loads(Path(path).read_text())
    return [(c["rgb"], c["blocks"]) for c in d["colours"]]


def checks(case, out, ref, eng, m, sheet):
    res = {}
    vec = REF / (case.get("vector", case["name"]) + "_vector.svg")
    _, pal, _ = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    res["threads"] = dict(ok=m.get("threads") == len(pal), got=m.get("threads"), want=len(pal))
    if case.get("expect", {}).get("text_ignored"):
        warns = [w for w in (sheet or {}).get("warnings", []) if any(k in w.lower() for k in TEXT_WORDS)]
        twin = out / "_twin"
        twin.mkdir(exist_ok=True)
        args = {k: v for k, v in case["args"].items() if k != "text"}
        eng.digitize(str(ROOT / case["image"]), str(twin / case["name"]), **args)
        same = plan_of(out / (case["name"] + "_stitches.json")) == plan_of(twin / (case["name"] + "_stitches.json"))
        res["text"] = dict(ok=bool(warns) and same, warned=bool(warns), plan_same_as_without_text=same, warning=warns[:1])
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", default=str(ROOT / "engines" / "baseline"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--main", default="", help="a bench.py run of the same engine, for the 'moved from' table")
    a = ap.parse_args()
    engine, out = Path(a.engine).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ref = bench.load_module(REF / "digitize.py", "digitize_ref")
    sys.path.insert(0, str(engine))
    eng = bench.load_module(engine / "digitize.py", "digitize")
    cases = json.loads(CASES.read_text())
    only = {x for x in a.only.split(",") if x}
    results = {}
    if only and (out / "metrics.json").exists():                 # --only refreshes those cases, keeps the others
        results = json.loads((out / "metrics.json").read_text())
    for case in cases:
        if only and case["name"] not in only:
            continue
        t0 = time.time()
        sheet = None
        try:
            img = ROOT / case["image"]
            if sha(img) != case["image_sha256"]:
                raise RuntimeError("input %s is not the frozen copy (SHA-256 differs)" % case["image"])
            sheet = eng.digitize(str(img), str(out / case["name"]), **case["args"])
            m = bench.score(case, out, ref)
        except BaseException as e:                                # an engine that crashes scores as a failure
            m = dict(error="%s: %s" % (type(e).__name__, e))
        m["seconds"] = round(time.time() - t0, 1)
        if "error" not in m:
            try:
                m["checks"] = checks(case, out, ref, eng, m, sheet)
            except BaseException as e:
                m["checks"] = dict(crashed=dict(ok=False, error="%s: %s" % (type(e).__name__, e)))
        results[case["name"]] = m
    (out / "metrics.json").write_text(json.dumps(results, indent=2))
    shown = [c["name"] for c in cases if c["name"] in results]
    print("%-13s" % "case" + "".join("%-9s" % c[:8] for c in bench.COLS) + "checks")
    for name in shown:
        m = results[name]
        if "error" in m:
            print("%-13sERROR %s" % (name, m["error"]))
            continue
        ck = " ".join("%s:%s" % (k, "ok" if v.get("ok") else "FAIL") for k, v in m.get("checks", {}).items())
        print("%-13s" % name + "".join("%-9s" % m.get(c, "") for c in bench.COLS) + ck)
    print("\ncolumns:", ", ".join(bench.COLS))
    for name in shown:
        for k, v in results[name].get("checks", {}).items():
            if not v.get("ok"):
                print("FAILED CHECK %s / %s: %s" % (name, k, json.dumps(v)))
    if a.main:
        mp = Path(a.main).resolve() / "metrics.json"
        main_m = json.loads(mp.read_text()) if mp.exists() else {}
        like = {c["name"]: c["like"] for c in cases if c.get("like")}
        rows = [(n, like[n]) for n in shown if n in like and like[n] in main_m and "error" not in results[n] and "error" not in main_m[like[n]]]
        if rows:
            print("\nmoved from the main case (hold-out minus main):")
            print("%-13s%-8s" % ("case", "main") + "".join("%-9s" % c[:8] for c in DELTA_COLS))
            for n, mn in rows:
                d = [results[n][c] - main_m[mn][c] for c in DELTA_COLS]
                print("%-13s%-8s" % (n, mn) + "".join("%-9s" % (("%+.2f" % v) if isinstance(v, float) else "%+d" % v) for v in d))


if __name__ == "__main__":
    main()
