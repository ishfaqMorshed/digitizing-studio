"""Draw a stitch plan's needle points and stitches round one colour as thin lines on the fine-grid artwork (true scale).
   .venv/bin/python diag/h2h/lead/plan_lines.py <stitches.json> <hex> <out.png> [px_per_mm]"""
import json, sys
import numpy as np
from PIL import Image, ImageDraw
d = json.load(open(sys.argv[1])); want = sys.argv[2].lstrip('#').lower(); k = float(sys.argv[4]) if len(sys.argv) > 4 else 120
cols = [c for c in d["colours"] if "%02x%02x%02x" % tuple(int(v) for v in c["rgb"]) == want]
pts = np.array([p for c in cols for b in c["blocks"] for p in b]); x0, y0 = pts.min(0) - 0.4; x1, y1 = pts.max(0) + 0.4
im = Image.new("RGB", (int((x1 - x0) * k), int((y1 - y0) * k)), "white"); dr = ImageDraw.Draw(im)
for c in cols:
    for b in c["blocks"]:
        q = [((x - x0) * k, (y - y0) * k) for x, y in b]
        dr.line(q, fill=tuple(int(v) for v in c["rgb"]), width=max(1, int(0.4 * k)))
        for x, y in q: dr.ellipse((x - 3, y - 3, x + 3, y + 3), fill="black")
im.save(sys.argv[3]); print(sys.argv[3], im.size)
