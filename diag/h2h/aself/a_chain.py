#!/usr/bin/env python3
"""Task a, part 1: where does the edge scatter of Studio's tatami come from? Measured on the letter F of fqs.

Chain, all in Studio's own plan frame (mm):
  artwork edge (sub-pixel 50 % contour of the customer's PNG)
    -> vector outline (stage 1, vtracer splines as stage 2 reads them)
    -> label-map outline (stage 2: 16 px/mm raster, findContours through pixel centres, simplify 0.05)
    -> row ends (needle points on that outline)
    -> the stitched edge as the neutral scorer paints it (0.125 mm lines closed with a 0.2 mm disc)
Digitizer's F is laid into the same frame with the scorer's own registration and measured against the same
artwork contour. Per straight edge of the F the median is taken out, so what is left is unevenness ALONG an edge.

    .venv/bin/python diag/h2h/aself/a_chain.py
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from shapely.geometry import LineString, Point, Polygon
from skimage import measure

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import bench
import common

D = bench.load_module(ROOT / "digitize.py", "digitize")
PPM = D.PPM
HR = 64                      # px per mm of the measuring raster
OUT = ROOT / "out" / "h2h" / "x-aself"
OUT.mkdir(parents=True, exist_ok=True)


def robust(v):
    v = np.asarray(v, float)
    med = float(np.median(v))
    dev = np.abs(v - med)
    return dict(n=int(v.size), median=round(med, 3), scatter=round(1.4826 * float(np.median(dev)), 3),
                mean_abs=round(float(dev.mean()), 3), p95=round(float(np.percentile(dev, 95)), 3), max=round(float(dev.max()), 3))


def svg_rings(path, width_mm, height_mm, fine=False):
    """The rings stage 2 reads from the SVG, in plan mm (same arithmetic as digitize.read_svg).
    fine=True samples every curve with 64 points instead of read_svg's own count."""
    from svgelements import SVG, Shape, Path as SvgPath, Move, Line, Close
    svg = SVG.parse(str(path), ppi=25.4)
    physical = any(str(svg.values.get(k, "")).strip().endswith(("mm", "cm", "in", "pt")) for k in ("width", "height"))
    shapes = []
    for e in svg.elements():
        if not isinstance(e, Shape):
            continue
        fill = e.fill if (e.fill is not None and e.fill.value is not None and e.fill.alpha != 0) else None
        if fill is None:
            continue
        sp = e if isinstance(e, SvgPath) else SvgPath(e)
        rings = []
        for sub in sp.as_subpaths():
            pts = []
            for seg in sub:
                if isinstance(seg, Move):
                    continue
                if not pts and seg.start is not None:
                    pts.append((seg.start.x, seg.start.y))
                if isinstance(seg, (Line, Close)):
                    pts.append((seg.end.x, seg.end.y))
                else:
                    ctrl = [seg.start] + [getattr(seg, a) for a in ("control", "control1", "control2") if hasattr(seg, a)] + [seg.end]
                    n = 64 if fine else int(np.clip(sum(abs(b - a) for a, b in zip(ctrl, ctrl[1:])) / 2 + 2, 4, 48))
                    pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, n + 1)[1:])))
            if len(pts) >= 2:
                rings.append(np.array(pts, dtype=float))
        if rings:
            shapes.append(((fill.red, fill.green, fill.blue), rings))
    allp = np.vstack([r for s in shapes for r in s[1]])
    (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
    if width_mm and height_mm:
        mm = min(width_mm / (x1 - x0), height_mm / (y1 - y0))
    elif width_mm or height_mm:
        mm = width_mm / (x1 - x0) if width_mm else height_mm / (y1 - y0)
    else:
        mm = 1.0 if physical else 25.4 / 96
    pad = 2.0
    to_plan = lambda r: (np.asarray(r, float) - [x0, y0]) * mm + pad
    return [(rgb, [to_plan(r) for r in rings]) for rgb, rings in shapes], to_plan, svg


def px_to_svg_units(svg_path):
    """How svgelements maps the file's own user units (source pixels) to the units it returns (mm)."""
    from svgelements import SVG, Path as SvgPath
    head = Path(svg_path).read_text().split("\n")[1]
    probe = head + '\n<path d="M0 0 L1000 0 L1000 1000 Z" fill="#000000"/>\n</svg>\n'
    tmp = OUT / "_probe.svg"
    tmp.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + probe)
    svg = SVG.parse(str(tmp), ppi=25.4)
    p = [e for e in svg.elements() if isinstance(e, SvgPath)][0]
    pts = [(s.end.x, s.end.y) for s in p if s.end is not None]
    tmp.unlink()
    (ax, ay), (bx, by), (cx, cy) = pts[0], pts[1], pts[2]
    return np.array([ax, ay]), (bx - ax) / 1000.0, (cy - by) / 1000.0


