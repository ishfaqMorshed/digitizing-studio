#!/usr/bin/env python3
"""Draw synthetic plans as thin lines (needle points as dots) to check by eye what was generated.
    .venv/bin/python diag/h2h/vruler/view_synth.py <variant>/<case>[:x0,y0,x1,y1] ... -> out/h2h/x-vruler/synth_view_<n>.png"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out/h2h/x-vruler"
tiles = []
for arg in sys.argv[1:]:
    spec, _, win = arg.partition(":")
    variant, case = spec.split("/")
    d = json.loads((OUT / "synth" / variant / (case + "_stitches.json")).read_text())
    pts = np.vstack([np.array(b) for c in d["colours"] for b in c["blocks"]])
    x0, y0, x1, y1 = [float(v) for v in win.split(",")] if win else (pts[:, 0].min() - 1 - 100, pts[:, 1].min() - 1 - 50, pts[:, 0].max() + 1 - 100, pts[:, 1].max() + 1 - 50)
    k = min(600 / (x1 - x0), 600 / (y1 - y0))
    im = Image.new("RGB", (int((x1 - x0) * k), int((y1 - y0) * k) + 22), "white")
    dr = ImageDraw.Draw(im)
    for c in d["colours"]:
        col = tuple(int(v * 0.8) for v in c["rgb"]) if sum(c["rgb"]) < 700 else (150, 150, 150)
        for b in c["blocks"]:
            q = [((x - 100 - x0) * k, (y - 50 - y0) * k + 22) for x, y in b]
            dr.line(q, fill=col, width=1)
            if k > 30:
                for x, y in q:
                    dr.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(0, 0, 0))
    dr.text((4, 2), "%s  window %.1f..%.1f x %.1f..%.1f mm" % (spec, x0, x1, y0, y1), fill="black", font=ImageFont.load_default(size=14))
    tiles.append(im)
W = sum(t.width for t in tiles) + 8 * (len(tiles) - 1)
sheet = Image.new("RGB", (W, max(t.height for t in tiles)), (200, 200, 200))
x = 0
for t in tiles:
    sheet.paste(t, (x, 0)); x += t.width + 8
n = len(list(OUT.glob("synth_view_*.png")))
sheet.save(OUT / ("synth_view_%d.png" % n)); print(OUT / ("synth_view_%d.png" % n), sheet.size)
