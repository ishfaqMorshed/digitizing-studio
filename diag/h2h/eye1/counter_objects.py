#!/usr/bin/env python3
"""eye1: which Embroidery Digitizer objects lie on the counters of the B (BOOK) and the A (SAINTS) of 'saints',
and how many stitches each got (read-only import).  nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/counter_objects.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from shapely.geometry import box  # noqa: E402
from digitizer import prep, project, threads  # noqa: E402
from digitizer.pipeline import analyse  # noqa: E402

case = common.cases("saints")[0]
img = common.image_path(case)
rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
mm = min(case["width_mm"] / ink_w, case["height_mm"] / ink_h)
an = analyse(img, "left-chest", "tajima", "fleece", ink_w * mm, 8)
frame = json.loads((common.OUT / "frames" / "saints.json").read_text())
sc, (sx, sy) = frame["sides"]["theirs"]["scale"], frame["sides"]["theirs"]["shift"]
x0, y0, x1, y1 = frame["ink_box_mm"]


def to_plan(bx):            # scoring-frame mm -> the Digitizer's own mm
    return box((bx[0] - sx) / sc, (bx[1] - sy) / sc, (bx[2] - sx) / sc, (bx[3] - sy) / sc)


def crop_box(crop, sub):
    cx0, cy0 = x0 + crop[0] * (x1 - x0), y0 + crop[1] * (y1 - y0)
    return (cx0 + sub[0], cy0 + sub[1], cx0 + sub[2], cy0 + sub[3])


spots = {"B upper counter": crop_box((0.555, 0.28, 0.665, 0.44), (2.7, 1.2, 4.4, 4.2)),
         "B lower counter": crop_box((0.555, 0.28, 0.665, 0.44), (2.7, 5.4, 4.8, 9.2)),
         "A counter": crop_box((0.30, 0.47, 0.42, 0.60), (2.4, 1.2, 4.9, 5.6))}
pal = {c: "#%02x%02x%02x" % tuple(int(v) for v in an.palette[c]) for c in an.order}
print("regions after analyse:", len(an.regions))
for name, bx in spots.items():
    b = to_plan(bx)
    print(name, "box in Digitizer mm: %.1f..%.1f x %.1f..%.1f (%.1f mm2)" % (b.bounds[0], b.bounds[2], b.bounds[1], b.bounds[3], b.area))
    for r in an.regions:
        a = r.poly.intersection(b).area
        if a > 0.15:
            print("    region colour %s kind %-5s area %7.1f mm2 widest %.2f mm  covers %.1f mm2 of the box  notes %s" % (
                pal[r.color], r.kind, r.poly.area, r.width, a, r.notes[:2]))
