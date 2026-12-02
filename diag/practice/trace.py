"""Trace what the baseline engine decides for every piece: pass order, stitch type, widths."""
import importlib.util, json, sys, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
eng_dir = ROOT / "engines" / (sys.argv[2] if len(sys.argv) > 2 else "baseline")
spec = importlib.util.spec_from_file_location("eng", eng_dir / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
case_name = sys.argv[1] if len(sys.argv) > 1 else "saints"
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]

log = []          # one dict per pass
cur = {}
orig_sc, orig_bs, orig_ta, orig_ss, orig_up = eng.stitch_colour, eng.blob_satin, eng.tatami, eng.stroke_stitches, eng.uncovered_patches
calls = []
def bs(poly, fab):
    r = orig_bs(poly, fab)
    calls.append(("blob_satin" if r else "blob_satin_rejected", poly.area, r))
    return r
def ta(poly, angle, fab):
    r = orig_ta(poly, angle, fab)
    calls.append(("tatami", poly.area, r, angle))
    return r
def ss(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0)):
    r = orig_ss(mask, dt, fab, as_run, fine, min_hw, off)
    calls.append(("run" if as_run else ("fine_satin" if fine else "satin"), 0, r))
    return r
def up(m, blocks, fab, off=(0, 0)):
    n0 = len(calls)
    r = orig_up(m, blocks, fab, off)
    for i in range(n0, len(calls)):
        calls[i] = ("patch:" + calls[i][0],) + calls[i][1:]
    return r
def sc(comps, later, fab, angle, warnings, name, text_reset=False):
    rows = []
    items = []
    for c in comps:
        calls.clear()
        it = orig_sc([c], later, fab, angle, warnings, name, text_reset)
        items += it
        nst = sum(len(b) for blocks in it for b in blocks)
        rows.append(dict(stroke=bool(c["stroke"]), outer=bool(c.get("outer", False)), area=round(float(c["area"]), 1), med=round(float(c["med"]), 2),
                         p10=round(float(c["p10"]), 2), p90=round(float(c["p90"]), 2), length=round(float(c["length"]), 1),
                         how=[k[0] for k in calls], blocks=sum(len(b) for b in it), stitches=nst,
                         bbox=[int(c["sl"][1].start / eng.PPM), int(c["sl"][0].start / eng.PPM), int(c["sl"][1].stop / eng.PPM), int(c["sl"][0].stop / eng.PPM)]))
    log.append(dict(name=name, angle=angle, pieces=rows))
    return items
eng.stitch_colour, eng.blob_satin, eng.tatami, eng.stroke_stitches, eng.uncovered_patches = sc, bs, ta, ss, up
out = ROOT / "diag/practice/trace_out" / case_name
out.parent.mkdir(parents=True, exist_ok=True)
sheet = eng.digitize(str(ROOT / case["image"]), str(out), **case["args"])
(ROOT / "diag/practice" / ("trace_%s.json" % case_name)).write_text(json.dumps(log, indent=1))
print("notes:", sheet["notes"]); print("warnings:", sheet["warnings"])
for n, p in enumerate(log):
    print("\nPASS %d  %-10s angle %4d  pieces %d" % (n + 1, p["name"], p["angle"], len(p["pieces"])))
    for r in sorted(p["pieces"], key=lambda r: -r["area"]):
        print("   %-6s%s area %7.1f  med %5.2f p10 %5.2f p90 %5.2f len %6.1f  blocks %2d st %5d  %s  bbox %s" % (
            "LINE" if r["stroke"] else "solid", "*" if r["outer"] else " ", r["area"], r["med"], r["p10"], r["p90"], r["length"], r["blocks"], r["stitches"],
            ",".join(sorted(set(r["how"]))) + ("(x%d)" % len(r["how"]) if len(r["how"]) > 1 else ""), r["bbox"]))
