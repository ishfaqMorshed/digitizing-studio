#!/usr/bin/env python3
"""Where does the bull's outer red band go inside Digitizer? Follows the flat picture of Studio's
vector master through Digitizer's stages and prints the red shapes after each one (read-only import)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
from digitizer import lettering, pipeline, prep, shapes, stitches  # noqa: E402

img = ROOT / "out" / "h2h" / "x-product" / "hybrid" / "bull_flat.png"
rgb, transparent = prep.load(img)
rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm_per_px = 67.0 / ink_w
w_mm, h_mm = rgb.shape[1] * mm_per_px, rgb.shape[0] * mm_per_px
work, tmask = prep.resample(rgb, transparent, w_mm, h_mm)
labels, palette, background = prep.quantize(work, tmask, max_colors=8)
print("palette", ["#%02x%02x%02x" % tuple(int(v) for v in c) for c in palette], "background", background)
red = int(np.argmax([c[0] - c[1] for c in palette.astype(int)]))
print("red label", red, "pixels", int((labels == red).sum()), "= %.0f mm2" % ((labels == red).sum() / 100.0))
smooth = min(0.8, max(0.2, 0.9 * mm_per_px))
regions, dropped = shapes.trace(labels, len(palette), background, smooth, mm_per_px)


def show(tag, regs):
    rs = [r for r in regs if r.color == red]
    print("%-28s red shapes: %d  %s" % (tag, len(rs), sorted(((round(r.poly.area, 1), round(getattr(r, "width", 0) or 0, 2), getattr(r, "kind", "?"), len(r.poly.interiors)) for r in rs), reverse=True)[:8]))


show("after trace (area,width,kind,holes)", regions)
shapes.classify(regions)
show("after classify", regions)
regions, halos = shapes.drop_halos(regions)
show("after drop_halos (%d removed)" % halos, regions)
regions, inner = shapes.keep_enclosed_background(regions, background, "auto")
show("after enclosed background", regions)
s = stitches.Settings.build("pique", False)
lettering.unify(regions, s)
show("after lettering.unify", regions)
regions = shapes.satinize(regions)
show("after satinize", regions)
ring = max((r for r in regions if r.color == red and r.poly.interiors), key=lambda r: r.poly.length, default=None)
if ring is not None:
    print("ring shape: area %.1f mm2, outline length %.0f mm, width %.2f mm, kind %s" % (ring.poly.area, ring.poly.length, ring.width, ring.kind))
    paths = stitches.region_paths(ring, s)
    n = sum(len(p) for _k, p in paths)
    print("   stitches made for it: %d in %d paths (%s)" % (n, len(paths), sorted({k for k, _p in paths})))
