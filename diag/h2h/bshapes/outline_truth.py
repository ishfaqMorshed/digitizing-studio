"""bshapes scratch: how true and how smooth are the two front ends' OUTLINES, measured against the artwork itself.

    <ED python> diag/h2h/bshapes/outline_truth.py fqs [--views name=x0,y0,x1,y1 ...]     (x, y in mm of the ink box)

Truth (nothing from either engine):
  E  = sub-pixel edge points of the original image: maxima of the colour gradient (RGB + alpha, Gaussian
       derivative, sigma 1 source pixel), refined along the gradient with a parabola. For an anti-aliased edge
       between two flat colours this is the 50 % crossing.
  C  = ordered sub-pixel contours of chosen colour pairs: the 50 % iso-line of the projection on the A->B axis,
       kept only where the pixel really is a mix of A and B. Used for corners and as the artwork's own smoothness.
Outline sets, all mapped to pixel coordinates of the ORIGINAL image and then to mm with one factor:
  D  = Digitizer's traced polygons (shapes.trace: what its stitch generators receive, before overlap and pull)
  S1 = Studio's stage-1 vector (what is visible of every SVG path)
  S2 = Studio's stage-2 working polygons (the vector re-rasterised at 16 px/mm, engine's own mask_to_polys)
"""
import argparse
import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from shapely import wkb
from shapely.affinity import affine_transform
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from skimage import measure

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-bshapes"
STEP = 0.05          # mm between outline samples
MATCH = 1.0          # mm: beyond this an outline point has no artwork edge ("extra")

PAIRS = {            # colour pairs whose 50 % iso-line is used as an ordered reference contour (RGB)
    "fqs": [((2, 20, 37), (253, 253, 253)), ((0, 79, 168), (253, 253, 253))],
    "bull": [((10, 1, 6), (250, 13, 9)), ((248, 251, 250), (10, 1, 6))],
    "saints": [((203, 205, 205), (0, 1, 0)), ((232, 7, 13), (0, 1, 0)), ((250, 190, 21), (0, 1, 0)), ((0, 1, 0), (255, 255, 255))],
    "tiger": [((4, 8, 7), (253, 253, 253)), ((4, 8, 7), (250, 113, 15))],
}


def load_art(case):
    im = ImageOps.exif_transpose(Image.open(common.image_path(case))).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3] / 255.0
    rgb = a[..., :3] * alpha[..., None] + 255.0 * (1 - alpha[..., None])
    # ink box and mm per pixel exactly as h2h/score.py target()
    if a[..., 3].min() > 250:
        border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
        bg = np.median(border, axis=0)
        ink = ~(np.abs(a[..., :3] - bg).max(axis=2) <= 40)
    else:
        ink = alpha >= 0.5
    ys, xs = np.nonzero(ink)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    w_mm, h_mm = case.get("width_mm"), case.get("height_mm")
    mm = min(w_mm / (x1 - x0), h_mm / (y1 - y0)) if (w_mm and h_mm) else (w_mm / (x1 - x0) if w_mm else h_mm / (y1 - y0))
    return rgb, alpha, (x0, y0, x1, y1), mm


def edge_points(rgb, alpha, sigma=1.0, weak=20.0):
    """Sub-pixel colour-edge points. Returns xy (continuous pixel coords, pixel i covers [i, i+1)),
    unit gradient direction, and the step height (colour units) the edge stands for."""
    ch = np.dstack([rgb, alpha[..., None] * 255.0]).astype(np.float32)
    gxx = gyy = gxy = 0.0
    for i in range(ch.shape[2]):
        gx = ndi.gaussian_filter(ch[..., i], sigma, order=(0, 1))
        gy = ndi.gaussian_filter(ch[..., i], sigma, order=(1, 0))
        gxx, gyy, gxy = gxx + gx * gx, gyy + gy * gy, gxy + gx * gy
    lam = 0.5 * (gxx + gyy + np.sqrt((gxx - gyy) ** 2 + 4 * gxy ** 2))
    mag = np.sqrt(np.maximum(lam, 0))
    th = 0.5 * np.arctan2(2 * gxy, gxx - gyy)
    dx, dy = np.cos(th), np.sin(th)
    step_of = sigma * np.sqrt(2 * np.pi) * 1.08          # peak response -> step height (1.08: source edges are ~0.4 px soft)
    cand = mag * step_of > weak
    ys, xs = np.nonzero(cand)
    ux, uy = dx[ys, xs], dy[ys, xs]
    m0 = mag[ys, xs]
    mp = ndi.map_coordinates(mag, [ys + uy, xs + ux], order=1, mode="nearest")
    mn = ndi.map_coordinates(mag, [ys - uy, xs - ux], order=1, mode="nearest")
    keep = (m0 >= mp) & (m0 > mn)
    den = mn - 2 * m0 + mp
    off = np.where(np.abs(den) > 1e-9, 0.5 * (mn - mp) / den, 0.0)
    keep &= np.abs(off) <= 0.6
    xy = np.column_stack([xs + 0.5 + off * ux, ys + 0.5 + off * uy])[keep]
    return xy, np.column_stack([ux, uy])[keep], (m0 * step_of)[keep]


