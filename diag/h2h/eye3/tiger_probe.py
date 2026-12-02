#!/usr/bin/env python3
"""eye3 (scratch, read-only import): what label does the Embroidery Digitizer give to the tiger's grey lip line,
and how big is the amber iris in the artwork?   <ED>/.venv/bin/python diag/h2h/eye3/tiger_probe.py"""
import sys
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
import numpy as np, cv2
from digitizer import prep, pipeline
case = common.cases("tiger", "theirs")[0]
img = common.image_path(case)
rgb, transparent = prep.load(img)
c_rgb, c_tr, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm = min(case["width_mm"] / ink_w, case["height_mm"] / ink_h)
work, tmask = prep.resample(c_rgb, c_tr, c_rgb.shape[1] * mm, c_rgb.shape[0] * mm)
labels, palette, background = prep.quantize(work, tmask, max_colors=8)
print("palette:", palette.tolist(), "background label", background)
a = work.astype(int)
grey = (np.abs(a[..., 0] - a[..., 1]) < 14) & (np.abs(a[..., 1] - a[..., 2]) < 14) & (a[..., 0] > 70) & (a[..., 0] < 170)
H, W = grey.shape
band = np.zeros_like(grey); band[int(0.78 * H):int(0.90 * H), int(0.35 * W):int(0.65 * W)] = True
g = grey & band
print("grey lip-line pixels in the working picture: %d (%.1f mm2), median colour %s" % (g.sum(), g.sum() / 100.0, np.median(a[g], axis=0).tolist() if g.sum() else None))
if g.sum():
    vals, cnt = np.unique(labels[g], return_counts=True)
    print("   labels given to those pixels:", {str(palette[v].tolist() if v >= 0 else "fabric"): int(c) for v, c in zip(vals, cnt)})
    lab = cv2.cvtColor(np.uint8([[np.median(a[g], axis=0)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(float)
    pl = cv2.cvtColor(palette.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(float)
    print("   OpenCV-Lab distance from that grey to each palette colour:", [(palette[i].tolist(), round(float(np.linalg.norm(pl[i] - lab)), 1)) for i in range(len(palette))])
amber = (a[..., 0] > 225) & (a[..., 1] > 150) & (a[..., 1] < 205) & (a[..., 2] < 80)
print("amber iris pixels in the working picture: %.1f mm2, median %s" % (amber.sum() / 100.0, np.median(a[amber], axis=0).tolist()))
src = rgb.astype(int)
amb = (src[..., 0] > 225) & (src[..., 1] > 150) & (src[..., 1] < 205) & (src[..., 2] < 80)
print("amber pixels in the source image: %d of %d (%.3f%%)" % (amb.sum(), amb.size, 100 * amb.sum() / amb.size))
k = (src[amb][:, 0] >> 4) * 256 + (src[amb][:, 1] >> 4) * 16 + (src[amb][:, 2] >> 4)
u, c = np.unique(k, return_counts=True)
print("   Studio palette bins (16 levels per channel) the amber falls in: %d bins, biggest %d px; Studio needs %d px in one bin" % (len(u), c.max(), max(40, int(1e-4 * src.shape[0] * src.shape[1]))))
