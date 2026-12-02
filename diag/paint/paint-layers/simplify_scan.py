"""Scratch: how much colour error does simplification to a stitchable scale cost, against the ORIGINAL
artwork at viewing distance (same recipe as paint_bench: blur 0.35 mm, Lab distance)?"""
import sys, time
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
PPM, BG = 16, -1
lab = np.load(ROOT / "diag/paint/paint-layers/colours_try_lab.npy")
pal = np.load(ROOT / "diag/paint/paint-layers/colours_try_pal.npy")
K = len(pal)
FABRIC = np.array([221, 221, 221], np.float32)
# the original at 16 px/mm, over fabric (as the bench builds its target)
a = np.asarray(Image.open(ROOT / "samples/muuu_input.png").convert("RGBA")).astype(np.float32)
alpha = a[..., 3] / 255.0
ys, xs = np.nonzero(alpha >= 0.5)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
crop = a[y0:y1, x0:x1]
prem = np.dstack([crop[..., :3] * crop[..., 3:] / 255.0, crop[..., 3:]])
small = cv2.resize(prem, (lab.shape[1], lab.shape[0]), interpolation=cv2.INTER_AREA)
al = small[..., 3:] / 255.0
orig = small[..., :3] + FABRIC * (1 - al)
design = al[..., 0] >= 0.5
def L(rgb):
    l = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    l[..., 0] *= 100.0 / 255.0; l[..., 1:] -= 128.0
    return l
tgt = L(cv2.GaussianBlur(orig, (0, 0), 0.35 * PPM))
def cost(Lm, tag):
    im = np.empty(Lm.shape + (3,), np.float32); im[:] = FABRIC
    im[Lm != BG] = pal[Lm[Lm != BG]]
    dE = np.linalg.norm(L(cv2.GaussianBlur(im, (0, 0), 0.35 * PPM)) - tgt, axis=2)[design]
    n = sum(ndi.label(Lm == k)[1] for k in range(K))
    print("%-34s colour_err %.2f  wrong %.1f%%  bare %.2f%%  pieces %d" % (tag, dE.mean(), 100 * (dE > 20).mean(), 100 * (Lm[design] == BG).mean(), n))
def to_lab(rgb):
    l = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).astype(np.float32).reshape(-1, 3)
    l[:, 0] *= 100.0 / 255.0; l[:, 1:] -= 128.0
    return l
plab = to_lab(pal)
disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * PPM)) + 1,) * 2)
def cores(Lm, w):
    out = np.zeros(Lm.shape, bool)
    for k in range(K):
        m = (Lm == k).astype(np.uint8)
        if m.any():
            core = cv2.morphologyEx(m, cv2.MORPH_OPEN, disc(w / 2))
            out |= (cv2.dilate(core, disc(0.3)) > 0) & (m > 0)
    return out
cost(lab, "12 colours, as quantised")
dsg = lab != BG
img = np.zeros(lab.shape + (3,), np.float32); img[dsg] = pal[lab[dsg]]
for w in (0.6, 0.8, 1.0):
    for blur in (0.25, 0.4):
        fat = cores(lab, w)
        s = blur * PPM
        bl = cv2.GaussianBlur(img, (0, 0), s) / np.maximum(cv2.GaussianBlur(dsg.astype(np.float32), (0, 0), s)[..., None], 1e-3)
        near = ((to_lab(bl[dsg])[:, None, :] - plab[None]) ** 2).sum(axis=2).argmin(axis=1)
        lab1 = lab.copy(); t = lab1[dsg]; t[~fat[dsg]] = near[~fat[dsg]]; lab1[dsg] = t
        cost(lab1, "w %.1f blur %.2f: tone merge only" % (w, blur))
        fat1 = cores(lab1, w)
        d, idx = ndi.distance_transform_edt(~fat1, return_indices=True)
        lab2 = lab1[idx[0], idx[1]]; lab2[~dsg] = BG
        cost(lab2, "w %.1f blur %.2f: + nearest solid" % (w, blur))
# plain mode filter
for r in (0.2, 0.3, 0.4):
    s = r * PPM
    votes = np.stack([cv2.GaussianBlur((lab == k).astype(np.float32), (0, 0), s) for k in range(K)], axis=2)
    m = votes.argmax(axis=2); m[~dsg] = BG
    cost(m, "majority filter sigma %.1f mm" % r)
