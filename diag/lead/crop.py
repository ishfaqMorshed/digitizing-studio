"""Side-by-side crops of bench previews: python crop.py x0 y0 x1 y1 out.png run1 run2 ...  (mm in the bench frame, pad 2 mm incl.)"""
import sys
from PIL import Image, ImageDraw
x0, y0, x1, y1 = map(float, sys.argv[1:5]); out = sys.argv[5]; runs = sys.argv[6:]
tiles = []
for r in runs:
    im = Image.open("out/bench/%s/saints_bench_preview.png" % r) if not r.endswith(".png") else Image.open(r)
    s = 14
    c = im.crop((int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)))
    z = max(1, round(520 / c.width))
    c = c.resize((c.width * z, c.height * z), Image.LANCZOS)
    t = Image.new("RGB", (c.width, c.height + 22), "white"); t.paste(c, (0, 22))
    ImageDraw.Draw(t).text((4, 4), r[-60:], fill="black")
    tiles.append(t)
W = sum(t.width for t in tiles) + 8 * (len(tiles) - 1)
o = Image.new("RGB", (W, max(t.height for t in tiles)), "white")
x = 0
for t in tiles:
    o.paste(t, (x, 0)); x += t.width + 8
o.save(out)
