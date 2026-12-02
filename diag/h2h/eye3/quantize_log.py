#!/usr/bin/env python3
"""eye3 (scratch, read-only import of the Embroidery Digitizer): replay prep.quantize on an h2h case and
print, for every K-means colour, its share of the picture and why it was kept or dropped
(too small / merged into a kept colour / judged a blend of two kept colours / over the colour limit).
    PYTHONDONTWRITEBYTECODE=1 <ED>/.venv/bin/python diag/h2h/eye3/quantize_log.py <case> [max_colors ...]
"""
import sys
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
import cv2
import numpy as np
from sklearn.cluster import KMeans
from digitizer import prep


def rgb_of(lab):
    return cv2.cvtColor(np.uint8([[np.clip(lab, 0, 255)]]), cv2.COLOR_LAB2RGB)[0, 0].tolist()


def replay(case, max_colors, merge_de=22.0, min_share=0.0015):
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
    k = min(max_colors + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
    km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
    centres = km.cluster_centers_
    share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
    order = np.argsort(-share)
    kept = []
    print("%s  max_colors=%d  k-means colours=%d  (working picture %dx%d px)" % (case["name"], max_colors, k, work.shape[1], work.shape[0]))
    for i in order:
        why = "KEPT"
        if share[i] < min_share:
            why = "dropped: under %.2f%% of the picture" % (100 * min_share)
        else:
            near = [(float(np.linalg.norm(centres[i] - centres[j])), j) for j in kept]
            hit = [x for x in near if x[0] < merge_de]
            if hit:
                d, j = min(hit)
                why = "dropped: merged into %s (distance %.0f < %.0f)" % (rgb_of(centres[j]), d, merge_de)
            elif prep._is_blend(centres[i], [centres[j] for j in kept]):
                why = "dropped: judged a blend of two kept colours"
            else:
                kept.append(i)
        print("   %-18s %5.1f%%  %s" % (rgb_of(centres[i]), 100 * share[i], why))
    extra = 1 if tmask.mean() <= 0.05 else 0
    print("   -> %d colours kept before the limit; limit %d thread colours (+%d for the fabric colour)" % (len(kept), max_colors, extra))


if __name__ == "__main__":
    name = sys.argv[1]
    case = common.cases(name, "theirs")[0]
    for mc in ([int(v) for v in sys.argv[2:]] or [int(case["theirs"].get("max_colors", 8))]):
        replay(case, mc)
