"""Fast check of the colour model alone: label map -> flat colours, scored like paint_bench scores colour
(no stitches involved). Usage: proxy.py [case] [tag]"""
import sys, json, time
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, '.')
sys.path.insert(0, 'engines/paint-colour')
import paint_bench as pb
import digitize as dg

name = sys.argv[1] if len(sys.argv) > 1 else 'muuu_127'
tag = sys.argv[2] if len(sys.argv) > 2 else 'a'
case = [c for c in json.load(open('bench_ref/cases_paint.json')) if c['name'] == name][0]
t = time.time()
lab, pal = dg.paint_separate(case['image'], case['args'].get('width_mm'), case['args'].get('height_mm'))
secs = time.time() - t
rgb, design = pb.target(case)
pad = int(pb.PAD * pb.PPM) - int(round(1.0 * dg.PPM))
sim = np.empty(rgb.shape, np.uint8); sim[:] = pb.FABRIC
h, w = lab.shape
full = np.full(design.shape, -1, np.int32)
hh, ww = min(h, design.shape[0] - pad), min(w, design.shape[1] - pad)
full[pad:pad + hh, pad:pad + ww] = lab[:hh, :ww]
pal8 = np.clip(np.round(pal), 0, 255).astype(np.uint8)
sim[full >= 0] = pal8[full[full >= 0]]
s = pb.VIEW * pb.PPM
dE = np.linalg.norm(pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), s)) - pb.to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
cen = pb.art_colours(case, rgb, design)
sharp = pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.15 * pb.PPM))
lab_of = np.argmin(((sharp[design][:, None, :] - cen[None]) ** 2).sum(axis=2), axis=1)
share = np.bincount(lab_of, minlength=len(cen)) / len(lab_of)
err = np.array([dE[design][lab_of == k].mean() if (lab_of == k).any() else 0.0 for k in range(len(cen))])
chroma = np.hypot(cen[:, 1], cen[:, 2])
main = share >= 0.02
accent = (share >= 0.0015) & (share < 0.02) & (chroma >= 20)
acc_px = np.isin(lab_of, np.nonzero(accent)[0])
ncomp, small = 0, 0
for k in range(len(pal)):
    cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
    ncomp += n
    small += int((np.bincount(cc.ravel())[1:] < 4 * dg.PPM ** 2).sum())
print('%s/%s: colour_err %.2f wrong_pct %.2f main_lost %d accent_kept %.1f | threads %d shapes %d (under 4 mm2: %d) bare %.2f | %.1f s' % (
    name, tag, dE[design].mean(), 100 * (dE[design] > pb.WRONG).mean(), int((main & (err > pb.LOST)).sum()),
    100 * (dE[design][acc_px] <= pb.LOST).mean() if acc_px.any() else 100, len(pal), ncomp, small,
    100 * (design & (full < 0)).sum() / design.sum(), secs))
area = np.bincount(lab[lab >= 0], minlength=len(pal)) / dg.PPM ** 2
for k in np.argsort(-area):
    L = dg.paint_lab(pal[k])
    print('   #%02x%02x%02x  %7.1f mm2  %4.1f %%   L %.0f a %.0f b %.0f' % (*pal8[k], area[k], 100 * area[k] / area.sum(), *L))
both = np.hstack([rgb, sim])
Image.fromarray(both).resize((both.shape[1] // 2, both.shape[0] // 2), Image.LANCZOS).save('diag/paint/paint-colour/proxy_%s_%s.png' % (name, tag))
ys, xs = np.nonzero(design)
for cname, (fx0, fy0, fx1, fy1) in case.get('crops', {}).items():
    if cname not in ('cow_head', 'dog_head', 'title_left', 'head', 'left'):
        continue
    bb = (int(xs.min() + fx0 * np.ptp(xs)), int(ys.min() + fy0 * np.ptp(ys)), int(xs.min() + fx1 * np.ptp(xs)), int(ys.min() + fy1 * np.ptp(ys)))
    a, b = rgb[bb[1]:bb[3], bb[0]:bb[2]], sim[bb[1]:bb[3], bb[0]:bb[2]]
    Image.fromarray(np.vstack([a, b])).save('diag/paint/paint-colour/proxy_%s_%s__%s.png' % (name, tag, cname))
np.save('diag/paint/paint-colour/proxy_%s_%s_lab.npy' % (name, tag), lab)
