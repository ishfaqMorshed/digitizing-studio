#!/usr/bin/env python3
"""How much of the gold keyline does stage 1 (colour separation) lose before any stitch decision?
Compares, at source resolution: raw nearest-palette labels vs the label map separate_colours returns."""
import importlib.util, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", str(ROOT / "engines/baseline/digitize.py"))
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
rgb, alpha = eng.load_image(str(ROOT / "samples/saints_input.png"))
lab, pal = eng.separate_colours(rgb, alpha)
print("palette", [tuple(int(v) for v in c) for c in pal])
g = min(range(len(pal)), key=lambda i: np.linalg.norm(pal[i] - np.array([253, 190, 12])))
d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
raw = d.argmin(axis=2); raw[alpha < 0.5] = -1
lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
flat = (hi - lo).max(axis=2) <= 18
sure = flat | (d.min(axis=2) < 30)
ys, xs = np.where(alpha > 0.5); k = (xs.max() - xs.min() + 1) / 88.0
print("source px per mm: %.2f" % k)
G_raw, G_fin = raw == g, lab == g
print("gold px: raw nearest-colour %.1f mm2, kept by separate_colours %.1f mm2" % (G_raw.sum() / k ** 2, G_fin.sum() / k ** 2))
# thin part of raw gold (width < 1.3 mm)
r = int(round(0.65 * k)); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
thin_raw = G_raw & ~(cv2.dilate(cv2.morphologyEx(G_raw.astype(np.uint8), cv2.MORPH_OPEN, ker), np.ones((5, 5), np.uint8)) > 0)
sk = skeletonize(thin_raw)
dt = ndi.distance_transform_edt(G_raw)
w = 2 * dt[sk] / k
print("raw thin gold centreline: %.0f mm; of it kept as gold in the label map: %.0f mm (%.0f%%)"
      % (sk.sum() / k, (sk & G_fin).sum() / k, 100 * (sk & G_fin).sum() / sk.sum()))
for lo_, hi_ in ((0, 0.2), (0.2, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 9)):
    sel = sk.copy(); sel[sk] = (w >= lo_) & (w < hi_)
    print("   raw width %.1f-%.1f mm: %5.0f mm of centreline, kept %3.0f%%, 'sure' pixels %3.0f%%"
          % (lo_, hi_, sel.sum() / k, 100 * (sel & G_fin).sum() / max(sel.sum(), 1), 100 * (sel & sure).sum() / max(sel.sum(), 1)))
n_raw = ndi.label(ndi.binary_dilation(thin_raw, iterations=1), structure=np.ones((3, 3)))[1]
thin_fin = G_fin & ~(cv2.dilate(cv2.morphologyEx(G_fin.astype(np.uint8), cv2.MORPH_OPEN, ker), np.ones((5, 5), np.uint8)) > 0)
n_fin = ndi.label(thin_fin, structure=np.ones((3, 3)))[1]
print("separate thin gold pieces: raw %d, after separate_colours %d" % (n_raw, n_fin))
np.save(str(ROOT / "diag/keylines/src_raw_gold.npy"), G_raw); np.save(str(ROOT / "diag/keylines/src_fin_gold.npy"), G_fin)
# picture: kept gold = dark yellow, lost gold = red
img = np.full(raw.shape + (3,), 235, np.uint8)
img[G_fin] = (0, 170, 220); img[G_raw & ~G_fin] = (0, 0, 255); img[~G_raw & G_fin] = (255, 120, 0)
x0, y0 = xs.min(), ys.min()
c = img[int(y0 + 22 * k):int(y0 + 46 * k), int(x0 + 10 * k):int(x0 + 52 * k)]
cv2.imwrite(str(ROOT / "diag/keylines/src_hair_story.png"), cv2.resize(c, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_NEAREST))
