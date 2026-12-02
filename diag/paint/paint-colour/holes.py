"""Which shapes of the colour map end up without thread? holes.py <trial out dir> [case]"""
import sys, json
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg
out, name = Path(sys.argv[1]), (sys.argv[2] if len(sys.argv) > 2 else 'muuu_127')
case = [c for c in json.load(open('bench_ref/cases_paint.json')) if c['name'] == name][0]
lab, pal, _ = dg.read_svg(out / (name + '_vector.svg'), case['args'].get('width_mm'), case['args'].get('height_mm'), set())
data = json.loads((out / (name + '_stitches.json')).read_text())
PPM = dg.PPM
cov = np.zeros(lab.shape, np.uint8)
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
for c in data['colours']:
    layer = np.zeros(lab.shape, np.uint8)
    for b in c['blocks']:
        cv2.polylines(layer, [np.round(np.array(b) * PPM).astype(np.int32)], False, 1, thickness=2)
    cov |= cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker)
design = lab != dg.BG
bare = design & (cov == 0)
print('bare %.2f %% of the vector design' % (100 * bare.sum() / design.sum()))
# per label shape: share of the shape that is bare
rows = []
for k in range(len(pal)):
    cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
    if not n:
        continue
    size = np.bincount(cc.ravel(), minlength=n + 1)
    b = np.bincount(cc[bare], minlength=n + 1)
    for i, sl in enumerate(ndi.find_objects(cc), 1):
        if b[i] >= 0.3 * PPM ** 2:
            m = cc[sl] == i
            w = 2 * ndi.distance_transform_edt(np.pad(m, 1)).max() / PPM
            ring = ndi.binary_dilation(np.pad(m, 3), iterations=2) & ~np.pad(m, 3)
            big = tuple(slice(max(0, s.start - 3), s.stop + 3) for s in sl)
            rows.append((b[i] / PPM ** 2, size[i] / PPM ** 2, w, '#%02x%02x%02x' % tuple(pal[k]), sl[1].start / PPM, sl[0].start / PPM))
rows.sort(reverse=True)
tot = sum(r[0] for r in rows)
print('%d shapes with 0.3 mm2 or more bare, together %.1f mm2 (%.2f %% of the design)' % (len(rows), tot, 100 * tot * PPM ** 2 / design.sum()))
print(' bare mm2  shape mm2  widest mm  colour   at x,y mm')
for r in rows[:40]:
    print(' %7.1f  %8.1f  %8.2f   %s  %5.0f %5.0f' % r)
whole = [r for r in rows if r[0] > 0.6 * r[1]]
print('shapes more than 60 %% bare: %d, %.1f mm2' % (len(whole), sum(r[0] for r in whole)))
