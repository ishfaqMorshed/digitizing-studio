#!/usr/bin/env python3
"""eye1: why the dark-grey cross of 'saints' is sewn in red by the Embroidery Digitizer (read-only import of its package).
Run with the Digitizer's Python:  nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/grey_to_red.py
"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import prep  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402

img = ROOT / "samples" / "saints_input.png"
rgb, transparent = prep.load(img)
rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm = 88.0 / ink_w
work, tmask = prep.resample(rgb, transparent, rgb.shape[1] * mm, rgb.shape[0] * mm)
labels, palette, background = prep.quantize(work, tmask, max_colors=8)
print("palette kept by quantize (max_colors=8):", [tuple(int(v) for v in p) for p in palette], "background label", background)

# the same k-means as prep.quantize, to list every centre and what happened to it
lab = cv2.cvtColor(work, cv2.COLOR_RGB2LAB).astype(np.float32)
grad = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1) ** 2
core = grad <= cv2.erode(grad, np.ones((5, 5), np.uint8)) + 1e-3
flat = ((grad < np.percentile(grad, 85)) | core) & ~tmask
sample = lab[flat]
if len(sample) > 60000:
    sample = sample[np.random.default_rng(0).choice(len(sample), 60000, replace=False)]
k = min(8 + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
centres = km.cluster_centers_
share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
kept = []
for i in np.argsort(-share):
    rgb_i = cv2.cvtColor(centres[i].astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3)
    why = "KEPT"
    if share[i] < 0.0015:
        why = "dropped: tiny share"
    elif any(np.linalg.norm(centres[i] - centres[j]) < 22.0 for j in kept):
        j = min(kept, key=lambda j: np.linalg.norm(centres[i] - centres[j]))
        why = "dropped: merged (dE %.1f < 22) into rgb %s" % (np.linalg.norm(centres[i] - centres[j]),
                                                              tuple(int(v) for v in cv2.cvtColor(centres[j].astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3)))
    elif prep._is_blend(centres[i], [centres[j] for j in kept]):
        why = "dropped: read as a BLEND of two kept colours (_is_blend)"
    else:
        kept.append(i)
    print("  centre rgb %-16s share %5.1f%%  lab8 %s  -> %s" % (tuple(int(v) for v in rgb_i), 100 * share[i], np.round(centres[i]).astype(int), why))

# where do dark-grey pixels (the cross) go?
grey = np.array([[[101, 101, 100]]], np.uint8)
g = cv2.cvtColor(grey, cv2.COLOR_RGB2LAB).astype(np.float32).reshape(3)
pal_lab = cv2.cvtColor(palette.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32).reshape(-1, 3)
for p, pl in zip(palette, pal_lab):
    print("  distance of dark grey (101,101,100) lab8 %s to palette rgb %-16s lab8 %s : %.1f" % (np.round(g).astype(int), tuple(int(v) for v in p), np.round(pl).astype(int), np.linalg.norm(g - pl)))
m = (np.abs(work.astype(int) - np.array([101, 101, 100])).max(axis=2) < 18) & ~tmask
vals, counts = np.unique(labels[m], return_counts=True)
print("dark-grey pixels in the working image: %d; labels they received:" % m.sum(), {(-1 if v < 0 else tuple(int(x) for x in palette[v])): int(c) for v, c in zip(vals, counts)})
