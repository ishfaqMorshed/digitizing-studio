"""Which drawn colour is covered by which thread, beyond the 0.3 mm tolerance (saints, 88 mm)."""
import sys, importlib
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, sys.argv[1])
d = importlib.import_module("digitize")
got = {}
def spy(target, sequence, order, pal, path, tol=0.3):
    top = np.full(target.shape, d.BG, np.int32)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * d.PPM) + 1,) * 2)
    for ci, (_, _, blocks) in zip(order, sequence):
        layer = np.zeros(target.shape, np.uint8)
        for b in blocks:
            cv2.polylines(layer, [np.round(np.array(b) * d.PPM).astype(np.int32)], False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = int(ci)
    got.update(target=target, top=top, pal=pal)
    return orig(target, sequence, order, pal, path, tol)
orig = d.match_report
d.match_report = spy
d.digitize("samples/saints_input.png", "out/dev/satin/ww", width_mm=88, height_mm=88, fabric="fleece", bold=0.05, placement="left-chest", machine="Tajima")
t, top, pal = got["target"], got["top"], got["pal"]
edges = np.zeros(t.shape, bool)
edges[:, 1:] |= t[:, 1:] != t[:, :-1]; edges[1:] |= t[1:] != t[:-1]
dist = ndi.distance_transform_edt(~edges) / d.PPM
design = t != d.BG
bad = design & (top != t) & (dist > 0.3)
n = design.sum()
name = lambda c: "bare" if c == d.BG else d.colour_name(pal[c]) + "#%02x%02x%02x" % tuple(pal[c])
pairs = {}
for a in np.unique(t[bad]):
    for b in np.unique(top[bad & (t == a)]):
        pairs[(a, b)] = int((bad & (t == a) & (top == b)).sum())
print("beyond tolerance: %.2f %% of the design" % (100 * bad.sum() / n))
for (a, b), v in sorted(pairs.items(), key=lambda kv: -kv[1])[:10]:
    print("  drawn %-16s stitched %-16s %6.2f mm2  (%.2f %%)" % (name(a), name(b), v / d.PPM ** 2, 100 * v / n))

if len(sys.argv) > 2:                                  # list the largest spots of one colour pair, and draw them
    A = [c for c in range(len(pal)) if d.colour_name(pal[c]) == sys.argv[2]]
    B = [c for c in range(len(pal)) if d.colour_name(pal[c]) == sys.argv[3]]
    spot = bad & np.isin(t, A) & np.isin(top, B)
    lbl, k = ndi.label(spot, structure=np.ones((3, 3)))
    sizes = ndi.sum(spot, lbl, range(1, k + 1))
    colours = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    tiles = []
    for j in np.argsort(-sizes)[:8]:
        ys, xs = np.nonzero(lbl == j + 1)
        cy, cx = int(ys.mean()), int(xs.mean())
        print("  spot %.2f mm2 at (%.1f, %.1f) mm" % (sizes[j] / d.PPM ** 2, cx / d.PPM, cy / d.PPM))
        R = int(3.0 * d.PPM)
        y0, x0 = max(0, cy - R), max(0, cx - R)
        a = colours[t[y0:cy + R, x0:cx + R] + 1]; b = colours[top[y0:cy + R, x0:cx + R] + 1].copy()
        b[spot[y0:cy + R, x0:cx + R]] = (255, 0, 255)
        pair = np.concatenate([a, np.full((a.shape[0], 4, 3), 255, np.uint8), b], axis=1)
        tiles.append(cv2.resize(pair, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST))
    H = max(x.shape[0] for x in tiles); W = max(x.shape[1] for x in tiles)
    tiles = [np.pad(x, ((0, H - x.shape[0]), (0, W - x.shape[1] + 12), (0, 0)), constant_values=255) for x in tiles]
    grid = np.concatenate([np.concatenate(tiles[:4], axis=1), np.concatenate(tiles[4:8], axis=1)], axis=0) if len(tiles) == 8 else np.concatenate(tiles, axis=1)
    cv2.imwrite("out/dev/satin/spots.png", grid[:, :, ::-1])
