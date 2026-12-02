#!/usr/bin/env python3
"""Self-test of qa.py against the frozen baseline run.

    python diag/scorer/selftest.py

1. Copies ONLY <case>_stitches.json, <case>.dst and metrics.json of out/bench/baseline into a
   temporary folder and runs qa.py there: proof that it needs nothing else from a run.
2. Records every file qa.py opens inside the workspace (audit hook) and checks that it is
   bench.py, qa.py, bench_ref/ and the hand-digitized sample only: no engines/, no root
   digitize.py, no diag/ or out/ file.
3. Checks that qa.py reproduces figures the specialists measured by hand-run scripts with
   hard-coded palette indices and letters (diag/lead/confusion.py, diag/review/tips.py,
   diag/keylines/blocks_stats.py, diag/lettering/lettershape.py, diag/lead/hand_pull.py) and the
   pull constants the baseline engine is known to use.
Exit code 0 when every line passes.
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qa  # noqa: E402

RUN = ROOT / "out" / "bench" / "baseline"
fails = []


def check(label, got, want, tol=0.0):
    ok = abs(got - want) <= tol if isinstance(want, (int, float)) else got == want
    print("%-4s %-78s got %s, expected %s%s" % ("ok" if ok else "FAIL", label, got, want, " +/- %s" % tol if tol else ""))
    if not ok:
        fails.append(label)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="qa_selftest_"))
    try:
        names = ["saints", "bull", "frog", "bull_cap"]
        for n in names:
            for suffix in ("_stitches.json", ".dst"):
                shutil.copyfile(RUN / (n + suffix), tmp / (n + suffix))
        shutil.copyfile(RUN / "metrics.json", tmp / "metrics.json")
        argv, sys.argv = sys.argv, ["qa.py", "--run", str(tmp), "--quiet"]
        opened, watching = set(), [True]

        def hook(event, args):
            if watching[0] and event == "open" and isinstance(args[0], (str, bytes, Path)):
                f = Path(args[0].decode() if isinstance(args[0], bytes) else args[0])
                try:
                    opened.add(str(f.resolve().relative_to(ROOT)))
                except (ValueError, OSError):
                    pass
        sys.addaudithook(hook)
        with contextlib.redirect_stdout(io.StringIO()):
            qa.main()
        watching[0] = False
        sys.argv = argv
        q = json.loads((tmp / "qa.json").read_text())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c = q["cases"]
    check("all four cases scored from stitches.json + dst + metrics.json alone", sorted(k for k in c if "error" not in c[k]), sorted(names))
    read = sorted(f for f in opened if not f.startswith(".venv") and "__pycache__" not in f)
    print("     workspace files opened by qa.py: %s" % ", ".join(read))
    check("files opened outside bench.py, qa.py, bench_ref/ and the hand sample",
          [f for f in read if not (f in ("bench.py", "qa.py", "samples/manual_bull/bull_manual.dst") or f.startswith("bench_ref/"))], [])
    check("the frozen reference reader was used", "bench_ref/digitize.py" in read, True)

    s = c["saints"]
    own = {r["colour"][:7]: r for r in s["own_on_top"]}
    check("saints gold own thread on top % (confusion.py 69.5)", own["#fdbe0c"]["own_on_top_pct"], 69.5, 0.05)
    check("saints silver own thread on top % (confusion.py 89.6)", own["#cecece"]["own_on_top_pct"], 89.6, 0.05)
    check("saints black thread on other colours mm2 (confusion.py 458)", own["#000000"]["thread_on_other_colours_mm2"], 458, 0.5)
    check("saints gold thread on other colours mm2 (confusion.py 100)", own["#fdbe0c"]["thread_on_other_colours_mm2"], 100, 0.5)
    check("saints sharp tips drawn (tips.py 208)", s["tips"]["tips"], 208)
    check("saints tips over 0.5 mm short (tips.py 95)", s["tips"]["short_over_0p5"], 95)
    check("saints tips over 1.0 mm short (tips.py 50)", s["tips"]["short_over_1p0"], 50)
    check("bull tips short / drawn (tips.py 6 of 25)", [c["bull"]["tips"]["short_over_0p5"], c["bull"]["tips"]["tips"]], [6, 25])
    check("frog tips short / drawn (tips.py 6 of 19)", [c["frog"]["tips"]["short_over_0p5"], c["frog"]["tips"]["tips"]], [6, 19])
    sb = {k[:7]: v for k, v in s["connectors"]["small_blocks_by_thread"].items()}
    check("saints blocks of <=12 stitches: gold, black, silver (blocks_stats.py 12, 4, 1)",
          [sb.get("#fdbe0c"), sb.get("#000000"), sb.get("#cecece")], [12, 4, 1])
    counters = sorted(r["ratio"] for r in s["enclosed"]["all"] if r["colour"].startswith("#000000") and r["inside"].startswith("#cecece"))
    check("saints letter counters found (lettershape.py: R, two in B, A, three O = 7)", len(counters), 7)
    check("saints smallest counter ratio (lettershape.py -39 %)", counters[0], 0.61, 0.02)
    check("saints largest counter ratio (lettershape.py +71 %)", counters[-1], 1.71, 0.03)
    letters = [r["lost_pct"] for r in s["erosion"]["all"] if r["colour"].startswith("#cecece")]
    check("saints silver letters measured (15 letters)", len(letters), 15)
    check("saints worst letter lost % (lettershape.py R 20.7, I 20.9)", max(letters), 20.9, 0.6)
    check("saints real thread cuts (135 trims, 9 of them before a colour change)", s["cuts"]["real_cuts"], 135)
    check("bull real thread cuts (critique: 19 + 3 = 22)", c["bull"]["cuts"]["real_cuts"], 22)
    h = q["hand_reference"]
    check("hand file real thread cuts (critique: 16 + 4 = 20)", h["cuts"]["real_cuts"], 20)
    med = [b["over_median"] for b in h["bins"] if "over_median" in b]
    check("hand file pull bins measured", len(med), 8)
    check("hand file lowest bin median mm (hand_pull.py 0.11)", min(med), 0.11, 0.015)
    check("hand file highest bin median mm (hand_pull.py 0.16; the 4.5-7.0 bin is new)", max(med), 0.17, 0.02)
    # known engine constants: fleece 0.35 + bold 0.05, pique 0.25, twill 0.15 (bench_ref/digitize.py FABRICS)
    at = lambda case, i: c[case]["pull"]["bins"][i].get("over_median")
    check("saints pull at drawn 1.5-2.0 mm (engine constant 0.40)", at("saints", 4), 0.40, 0.025)
    check("bull pull at drawn 1.5-2.0 mm (engine constant 0.25)", at("bull", 4), 0.25, 0.025)
    check("frog pull at drawn 1.5-2.0 mm (engine constant 0.15)", at("frog", 4), 0.15, 0.025)
    check("bull pull at drawn 1.0-1.2 mm (hand_pull.py: baseline 0.05)", at("bull", 2), 0.05, 0.015)
    print("\n%s" % ("ALL PASS" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
