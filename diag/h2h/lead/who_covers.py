import json, sys, numpy as np, cv2
stem = sys.argv[1]; ids = [int(v) - 1 for v in sys.argv[2].split(',')]
el = json.load(open(stem + '_elements.json')); st = json.load(open(stem + '_stitches.json')); E = el['elements']; PPM = 16
pts = np.array([p for c in st['colours'] for b in c['blocks'] for p in b]); H, W = int(pts[:, 1].max() * PPM) + 40, int(pts[:, 0].max() * PPM) + 40
def footprint(ci, k):
    layer = np.zeros((H, W), np.uint8); c = st['colours'][ci]
    for b, rle in zip(c['blocks'], el['tags'][ci]):
        for i, (s, kk, stg) in enumerate(rle):
            e = rle[i + 1][0] if i + 1 < len(rle) else len(b)
            if kk == k:
                seg = b[max(0, s - 1):e]
                if len(seg) > 1: cv2.polylines(layer, [np.round(np.array(seg) * PPM).astype(np.int32)], False, 1, thickness=2)
    return cv2.morphologyEx(layer, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0
for t in ids:
    e2 = footprint(E[t]['seq'], t); print('element', t + 1, E[t]['name'], E[t]['kind'], 'acc', E[t]['accuracy'])
    for ci in range(E[t]['seq'] + 1, len(st['colours'])):
        for k in sorted({r[1] for rle in el['tags'][ci] for r in rle}):
            if k < 0: continue
            ov = (footprint(ci, k) & e2).sum()
            if ov > 0.05 * e2.sum(): print('   covered %.0f%% by element %d (%s %s, pass %d)' % (100 * ov / e2.sum(), k + 1, E[k]['name'], E[k]['kind'], ci))
