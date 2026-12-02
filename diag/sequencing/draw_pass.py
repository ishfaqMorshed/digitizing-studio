"""Draw one pass of a stitch plan: every block a different colour, numbered, with the jump to the next block in thin magenta."""
import json, sys, math, colorsys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
src, case, pn, outp = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
box = [float(v) for v in sys.argv[5].split(",")] if len(sys.argv) > 5 else None
data = json.loads((Path(src) / (case + "_stitches.json")).read_text())
allp = np.vstack([np.array(b) for c in data["colours"] for b in c["blocks"]])
x0, y0, x1, y1 = box if box else (allp[:, 0].min() - 1, allp[:, 1].min() - 1, allp[:, 0].max() + 1, allp[:, 1].max() + 1)
S = min(2000 / (x1 - x0), 2000 / (y1 - y0))
img = Image.new("RGB", (int((x1 - x0) * S), int((y1 - y0) * S)), (245, 245, 245))
d = ImageDraw.Draw(img)
T = lambda p: ((p[0] - x0) * S, (p[1] - y0) * S)
# context: all other passes faint
for n, c in enumerate(data["colours"]):
    if n == pn: continue
    col = tuple(int(200 + v * 0.2) for v in c["rgb"])
    for b in c["blocks"]:
        d.line([T(p) for p in b], fill=col, width=1)
bl = data["colours"][pn]["blocks"]
font = ImageFont.load_default(size=max(14, int(S * 1.1)))
for i, b in enumerate(bl):
    col = tuple(int(v * 220) for v in colorsys.hsv_to_rgb((i * 0.381) % 1.0, 0.9, 0.85))
    d.line([T(p) for p in b], fill=col, width=2)
for i, b in enumerate(bl):
    if i + 1 < len(bl):
        d.line([T(b[-1]), T(bl[i + 1][0])], fill=(255, 0, 255), width=1)
    s = T(b[0]); e = T(b[-1])
    d.ellipse([s[0] - 4, s[1] - 4, s[0] + 4, s[1] + 4], outline=(0, 0, 0), fill=(0, 255, 0))
    d.rectangle([e[0] - 4, e[1] - 4, e[0] + 4, e[1] + 4], outline=(0, 0, 0), fill=(255, 0, 0))
    d.text((s[0] + 5, s[1] - 8), "%d(%d)" % (i, len(b)), fill=(0, 0, 0), font=font)
img.save(outp)
print(outp, img.size, len(bl), "blocks")
