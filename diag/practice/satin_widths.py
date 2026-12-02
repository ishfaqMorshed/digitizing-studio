"""Per pass: satin stitch-length (= column width) distribution, run vs satin share, and keyline survival."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import analyze_dst as A
out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out/bench/baseline"
case = sys.argv[2] if len(sys.argv) > 2 else "saints"
d = json.loads((out / (case + "_stitches.json")).read_text())
for n, c in enumerate(d["colours"], 1):
    sat, run, fill = [], [], []
    for b in c["blocks"]:
        seg = np.array(b)
        if len(seg) < 4:
            continue
        kind, L, u = A.classify(seg)
        sat += list(L[kind == "satin"]); run += list(L[kind == "run"]); fill += list(L[kind == "fill"])
    sat = np.array(sat) if sat else np.array([0.0])
    print("pass %2d %-7s blocks %3d | satin st %5d  width p5 %.2f p25 %.2f p50 %.2f p75 %.2f p95 %.2f max %.2f | <1.0mm %4.1f%%  >7mm %d | fill st %5d | run st %5d (run thread %.0f mm)" % (
        n, c["name"], len(c["blocks"]), len(sat), *np.percentile(sat, [5, 25, 50, 75, 95]), sat.max(), 100 * (sat < 1.0).mean(), int((sat > 7).sum()), len(fill), len(run), float(np.sum(run))))
