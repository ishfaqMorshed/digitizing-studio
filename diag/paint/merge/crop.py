#!/usr/bin/env python3
"""Merge: cut a part out of a render for a closer look.   crop.py <png> <x0,y0,x1,y1 as shares> <out png> [max width px]"""
import sys
from PIL import Image
im = Image.open(sys.argv[1])
f = [float(v) for v in sys.argv[2].split(",")]
c = im.crop((int(f[0] * im.width), int(f[1] * im.height), int(f[2] * im.width), int(f[3] * im.height)))
mw = int(sys.argv[4]) if len(sys.argv) > 4 else 1600
if c.width > mw:
    c = c.resize((mw, round(c.height * mw / c.width)), Image.LANCZOS)
c.save(sys.argv[3])
print(sys.argv[3], c.size)
