#!/usr/bin/env python3
"""bsatin: satin numbers for the Digitizer straight from its own satin paths (trace_satin.py output):
every 'top' path of a satin region is a zig-zag by construction, so no detection is needed here.
Also says how much of it the neutral detector (satinlib.satin_runs) finds."""
import json, sys, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
cases = sys.argv[1:] or ["tiger", "saints", "monogram", "frog"]


def as_run(path):
    p, th = S.throws(path)
    if len(th) < 2:
        return None
    pts = np.array([p[th[0][0]]] + [p[b] for _a, b, _n, _l in th])
    ln = [float(np.hypot(*(p[b] - p[a]))) for a, b, _n, _l in th]
    return dict(pts=pts, parts=[n for _a, _b, n, _l in th], lengths=ln)


res = {}
for case in cases:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    groups = {}
    det = {}
    for r in t["regions"]:
        if r["kind"] != "satin":
            continue
        for k, p in r["paths"]:
            if k != "top" or len(p) < 3:
                continue
            run = as_run(p)
            if run is None:
                continue
            key = r["path"]
            groups.setdefault(key, []).append(run)
            groups.setdefault("all satin", []).append(run)
            wband = "w<1.5" if r["width"] < 1.5 else "w1.5-3" if r["width"] < 3 else "w3-5" if r["width"] < 5 else "w5-7"
            groups.setdefault(wband, []).append(run)
            d = det.setdefault(key, [0, 0])
            d[0] += len(run["lengths"])
            d[1] += sum(len(x["lengths"]) for x in S.satin_runs(p))
    print("=====", case, t["settings"]["fabric"])
    res[case] = {}
    for key in ("all satin", "turning-single", "turning-rail", "split", "tatami-fallback", "w<1.5", "w1.5-3", "w3-5", "w5-7"):
        if key not in groups:
            continue
        s = S.summarise(groups[key])
        res[case][key] = s
        print("%-15s paths %4d stitches %6d | len p5/25/50/75/95/99 %s max %.2f | <1mm %.1f%% >7mm %.2f%% (n %d, >9mm %d) split %.2f%% (n %d)" % (
            key, s["runs"], s["stitches"], s["len_p5_25_50_75_95_99"], s["len_max"], s["len_lt1"], s["len_gt7"], s["n_gt7"], s["n_gt9"], s["split_pct"], s["n_split"]))
        print("                same-edge gap p5/25/50/75/95/99 %s | outer p5/50/95/99 %s cv %.3f | inner p5/50/95 %s" % (
            s["gap_p5_25_50_75_95_99"], s["outer_p5_50_95_99"], s["outer_cv"], s["inner_p5_50_95"]))
        print("                straight %s | curve %s | tight %s" % (s["outer_straight"], s["outer_curve"], s["outer_tight"]))
        print("                edge jitter |d| p50/90/99 %s  inset>0.3mm %.2f%%  outset>0.15mm %.2f%%" % (s["jit_abs_p50_90_99"], s["inset_gt03"], s["outset_gt015"]))
    for key, (a, b) in det.items():
        print("   detector finds %d of %d %s stitches (%.1f%%)" % (b, a, key, 100.0 * b / max(a, 1)))
(ROOT / "out/h2h/x-bsatin/measure_trace.json").write_text(json.dumps(res, indent=1))
