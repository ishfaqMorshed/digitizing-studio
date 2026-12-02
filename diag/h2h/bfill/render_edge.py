#!/usr/bin/env python3
"""Edge evenness of a thread RENDER (what the eye is shown), measured with h2h/score.py's own wobble():
dark thread on white cloth -> mask -> mean distance between the drawn edge and the same edge smoothed by 0.25 mm.

    .venv/bin/python diag/h2h/bfill/render_edge.py <dir with PNGs + box.json>
Also re-scores the same idea on the stitch data with a thread-width ruler (see thread_ruler in lab_ruler.py).
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import score as S


def measure(png, k):
    g = np.asarray(Image.open(png).convert("L")).astype(np.float32)
    mask = g < 150                                      # thread (dark) against white cloth
    old = S.PPM
    S.PPM = int(round(k))
    try:
        T = np.where(mask, 0, -1)
        w = S.wobble(T, 1, mask)
    finally:
        S.PPM = old
    return w


def main():
    d = Path(sys.argv[1])
    box = json.loads((d / "box.json").read_text())
    res = {}
    for png in sorted(d.glob("*.png")):
        w = measure(png, box["k"])
        res[png.stem] = w
        print("%-28s drawn-edge wobble %.4f mm  p95 %.3f  extra edge length %5.2f %%  pinholes/cm2 %.2f" % (
            png.stem, w.get("edge_wobble_mm", -1), w.get("edge_wobble_p95_mm", -1), w.get("edge_rough2_pct", -1), w.get("pinholes_per_cm2", -1)))
    (d / "render_edge.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
