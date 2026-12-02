import sys, importlib.util
import numpy as np
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("dg", "engines/baseline/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
# 1. clean_tails on the saints reference vector
lab, pal, _ = dg.read_svg("bench_ref/saints_vector.svg", 88, 88, set())
lab2 = dg.clean_tails(lab.copy(), len(pal))
ch = lab != lab2
print("clean_tails changes %.1f mm2" % (ch.sum() / P ** 2))
for k in range(len(pal)):
    lost = (ch & (lab == k)).sum() / P ** 2; gained = (ch & (lab2 == k)).sum() / P ** 2
    if lost or gained:
        print("  colour %s %s: lost %.1f  gained %.1f  (of %.1f)" % (k, pal[k], lost, gained, (lab == k).sum() / P ** 2))
n = ndi.label(ch, structure=np.ones((3, 3)))[1]
print("  pieces removed:", n)
# 2. hairline drop + piece classes for gold after clean_tails
for ci, c in enumerate(pal):
    cc, n = ndi.label(lab2 == ci, structure=np.ones((3, 3)))
    tot = drop = 0; ndrop = 0; npieces = 0; nstroke = 0
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = dg.padded(sl, lab2.shape); m = cc[sl] == k
        a = m.sum() / P ** 2
        if a < 0.25: continue
        if a >= 12: m = dg.fill_thin_holes(m, lab2[sl], None)
        for x in dg.split_comp(m, sl, lab2.shape):
            npieces += 1; nstroke += x["stroke"]
            if x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32):
                drop += x["area"]; ndrop += 1
    print("colour %d %s: pieces %d (strokes %d), hairline-dropped %d pieces %.1f mm2" % (ci, c, npieces, nstroke, ndrop, drop))
# 3. palette distance gold/orange on the source
rgb, alpha = dg.load_image("samples/saints_input.png")
lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
flat = (hi - lo).max(axis=2) <= 18
px = rgb[flat].astype(np.int64)
key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
cents = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1) / cnt[:, None]
o = np.argsort(-cnt)[:12]
for i in o: print("  bin centroid", np.round(cents[i], 1), "count", cnt[i])
pal0 = dg.detect_palette(rgb, flat)
print("detected palette:", np.round(pal0).astype(int).tolist())
import itertools
d = min((np.linalg.norm(a - b), tuple(np.round(a).astype(int)), tuple(np.round(b).astype(int))) for a, b in itertools.combinations(pal0, 2))
print("closest palette pair: %.2f" % d[0], d[1], d[2])
