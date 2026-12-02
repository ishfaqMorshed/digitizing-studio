#!/usr/bin/env python3
"""eye1: draw the hand-digitized bull (samples/manual_bull/bull_manual.dst) with the SAME thread renderer and in
the SAME frame as the two engines, so all three can be compared like for like.

Run with the Embroidery Digitizer's Python (it has pyembroidery and the TrueView renderer):

    nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/hand_bull.py [--zoom 40] [--crop name=fx0,fy0,fx1,fy1 ...] [--no-sheet]

Writes only under out/h2h/x-eye1/:
  bull_hand_stitches.json     the hand file as a stitch plan (mm, y down, one block per run between trims / jumps)
  bull3_sheet.png             artwork | Studio | Digitizer | hand-digitized
  bull3__<crop>.png           close-ups of all three
  bull_hand_pass<i>.png       each colour stop of the hand file on its own (to name the colours by eye)
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402  (read-only helper of the harness)

sys.path.insert(0, str(common.ED))
import pyembroidery as pe  # noqa: E402
from digitizer import render as ed_render  # noqa: E402
from digitizer import trueview  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-eye1"
DST = ROOT / "samples" / "manual_bull" / "bull_manual.dst"
# colour stops of the hand file, named by eye from the artwork (see bull_hand_pass<i>.png):
HAND_RGB = [(249, 8, 9), (255, 255, 255), (7, 3, 5), (255, 255, 255), (200, 40, 44)]
HAND_NAMES = ["red body fill", "white (horns)", "black details + outline", "white highlights", "outer red band"]


def read_hand():
    """[(blocks)] per colour stop; a block is one continuous run of stitches between trims / jumps, in mm."""
    p = pe.read(str(DST))
    stops, blocks, cur = [], [], []
    pos = None
    for x, y, c in p.stitches:
        cmd = c & pe.COMMAND_MASK
        if cmd == pe.STITCH:
            if not cur and pos is not None:
                cur.append(pos)                 # the needle goes down where the jump ended
            cur.append((x / 10.0, y / 10.0))
            pos = None
        else:
            if cmd in (pe.JUMP, pe.TRIM, pe.COLOR_CHANGE, pe.STOP, pe.END):
                if len(cur) > 1:
                    blocks.append(cur)
                cur = []
                pos = None
            if cmd in (pe.COLOR_CHANGE, pe.STOP):
                stops.append(blocks)
                blocks = []
    if len(cur) > 1:
        blocks.append(cur)
    if blocks:
        stops.append(blocks)
    return stops


def label(im, text, sub=""):
    bar = 54 if sub else 34
    out = Image.new("RGB", (im.width, im.height + bar), "white")
    out.paste(im, (0, bar))
    d = ImageDraw.Draw(out)
    d.text((8, 4), text, fill="black", font=ImageFont.load_default(size=22))
    if sub:
        d.text((8, 31), sub, fill=(70, 70, 70), font=ImageFont.load_default(size=16))
    return out


def row(tiles, gap=10):
    h = max(t.height for t in tiles)
    out = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), h), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0))
        x += t.width + gap
    return out


def engine_blocks(side, frame):
    f = common.OUT / side / "bull_stitches.json"
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=float, default=14.0)
    ap.add_argument("--zoom", type=float, default=40.0)
    ap.add_argument("--crop", action="append", default=[])
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--passes", action="store_true", help="also draw each colour stop of the hand file on its own")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    frame = json.loads((common.OUT / "frames" / "bull.json").read_text())
    ppm = frame["ppm"]
    Hmm, Wmm = frame["shape"][0] / ppm, frame["shape"][1] / ppm
    art = Image.open(common.OUT / "frames" / "bull_art.png").convert("RGB")
    stops = read_hand()
    plan = {"colours": [{"rgb": list(HAND_RGB[i]), "name": HAND_NAMES[i], "blocks": [[list(p) for p in b] for b in bl]}
                        for i, bl in enumerate(stops)]}
    (OUT / "bull_hand_stitches.json").write_text(json.dumps(plan))
    # the hand file is centred on 0,0; the lead's frame already holds its fitted scale and shift ("hand")
    sc, (sx, sy) = frame["sides"]["hand"]["scale"], frame["sides"]["hand"]["shift"]
    hand = [(HAND_RGB[i], [[(x * sc + sx, y * sc + sy) for x, y in b] for b in bl]) for i, bl in enumerate(stops)]
    plans = {"Digitizing Studio": engine_blocks("ours", frame), "Embroidery Digitizer": engine_blocks("theirs", frame),
             "Hand-digitized (bull_manual.dst)": hand}
    cloth = ed_render.fabric_for(plans["Embroidery Digitizer"])
    for i, bl in enumerate(stops):
        n = sum(len(b) - 1 for b in bl)
        print("hand stop %d  %-26s blocks=%2d stitches=%5d" % (i + 1, HAND_NAMES[i], len(bl), n))
    if a.passes:
        k = 10.0
        H, W = int(Hmm * k), int(Wmm * k)
        tiles = []
        for i in range(len(hand)):
            im = Image.fromarray(trueview.render_blocks([((40, 40, 200) if j != i else (230, 30, 30), bl) for j, (rgb, bl) in enumerate(hand) if j == i],
                                                        k, 0.0, 0.0, H, W, cloth))
            tiles.append(label(im, "stop %d" % (i + 1)))
        row(tiles).save(OUT / "bull_hand_passes.png")
    if not a.no_sheet:
        k = a.k
        H, W = int(Hmm * k), int(Wmm * k)
        tiles = [label(art.resize((W, H), Image.LANCZOS), "Artwork")]
        for name, pl in plans.items():
            tiles.append(label(Image.fromarray(trueview.render_blocks(pl, k, 0.0, 0.0, H, W, cloth)), name))
        row(tiles).save(OUT / "bull3_sheet.png")
    x0, y0, x1, y1 = frame["ink_box_mm"]
    for spec in a.crop:
        cname, vals = spec.split("=")
        fx0, fy0, fx1, fy1 = [float(v) for v in vals.split(",")]
        cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
        cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        z = min(a.zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
        w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
        tiles = [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
        for name, pl in plans.items():
            tiles.append(label(Image.fromarray(trueview.render_blocks(pl, z, cx0, cy0, h, w, cloth)), name))
        row(tiles).save(OUT / ("bull3__%s.png" % cname))
        print("crop", cname, "%.1f x %.1f mm" % (cx1 - cx0, cy1 - cy0))


if __name__ == "__main__":
    main()
