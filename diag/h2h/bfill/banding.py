#!/usr/bin/env python3
"""Texture evenness of a rendered fill: brightness is blurred over 0.5 mm (single threads disappear, stripes
and patches stay) and its variation inside the shape is reported, in % of the mean brightness.

    .venv/bin/python diag/h2h/bfill/banding.py <render dir with box.json>      (lab renders: square and disc interiors)
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from shapely import wkt
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT / "out/h2h/x-bfill/lab"


def main():
    d = Path(sys.argv[1])
    box = json.loads((d / "box.json").read_text())
    k = box["k"]
    shp = {n: wkt.loads(v) for n, v in json.loads((LAB / "shapes.json").read_text()).items()}
    res = {}
    for png in sorted(d.glob("*.png")):
        g = np.asarray(Image.open(png).convert("L")).astype(np.float32)
        row = {}
        for name in ("square", "disc", "diamond"):
            inner = shp[name].buffer(-2.5)
            m = np.zeros(g.shape, np.uint8)
            cv2.fillPoly(m, [np.round((np.array(inner.exterior.coords) - (box["x0"], box["y0"])) * k).astype(np.int32)], 1)
            m = m.astype(bool)
            row[name] = {}
            for sig in (0.5, 1.0):
                b = cv2.GaussianBlur(g, (0, 0), sig * k)
                v = b[m]
                row[name]["blur_%.1fmm" % sig] = round(100 * float(v.std() / v.mean()), 2)
        res[png.stem] = row
        print("%-22s " % png.stem + "  ".join("%s: %5.2f %% (0.5 mm blur)  %5.2f %% (1 mm blur)" % (n, r["blur_0.5mm"], r["blur_1.0mm"]) for n, r in row.items()))
    (d / "banding.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
