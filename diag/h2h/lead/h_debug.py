import sys, importlib.util, json
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
spec = importlib.util.spec_from_file_location("eng", "engines/wolffix/digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
lab, pal, size = eng.read_svg('out/smalltext/wolf_fix_vector.svg', 80.01, 57.15, set())
x0, y0, x1, y1 = json.load(open('diag/h2h/lead/wolf_H_box.json'))
P0 = eng.PPM
sl = (slice(int(y0 * P0), int(y1 * P0)), slice(int(x0 * P0), int(x1 * P0)))
ci = pal.index((255, 255, 255))
S = eng.SMALL_SCALE; P = P0 * S
hi = eng.vector_window(sl, S)
m = hi == ci
img = np.full(m.shape + (3,), 255, np.uint8); img[m] = (180, 180, 180)
pieces, n = ndi.label(m, structure=np.ones((3, 3)))
for k in range(1, n + 1):
    piece = pieces == k
    if piece.sum() < eng.SMALL_SPECK * P * P: continue
    dt = ndi.distance_transform_edt(piece); skel = skeletonize(piece); raw = skel.copy()
    for _ in range(3):
        nbrs, branches = eng._trace(skel)
        if len(branches) <= 1: break
        cut = False
        for path in branches:
            for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3:
                    L = float(np.hypot(*np.diff(np.array(pp, float), axis=0).T).sum()) / P
                    if L < eng.SMALL_SERIF + dt[b] / P:
                        for q in pp[:-1]: skel[q] = False
                        cut = True
        if not cut: break
        skel = skeletonize(skel)
    img[raw & ~skel] = (230, 80, 80); img[skel] = (0, 0, 0)
    nb, br = eng._trace(skel)
    ys, xs = np.nonzero(piece)
    print("piece %d at x %d-%d: %d branches, lengths %s" % (k, xs.min(), xs.max(), len(br), [round(len(b) / P, 2) for b in br]))
Image.fromarray(img).resize((m.shape[1] * 2, m.shape[0] * 2), Image.NEAREST).save('diag/h2h/lead/wolf_H_skel.png')

# --- fork diagnostics on the H piece
piece = pieces == 2
dt = ndi.distance_transform_edt(piece); skel = skeletonize(piece)
nbrs, branches = eng._trace(skel)
from collections import defaultdict
at = defaultdict(list)
for path in branches:
    for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
        if len(nbrs[b]) >= 3:
            at[b].append((len(nbrs[a]) == 1, len(pp)))
for j, arms in at.items():
    print("junction", j, "deg", len(nbrs[j]), "hw %.2f" % (dt[j] / P), "arms (free, px):", arms)

import math
length = lambda q: float(np.hypot(*np.diff(np.array(q, float), axis=0).T).sum()) / P
def heading(q, reach):
    q = np.array(q, float)
    L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))]) / P
    d = q[min(len(q) - 1, int(np.searchsorted(L, reach)))] - q[0]
    n = float(np.hypot(*d)); return d / n if n > 0 else None
at2 = defaultdict(list)
for path in branches:
    for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
        if len(nbrs[b]) >= 3:
            at2[b].append((len(nbrs[a]) == 1, pp[::-1]))
for j, arms in at2.items():
    free = [q for f, q in arms if f]; stem = [q for f, q in arms if not f]
    if len(free) != 2 or len(stem) != 1: continue
    hw = dt[j] / P
    d1, d2, d3 = heading(free[0], 99), heading(free[1], 99), heading(stem[0], max(1.0, 2 * hw))
    op = math.degrees(math.acos(float(np.clip(np.dot(d1, d2), -1, 1))))
    mid = (d1 + d2) / np.hypot(*(d1 + d2))
    print(j, "lens %.2f %.2f lim %.2f" % (length(free[0]), length(free[1]), 2.5 * hw + 0.2), "opening %.0f" % op, "align %.0f" % math.degrees(math.acos(float(np.clip(np.dot(mid, -d3), -1, 1)))), "first pts", free[0][:2], stem[0][:2])
