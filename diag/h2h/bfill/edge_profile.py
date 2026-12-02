#!/usr/bin/env python3
"""Fill lab: how evenly does the stitched edge follow the TRUE outline of the test shapes, by the angle between
the edge and the fill rows, under three ways of drawing a thread:

    line   the h2h ruler's model: 0.125 mm lines, gaps closed with a 0.19 mm disc      (h2h/score.py paint)
    t40    every stitch a 0.4 mm wide thread with round ends                            (a 40 wt thread as it lies)
    tv     the TrueView render itself (0.6 mm thread, tiny stitches drawn as dots), thresholded

    .venv/bin/python diag/h2h/bfill/edge_profile.py [variant ...]

For every pixel of the stitched outline: signed distance to the true outline (+ = outside). Per angle class:
the constant part (median = pull allowance) and the uneven part (robust spread and the 5..95 % range).
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from shapely import wkt

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT / "out/h2h/x-bfill/lab"
R = 40                       # px per mm
W_MM, H_MM = 104.0, 62.0
BINS = [(0, 10, "edge along the rows (0-10 deg)"), (10, 30, "shallow (10-30)"), (30, 60, "diagonal (30-60)"),
        (60, 80, "steep (60-80)"), (80, 90.01, "edge across the rows (80-90)")]


def ideal(shp, angle):
    m = np.zeros((int(H_MM * R), int(W_MM * R)), np.uint8)
    pts, phi_edge = [], []
    u = np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
    for g in shp.values():
        cv2.fillPoly(m, [np.round(np.array(g.exterior.coords) * R).astype(np.int32)], 1)
        for h in g.interiors:
            cv2.fillPoly(m, [np.round(np.array(h.coords) * R).astype(np.int32)], 0)
        for ring in [g.exterior, *g.interiors]:
            n = int(ring.length / 0.05)
            for i in range(n):
                p = ring.interpolate(i * 0.05)
                q = ring.interpolate(min(ring.length, i * 0.05 + 0.3))
                p0 = ring.interpolate(max(0.0, i * 0.05 - 0.3))
                t = np.array([q.x - p0.x, q.y - p0.y])
                t /= max(1e-9, np.hypot(*t))
                pts.append((p.x, p.y))
                phi_edge.append(math.degrees(math.acos(min(1.0, abs(float(t @ u))))))
    I = m.astype(bool)
    phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / R
    return I, phi, cKDTree(np.array(pts)), np.array(phi_edge)


def mask_line(blocks):
    m = np.zeros((int(H_MM * R), int(W_MM * R)), np.uint8)
    for b in blocks:
        cv2.polylines(m, [np.round(np.array(b) * R).astype(np.int32)], False, 1, thickness=max(1, int(round(0.125 * R))))
    r = int(round(0.1875 * R))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, ker).astype(bool)


def mask_thread(blocks, w=0.4):
    m = np.zeros((int(H_MM * R), int(W_MM * R)), np.uint8)
    for b in blocks:
        cv2.polylines(m, [np.round(np.array(b) * R).astype(np.int32)], False, 1, thickness=int(round(w * R)), lineType=cv2.LINE_8)
    return m.astype(bool)


def mask_tv(variant):
    box = json.loads((LAB / "render/box.json").read_text())
    f = LAB / "render" / (variant + "__lab.png")
    if not f.exists():
        return None
    g = np.asarray(Image.open(f).convert("L"))
    small = (g < 150).astype(np.uint8)
    # bring the render (k px/mm, origin x0,y0) onto the lab grid (R px/mm, origin 0,0)
    k = box["k"]
    M = np.array([[R / k, 0, box["x0"] * R], [0, R / k, box["y0"] * R]], np.float32)
    m = cv2.warpAffine(small, M, (int(W_MM * R), int(H_MM * R)), flags=cv2.INTER_NEAREST).astype(bool)
    # highlights on the thread are bright: close the specks they leave inside the stitched area (under 1.5 mm2)
    lab, n = ndi.label(~m)
    size = np.bincount(lab.ravel())
    small_holes = size < 1.5 * R * R
    small_holes[0] = False
    return m | small_holes[lab]


def stats(mask, I, phi, tree, phi_edge):
    ker = np.ones((3, 3), np.uint8)
    mb = mask & ~cv2.erode(mask.astype(np.uint8), ker).astype(bool)
    ys, xs = np.nonzero(mb)
    s = phi[ys, xs]
    ok = np.abs(s) <= 1.0
    ys, xs, s = ys[ok], xs[ok], s[ok]
    _, idx = tree.query(np.column_stack([xs / R, ys / R]))
    ang = phi_edge[idx]
    out, resid = {}, []
    for lo, hi, name in BINS:
        v = s[(ang >= lo) & (ang < hi)]
        if len(v) < 200:
            continue
        med = float(np.median(v))
        resid.append(v - med)
        out[name] = dict(offset=round(med, 3), spread=round(1.4826 * float(np.median(np.abs(v - med))), 3),
                         range_5_95=round(float(np.percentile(v, 95) - np.percentile(v, 5)), 3))
    r = np.concatenate(resid)
    out["all edges"] = dict(spread=round(1.4826 * float(np.median(np.abs(r))), 3), range_5_95=round(float(np.percentile(r, 95) - np.percentile(r, 5)), 3))
    bare = float((I & ~mask).sum()) / float(I.sum())
    out["bare_pct"] = round(100 * bare, 2)
    return out


def main():
    case = json.loads((LAB / "case.json").read_text())
    shp = {k: wkt.loads(v) for k, v in json.loads((LAB / "shapes.json").read_text()).items()}
    I, phi, tree, phi_edge = ideal(shp, case["angle"])
    variants = sys.argv[1:] or ["ed_asis", "ed_shared", "ed_shared_out", "st_asis", "st_hand"]
    res = {}
    for v in variants:
        blocks = [b for c in json.loads((LAB / v / "lab_stitches.json").read_text())["colours"] for b in c["blocks"] if len(b) > 1]
        res[v] = {}
        for model, mk in (("line", lambda: mask_line(blocks)), ("t40", lambda: mask_thread(blocks, 0.4)), ("tv", lambda: mask_tv(v))):
            m = mk()
            if m is None:
                continue
            st = stats(m, I, phi, tree, phi_edge)
            res[v][model] = st
            print("%-14s %-4s  all edges: spread %.3f  range %.3f  bare %.2f%%   | " % (v, model, st["all edges"]["spread"], st["all edges"]["range_5_95"], st["bare_pct"]) +
                  "  ".join("%s: off %+.2f spr %.3f rng %.2f" % (n.split(" (")[0][:12], st[n]["offset"], st[n]["spread"], st[n]["range_5_95"]) for _, _, n in BINS if n in st), flush=True)
    (LAB / "edge_profile.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
