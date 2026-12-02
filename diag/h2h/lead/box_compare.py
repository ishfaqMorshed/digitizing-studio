import json, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
from digitizer import trueview, render as ed_render
x0, y0, x1, y1 = json.load(open(sys.argv[1])); out = sys.argv[2]; files = sys.argv[3:]
k = 700 / (x1 - x0); W, H = int((x1 - x0) * k), int((y1 - y0) * k)
tiles = []
for f in files:
    d = json.load(open(f)); bl = [(tuple(int(v) for v in c["rgb"]), [b for b in c["blocks"] if len(b) > 1]) for c in d["colours"]]
    im = Image.fromarray(trueview.render_blocks([(r, s) for r, s in bl if s], k, x0, y0, H, W, ed_render.fabric_for(bl), workers=1))
    t = Image.new("RGB", (W, H + 34), "white"); t.paste(im, (0, 34)); ImageDraw.Draw(t).text((6, 4), f.split("/")[-1], fill="black", font=ImageFont.load_default(size=22)); tiles.append(t)
s = Image.new("RGB", (len(tiles) * (W + 12), H + 34), "white")
for i, t in enumerate(tiles): s.paste(t, (i * (W + 12), 0))
s.save(out); print(out, s.size)
