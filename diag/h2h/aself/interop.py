#!/usr/bin/env python3
"""Can Digitizer's stitch generators run on Studio's own shapes? Studio's stage-2 outlines (shapely polygons in mm,
written as WKT by Studio's Python) are handed to Digitizer's classify -> region_paths -> sequence_items, unchanged.
Run with the Embroidery Digitizer's Python; writes out/h2h/x-aself/variants/interop/fqs_stitches.json."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
from shapely import wkt
from digitizer import shapes, stitches, pipeline, lettering
src = json.loads((ROOT / "out/h2h/x-aself/interop_fqs_shapes.json").read_text())
cols = []
regs = []
for o in src:
    if o["rgb"] not in cols:
        cols.append(o["rgb"])
    p = wkt.loads(o["wkt"])
    if p.area < shapes.MIN_AREA_MM2:
        continue
    regs.append(shapes.Region(color=cols.index(o["rgb"]), poly=p))
shapes.classify(regs)
s = stitches.Settings.build("twill")
for r in regs:
    if r.kind == "fill":
        r.angle = 45.0
text = lettering.unify(regs, s)
items = []
for ci, rgb in enumerate(cols):
    for r in sorted((r for r in regs if r.color == ci), key=lambda r: r.poly.bounds[0]):
        items.append((r, rgb, "flat", [(k, stitches.clean(p, s.min_stitch)) for k, p in stitches.region_paths(r, s)]))
blocks, kinds, marks = pipeline.sequence_items(items)
out = ROOT / "out/h2h/x-aself/variants/interop"
out.mkdir(parents=True, exist_ok=True)
plan = dict(colours=[dict(rgb=[int(v) for v in rgb], name="", blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]) for rgb, sews in blocks])
(out / "fqs_stitches.json").write_text(json.dumps(plan))
n = sum(len(sw) for _, sews in blocks for sw in sews)
print("regions %d (kinds %s), text lines %d, stitches %d, runs %d" % (len(regs), sorted({r.kind for r in regs}), len(text), n, sum(len(sews) for _, sews in blocks)))
