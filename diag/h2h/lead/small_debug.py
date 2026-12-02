"""Draw the fine-grid letter masks and the pruned centre lines small_letter_runs uses.
   .venv/bin/python diag/h2h/lead/small_debug.py <engine dir> <vector.svg> <width_mm> <hex> <out.png>"""
import sys, importlib.util
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
spec = importlib.util.spec_from_file_location("eng", sys.argv[1] + "/digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
lab, pal, size = eng.read_svg(sys.argv[2], float(sys.argv[3]), None, set())
want = np.array([int(sys.argv[4].lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)])
ci = int(np.argmin([np.abs(np.asarray(p, int) - want).sum() for p in pal]))
ys, xs = np.nonzero(lab == ci)
sl = (slice(ys.min() - 6, ys.max() + 7), slice(xs.min() - 6, xs.max() + 7))
S = eng.SMALL_SCALE; P = eng.PPM * S
hi = eng.vector_window(sl, S)
m = hi == ci
img = np.full(m.shape + (3,), 255, np.uint8); img[m] = (190, 150, 220)
pieces, n = ndi.label(m, structure=np.ones((3, 3)))
for k in range(1, n + 1):
    piece = pieces == k
    if piece.sum() < eng.SMALL_SPECK * P * P: continue
    dt = ndi.distance_transform_edt(piece); skel = skeletonize(piece)
    raw = skel.copy()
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
    img[raw & ~skel] = (230, 120, 120)
    img[skel] = (0, 0, 0)
    print("piece", k, "max stroke %.2f mm" % (2 * dt.max() / P), "branches", len(eng._trace(skel)[1]))
Image.fromarray(img).resize((m.shape[1] * 3, m.shape[0] * 3), Image.NEAREST).save(sys.argv[5]); print(sys.argv[5], m.shape)