def pair_contours(rgb, A, B, mmpp, min_len=2.0, resid_max=28.0):
    """Ordered 50 % iso-lines between flat colours A and B (continuous pixel coords)."""
    A, B = np.array(A, np.float32), np.array(B, np.float32)
    ab = B - A
    t = ((rgb - A) @ ab) / float(ab @ ab)
    resid = np.linalg.norm(rgb - A - t[..., None] * ab, axis=2)
    out = []
    for c in measure.find_contours(t, 0.5):
        r = ndi.map_coordinates(resid, [c[:, 0], c[:, 1]], order=1, mode="nearest")
        # the neighbourhood must really be A on one side and B on the other
        ok = r < resid_max
        gy = ndi.map_coordinates(ndi.gaussian_filter(t, 1.0, order=(1, 0)), [c[:, 0], c[:, 1]], order=1)
        gx = ndi.map_coordinates(ndi.gaussian_filter(t, 1.0, order=(0, 1)), [c[:, 0], c[:, 1]], order=1)
        ok &= np.hypot(gx, gy) > 0.15                      # a real A|B step (full step = about 0.37 per px at sigma 1)
        xy = np.column_stack([c[:, 1] + 0.5, c[:, 0] + 0.5])
        closed = np.allclose(c[0], c[-1]) and ok.all()
        if closed:
            if _length(xy) * mmpp >= min_len:
                out.append((xy, True))
            continue
        idx = np.nonzero(ok)[0]
        if not len(idx):
            continue
        for run in np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1):
            seg = xy[run]
            if len(seg) > 5 and _length(seg) * mmpp >= min_len:
                out.append((seg, False))
    return out


def _length(xy):
    return float(np.hypot(*np.diff(xy, axis=0).T).sum())


def resample(xy, step, closed):
    """Points every `step` along a polyline (closed: ring without the repeated last point)."""
    p = np.asarray(xy, float)
    if closed and not np.allclose(p[0], p[-1]):
        p = np.vstack([p, p[:1]])
    seg = np.hypot(*np.diff(p, axis=0).T)
    keep = np.concatenate([[True], seg > 1e-9])
    p = p[keep]
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    L = s[-1]
    if L < step * 4:
        return None, L
    n = max(4, int(round(L / step)))
    t = np.linspace(0, L, n, endpoint=not closed) if closed else np.linspace(0, L, n + 1)
    return np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]), L


def gauss_ring(p, sigma_pts, closed):
    if sigma_pts < 0.3:
        return p
    mode = "wrap" if closed else "nearest"
    return np.column_stack([ndi.gaussian_filter1d(p[:, i], sigma_pts, mode=mode) for i in range(2)])


def turning(p, closed):
    d = np.diff(np.vstack([p, p[:1]]) if closed else p, axis=0)
    a = np.arctan2(d[:, 1], d[:, 0])
    th = np.diff(np.concatenate([a, a[:1]]) if closed else a)
    th = (th + np.pi) % (2 * np.pi) - np.pi
    return np.degrees(th), float(np.hypot(d[:, 0], d[:, 1]).sum())


