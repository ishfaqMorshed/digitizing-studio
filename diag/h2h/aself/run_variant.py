#!/usr/bin/env python3
"""Run the scratch copy of Studio's engine (diag/h2h/aself/digitize_x.py) on head-to-head cases with some switches
changed, and score the result with the lead's neutral scorer. Nothing outside out/h2h/x-aself/ is written.

    .venv/bin/python diag/h2h/aself/run_variant.py <tag> <case,case> [key=value ...] [--no-score]

Switches: see X in digitize_x.py (rows=vee|parallel, phase=bitrev|diag, pull=0.2, min_len=0.1, base=silhouette|inset|own|off,
base_lum=40, counters=1, transparent=1).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import bench
import common
import score as S

KEYS = ["edge_scatter_mm", "edge_wobble_mm", "edge_wobble_p95_mm", "edge_rough2_pct", "pinholes_per_cm2", "edge_offset_mm", "edge_extra_pct",
        "edge_lost_pct", "bare_pct", "spill_pct", "colour_err", "stitches", "trims", "colour_changes", "short_stitch_pct", "tiny_blocks",
        "overbuilt_pct", "longest_stitch_mm"]


def main():
    tag, names = sys.argv[1], sys.argv[2]
    do_score = "--no-score" not in sys.argv
    D = bench.load_module(Path(__file__).resolve().parent / "digitize_x.py", "digitize_x")
    for a in sys.argv[3:]:
        if "=" not in a:
            continue
        k, v = a.split("=")
        old = D.X[k]
        D.X[k] = (v not in ("0", "False", "false", "")) if isinstance(old, bool) else type(old)(v)
    root = ROOT / "out" / "h2h" / "x-aself" / "variants"
    out = root / tag
    out.mkdir(parents=True, exist_ok=True)
    print("variant %s: %s" % (tag, {k: v for k, v in D.X.items()}))
    res = {}
    for case in common.cases(names, "ours"):
        t0 = time.time()
        args = dict(case["ours"])
        for k in ("width_mm", "height_mm"):
            if case.get(k):
                args[k] = case[k]
        if "--ground-off" in sys.argv:
            args["ground"] = False
        if "--no-base" in sys.argv:
            args["base_fill"] = False
        sheet = D.digitize(str(common.image_path(case)), str(out / case["name"]), **args)
        secs = round(time.time() - t0, 1)
        (out / (case["name"] + "_meta.json")).write_text(json.dumps(dict(seconds=secs, notes=sheet.get("notes", []), warnings=sheet.get("warnings", []))))
        line = "%-10s %6d stitches %4d trims %d colour changes %5.1fs  %s" % (case["name"], sheet["stitches"], sheet["trims"], sheet["colour_changes"], secs,
                                                                           [c["name"] + ":" + str(c["stitches"]) for c in sheet["colours"]])
        print(line, flush=True)
        if sheet.get("notes"):
            print("           notes:", sheet["notes"])
        if do_score:
            keep = S.common.OUT
            S.common.OUT = root
            try:
                m, frame = S.score(case, tag)
            finally:
                S.common.OUT = keep
            res[case["name"]] = m
            (out / (case["name"] + "_frame.json")).write_text(json.dumps(frame))
            print("           " + "  ".join("%s=%s" % (k.replace("edge_", "e_").replace("_pct", "%").replace("_mm", ""), m.get(k)) for k in KEYS), flush=True)
    if res:
        (out / "metrics.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
