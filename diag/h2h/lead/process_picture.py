"""Picture of the process view for one job: one element after its outline run, after its underlay and after its top
stitching (earlier elements already sewn, the element's exact outline drawn), then the finished design with the outline
misses in red.   python diag/h2h/lead/process_picture.py <job> <element id> <out.png> [title]"""
import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

job, k, out = sys.argv[1], int(sys.argv[2]) - 1, sys.argv[3]
title = sys.argv[4] if len(sys.argv) > 4 else ""
st = json.load(open("jobs/%s/design_stitches.json" % job))
E = json.load(open("jobs/%s/design_elements.json" % job))
segs = []                                            # (p, q, rgb, element, stage) in sewing order
for c, tags in zip(st["colours"], E["tags"]):
    for b, rle in zip(c["blocks"], tags):
        el = np.full(len(b), -1); sg = np.full(len(b), 3)
        for j, (i0, e, s) in enumerate(rle):
            i1 = rle[j + 1][0] if j + 1 < len(rle) else len(b)
            el[i0:i1] = e; sg[i0:i1] = s
        for i in range(len(b) - 1):
            segs.append((b[i], b[i + 1], tuple(c["rgb"]), el[i + 1], sg[i + 1]))
idx = [i for i, s in enumerate(segs) if s[3] == k]
ends = {}
for i in idx:
    ends[segs[i][4]] = i + 1
e = E["elements"][k]
S = 14                                              # px per mm
pts = np.array([p for r in e["outline"] for p in r])
allp = np.array([s[0] for s in segs])
X0, Y0 = allp.min(0) - 2; X1, Y1 = allp.max(0) + 2
font = ImageFont.load_default(size=26); small = ImageFont.load_default(size=20)


def shade(rgb, f):
    return tuple(int(max(0, min(255, v * f))) for v in rgb)


def frame(n, outline=True, misses=False, label=""):
    W, H = int((X1 - X0) * S), int((Y1 - Y0) * S)
    im = Image.new("RGB", (W, H), (236, 232, 224))
    d = ImageDraw.Draw(im)
    P = lambda p: ((p[0] - X0) * S, (p[1] - Y0) * S)
    for p, q, rgb, el, sg in segs[:n]:
        if sg == 3:
            continue                                # travel and trims are cut away on the machine
        d.line([P(p), P(q)], fill=shade(rgb, 0.72), width=5)
        d.line([P(p), P(q)], fill=rgb if rgb != (255, 255, 255) else (250, 250, 248), width=3)
    if outline:
        for r in e["outline"]:
            ring = [P(p) for p in r] + [P(r[0])]
            d.line(ring, fill=(255, 255, 255), width=5)
            d.line(ring, fill=(20, 18, 16), width=2)
    if misses:
        for el in E["elements"]:
            for m in el["misses"]:
                if len(m) > 1:
                    d.line([P(p) for p in m], fill=(214, 28, 78), width=6)
    return im, label


steps = [("1. Outline run", ends.get(0)), ("2. Underlay", ends.get(1)), ("3. Top stitching", ends.get(2))]
frames = [frame(n, label=lab) for lab, n in steps if n]
frames.append(frame(len(segs), outline=False, misses=True, label="Finished: red = edge more than 0.3 mm off"))
w, h = frames[0][0].size
sc = 520 / h
tiles = [(im.resize((int(w * sc), int(h * sc)), Image.LANCZOS), lab) for im, lab in frames]
TW = sum(t.width for t, _ in tiles) + 20 * (len(tiles) + 1)
sheet = Image.new("RGB", (TW, int(h * sc) + 130), "white")
d = ImageDraw.Draw(sheet)
d.text((20, 14), title or "Element %d of %d: %s %s, outline accuracy %s%%" % (k + 1, len(E["elements"]), e["name"], e["kind"], e["accuracy"]), fill="black", font=font)
x = 20
for t, lab in tiles:
    sheet.paste(t, (x, 100))
    d.text((x, 66), lab, fill=(60, 60, 60), font=small)
    x += t.width + 20
sheet.save(out)
print(out, {lab: n for lab, n in steps})
