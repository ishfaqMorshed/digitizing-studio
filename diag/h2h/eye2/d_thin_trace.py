#!/usr/bin/env python3
"""Where does the Digitizer lose the outer hairline ring of thin_lines? Follow the ring through its stages
(read-only import of the package; nothing is written into its folder)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import cv2
import numpy as np
from PIL import Image
from digitizer import prep, shapes

case = common.cases("thin_lines")[0]
img = common.image_path(case)
rgb, transparent = prep.load(img)
rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm_per_px = min(case["width_mm"] / ink_w, case["height_mm"] / ink_h)
src_h, src_w = rgb.shape[:2]
w_mm, h_mm = src_w * mm_per_px, src_h * mm_per_px
print("source px per mm %.2f ; canvas %.1f x %.1f mm" % (1 / mm_per_px, w_mm, h_mm))

# ring widths in the artwork itself (dark pixels along the horizontal mid row)
row = (rgb[src_h // 2].astype(int).sum(1) < 384)
runs, start = [], None
for i, v in enumerate(row):
    if v and start is None:
        start = i
    if not v and start is not None:
        runs.append((start, i - start)); start = None
print("dark runs on the middle row (start px, width px, width mm):", [(s, n, round(n * mm_per_px, 2)) for s, n in runs])

work, tmask = prep.resample(rgb, transparent, w_mm, h_mm)
labels, palette, background = prep.quantize(work, tmask, max_colors=8)
print("palette", palette.tolist(), "background", background)
H, W = labels.shape
yy, xx = np.mgrid[0:H, 0:W]
rad = np.hypot(xx - W / 2, yy - H / 2) / prep.PX_PER_MM
dark = [i for i, p in enumerate(palette) if int(p[0]) + int(p[1]) + int(p[2]) < 200]
print("dark labels", dark)
for name, lab in (("after quantize (incl. majority filter)", labels),):
    for r0, r1 in ((42.5, 45.0), (34.5, 39.0)):
        band = (rad >= r0) & (rad < r1)
        print("  %s: dark px in r %.1f..%.1f mm = %d (= %.1f mm2)" % (name, r0, r1, int(np.isin(lab, dark)[band].sum()), np.isin(lab, dark)[band].sum() / 100.0))

# the same without the majority filter
lab_img = cv2.cvtColor(work, cv2.COLOR_RGB2LAB).astype(np.float32)
cent = cv2.cvtColor(palette.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
raw = prep.nearest_centre(lab_img, cent)
band = (rad >= 42.5) & (rad < 45.0)
print("  nearest colour only (no majority filter): dark px in the outer band = %d (= %.1f mm2)" % (int(np.isin(raw, dark)[band].sum()), np.isin(raw, dark)[band].sum() / 100.0))
for sig in (1.6, 1.2, 0.8):
    mf = prep.majority_filter(raw, len(palette), sigma=sig)
    print("  majority filter sigma %.1f px: dark px in the outer band = %d" % (sig, int(np.isin(mf, dark)[band].sum())))
# how dark is the ring in the resampled work image?
ring_px = work[H // 2, :60]
print("work image, left 60 px of the middle row (R channel):", ring_px[:, 0].tolist())
out = ROOT / "out" / "h2h" / "x-eye2"
Image.fromarray((np.isin(labels, dark) * 255).astype(np.uint8)).save(out / "thin_lines_D_labels_dark.png")
Image.fromarray(work).save(out / "thin_lines_D_work.png")

# and after that: which shapes does trace() make of the dark label, and what happens to the outer ring?
smooth = min(0.8, max(0.2, 0.9 * mm_per_px))
regions, dropped = shapes.trace(labels, len(palette), background, smooth, mm_per_px)
print("trace: %d regions, %d dropped; smooth %.2f mm" % (len(regions), dropped, smooth))
shapes.classify(regions)
for r in regions:
    b = r.poly.bounds
    if r.color in dark and (b[2] - b[0]) > 60:
        print("   big dark region: kind %s width %.2f area %.1f box %.1f..%.1f  holes %d" % (r.kind, r.width, r.poly.area, b[0], b[2], len(r.poly.interiors)))
kept, halos = shapes.drop_halos(regions)
print("drop_halos removed", halos)
kept2, inner = shapes.keep_enclosed_background(kept, background, "auto")
print("keep_enclosed_background: kept %d of %d, stitched bg areas %d" % (len(kept2), len(kept), inner))
for r in kept2:
    b = r.poly.bounds
    if (b[2] - b[0]) > 60:
        print("   kept big region: colour %d kind %s width %.2f area %.1f box %.1f..%.1f" % (r.color, r.kind, r.width, r.poly.area, b[0], b[2]))

print("--- every region before drop_halos (colour, kind, width, area, box):")
for r in regions:
    b = r.poly.bounds
    gone = all(r is not k for k in kept)
    print("   c%d %-5s w %.2f a %6.1f  x %.1f..%.1f y %.1f..%.1f %s %s" % (r.color, r.kind, r.width, r.poly.area, b[0], b[2], b[1], b[3], "; ".join(r.notes), "<-- REMOVED AS HALO" if gone else ""))
import math
ring = [r for r in kept2 if r.color in dark and r.kind == "fill" and (r.poly.bounds[2] - r.poly.bounds[0]) > 80][0]
print("outer ring raggedness (length^2 / 4 pi area) = %.1f  (satinize cuts shapes up from %.1f)" % (ring.poly.length ** 2 / (4 * math.pi * ring.poly.area), shapes.SATIN_MIN_RAGGED))
after = shapes.satinize(list(kept2))
print("satinize: %d regions in, %d out; outer ring still there: %s" % (len(kept2), len(after), any((r.poly.bounds[2] - r.poly.bounds[0]) > 80 for r in after)))
