#!/usr/bin/env python3
"""Synthetic edge test: a clean circle and three clean rectangles, as an exact SVG (for Studio's stage 2)
and as a 12 px/mm anti-aliased PNG (for both whole engines). Writes out/h2h/x-aself/synth.svg, synth.png, synth_shapes.json.

    .venv/bin/python diag/h2h/aself/synth_make.py
"""
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h" / "x-aself"
OUT.mkdir(parents=True, exist_ok=True)
NAVY = (3, 22, 39)


def rect(cx, cy, w, h, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]


def shapes():
    circ = [(20 + 15 * math.cos(math.radians(t / 2)), 22 + 15 * math.sin(math.radians(t / 2))) for t in range(720)]
    return {"circle": dict(kind="circle", centre=[20, 22], r=15, pts=circ),
            "rect0": dict(kind="rect", pts=rect(62, 22, 30, 20, 0)),
            "rect45": dict(kind="rect", pts=rect(22, 64, 30, 20, 45)),
            "rect20": dict(kind="rect", pts=rect(64, 62, 30, 20, 20))}      # 2 x 2 layout: three shapes in a row read as a line of text to Digitizer


def main():
    sh = shapes()
    allp = np.vstack([np.array(s["pts"]) for s in sh.values()])
    x0, y0 = allp.min(axis=0)
    x1, y1 = allp.max(axis=0)
    W, H = x1 + 5, y1 + 5
    paths = "\n".join('<path fill="#%02x%02x%02x" d="M%sZ"/>' % (*NAVY, " L".join("%.4f,%.4f" % p for p in s["pts"])) for s in sh.values())
    (OUT / "synth.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">\n%s\n</svg>\n'
                                   % (W, H, W, H, paths))
    k, ss = 12, 4                                        # 12 px per mm, 4 x supersampled
    big = np.full((int(round(H * k * ss)), int(round(W * k * ss)), 3), 255, np.uint8)
    for s in sh.values():
        cv2.fillPoly(big, [np.round(np.array(s["pts"]) * k * ss * 16).astype(np.int32)], NAVY, shift=4)
    small = cv2.resize(big, (big.shape[1] // ss, big.shape[0] // ss), interpolation=cv2.INTER_AREA)
    Image.fromarray(small).save(OUT / "synth.png")
    (OUT / "synth_shapes.json").write_text(json.dumps(dict(shapes=sh, ink_box=[float(x0), float(y0), float(x1), float(y1)],
                                                           canvas_mm=[float(W), float(H)], png_px_per_mm=k)))
    print("ink box %.2f x %.2f mm; png %s" % (x1 - x0, y1 - y0, small.shape))


if __name__ == "__main__":
    main()
