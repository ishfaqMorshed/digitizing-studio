"""Scratch: P1 - what is stitchable as a fill, what becomes of the rest."""
import sys, time
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
ROOT = Path(__file__).resolve().parents[3]
PPM, BG = 16, -1
lab = np.load(ROOT / "diag/paint/paint-layers/colours_try_lab.npy")
pal = np.load(ROOT / "diag/paint/paint-layers/colours_try_pal.npy")
K = len(pal)
MIN_W, MIN_A, BLUR = 1.0, 1.0, 0.4
def to_lab(rgb):
    l = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).astype(np.float32).reshape(-1, 3)
    l[:, 0] *= 100.0 / 255.0; l[:, 1:] -= 128.0
    return l
plab = to_lab(pal)
disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * PPM)) + 1,) * 2)
def cores(L, w=MIN_W):
    out = np.zeros(L.shape, bool)
    for k in range(K):
        m = (L == k).astype(np.uint8)
        if not m.any():
            continue
        core = cv2.morphologyEx(m, cv2.MORPH_OPEN, disc(w / 2))
        out |= (cv2.dilate(core, disc(0.3)) > 0) & (m > 0)
    return out
t0 = time.time()
design = lab != BG
fat = cores(lab)
print("fat share of design %.3f  (%.1fs)" % (fat[design].mean(), time.time() - t0)); t0 = time.time()
img = np.zeros(lab.shape + (3,), np.float32)
img[design] = pal[lab[design]]
s = BLUR * PPM
num = cv2.GaussianBlur(img, (0, 0), s)
den = cv2.GaussianBlur(design.astype(np.float32), (0, 0), s)
bl = num / np.maximum(den[..., None], 1e-3)
bl_lab = to_lab(bl[design])
near = ((bl_lab[:, None, :] - plab[None]) ** 2).sum(axis=2).argmin(axis=1)
lab1 = lab.copy()
tmp = lab1[design]
tmp[~fat[design]] = near[~fat[design]]
lab1[design] = tmp
fat1 = cores(lab1)
print("fat1 share %.3f  (%.1fs)" % (fat1[design].mean(), time.time() - t0)); t0 = time.time()
dist, idx = ndi.distance_transform_edt(~fat1, return_indices=True)
lab2 = lab1[idx[0], idx[1]]
lab2[~design] = BG
far = design & (dist > MIN_W * PPM)
print("far-from-fat share %.4f" % far[design].mean())
lab2[far] = BG
def show(L, name):
    vis = np.full(L.shape + (3,), 221, np.uint8)
    vis[L != BG] = pal[L[L != BG]].astype(np.uint8)
    Image.fromarray(vis).save(ROOT / ("diag/paint/paint-layers/%s.png" % name))
show(lab1, "simp_lab1"); show(lab2, "simp_lab2")
np.save(ROOT / "diag/paint/paint-layers/simp_lab2.npy", lab2)
share = np.bincount(lab2[lab2 != BG], minlength=K) / design.sum()
tot = 0
for k in np.argsort(-share):
    cc, n = ndi.label(lab2 == k)
    sizes = np.bincount(cc.ravel())[1:] / PPM ** 2
    tot += n
    print("  colour %2d %-18s share %.3f: %4d pieces, %4d < 1.5 mm2, %4d < 3 mm2, %4d >= 10 mm2" % (
        k, pal[k].round(0), share[k], n, (sizes < 1.5).sum(), (sizes < 3).sum(), (sizes >= 10).sum()))
print("total pieces", tot)
# changed share
print("pixels whose colour changed: %.3f" % ((lab2 != lab) & design).sum().__truediv__(design.sum()))
# colour error estimate at viewing distance (0.35 mm blur) of lab2 against lab (palette colours)
def blur_lab(L):
    im = np.full(L.shape + (3,), 221, np.float32); im[L != BG] = pal[L[L != BG]]
    b = cv2.GaussianBlur(im, (0, 0), 0.35 * PPM)
    l = cv2.cvtColor(np.clip(b, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    l[..., 0] *= 100.0 / 255.0; l[..., 1:] -= 128.0
    return l
dE = np.linalg.norm(blur_lab(lab) - blur_lab(lab2), axis=2)[design]
print("simplification cost at viewing distance: mean dE %.2f, >20: %.1f%%" % (dE.mean(), 100 * (dE > 20).mean()))
