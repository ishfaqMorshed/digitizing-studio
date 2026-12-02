"""Frames of one thread's sewing, like a stitch player: <stitches.json> <colour index> <out.png> <box json or -> frac,frac,..."""
import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
from digitizer import trueview
d = json.load(open(sys.argv[1])); ci = int(sys.argv[2]); out = sys.argv[3]; fracs = [float(v) for v in sys.argv[5].split(",")]
c = d["colours"][ci]
pts = np.array([p for b in c["blocks"] for p in b])
if sys.argv[4] != "-":
    x0, y0, x1, y1 = json.load(open(sys.argv[4]))
else:
    x0, y0 = pts.min(0) - 1; x1, y1 = pts.max(0) + 1
k = 700 / (x1 - x0); W, H = int((x1 - x0) * k), int((y1 - y0) * k)
total = sum(len(b) for b in c["blocks"])
tiles = []
for f in fracs:
    n, blocks = int(total * f), []
    for b in c["blocks"]:
        if n <= 1: break
        blocks.append(b[:n]); n -= len(b)
    im = Image.fromarray(trueview.render_blocks([(tuple(c["rgb"]), [x for x in blocks if len(x) > 1])], k, x0, y0, H, W, (236, 234, 228), workers=1))
    t = Image.new("RGB", (W, H + 34), "white"); t.paste(im, (0, 34)); ImageDraw.Draw(t).text((6, 4), "%d of %d stitches" % (int(total * f), total), fill="black", font=ImageFont.load_default(size=22)); tiles.append(t)
s = Image.new("RGB", (len(tiles) * (W + 12), H + 34), "white")
for i, t in enumerate(tiles): s.paste(t, (i * (W + 12), 0))
s.save(out); print(out, s.size)
