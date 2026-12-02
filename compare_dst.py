#!/usr/bin/env python3
"""Compare a hand-digitized stitch file with the tool's output for the same artwork.
Usage: python compare_dst.py artwork_vector.svg manual.dst auto.dst out.png
Colour blocks of each file are matched to the artwork's colours automatically."""
import sys, json
import numpy as np, cv2, pyembroidery as pe
from PIL import Image, ImageDraw, ImageFont
import digitize as d, analyze_dst as A


def compare(svg, manual, auto, out):
    P = d.PPM
    b = pe.read(manual).bounds()
    lab, pal, _ = d.read_svg(svg, (b[2] - b[0]) / 10, None, set())       # artwork at the manual file's width
    ys, xs = np.where(lab != d.BG)
    cx, cy = (xs.min() + xs.max()) / 2 / P, (ys.min() + ys.max()) / 2 / P
    res, tiles = {}, []
    for name, path in (("Hand-digitized (your file)", manual), ("Automated (this tool)", auto)):
        p, blocks = A.load_blocks(path)
        bb = p.bounds(); ox, oy = cx - (bb[0] + bb[2]) / 20, cy - (bb[1] + bb[3]) / 20
        seq, ids = [], []
        for segs in blocks:
            if not segs:
                continue
            # which artwork colour lies under this block? take the middle of every stitch (needle
            # points sit on the edges of a shape, the middle of a stitch sits inside it)
            pts = np.vstack([(sg[1:] + sg[:-1]) / 2 for sg in segs]) + [ox, oy]
            px = np.clip(np.round(pts * P).astype(int), 0, [lab.shape[1] - 1, lab.shape[0] - 1])
            under = lab[px[:, 1], px[:, 0]]
            ci = int(np.argmax(np.bincount(under[under >= 0], minlength=len(pal))))
            ids.append(ci)
            seq.append((pal[ci], "", [[(x + ox, y + oy) for x, y in s] for s in segs]))
        st = d.match_report(lab, seq, ids, pal, out + ".m.png")
        d.render_preview(p, [pal[i] for i in ids], out + ".p.png")
        cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
        res[name] = dict(size="%.1f x %.1f" % ((bb[2] - bb[0]) / 10, (bb[3] - bb[1]) / 10), stitches=cmd.count(pe.STITCH),
                         trims=cmd.count(pe.TRIM), colour_changes=cmd.count(pe.COLOR_CHANGE), **st)
        pv = Image.open(out + ".p.png").convert("RGB")
        mm = Image.open(out + ".m.png").convert("RGB"); w3 = (mm.width - 20) // 3
        df = mm.crop((mm.width - w3 - 5, 18, mm.width - 5, mm.height))
        W = 900
        pv = pv.resize((W, round(pv.height * W / pv.width)), Image.LANCZOS)
        df = df.resize((W, round(df.height * W / df.width)), Image.LANCZOS)
        t = Image.new("RGB", (W, pv.height + df.height + 90), "white"); dr = ImageDraw.Draw(t)
        r = res[name]
        dr.text((10, 8), name, fill="black", font=ImageFont.load_default(size=26))
        dr.text((10, 44), "%s stitches, %s trims, %s mm" % (format(r["stitches"], ","), r["trims"], r["size"]),
                fill=(70, 70, 70), font=ImageFont.load_default(size=20))
        t.paste(pv, (0, 80)); t.paste(df, (0, 85 + pv.height))
        tiles.append(t)
    o = Image.new("RGB", (sum(t.width for t in tiles) + 20, max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        o.paste(t, (x, 0)); x += t.width + 20
    o.save(out)
    import os
    os.remove(out + ".m.png"); os.remove(out + ".p.png")
    return res


if __name__ == "__main__":
    print(json.dumps(compare(*sys.argv[1:5]), indent=2))
