#!/usr/bin/env python3
"""Fix step: what paint_lines sees inside a box of the design (fractions of its bounding box). Picture: the drawing as
drawn | the majority-filtered map | the same with the dark points far from their ground (red: a line of its own, yellow:
rim of a shape) | the same with what paint_lines puts back (magenta).
    fx_dbg_lines.py <engine dir> <image> <w> <h> fx0,fy0,fx1,fy1"""
import importlib.util
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("digitize_fx", ROOT / sys.argv[1] / "digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
img = sys.argv[2] if sys.argv[2].startswith("/") else str(ROOT / sys.argv[2])
lab, pal, drawn = p.paint_colours(img, float(sys.argv[3]) or None, float(sys.argv[4]) or None)[:3]
box = [float(v) for v in sys.argv[5].split(",")]
plab = p.paint_lab(pal)
n, design = len(pal), lab != p.BG
best, coarse = np.full(lab.shape, -1.0, np.float32), lab.copy()
for k in range(n):
    v = cv2.GaussianBlur((lab == k).astype(np.float32), (0, 0), p.PAINT_GRAIN * p.PPM)
    win = design & (v > best)
    coarse[win] = k
    best = np.maximum(best, v)
tex = p.paint_texture(drawn)
area = np.bincount(lab[design], minlength=n) / p.PPM ** 2
fields = np.zeros(lab.shape, bool)
for ramp in p.paint_ramps(lab, plab, area):
    fields |= p.paint_field(lab, ramp, tex, design)
back, gone, mm2 = p.paint_lines(drawn, coarse, plab, fields)
print("put back %.1f mm2; not put back: %d stretches, %.1f mm2" % ((back != p.BG).sum() / p.PPM ** 2, gone, mm2))
dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
ink_of = (dE > p.PAINT_NEAR_TONE) & (plab[:, None, 0] < plab[None, :, 0])
lost = design & ~fields
lost[design] &= ink_of[drawn[design], coarse[design]]
r = int(round(p.PAINT_GRAIN * p.PPM))
reach = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
by_shape = np.zeros(lab.shape, bool)
for g in np.unique(coarse[lost]):
    by_shape |= (coarse == g) & (cv2.dilate(np.isin(coarse, np.nonzero(ink_of[:, g])[0]).astype(np.uint8), reach) > 0)
ys, xs = np.nonzero(design)
y0, x0 = ys.min() + box[1] * np.ptp(ys), xs.min() + box[0] * np.ptp(xs)
y1, x1 = ys.min() + box[3] * np.ptp(ys), xs.min() + box[2] * np.ptp(xs)
sl = (slice(int(y0), int(y1)), slice(int(x0), int(x1)))
palu = np.asarray(pal, np.uint8)
show = lambda a: np.where((a[sl] >= 0)[..., None], palu[np.maximum(a[sl], 0)], 221).astype(np.uint8)
mm = show(coarse).copy()
mm[(lost & by_shape)[sl]] = (255, 230, 0)
mm[(lost & ~by_shape)[sl]] = (255, 0, 0)
bk = show(coarse).copy()
bk[(back != p.BG)[sl]] = (255, 0, 255)
z = max(1, int(round(640 / mm.shape[1])))
tiles = [Image.fromarray(t).resize((t.shape[1] * z, t.shape[0] * z), Image.NEAREST) for t in (show(drawn), show(coarse), mm, bk)]
o = Image.new("RGB", (sum(t.width for t in tiles) + 24, tiles[0].height), "white")
x = 0
for t in tiles:
    o.paste(t, (x, 0))
    x += t.width + 8
o.save(Path(__file__).resolve().parent / "fx_dbg_lines.png")
print(o.size)
if len(sys.argv) > 6:
    from scipy import ndimage as ndi
    row = int(y0 + float(sys.argv[6]) * (y1 - y0))
    print("threads:", ["%d #%02x%02x%02x" % ((i,) + tuple(int(v) for v in c)) for i, c in enumerate(pal)])
    print("row", row, "drawn :", " ".join("%x" % v if v >= 0 else "." for v in drawn[row, int(x0):int(x1)]))
    print("row", row, "coarse:", " ".join("%x" % v if v >= 0 else "." for v in coarse[row, int(x0):int(x1)]))
    print("row", row, "lost  :", " ".join("R" if (a and not b) else "y" if a else "-" for a, b in zip(lost[row, int(x0):int(x1)], by_shape[row, int(x0):int(x1)])))
