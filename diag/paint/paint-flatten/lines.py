"""Look at the dark fine detail the median removes (candidate line work)."""
import json, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-flatten/digitize.py", "digitize")
eng.PAINT_LOG = {}
out, pal = eng.flatten_painting(str(ROOT / "samples/muuu_input.png"), 127, 127, {})
L = eng.PAINT_LOG
col, mask, flat = L["col"], L["mask"], L["flat"]
P = eng.PAINT_PPM
Lo, Lf = eng.paint_lab(col)[..., 0], eng.paint_lab(flat.astype(np.float32))[..., 0]
d = Lf - Lo
for T in (12, 20):
    det = (d > T) & mask
    dens = cv2.blur(det.astype(np.float32), (int(2.0 * P) | 1,) * 2)
    print("T=%d: dark detail %.1f%% of design; density p50 %.2f p90 %.2f (at detail pixels)" % (T, 100 * det.sum() / mask.sum(), np.median(dens[det]), np.percentile(dens[det], 90)))
    vis = np.full(col.shape, 255, np.uint8)
    vis[mask] = (230, 230, 230)
    vis[det & (dens <= 0.22)] = (0, 0, 0)
    vis[det & (dens > 0.22)] = (230, 120, 0)
    Image.fromarray(vis).resize((vis.shape[1] * 2, vis.shape[0] * 2), Image.NEAREST).save(ROOT / ("diag/paint/paint-flatten/lines_T%d.png" % T))
    H, W = mask.shape
    for name, (fx0, fy0, fx1, fy1) in dict(cow=(0.1, 0.2, 0.58, 0.52), dog=(0.52, 0.42, 0.96, 0.7), title=(0.0, 0.0, 0.52, 0.3)).items():
        a = vis[int(fy0 * H):int(fy1 * H), int(fx0 * W):int(fx1 * W)]
        b = np.clip(col, 0, 255).astype(np.uint8)[int(fy0 * H):int(fy1 * H), int(fx0 * W):int(fx1 * W)]
        Image.fromarray(np.vstack([b, a])).resize((a.shape[1] * 2, a.shape[0] * 4), Image.NEAREST).save(ROOT / ("diag/paint/paint-flatten/lines_T%d_%s.png" % (T, name)))
