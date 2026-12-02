#!/usr/bin/env python3
"""Run a Studio engine file (the original, read-only, or a scratch copy) on a few head-to-head cases with
optional keyword overrides, write the result under out/h2h/x-eye2/<variant>/ and score it with the harness's
own scorer (read-only import). One case after the other; nothing outside out/h2h/x-eye2 is written.

    .venv/bin/python -B diag/h2h/eye2/run_x.py --variant nobase --only brew,monogram --kw base_fill=False
    .venv/bin/python -B diag/h2h/eye2/run_x.py --variant x1 --engine diag/h2h/eye2/digitize_x.py --only mountains
"""
import argparse
import ast
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score as S

KEYS = ["stitches", "trims", "colour_changes", "bare_pct", "edge_extra_pct", "edge_lost_pct", "edge_rough_pct", "edge_scatter_mm",
        "colour_err_art", "enclosed_bg_stitched_pct", "overbuilt_pct", "thread_mm_per_mm2_median", "satin_pct", "short_stitch_pct", "tiny_blocks", "seconds"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(ROOT / "digitize.py"))
    ap.add_argument("--variant", required=True)
    ap.add_argument("--only", required=True)
    ap.add_argument("--kw", action="append", default=[])
    ap.add_argument("--set", action="append", default=[], help="module constant override, NAME=value")
    a = ap.parse_args()
    out = common.OUT / "x-eye2" / a.variant
    out.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("digitize_x_" + a.variant, a.engine)
    eng = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eng)
    for s in a.set:
        k, v = s.split("=", 1)
        setattr(eng, k, ast.literal_eval(v))
    kw = {k: ast.literal_eval(v) for k, v in (x.split("=", 1) for x in a.kw)}
    mfile = out / "metrics.json"
    res = json.loads(mfile.read_text()) if mfile.exists() else {}
    base = json.loads((common.OUT / "metrics.json").read_text())
    for case in common.cases(a.only, "ours"):
        name = case["name"]
        args = dict(case["ours"])
        for k in ("width_mm", "height_mm"):
            if case.get(k):
                args[k] = case[k]
        args.update(kw)
        t0 = time.time()
        try:
            sheet = eng.digitize(str(common.image_path(case)), str(out / name), **args)
        except BaseException as e:
            traceback.print_exc()
            print("%s ERROR %s" % (name, e))
            continue
        secs = round(time.time() - t0, 1)
        (out / (name + "_meta.json")).write_text(json.dumps(dict(seconds=secs, notes=sheet.get("notes"), warnings=sheet.get("warnings")), indent=1))
        m, frame = S.score(case, "x-eye2/" + a.variant)
        res[name] = dict(metrics=m, frame=frame)
        mfile.write_text(json.dumps(res, indent=1))
        print("== %s  variant %s  (%.1fs)" % (name, a.variant, secs))
        print("   notes:", sheet.get("notes"))
        print("   %-26s %10s %10s %10s" % ("", "Studio now", a.variant, "Digitizer"))
        for k in KEYS:
            print("   %-26s %10s %10s %10s" % (k, base[name]["ours"].get(k), m.get(k), base[name]["theirs"].get(k)))


if __name__ == "__main__":
    main()
