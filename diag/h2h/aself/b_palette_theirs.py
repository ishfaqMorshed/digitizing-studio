#!/usr/bin/env python3
"""Why does Digitizer's palette drop a colour? Replays prep.quantize's choice of colours (read-only import) and
prints, for every k-means centre, whether it was kept, merged (within delta-E 22 of a kept one), dropped as too small,
or dropped as a 'blend' lying between two kept colours.   <ED>/.venv/bin/python diag/h2h/aself/b_palette_theirs.py <image> <width_mm>"""
import sys
from pathlib import Path
import cv2
import numpy as np
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
from digitizer import prep
from sklearn.cluster import KMeans

img, width = sys.argv[1], float(sys.argv[2])
max_colors = int(sys.argv[3]) if len(sys.argv) > 3 else 8
rgb, transparent = prep.load(img)
rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm = width / ink_w
work, tmask = prep.resample(rgb, transparent, rgb.shape[1] * mm, rgb.shape[0] * mm)
lab = cv2.cvtColor(work, cv2.COLOR_RGB2LAB).astype(np.float32)
grad = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1) ** 2
core = grad <= cv2.erode(grad, np.ones((5, 5), np.uint8)) + 1e-3
flat = ((grad < np.percentile(grad, 85)) | core) & ~tmask
sample = lab[flat] if flat.sum() > 500 else lab[~tmask].reshape(-1, 3)
if len(sample) > 60000:
    sample = sample[np.random.default_rng(0).choice(len(sample), 60000, replace=False)]
k = min(max_colors + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
centres = km.cluster_centers_
share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
to_rgb = lambda c: cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3)
kept = []
print("k-means centres: %d (max_colors %d + 4); transparent share %.2f" % (k, max_colors, tmask.mean()))
for i in np.argsort(-share):
    c = "#%02x%02x%02x" % tuple(int(v) for v in to_rgb(centres[i]))
    if share[i] < 0.0015:
        print("   %s share %.4f  dropped: too small" % (c, share[i])); continue
    near = [j for j in kept if np.linalg.norm(centres[i] - centres[j]) < 22.0]
    if near:
        print("   %s share %.4f  merged: within delta-E 22 of #%02x%02x%02x" % (c, share[i], *[int(v) for v in to_rgb(centres[near[0]])])); continue
    if prep._is_blend(centres[i], [centres[j] for j in kept]):
        # which pair
        pair = None
        K = [centres[j] for j in kept]
        for a in range(len(K)):
            for b in range(a + 1, len(K)):
                ab = K[b] - K[a]
                t = np.dot(centres[i] - K[a], ab) / max(np.dot(ab, ab), 1e-9)
                if 0.08 < t < 0.92 and np.linalg.norm(K[a] + t * ab - centres[i]) < 14.0:
                    pair = ("#%02x%02x%02x" % tuple(int(v) for v in to_rgb(K[a])), "#%02x%02x%02x" % tuple(int(v) for v in to_rgb(K[b])), round(float(t), 2))
        print("   %s share %.4f  DROPPED AS A BLEND of %s" % (c, share[i], pair)); continue
    kept.append(i)
    print("   %s share %.4f  kept (%d)" % (c, share[i], len(kept)))
extra = 1 if tmask.mean() <= 0.05 else 0
print("kept %d; the first %d are used (max_colors%s)" % (len(kept), max_colors + extra, " + 1 for the fabric colour" if extra else ""))
