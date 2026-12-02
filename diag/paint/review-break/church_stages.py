#!/usr/bin/env python3
"""Where does the church's lettering go? The label map after each step of engines/paint, cropped to 'Tioga, IL / Est. 1857'
and to the banner. Writes diag/paint/review-break/views/church_stages.png. Changes nothing."""
import importlib.util
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("digitize_paint", ROOT / "engines/paint/digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
img = sys.argv[1] if len(sys.argv) > 1 else "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer/showcase/ismail-logos/artwork/bethany-church-no-background.png"
W, H = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (99, 88)
tag = sys.argv[4] if len(sys.argv) > 4 else "church"
boxes = [(0.0, 0.04, 1.0, 0.33), (0.2, 0.74, 0.8, 0.98)] if tag == "church" else [(0.0, 0.0, 1.0, 0.3)]
rgb, design = p.paint_load(img, W, H)
lab, pal, drawn = p.paint_colours(img, W, H)
simp = p.paint_simplify(lab.copy(), pal, drawn)
tmp = ROOT / "out/paint/review-break/church_stages_vector.svg"
p.vectorize(simp, pal, tmp, W, H)
back, pal2, _ = p.read_svg(tmp, W, H, set())
plab = p.paint_lab(pal2)
m1 = p.paint_merge_small(back.copy(), len(pal2))
m2 = m1.copy()
d = p.paint_place(drawn, m2)
tex = p.paint_texture(d) if d is not None else np.zeros(m2.shape, bool)
p.paint_strays(m2, plab, m2 != p.BG, tex)
m2 = p.paint_merge_small(m2, len(pal2))


def show(lb, pl):
    out = np.full(lb.shape + (3,), 221, np.uint8)
    pl = np.asarray(pl)
    out[lb >= 0] = np.clip(pl[lb[lb >= 0]], 0, 255).astype(np.uint8)
    return out


def crop(a, box):
    ys, xs = np.nonzero((a != 221).any(axis=2))
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = a.shape[:2]
    return Image.fromarray(a[int(box[1] * h):int(box[3] * h), int(box[0] * w):int(box[2] * w)])


art = np.full(rgb.shape, 221, np.uint8)
art[design] = rgb[design].astype(np.uint8)
stages = [("artwork at the ordered size", art), ("1 threads per pixel (paint_colours)", show(lab, pal)), ("2 after paint_simplify", show(simp, pal)),
          ("3 read back from the vector", show(back, pal2)), ("4 after merge_small + strays (what is planned)", show(m2, pal2))]
rows = []
for box in boxes:
    tiles = []
    for t, a in stages:
        c = crop(a, box)
        c = c.resize((900, int(c.height * 900 / c.width)), Image.NEAREST)
        tl = Image.new("RGB", (900, c.height + 22), "white")
        tl.paste(c, (0, 22))
        ImageDraw.Draw(tl).text((4, 4), t, fill=(0, 0, 0))
        tiles.append(tl)
    r = Image.new("RGB", (910 * len(tiles), max(t.height for t in tiles)), "white")
    for i, t in enumerate(tiles):
        r.paste(t, (910 * i, 0))
    rows.append(r)
s = Image.new("RGB", (rows[0].width, sum(r.height for r in rows) + 10 * len(rows)), "white")
y = 0
for r in rows:
    s.paste(r, (0, y))
    y += r.height + 10
s.save(ROOT / ("diag/paint/review-break/views/%s_stages.png" % tag))
print("threads", len(pal), "size px", lab.shape, "design mm2 %.0f" % (design.sum() / p.PPM ** 2))
for k in range(len(pal)):
    print("  thread %d rgb %s  mm2: pixelwise %.1f  simplified %.1f" % (k, tuple(int(v) for v in pal[k]), (lab == k).sum() / p.PPM ** 2, (simp == k).sum() / p.PPM ** 2))
