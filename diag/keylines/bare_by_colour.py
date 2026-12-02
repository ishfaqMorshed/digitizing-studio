#!/usr/bin/env python3
"""Which artwork colour does the bare fabric (bench simulation) belong to?  bare_by_colour.py <bench_out> <case>"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
def load(p, n):
    s = importlib.util.spec_from_file_location(n, str(p)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
bench = load(ROOT / "bench.py", "bench"); ref = load(ROOT / "bench_ref/digitize.py", "refd")
out, case_name = Path(sys.argv[1]), sys.argv[2]
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
ppm = ref.PPM
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (case.get("vector", case["name"]) + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
data = json.loads((out / (case_name + "_stitches.json")).read_text()); seq = data["colours"]
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
top = bench.simulate(lab.shape, seq, shift, pal, ppm)
design = lab != -1; bare = design & (top == -1)
print("design area %.0f mm2; bare %.1f mm2 (%.2f%%)" % (design.sum() / ppm ** 2, bare.sum() / ppm ** 2, 100 * bare.sum() / design.sum()))
for k in range(len(pal)):
    b = (bare & (lab == k)).sum() / ppm ** 2
    if b > 0.05:
        print("   artwork colour #%02x%02x%02x: bare %.1f mm2 (%.0f%% of all bare)" % (*pal[k], b, 100 * b * ppm ** 2 / bare.sum()))
