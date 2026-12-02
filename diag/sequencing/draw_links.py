"""Draw the stitch-out (bench-style top-thread simulation, washed out) with every travel run on top:
green = under a later pass, blue = under own later stitches, orange = on top of own earlier stitches, MAGENTA = exposed."""
import json, sys
import numpy as np, cv2
from pathlib import Path
from PIL import Image
d, case, outp = sys.argv[1], sys.argv[2], sys.argv[3]
box = [float(v) for v in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
S = int(sys.argv[5]) if len(sys.argv) > 5 else 2
P = 16
segs = json.loads((Path(d) / (case + "_segs.json")).read_text())
plan = json.loads((Path(d) / (case + "_stitches.json")).read_text())
allp = np.vstack([np.array(pts) for ps in segs for blk in ps for _, pts in blk])
W, H = int((allp[:, 0].max() + 3) * P), int((allp[:, 1].max() + 3) * P)
px = lambda pts: np.round(np.array(pts) * P).astype(np.int32)
r = int(0.2 * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
img = np.full((H, W, 3), 235, np.uint8)
layers = []
for ps, col in zip(segs, plan["colours"]):
    layer = np.zeros((H, W), np.uint8)
    for blk in ps:
        for k, pts in blk:
            if k == "s":
                cv2.polylines(layer, [px(pts)], False, 1, thickness=2)
    layer = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0
    layers.append(layer)
    img[layer] = (np.array(col["rgb"]) * 0.45 + 255 * 0.55).astype(np.uint8)
later = [None] * len(segs); acc = np.zeros((H, W), bool)
for n in range(len(segs) - 1, -1, -1):
    later[n] = acc.copy(); acc |= layers[n]
big = cv2.resize(img, (W * S, H * S), interpolation=cv2.INTER_NEAREST)
COL = dict(later=(0, 170, 0), own_after=(0, 80, 255), on_own=(255, 140, 0), exposed=(255, 0, 255))
th = int(round(0.35 * P))
for n, ps in enumerate(segs):
    flat = [(k, pts) for blk in ps for k, pts in blk]
    tlast = np.zeros((H, W), np.int32); tfirst = np.zeros((H, W), np.int32)
    for t, (k, pts) in enumerate(flat, 1):
        if k == "s": cv2.polylines(tlast, [px(pts)], False, t, thickness=th)
    for t in range(len(flat), 0, -1):
        k, pts = flat[t - 1]
        if k == "s": cv2.polylines(tfirst, [px(pts)], False, t, thickness=th)
    for t, (k, pts) in enumerate(flat, 1):
        if k != "l": continue
        a = np.array(pts, float)
        for p, q in zip(a[:-1], a[1:]):
            L = float(np.hypot(*(q - p)))
            m = max(1, int(L / 0.1))
            for i in range(m):
                u, v = p + (q - p) * i / m, p + (q - p) * (i + 1) / m
                c = (u + v) / 2
                iy, ix = min(H - 1, int(round(c[1] * P))), min(W - 1, int(round(c[0] * P)))
                if later[n][iy, ix]: kind = "later"
                elif tlast[iy, ix] > t: kind = "own_after"
                elif 0 < tfirst[iy, ix] < t: kind = "on_own"
                else: kind = "exposed"
                cv2.line(big, tuple(np.round(u * P * S).astype(int)), tuple(np.round(v * P * S).astype(int)), COL[kind], 5 if kind == "exposed" else 2)
if box:
    x0, y0, x1, y1 = [int(v * P * S) for v in box]
    big = big[y0:y1, x0:x1]
Image.fromarray(big).save(outp)
print(outp, big.shape)
