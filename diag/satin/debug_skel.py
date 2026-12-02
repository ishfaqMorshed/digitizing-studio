"""Draw the raw skeleton and the pruned one over each letter mask."""
import sys, importlib
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else "engines/satin")
d = importlib.import_module("digitize")
masks = []
orig = d.letter_satin
def spy(m, fab, off, spacing, facing=None):
    masks.append((m.copy(), off))
    return orig(m, fab, off, spacing, facing)
d.letter_satin = spy
out = Path("out/dev/satin"); out.mkdir(parents=True, exist_ok=True)
d.digitize("samples/saints_input.png", str(out / "skel"), width_mm=88, fabric="fleece", bold=0.05, placement="left-chest", machine="Tajima")
want = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else range(len(masks))
tiles = []
for n in want:
    m, off = masks[n]
    dt = ndi.distance_transform_edt(m)
    raw = skeletonize(m)
    br = d.letter_branches(m, dt)
    img = np.full(m.shape + (3,), 255, np.uint8)
    img[m] = (215, 215, 215)
    img[ndi.binary_dilation(raw, iterations=1)] = (255, 170, 170)
    for k, p in enumerate(br):
        col = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (0, 160, 160)][k % 6]
        for q in p:
            cv2.circle(img, (int(q[1]), int(q[0])), 1, col, -1)
        cv2.circle(img, (int(p[0][1]), int(p[0][0])), 5, (0, 0, 0), 1)
        cv2.circle(img, (int(p[-1][1]), int(p[-1][0])), 5, (0, 0, 0), 1)
    cv2.putText(img, str(n), (5, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    tiles.append(img)
H = max(t.shape[0] for t in tiles)
row = np.concatenate([np.pad(t, ((0, H - t.shape[0]), (0, 8), (0, 0)), constant_values=255) for t in tiles], axis=1)
cv2.imwrite(str(out / "skel.png"), row[:, :, ::-1])
print(row.shape)
