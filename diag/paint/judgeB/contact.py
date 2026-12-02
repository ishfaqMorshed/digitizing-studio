#!/usr/bin/env python3
"""Judge B: one picture per stress case with the same crop of every engine's stitch render, one above the other.

    python diag/paint/judgeB/contact.py <case> <crop name> x0 y0 x1 y1 [width]
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
case, cname = sys.argv[1], sys.argv[2]
box = [float(v) for v in sys.argv[3:7]]
width = int(sys.argv[7]) if len(sys.argv) > 7 else 1100
engs = ["paint-colour", "paint-flatten", "paint-layers", "paint-lettering"]
tiles = []
for e in engs:
    p = HERE / "stress" / e / (case + "_paint_render.png")
    if not p.exists():
        continue
    im = Image.open(p)
    W, H = im.size
    c = im.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)))
    c = c.resize((width, int(c.height * width / c.width)), Image.LANCZOS)
    ImageDraw.Draw(c).text((8, 6), e, fill="black", font=ImageFont.load_default(size=26))
    tiles.append(c)
sheet = Image.new("RGB", (width, sum(t.height for t in tiles) + 6 * (len(tiles) - 1)), "white")
y = 0
for t in tiles:
    sheet.paste(t, (0, y))
    y += t.height + 6
out = HERE / "views" / ("%s__%s.png" % (case, cname))
out.parent.mkdir(exist_ok=True)
sheet.save(out)
print(out, sheet.size)
