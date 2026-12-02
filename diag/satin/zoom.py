"""Re-render a finished stitch plan at high zoom and cut named regions (fractions of the image)."""
import sys, json, importlib
from pathlib import Path
import cv2
eng, stem, outdir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, eng)
d = importlib.import_module("digitize")
J = json.loads(Path(stem + "_stitches.json").read_text())
seq = [(tuple(c["rgb"]), c["name"], [[tuple(p) for p in b] for b in c["blocks"]]) for c in J["colours"]]
pat = d.build_pattern(seq, tuple(J["centre"]))
outdir.mkdir(parents=True, exist_ok=True)
big = str(outdir / "zoom_full.png")
d.render_preview(pat, [s[0] for s in seq], big, scale=30, ss=2)
im = cv2.imread(big); h, w = im.shape[:2]
regions = {"story": (0.04, 0.26, 0.56, 0.50), "book": (0.50, 0.26, 0.98, 0.50), "saintsL": (0.10, 0.46, 0.55, 0.72), "saintsR": (0.50, 0.46, 0.95, 0.72)}
for name, (x0, y0, x1, y1) in regions.items():
    cv2.imwrite(str(outdir / ("zoom_%s.png" % name)), im[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)])
print(w, h)
