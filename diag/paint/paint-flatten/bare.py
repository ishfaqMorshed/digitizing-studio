"""Where is the design left bare, and which passes hold the blocks?  python bare.py [case]"""
import json, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
name = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
case = [c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text()) if c["name"] == name][0]
out = ROOT / "out/paint/paint-flatten"
rgb, design = pb.target(case)
data = json.loads((out / (name + "_stitches.json")).read_text())
seq = [c for c in data["colours"] if c["blocks"]]
shift, iou = pb.register(design, seq)
top = pb.paint(design.shape, seq, shift)
bare = design & (top < 0)
lbl, n = ndi.label(bare)
area = ndi.sum(bare, lbl, range(1, n + 1)) / pb.PPM ** 2
dt = ndi.distance_transform_edt(design) / pb.PPM
depth = ndi.maximum(dt, lbl, range(1, n + 1))
print("bare %.2f%% of design in %d patches; total %.1f mm2" % (100 * bare.sum() / design.sum(), n, area.sum()))
print("  patches at the rim (never deeper than 0.5 mm inside the design): %.1f mm2;  inside: %.1f mm2" % (area[depth <= 0.5].sum(), area[depth > 0.5].sum()))
big = np.argsort(-area)[:8]
for i in big:
    sl = ndi.find_objects(lbl)[i]
    print("  %.1f mm2 at x %.0f-%.0f y %.0f-%.0f mm, depth %.1f" % (area[i], sl[1].start / 16, sl[1].stop / 16, sl[0].start / 16, sl[0].stop / 16, depth[i]))
for c in seq:
    sizes = [len(b) for b in c["blocks"]]
    print("%-10s #%02x%02x%02x blocks %3d tiny %3d stitches %5d" % ((c["name"],) + tuple(c["rgb"]) + (len(sizes), sum(1 for s in sizes if s <= 12), sum(sizes))))
