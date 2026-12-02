#!/usr/bin/env python3
"""bsatin: baseline trace against a trial trace: satin paths, hole patches, thread-free patches, tiny stitches.
    exp_compare.py railfix tiger saints monogram"""
import json, sys
from pathlib import Path
import numpy as np
import cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
X = ROOT / "out/h2h/x-bsatin"
K = 12


def bare(r):
    x0, y0, x1, y1 = r["bounds"]
    ox, oy = x0 - 1, y0 - 1
    W, H = int((x1 - x0 + 2) * K) + 1, int((y1 - y0 + 2) * K) + 1
    P = lambda pts: np.round((np.array(pts) - (ox, oy)) * K).astype(np.int32)
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [P(r["shell"])], 1)
    for h in r.get("rings", []):
        cv2.fillPoly(m, [P(h)], 0)
    out = []
    for kinds in (("top",), ("top", "underlay")):
        cov = np.zeros((H, W), np.uint8)
        for k, p in r["paths"]:
            if len(p) > 1 and k in kinds:
                cv2.polylines(cov, [P(p)], False, 1, thickness=int(round(0.5 * K)))
        b = (m > 0) & (cov == 0)
        rad = int(round(0.15 * K))
        b = cv2.morphologyEx(b.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1))) > 0
        lbl, n = ndi.label(b)
        if n:
            areas = ndi.sum(b, lbl, range(1, n + 1)) / K ** 2
            out.append(float(areas[areas >= 0.3].sum()))
        else:
            out.append(0.0)
    return out   # [not under top satin, not under any thread]


def summary(t):
    s = dict(stitches=t["stats"]["stitches"], trims=t["stats"]["trims"], satin_regions=0, top_paths=0, top_st=0, lt05=0, lt03=0, gt7=0,
             holes=0, hole_area=0.0, no_satin=0.0, no_thread=0.0, split=0, turning=0, sat_area=0.0)
    for r in t["regions"]:
        if r["kind"] != "satin":
            continue
        s["satin_regions"] += 1
        s["sat_area"] += r["area"]
        s["split"] += r["path"] == "split"
        s["turning"] += r["path"].startswith("turning")
        g = r.get("gaps") or {}
        if r["path"].startswith("turning"):
            s["holes"] += g.get("n", 0); s["hole_area"] += g.get("area", 0.0)
        b = bare(r)
        s["no_satin"] += b[0]; s["no_thread"] += b[1]
        for k, p in r["paths"]:
            if k == "top" and len(p) > 1:
                L = np.hypot(*np.diff(np.array(p), axis=0).T)
                s["top_paths"] += 1; s["top_st"] += len(L)
                s["lt05"] += int((L < 0.5).sum()); s["lt03"] += int((L < 0.3).sum()); s["gt7"] += int((L > 7).sum())
    return s


exp = sys.argv[1]
for case in sys.argv[2:]:
    a = summary(json.loads((X / (case + "_trace.json")).read_text()))
    b = summary(json.loads((X / ("exp_" + exp) / (case + "_trace.json")).read_text()))
    print(case)
    for k in a:
        va, vb = a[k], b[k]
        f = "%.1f" if isinstance(va, float) else "%d"
        print(("   %-14s base " + f + "   trial " + f) % (k, va, vb))
