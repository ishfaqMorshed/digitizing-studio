#!/usr/bin/env python3
"""Router travel inside tatami fills: how much runs over rows that are already stitched, and how
much of that stays visible (not hidden by any later pass).  Usage: travel.py <engine> <case> [png]"""
import sys, pickle
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribute as A
engine, case = sys.argv[1], sys.argv[2]
cap, lab, pal, shift, ppm = A.load(engine, case)
seq = cap["colours"]
act = [p for p in cap["passes"] if p["objs"]]
covers = [A.cover(lab.shape, c["blocks"], shift, ppm) for c in seq]
later = [np.zeros(lab.shape, bool) for _ in seq]
acc = np.zeros(lab.shape, bool)
for i in range(len(seq) - 1, -1, -1):
    later[i] = acc.copy()
    acc |= covers[i]
vis_img = np.zeros(lab.shape, np.uint8)
T = dict(total=0.0, on=0.0, vis=0.0)
print("pass colour     fills sections  top_rows_mm  travel_mm  over_finished_mm  visible_at_end_mm  longest_visible_run_mm   routes(top layer)")
for n, p in enumerate(act):
    tot = on = vis = rows_mm = 0.0; nsec = nf = nr = 0; longest = 0.0
    for o in p["objs"]:
        if o["kind"] != "tatami":
            continue
        nf += 1
        for f in o["fills"]:
            if f["top"]:
                nsec += len(f["sections"])
                for b in f["blocks"]:
                    a = np.array(b); rows_mm += float(np.hypot(*np.diff(a, axis=0).T).sum())
        for r in o["routes"]:
            if r["pts"] is None or not r["top"] or not r.get("infill", True):
                continue
            nr += 1
            tot += r["length"]; on += r["on"]
            if r["on"] <= 0.3:
                continue
            pts = np.array(r["pts"]) + shift
            v = 0.0
            for p0, p1 in zip(pts, pts[1:]):
                L = float(np.hypot(*(p1 - p0)))
                k = max(2, int(L * ppm))
                t = np.linspace(0, 1, k)
                xs = np.clip(np.round((p0[0] + (p1[0] - p0[0]) * t) * ppm).astype(int), 0, lab.shape[1] - 1)
                ys = np.clip(np.round((p0[1] + (p1[1] - p0[1]) * t) * ppm).astype(int), 0, lab.shape[0] - 1)
                hidden = later[n][ys, xs].mean() if n < len(later) else 0
                v += L * (1 - hidden) * (r["on"] / max(r["length"], 1e-9))
                if hidden < 0.5:
                    cv2.line(vis_img, (int(p0[0] * ppm), int(p0[1] * ppm)), (int(p1[0] * ppm), int(p1[1] * ppm)), 255, 2)
            vis += v
            longest = max(longest, v)
    if nf:
        print("%d %-10s %5d %7d %12.0f %10.0f %14.0f %16.0f %18.1f %12d" % (n, p["name"], nf, nsec, rows_mm, tot, on, vis, longest, nr))
        T["total"] += tot; T["on"] += on; T["vis"] += vis
print("ALL: travel %.0f mm, over finished rows %.0f mm, still visible at the end %.0f mm" % (T["total"], T["on"], T["vis"]))
if len(sys.argv) > 3:
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    img = (0.5 * cols[lab + 1] + 0.5 * 255).astype(np.uint8)
    img[vis_img > 0] = (0, 0, 255)
    cv2.imwrite(sys.argv[3], img[:, :, ::-1])
