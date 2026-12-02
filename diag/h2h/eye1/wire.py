#!/usr/bin/env python3
"""eye1: "wire" close-up - every stitch as a thin line with its needle points as dots, over the faded artwork.
Shows the plain geometry (where the needle really goes) without the thread renderer.

    .venv/bin/python diag/h2h/eye1/wire.py <case> <name>=fx0,fy0,fx1,fy1 [--zoom 60] [--hand] [--order]

Writes out/h2h/x-eye1/<case>__wire_<name>.png  (artwork | Studio | Digitizer [| hand]).
--order colours the stitches by sewing order inside each thread colour (dark = first, light = last).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"
NAMES = {"ours": "Digitizing Studio", "theirs": "Embroidery Digitizer", "hand": "Hand-digitized"}


def main():
    case, spec = sys.argv[1], sys.argv[2]
    zoom = float(sys.argv[sys.argv.index("--zoom") + 1]) if "--zoom" in sys.argv else 60.0
    sides = ["ours", "theirs"] + (["hand"] if "--hand" in sys.argv else [])
    name, vals = spec.split("=")
    frame = json.loads((OUT / "frames" / (case + ".json")).read_text())
    ppm = frame["ppm"]
    x0, y0, x1, y1 = frame["ink_box_mm"]
    fx0, fy0, fx1, fy1 = [float(v) for v in vals.split(",")]
    cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
    cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
    w, h = int((cx1 - cx0) * zoom), int((cy1 - cy0) * zoom)
    art = Image.open(OUT / "frames" / (case + "_art.png")).convert("RGB")
    crop = art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS)
    faded = Image.blend(crop, Image.new("RGB", crop.size, "white"), 0.72)
    tiles = [crop]
    for side in sides:
        f = OUT / "x-eye1" / (case + "_hand_stitches.json") if side == "hand" else OUT / side / (case + "_stitches.json")
        if not f.exists() or side not in frame["sides"]:
            continue
        sc, sh = frame["sides"][side]["scale"], np.array(frame["sides"][side]["shift"])
        im = faded.copy()
        d = ImageDraw.Draw(im)
        for c in json.loads(f.read_text())["colours"]:
            rgb = tuple(int(v) for v in c["rgb"])
            if sum(rgb) > 600:                       # white thread: draw it in grey-blue so it shows on the faded artwork
                rgb = (90, 130, 200)
            total = sum(len(b) for b in c["blocks"]) or 1
            done = 0
            for b in c["blocks"]:
                if len(b) < 2:
                    continue
                p = (np.array(b, float) * sc + sh - np.array([cx0, cy0])) * zoom
                inside = (p[:, 0] > -50) & (p[:, 0] < w + 50) & (p[:, 1] > -50) & (p[:, 1] < h + 50)
                if not inside.any():
                    done += len(b)
                    continue
                for i in range(len(p) - 1):
                    if not (inside[i] or inside[i + 1]):
                        continue
                    col = rgb
                    if "--order" in sys.argv:
                        t = (done + i) / total
                        col = tuple(int(v * (0.35 + 0.65 * t) + 255 * 0.0) for v in rgb)
                    d.line([tuple(p[i]), tuple(p[i + 1])], fill=col, width=2)
                for q in p[inside]:
                    d.ellipse([q[0] - 2.5, q[1] - 2.5, q[0] + 2.5, q[1] + 2.5], fill=(0, 0, 0), outline=rgb)
                # start and end of the block: green ring = needle goes in after a trim, red ring = trim
                for q, colr in ((p[0], (0, 170, 0)), (p[-1], (220, 0, 0))):
                    d.ellipse([q[0] - 6, q[1] - 6, q[0] + 6, q[1] + 6], outline=colr, width=2)
                done += len(b)
        tiles.append(im)
    font = ImageFont.load_default(size=20)
    labels = ["Artwork"] + [NAMES[s] for s in sides][:len(tiles) - 1]
    gap = 10
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), h + 30), "white")
    x = 0
    for t, lab in zip(tiles, labels):
        sheet.paste(t, (x, 30))
        ImageDraw.Draw(sheet).text((x + 6, 4), lab, fill="black", font=font)
        x += t.width + gap
    (OUT / "x-eye1").mkdir(parents=True, exist_ok=True)
    out = OUT / "x-eye1" / ("%s__wire_%s.png" % (case, name))
    sheet.save(out)
    print(out, "%.1f x %.1f mm" % (cx1 - cx0, cy1 - cy0))


if __name__ == "__main__":
    main()
