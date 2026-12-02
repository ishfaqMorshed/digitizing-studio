"""Dump the stages of paint_separate for a crop: seen-colour map, ink map, drawn mask, final."""
import sys, json
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg
name = sys.argv[1] if len(sys.argv) > 1 else 'muuu_127'
crop = [float(v) for v in sys.argv[2].split(',')] if len(sys.argv) > 2 else [0.0, 0.0, 0.52, 0.3]
case = [c for c in json.load(open('bench_ref/cases_paint.json')) if c['name'] == name][0]
PPM = dg.PPM
rgb, design = dg.paint_load(case['image'], case['args'].get('width_mm'), case['args'].get('height_mm'))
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
g = dg.paint_grain(lab, near, cen, design)
final = dg.paint_specks(g, cen, design)
pal = np.vstack([[221, 221, 221], np.clip(np.round(dg.paint_rgb(cen)), 0, 255)]).astype(np.uint8)
ys, xs = np.nonzero(design)
bb = (int(xs.min() + crop[0] * np.ptp(xs)), int(ys.min() + crop[1] * np.ptp(ys)), int(xs.min() + crop[2] * np.ptp(xs)), int(ys.min() + crop[3] * np.ptp(ys)))
cut = lambda a: a[bb[1]:bb[3], bb[0]:bb[2]]
art = np.clip(rgb, 0, 255).astype(np.uint8).copy(); art[~design] = 221
dm = pal[lab + 1].copy(); dm[~near & design] = (255, 0, 255)
tiles = [cut(art), cut(pal[voted + 1]), cut(pal[ink + 1]), cut(dm), cut(pal[g + 1]), cut(pal[final + 1])]
rows = [np.hstack(tiles[:3]), np.hstack(tiles[3:])]
Image.fromarray(np.vstack(rows)).save('diag/paint/paint-colour/stages_%s.png' % name)
print('saved; tiles: artwork | seen+vote | ink  //  drawn (magenta = texture) | after grain | final', np.vstack(rows).shape)
print('drawn share of design %.3f' % (near.sum() / design.sum()))
