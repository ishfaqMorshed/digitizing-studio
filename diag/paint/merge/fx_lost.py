#!/usr/bin/env python3
"""Fix step: how much ink does paint_simplify lose? For each order: the design's area, and the area where the thread
per pixel (after the edge-keeping smoothing) is far (PAINT_NEAR_TONE) from the simplified map's thread, outside tone
fields: in all, and in stretches at least 0.5 / 1 / 3 mm long (half their outline).

    python diag/paint/merge/fx_lost.py <engine dir> name:image:width:height [...]"""
import importlib.util
import sys
from pathlib import Path
import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("digitize_fx", ROOT / sys.argv[1] / "digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
ED = "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer"
for job in sys.argv[2:]:
    name, img, W, H = job.split(":")
    img = img.replace("@ED", ED)
    img = img if img.startswith("/") else str(ROOT / img)
    try:
        lab, pal, drawn = p.paint_colours(img, float(W) or None, float(H) or None)[:3]
    except SystemExit as e:
        print(name, "SystemExit", e)
        continue
    simp = p.paint_simplify(lab, pal, drawn)
    plab = p.paint_lab(pal)
    design = lab != p.BG
    tex = p.paint_texture(drawn)
    area = np.bincount(lab[design], minlength=len(pal)) / p.PPM ** 2
    fields = np.zeros(lab.shape, bool)
    for ramp in p.paint_ramps(lab, plab, area):
        fields |= p.paint_field(lab, ramp, tex, design)
    far = np.linalg.norm(plab[:, None] - plab[None], axis=2) > p.PAINT_NEAR_TONE
    lost = np.zeros(lab.shape, bool)
    lost[design] = far[lab[design], simp[design]]
    lost &= ~fields
    cc, m = ndi.label(lost, structure=np.ones((3, 3)))
    rim = lost & ~(cv2.erode(lost.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    length = np.bincount(cc[rim], minlength=m + 1) / 2.0 / p.PPM
    size = np.bincount(cc.ravel(), minlength=m + 1) / p.PPM ** 2
    size[0] = 0
    D = design.sum() / p.PPM ** 2
    out_f = (design & ~fields).sum() / p.PPM ** 2
    row = [size[length >= t].sum() for t in (0, 0.5, 1.0, 3.0)]
    print("%-14s design %6.0f mm2, outside fields %6.0f, texture outside fields %5.1f %% | far-lost mm2: all %6.1f (%.2f %% of outside)  >=0.5mm %6.1f  >=1mm %6.1f (%.2f %%)  >=3mm %6.1f | threads %d" % (
        name, D, out_f, 100.0 * (tex & design & ~fields).sum() / max(1, (design & ~fields).sum()), row[0], 100 * row[0] / max(out_f, 1), row[1], row[2], 100 * row[2] / max(out_f, 1), row[3], len(pal)), flush=True)
