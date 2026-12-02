"""Make a smaller copy of a picture so it can be looked at:  small.py <src> <dst> [max_side]"""
import sys
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
m = int(sys.argv[3]) if len(sys.argv) > 3 else 1600
im = Image.open(src).convert("RGB")
f = min(1.0, m / max(im.size))
if f < 1:
    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
im.save(dst, quality=88)
print(dst, im.size)
