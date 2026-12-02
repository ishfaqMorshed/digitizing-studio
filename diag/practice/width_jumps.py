"""Outline satin: histogram of stitched width vs artwork width, and abrupt width jumps along a column."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import analyze_dst as A
spec = importlib.util.spec_from_file_location("ref", ROOT / "bench_ref/digitize.py"); ref = importlib.util.module_from_spec(spec); spec.loader.exec_module(ref)
out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out/bench/baseline"
case = sys.argv[2] if len(sys.argv) > 2 else "saints"
npass = int(sys.argv[3]) if len(sys.argv) > 3 else 10
cs = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case][0]
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (cs.get("vector", case) + "_vector.svg"), cs.get("width_mm"), cs.get("height_mm"), set())
P = ref.PPM
d = json.loads((out / (case + "_stitches.json")).read_text())
shift = np.array([lab.shape[1] / P / 2 - d["centre"][0], lab.shape[0] / P / 2 - d["centre"][1]])
c = d["colours"][npass - 1]
ci = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], c["rgb"])))
dt = ndi.distance_transform_edt(lab == ci) / P
W, AW, jumps, tot = [], [], 0, 0
for b in c["blocks"]:
    seg = np.array(b) + shift
    kind, L, u = A.classify(seg)
    idx = np.nonzero(kind == "satin")[0]
    if len(idx) < 4:
        continue
    mid = (seg[idx] + seg[idx + 1]) / 2
    r, cc = np.clip((mid[:, 1] * P).astype(int), 0, lab.shape[0] - 1), np.clip((mid[:, 0] * P).astype(int), 0, lab.shape[1] - 1)
    # artwork width at the stitch centre: 2 * max dt in a small window
    aw = np.array([2 * dt[max(0, y - 6):y + 7, max(0, x - 6):x + 7].max() for y, x in zip(r, cc)])
    W += list(L[idx]); AW += list(aw)
    consec = np.diff(idx) == 1
    dw = np.abs(np.diff(L[idx]))[consec]
    jumps += int((dw > 0.5).sum()); tot += int(consec.sum())
W, AW = np.array(W), np.array(AW)
print("pass %d %s: %d satin stitches" % (npass, c["name"], len(W)))
for lo, hi in ((0, .7), (.7, .9), (.9, 1.1), (1.1, 1.2), (1.2, 1.4), (1.4, 1.8), (1.8, 2.5), (2.5, 9)):
    s = (AW >= lo) & (AW < hi)
    if s.any():
        print("  artwork width %.1f-%.1f mm: n %5d  stitched width median %.2f (p10 %.2f, p90 %.2f)  -> ratio %.2f" % (lo, hi, s.sum(), np.median(W[s]), *np.percentile(W[s], [10, 90]), np.median(W[s]) / max(np.median(AW[s]), 1e-9)))
print("  consecutive-stitch width jumps > 0.5 mm: %d of %d (%.1f%%)" % (jumps, tot, 100 * jumps / max(tot, 1)))