def signed_grid(polys, box):
    """Signed distance (mm, + outside) to a set of polygons on the HR grid covering box = (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    W, H = int(math.ceil((x1 - x0) * HR)), int(math.ceil((y1 - y0) * HR))
    m = np.zeros((H, W), np.uint8)
    f = lambda a: np.round((np.asarray(a, float) - [x0, y0]) * HR * 16).astype(np.int32)
    for p in polys:
        cv2.fillPoly(m, [f(p.exterior.coords)], 1, shift=4)
        for r in p.interiors:
            cv2.fillPoly(m, [f(r.coords)], 0, shift=4)
    m = m.astype(bool)
    return (ndi.distance_transform_edt(~m) - ndi.distance_transform_edt(m)) / HR, m


def sample(grid, box, pts):
    x0, y0 = box[0], box[1]
    p = (np.asarray(pts, float) - [x0, y0]) * HR
    return ndi.map_coordinates(grid, [p[:, 1], p[:, 0]], order=1, mode="nearest")


def paint_edge(blocks, box):
    """The scorer's stitched area at HR: 0.125 mm lines, closed with a 0.2 mm disc. Returns (mask, edge points mm)."""
    x0, y0, x1, y1 = box
    W, H = int(math.ceil((x1 - x0) * HR)), int(math.ceil((y1 - y0) * HR))
    layer = np.zeros((H, W), np.uint8)
    for b in blocks:
        if len(b) > 1:
            cv2.polylines(layer, [np.round((np.asarray(b, float) - [x0, y0]) * HR).astype(np.int32)], False, 1, thickness=int(0.125 * HR))
    r = int(round(0.21875 * HR))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    m = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0
    m = ndi.binary_fill_holes(m) if False else m
    edge = m & ~cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    ys, xs = np.nonzero(edge)
    return m, np.stack([xs / HR + x0, ys / HR + y0], axis=1)


def per_edge(pts, val, ref_poly, corner_clear=1.0, min_len=3.0):
    """Split points by the straight edge of ref_poly they belong to; take each edge's median out.
    Returns (pooled residuals, [(edge length, edge angle deg, n, median, scatter, mean_abs)])."""
    ring = np.array(ref_poly.exterior.coords)
    segs = [(ring[i], ring[i + 1]) for i in range(len(ring) - 1) if np.linalg.norm(ring[i + 1] - ring[i]) >= min_len]
    res, rows = [], []
    P = np.asarray(pts, float)
    for a, b in segs:
        L = float(np.linalg.norm(b - a))
        u = (b - a) / L
        t = (P - a) @ u
        d = np.abs((P - a) @ np.array([-u[1], u[0]]))
        sel = (t > corner_clear) & (t < L - corner_clear) & (d < 0.8)
        if sel.sum() < 30:
            continue
        v = val[sel]
        med = float(np.median(v))
        res.append(v - med)
        rows.append((round(L, 1), round(math.degrees(math.atan2(u[1], u[0])) % 180, 0), int(sel.sum()), round(med, 3),
                     round(1.4826 * float(np.median(np.abs(v - med))), 3), round(float(np.abs(v - med).mean()), 3)))
    return (np.concatenate(res) if res else np.array([])), rows


