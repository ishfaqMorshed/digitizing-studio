#!/usr/bin/env python3
"""Judge B stress run: ONE digitize() call of one engine, in its own process.

    python diag/paint/judgeB/stress_one.py <engine name> <case name>

Writes diag/paint/judgeB/stress/<engine>/<case>.json with: status (ok / SystemExit / EXCEPTION),
the message, the engine's own time, peak memory, and numbers read from the worksheet and the stitch
plan. For painted inputs the plan is also scored against the artwork with paint_bench.score()
(frozen=False, so nothing is written to bench_ref). Nothing outside diag/paint/judgeB/ is written.
"""
import hashlib
import json
import math
import resource
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench            # noqa: E402
import paint_bench      # noqa: E402

MUUU = dict(machine="Happy", placement="cap-front", fabric="pique")
THREADS = ['#000000', '#ffffff', '#8b5a2b', '#f5a623', '#2ac7c2', '#3f7d3a']
CASES = {
    # the seven the task asks for
    "muuu_60": ("samples/muuu_input.png", dict(width_mm=60, height_mm=60, **MUUU), True),
    "muuu_150": ("samples/muuu_input.png", dict(width_mm=150, height_mm=150, **MUUU), True),
    "muuu_200": ("samples/muuu_input.png", dict(width_mm=200, height_mm=200, **MUUU), True),
    "bull_30": ("samples/bull_input.png", dict(width_mm=30, machine="Tajima", placement="left-chest"), False),
    "frog_40": ("samples/frog_input.webp", dict(height_mm=40, machine="Brother PE800", placement="patch"), False),
    "muuu_threads6": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, thread_colours=THREADS, **MUUU), True),
    "muuu_widthonly": ("samples/muuu_input.png", dict(width_mm=127, **MUUU), True),
    # extras
    "muuu_15": ("samples/muuu_input.png", dict(width_mm=15, height_mm=15, **MUUU), True),          # an impossible order?
    "muuu_30": ("samples/muuu_input.png", dict(width_mm=30, height_mm=30, **MUUU), True),
    "muuu_text": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, text="Hi my Name is Muuu", **MUUU), True),
    "muuu_nobase_bold": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, base_fill=False, bold=0.05, **MUUU), True),
    "muuu_defaults": ("samples/muuu_input.png", dict(height_mm=100), True),                       # no machine, fabric or placement
    "jpg_60": ("samples/muuu_onwhite.jpg", dict(width_mm=60, height_mm=60, **MUUU), True),
    "title_h20": ("samples/muuu_title.png", dict(height_mm=20, **MUUU), True),
    "dog_40": ("samples/muuu_dog.png", dict(width_mm=40, **MUUU), True),
    # round three: impossible orders and odd files
    "muuu_4": ("samples/muuu_input.png", dict(width_mm=4, height_mm=4, **MUUU), False),
    "muuu_1p5": ("samples/muuu_input.png", dict(width_mm=1.5, **MUUU), False),
    "dog_8": ("samples/muuu_dog.png", dict(width_mm=8, **MUUU), False),
    "fullbleed_50": ("diag/paint/judgeB/degraded/x__fullbleed_fur.png", dict(width_mm=50, **MUUU), False),
    "grey_L_100": ("diag/paint/judgeB/degraded/x__muuu_grey_L.png", dict(height_mm=100, **MUUU), False),
    "grey_LA_100": ("diag/paint/judgeB/degraded/x__muuu_grey_LA.png", dict(height_mm=100, **MUUU), False),
    "pal63_100": ("diag/paint/judgeB/degraded/x__muuu_P63_transparent.png", dict(height_mm=100, **MUUU), False),
    "small500_100": ("diag/paint/judgeB/degraded/painted__muuu_500.png", dict(height_mm=100, **MUUU), False),
    "small300_60": ("diag/paint/judgeB/degraded/painted__muuu_300.png", dict(height_mm=60, **MUUU), False),
    "frogref_60": ("samples/frog_reference.png", dict(height_mm=60, machine="Brother PE800", placement="patch"), False),
}


def plan_stats(path):
    d = json.loads(Path(path).read_text())
    seq = [c for c in d["colours"] if c["blocks"]]
    sizes = [len(b) for c in seq for b in c["blocks"]]
    longest = 0.0
    for c in seq:
        for b in c["blocks"]:
            for p, q in zip(b, b[1:]):
                longest = max(longest, math.hypot(q[0] - p[0], q[1] - p[1]))
    return dict(threads=len({tuple(c["rgb"]) for c in seq}), passes=len(seq), blocks=len(sizes),
                tiny_blocks=sum(1 for v in sizes if v <= 12), longest_stitch_in_plan_mm=round(longest, 2),
                plan_sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16],
                thread_list=["#%02x%02x%02x" % tuple(c["rgb"]) for c in seq])


def main():
    engine, name = sys.argv[1], sys.argv[2]
    image, args, painted = CASES[name]
    epath = (ROOT / engine) if "/" in engine else (ROOT / "engines" / engine)      # a probe engine is given by its folder
    engine = Path(engine).name
    out_dir = ROOT / "diag" / "paint" / "judgeB" / "stress" / engine
    out_dir.mkdir(parents=True, exist_ok=True)
    eng = bench.load_module(epath / "digitize.py", "digitize")
    res = dict(engine=engine, case=name, image=image, args=args)
    t0 = time.time()
    sheet = None
    try:
        sheet = eng.digitize(str(ROOT / image), str(out_dir / name), **args)
        res["status"] = "ok"
    except SystemExit as e:
        res.update(status="SystemExit", message=str(e))
    except BaseException as e:      # noqa: BLE001
        res.update(status="EXCEPTION", message="%s: %s" % (type(e).__name__, e), traceback=traceback.format_exc()[-3000:])
    res["seconds"] = round(time.time() - t0, 1)
    res["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 0)       # macOS reports bytes
    if sheet is not None:
        res.update({k: sheet.get(k) for k in ("width_mm", "height_mm", "stitches", "colour_changes", "trims")})
        res["warnings"] = sheet.get("warnings")
        res["notes"] = sheet.get("notes")
        res["decision_kinds"] = sorted({str(r.get("kind")) for r in sheet.get("decisions", [])})
        res["match_within_tolerance_pct"] = (sheet.get("edge_match") or {}).get("match_within_tolerance_pct")
        try:
            res.update(plan_stats(str(out_dir / name) + "_stitches.json"))
            res.update({k: v for k, v in bench.dst_stats(str(out_dir / name) + ".dst").items()
                        if k in ("longest_stitch_mm", "stitches_over_7mm", "short_stitch_pct")})
        except BaseException as e:  # noqa: BLE001
            res["plan_error"] = "%s: %s" % (type(e).__name__, e)
        if painted:
            try:
                case = dict(name=name, image=image, frozen=False, crops={},
                            args={k: v for k, v in args.items() if k in ("width_mm", "height_mm")})
                if image.endswith(".jpg"):
                    case["reference"] = "samples/muuu_input.png"
                m = paint_bench.score(case, out_dir)
                res["score"] = {k: m.get(k) for k in paint_bench.COLS if k != "seconds"}
                res["score"]["overlap_iou"] = m.get("overlap_iou")
            except BaseException as e:  # noqa: BLE001
                res["score_error"] = "%s: %s" % (type(e).__name__, e)
    (out_dir / (name + ".json")).write_text(json.dumps(res, indent=1))
    print("%-16s %-18s %-10s %6.1fs %5.0f MB  %s" % (engine, name, res["status"], res["seconds"], res["peak_rss_mb"],
                                                   res.get("message", "")[:200]))


if __name__ == "__main__":
    main()
