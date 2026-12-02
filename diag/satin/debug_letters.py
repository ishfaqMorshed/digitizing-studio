"""Run an engine on the saints case and draw how each letter was cut into satin columns."""
import sys, json, importlib
from pathlib import Path
import numpy as np, cv2
eng = sys.argv[1] if len(sys.argv) > 1 else "engines/satin"
sys.path.insert(0, eng)
d = importlib.import_module("digitize")
d.LETTER_LOG = []
out = Path("out/dev/satin"); out.mkdir(parents=True, exist_ok=True)
sheet = d.digitize("samples/saints_input.png", str(out / "saints"), width_mm=88, fabric="fleece", bold=0.05,
                   placement="left-chest", machine="Tajima")
print("stitches", sheet["stitches"], "trims", sheet["trims"], "colour changes", sheet["colour_changes"],
      "within", sheet["edge_match"]["match_within_tolerance_pct"], "exact", sheet["edge_match"]["exact_match_pct"])
S = 2                                                  # drawing scale on top of PPM
W, H = int(sheet["width_mm"] * d.PPM * S) + 200, int(sheet["height_mm"] * d.PPM * S) + 200
img = np.full((H, W, 3), 255, np.uint8)
cols = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (0, 160, 160), (128, 128, 0), (0, 0, 128)]
px = lambda p: (int(p[0] * d.PPM * S), int(p[1] * d.PPM * S))
for n, L in enumerate(d.LETTER_LOG):
    for b in L["blocks"]:
        cv2.polylines(img, [np.array([px(p) for p in b], np.int32)], False, (200, 200, 200), 1)
    for k, C in enumerate(L["chains"]):
        a = C["a"]
        cv2.polylines(img, [np.array([px(p) for p in a[:, :2]], np.int32)], False, cols[k % len(cols)], 3)
        cv2.circle(img, px(a[0, :2]), 6, cols[k % len(cols)], -1)
        for i, nd, kd in C["stops"]:
            cv2.circle(img, px(a[i, :2]), 9, (0, 0, 0) if kd == "through" else (120, 120, 120), 2)
    a0 = L["chains"][0]["a"][0]
    cv2.putText(img, "%d" % n, px(a0[:2]), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    print("letter %2d chains %d blocks %d miss %.3f spill %.3f %s" % (n, len(L["chains"]), len(L["blocks"]), L.get("miss", -1), L.get("spill", -1),
          "FALLBACK" if (L.get("miss", 1) > d.LETTER_MISS or L.get("spill", 1) > d.LETTER_SPILL) else ""))
ys, xs = np.nonzero((img != 255).any(axis=2))
img = img[max(0, ys.min() - 20):ys.max() + 20, max(0, xs.min() - 20):xs.max() + 20]
cv2.imwrite(str(out / "chains.png"), img[:, :, ::-1])
prev = cv2.imread(str(out / "saints_preview.png"))
print("preview", prev.shape, "chains", img.shape)
