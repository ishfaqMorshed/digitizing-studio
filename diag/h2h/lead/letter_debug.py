"""Show the stage-2 mask and skeleton of one colour's small shapes.
   .venv/bin/python diag/h2h/lead/letter_debug.py <engine dir> <vector.svg> <width_mm> <hex> <out.png>"""
import sys, importlib.util
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
spec = importlib.util.spec_from_file_location("eng", sys.argv[1] + "/digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
lab, pal, size = eng.read_svg(sys.argv[2], float(sys.argv[3]), None, set())[:3]
want = np.array([int(sys.argv[4].lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)])
ci = int(np.argmin([np.abs(np.asarray(p, int) - want).sum() for p in pal]))
m = lab == ci
ys, xs = np.nonzero(m)
y0, y1, x0, x1 = ys.min() - 8, ys.max() + 9, xs.min() - 8, xs.max() + 9
crop = m[y0:y1, x0:x1]
dt = ndi.distance_transform_edt(crop) / eng.PPM
print("colour", pal[ci], "pixels", m.sum(), "box %.2f x %.2f mm" % ((x1 - x0) / eng.PPM, (y1 - y0) / eng.PPM))
labc, n = ndi.label(crop, structure=np.ones((3, 3)))
for i in range(1, n + 1):
    c = labc == i
    print("  piece %d: %d px, %.2f mm2, stroke max %.2f median %.2f mm" % (i, c.sum(), c.sum() / eng.PPM ** 2, 2 * dt[c].max(), 2 * np.median(dt[c])))
sk = skeletonize(crop)
img = np.full(crop.shape + (3,), 255, np.uint8)
img[crop] = (160, 110, 200)
img[sk] = (0, 0, 0)
Image.fromarray(img).resize((crop.shape[1] * 12, crop.shape[0] * 12), Image.NEAREST).save(sys.argv[5])
print(sys.argv[5])
