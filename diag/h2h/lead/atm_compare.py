import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
from digitizer import trueview, render as ed_render
def load(f):
    d = json.load(open(f)); return [(tuple(int(v) for v in c["rgb"]), [b for b in c["blocks"] if len(b) > 1]) for c in d["colours"]], d
out = sys.argv[1]; rows = []
font = ImageFont.load_default(size=26)
for size in ("40", "62"):
    new, dn = load("out/smalltext/frog%s_stitches.json" % size); old, _ = load("out/smalltext/frog%s_old_stitches.json" % size)
    pts = np.array([p for c in dn["colours"] if c["name"] == "purple" for b in c["blocks"] for p in b])
    x0, y0 = pts.min(0) - 1.6; x1, y1 = pts.max(0) + 1.6
    k = 900 / (x1 - x0); W, H = int((x1 - x0) * k), int((y1 - y0) * k)
    tiles = []
    for label, bl in (("before", old), ("after", new)):
        im = Image.fromarray(trueview.render_blocks([(r, s) for r, s in bl if s], k, x0, y0, H, W, ed_render.fabric_for(bl), workers=1))
        t = Image.new("RGB", (W, H + 40), "white"); t.paste(im, (0, 40))
        ImageDraw.Draw(t).text((6, 6), "Design %s mm wide - %s (ATM about %s mm tall)" % (size, label, "2.3" if size == "40" else "3.6"), fill="black", font=font)
        tiles.append(t)
    row = Image.new("RGB", (2 * W + 20, H + 40), "white"); row.paste(tiles[0], (0, 0)); row.paste(tiles[1], (W + 20, 0)); rows.append(row)
sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 20 for r in rows)), "white")
y = 0
for r in rows: sheet.paste(r, (0, y)); y += r.height + 20
sheet.save(out); print(out, sheet.size)
