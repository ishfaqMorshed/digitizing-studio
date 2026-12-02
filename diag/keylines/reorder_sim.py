#!/usr/bin/env python3
"""What-if on stitch ORDER only (no engine change): move one pass to the end and re-score with bench's
own simulation.  reorder_sim.py <bench_out> <case> <pass index to move last> <hex of thin colour to report>"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
def load(p, n):
    s = importlib.util.spec_from_file_location(n, str(p)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
bench = load(ROOT / "bench.py", "bench"); ref = load(ROOT / "bench_ref/digitize.py", "refd")
out, case_name, mv, hexc = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
ppm = ref.PPM
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (case.get("vector", case["name"]) + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
data = json.loads((out / (case_name + "_stitches.json")).read_text()); seq = data["colours"]
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
ci = bench.nearest(pal, tuple(int(hexc.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)))
thin = np.load(str(ROOT / "diag/keylines" / ("thin_%s_%s.npy" % (case_name, "%02x%02x%02x" % tuple(pal[ci])))))
edges = np.zeros(lab.shape, bool); edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]; edges[1:] |= lab[1:] != lab[:-1]
depth = ndi.distance_transform_edt(~edges) / ppm
design = lab != -1; n = float(design.sum())
def score(seq, tag):
    top = bench.simulate(lab.shape, seq, shift, pal, ppm)
    wrong = design & (top != lab)
    print("%-28s exact %.2f  within0.3 %.2f  bare %.2f | thin %s recall %.1f%%" % (tag, 100 * (1 - wrong.sum() / n), 100 * (1 - (wrong & (depth > 0.3)).sum() / n),
          100 * (design & (top == -1)).sum() / n, hexc, 100 * (top[thin] == ci).mean()))
score(seq, "as stitched")
seq2 = [c for i, c in enumerate(seq) if i != mv] + [seq[mv]]
print("moving pass %d (%s) to the end" % (mv, seq[mv]["name"]))
score(seq2, "that pass last")