def smoothness(lines, ds=0.1, sig=0.25):
    """lines: [(xy mm, closed)]. Turning statistics of the outlines themselves."""
    T = Ts = L = Ls = infl = Tc = plain_len = 0.0
    dev, plain = [], []
    for xy, closed in lines:
        p, length = resample(xy, ds, closed)
        if p is None or length < 2.0:
            continue
        th, l1 = turning(p, closed)
        ps = gauss_ring(p, sig / ds, closed)
        ths, l2 = turning(ps, closed)
        T, Ts, L, Ls = T + np.abs(th).sum(), Ts + np.abs(ths).sum(), L + l1, Ls + l2
        big = th[np.abs(th) > 1.0]
        infl += float((np.sign(big[1:]) != np.sign(big[:-1])).sum()) if len(big) > 1 else 0.0
        d = np.hypot(*(p - ps).T)
        dev.append(d)
        # away from corners: where the SMOOTHED outline turns less than 25 degrees over +-0.4 mm
        k = int(round(0.4 / ds))
        if closed and len(ps) > 4 * k:
            a, b = ps - np.roll(ps, k, 0), np.roll(ps, -k, 0) - ps
            ang = np.degrees(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
            calm = ndi.maximum_filter1d(ang, 2 * k + 1, mode="wrap") < 25
            plain.append(d[calm])
            plain_len += float(calm.sum()) * ds
            thc = th[calm]
            Tc += float(np.abs(thc).sum())
    dev = np.concatenate(dev) if dev else np.zeros(1)
    pl = np.concatenate(plain) if plain else np.zeros(1)
    return dict(length_mm=round(L, 1), turn_deg_per_mm=round(T / max(L, 1e-9), 2), noise_turn_deg_per_mm=round((T - Ts) / max(L, 1e-9), 2),
                inflections_per_mm=round(infl / max(L, 1e-9), 3), rough_pct=round(100 * (L / max(Ls, 1e-9) - 1), 3),
                wobble_med_um=round(1000 * float(np.median(dev)), 1), wobble_p95_um=round(1000 * float(np.percentile(dev, 95)), 1),
                calm_share=round(plain_len / max(L, 1e-9), 3), calm_wobble_rms_um=round(1000 * float(np.sqrt((pl ** 2).mean())), 1),
                calm_wobble_p95_um=round(1000 * float(np.percentile(pl, 95)), 1), calm_turn_deg_per_mm=round(Tc / max(plain_len, 1e-9), 2))


def rings_of(polys):
    out = []
    for p in polys:
        p = orient(p, 1.0)
        for r in [p.exterior] + list(p.interiors):
            out.append(np.asarray(r.coords)[:-1])
    return out


def sample_rings(rings, step=STEP):
    """-> points, outward normals (away from the shape's material)."""
    P, N = [], []
    for r in rings:
        p, L = resample(r, step, True)
        if p is None:
            continue
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-12)[:, None]
        P.append(p)
        N.append(np.column_stack([t[:, 1], -t[:, 0]]))
    return np.vstack(P), np.vstack(N)


def match(P, N, tree, E, G, shift=(0.0, 0.0), k=8):
    """Signed distance (mm) from each outline point to the artwork edge, measured across the edge.
    + = the artwork edge lies outside the outline (the shape was traced too small)."""
    Q = P + np.asarray(shift)
    d, idx = tree.query(Q, k=k, distance_upper_bound=MATCH)
    s = np.full(len(Q), np.nan)
    for j in range(k):
        ok = np.isnan(s) & np.isfinite(d[:, j])
        if not ok.any():
            continue
        i = idx[ok, j]
        g = G[i]
        align = (g * N[ok]).sum(1)
        good = np.abs(align) >= 0.6
        perp = ((E[i] - Q[ok]) * g).sum(1) * np.sign(align)
        sel = np.nonzero(ok)[0][good]
        s[sel] = perp[good]
    return s


def fit_shift(P, N, tree, E, G, iters=3):
    t = np.zeros(2)
    for _ in range(iters):
        Q = P + t
        d, idx = tree.query(Q, k=1, distance_upper_bound=0.5)
        ok = np.isfinite(d)
        g = G[idx[ok]]
        ok2 = np.abs((g * N[ok]).sum(1)) >= 0.6
        g = g[ok2]
        r = ((E[idx[ok]][ok2] - Q[ok][ok2]) * g).sum(1)
        keep = np.abs(r) < 0.3
        A, b = g[keep], r[keep]
        dt, *_ = np.linalg.lstsq(A, b, rcond=None)
        t = t + dt
    return t


