"""For chosen letters: mask, the columns' centre lines, the satin stitches and the bare patches, enlarged."""
import sys, importlib
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, sys.argv[1])
d = importlib.import_module("digitize")
d.LETTER_LOG = []
masks = []
orig = d.letter_satin
def spy(m, fab, off, spacing, facing=None):
    masks.append((m.copy(), off))
    return orig(m, fab, off, spacing, facing)
d.letter_satin = spy
d.LETTER_MISS, d.LETTER_SPILL = 9.0, 9.0          # never fall back here: show what the columns do
out = Path("out/dev/satin")
W = float(sys.argv[3]) if len(sys.argv) > 3 else 88
d.digitize("samples/saints_input.png", str(out / "cover"), width_mm=W, height_mm=W, fabric="fleece", bold=0.05, placement="left-chest", machine="Tajima")
want = [int(x) for x in sys.argv[2].split(",")]
Z = 5
tiles = []
for n in want:
    (m, off), L = masks[n], d.LETTER_LOG[n]
    img = np.full((m.shape[0] * Z, m.shape[1] * Z, 3), 255, np.uint8)
    img[np.kron(m, np.ones((Z, Z), bool))] = (225, 225, 225)
    px = lambda p: (int((p[0] * d.PPM - off[1]) * Z), int((p[1] * d.PPM - off[0]) * Z))
    for b in L["blocks"]:
        cv2.polylines(img, [np.array([px(p) for p in b], np.int32)], False, (150, 190, 255), 1, cv2.LINE_AA)
    for b in L.get("tops", []):
        cv2.polylines(img, [np.array([px(p) for p in b], np.int32)], False, (90, 90, 90), 1, cv2.LINE_AA)
    cols = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (0, 160, 160)]
    for k, C in enumerate(L["chains"]):
        a = C["a"]
        cv2.polylines(img, [np.array([px(p) for p in a[:, :2]], np.int32)], False, cols[k % 6], 2, cv2.LINE_AA)
        cv2.circle(img, px(a[0, :2]), 7, cols[k % 6], -1)
        for i, nd, kd in C["stops"]:
            cv2.circle(img, px(a[i, :2]), 10, (0, 0, 0) if kd == "through" else (130, 130, 130), 2)
    cv2.putText(img, "%d miss %.3f" % (n, L.get("miss", -1)), (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    tiles.append(img)
H = max(t.shape[0] for t in tiles)
row = np.concatenate([np.pad(t, ((0, H - t.shape[0]), (0, 10), (0, 0)), constant_values=255) for t in tiles], axis=1)
cv2.imwrite(str(out / "cover.png"), row[:, :, ::-1])
print(row.shape)
