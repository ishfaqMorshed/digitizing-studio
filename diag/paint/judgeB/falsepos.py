#!/usr/bin/env python3
"""Judge B: what happens when the complex-artwork switch fires on a FLAT logo?

    python diag/paint/judgeB/falsepos.py <engine>

Runs degraded copies of the saints logo (the ones on which some detectors switch on) through the
engine at the saints order (88 x 88 mm, fleece) and scores each against the clean reference vector
with bench.score(), exactly as bench_holdout.py scores saints_half and saints_jpg75. The current
engine (satin) is the yardstick: a prototype may differ, it must not be worse.
"""
import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

ARGS = dict(width_mm=88, height_mm=88, machine="Tajima", placement="left-chest", fabric="fleece", bold=0.05)
INPUTS = ["flat__saints_150.png", "flat__saints_250_q75.jpg", "flat__saints_250_q40.jpg", "flat__saints_blownup200to1200.png",
          "flat__saints_blownup200to1200_q60.jpg", "flat__saints_400_q40.jpg"]
COLS = ["match_within_tol_pct", "exact_match_pct", "bare_fabric_pct", "stitches", "trims", "colour_changes", "blocks", "threads",
        "stitches_over_7mm", "overbuilt_pct"]


def main():
    engine = sys.argv[1]
    eng = bench.load_module(((ROOT / engine) if "/" in engine else (ROOT / "engines" / engine)) / "digitize.py", "digitize")
    engine = Path(engine).name
    ref = bench.load_module(ROOT / "bench_ref" / "digitize.py", "digitize_ref")
    out = HERE / "falsepos" / engine
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    for f in INPUTS:
        name = Path(f).stem.replace("flat__", "")
        t0 = time.time()
        try:
            sheet = eng.digitize(str(HERE / "degraded" / f), str(out / name), **ARGS)
            secs = round(time.time() - t0, 1)
            case = dict(name=name, vector="saints", width_mm=88, height_mm=88, crops={})
            m = bench.score(case, out, ref)
            m["seconds"] = secs
            m["paint_mode"] = any(k in ("artwork", "paint") for k in {str(r.get("kind")) for r in sheet.get("decisions", [])}) \
                or any("omplex artwork" in n or "Painted artwork" in n for n in sheet.get("notes", []))
        except SystemExit as e:
            m = dict(error="SystemExit: %s" % e)
        except BaseException as e:  # noqa: BLE001
            m = dict(error="%s: %s" % (type(e).__name__, e), traceback=traceback.format_exc()[-1500:])
        res[name] = m
        if "error" in m:
            print("%-16s %-34s ERROR %s" % (engine, name, m["error"][:150]))
        else:
            print("%-16s %-34s %-5s " % (engine, name, "PAINT" if m["paint_mode"] else "flat")
                  + " ".join("%s=%s" % (c[:12], m.get(c)) for c in COLS) + " %ss" % m["seconds"])
        sys.stdout.flush()
    (out / "metrics.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
