#!/usr/bin/env python3
"""Hybrid experiment, step A (Studio's Python): Studio's stage 1 result (the vector master it wrote
for each head-to-head case, out/h2h/ours/<case>_vector.svg) painted as a flat-colour picture with a
transparent background, using Studio's own SVG reader. This picture is then given to Digitizer's
engine unchanged (step B), to see what Digitizer stitches when the colours and shapes come from Studio.

    .venv/bin/python diag/h2h/product/hybrid_flat.py bull saints frog fqs
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import digitize as d  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product" / "hybrid"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    info = {}
    for case in common.cases(",".join(sys.argv[1:]), "ours"):
        name = case["name"]
        svg = ROOT / "out" / "h2h" / "ours" / (name + "_vector.svg")
        warnings = set()
        lab, pal, (w_mm, h_mm) = d.read_svg(svg, case.get("width_mm"), case.get("height_mm"), warnings)
        rgba = np.zeros(lab.shape + (4,), np.uint8)
        used = []
        for i, c in enumerate(pal):
            m = lab == i
            if m.any():
                rgba[m] = tuple(c) + (255,)
                used.append("#%02x%02x%02x" % tuple(c))
        Image.fromarray(rgba, "RGBA").save(OUT / (name + "_flat.png"))
        info[name] = dict(colours=used, size_mm=[round(w_mm, 1), round(h_mm, 1)], px=list(lab.shape[::-1]))
        print(name, info[name], flush=True)
    old = json.loads((OUT / "flat_info.json").read_text()) if (OUT / "flat_info.json").exists() else {}
    old.update(info)
    (OUT / "flat_info.json").write_text(json.dumps(old, indent=1))


if __name__ == "__main__":
    main()
