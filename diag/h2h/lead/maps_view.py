"""Artwork map | simulated top thread | element outline (cyan) and misses (red), cropped on chosen elements."""
import json, sys, pickle
import numpy as np, cv2
sys.path.insert(0, ".")
import digitize as d
src, ids, out = sys.argv[1], [int(x) for x in sys.argv[2].split(",")], sys.argv[3]
m = pickle.load(open(src + "/maps.pkl", "rb"))
el = json.load(open(src + "/design_elements.json"))
target, PPM = m["target"], d.PPM
top = np.full(target.shape, d.BG, np.int32)
ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
for ci, (_, _, blocks) in zip(m["order"], m["sequence"]):
    layer = np.zeros(target.shape, np.uint8)
    for b in blocks:
        cv2.polylines(layer, [np.round(np.array(b) * PPM).astype(np.int32)], False, 1, thickness=2)
    top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = int(ci)
cols = np.array([(60, 60, 60)] + [tuple(c) for c in m["pal"]], np.uint8)
art, sim = cols[target + 1][:, :, ::-1], cols[top + 1][:, :, ::-1]
rows = []
for i in ids:
    e = [x for x in el["elements"] if x["id"] == i][0]
    pts = np.array([p for r in e["outline"] for p in r])
    x0, y0 = np.maximum(pts.min(0) - 1.0, 0); x1, y1 = pts.max(0) + 1.0
    sl = (slice(int(y0 * PPM), int(y1 * PPM)), slice(int(x0 * PPM), int(x1 * PPM)))
    sc = 420 / max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
    tiles = []
    for base in (art, sim, sim):
        t = cv2.resize(np.ascontiguousarray(base[sl]), None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)
        tiles.append(t)
    def P(a): return np.round((np.array(a) * PPM - [sl[1].start, sl[0].start]) * sc).astype(np.int32)
    for t in tiles[:2]:
        for r in e["outline"]:
            cv2.polylines(t, [P(r)], True, (255, 255, 0), 1, cv2.LINE_AA)
    for r in e["outline"]:
        cv2.polylines(tiles[2], [P(r)], True, (255, 255, 0), 1, cv2.LINE_AA)
    for mm in e["misses"]:
        cv2.polylines(tiles[2], [P(mm)], False, (0, 0, 255), 3, cv2.LINE_AA)
    h = max(t.shape[0] for t in tiles)
    row = np.full((h + 30, sum(t.shape[1] + 10 for t in tiles), 3), 255, np.uint8)
    x = 0
    for t in tiles:
        row[30:30 + t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 10
    cv2.putText(row, "element %d %s %s: %s%%   (artwork | stitched top thread | misses)" % (i, e["name"], e["kind"], e["accuracy"]), (6, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
    rows.append(row)
W = max(r.shape[1] for r in rows)
cv2.imwrite(out, np.vstack([np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=255) for r in rows]))
