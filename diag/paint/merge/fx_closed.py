#!/usr/bin/env python3
"""Fix step: what paint_simplify notes about line work it could not put back (seen['closed']), per order.
    fx_closed.py <engine dir> name:image:width:height [...]"""
import importlib.util
import sys
from pathlib import Path
import numpy as np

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
    seen = {}
    simp = p.paint_simplify(lab, pal, drawn, seen)
    D = (lab != p.BG).sum() / p.PPM ** 2
    print("%-14s design %6.0f mm2 | %s" % (name, D, {k: (v if not isinstance(v, tuple) else tuple(round(float(x), 2) for x in v)) for k, v in seen.items()}), flush=True)
