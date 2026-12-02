"""Close-up of a stitch plan round the blocks of one thread colour, drawn with the thread renderer.
   <ED>/.venv/bin/python diag/h2h/lead/zoom_colour.py <stitches.json> <hex> <out.png> [pad_mm] [px_per_mm]"""
import json, sys
import numpy as np
from PIL import Image
sys.path.insert(0, "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
from digitizer import trueview, render as ed_render
d = json.load(open(sys.argv[1]))
want = sys.argv[2].lower().lstrip('#')
pad = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5
k = float(sys.argv[5]) if len(sys.argv) > 5 else 60
blocks = [(tuple(int(v) for v in c["rgb"]), [b for b in c["blocks"] if len(b) > 1]) for c in d["colours"]]
sel = [p for c in d["colours"] if "%02x%02x%02x" % tuple(int(v) for v in c["rgb"]) == want for b in c["blocks"] for p in b]
if not sel:
    print("colour not found; have:", ["%02x%02x%02x" % tuple(int(v) for v in c["rgb"]) for c in d["colours"]]); sys.exit(1)
pts = np.array(sel)
x0, y0 = pts.min(0) - pad
x1, y1 = pts.max(0) + pad
W, H = int((x1 - x0) * k), int((y1 - y0) * k)
img = trueview.render_blocks([(rgb, s) for rgb, s in blocks if s], k, x0, y0, H, W, ed_render.fabric_for(blocks), workers=1)
Image.fromarray(img).save(sys.argv[3])
print(sys.argv[3], W, H, "%.1f x %.1f mm" % (x1 - x0, y1 - y0))
