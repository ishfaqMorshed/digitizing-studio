"""Reviewer: run time of colour separation on inputs a web user can upload but the author did not time:
smooth multi-colour gradients (many histogram bins), a photo-like picture, large pictures."""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load, used, flat_mask
OUT = HERE/"perf"; OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(3)

def plasma(n, octaves=4, seed=0):
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:n, 0:n]/n
    out = np.zeros((n, n, 3))
    for c in range(3):
        for o in range(1, octaves + 1):
            fx, fy, ph = r.uniform(0.5, 2.5)*o, r.uniform(0.5, 2.5)*o, r.uniform(0, 6.28)
            out[..., c] += np.sin(6.28*(fx*xx + fy*yy) + ph)/o
    out = (out - out.min())/(out.max() - out.min())
    return (out*255).astype(np.uint8)

def save(name, arr, **kw):
    p = OUT/name; Image.fromarray(arr).save(p, **kw); return p

files = []
files.append(("plasma 1500 px (smooth colour field)", save("plasma1500.png", plasma(1500))))
files.append(("plasma 1500 px JPEG 80", save("plasma1500.jpg", plasma(1500), quality=80)))
# a logo over a gradient sky: gradient background, sharp shapes
g = plasma(1500, 2, 5); im = Image.fromarray(g)
from PIL import ImageDraw
d = ImageDraw.Draw(im); d.ellipse((300, 300, 1200, 1200), fill=(0, 0, 0)); d.ellipse((340, 340, 1160, 1160), fill=(230, 20, 20)); d.rectangle((500, 650, 1000, 850), fill=(255, 255, 255))
files.append(("logo on a gradient background 1500 px", save("logo_on_gradient.png", np.asarray(im))))
# photo-like: blurred noise with strong colour, plus sharp edges
ph = np.asarray(Image.fromarray(rng.integers(0, 255, (150, 150, 3), dtype=np.uint8)).resize((1500, 1500), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6)))
files.append(("photo-like 1500 px JPEG 85", save("photo_like.jpg", ph, quality=85)))
big = Image.open(ROOT/"samples/saints_input.png").convert("RGBA").resize((4000, 4000), Image.BICUBIC); p = OUT/"saints_4000.png"; big.save(p)
files.append(("saints enlarged to 4000 px", p))
big = Image.fromarray(plasma(3000)); p = OUT/"plasma3000.jpg"; big.save(p, quality=85)
files.append(("plasma 3000 px JPEG 85", p))

engines = [("baseline", load("engines/baseline")), ("p1b", load("engines/p1b-palette"))]
print("%-40s %-34s %-34s" % ("input", "baseline: palette s / merge s / n", "p1b: palette s / merge s / n"))
for name, p in files:
    row = "%-40s" % name
    for en, dg in engines:
        rgb, alpha = dg.load_image(str(p)); flat = flat_mask(rgb)
        t = time.time(); pal = dg.detect_palette(rgb, flat); t1 = time.time() - t
        d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
        lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
        idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True); lab = lab[idx[0], idx[1]]
        t = time.time(); lab2, pal2 = dg.merge_fringe_colours(lab, pal); t2 = time.time() - t
        row += " %-34s" % ("%.1f / %.1f / %d->%d" % (t1, t2, len(pal), len(pal2)))
    print(row, flush=True)
