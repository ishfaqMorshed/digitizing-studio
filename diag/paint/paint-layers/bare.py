"""Scratch: where is the design left bare, and where is the colour visibly wrong (bench recipe)? Saves a map."""
import sys, json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
name = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
out = ROOT / (sys.argv[2] if len(sys.argv) > 2 else "out/paint/paint-layers")
case = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text())}[name]
rgb, design = pb.target(case)
data = json.loads((out / (name + "_stitches.json")).read_text())
seq = [c for c in data["colours"] if c["blocks"]]
shift, iou = pb.register(design, seq)
top = pb.paint(design.shape, seq, shift)
bare = design & (top < 0)
n = design.sum()
print("bare %.2f%%" % (100 * bare.sum() / n))
# split the bare area by how far it is from the design edge and by the size of its pieces
edge = ndi.distance_transform_edt(design) / pb.PPM
print("  within 0.3 mm of the design edge: %.2f%%   deeper: %.2f%%" % (100 * (bare & (edge <= 0.3)).sum() / n, 100 * (bare & (edge > 0.3)).sum() / n))
cc, m = ndi.label(bare)
sizes = np.bincount(cc.ravel())[1:] / pb.PPM ** 2
print("  bare pieces: %d; area in pieces > 1 mm2: %.2f%% (%d pieces), > 0.25: %.2f%%" % (m, 100 * sizes[sizes > 1].sum() * pb.PPM ** 2 / n, (sizes > 1).sum(), 100 * sizes[sizes > 0.25].sum() * pb.PPM ** 2 / n))
# design components that are entirely bare (dropped pieces)
dc, dm = ndi.label(design)
tot = np.bincount(dc.ravel()); b = np.bincount(dc[bare], minlength=len(tot))
lost = [(tot[i] / pb.PPM ** 2) for i in range(1, dm + 1) if b[i] > 0.6 * tot[i]]
print("  free-standing design pieces left mostly bare: %d, %.2f%% of the design; sizes mm2: %s" % (len(lost), 100 * sum(lost) * pb.PPM ** 2 / n, sorted(round(v, 1) for v in lost)[-12:]))
vis = (0.5 * rgb + 0.5 * 255).astype(np.uint8)
vis[bare] = (255, 0, 0)
Image.fromarray(vis).resize((vis.shape[1] // 2, vis.shape[0] // 2), Image.LANCZOS).save(ROOT / "diag/paint/paint-layers/bare.png")
