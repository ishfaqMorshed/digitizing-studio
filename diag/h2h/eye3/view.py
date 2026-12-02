#!/usr/bin/env python3
"""eye3: stack close-ups (out/h2h/pairs/<name>.png or any path) into one JPEG so several fit in one look.
  .venv/bin/python diag/h2h/eye3/view.py <out_tag> <png> [<png> ...] [--w 2000] [--q 88]
Writes out/h2h/x-eye3/view/<out_tag>.jpg
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
args = sys.argv[1:]
W, Q = 2000, 88
if "--w" in args:
    i = args.index("--w"); W = int(args[i + 1]); del args[i:i + 2]
if "--q" in args:
    i = args.index("--q"); Q = int(args[i + 1]); del args[i:i + 2]
tag, names = args[0], args[1:]
tiles = []
for n in names:
    p = Path(n)
    if not p.exists():
        p = ROOT / "out/h2h/pairs" / (n if n.endswith(".png") else n + ".png")
    im = Image.open(p).convert("RGB")
    if im.width > W:
        im = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
    bar = Image.new("RGB", (im.width, 22), (255, 255, 200))
    ImageDraw.Draw(bar).text((6, 2), p.name, fill="black", font=ImageFont.load_default(size=15))
    tiles += [bar, im]
out = Image.new("RGB", (max(t.width for t in tiles), sum(t.height for t in tiles)), "white")
y = 0
for t in tiles:
    out.paste(t, (0, y)); y += t.height
d = ROOT / "out/h2h/x-eye3/view"
d.mkdir(parents=True, exist_ok=True)
out.save(d / (tag + ".jpg"), quality=Q)
print(d / (tag + ".jpg"), out.size, (d / (tag + ".jpg")).stat().st_size)
