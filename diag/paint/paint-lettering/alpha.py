"""Alpha statistics of the main artwork: where are the semi-transparent pixels and what colour are they?"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
a = np.asarray(Image.open(ROOT / "samples/muuu_input.png").convert("RGBA"))
al = a[..., 3]
ne = al > 0
print("non-empty share", ne.mean())
for lo, hi in [(1, 32), (32, 64), (64, 128), (128, 192), (192, 240), (240, 255), (255, 256)]:
    m = (al >= lo) & (al < hi)
    rgb = a[..., :3][m]
    print("alpha %3d-%3d: %5.1f %% of non-empty, mean rgb %s, mean lum %.0f" % (lo, hi, 100 * m.sum() / ne.sum(),
          np.round(rgb.mean(axis=0)).astype(int) if len(rgb) else None, rgb.mean() if len(rgb) else 0))
d = al >= 128
print("design (alpha>=.5) share of non-empty: %.3f" % (d.sum() / ne.sum()))
ys, xs = np.nonzero(d)
print("bbox", xs.min(), xs.max(), ys.min(), ys.max(), "px/mm at 127:", max((xs.max() - xs.min() + 1) / 127, (ys.max() - ys.min() + 1) / 127))
# save the alpha channel of the title region and an RGB-without-alpha view
y0, y1 = 300, 1500
Image.fromarray(al[y0:y1]).resize((1536, 600)).save(OUT / "alpha_title.png")
Image.fromarray(a[y0:y1, :, :3]).resize((1536, 600)).save(OUT / "rgb_noalpha_title.png")
# alpha bands as colours: <128 red-ish, 128-240 yellow, >=240 green
vis = np.zeros(a.shape[:2] + (3,), np.uint8)
vis[al >= 240] = (60, 160, 60); vis[(al >= 128) & (al < 240)] = (240, 220, 40); vis[(al > 0) & (al < 128)] = (220, 60, 60)
Image.fromarray(vis[y0:y1]).resize((1536, 600)).save(OUT / "alpha_bands_title.png")
