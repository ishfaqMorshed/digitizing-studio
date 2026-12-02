"""Confusion matrix: artwork colour (rows) vs thread on top in the simulated stitch-out (cols), mm2. Also layer count."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bench", ROOT / "bench.py"); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
ref = bench.load_module(ROOT / "bench_ref/digitize.py", "digitize_ref")
out = Path(sys.argv[1]); case = sys.argv[2]
cs = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case][0]
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (cs.get("vector", case) + "_vector.svg"), cs.get("width_mm"), cs.get("height_mm"), set())
P = ref.PPM
d = json.loads((out / (case + "_stitches.json")).read_text())
shift = np.array([lab.shape[1] / P / 2 - d["centre"][0], lab.shape[0] / P / 2 - d["centre"][1]])
top = bench.simulate(lab.shape, d["colours"], shift, pal, P)
names = [ref.colour_name(c) + str(i) for i, c in enumerate(pal)]
edges = np.zeros(lab.shape, bool); edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]; edges[1:] |= lab[1:] != lab[:-1]
depth = ndi.distance_transform_edt(~edges) / P
print("rows = artwork colour, cols = top thread; mm2 (in brackets: beyond 0.3 mm from any artwork edge)")
print("%-10s" % "" + "".join("%-16s" % n for n in ["bare"] + names) + "  own%")
for i, n in enumerate(names):
    row = lab == i; tot = row.sum()
    cells = []
    for j in [-1] + list(range(len(pal))):
        s = row & (top == j)
        cells.append("%7.1f (%5.1f)  " % (s.sum() / P ** 2, (s & (depth > 0.3)).sum() / P ** 2))
    print("%-10s" % n + "".join(cells) + " %5.1f" % (100 * (row & (top == i)).sum() / max(tot, 1)))
# layers: number of passes covering each pixel
r = int(0.2 * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
layers = np.zeros(lab.shape, np.uint8)
for c in d["colours"]:
    layer = np.zeros(lab.shape, np.uint8)
    for b in c["blocks"]:
        cv2.polylines(layer, [np.round((np.array(b) + shift) * P).astype(np.int32)], False, 1, thickness=2)
    layers += cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker)
des = lab != -1
print("passes covering each point of the design: " + "  ".join("%d layers %.1f%%" % (k, 100 * (layers[des] == k).mean()) for k in range(0, 6)))
