import sys, math, colorsys
import numpy as np, pyembroidery as pe
from PIL import Image, ImageDraw
path, out = sys.argv[1], sys.argv[2]
only = int(sys.argv[3]) if len(sys.argv) > 3 else None
p = pe.read(path)
blocks, cur, seg = [], [], []
for x, y, c in p.stitches:
    c &= pe.COMMAND_MASK
    if c == pe.STITCH:
        seg.append((x / 10, y / 10))
    else:
        if len(seg) > 1: cur.append(np.array(seg))
        seg = []
        if c in (pe.COLOR_CHANGE, pe.STOP):
            blocks.append(cur); cur = []
if len(seg) > 1: cur.append(np.array(seg))
blocks.append(cur)
allp = np.vstack([s for b in blocks for s in b])
x0, y0 = allp.min(axis=0) - 2
s = 16
W, H = int((allp[:, 0].max() - x0 + 2) * s), int((allp[:, 1].max() - y0 + 2) * s)
img = Image.new("RGB", (W, H), (235, 235, 235)); d = ImageDraw.Draw(img)
hist = {}
for bi, b in enumerate(blocks):
    if only is not None and bi != only: continue
    for sg in b:
        a = (sg - [x0, y0]) * s
        v = np.diff(sg, axis=0); L = np.hypot(v[:, 0], v[:, 1])
        for i in range(len(v)):
            ang = math.degrees(math.atan2(v[i, 1], v[i, 0])) % 180
            col = tuple(int(255 * c) for c in colorsys.hsv_to_rgb(ang / 180, 0.9, 0.85)) if L[i] > 1.5 else (60, 60, 60)
            d.line([tuple(a[i]), tuple(a[i + 1])], fill=col, width=2)
            if L[i] > 2.5:
                k = int(round(ang / 10) * 10) % 180
                hist[k] = hist.get(k, 0) + L[i]
img.save(out)
print("blocks", [(len(b), sum(len(s) for s in b)) for b in blocks])
print("thread mm by direction (10 deg bins, stitches > 2.5 mm):", {k: round(v) for k, v in sorted(hist.items())})
