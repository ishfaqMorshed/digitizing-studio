import sys, json
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg
case = [c for c in json.load(open('bench_ref/cases_paint.json')) if c['name'] == 'muuu_127'][0]
PPM = dg.PPM
rgb, design = dg.paint_load(case['image'], 127, 127)
w = design.astype(np.float32)
blur = lambda mm: dg.paint_lab(cv2.GaussianBlur(rgb * w[..., None], (0, 0), mm * PPM) / np.maximum(cv2.GaussianBlur(w, (0, 0), mm * PPM), 1e-3)[..., None])[design]
px = blur(dg.PAINT_VIEW)
step = max(1, len(px) // 150000)
cen = dg.paint_palette(px[::step], step / PPM ** 2)
seen = np.full(design.shape, -1, np.int32); seen[design] = dg.paint_nearest(px, cen)
voted = dg.paint_vote(seen, len(cen), design, dg.PAINT_MODE * PPM)
ink = np.full(design.shape, -1, np.int32); ink[design] = dg.paint_nearest(blur(dg.PAINT_INK), cen)
keep = dg.paint_structure(ink, len(cen))
d, idx = ndi.distance_transform_edt(~keep, return_indices=True)
near = design & (d <= dg.PAINT_INK_WIDTH / 2 * PPM)
lab = voted.copy(); lab[near] = ink[idx[0], idx[1]][near]
hexs = ['#%02x%02x%02x' % tuple(int(v) for v in np.clip(np.round(dg.paint_rgb(c)), 0, 255)) for c in cen]
print(hexs)
ys, xs = np.nonzero(design)
# title region: top 30 % of the design
ylim = ys.min() + 0.3 * np.ptp(ys)
for k in range(len(cen)):
    cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
    size = np.bincount(cc.ravel(), minlength=n + 1)
    boxes = ndi.find_objects(cc)
    for i in range(1, n + 1):
        sl = boxes[i - 1]
        if sl[0].stop > ylim or size[i] < 2 * PPM ** 2:
            continue
        sl = tuple(slice(max(0, s.start - 2), s.stop + 2) for s in sl)
        m = cc[sl] == i
        ring = ndi.binary_dilation(m, structure=np.ones((3, 3)), iterations=2) & ~m
        nb_all = lab[sl][ring]
        nb = lab[sl][ring & near[sl]]; nb = nb[nb != k]
        cnt = np.bincount(nb, minlength=len(cen))
        a, b = (int(v) for v in np.argsort(-cnt)[:2])
        c, A, B = cen[k].astype(float), cen[a].astype(float), cen[b if cnt[b] else a].astype(float)
        t = float(np.clip(np.dot(c - A, B - A) / max(float(np.dot(B - A, B - A)), 1e-9), 0.0, 1.0))
        if size[i] < 60 * PPM ** 2 and hexs[k] not in ('#35bfba', '#efa22b', '#dedbcd', '#39342f'):
            print('%s %6.1f mm2 at x %4.0f y %4.0f mm  ring %d drawn-other %d (%.2f) bg %.2f  top %s %s  line-dist %.1f  dA %.1f' % (
                hexs[k], size[i] / PPM ** 2, sl[1].start / PPM, sl[0].start / PPM, ring.sum(), nb.size, nb.size / ring.sum(),
                (nb_all < 0).mean(), hexs[a], hexs[b], np.linalg.norm(c - (A + t * (B - A))), np.linalg.norm(c - A)))