def end_spacing(pts, ref_poly, corner_clear=1.0, min_len=3.0, tol=0.08):
    """Distance between consecutive needle points that lie on (within tol of) each straight edge."""
    ring = np.array(ref_poly.exterior.coords)
    out = []
    P = np.asarray(pts, float)
    for i in range(len(ring) - 1):
        a, b = ring[i], ring[i + 1]
        L = float(np.linalg.norm(b - a))
        if L < min_len:
            continue
        u = (b - a) / L
        t = (P - a) @ u
        d = np.abs((P - a) @ np.array([-u[1], u[0]]))
        sel = (t > corner_clear) & (t < L - corner_clear) & (d < tol)
        ts = np.sort(t[sel])
        gaps = np.diff(ts)
        out.extend(gaps[gaps > 0.03].tolist())
    return np.array(out)


def main():
    case = common.cases("fqs")[0]
    vec = ROOT / "out" / "h2h" / "ours" / "fqs_vector.svg"
    W_MM, H_MM = case.get("width_mm"), case.get("height_mm")
    report = {}

    # ---- stage 2 as the engine runs it
    lab, pal, (w_mm, h_mm) = D.read_svg(vec, W_MM, H_MM, set())
    lab = D.clean_tails(lab, len(pal), pal)
    ci = int(np.argmin([D.luminance(c) for c in pal]))
    comps = D.analyse_colour(lab, ci)
    F = min((c for c in comps if not c["stroke"] and c["area"] > 100), key=lambda c: c["sl"][1].start)
    off = (F["sl"][0].start, F["sl"][1].start)
    polyF = max(D.mask_to_polys(F["m"], off), key=lambda p: p.area)
    bx = polyF.bounds
    box = (bx[0] - 3, bx[1] - 3, bx[2] + 3, bx[3] + 3)
    print("F: label-map piece %.1f mm2, outline %d points, bbox %s" % (polyF.area, len(polyF.exterior.coords), np.round(bx, 2)))

    # ---- vector outline as stage 2 reads it, and sampled finely
    shapes, to_plan, _ = svg_rings(vec, W_MM, H_MM)
    shapes_f, _, _ = svg_rings(vec, W_MM, H_MM, fine=True)
    inF = lambda r: (r[:, 0].min() > bx[0] - 1 and r[:, 0].max() < bx[2] + 1 and r[:, 1].min() > bx[1] - 1 and r[:, 1].max() < bx[3] + 1)
    pickF = lambda sh: max((Polygon(r) for rgb, rings in sh for r in rings if len(r) >= 3 and inF(r)), key=lambda p: p.area)
    vecF, vecF_fine = pickF(shapes), pickF(shapes_f)
    print("vector F: %d points as stage 2 reads it (%d when every curve is sampled 64 times), area %.1f mm2" % (
        len(vecF.exterior.coords), len(vecF_fine.exterior.coords), vecF.area))

    # ---- artwork: sub-pixel 50 % contour of the customer's PNG, mapped into the plan frame the way stage 1+2 map it
    im = np.asarray(Image.open(common.image_path(case)).convert("RGB")).astype(np.float32)
    lum = im @ np.array([0.299, 0.587, 0.114], np.float32)
    navy = float(D.luminance(pal[ci]))
    white = float(np.median(np.concatenate([lum[0], lum[-1]])))
    ink = np.clip((white - lum) / (white - navy), 0, 1)
    o, sx, sy = px_to_svg_units(vec)
    cands = []
    for c in measure.find_contours(ink, 0.5):
        pts = np.stack([(c[:, 1] + 0.5) * sx + o[0], (c[:, 0] + 0.5) * sy + o[1]], axis=1)   # pixel centre j sits at j + 0.5 in vtracer's units
        pts = to_plan(pts)
        if len(pts) >= 20 and inF(pts):
            cands.append(Polygon(pts))
    artF = max(cands, key=lambda p: p.area)
    print("artwork F: 50%% contour with %d points, area %.1f mm2; source resolution %.1f px per mm" % (
        len(artF.exterior.coords), artF.area, 1.0 / (sx * (W_MM / (max(r[:, 0].max() for _, rr in shapes for r in rr) - min(r[:, 0].min() for _, rr in shapes for r in rr)) if False else sx))))

    phi_art, _ = signed_grid([artF], box)
    phi_vec, _ = signed_grid([vecF_fine], box)
    phi_vec2, _ = signed_grid([vecF], box)
    phi_poly, _ = signed_grid([polyF], box)
    dense = lambda p, step=0.03: np.array([p.exterior.interpolate(t).coords[0] for t in np.arange(0, p.exterior.length, step)])

    ref = artF.simplify(0.25)                                   # the F's straight edges
    print("reference edges of the F (artwork contour simplified 0.25 mm): %d corners" % (len(ref.exterior.coords) - 1))

    def line(tag, pts, grid, note=""):
        v = sample(grid, box, pts)
        res, rows = per_edge(pts, v, ref)
        r_all, r_edge = robust(v), robust(res) if res.size else {}
        report[tag] = dict(all=r_all, along_edges=r_edge, edge_medians=[r[3] for r in rows])
        spread = (max(r[3] for r in rows) - min(r[3] for r in rows)) if rows else float("nan")
        print("%-58s all: median %+.3f scatter %.3f p95 %.3f | along straight edges (median per edge removed): scatter %.3f mean|d| %.3f p95 %.3f max %.3f | edge medians spread %.3f %s"
              % (tag, r_all["median"], r_all["scatter"], r_all["p95"], r_edge.get("scatter", float("nan")), r_edge.get("mean_abs", float("nan")),
                 r_edge.get("p95", float("nan")), r_edge.get("max", float("nan")), spread, note))
        return rows

    print("\n--- Studio, step by step (signed distance in mm, + = outside)")
    line("1 vector outline (true curves) -> artwork edge", dense(vecF_fine), phi_art)
    line("1b vector as stage 2 samples it -> true curves", dense(vecF), phi_vec)
    line("2 label-map outline -> vector outline", dense(polyF), phi_vec2)
    line("2b label-map outline -> artwork edge", dense(polyF), phi_art)

    plan = json.loads((ROOT / "out" / "h2h" / "ours" / "fqs_stitches.json").read_text())
    blk = [c for c in plan["colours"] if tuple(c["rgb"]) == tuple(int(v) for v in pal[ci])][0]["blocks"]
    mine = [b for b in blk if bx[0] - 1 < np.array(b)[:, 0].min() and np.array(b)[:, 0].max() < bx[2] + 1
            and bx[1] - 1 < np.array(b)[:, 1].min() and np.array(b)[:, 1].max() < bx[3] + 1]
    pts = np.vstack([np.array(b) for b in mine])
    dpoly = sample(phi_poly, box, pts)
    ends = pts[np.abs(dpoly) < 0.06]
    print("Studio F: %d blocks, %d needle points, %d of them on the outline (row ends)" % (len(mine), len(pts), len(ends)))
    line("3 row ends -> label-map outline", ends, phi_poly)
    line("3b row ends -> artwork edge", ends, phi_art)
    sp = end_spacing(pts, ref, tol=0.12)
    print("   distance between neighbouring row ends along the F's straight edges: median %.3f mm, mean %.3f, p90 %.3f (n %d)" % (
        np.median(sp), sp.mean(), np.percentile(sp, 90), sp.size))
    mA, eA = paint_edge(mine, box)
    line("4 painted stitched edge -> label-map outline", eA, phi_poly)
    rowsA = line("4b painted stitched edge -> artwork edge", eA, phi_art)
    report["studio_edge_rows"] = rowsA

    # ---- Digitizer's F in the same frame (the scorer's registration of both plans to the artwork)
    fr = json.loads((ROOT / "out" / "h2h" / "frames" / "fqs.json").read_text())["sides"]
    so, st = fr["ours"], fr["theirs"]
    tplan = json.loads((ROOT / "out" / "h2h" / "theirs" / "fqs_stitches.json").read_text())
    conv = lambda b: ((np.asarray(b, float) * st["scale"] + st["shift"]) - so["shift"]) / so["scale"]
    tb = [conv(b) for c in tplan["colours"] for b in c["blocks"]]
    theirs = [b for b in tb if bx[0] - 1.5 < b[:, 0].min() and b[:, 0].max() < bx[2] + 1.5 and bx[1] - 1.5 < b[:, 1].min() and b[:, 1].max() < bx[3] + 1.5]
    tp = np.vstack(theirs)
    print("\n--- Digitizer's F in the same frame: %d blocks, %d needle points" % (len(theirs), len(tp)))
    dart = sample(phi_art, box, tp)
    # its row ends: the outermost needle points (the rows are lengthened by its pull allowance, so they lie outside the artwork edge)
    tends = tp[dart > -0.02]
    line("D3 Digitizer needle points at or beyond the artwork edge", tends, phi_art)
    spd = end_spacing(tp[dart > -0.25], ref, tol=0.5)
    print("   distance between neighbouring edge needle points along the F's straight edges: median %.3f mm, mean %.3f, p90 %.3f (n %d)" % (
        np.median(spd), spd.mean(), np.percentile(spd, 90), spd.size))
    mB, eB = paint_edge(theirs, box)
    rowsB = line("D4 Digitizer painted stitched edge -> artwork edge", eB, phi_art)
    report["digitizer_edge_rows"] = rowsB
    print("\nper straight edge (length mm, direction deg, n, median, scatter, mean|d|):")
    print("  Studio   ", rowsA)
    print("  Digitizer", rowsB)

    # stitch lengths inside the F
    for name, bl in (("Studio", mine), ("Digitizer", theirs)):
        L = np.concatenate([np.hypot(*np.diff(np.asarray(b, float), axis=0).T) for b in bl])
        print("%-9s F: %5d stitches; under 0.5 mm %.1f%%; 0.5-1.5 mm %.1f%%; median %.2f mm; thread %.0f mm" % (
            name, L.size, 100 * (L < 0.5).mean(), 100 * ((L >= 0.5) & (L < 1.5)).mean(), np.median(L), L.sum()))

    # picture: both painted edges over the artwork edge, top-right corner of the F, 8 x 8 mm
    cx, cy = bx[2] - 6.5, bx[1] - 1.5
    k = HR
    crop = lambda m: m[int((cy - box[1]) * k):int((cy - box[1] + 8) * k), int((cx - box[0]) * k):int((cx - box[0] + 8) * k)]
    tiles = []
    for m, pp, name in ((mA, pts, "Studio"), (mB, tp, "Digitizer")):
        img = np.full(crop(m).shape + (3,), 255, np.uint8)
        img[crop(m)] = (200, 210, 225)
        a = np.abs(crop(phi_art)) < 0.02
        img[a] = (230, 0, 0)
        for x, y in pp:
            u, v = int((x - cx) * k), int((y - cy) * k)
            if 0 <= u < img.shape[1] and 0 <= v < img.shape[0]:
                cv2.circle(img, (u, v), 3, (0, 0, 0), -1)
        cv2.putText(img, name + ": painted area, needle points, red = artwork edge", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
        tiles.append(img)
    Image.fromarray(np.hstack([tiles[0], np.full((tiles[0].shape[0], 8, 3), 255, np.uint8), tiles[1]])).save(OUT / "a_fqs_F_corner_points.png")
    (OUT / "a_chain_report.json").write_text(json.dumps(report, indent=1))
    print("wrote", OUT / "a_fqs_F_corner_points.png")


if __name__ == "__main__":
    main()
