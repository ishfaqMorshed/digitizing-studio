#!/usr/bin/env python3
"""eye1: two "why" checks on the Embroidery Digitizer (package imported read-only, nothing written into its folder).
  1. bull: where does the outer red band go?  (label map before / after each clean-up step)
  2. fqs: why is the small text a fill instead of satin?  (per letter: kind, widest point, can it be planned as satin)
Run:  nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/why_theirs.py
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from digitizer import lettering, prep, shapes  # noqa: E402
from digitizer.pipeline import analyse  # noqa: E402
from digitizer.stitches import satin_plan, split_satin_plan  # noqa: E402

# ---------------------------------------------------------------- 1. bull band
img = ROOT / "samples" / "bull_input.png"
rgb, transparent = prep.load(img)
rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm_per_px = 67.0 / ink_w
work, tmask = prep.resample(rgb, transparent, rgb.shape[1] * mm_per_px, rgb.shape[0] * mm_per_px)
labels, palette, background = prep.quantize(work, tmask, max_colors=8)
names = {i: "#%02x%02x%02x" % tuple(int(v) for v in p) for i, p in enumerate(palette)}
names[-1] = "outside"
print("BULL palette:", names, "background label:", background)
labels2, merged = prep.absorb_islands(labels, len(palette), keep=background)
H, W = labels.shape


def column(lab, x, y0=0, y1=None):
    col = lab[y0:y1, x]
    out, start = [], 0
    for i in range(1, len(col) + 1):
        if i == len(col) or col[i] != col[start]:
            out.append("%s x %.1f mm" % (names[int(col[start])], (i - start) / prep.PX_PER_MM))
            start = i
    return out


xm = W // 2
print("label map is %d x %d px at %d px/mm" % (W, H, prep.PX_PER_MM))
print("down the middle column from the top, first 5 mm of the design, after quantize :", column(labels, xm)[:7])
print("the same after absorb_islands (%d flecks merged)                          :" % merged, column(labels2, xm)[:7])
for i in range(len(palette)):
    print("   colour %s: %7.1f mm2 after quantize, %7.1f mm2 after absorb_islands" % (
        names[i], (labels == i).sum() / prep.PX_PER_MM ** 2, (labels2 == i).sum() / prep.PX_PER_MM ** 2))
smooth = min(0.8, max(0.2, 0.9 * mm_per_px))
regions, dropped = shapes.trace(labels2, len(palette), background, smooth, mm_per_px)
shapes.classify(regions)
dark = [i for i in range(len(palette)) if names[i] == "#d53638"]
print("mm per source pixel %.3f -> outline smoothing %.2f mm; traced regions: %d (dropped as too small: %d)" % (mm_per_px, smooth, len(regions), dropped))
for r in regions:
    if r.color in dark:
        b = r.poly.bounds
        print("   dark-red region: area %6.1f mm2, widest %.2f mm, kind %-5s box x %.1f..%.1f y %.1f..%.1f" % (r.poly.area, r.width, r.kind, b[0], b[2], b[1], b[3]))
kept, halos = shapes.drop_halos(regions)
print("drop_halos removed %d region(s); dark-red regions left: %d" % (halos, sum(1 for r in kept if r.color in dark)))
# how wide is the band in the source picture, in source pixels and in label-map pixels?
print("the artwork's outer band is about 0.81 mm = %.1f source px = %.1f label-map px wide" % (0.81 / mm_per_px, 0.81 * prep.PX_PER_MM))

# ---------------------------------------------------------------- 2. fqs small text
print()
orig = lettering.unify


def spy(regions, s):
    for gi, line in enumerate(lettering.text_lines(regions)):
        hs = [r.poly.bounds[3] - r.poly.bounds[1] for r in line]
        print("FQS text line %d: %d letters, height about %.1f mm" % (gi + 1, len(line), float(np.median(hs))))
        if np.median(hs) > 10:
            continue
        for r in line:
            b = r.poly.bounds
            sp, ss = satin_plan(r, s), split_satin_plan(r, s)
            print("   letter at x %5.1f: kind %-5s widest %.2f mm  satin_plan %-5s split_satin_plan %-5s" % (b[0], r.kind, r.width, bool(sp), bool(ss)))
    runs = [r for r in regions if r.kind == "run"]
    print("   shapes classed as run (thinner than %.1f mm): %d -> widest points %s" % (shapes.RUN_MAX_WIDTH, len(runs), sorted(round(r.width, 2) for r in runs)))
    return orig(regions, s)


lettering.unify = spy
case = [c for c in common.cases("fqs")][0]
rgb, transparent = prep.load(common.image_path(case))
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm = min(case["width_mm"] / ink_w, case["height_mm"] / ink_h)
an = analyse(common.image_path(case), "left-chest", "generic", "twill", ink_w * mm, 8)
for r in an.regions:
    if any("lettering line" in n for n in r.notes) and (r.poly.bounds[3] - r.poly.bounds[1]) < 10:
        print("   result:", r.kind, [n for n in r.notes if "lettering" in n][0], "angle %.0f" % r.angle)
        break
