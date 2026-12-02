#!/usr/bin/env python3
"""Seams between tatami sections. A section's rows are 0.4 mm apart with a return pass in each gap;
the gap BETWEEN two sections only gets a return pass if a neighbour happens to finish against it
(section_points adds one extra half-row at the END of a section, in its stitching direction).
Counts seams with 0 / 1 / 2 passes in the joining gap, by length.  Usage: seams.py <engine dir> <flags or none> <case...>"""
import importlib.util, json, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
engine, flags = Path(sys.argv[1]).resolve(), sys.argv[2]
os.environ["XFILLS"] = "" if flags == "none" else flags
cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
for case_name in sys.argv[3:]:
    spec = importlib.util.spec_from_file_location("digitize_seam", engine / "digitize.py")
    eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
    fills, st = [], dict(cur=None)
    o_fp, o_sp = eng.fill_points, eng.section_points

    def fill_points(poly, angle, spacing, L, start, router, mark=False):
        st["cur"] = [] if mark else None
        r = o_fp(poly, angle, spacing, L, start, router, mark)
        if mark:
            fills.append(st["cur"])
        st["cur"] = None
        return r

    def section_points(sec, L, from_top, from_left):
        if st["cur"] is not None:
            st["cur"].append((sec, from_top))
        return o_sp(sec, L, from_top, from_left)

    eng.fill_points, eng.section_points = fill_points, section_points
    case = cases[case_name]
    out = ROOT / "diag" / "fills" / "cap_out" / "seams"
    out.mkdir(parents=True, exist_ok=True)
    eng.digitize(str(ROOT / case["image"]), str(out / case_name), **case["args"])
    tot = {0: [0, 0.0], 1: [0, 0.0], 2: [0, 0.0]}
    single = [0, 0.0]
    for secs in fills:
        first = {}
        for i, (s, _) in enumerate(secs):
            first.setdefault(s[0][0], []).append(i)
            if len(s) == 1:
                single[0] += 1; single[1] += s[0][3] - s[0][2]
        for i, (s, top) in enumerate(secs):
            k, _, x0, x1 = s[-1]
            for j in first.get(k + 1, []):
                s2, top2 = secs[j]
                ov = min(x1, s2[0][3]) - max(x0, s2[0][2])
                if ov <= 0.3:
                    continue
                n = (1 if (top and len(s) > 1) else 0) + (1 if ((not top2) and len(s2) > 1) else 0)
                tot[n][0] += 1; tot[n][1] += ov
    L = sum(v[1] for v in tot.values())
    print("%s [%s]: %d seams, %.0f mm | joining gap has NO return pass (half density line): %d seams, %.0f mm (%.0f%%) | one pass (correct): %d, %.0f mm (%.0f%%) | "
          "two passes (double density line): %d, %.0f mm (%.0f%%) | single-row sections: %d, %.0f mm"
          % (case_name, flags, sum(v[0] for v in tot.values()), L, tot[0][0], tot[0][1], 100 * tot[0][1] / max(L, 1e-9), tot[1][0], tot[1][1], 100 * tot[1][1] / max(L, 1e-9),
             tot[2][0], tot[2][1], 100 * tot[2][1] / max(L, 1e-9), single[0], single[1]))
