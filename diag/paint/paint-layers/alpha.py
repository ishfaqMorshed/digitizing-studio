import sys
from pathlib import Path
import numpy as np, cv2
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]
a = np.asarray(Image.open(ROOT / "samples/muuu_input.png").convert("RGBA"))
al = a[..., 3]
print("alpha hist:", np.histogram(al, bins=[0, 1, 26, 64, 128, 192, 250, 255, 256])[0] / al.size)
ys, xs = np.nonzero(al >= 128)
print("bbox", xs.min(), xs.max(), ys.min(), ys.max(), "px/mm", max((xs.max() - xs.min() + 1) / 127, (ys.max() - ys.min() + 1) / 127))
for lo, hi in ((128, 192), (192, 250), (250, 256)):
    m = (al >= lo) & (al < hi)
    px = a[m][:, :3].astype(np.float32)
    lum = px @ [0.299, 0.587, 0.114]
    print(lo, hi, "share of design %.3f" % (m.sum() / (al >= 128).sum()), "mean rgb", px.mean(axis=0).round(), "lum pct", np.percentile(lum, [10, 50, 90]).round())
# where are the semi-transparent pixels? save a map
vis = np.zeros(al.shape + (3,), np.uint8)
vis[al >= 250] = (60, 60, 60)
vis[(al >= 128) & (al < 250)] = (255, 80, 0)
vis[(al > 0) & (al < 128)] = (0, 120, 255)
Image.fromarray(vis).resize((768, 1024), Image.LANCZOS).save(ROOT / "diag/paint/paint-layers/alpha_map.png")
# crop of the title to see halos, composited over grey fabric
x0, y0, x1, y1 = 100, 500, 1300, 1300
c = a[y0:y1, x0:x1].astype(np.float32)
comp = c[..., :3] * c[..., 3:] / 255 + 221 * (1 - c[..., 3:] / 255)
Image.fromarray(comp.astype(np.uint8)).save(ROOT / "diag/paint/paint-layers/title_crop.png")
vis2 = vis[y0:y1, x0:x1]
Image.fromarray(vis2).save(ROOT / "diag/paint/paint-layers/title_alpha.png")
