"""Draw the skeleton graph of the strokes in a region: raw skeleton pixels (grey dots), prepared
centreline (coloured line per branch), junction nodes (red), free ends (green), plus the full skeleton
before pruning (orange dots) to show which twigs were pruned."""
import sys
sys.path.insert(0, 'diag/outlines')
import numpy as np, viz
from collections import defaultdict
from PIL import Image, ImageDraw
from skimage.morphology import skeletonize

def draw(rec, box, out, scale=80, names=('black',), stitches=None):
    P = rec['PPM']
    x0, y0, x1, y1 = box
    lab = rec['lab']
    crop = lab[int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
    a = np.full(crop.shape + (3,), 255, np.uint8)
    for k in np.unique(crop):
        if k >= 0:
            a[crop == k] = rec['pal_rgb'][k]
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.fromarray(a).resize((W, H), Image.NEAREST)
    d = ImageDraw.Draw(img)
    T = lambda x, y: ((x - x0) * scale, (y - y0) * scale)
    cols = [(0, 90, 220), (0, 140, 60), (160, 0, 180), (220, 120, 0), (0, 150, 160), (120, 80, 0)]
    if stitches is not None:
        for pi in stitches:
            for b in rec['stitches']['colours'][pi]['blocks']:
                d.line([T(x, y) for x, y in b], fill=(150, 150, 150), width=1)
    k = 0
    for p in rec['passes']:
        if p['name'] not in names:
            continue
        for si in p['strokes']:
            s = rec['strokes'][si]
            o = s['off']
            full = skeletonize(s['mask'])
            ys, xs = np.nonzero(full)
            for r, c in zip(ys, xs):
                X, Y = T((c + o[1] + 0.5) / P, (r + o[0] + 0.5) / P)
                if 0 <= X < W and 0 <= Y < H:
                    d.ellipse((X - 1.5, Y - 1.5, X + 1.5, Y + 1.5), fill=(255, 140, 0))
            deg = defaultdict(int)
            for u, v, path in s.get('branches', []):
                deg[u] += 1; deg[v] += 1
                for r, c in path:
                    X, Y = T((c + o[1] + 0.5) / P, (r + o[0] + 0.5) / P)
                    if 0 <= X < W and 0 <= Y < H:
                        d.ellipse((X - 1.5, Y - 1.5, X + 1.5, Y + 1.5), fill=(90, 90, 90))
            for pr in s.get('prep', []):
                aa = pr['a']
                d.line([T(x + 0.5 / P, y + 0.5 / P) for x, y, _ in aa], fill=cols[k % len(cols)], width=2)
                k += 1
            for (r, c), dg in deg.items():
                X, Y = T((c + o[1] + 0.5) / P, (r + o[0] + 0.5) / P)
                col = (230, 0, 0) if dg >= 3 else (0, 170, 0) if dg == 1 else (0, 0, 0)
                d.ellipse((X - 5, Y - 5, X + 5, Y + 5), outline=col, width=2)
    img.save(out)
