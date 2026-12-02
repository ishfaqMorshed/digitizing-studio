"""How far do the flat pixels of ONE ink spread round its peak?  This sets VALLEY_WINDOW (peak window) and
the +3 allowance in VALLEY_MIN_STEP.  For every solid colour of every image: among flat pixels within 15 per
channel of its peak (the per-channel median), the share within 3 and within 6.  ink_spread.py <engine>"""
import sys, os, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
dg = load(sys.argv[1])
sets = {"png full/half": ["samples/saints_input.png", "diag/vector/variants/saints_half.png"] + ["diag/p1b/synth/%s%s" % (n, s) for n in ("gold_orange", "red_darkred", "cream_white", "navy_black", "thin_gold") for s in (".png", "_half.png")],
        "jpeg 75 full/half": ["diag/vector/variants/saints_jpg75.jpg", "diag/vector/variants/saints_half_jpg75.jpg"] + ["diag/p1b/synth/%s%s" % (n, s) for n in ("gold_orange", "red_darkred", "cream_white", "navy_black", "thin_gold") for s in ("_jpg75.jpg", "_half_jpg75.jpg")],
        "quarter size": ["diag/vector/variants/saints_quarter.png"], "jpeg 30": ["diag/vector/variants/saints_jpg30.jpg"]}
for name, files in sets.items():
    w3, w6, n = [], [], 0
    for f in files:
        rgb, alpha = dg.load_image(str(ROOT/f)); flat = flat_mask(rgb); px = rgb[flat].astype(np.int64)
        lab, pal = dg.separate_colours(rgb, alpha)
        for c in pal:
            near = px[np.abs(px - c).max(axis=1) <= 15]
            if len(near) < 2000: continue
            peak = np.median(near, axis=0); dev = np.abs(near - peak).max(axis=1)
            w3.append((dev <= 3).mean()); w6.append((dev <= 6).mean()); n += 1
    print("%-18s %3d inks: share of an ink's flat pixels within 3 of its peak: median %.3f, worst %.3f; within 6: median %.3f, worst %.3f" % (
        name, n, np.median(w3), min(w3), np.median(w6), min(w6)))
