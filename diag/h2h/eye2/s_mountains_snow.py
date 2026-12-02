#!/usr/bin/env python3
"""Why has Studio no white snowcap on 'mountains'? Follow the white pixels through stage 1 (read-only import)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

spec = importlib.util.spec_from_file_location("digitize_ro", ROOT / "digitize.py")
D = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(D)

case = common.cases("mountains")[0]
img = common.image_path(case)
im = Image.open(img)
print("image", im.size, im.mode)
a = np.asarray(im.convert("RGBA"))
alpha = a[..., 3]
print("alpha: transparent %.1f%%  opaque %.1f%%" % (100 * (alpha < 128).mean(), 100 * (alpha >= 128).mean()))
white_opaque = (alpha >= 128) & (a[..., :3].min(axis=2) > 235)
print("opaque white pixels in the artwork: %d (%.2f%% of the opaque area)" % (white_opaque.sum(), 100.0 * white_opaque.sum() / (alpha >= 128).sum()))

rgb, al = D.load_image(str(img))
flat_lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
flat_hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
flat = (flat_hi - flat_lo).max(axis=2) <= 18
pal = D.detect_palette(rgb, flat)
print("palette from detect_palette:", [tuple(int(round(v)) for v in p) for p in pal])
lab, pal2 = D.separate_colours(rgb, al)
print("palette after separate_colours:", [tuple(int(round(v)) for v in p) for p in pal2])
vals, cnt = np.unique(lab, return_counts=True)
print("labels:", dict(zip([int(v) for v in vals], [int(c) for c in cnt])), " (BG = %d)" % D.BG)
wo = (al >= 0.5) & (rgb.min(axis=2) > 235)
if wo.any():
    v, c = np.unique(lab[wo], return_counts=True)
    print("the opaque white pixels (snowcap) carry these labels:", dict(zip([int(x) for x in v], [int(x) for x in c])))
