"""Scratch: where the trims are. Draws every block start (a trim precedes it) on the render, numbered by colour pass,
and counts how many blocks stand alone on the fabric (their trim cannot be avoided)."""
import sys, json
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
src = sys.argv[1] if len(sys.argv) > 1 else "out/paint/paint-layers/muuu_127"
d = json.loads((ROOT / (src + "_stitches.json")).read_text())
S = 8
pts = np.vstack([np.array(b) for c in d["colours"] for b in c["blocks"]])
W, H = int(pts[:, 0].max() * S) + 20, int(pts[:, 1].max() * S) + 20
img = Image.new("RGB", (W, H), (221, 221, 221))
dr = ImageDraw.Draw(img)
for c in d["colours"]:
    for b in c["blocks"]:
        dr.line([(x * S, y * S) for x, y in b], fill=tuple(c["rgb"]), width=3)
# objects: connected components of everything stitched, closed by 1 mm
cov = np.zeros((H, W), np.uint8)
for c in d["colours"]:
    for b in c["blocks"]:
        cv2.polylines(cov, [np.round(np.array(b) * S).astype(np.int32)], False, 1, thickness=4)
cov = cv2.morphologyEx(cov, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
obj, n = ndi.label(cov)
print("objects (stitched areas that do not touch):", n)
need = 0
for i, c in enumerate(d["colours"]):
    seen = set()
    for b in c["blocks"]:
        x, y = b[0]
        o = obj[min(H - 1, int(y * S)), min(W - 1, int(x * S))]
        seen.add(o)
        dr.ellipse([x * S - 6, y * S - 6, x * S + 6, y * S + 6], outline=(255, 0, 255), width=2)
        dr.text((x * S + 7, y * S - 7), str(i + 1), fill=(255, 0, 255))
    need += len(seen)
    tiny = sum(1 for b in c["blocks"] if len(b) <= 12)
    print("pass %2d %-8s rgb %-16s blocks %3d (tiny %2d)  objects touched %3d  stitches %5d" % (i + 1, c["name"], c["rgb"], len(c["blocks"]), tiny, len(seen), sum(len(b) for b in c["blocks"])))
print("blocks", sum(len(c["blocks"]) for c in d["colours"]), " least possible (one per colour and object):", need)
img.save(ROOT / "diag/paint/paint-layers/trims.png")
for name, box in (("trims_cow", (150, 230, 560, 640)), ("trims_title", (0, 0, 940, 300)), ("trims_dog", (500, 380, 940, 800))):
    b = tuple(int(v) for v in box)
    img.crop(b).resize(((b[2] - b[0]) * 2, (b[3] - b[1]) * 2), Image.LANCZOS).save(ROOT / ("diag/paint/paint-layers/%s.png" % name))
