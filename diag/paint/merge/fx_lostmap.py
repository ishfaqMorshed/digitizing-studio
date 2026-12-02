#!/usr/bin/env python3
"""Fix step: picture of the ink paint_simplify loses (see fx_lost.py). Simplified map dimmed; lost points in red (stretch >= 3 mm),
orange (1-3 mm), yellow (shorter); tone fields tinted blue.   fx_lostmap.py <engine dir> <image> <w> <h> <tag>"""
import importlib.util
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("digitize_fx", ROOT / sys.argv[1] / "digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
img = sys.argv[2] if sys.argv[2].startswith("/") else str(ROOT / sys.argv[2])
lab, pal, drawn = p.paint_colours(img, float(sys.argv[3]) or None, float(sys.argv[4]) or None)[:3]
simp = p.paint_simplify(lab, pal, drawn)
plab = p.paint_lab(pal)
design = lab != p.BG
tex = p.paint_texture(drawn)
area = np.bincount(lab[design], minlength=len(pal)) / p.PPM ** 2
fields = np.zeros(lab.shape, bool)
for ramp in p.paint_ramps(lab, plab, area):
    fields |= p.paint_field(lab, ramp, tex, design)
far = np.linalg.norm(plab[:, None] - plab[None], axis=2) > p.PAINT_NEAR_TONE
lost = np.zeros(lab.shape, bool)
lost[design] = far[lab[design], simp[design]]
lost &= ~fields
cc, m = ndi.label(lost, structure=np.ones((3, 3)))
rim = lost & ~(cv2.erode(lost.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
length = (np.bincount(cc[rim], minlength=m + 1) / 2.0 / p.PPM)[cc]
out = np.full(lab.shape + (3,), 221, np.float32)
out[design] = 0.45 * np.asarray(pal, np.float32)[simp[design]] + 0.55 * 235
out[fields] = out[fields] * 0.75 + np.array([60, 90, 255]) * 0.25
out[lost & (length >= 3)] = (220, 0, 0)
out[lost & (length < 3) & (length >= 1)] = (255, 140, 0)
out[lost & (length < 1)] = (230, 220, 0)
Image.fromarray(out.astype(np.uint8)).save(Path(__file__).resolve().parent / ("fx_lostmap_%s.png" % sys.argv[5]))
print(out.shape)
