#!/usr/bin/env python3
"""Fix step: the background of an opaque picture by three rules, side by side: the detector's (nearest colour of the raw
flat palette, as paint_measure), the flat path's (separate_colours, with its fringe merge) and the engine's
paint_backdrop. Kept pixels in their colours, background magenta; and the palette with each colour's share of the
border.   fx_bg.py <engine dir> <image> <tag>"""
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
rgb, alpha = p.load_image(img)
one = np.ones((3, 3), np.uint8)
flat = (cv2.dilate(rgb, one).astype(np.int16) - cv2.erode(rgb, one).astype(np.int16)).max(axis=2) <= 18
pal = p.detect_palette(rgb, flat)
s = max(1, int(round((rgb.shape[0] * rgb.shape[1] / 1.5e6) ** 0.5)))
d = np.stack([np.linalg.norm(rgb[::s, ::s].astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
near, bgA = d.argmin(axis=2), alpha[::s, ::s] < 0.5
border = np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]])
vals, counts = np.unique(border, return_counts=True)
if counts.max() > 0.6 * border.size:
    cc, _ = ndi.label(near == vals[counts.argmax()])
    edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
    bgA |= np.isin(cc, edge[edge > 0])
labB, palB = p.separate_colours(rgb, alpha)
bgC = p.paint_backdrop(rgb, alpha)
plab = p.paint_lab(pal)
print("raw palette (share of border, share of picture, Lab):")
for k, c in enumerate(pal):
    print("  %2d #%02x%02x%02x  border %5.1f %%  picture %5.1f %%   L %5.1f a %5.1f b %5.1f" % ((k,) + tuple(int(v) for v in c) + (100.0 * (border == k).mean(), 100.0 * (near == k).mean()) + tuple(plab[k])))
print("flat path palette:", ["#%02x%02x%02x" % tuple(int(v) for v in c) for c in palB])
print("background share: detector rule %.1f %%, flat path %.1f %%, paint_backdrop %.1f %%" % (100 * bgA.mean(), 100 * (labB == p.BG).mean(), 100 * bgC.mean()))
tiles = []
for m in (bgA, (labB == p.BG)[::s, ::s], bgC[::s, ::s]):
    a = rgb[::s, ::s].copy()
    a[m] = (255, 0, 255)
    tiles += [a, np.full((a.shape[0], 8, 3), 255, np.uint8)]
o = np.concatenate(tiles[:-1], axis=1)
k = max(1, o.shape[1] // 2400)
Image.fromarray(o[::k, ::k]).save(Path(__file__).resolve().parent / ("fx_bg_%s.png" % sys.argv[3]))
print(o[::k, ::k].shape)
