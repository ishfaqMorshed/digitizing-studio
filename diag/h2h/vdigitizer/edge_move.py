#!/usr/bin/env python3
"""vdigitizer: does a variant move the stitched edge? Thread-on-top maps of baseline and variant in ONE frame (the baseline's
scale and shift), painted with the harness's paint().  .venv/bin/python diag/h2h/vdigitizer/edge_move.py <variant> case1,case2
Prints: stitched area, area the variant no longer covers / newly covers, and how far the lost strip reaches in from the baseline edge."""
import json, sys
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common
MY = common.OUT / "x-vdigitizer"
import numpy as np
from scipy import ndimage as ndi
import score as S

var = sys.argv[1]
for case in common.cases(sys.argv[2]):
    n = case["name"]
    fr = json.loads((MY / "frames" / (n + ".json")).read_text())["sides"]["base"]
    rgb, ink, foot, fabric = S.target(case)
    cov = {}
    for side in ("base", var):
        seq = [c for c in json.loads((MY / side / (n + "_stitches.json")).read_text())["colours"] if c["blocks"]]
        cov[side] = S.paint(ink.shape, seq, fr["scale"], np.array(fr["shift"])) >= 0
    b, v = cov["base"], cov[var]
    lost, gain = b & ~v, v & ~b
    depth = ndi.distance_transform_edt(b) / S.PPM
    d = depth[lost]
    px = S.PPM ** 2
    # edge retreat: mean distance from the baseline outline to the variant outline, over the baseline's outer edge
    edge_b = b & ~ndi.binary_erosion(b)
    to_v = ndi.distance_transform_edt(~v) / S.PPM
    print("%-12s stitched %7.1f mm2 | no longer covered %6.2f mm2 (%.2f %%) | newly covered %5.2f mm2 | lost strip reaches in: median %.2f mm, 95 %% within %.2f mm | "
          "baseline edge points now bare by more than 0.2 mm: %.1f %%" % (n, b.sum() / px, lost.sum() / px, 100.0 * lost.sum() / b.sum(), gain.sum() / px,
          float(np.median(d)) if d.size else 0, float(np.percentile(d, 95)) if d.size else 0, 100.0 * float((to_v[edge_b] > 0.2).mean())))
