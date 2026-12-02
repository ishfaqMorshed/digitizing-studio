import numpy as np, cv2, sys
from PIL import Image
im = Image.open('samples/muuu_input.png').convert('RGBA')
a = np.asarray(im).astype(np.float32)
al = a[..., 3] / 255.0
n = (al > 0).sum()
print('non-empty', n, 'share of image', n / al.size)
for lo, hi in [(0, .1), (.1, .3), (.3, .5), (.5, .7), (.7, .9), (.9, .999), (.999, 1.01)]:
    m = (al > lo) & (al <= hi) if lo > 0 else (al > 0) & (al <= hi)
    px = a[..., :3][m]
    print('alpha (%.2f, %.2f]: %5.1f %% of non-empty, mean straight rgb %s, lum p10/p50/p90 %s' % (
        lo, hi, 100 * m.sum() / n, px.mean(axis=0).round(0) if len(px) else None,
        np.percentile(px @ [0.299, 0.587, 0.114], [10, 50, 90]).round(0) if len(px) else None))
# where are the semi-transparent pixels with alpha>=0.5 : picture
semi = (al >= 0.5) & (al < 0.999)
vis = np.full(al.shape + (3,), 221, np.uint8)
vis[al >= 0.999] = (120, 120, 120)
vis[semi] = (255, 0, 0)
vis[(al > 0.02) & (al < 0.5)] = (0, 0, 255)
Image.fromarray(vis).resize((768, 1024), Image.LANCZOS).save('diag/paint/paint-colour/alpha_map.png')
# straight colour of semi pixels, shown on fabric
st = a[..., :3].copy()
st[al < 0.5] = 221
Image.fromarray(st.astype(np.uint8)).resize((768, 1024), Image.LANCZOS).save('diag/paint/paint-colour/straight.png')
