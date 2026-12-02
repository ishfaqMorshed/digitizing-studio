#!/usr/bin/env python3
"""Close-ups of ANY stitch plans with the common thread renderer (Digitizer's TrueView), side by side with the artwork.
Run with the Embroidery Digitizer's Python. One process, no worker pool. Writes only to out/h2h/x-aself/.

    <ED>/.venv/bin/python diag/h2h/aself/tv.py <case> <out name> <fx0,fy0,fx1,fy1> <zoom> label=plan.json@frame.json [...]

frame.json is either out/h2h/frames/<case>.json (then label must be ours / theirs) or a file holding {"scale":, "shift":}.
A plan without a frame is drawn in its own millimetres with the window given in mm: use mm:x0,y0,x1,y1 instead of fractions.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
from digitizer import render as ed_render
from digitizer import trueview

OUT = ROOT / "out" / "h2h" / "x-aself"


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 34), "white")
    out.paste(im, (0, 34))
    ImageDraw.Draw(out).text((8, 4), text, fill="black", font=ImageFont.load_default(size=22))
    return out


def main():
    case, oname, win, zoom = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    specs = sys.argv[5:]
    tiles = []
    in_mm = win.startswith("mm:")
    if in_mm:
        cx0, cy0, cx1, cy1 = [float(v) for v in win[3:].split(",")]
    else:
        fr = json.loads((ROOT / "out" / "h2h" / "frames" / (case + ".json")).read_text())
        x0, y0, x1, y1 = fr["ink_box_mm"]
        fx0, fy0, fx1, fy1 = [float(v) for v in win.split(",")]
        cx0, cy0, cx1, cy1 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0), x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        ppm = fr["ppm"]
        art = Image.open(ROOT / "out" / "h2h" / "frames" / (case + "_art.png")).convert("RGB")
    w, h = int((cx1 - cx0) * zoom), int((cy1 - cy0) * zoom)
    if not in_mm:
        tiles.append(label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork"))
    cloth = None
    for spec in specs:
        name, path = spec.split("=")
        sc, sh = 1.0, (0.0, 0.0)
        if "@" in path:
            path, fpath = path.split("@")
            key = name
            if "#" in fpath:                       # frames/<case>.json#ours : which side's frame to use
                fpath, key = fpath.split("#")
            fj = json.loads(Path(fpath).read_text())
            f = fj["sides"][key] if "sides" in fj else fj
            sc, sh = f["scale"], f["shift"]
        plan = []
        for c in json.loads(Path(path).read_text())["colours"]:
            sews = [[(x * sc + sh[0], y * sc + sh[1]) for x, y in b] for b in c["blocks"] if len(b) > 1]
            # keep only runs that touch the window (plus a margin): the renderer draws every stitch it is given
            sews = [s for s in sews if any(cx0 - 8 < x < cx1 + 8 and cy0 - 8 < y < cy1 + 8 for x, y in s)]
            if sews:
                plan.append((tuple(int(v) for v in c["rgb"]), sews))
        if cloth is None:
            cloth = ed_render.fabric_for(plan)
        im = Image.fromarray(trueview.render_blocks(plan, zoom, cx0, cy0, h, w, cloth, workers=1))
        tiles.append(label(im, name))
    gap = 10
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + gap
    OUT.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT / (oname + ".png"))
    print("wrote", OUT / (oname + ".png"), sheet.size)


if __name__ == "__main__":
    main()
