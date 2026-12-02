#!/usr/bin/env python3
"""Sample sheet: artwork next to our stitch-out, drawn with the thread renderer. Run with the Embroidery Digitizer's Python:

    <ED>/.venv/bin/python h2h/showcase.py <out.png> <title> case=stitches.json=label ...

case is a name from h2h/cases.json, or muuu (samples/muuu_input.png)."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

H = 640          # px height of every tile
cases = {c["name"]: c for c in common.cases()}
cases["muuu"] = dict(name="muuu", image="samples/muuu_input.png")


def artwork(case):
    im = ImageOps.exif_transpose(Image.open(common.image_path(case))).convert("RGBA")
    bg = Image.new("RGBA", im.size, (236, 234, 228, 255))
    bg.alpha_composite(im)
    im = bg.convert("RGB")
    box = ImageOps.invert(im.convert("L")).point(lambda v: 255 if v > 20 else 0).getbbox() or (0, 0) + im.size
    im = im.crop(box)
    return im.resize((max(1, round(im.width * H / im.height)), H), Image.LANCZOS)


def stitched(path):
    d = json.loads(Path(path).read_text())
    blocks = [(tuple(int(v) for v in c["rgb"]), [[tuple(p) for p in b] for b in c["blocks"] if len(b) > 1]) for c in d["colours"]]
    blocks = [(rgb, s) for rgb, s in blocks if s]
    pts = np.array([p for _, s in blocks for b in s for p in b])
    x0, y0 = pts.min(0) - 1.5
    x1, y1 = pts.max(0) + 1.5
    k = H / (y1 - y0)
    W = int((x1 - x0) * k)
    n = sum(len(b) for _, s in blocks for b in s)
    trims = sum(len(s) for _, s in blocks)
    dst = Path(str(path).replace("_stitches.json", ".dst"))
    if dst.exists():                      # the machine file's own counts
        import pyembroidery as pe
        cmd = [c & pe.COMMAND_MASK for _, _, c in pe.read(str(dst)).stitches]
        n, trims = cmd.count(pe.STITCH), cmd.count(pe.TRIM)
    img = Image.fromarray(trueview.render_blocks(blocks, k, x0, y0, H, W, ed_render.fabric_for(blocks), workers=1))
    return img, n, trims, len({rgb for rgb, _ in blocks}), (x1 - x0 - 3, y1 - y0 - 3)


def main():
    out, title = sys.argv[1], sys.argv[2]
    font, small = ImageFont.load_default(size=24), ImageFont.load_default(size=19)
    tiles = []
    for arg in sys.argv[3:]:
        name, path, label = arg.split("=")
        art = artwork(cases[name])
        st, n, trims, threads, (w, h) = stitched(common.ROOT / path)
        pair = Image.new("RGB", (art.width + st.width + 12, H + 62), "white")
        pair.paste(art, (0, 62))
        pair.paste(st, (art.width + 12, 62))
        dr = ImageDraw.Draw(pair)
        dr.text((4, 2), label, fill="black", font=font)
        dr.text((4, 32), "%.0f x %.0f mm, %s stitches, %d trims, %d threads" % (w, h, format(n, ","), trims, threads), fill=(70, 70, 70), font=small)
        tiles.append(pair)
    cols, gap = 2, 24
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    Wt = max(sum(t.width for t in r) + gap * (len(r) - 1) for r in rows)
    sheet = Image.new("RGB", (Wt + 40, 80 + sum(H + 62 + gap for _ in rows)), "white")
    ImageDraw.Draw(sheet).text((20, 20), title, fill="black", font=ImageFont.load_default(size=32))
    y = 80
    for r in rows:
        x = 20
        for t in r:
            sheet.paste(t, (x, y))
            x += t.width + gap
        y += H + 62 + gap
    sheet.save(out, optimize=True)
    print(out, sheet.size)


if __name__ == "__main__":
    main()
