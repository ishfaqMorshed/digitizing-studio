"""Stitch-level close-up next to the benchmark preview of the same region.
    usage from python: pair(pickle, preview_png, box_mm, out, passes)"""
import sys
sys.path.insert(0, 'diag/outlines')
import viz
from PIL import Image

def pair(rec, preview, box, out, passes, scale=64, title=None, shift=(0, 0)):
    viz.closeup(rec, box, out + '.tmp.png', scale=scale, passes=passes, dots=True, title=title)
    a = Image.open(out + '.tmp.png')
    im = Image.open(preview)
    s = 14
    c = im.crop((int((box[0] + shift[0]) * s), int((box[1] + shift[1]) * s), int((box[2] + shift[0]) * s), int((box[3] + shift[1]) * s))).resize(a.size, Image.LANCZOS)
    t = Image.new('RGB', (a.width * 2 + 6, a.height), 'white'); t.paste(a, (0, 0)); t.paste(c, (a.width + 6, 0)); t.save(out)
    import os; os.remove(out + '.tmp.png')
