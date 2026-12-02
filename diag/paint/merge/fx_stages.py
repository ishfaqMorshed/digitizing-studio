#!/usr/bin/env python3
"""Fix step: where does line work go? The label map after each step of an engine's painted path, cropped to boxes
(fractions of the design's bounding box), plus the thread palette, its tone ramps and the Lab steps between shades.

    python diag/paint/merge/fx_stages.py <engine dir> <image> <width or 0> <height or 0> <tag> [fx0,fy0,fx1,fy1 ...]

Writes diag/paint/merge/fx_stages_<tag>.png. Changes nothing."""
import importlib.util
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
eng, img, W, H, tag = sys.argv[1], sys.argv[2], float(sys.argv[3]) or None, float(sys.argv[4]) or None, sys.argv[5]
boxes = [tuple(float(v) for v in b.split(",")) for b in sys.argv[6:]] or [(0, 0, 1, 1)]
spec = importlib.util.spec_from_file_location("digitize_fx", ROOT / eng / "digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
img = img if img.startswith("/") else str(ROOT / img)
out = p.paint_colours(img, W, H)
lab, pal, drawn = out[:3]
simp = p.paint_simplify(lab.copy(), pal, drawn)
tmp = HERE / ("fx_stages_%s_vector.svg" % tag)
p.vectorize(simp, pal, tmp, W, H)
back, pal2, _ = p.read_svg(tmp, W, H, set())
tmp.unlink()
plab = p.paint_lab(pal2)
m2 = p.paint_merge_small(back.copy(), len(pal2))
d = p.paint_place(drawn, m2)
tex = p.paint_texture(d) if d is not None else np.zeros(m2.shape, bool)
p.paint_strays(m2, plab, m2 != p.BG, tex)
m2 = p.paint_merge_small(m2, len(pal2))


def show(lb, pl):
    o = np.full(lb.shape + (3,), 221, np.uint8)
    pl = np.asarray(pl)
    o[lb >= 0] = np.clip(pl[lb[lb >= 0]], 0, 255).astype(np.uint8)
    return o


def crop(a, box):
    ys, xs = np.nonzero((a != 221).any(axis=2))
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = a.shape[:2]
    return Image.fromarray(a[int(box[1] * h):int(box[3] * h), int(box[0] * w):int(box[2] * w)])


stages = [("1 threads per pixel", show(lab, pal)), ("1b as drawn", show(drawn, pal)), ("2 after paint_simplify", show(simp, pal)),
          ("3 from the vector", show(back, pal2)), ("4 planned (merge_small + strays)", show(m2, pal2))]
rows = []
for box in boxes:
    tiles = []
    for t, a in stages:
        c = crop(a, box)
        c = c.resize((800, int(c.height * 800 / c.width)), Image.NEAREST)
        tl = Image.new("RGB", (800, c.height + 22), "white")
        tl.paste(c, (0, 22))
        ImageDraw.Draw(tl).text((4, 4), t, fill=(0, 0, 0))
        tiles.append(tl)
    r = Image.new("RGB", (810 * len(tiles), max(t.height for t in tiles)), "white")
    for i, t in enumerate(tiles):
        r.paste(t, (810 * i, 0))
    rows.append(r)
s = Image.new("RGB", (rows[0].width, sum(r.height for r in rows) + 10 * len(rows)), "white")
y = 0
for r in rows:
    s.paste(r, (0, y))
    y += r.height + 10
s.save(HERE / ("fx_stages_%s.png" % tag))
design = m2 != p.BG
area = np.bincount(m2[design], minlength=len(pal2)) / p.PPM ** 2
print(tag, "threads", len(pal2), "design mm2 %.0f" % (design.sum() / p.PPM ** 2))
order = sorted(range(len(pal2)), key=lambda i: plab[i][0])
for k in order:
    print("  %2d #%02x%02x%02x  L %5.1f a %6.1f b %6.1f  %8.1f mm2" % ((k,) + tuple(int(v) for v in pal2[k]) + tuple(plab[k]) + (area[k],)))
ramps = p.paint_ramps(m2, plab, area)
print("  ramps:", ramps)
dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
print("  dE (sorted by L):")
for i in order:
    print("   %2d " % i + " ".join("%5.1f" % dE[i, j] for j in order))
