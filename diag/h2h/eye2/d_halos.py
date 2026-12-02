#!/usr/bin/env python3
"""Which shapes does the Digitizer throw away before stitching (specks, 'halos', satinize slivers), per case?
Read-only import; follows pipeline.analyse step by step."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import prep, shapes

for name in sys.argv[1:]:
    case = common.cases(name)[0]
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm_per_px = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    src_h, src_w = rgb.shape[:2]
    work, tmask = prep.resample(rgb, transparent, src_w * mm_per_px, src_h * mm_per_px)
    labels, palette, background = prep.quantize(work, tmask, max_colors=8)
    labels, simplified = prep.absorb_islands(labels, len(palette), keep=background)
    smooth = min(0.8, max(0.2, 0.9 * mm_per_px))
    regions, dropped = shapes.trace(labels, len(palette), background, smooth, mm_per_px)
    shapes.classify(regions)
    kept, halos = shapes.drop_halos(regions)
    pal = [tuple(int(v) for v in p) for p in palette]
    print("== %s: palette %s background %s | %d regions traced, %d specks under %.1f mm2 dropped, %d removed as halos" % (
        name, pal, background, len(regions), dropped, shapes.MIN_AREA_MM2, halos))
    for r in regions:
        if all(r is not k for k in kept):
            b = r.poly.bounds
            # which colour does it hug most?
            hug = r.poly.buffer(0.35)
            best = max(((hug.intersection(o.poly).area, o.color) for o in regions if o is not r and o.color != r.color), default=(0, None))
            print("   HALO-REMOVED: colour %s %s, area %.2f mm2, width %.2f mm, box x %.1f..%.1f y %.1f..%.1f (%.1f x %.1f mm), hugging colour %s %s" % (
                r.color, pal[r.color], r.poly.area, r.width, b[0], b[2], b[1], b[3], b[2] - b[0], b[3] - b[1], best[1], pal[best[1]] if best[1] is not None else None))
    kept2, inner = shapes.keep_enclosed_background(kept, background, "auto")
    lost_bg = [r for r in kept if r.color == background and all(r is not k for k in kept2)]
    print("   enclosed background areas: %d stitched as thread, %d left as fabric" % (inner, len(lost_bg)))
    after = shapes.satinize(list(kept2))
    gone = [r for r in kept2 if all(o is not r for o in after) and sum(o.poly.intersection(r.poly).area for o in after if o.color == r.color and o.poly.intersects(r.poly)) < 0.5 * r.poly.area]
    for r in gone:
        b = r.poly.bounds
        print("   SATINIZE-DROPPED: colour %s, kind %s, area %.1f mm2, width %.2f mm, box %.1f x %.1f mm" % (pal[r.color], r.kind, r.poly.area, r.width, b[2] - b[0], b[3] - b[1]))