def stats(s):
    ok = np.isfinite(s)
    v = s[ok]
    a = np.abs(v)
    med = float(np.median(v))
    return dict(samples=int(len(s)), no_artwork_edge_pct=round(100 * float((~ok).mean()), 2), mean_abs_mm=round(float(a.mean()), 4),
                median_abs_mm=round(float(np.median(a)), 4), p95_abs_mm=round(float(np.percentile(a, 95)), 4),
                signed_median_mm=round(med, 4), scatter_mm=round(1.4826 * float(np.median(np.abs(v - med))), 4),
                p95_about_median_mm=round(float(np.percentile(np.abs(v - med), 95)), 4),
                over_0p1_pct=round(100 * float((a > 0.1).mean()), 2), over_0p2_pct=round(100 * float((a > 0.2).mean()), 2))


def load_sets(name, mmpp, front=None):
    """-> {D, S1, S2}: lists of shapely polygons in mm of the original image (x_mm = pixel * mmpp)."""
    sets = {}
    f = OUT / ((front or name) + "_front.pkl")
    if f.exists():
        res = pickle.load(open(f, "rb"))
        sx = res["src_wh"][0] / res["work_wh"][0] * 10.0 * mmpp
        sy = res["src_wh"][1] / res["work_wh"][1] * 10.0 * mmpp
        tr = [sx, 0, 0, sy, res["crop_xy"][0] * mmpp, res["crop_xy"][1] * mmpp]
        by = {}
        for c, p in res["traced"]:
            by.setdefault(c, []).append(affine_transform(p, tr))
        sets["D"] = [q for ps in by.values() for q in _polys(unary_union(ps))]
        sets["_D_meta"] = dict(mm_per_px=res["mm_per_px"], smooth=res["smooth"])
    f = OUT / (name + "_studio.pkl")
    if f.exists():
        st = pickle.load(open(f, "rb"))
        for key in ("s1", "s2"):
            polys = []
            for _rgb, ws in st[key]:
                polys += [affine_transform(wkb.loads(w), [mmpp, 0, 0, mmpp, 0, 0]) for w in ws]
            sets[key.upper()] = [p for p in polys if p.area > 0.01]
    return sets


