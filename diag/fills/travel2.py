#!/usr/bin/env python3
"""Travel runs BETWEEN SECTIONS of a tatami top layer (stitched after some rows are already down).
Each travel stitch is tested against the rows actually stitched before it (exact geometry, not the
router's coarse raster):
  over  = it lies on top of finished rows of the same fill
  cross = ... and runs more than 20 degrees off the row direction (a visible line across the texture)
  seen  = ... and no later pass covers it (it is still on top in the finished design)
Usage: travel2.py <capture tag> <case> [png]"""
import sys, pickle, math
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
tag, case = sys.argv[1], sys.argv[2]
cap, lab, pal, shift, ppm = A.load(tag, case)
seq = cap["colours"]
act = [p for p in cap["passes"] if p["objs"]]
covers = [A.cover(lab.shape, c["blocks"], shift, ppm) for c in seq]
later, acc = [None] * len(seq), np.zeros(lab.shape, bool)
for i in range(len(seq) - 1, -1, -1):
    later[i] = acc.copy(); acc |= covers[i]
P = 20                                              # px/mm for the exact test
vis_img = np.zeros(lab.shape, np.uint8)
G = dict(travel=0.0, over=0.0, cross=0.0, seen=0.0, n=0, rows=0.0)
print("pass colour     fills sections | travel_mm  over_rows  across_rows  across+still_on_top  longest_such_run")
for n, p in enumerate(act):
    S = dict(travel=0.0, over=0.0, cross=0.0, seen=0.0, longest=0.0, fills=0, secs=0)
    for o in p["objs"]:
        if o["kind"] != "tatami":
            continue
        tops = [f for f in o["fills"] if f["top"]]
        if not tops:
            continue
        S["fills"] += 1; S["secs"] += len(tops[0]["sections"])
        ang = math.radians(tops[0]["angle"])
        rowdir = np.array([math.cos(ang), math.sin(ang)])
        routes = [r for r in o["routes"] if r["top"] and r.get("infill", True) and r["pts"] is not None]
        if not routes:
            continue
        allp = np.vstack([np.array(b) for f in tops for b in f["blocks"]])
        ox, oy = allp.min(axis=0) - 2
        W, H = int((allp[:, 0].max() - ox + 4) * P), int((allp[:, 1].max() - oy + 4) * P)
        done = np.zeros((H, W), np.uint8)
        # replay: the top blocks contain rows and travel in stitch order; find each route inside them
        for f in tops:
            for b in f["blocks"]:
                a = np.array(b)
                G["rows"] += float(np.hypot(*np.diff(a, axis=0).T).sum())
                keyidx = {}
                for i, q in enumerate(b):
                    keyidx.setdefault((round(q[0], 4), round(q[1], 4)), []).append(i)
                marks = []                                  # (start index, end index) of travel inside the block
                for r in routes:
                    ia = keyidx.get((round(r["a"][0], 4), round(r["a"][1], 4)))
                    ib = keyidx.get((round(r["b"][0], 4), round(r["b"][1], 4)))
                    if ia and ib:
                        i0 = ia[-1]
                        cand = [j for j in ib if j > i0]
                        if cand:
                            marks.append((i0, cand[0]))
                marks.sort()
                tr = np.zeros(len(b), bool)
                for i0, i1 in marks:
                    tr[i0:i1] = True                        # segment i -> i+1 is travel
                px = np.round((a - [ox, oy]) * P).astype(np.int32)
                for i in range(len(b) - 1):
                    p0, p1 = a[i], a[i + 1]
                    L = float(np.hypot(*(p1 - p0)))
                    if tr[i] and L > 1e-6:
                        k = max(2, int(L * P))
                        t = np.linspace(0, 1, k)
                        xs = np.clip(np.round((p0[0] + (p1[0] - p0[0]) * t - ox) * P).astype(int), 0, W - 1)
                        ys = np.clip(np.round((p0[1] + (p1[1] - p0[1]) * t - oy) * P).astype(int), 0, H - 1)
                        on = float(done[ys, xs].mean())
                        d = (p1 - p0) / L
                        off = math.degrees(math.acos(min(1.0, abs(float(d @ rowdir)))))
                        gx = np.clip(np.round((p0[0] + (p1[0] - p0[0]) * t + shift[0]) * ppm).astype(int), 0, lab.shape[1] - 1)
                        gy = np.clip(np.round((p0[1] + (p1[1] - p0[1]) * t + shift[1]) * ppm).astype(int), 0, lab.shape[0] - 1)
                        hid = float(later[n][gy, gx].mean())
                        S["travel"] += L; S["over"] += L * on
                        if off > 20:
                            S["cross"] += L * on
                            v = L * on * (1 - hid)
                            S["seen"] += v
                            if on > 0.5 and hid < 0.5:
                                cv2.line(vis_img, (int((p0[0] + shift[0]) * ppm), int((p0[1] + shift[1]) * ppm)),
                                         (int((p1[0] + shift[0]) * ppm), int((p1[1] + shift[1]) * ppm)), 255, 2)
                    else:
                        # a row stitch: now finished (0.4 mm wide thread)
                        cv2.line(done, tuple(int(v) for v in px[i]), tuple(int(v) for v in px[i + 1]), 1, thickness=int(0.4 * P))
    if S["fills"]:
        print("%d %-10s %5d %7d  | %8.0f %9.0f %11.0f %15.0f" % (n, p["name"], S["fills"], S["secs"], S["travel"], S["over"], S["cross"], S["seen"]))
        for k in ("travel", "over", "cross", "seen"):
            G[k] += S[k]
print("ALL: top-layer thread %.0f mm; travel between sections %.0f mm; on top of finished rows %.0f mm; of that across the rows %.0f mm; across rows and never covered %.0f mm"
      % (G["rows"], G["travel"], G["over"], G["cross"], G["seen"]))
if len(sys.argv) > 3:
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    img = (0.5 * cols[lab + 1] + 0.5 * 255).astype(np.uint8)
    img[vis_img > 0] = (0, 0, 255)
    cv2.imwrite(sys.argv[3], img[:, :, ::-1])
