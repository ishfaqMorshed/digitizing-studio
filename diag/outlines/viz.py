"""Diagnostic pictures from a harness pickle."""
import pickle
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def load(p):
    with open(p, "rb") as f:
        return pickle.load(f)


def pal_of(rec):
    return [tuple(c["rgb"]) for c in rec["stitches"]["colours"]]


def classmap(rec, out, names=("black",), scale=1.0, label=True):
    """Pieces of the named colours: stroke = blue, outer stroke = green, solid = orange."""
    lab = rec["lab"]
    P = rec["PPM"]
    img = np.full(lab.shape + (3,), 255, np.uint8)
    img[lab != -1] = (225, 225, 225)
    texts = []
    n = 0
    for pi, p in enumerate(rec["passes"]):
        if p["name"] not in names:
            continue
        for c in p["comps"]:
            if c["m"] is None:
                continue
            r0, r1, c0, c1 = c["sl"]
            m = c["m"]
            col = (240, 150, 40)
            if c["stroke"]:
                col = (40, 160, 70) if c["outer"] else (50, 90, 230)
            sub = img[r0:r1, c0:c1]
            sub[m] = col
            ys, xs = np.nonzero(m)
            texts.append((c0 + xs.mean(), r0 + ys.mean(), "%d:%s%.1f/%.1f L%.0f" % (
                pi, "S" if c["stroke"] else "F", c["med"], c["p90"], c["length"])))
            n += 1
    im = Image.fromarray(img)
    if scale != 1.0:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    if label:
        d = ImageDraw.Draw(im)
        f = ImageFont.load_default(size=13)
        for x, y, t in texts:
            d.text((x * scale, y * scale), t, fill=(0, 0, 0), font=f)
    im.save(out)
    return n


def closeup(rec, box_mm, out, scale=40, passes=None, dots=True, art="lab", show_pieces=None, width=1, title=None,
            extra_blocks=None):
    """Every stitch drawn over the pale artwork. box_mm = (x0, y0, x1, y1) in canvas mm.
    passes: indices into stitches.json colours to draw (None = all)."""
    lab = rec[art]
    P = rec["PPM"]
    x0, y0, x1, y1 = box_mm
    cols_art = {}
    seq = rec["stitches"]["colours"]
    # pale artwork: use the palette from the engine run via nearest colour of pass names
    palmap = rec.get("pal_rgb")
    crop = lab[int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
    if palmap is None:
        # palette index -> rgb: infer by sampling the pass comps is messy; use fixed tints by index
        tints = [(200, 200, 200), (150, 150, 150), (255, 210, 120), (255, 160, 160), (255, 240, 200), (230, 230, 230),
                 (255, 230, 120), (200, 220, 255), (220, 200, 255), (200, 255, 220)]
        palmap = tints
    a = np.full(crop.shape + (3,), 255, np.uint8)
    for k in np.unique(crop):
        if k >= 0:
            a[crop == k] = palmap[k % len(palmap)]
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.fromarray(a).resize((W, H), Image.NEAREST)
    d = ImageDraw.Draw(img)
    line_cols = [(200, 0, 0), (0, 90, 220), (0, 140, 60), (160, 0, 180), (220, 120, 0), (0, 150, 160)]
    k = 0
    for pi, c in enumerate(seq):
        if passes is not None and pi not in passes:
            continue
        for b in c["blocks"]:
            arr = np.array(b)
            if arr[:, 0].max() < x0 or arr[:, 0].min() > x1 or arr[:, 1].max() < y0 or arr[:, 1].min() > y1:
                k += 1
                continue
            pts = [((x - x0) * scale, (y - y0) * scale) for x, y in b]
            col = line_cols[k % len(line_cols)]
            d.line(pts, fill=col, width=width)
            if dots:
                for q in pts:
                    d.ellipse((q[0] - 2, q[1] - 2, q[0] + 2, q[1] + 2), fill=col)
            # mark block start (square) and end (cross)
            s, e = pts[0], pts[-1]
            d.rectangle((s[0] - 5, s[1] - 5, s[0] + 5, s[1] + 5), outline=(0, 0, 0), width=2)
            d.line((e[0] - 6, e[1] - 6, e[0] + 6, e[1] + 6), fill=(0, 0, 0), width=2)
            d.line((e[0] - 6, e[1] + 6, e[0] + 6, e[1] - 6), fill=(0, 0, 0), width=2)
            k += 1
    if extra_blocks:
        for b, col in extra_blocks:
            pts = [((x - x0) * scale, (y - y0) * scale) for x, y in b]
            d.line(pts, fill=col, width=width + 1)
    # mm grid ticks
    f = ImageFont.load_default(size=14)
    for gx in range(int(np.ceil(x0)), int(x1) + 1):
        d.line(((gx - x0) * scale, 0, (gx - x0) * scale, 6), fill=(0, 0, 0))
        if gx % 2 == 0:
            d.text(((gx - x0) * scale + 2, 6), str(gx), fill=(0, 0, 0), font=f)
    for gy in range(int(np.ceil(y0)), int(y1) + 1):
        d.line((0, (gy - y0) * scale, 6, (gy - y0) * scale), fill=(0, 0, 0))
        if gy % 2 == 0:
            d.text((8, (gy - y0) * scale - 7), str(gy), fill=(0, 0, 0), font=f)
    if title:
        d.text((40, H - 22), title, fill=(0, 0, 0), font=ImageFont.load_default(size=16))
    img.save(out)
    return img.size


if __name__ == "__main__":
    rec = load(sys.argv[1])
    print(classmap(rec, sys.argv[2], names=tuple(sys.argv[3].split(","))))
