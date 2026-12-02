"""How do stitches meet the artwork edge they define? For every top-layer stitch that ends within 0.5 mm of an
artwork edge of its own colour, the angle between the stitch and the edge (90 = square on, like satin; 0 = lying along it).
Also: local shape width under each fill stitch (is the shape narrow enough for satin?)."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import analyze_dst as A
spec = importlib.util.spec_from_file_location("ref", ROOT / "bench_ref/digitize.py"); ref = importlib.util.module_from_spec(spec); spec.loader.exec_module(ref)
out = Path(sys.argv[1]); case = sys.argv[2]
cs = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case][0]
lab, pal, _ = ref.read_svg(ROOT / "bench_ref" / (cs.get("vector", case) + "_vector.svg"), cs.get("width_mm"), cs.get("height_mm"), set())
P = ref.PPM
d = json.loads((out / (case + "_stitches.json")).read_text())
shift = np.array([lab.shape[1] / P / 2 - d["centre"][0], lab.shape[0] / P / 2 - d["centre"][1]])
H, W = lab.shape
for n, c in enumerate(d["colours"], 1):
    ci = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], c["rgb"])))
    m = lab == ci
    sd = cv2.GaussianBlur((ndi.distance_transform_edt(m) - ndi.distance_transform_edt(~m)).astype(np.float32), (0, 0), 3)
    gy, gx = np.gradient(sd)
    dt = ndi.distance_transform_edt(m) / P
    # local width of the shape = 2 * dt at the nearest skeleton-ish maximum: use grey dilation of dt
    wloc = 2 * ndi.maximum_filter(dt, size=int(8 * P) + 1)
    ang, wfill, lenfill = [], [], []
    for b in c["blocks"]:
        seg = np.array(b) + shift
        if len(seg) < 4:
            continue
        kind, L, u = A.classify(seg)
        for i in np.nonzero((kind != "run") & (L > 0.8))[0]:
            for e in (seg[i], seg[i + 1]):
                x, y = int(round(e[0] * P)), int(round(e[1] * P))
                if 0 <= x < W and 0 <= y < H and abs(sd[y, x]) < 0.5 * P:
                    g = np.array([gx[y, x], gy[y, x]]); gn = np.linalg.norm(g)
                    if gn > 1e-6:
                        ang.append(np.degrees(np.arcsin(min(1.0, abs(float(u[i] @ g) / gn)))))   # 90 = square to the edge
            if kind[i] == "fill":
                mid = (seg[i] + seg[i + 1]) / 2
                x, y = int(np.clip(mid[0] * P, 0, W - 1)), int(np.clip(mid[1] * P, 0, H - 1))
                if m[y, x]:
                    wfill.append(wloc[y, x]); lenfill.append(L[i])
    if len(ang) < 20:
        continue
    ang = np.array(ang); wfill = np.array(wfill) if wfill else np.array([0.0]); lenfill = np.array(lenfill) if lenfill else np.array([0.0])
    print("pass %2d %-7s edge-ending stitches %5d: meet edge at <30deg %4.1f%%  30-60 %4.1f%%  >60 %4.1f%% | tatami thread lying in shapes under 7 mm wide: %4.1f%% (under 4 mm: %4.1f%%) of %5.0f mm" % (
        n, c["name"], len(ang), 100 * (ang < 30).mean(), 100 * ((ang >= 30) & (ang < 60)).mean(), 100 * (ang >= 60).mean(),
        100 * lenfill[wfill < 7].sum() / max(lenfill.sum(), 1e-9), 100 * lenfill[wfill < 4].sum() / max(lenfill.sum(), 1e-9), lenfill.sum()))
