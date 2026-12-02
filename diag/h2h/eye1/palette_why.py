#!/usr/bin/env python3
"""eye1: list every k-means colour prep.quantize finds in a case and why it is kept or dropped (read-only import).
    nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/palette_why.py frog [fqs ...]"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from sklearn.cluster import KMeans  # noqa: E402
from digitizer import prep  # noqa: E402


def rgb_of(c):
    return tuple(int(v) for v in cv2.cvtColor(np.asarray(c, np.float32).astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3))


for case in common.cases(",".join(sys.argv[1:]), "theirs"):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    work, tmask = prep.resample(rgb, transparent, rgb.shape[1] * mm, rgb.shape[0] * mm)
    lab = cv2.cvtColor(work, cv2.COLOR_RGB2LAB).astype(np.float32)
    grad = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1) ** 2
    core = grad <= cv2.erode(grad, np.ones((5, 5), np.uint8)) + 1e-3
    flat = ((grad < np.percentile(grad, 85)) | core) & ~tmask
    sample = lab[flat] if flat.sum() > 500 else lab[~tmask].reshape(-1, 3)
    if len(sample) > 60000:
        sample = sample[np.random.default_rng(0).choice(len(sample), 60000, replace=False)]
    k = min(8 + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
    km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
    centres = km.cluster_centers_
    share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
    kept = []
    print(case["name"], "- k-means colours on the flat pixels (k=%d):" % k)
    for i in np.argsort(-share):
        why = "KEPT"
        if share[i] < 0.0015:
            why = "dropped: share under 0.15 % (min_share, prep.py:104)"
        elif any(np.linalg.norm(centres[i] - centres[j]) < 22.0 for j in kept):
            j = min(kept, key=lambda j: np.linalg.norm(centres[i] - centres[j]))
            why = "dropped: within 22 of kept colour %s (merge_de)" % (rgb_of(centres[j]),)
        elif prep._is_blend(centres[i], [centres[j] for j in kept]):
            why = "dropped: read as a blend of two kept colours (prep.py:108)"
        else:
            kept.append(i)
        print("   rgb %-16s share %6.2f%%  -> %s" % (rgb_of(centres[i]), 100 * share[i], why))
