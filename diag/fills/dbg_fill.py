import pickle, numpy as np, importlib.util, cv2, sys, os
from shapely import wkb, affinity
tag = sys.argv[1]
spec = importlib.util.spec_from_file_location("eng", "engines/x-fills/digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
cap = pickle.load(open("diag/fills/cap_%s_saints.pkl" % tag,"rb"))
rs = []
for n, p in enumerate(cap["passes"]):
    for oi, o in enumerate(p["objs"]):
        if o["kind"] != "tatami": continue
        for r in o["routes"]:
            if r["pts"] is not None and r["top"] and r.get("infill"):
                rs.append((r["on"], r["length"], r["straight"], n, oi, o["area"]))
rs.sort(reverse=True)
on = np.array([r[0] for r in rs])
print("routes", len(rs), "on total %.0f; on>2: %d sum %.0f; on<=2: sum %.0f" % (on.sum(), (on > 2).sum(), on[on > 2].sum(), on[on <= 2].sum()))
for r in rs[:8]: print("   on %.1f  len %.1f  straight %.1f  pass %d obj %d area %.0f" % r)
if len(sys.argv) > 3:
    n, oi = int(sys.argv[2]), int(sys.argv[3])
    o = cap["passes"][n]["objs"][oi]
    poly = wkb.loads(o["poly"]); ang = o["angle"]
    top = [f for f in o["fills"] if f["top"]][0]
    rp = affinity.rotate(poly, -ang, origin=(0, 0))
    secs = [s for s in eng.build_sections(eng.row_segments(rp, top["spacing"])) if s]
    for i, s in enumerate(secs):
        print(i, "k %d..%d" % (s[0][0], s[-1][0]), "first x %.1f..%.1f last x %.1f..%.1f" % (s[0][2], s[0][3], s[-1][2], s[-1][3]))
    rr = [r for r in o["routes"] if r["top"] and r.get("infill") and r["pts"]]
    rot = lambda p: affinity.rotate(eng.LineString([p, p]), -ang, origin=(0, 0)).coords[0]
    for i, r in enumerate(rr):
        a, b = rot(r["a"]), rot(r["b"])
        print("route %d on %.1f len %.1f straight %.1f  a rot (%.1f, k=%.1f)  b rot (%.1f, k=%.1f)" % (i, r["on"], r["length"], r["straight"], a[0], a[1]/top["spacing"]-0.5, b[0], b[1]/top["spacing"]-0.5))
    minx, miny, maxx, maxy = poly.bounds
    s = 40
    W, H = int((maxx-minx+2)*s), int((maxy-miny+2)*s)
    img = np.full((H, W, 3), 255, np.uint8)
    px = lambda a: np.round((np.array(a) - [minx-1, miny-1]) * s).astype(np.int32)
    cv2.fillPoly(img, [px(poly.exterior.coords)], (220, 220, 220))
    for r_ in poly.interiors: cv2.fillPoly(img, [px(r_.coords)], (255, 255, 255))
    for b in top["blocks"]:
        cv2.polylines(img, [px(b)], False, (150, 150, 150), 1)
    for i, r in enumerate(rr):
        col = (0, 0, 255) if r["on"] > 2 else (0, 160, 0)
        cv2.polylines(img, [px(r["pts"])], False, col, 3)
        cv2.putText(img, str(i), tuple(int(v) for v in px(r["pts"][0])), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
    cv2.imwrite("diag/fills/dbg_fill.png", img)
