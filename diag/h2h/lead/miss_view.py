"""Draw one job's stitches with each element's outline (cyan) and the outline misses (red), zoomed on chosen elements."""
import json, sys
import numpy as np, cv2
job, ids, out = sys.argv[1], [int(x) for x in sys.argv[2].split(",")], sys.argv[3]
S = 24
st = json.load(open("jobs/%s/design_stitches.json" % job))
el = json.load(open("jobs/%s/design_elements.json" % job))
W = H = int(max(st["centre"]) * 2 * S) + 40
img = np.full((H, W, 3), 40, np.uint8)
for c in st["colours"]:
    col = tuple(int(v) for v in c["rgb"][::-1])
    for b in c["blocks"]:
        cv2.polylines(img, [np.round(np.array(b) * S).astype(np.int32)], False, col, 2, cv2.LINE_AA)
tiles = []
for i in ids:
    e = [x for x in el["elements"] if x["id"] == i][0]
    pts = np.array([p for r in e["outline"] for p in r])
    x0, y0 = pts.min(0) - 1.5; x1, y1 = pts.max(0) + 1.5
    v = img.copy()
    for r in e["outline"]:
        cv2.polylines(v, [np.round(np.array(r) * S).astype(np.int32)], True, (255, 255, 0), 1, cv2.LINE_AA)
    for m in e["misses"]:
        cv2.polylines(v, [np.round(np.array(m) * S).astype(np.int32)], False, (0, 0, 255), 2, cv2.LINE_AA)
    crop = v[int(y0 * S):int(y1 * S), int(x0 * S):int(x1 * S)]
    sc = 500 / max(crop.shape[:2])
    crop = cv2.resize(crop, None, fx=sc, fy=sc)
    cv2.putText(crop, "%d %s %s acc %s" % (i, e["kind"], e["name"], e["accuracy"]), (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    pad = np.full((520, 520, 3), 30, np.uint8); pad[:crop.shape[0], :crop.shape[1]] = crop
    tiles.append(pad)
cv2.imwrite(out, np.hstack(tiles))
