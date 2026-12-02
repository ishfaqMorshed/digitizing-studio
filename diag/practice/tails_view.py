"""Picture of what clean_tails deletes from the gold keyline (red = deleted, gold = kept)."""
import importlib.util, sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", ROOT / "engines/baseline/digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
P = eng.PPM
lab, pal, size = eng.read_svg(ROOT / "bench_ref/saints_vector.svg", 88, 88, set())
lab2 = eng.clean_tails(lab.copy(), len(pal))
gi = 3
cols = np.array([(235, 235, 235)] + [tuple(int(0.35 * v + 0.65 * 255) for v in c) for c in pal], np.uint8)
img = cols[lab + 1].copy()
img[(lab == gi) & (lab2 == gi)] = (200, 150, 0)
gone = (lab == gi) & (lab2 != gi)
img[gone] = (230, 0, 30)
x0, y0, x1, y1 = [int(float(v) * P) for v in sys.argv[1:5]] if len(sys.argv) > 4 else (0, 0, lab.shape[1], lab.shape[0])
im = Image.fromarray(img[y0:y1, x0:x1]); z = max(1, 1500 // im.width); im = im.resize((im.width * z, im.height * z), Image.NEAREST)
im.save(ROOT / "diag/practice/tails_removed.png"); print(im.size)
# what do the deleted pixels become, and how long/wide are the deleted pieces?
lbl, n = ndi.label(gone, structure=np.ones((3, 3)))
dt = ndi.distance_transform_edt(lab == gi)
from skimage.morphology import skeletonize
sk = skeletonize(lab == gi)
L = [(sk & (lbl == k)).sum() / P for k in range(1, n + 1)]
W = [2 * np.median(dt[sk & (lbl == k)]) / P if (sk & (lbl == k)).any() else 0 for k in range(1, n + 1)]
print("deleted pieces: %d, total centreline %.0f mm; piece length median %.1f mm, max %.1f mm; width median %.2f mm" % (n, sum(L), np.median(L), max(L), np.median([w for w in W if w > 0])))
print("pieces longer than 4 mm: %d (%.0f mm of line)" % (sum(1 for l in L if l > 4), sum(l for l in L if l > 4)))
to = lab2[gone]; print("deleted gold becomes:", {eng.colour_name(pal[k]) + str(k): round((to == k).sum() / P ** 2, 1) for k in np.unique(to)})
