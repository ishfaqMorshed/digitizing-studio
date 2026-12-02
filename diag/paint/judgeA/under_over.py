#!/usr/bin/env python3
"""Judge A: what lies under what.  For each engine: share of the design where a LIGHT thread is on top of a much
DARKER one (show-through risk: dark base under white or cream), and where a DARK thread covers a LIGHT one (thread
laid for nothing), plus the order of passes by lightness.   python under_over.py <case> [extra folder ...]"""
import json, sys
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
PPM = pb.PPM
case_name = sys.argv[1]
ENG = [("satin", "satin"), ("colour", "judgeA-paint-colour"), ("flatten", "judgeA-paint-flatten"), ("layers", "judgeA-paint-layers"), ("lettering", "judgeA-paint-lettering")] + [(f.replace("judgeA-", ""), f) for f in sys.argv[2:]]
case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == case_name][0]
rgb, design = pb.target(case)
n = float(design.sum())
r = int(0.2 * PPM); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
print("%-22s %8s %8s %8s %8s   pass lightness in stitch order" % (case_name, "dark<lt", "v.dark<", "lt<dark", "area_mm2"))
for name, folder in ENG:
    f = ROOT / "out" / "paint" / folder / (case_name + "_stitches.json")
    if not f.exists():
        continue
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    L = [float(pb.to_lab(np.array([[c["rgb"]]], np.uint8))[0, 0, 0]) for c in seq]
    topL = np.full(design.shape, np.nan, np.float32)
    minL = np.full(design.shape, 999.0, np.float32)      # darkest thread lying anywhere in the stack
    maxL = np.full(design.shape, -1.0, np.float32)
    for i, c in enumerate(seq):
        layer = np.zeros(design.shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
        cl = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0
        # what was below before this pass
        topL[cl] = L[i]
        minL[cl] = np.minimum(minL[cl], L[i]); maxL[cl] = np.maximum(maxL[cl], L[i])
    cov = ~np.isnan(topL) & design
    dark_under_light = cov & (topL >= 70) & (minL <= topL - 30)
    vdark_under_light = cov & (topL >= 80) & (minL <= 40)
    light_under_dark = cov & (topL <= 45) & (maxL >= topL + 30)
    print("%-22s %7.2f%% %7.2f%% %7.2f%% %8.0f   %s" % (name, 100 * dark_under_light.sum() / n, 100 * vdark_under_light.sum() / n, 100 * light_under_dark.sum() / n,
                                               n / PPM ** 2, " ".join("%.0f" % v for v in L)))
print("dark<lt  = a thread of L 70 or more on top with a thread at least 30 L darker somewhere beneath it")
print("v.dark<  = white/cream (L 80 or more) on top with a thread of L 40 or less beneath (classic show-through)")
print("lt<dark  = a dark thread (L 45 or less) on top with a thread at least 30 L lighter beneath (thread and stitches laid for nothing)")
