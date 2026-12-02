"""Scratch: the simple colour stand-in. Times each step and saves the label picture."""
import sys, time
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
PPM = 16
name = sys.argv[1] if len(sys.argv) > 1 else "samples/muuu_input.png"
W_MM = float(sys.argv[2]) if len(sys.argv) > 2 else 127.0
t0 = time.time()
a = np.asarray(Image.open(ROOT / name).convert("RGBA")).astype(np.float32)
alpha = a[..., 3] / 255.0
ys, xs = np.nonzero(alpha >= 0.5)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
mm = min(W_MM / (x1 - x0), W_MM / (y1 - y0))
k = PPM * mm
crop = a[y0:y1, x0:x1]
prem = np.dstack([crop[..., :3] * crop[..., 3:] / 255.0, crop[..., 3:]])
W, H = int(round((x1 - x0) * k)), int(round((y1 - y0) * k))
small = cv2.resize(prem, (W, H), interpolation=cv2.INTER_AREA)
al = small[..., 3] / 255.0
design = al >= 0.5
rgb = np.clip(small[..., :3] / np.maximum(al[..., None], 1e-3), 0, 255).astype(np.uint8)
print("resize %.1fs" % (time.time() - t0), W, H, "design mm2 %.0f" % (design.sum() / PPM ** 2)); t0 = time.time()
idx = ndi.distance_transform_edt(~design, return_distances=False, return_indices=True)
full = rgb[idx[0], idx[1]]
print("fill %.1fs" % (time.time() - t0)); t0 = time.time()
for ks in (5, 7, 11):
    t0 = time.time()
    sm = cv2.medianBlur(full, ks)
    print("median %d %.2fs" % (ks, time.time() - t0))
sm = cv2.medianBlur(full, 7)
def to_lab(rgb):
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] *= 100.0 / 255.0
    lab[..., 1:] -= 128.0
    return lab
L = to_lab(sm)
px = L[design]
step = max(1, len(px) // 150000)
cv2.setRNGSeed(11)
t0 = time.time()
_, _, cen = cv2.kmeans(px[::step], 12, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2), 3, cv2.KMEANS_PP_CENTERS)
print("kmeans %.1fs" % (time.time() - t0)); t0 = time.time()
lab = np.full(design.shape, -1, np.int32)
d = ((px[:, None, :] - cen[None]) ** 2).sum(axis=2)
lab[design] = d.argmin(axis=1)
print("label %.1fs" % (time.time() - t0)); t0 = time.time()
share = np.bincount(lab[design], minlength=12) / design.sum()
pal = np.array([rgb[lab == i].mean(axis=0) for i in range(12)])
for i in np.argsort(-share):
    print("  %2d  share %.3f  lab %s  rgb %s" % (i, share[i], cen[i].round(0), pal[i].round(0)))
D = np.linalg.norm(cen[:, None] - cen[None], axis=2)
np.set_printoptions(linewidth=200)
print(D.round(0))
vis = np.full(lab.shape + (3,), 221, np.uint8)
vis[design] = pal[lab[design]].astype(np.uint8)
Image.fromarray(vis).save(ROOT / "diag/paint/paint-layers/colours_try.png")
np.save(ROOT / "diag/paint/paint-layers/colours_try_lab.npy", lab)
np.save(ROOT / "diag/paint/paint-layers/colours_try_pal.npy", pal)
# fragments per colour
for i in np.argsort(-share):
    cc, n = ndi.label(lab == i)
    sizes = np.bincount(cc.ravel())[1:] / PPM ** 2
    print("  colour %2d: %5d pieces, %4d >= 0.25 mm2, %4d >= 1 mm2, %4d >= 4 mm2; area in pieces >= 1 mm2: %.2f" % (
        i, n, (sizes >= 0.25).sum(), (sizes >= 1).sum(), (sizes >= 4).sum(), sizes[sizes >= 1].sum() / sizes.sum()))
