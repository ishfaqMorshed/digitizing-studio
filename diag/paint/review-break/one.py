#!/usr/bin/env python3
"""Review-break: ONE digitize() call of one engine in its own process (so peak memory is that call's).

    python diag/paint/review-break/one.py <engine folder name> <case> [tag]

Writes out/paint/review-break/stress/<engine>[_tag]/<case>* and <case>.json there: status (ok / SystemExit /
EXCEPTION), message, seconds, peak memory, worksheet numbers, plan hash, whether the paint path ran, and for
painted cases the paint_bench score against the artwork (frozen=False: nothing is written to bench_ref)."""
import hashlib
import importlib.util
import json
import resource
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
IN = "diag/paint/review-break/inputs/"
MUUU = dict(machine="Happy", placement="cap-front", fabric="pique")
T6 = ['#000000', '#ffffff', '#8b5a2b', '#f5a623', '#2ac7c2', '#3f7d3a']
CASES = {}
for s in (5, 8, 15, 30, 60, 90, 127, 150, 200):
    CASES["muuu_%d_w" % s] = ("samples/muuu_input.png", dict(width_mm=s, **MUUU), s >= 15)
    CASES["muuu_%d_h" % s] = ("samples/muuu_input.png", dict(height_mm=s, **MUUU), s >= 15)
    CASES["muuu_%d_wh" % s] = ("samples/muuu_input.png", dict(width_mm=s, height_mm=s, **MUUU), s >= 15)
CASES.update({
    "jpg_127": ("samples/muuu_onwhite.jpg", dict(width_mm=127, height_mm=127, **MUUU), True),
    "jpg_8": ("samples/muuu_onwhite.jpg", dict(width_mm=8, height_mm=8, **MUUU), False),
    "jpg_30": ("samples/muuu_onwhite.jpg", dict(width_mm=30, height_mm=30, **MUUU), True),
    "jpg1000q70_127": (IN + "muuu_jpg_1000_q70.jpg", dict(width_mm=127, height_mm=127, **MUUU), True),
    "px400_127": (IN + "muuu_400px.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "px800_127": (IN + "muuu_800px.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "greyLA_127": (IN + "muuu_grey_LA.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "greyL_127": (IN + "muuu_grey_L.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "onblack_127": (IN + "muuu_onblack.png", dict(width_mm=127, height_mm=127, **MUUU), False),
    "margin_127": (IN + "muuu_margin.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "rot90_127": (IN + "muuu_rot90.png", dict(width_mm=127, height_mm=127, **MUUU), False),
    "junkalpha_127": (IN + "muuu_junk_alpha.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    # determinism and options on the painted order
    "det_a": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, **MUUU), False),
    "det_b": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, **MUUU), False),
    "opt_text": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, text="Hi my Name is Muuu", **MUUU), False),
    "opt_bold": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, bold=0.05, **MUUU), True),
    "opt_bold_big": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, bold=0.3, **MUUU), True),
    "opt_nobase": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, base_fill=False, **MUUU), False),
    "opt_ground_on": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, ground=True, **MUUU), False),
    "opt_ground_off": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, ground=False, **MUUU), False),
    "opt_threads6": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, thread_colours=T6, **MUUU), True),
    "opt_threads1": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, thread_colours=["#000000"], **MUUU), False),
    "opt_threads2": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, thread_colours=["#000000", "#ffffff"], **MUUU), True),
    "opt_threads_dup": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, thread_colours=T6 + T6, **MUUU), False),
    "opt_defaults": ("samples/muuu_input.png", dict(height_mm=100), True),
    "opt_fleece": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, machine="Tajima", placement="left-chest", fabric="fleece"), True),
    "opt_towel": ("samples/muuu_input.png", dict(width_mm=127, height_mm=127, machine="Brother PE800", placement="towel"), True),
    "dog_127": ("samples/muuu_dog.png", dict(width_mm=127, height_mm=127, **MUUU), True),
    "title_40": ("samples/muuu_title.png", dict(width_mm=40, **MUUU), True),
})


def plan_stats(path):
    d = json.loads(Path(path).read_text())
    seq = [c for c in d["colours"] if c["blocks"]]
    sizes = [len(b) for c in seq for b in c["blocks"]]
    return dict(threads=len({tuple(c["rgb"]) for c in seq}), passes=len(seq), blocks=len(sizes),
                tiny_blocks=sum(1 for v in sizes if v <= 12),
                plan_sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16],
                thread_list=["#%02x%02x%02x" % tuple(c["rgb"]) for c in seq])


def main():
    engine, name = sys.argv[1], sys.argv[2]
    tag = sys.argv[3] if len(sys.argv) > 3 else ""
    image, args, painted = CASES[name]
    out_dir = ROOT / "out/paint/review-break/stress" / (engine + ("_" + tag if tag else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("digitize", ROOT / "engines" / engine / "digitize.py")
    eng = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eng)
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
        res["warnings"], res["notes"] = sheet.get("warnings"), sheet.get("notes")
        kinds = sorted({str(r.get("kind")) for r in sheet.get("decisions", [])})
        res["paint_path"] = "paint" in kinds
        res["decision_kinds"] = kinds
        res["paint_rows"] = [r for r in sheet.get("decisions", []) if str(r.get("kind")) in ("paint", "paint ramp", "paint left out")]
        res["match_within_tolerance_pct"] = (sheet.get("edge_match") or {}).get("match_within_tolerance_pct")
        try:
            import bench
            res.update(plan_stats(str(out_dir / name) + "_stitches.json"))
            res.update({k: v for k, v in bench.dst_stats(str(out_dir / name) + ".dst").items()
                        if k in ("longest_stitch_mm", "stitches_over_7mm", "short_stitch_pct")})
        except BaseException as e:  # noqa: BLE001
            res["plan_error"] = "%s: %s" % (type(e).__name__, e)
        if painted:
            try:
                import paint_bench
                case = dict(name=name, image=image, frozen=False, crops={},
                            args={k: v for k, v in args.items() if k in ("width_mm", "height_mm")})
                if "jpg" in name:
                    case["reference"] = "samples/muuu_input.png"
                m = paint_bench.score(case, out_dir)
                res["score"] = {k: m.get(k) for k in paint_bench.COLS if k != "seconds"}
            except BaseException as e:  # noqa: BLE001
                res["score_error"] = "%s: %s" % (type(e).__name__, e)
    (out_dir / (name + ".json")).write_text(json.dumps(res, indent=1, default=str))
    sc = res.get("score") or {}
    print("%-7s %-16s %-10s %6.1fs %5.0f MB paint=%-5s %s st %s tr %s thr %s chg | err %s bare %s ovb %s | %s %s" % (
        engine, name, res["status"], res["seconds"], res["peak_rss_mb"], res.get("paint_path"), res.get("stitches"), res.get("trims"),
        res.get("threads"), res.get("colour_changes"), sc.get("colour_err"), sc.get("bare_pct"), sc.get("overbuilt_pct"),
        res.get("plan_sha", ""), res.get("message", "")[:160]), flush=True)


if __name__ == "__main__":
    main()
