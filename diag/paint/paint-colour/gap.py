"""Where does the stitched result differ from the colour map? gap.py <trial out dir> [case]"""
import sys, json
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, '.')
import paint_bench as pb
out, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'muuu_127')
from pathlib import Path
out = Path(out)
case = [c for c in json.load(open('bench_ref/cases_paint.json')) if c['name'] == name][0]
rgb, design = pb.target(case)
data = json.loads((out / (name + '_stitches.json')).read_text())
seq = [c for c in data['colours'] if c['blocks']]
shift, iou = pb.register(design, seq)
top = pb.paint(design.shape, seq, shift)
threads = np.array([c['rgb'] for c in seq], np.uint8)
sim = np.empty(rgb.shape, np.uint8); sim[:] = pb.FABRIC
sim[top >= 0] = threads[top[top >= 0]]
s = pb.VIEW * pb.PPM
dE = np.linalg.norm(pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), s)) - pb.to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
n = design.sum()
bare = design & (top < 0)
print('colour_err %.2f  bare %.2f %%' % (dE[design].mean(), 100 * bare.sum() / n))
# error budget: pixels within 0.5 mm of bare pixels vs the rest
nearbare = ndi.binary_dilation(bare, iterations=int(0.5 * pb.PPM)) & design
print('  error from pixels within 0.5 mm of bare fabric: %.2f (%.1f %% of the design, mean dE %.1f)' % (
    dE[nearbare].sum() / n, 100 * nearbare.sum() / n, dE[nearbare].mean()))
print('  error from the rest: %.2f (mean dE %.1f)' % (dE[design & ~nearbare].sum() / n, dE[design & ~nearbare].mean()))
# if bare were filled with the artwork's own colour (best case of covering it)
sim2 = sim.copy(); sim2[bare] = rgb[bare]
dE2 = np.linalg.norm(pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), s)) - pb.to_lab(cv2.GaussianBlur(sim2, (0, 0), s)), axis=2)
print('  colour_err if every bare pixel were covered in the right colour: %.2f' % dE2[design].mean())
# bare by the size of the bare patch and by distance from the silhouette edge
edge = ndi.distance_transform_edt(design) / pb.PPM
for lo, hi in ((0, 0.3), (0.3, 0.6), (0.6, 1.0), (1.0, 99)):
    m = bare & (edge > lo) & (edge <= hi)
    print('  bare %.1f-%.1f mm inside the silhouette: %.2f %%' % (lo, hi, 100 * m.sum() / n))
# thin parts of the design itself (silhouette narrower than 0.8 mm)
thin = design & ~cv2.morphologyEx(design.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))).astype(bool)
print('  design narrower than 0.8 mm: %.2f %% of the design, of which bare %.2f %% of the design' % (100 * thin.sum() / n, 100 * (thin & bare).sum() / n))
vis = sim.copy(); vis[bare] = (255, 0, 255)
Image.fromarray(vis).resize((vis.shape[1] // 2, vis.shape[0] // 2), Image.LANCZOS).save(str(out / (name + '_bare.png')))