def _polys(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


def corners_of(lines, ds=0.05, arm=0.3, min_turn=50.0):
    """Sharp corners of the reference contours: the turn between the directions `arm` mm before and after
    a point exceeds min_turn degrees (local maximum). Returns corner points and the other (plain) points."""
    C, plain, turns = [], [], []
    k = int(round(arm / ds))
    for xy, closed in lines:
        p, L = resample(xy, ds, closed)
        if p is None or len(p) < 4 * k:
            continue
        if closed:
            a, b = p - np.roll(p, k, 0), np.roll(p, -k, 0) - p
            valid = np.ones(len(p), bool)
        else:
            a, b = np.zeros_like(p), np.zeros_like(p)
            a[k:], b[:-k] = p[k:] - p[:-k], p[k:] - p[:-k]
            valid = np.zeros(len(p), bool)
            valid[k:-k] = True
        ang = np.degrees(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
        ang[~valid] = 0
        mx = ndi.maximum_filter1d(ang, 2 * k + 1, mode="wrap" if closed else "nearest")
        is_c = (ang >= min_turn) & (ang == mx)
        near_c = ndi.maximum_filter1d(is_c.astype(np.uint8), 4 * k + 1, mode="wrap" if closed else "nearest") > 0
        C.append(p[is_c])
        turns.append(ang[is_c])
        plain.append(p[valid & ~near_c])
    return (np.vstack(C) if C else np.zeros((0, 2))), (np.vstack(plain) if plain else np.zeros((0, 2))), (np.concatenate(turns) if turns else np.zeros(0))


def draw_view(name, tag, box, rgb, mmpp, sets, E, lines, ppm=90):
    """Close-up: the artwork enlarged, the sub-pixel truth (white dots), D red, S1 blue, S2 green."""
    x0, y0, x1, y1 = box
    W, H = int((x1 - x0) * ppm), int((y1 - y0) * ppm)
    M = np.float32([[ppm * mmpp, 0, -x0 * ppm], [0, ppm * mmpp, -y0 * ppm]])
    # pixel centres: source pixel i covers [i, i+1) -> shift by half a pixel for warpAffine's centre convention
    M[0, 2] += 0.5 * ppm * mmpp - 0.5
    M[1, 2] += 0.5 * ppm * mmpp - 0.5
    img = cv2.warpAffine(np.clip(rgb, 0, 255).astype(np.uint8)[..., ::-1], M, (W, H), flags=cv2.INTER_NEAREST, borderValue=(221, 221, 221))
    img = (255 - (255 - img.astype(np.float32)) * 0.45).astype(np.uint8)
    panels = []
    cols = {"D": (0, 0, 230), "S1": (230, 90, 0), "S2": (0, 150, 0)}
    for key in ("D", "S1", "S2"):
        if key not in sets:
            continue
        can = img.copy()
        for p in sets[key]:
            if not p.intersects(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])):
                continue
            for r in [p.exterior] + list(p.interiors):
                pts = (np.asarray(r.coords) - [x0, y0]) * ppm
                cv2.polylines(can, [np.round(pts * 16).astype(np.int32)], True, cols[key], 1, cv2.LINE_AA, shift=4)
                for q in pts:
                    if 0 <= q[0] < W and 0 <= q[1] < H:
                        cv2.circle(can, (int(round(q[0] * 16)), int(round(q[1] * 16))), 2 * 16, cols[key], -1, cv2.LINE_AA, shift=4)
        inside = (E[:, 0] >= x0) & (E[:, 0] < x1) & (E[:, 1] >= y0) & (E[:, 1] < y1)
        for q in (E[inside] - [x0, y0]) * ppm:
            cv2.circle(can, (int(round(q[0] * 16)), int(round(q[1] * 16))), int(1.3 * 16), (0, 0, 0), -1, cv2.LINE_AA, shift=4)
        label = {"D": "Digitizer shapes (trace)", "S1": "Studio stage-1 vector", "S2": "Studio stage-2 polygons (16 px/mm)"}[key]
        cv2.rectangle(can, (0, 0), (W, 22), (255, 255, 255), -1)
        cv2.putText(can, label + "   black dots = artwork edge (sub-pixel)", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
        panels.append(can)
    sheet = np.hstack([np.hstack([p, np.full((H, 6, 3), 255, np.uint8)]) for p in panels])
    path = OUT / ("%s__ot_%s.png" % (name, tag))
    cv2.imwrite(str(path), sheet)
    return path


def run(name, views, boxes_in=None, front=None):
    case = [c for c in common.cases() if c["name"] == name][0]
    rgb, alpha, (bx0, by0, bx1, by1), mmpp = load_art(case)
    exy, eg, estep = edge_points(rgb, alpha)
    E = exy * mmpp
    tree = cKDTree(E)
    strong = estep >= 60.0
    sets = load_sets(name, mmpp, front)
    if front:
        sets = {k: v for k, v in sets.items() if k in ("D", "_D_meta")}
    meta = sets.pop("_D_meta", {})
    lines = []
    for A, B in PAIRS.get(name, []):
        lines += [(xy * mmpp, closed) for xy, closed in pair_contours(rgb, A, B, mmpp)]
    boxes = {t: [b[0] + bx0 * mmpp, b[1] + by0 * mmpp, b[2] + bx0 * mmpp, b[3] + by0 * mmpp] for t, b in (boxes_in or {}).items()}
    report = dict(case=name, mm_per_px=round(mmpp, 5), source_px_per_mm=round(1 / mmpp, 2), edge_points=int(len(E)), strong_edge_points=int(strong.sum()),
                  digitizer=meta, sets={})
    # cross-check of the two truths: reference contour points against the gradient-maximum points
    if lines:
        ref = np.vstack([resample(xy, 0.05, cl)[0] for xy, cl in lines if resample(xy, 0.05, cl)[0] is not None])
        d, _ = tree.query(ref, k=1)
        report["truth_cross_check"] = dict(ref_contour_mm=round(float(sum(_length(xy) for xy, _ in lines)), 1),
                                           median_gap_mm=round(float(np.median(d)), 4), p95_gap_mm=round(float(np.percentile(d, 95)), 4))
        report["artwork_contours"] = smoothness(lines)
        C, plain, cturn = corners_of(lines)
    for key, polys in sets.items():
        rings = rings_of(polys)
        P, N = sample_rings(rings)
        raw = stats(match(P, N, tree, E, eg))
        t = fit_shift(P, N, tree, E, eg)
        s = match(P, N, tree, E, eg, t)
        st = stats(s)
        st["fitted_shift_mm"] = [round(float(v), 4) for v in t]
        st["raw_before_shift"] = {k: raw[k] for k in ("mean_abs_mm", "p95_abs_mm", "signed_median_mm")}
        # artwork edges that no outline follows (strong edges only)
        ptree = cKDTree(P + t)
        dl, _ = ptree.query(E[strong], k=1)
        st["artwork_edge_without_outline_pct"] = dict(over_0p3mm=round(100 * float((dl > 0.3).mean()), 2), over_1mm=round(100 * float((dl > 1.0).mean()), 2))
        st["polygons"] = len(polys)
        st["vertices_per_mm"] = round(sum(len(r) for r in rings) / max(1e-9, sum(_length(np.vstack([r, r[:1]])) for r in rings)), 2)
        seg = np.concatenate([np.hypot(*np.diff(np.vstack([r, r[:1]]), axis=0).T) for r in rings])
        st["segments_under_0p2mm_pct"] = round(100 * float((seg < 0.2).mean()), 1)
        st["smoothness"] = smoothness([(r, True) for r in rings])
        st["boxes"] = {}
        for tag, bx in boxes.items():
            inb = (P[:, 0] >= bx[0]) & (P[:, 0] < bx[2]) & (P[:, 1] >= bx[1]) & (P[:, 1] < bx[3])
            if inb.sum() > 50:
                b = stats(s[inb])
                st["boxes"][tag] = {k: b[k] for k in ("samples", "mean_abs_mm", "p95_abs_mm", "signed_median_mm", "scatter_mm", "p95_about_median_mm", "over_0p1_pct")}
        if lines and len(C):
            dc, _ = ptree.query(C, k=1)
            dp, _ = ptree.query(plain, k=1)
            st["corners"] = dict(n=int(len(C)), plain_median_mm=round(float(np.median(dp)), 4), corner_median_mm=round(float(np.median(dc)), 4),
                                 corner_p90_mm=round(float(np.percentile(dc, 90)), 4), corner_max_mm=round(float(dc.max()), 3),
                                 corners_cut_over_0p15mm_pct=round(100 * float((dc > 0.15).mean()), 1),
                                 sharp_n=int((cturn >= 100).sum()),
                                 sharp_median_mm=round(float(np.median(dc[cturn >= 100])), 4) if (cturn >= 100).any() else None,
                                 sharp_p90_mm=round(float(np.percentile(dc[cturn >= 100], 90)), 4) if (cturn >= 100).any() else None)
        report["sets"][key] = st
    for tag, box in views.items():
        box = [box[0] + bx0 * mmpp, box[1] + by0 * mmpp, box[2] + bx0 * mmpp, box[3] + by0 * mmpp]
        print("view", draw_view((front or name), tag, box, rgb, mmpp, sets, E, lines))
    (OUT / ((front or name) + "_outline_truth.json")).write_text(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--views", nargs="*", default=[])
    ap.add_argument("--boxes", nargs="*", default=[])
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--front", default=None, help="another Digitizer front-end pickle (a trial) instead of <case>_front.pkl")
    a = ap.parse_args()
    boxes = {}
    for v in a.boxes:
        tag, box = v.split("=")
        boxes[tag] = [float(x) for x in box.split(",")]
    views = {}
    for v in a.views:
        tag, box = v.split("=")
        views[tag] = [float(x) for x in box.split(",")]
    rep = run(a.case, views, boxes, a.front)
    if not a.quiet:
        print(json.dumps(rep, indent=1))
