#!/usr/bin/env python3
"""Synthetic edge test, measuring. For every plan given: each shape's stitched edge (painted like the neutral
scorer, at 64 px/mm) against the exact outline, split by the angle between the edge and the fill rows.

    .venv/bin/python diag/h2h/aself/synth_measure.py name=plan_stitches.json [name=plan ...]

Per straight edge / per 10-degree band of the circle:
  offset   median signed distance of the stitched edge from the true outline (+ = outside); for plans made from the
           PNG the frame is found by fitting (rectangles: per shape, the mean of opposite edges is centred; circle: centre fitted)
  wobble   mean distance of the stitched edge from its own local median (saw-teeth), and its 95th percentile
  ends     median distance between neighbouring needle points lying on the edge
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h" / "x-aself"
HR = 64


def paint(blocks, box):
    x0, y0, x1, y1 = box
    W, H = int(math.ceil((x1 - x0) * HR)), int(math.ceil((y1 - y0) * HR))
    layer = np.zeros((H, W), np.uint8)
    for b in blocks:
        if len(b) > 1:
            cv2.polylines(layer, [np.round((np.asarray(b, float) - [x0, y0]) * HR).astype(np.int32)], False, 1, thickness=int(0.125 * HR))
    r = int(round(0.21875 * HR))
    m = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    filled = ndi.binary_fill_holes(m)
    edge = filled & ~cv2.erode(filled.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)      # the OUTER edge only
    ys, xs = np.nonzero(edge)
    holes = int(ndi.label(filled & ~m)[1])
    return m, np.stack([xs / HR + x0, ys / HR + y0], axis=1), holes


def row_angle(blocks):
    """Dominant direction (deg, 0..180) of the long stitches, weighted by length."""
    v = np.vstack([np.diff(np.asarray(b, float), axis=0) for b in blocks if len(b) > 2])
    L = np.hypot(v[:, 0], v[:, 1])
    v, L = v[L > 2.5], L[L > 2.5]
    a = np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 180
    hist, edges = np.histogram(a, bins=180, range=(0, 180), weights=L)
    return float(edges[hist.argmax()] + 0.5)


def fold(a):
    """Angle between two directions, 0..90."""
    a = abs(a) % 180
    return min(a, 180 - a)


def measure(name, path, truth, pics):
    plan = json.loads(Path(path).read_text())
    blocks = [np.asarray(b, float) for c in plan["colours"] for b in c["blocks"] if len(b) > 1]
    allp = np.vstack(blocks)
    tb = np.array(truth["ink_box"])
    # coarse frame: centre of the plan's bounding box on the centre of the true ink box
    shift = np.array([(tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2]) - (allp.min(0) + allp.max(0)) / 2
    blocks = [b + shift for b in blocks]
    ang = row_angle(blocks)
    L = np.concatenate([np.hypot(*np.diff(b, axis=0).T) for b in blocks])
    print("\n===== %s: %d stitches, rows at %.0f deg, stitches under 0.5 mm %.1f%%, 0.5-1 mm %.1f%%" % (
        name, L.size, ang, 100 * (L < 0.5).mean(), 100 * ((L >= 0.5) & (L < 1.0)).mean()))
    out = {}
    for sname, s in truth["shapes"].items():
        P = np.array(s["pts"])
        c0 = (P.min(0) + P.max(0)) / 2
        mine = [b for b in blocks if np.linalg.norm((b.min(0) + b.max(0)) / 2 - c0) < 6]
        if not mine:
            print("  %s: no stitches found" % sname)
            continue
        box = (P[:, 0].min() - 3, P[:, 1].min() - 3, P[:, 0].max() + 3, P[:, 1].max() + 3)
        m, E, holes = paint(mine, box)
        pts = np.vstack(mine)
        rows = []
        if s["kind"] == "circle":
            # centre by least squares on the stitched edge
            A = np.column_stack([2 * E[:, 0], 2 * E[:, 1], np.ones(len(E))])
            sol = np.linalg.lstsq(A, (E ** 2).sum(1), rcond=None)[0]
            cx, cy = sol[0], sol[1]
            rr = np.hypot(E[:, 0] - cx, E[:, 1] - cy)
            th = np.degrees(np.arctan2(E[:, 1] - cy, E[:, 0] - cx))
            order = np.argsort(th)
            rs, ths = rr[order], th[order]
            win = max(5, int(len(rs) * 3.0 / (2 * math.pi * s["r"])) | 1)          # 3 mm of arc
            local = ndi.median_filter(rs, size=win, mode="wrap")
            wob = np.abs(rs - local)
            edge_to_row = np.array([fold(t + 90 - ang) for t in ths])
            pr = np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)
            pth = np.degrees(np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx))
            outer = pr > (np.percentile(rr, 50) - 0.45)
            for lo in range(0, 90, 10):
                sel = (edge_to_row >= lo) & (edge_to_row < lo + 10)
                # neighbouring outer needle points in this band
                e2 = np.array([fold(t + 90 - ang) for t in pth[outer]])
                band = np.sort(pth[outer][(e2 >= lo) & (e2 < lo + 10)])
                gaps = np.diff(band) * math.pi / 180 * s["r"]
                gaps = gaps[(gaps > 0.03) & (gaps < 3)]
                rows.append(dict(edge_vs_rows="%d-%d" % (lo, lo + 10), n=int(sel.sum()), offset=round(float(np.median(rs[sel]) - s["r"]), 3),
                                 wobble=round(float(wob[sel].mean()), 3), wobble_p95=round(float(np.percentile(wob[sel], 95)), 3),
                                 ends=round(float(np.median(gaps)), 3) if gaps.size else None))
            print("  %-7s centre fitted (%.2f, %.2f) vs true (%s); radius median %+.3f; wobble mean %.3f p95 %.3f; pinholes inside %d" % (
                sname, cx, cy, s["centre"], float(np.median(rr) - s["r"]), float(wob.mean()), float(np.percentile(wob, 95)), holes))
            out[sname] = dict(wobble=round(float(wob.mean()), 3), wobble_p95=round(float(np.percentile(wob, 95)), 3), bands=rows,
                              radius_offset=round(float(np.median(rr) - s["r"]), 3))
        else:
            # centre the shape: opposite edges share the leftover offset
            edges = [(P[i], P[(i + 1) % 4]) for i in range(4)]
            info = []
            for a, b in edges:
                Ln = float(np.linalg.norm(b - a))
                u = (b - a) / Ln
                n = np.array([u[1], -u[0]])
                if (c0 - a) @ n > 0:
                    n = -n                                # outward normal
                t = (E - a) @ u
                d = (E - a) @ n
                sel = (t > 1.5) & (t < Ln - 1.5) & (np.abs(d) < 1.0)
                tp_ = (pts - a) @ u
                dp_ = (pts - a) @ n
                info.append(dict(L=Ln, u=u, n=n, t=t[sel], d=d[sel], tp=tp_, dp=dp_))
            for i in (0, 1):                               # take out the frame error: mean of the two opposite edges' offsets stays, their difference goes
                d1, d2 = float(np.median(info[i]["d"])), float(np.median(info[i + 2]["d"]))
                corr = (d1 - d2) / 2
                info[i]["d"] = info[i]["d"] - corr
                info[i + 2]["d"] = info[i + 2]["d"] + corr
                info[i]["dp"] = info[i]["dp"] - corr
                info[i + 2]["dp"] = info[i + 2]["dp"] + corr
            for e in info:
                med = float(np.median(e["d"]))
                o = np.argsort(e["t"])
                dd = e["d"][o]
                local = ndi.median_filter(dd, size=max(5, int(len(dd) * 3.0 / (e["L"] - 3)) | 1), mode="nearest")
                wob = np.abs(dd - local)
                on = (np.abs(e["dp"] - np.percentile(e["dp"][(e["tp"] > 1.5) & (e["tp"] < e["L"] - 1.5) & (np.abs(e["dp"]) < 1.0)], 97)) < 0.12) & (e["tp"] > 1.5) & (e["tp"] < e["L"] - 1.5)
                gaps = np.diff(np.sort(e["tp"][on]))
                gaps = gaps[gaps > 0.03]
                edge_dir = math.degrees(math.atan2(e["u"][1], e["u"][0]))
                rows.append(dict(edge_mm=round(e["L"], 1), edge_vs_rows=round(fold(edge_dir - ang), 0), offset=round(med, 3),
                                 wobble=round(float(wob.mean()), 3), wobble_p95=round(float(np.percentile(wob, 95)), 3), max_dev=round(float(np.abs(dd - med).max()), 3),
                                 ends=round(float(np.median(gaps)), 3) if gaps.size else None, n_ends=int(on.sum())))
            print("  %-7s pinholes inside %d" % (sname, holes))
            out[sname] = dict(edges=rows)
        for r in rows:
            print("      ", r)
        pics.setdefault(sname, []).append((name, m, pts, box))
    return out


def main():
    truth = json.loads((OUT / "synth_shapes.json").read_text())
    pics, rep = {}, {}
    for arg in sys.argv[1:]:
        name, path = arg.split("=")
        rep[name] = measure(name, path, truth, pics)
    (OUT / "synth_report.json").write_text(json.dumps(rep, indent=1))
    # pictures: for the circle and rect45, a 9 x 9 mm window at an edge parallel to Studio's rows and one across them
    for sname, views in (("circle", {"top": (20 - 4.5, 22 - 15 - 2.5), "upper_right": (20 + 10.6 - 5.5, 22 - 10.6 - 3.5), "upper_left": (20 - 10.6 - 3.5, 22 - 10.6 - 3.5)}),
                         ("rect45", {"corner": None})):
        for vname, org in views.items():
            tiles = []
            for name, m, pts, box in pics.get(sname, []):
                if org is None:
                    P = np.array(truth["shapes"][sname]["pts"])
                    org2 = (P[:, 0].max() - 9.5, (P[:, 1].min() + P[:, 1].max()) / 2 - 4.5)        # the right-hand corner
                else:
                    org2 = org
                k = HR
                u0, v0 = int((org2[0] - box[0]) * k), int((org2[1] - box[1]) * k)
                crop = m[max(v0, 0):v0 + 9 * k, max(u0, 0):u0 + 9 * k]
                img = np.full(crop.shape + (3,), 255, np.uint8)
                img[crop] = (200, 210, 225)
                T = np.round((np.array(truth["shapes"][sname]["pts"]) - org2) * k).astype(np.int32)
                cv2.polylines(img, [T], True, (230, 0, 0), 2, cv2.LINE_AA)
                for x, y in pts:
                    u, v = int((x - org2[0]) * k), int((y - org2[1]) * k)
                    if 0 <= u < img.shape[1] and 0 <= v < img.shape[0]:
                        cv2.circle(img, (u, v), 4, (0, 0, 0), -1)
                cv2.putText(img, name, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2, cv2.LINE_AA)
                tiles.append(img)
            if tiles:
                h = min(t.shape[0] for t in tiles)
                w = min(t.shape[1] for t in tiles)
                sep = np.full((h, 8, 3), 255, np.uint8)
                row = []
                for t in tiles:
                    row += [t[:h, :w], sep]
                Image.fromarray(np.hstack(row[:-1])).save(OUT / ("synth_%s_%s.png" % (sname, vname)))


if __name__ == "__main__":
    main()
