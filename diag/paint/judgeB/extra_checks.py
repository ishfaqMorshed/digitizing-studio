#!/usr/bin/env python3
"""Judge B, checks the guard does not make.

    python diag/paint/judgeB/extra_checks.py leak  <engine>     painted job first, then flat logos IN THE SAME PROCESS (as the web app runs them):
                                                                  the flat stitch plans must still equal bench_ref/flat_guard.json
    python diag/paint/judgeB/extra_checks.py svg   <engine>     stage 2 alone from the vector a painted run wrote (the 'edit the SVG and run again' route)
    python diag/paint/judgeB/extra_checks.py fqs   <engine>     a flat customer logo that is not in the guard (jobs/d75899ad52), plan hash for comparison with satin
    python diag/paint/judgeB/extra_checks.py time                cost of each detector on the flat logos

Everything is written under diag/paint/judgeB/.
"""
import hashlib
import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench        # noqa: E402
import paint_bench  # noqa: E402

REF = ROOT / "bench_ref"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(engine, tag="digitize"):
    return bench.load_module(ROOT / "engines" / engine / "digitize.py", tag)


def leak(engine):
    eng = load(engine)
    out = HERE / "leak" / engine
    out.mkdir(parents=True, exist_ok=True)
    ref = json.loads((REF / "flat_guard.json").read_text())
    cases = {c["name"]: c for c in json.loads((REF / "cases.json").read_text())}
    paint = [c for c in json.loads((REF / "cases_paint.json").read_text()) if c["name"] == "muuu_title"][0]
    eng.digitize(str(ROOT / paint["image"]), str(out / "first_painted"), **paint["args"])
    bad = 0
    for name in ("bull", "frog", "saints"):
        c = cases[name]
        eng.digitize(str(ROOT / c["image"]), str(out / name), **c["args"])
        same = sha(str(out / name) + "_stitches.json") == ref[name]
        bad += not same
        print("%-16s after a painted job: %-8s %s" % (engine, name, "identical" if same else "DIFFERENT"))
    # and a painted job after flat ones must equal the painted job run first
    eng.digitize(str(ROOT / paint["image"]), str(out / "last_painted"), **paint["args"])
    same = sha(str(out / "first_painted_stitches.json")) == sha(str(out / "last_painted_stitches.json"))
    print("%-16s painted job repeated after flat jobs: %s" % (engine, "identical" if same else "DIFFERENT"))
    return bad


def svg(engine):
    eng = load(engine)
    out = HERE / "svg" / engine
    out.mkdir(parents=True, exist_ok=True)
    src = ROOT / "out" / "paint" / ("judgeB-" + engine if engine != "satin" else "satin") / "muuu_127_vector.svg"
    args = dict(width_mm=127, height_mm=127, machine="Happy", placement="cap-front", fabric="pique")
    for name, a in (("fromsvg_sized", args), ("fromsvg_nosize", {k: v for k, v in args.items() if not k.endswith("_mm")})):
        t0 = time.time()
        try:
            sheet = eng.digitize(str(src), str(out / name), **a)
            case = dict(name=name, image="samples/muuu_input.png", frozen=False, crops={},
                        args=dict(width_mm=127, height_mm=127))
            m = paint_bench.score(case, out)
            base = [n for n in sheet.get("notes", []) if "Base layer" in n or "Ground:" in n]
            print("%-16s %-15s ok %5.1fs  size %sx%s  " % (engine, name, time.time() - t0, sheet["width_mm"], sheet["height_mm"])
                  + "  ".join("%s %s" % (k, m.get(k)) for k in ("colour_err", "wrong_pct", "bare_pct", "threads", "colour_changes", "stitches", "trims", "tiny_blocks", "overbuilt_pct"))
                  + ("  NOTES: " + " | ".join(n[:90] for n in base) if base else ""))
        except SystemExit as e:
            print("%-16s %-15s SystemExit: %s" % (engine, name, e))
        except BaseException as e:  # noqa: BLE001
            print("%-16s %-15s EXCEPTION %s: %s" % (engine, name, type(e).__name__, e))
            traceback.print_exc()


def fqs(engine):
    eng = load(engine)
    out = HERE / "fqs" / engine
    out.mkdir(parents=True, exist_ok=True)
    for name, a in (("fqs_75", dict(width_mm=75.0, machine="Tajima", placement="left-chest")),
                    ("fqs_40", dict(width_mm=40.0, machine="Tajima", placement="left-chest")),
                    ("saints_45", dict(width_mm=45.0, height_mm=45.0, machine="Tajima", placement="left-chest", fabric="fleece")),
                    ("saints_150", dict(width_mm=150.0, machine="Tajima", placement="back"))):
        img = ROOT / ("jobs/d75899ad52/artwork.png" if name.startswith("fqs") else "samples/saints_input.png")
        t0 = time.time()
        try:
            sheet = eng.digitize(str(img), str(out / name), **a)
            print("%-16s %-11s ok %5.1fs  stitches %s trims %s  plan %s" % (engine, name, time.time() - t0, sheet["stitches"], sheet["trims"],
                                                                         sha(str(out / name) + "_stitches.json")[:16]))
        except SystemExit as e:
            print("%-16s %-11s SystemExit: %s" % (engine, name, e))
        except BaseException as e:  # noqa: BLE001
            print("%-16s %-11s EXCEPTION %s: %s" % (engine, name, type(e).__name__, e))


def timing():
    engs = {n: load(n, "digitize_" + n.replace("-", "_")) for n in ("satin", "paint-colour", "paint-flatten", "paint-layers", "paint-lettering")}
    best = lambda f, n=3: min(_t(f) for _ in range(n))

    def _t(f):
        t0 = time.time()
        f()
        return time.time() - t0
    print("%-28s %-9s %-9s | detector alone: %-9s %-9s %-9s | %s" % ("input", "load", "separate", "colour", "flatten", "lettering", "layers: separate_colours with stats"))
    for p in ("samples/saints_input.png", "samples/bull_input.png", "samples/frog_input.webp", "jobs/d75899ad52/artwork.png",
              "samples/muuu_title.png", "samples/muuu_input.png"):
        n = 1 if "muuu" in p else 3
        rgb, alpha = engs["satin"].load_image(str(ROOT / p))
        t_load = best(lambda: engs["satin"].load_image(str(ROOT / p)), n)
        t_sep = best(lambda: engs["satin"].separate_colours(rgb, alpha), n)
        t_c = best(lambda: engs["paint-colour"].paint_measure(rgb, alpha), n)
        t_f = best(lambda: engs["paint-flatten"].paint_measure(rgb, alpha), n)
        t_t = best(lambda: engs["paint-lettering"].paint_detect(rgb, alpha), n)
        t_l = best(lambda: engs["paint-layers"].separate_colours(rgb, alpha, {}), n)
        print("%-28s %-9.2f %-9.2f | %-25s %-9.2f %-9.2f %-9.2f | %.2f" % (Path(p).name, t_load, t_sep, "", t_c, t_f, t_t, t_l))


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "time":
        timing()
    else:
        sys.exit({"leak": leak, "svg": svg, "fqs": fqs}[what](sys.argv[2]) or 0)
