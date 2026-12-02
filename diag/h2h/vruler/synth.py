#!/usr/bin/env python3
"""Synthetic artwork + stitch plans with KNOWN truth, for auditing the head-to-head ruler (checker: vruler).

    .venv/bin/python diag/h2h/vruler/synth.py

Writes under out/h2h/x-vruler/synth/:
    art/<case>.png                      the "customer artwork" (anti-aliased, 12 px per mm)
    <variant>/<case>_stitches.json      a stitch plan in the neutral form score.py reads (mm, y down)
    <variant>/<case>.dst                the same plan as a Tajima file (production numbers are read from it)
    cases.json                          every (case, variant) with the truth worked out from the geometry

Nothing here comes from either engine: the plans are written by this file's own small "perfect digitizer"
(scan-line rows whose ends lie exactly on the outline + a running stitch exactly on the outline).
Everything is geometry: nothing here has been sewn.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pyembroidery as pe
from PIL import Image
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h" / "x-vruler" / "synth"
SRC_PPM = 12            # artwork resolution, px per mm (the real cases are 3.6 to 24)
MARGIN = 5.0            # page round the shape, mm
PAGE = (254, 254, 254)
RED, BLUE, BLACK, GREY = (200, 30, 40), (30, 60, 200), (5, 5, 5), (102, 102, 102)
CREAM, WHITE = (244, 238, 221), (255, 255, 255)
PLAN_SHIFT = np.array([100.0, 50.0])     # plans live somewhere else: the ruler has to register them


# ------------------------------------------------------------------ shapes (mm, y down)
def shape(name):
    if name == "square":
        return box(0, 0, 30, 30)
    if name == "circle":
        return Point(15, 15).buffer(15, 64)
    if name == "ring":
        return Point(15, 15).buffer(15, 64).difference(Point(15, 15).buffer(8, 64))
    if name == "letter":            # a block capital R, 30 mm high, 5 mm strokes, with a counter and a diagonal leg
        stem = box(0, 0, 5, 30)
        bowl = unary_union([box(4, 0, 10, 16), Point(10, 8).buffer(8, 64)]).difference(
            unary_union([box(5, 5, 10, 11), Point(10, 8).buffer(3, 64)]))
        leg = Polygon([(7, 15.5), (12, 15.5), (20, 30), (15, 30)])
        return unary_union([stem, bowl, leg]).buffer(0)
    raise KeyError(name)


def missing_piece(name):
    """A known part to leave unstitched."""
    if name == "square":
        return box(15, 10, 31, 20)
    if name in ("circle", "ring"):
        a = np.radians(np.linspace(-30, 30, 61))
        return Polygon([(15, 15)] + [(15 + 40 * math.cos(t), 15 + 40 * math.sin(t)) for t in a])
    return Polygon([(6, 15.5), (13, 15.5), (22, 31), (13, 31)])        # the leg of the R


# ------------------------------------------------------------------ artwork
def raster(layers, bounds, transparent=False, page=PAGE, name=None):
    """layers: [(polygon or multipolygon, rgb)], painted in order. Anti-aliased by 8x supersampling."""
    x0, y0, x1, y1 = bounds
    ss = 8
    W, H = int(round((x1 - x0 + 2 * MARGIN) * SRC_PPM)), int(round((y1 - y0 + 2 * MARGIN) * SRC_PPM))
    rgb = np.empty((H, W, 3), np.float32)
    rgb[:] = page
    alpha = np.zeros((H, W), np.float32)
    for geom, col in layers:
        m = np.zeros((H * ss, W * ss), np.uint8)
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for p in polys:
            def ring(r):
                a = (np.array(r.coords) - [x0 - MARGIN, y0 - MARGIN]) * SRC_PPM * ss
                return np.round(a * 256).astype(np.int32)
            cv2.fillPoly(m, [ring(p.exterior)], 255, shift=8)
            for h in p.interiors:
                cv2.fillPoly(m, [ring(h)], 0, shift=8)
        cov = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        rgb = rgb * (1 - cov[..., None]) + np.array(col, np.float32) * cov[..., None]
        alpha = np.maximum(alpha, cov)
    if transparent:
        base = np.empty((H, W, 4), np.uint8)
        base[..., :3] = np.clip(np.round(rgb_over(layers, bounds, W, H)), 0, 255)
        base[..., 3] = np.clip(np.round(alpha * 255), 0, 255)
        im = Image.fromarray(base, "RGBA")
    else:
        im = Image.fromarray(np.clip(np.round(rgb), 0, 255).astype(np.uint8), "RGB")
    (OUT / "art").mkdir(parents=True, exist_ok=True)
    im.save(OUT / "art" / (name + ".png"))
    return "out/h2h/x-vruler/synth/art/%s.png" % name


def rgb_over(layers, bounds, W, H):
    """Un-premultiplied colour for a transparent sheet (colour of the top-most layer, no page mixed in)."""
    x0, y0, x1, y1 = bounds
    rgb = np.empty((H, W, 3), np.float32)
    rgb[:] = layers[0][1]
    for geom, col in layers[1:]:
        m = np.zeros((H, W), np.uint8)
        for p in ([geom] if geom.geom_type == "Polygon" else list(geom.geoms)):
            for ring, val in [(p.exterior, 255)] + [(h, 0) for h in p.interiors]:
                a = (np.array(ring.coords) - [x0 - MARGIN, y0 - MARGIN]) * SRC_PPM
                cv2.fillPoly(m, [np.round(a * 256).astype(np.int32)], val, shift=8)
        rgb[cv2.dilate(m, np.ones((3, 3), np.uint8)) > 127] = col        # one pixel wider, so the soft edge keeps its colour
    return rgb


# ------------------------------------------------------------------ the "perfect digitizer"
def intervals(poly, y):
    g = poly.intersection(LineString([(poly.bounds[0] - 1, y), (poly.bounds[2] + 1, y)]))
    segs = [g] if g.geom_type == "LineString" else [s for s in getattr(g, "geoms", []) if s.geom_type == "LineString"]
    return sorted((min(s.coords[0][0], s.coords[-1][0]), max(s.coords[0][0], s.coords[-1][0])) for s in segs if s.length > 1e-6)


def columns(poly, pitch):
    """Scan-line rows grouped into runs that can be sewn back and forth without leaving the shape."""
    x0, y0, x1, y1 = poly.bounds
    n = max(1, int(round((y1 - y0) / pitch)))
    ys = y0 + (np.arange(n) + 0.5) * ((y1 - y0) / n)
    done, live, prev = [], {}, []
    for y in ys:
        cur = intervals(poly, y)
        nxt = {}
        for i, (a, b) in enumerate(cur):
            over = [j for j, (c, d) in enumerate(prev) if min(b, d) - max(a, c) > 1e-6]
            back = [k for k, (c, d) in enumerate(cur) if over and min(prev[over[0]][1], d) - max(prev[over[0]][0], c) > 1e-6]
            if len(over) == 1 and len(back) == 1 and over[0] in live:
                col = live.pop(over[0])
            else:
                col = []
                done.append(col)
            col.append((float(y), a, b))
            nxt[i] = col
        live, prev = nxt, cur
    return [c for c in done if c]


def row_points(a, b, y, j, stitch):
    xs = [a]
    k0 = math.floor(a / stitch) - 1
    for k in range(k0, int(math.ceil(b / stitch)) + 2):
        x = (k + (j % 3) / 3.0) * stitch
        if a + 0.6 < x < b - 0.6:
            xs.append(x)
    xs.append(b)
    return [[x, y] for x in xs]


def fill(poly, pitch=0.4, stitch=3.0, style="rows", saw=0.0, gaps=()):
    """Blocks (lists of needle points) that fill poly. Row ends lie exactly on the outline.
    style "rows": every row has its own two ends, joined by a short stitch along the edge.
    style "zig":  a row and its slanted return share both end points (one edge point per pitch, no turn stitch).
    saw: every other row ends this much short of the outline (row-end saw-tooth).
    gaps: [(x, y)] places where one row is interrupted for 0.6 mm (a known pinhole each)."""
    blocks = []
    for col in columns(poly, pitch):
        pts, blk = [], []
        for j, (y, a, b) in enumerate(col):
            if saw and j % 2 and b - a > 4 * saw:
                a, b = a + saw, b - saw
            if style == "rows":
                p = row_points(a, b, y, j, stitch)
                if j % 2:
                    p = p[::-1]
                cut = [g for g in gaps if abs(g[1] - y) < pitch / 2 and a + 1 < g[0] < b - 1]
                if cut:
                    gx = cut[0][0]
                    left = [q for q in p if q[0] <= gx - 0.3] + [[gx - 0.3, y]]
                    right = [[gx + 0.3, y]] + [q for q in p if q[0] >= gx + 0.3]
                    if j % 2:
                        left, right = sorted(left, key=lambda q: -q[0]), sorted(right, key=lambda q: -q[0])
                        first, second = right, left
                    else:
                        left, right = sorted(left, key=lambda q: q[0]), sorted(right, key=lambda q: q[0])
                        first, second = left, right
                    pts += first
                    blk.append(pts)
                    pts = list(second)
                else:
                    pts += p
            else:
                p = row_points(a, b, y, j, stitch)
                pts += p
                if j + 1 < len(col):
                    y2, a2, b2 = col[j + 1]
                    if saw and (j + 1) % 2 and b2 - a2 > 4 * saw:
                        a2 = a2 + saw
                    n = max(1, int(math.ceil(math.hypot(b - a2, y2 - y) / stitch)))
                    pts += [[b + (a2 - b) * t / n, y + (y2 - y) * t / n] for t in range(1, n)]
        blk.append(pts)
        blocks += [b for b in blk if len(b) > 1]
    return blocks


def ring_points(ring, step, amp=0.0):
    """Needle points along a closed ring every <= step mm, corners kept. amp: zig-zag of +-amp across the line
    (needle points alternately amp outside / amp inside every 'step' mm: a saw-tooth of 2*amp peak to peak)."""
    c = np.array(ring.coords)[:-1]
    n = len(c)
    seg = np.roll(c, -1, axis=0) - c
    L = np.hypot(seg[:, 0], seg[:, 1])
    ang = np.arctan2(seg[:, 1], seg[:, 0])
    turn = np.abs((ang - np.roll(ang, 1) + np.pi) % (2 * np.pi) - np.pi)
    corner = np.nonzero(turn > math.radians(20))[0]
    cum = np.concatenate([[0], np.cumsum(L)])
    total = cum[-1]
    marks = sorted(set([0.0] + [float(cum[i]) for i in corner]))
    pos = []
    for a, b in zip(marks, marks[1:] + [total + marks[0]]):
        k = max(1, int(math.ceil((b - a) / step - 1e-9)))
        if amp:
            k += k % 2                                   # whole teeth between corners
        pos += [a + (b - a) * t / k for t in range(k)]
    out = []
    ccw = ring.is_ccw
    for i, s in enumerate(pos):
        s = s % total
        j = min(n - 1, int(np.searchsorted(cum, s, side="right") - 1))
        t = (s - cum[j]) / max(L[j], 1e-12)
        p = c[j] + seg[j] * t
        if amp:
            nx, ny = seg[j][1] / L[j], -seg[j][0] / L[j]         # right-hand normal
            sgn = 1 if i % 2 == 0 else -1
            if any(abs(s - m) < 1e-9 for m in marks):
                sgn = 0                                          # corners stay on the line
            p = p + np.array([nx, ny]) * amp * sgn * (1 if ccw else -1)
        out.append([float(p[0]), float(p[1])])
    return out + [out[0]]


def outline(poly, step=0.8, amp=0.0):
    polys = [poly] if poly.geom_type == "Polygon" else list(poly.geoms)
    blocks = []
    for p in polys:
        for r in [p.exterior] + list(p.interiors):
            blocks.append(ring_points(r, step, amp))
    return blocks


def perfect(poly, pitch=None, style="rows", run=True, saw_run=0.0, saw_row=0.0, inset=0.10, gaps=()):
    """Fill + (optional) outline run. With a run the fill ends 'inset' short so the run alone makes the edge
    (and its rows are 0.3 mm apart, so no slit can open between the last row and the run)."""
    blocks = []
    if pitch is None:
        pitch = 0.3 if run else 0.4
    inner = poly.buffer(-inset, join_style=2) if (run and inset) else poly
    if not inner.is_empty:
        for p in ([inner] if inner.geom_type == "Polygon" else list(inner.geoms)):
            blocks += fill(p, pitch, style=style, saw=saw_row, gaps=gaps)
    if run:
        blocks += outline(poly, 0.4 if saw_run else 0.8, saw_run)
    return blocks


def satin(x0, y0, x1, y1, spacing=0.4):
    """A horizontal satin column: zig-zag between the long sides."""
    n = int(round((x1 - x0) / (spacing / 2.0)))      # needle points on one side are 'spacing' apart
    pts = []
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        pts.append([x, y0 if i % 2 == 0 else y1])
    return [pts]


# ------------------------------------------------------------------ writing
def write_plan(variant, case, colours, shift=PLAN_SHIFT, scale=1.0):
    d = OUT / variant
    d.mkdir(parents=True, exist_ok=True)
    cols = []
    for c in colours:
        blocks = [[[round(float(x) * scale + shift[0], 3), round(float(y) * scale + shift[1], 3)] for x, y in b] for b in c["blocks"] if len(b) > 1]
        e = dict(rgb=list(c["rgb"]), name=c.get("name", ""), blocks=blocks)
        if "art_rgb" in c:
            e["art_rgb"] = list(c["art_rgb"])
        cols.append(e)
    (d / (case + "_stitches.json")).write_text(json.dumps(dict(colours=cols)))
    pat = pe.EmbPattern()
    first = True
    for ci, c in enumerate(cols):
        if ci:
            pat.add_command(pe.COLOR_CHANGE)
        for b in c["blocks"]:
            if not first:
                pat.add_command(pe.TRIM)
            pat.add_stitch_absolute(pe.JUMP, b[0][0] * 10, b[0][1] * 10)
            for x, y in b:
                pat.add_stitch_absolute(pe.STITCH, x * 10, y * 10)
            first = False
    pat.add_command(pe.TRIM)
    pat.add_command(pe.END)
    pe.write_dst(pat, str(d / (case + ".dst")))
    return cols


def plan_stats(cols):
    """Production truth straight from the plan (before the file's 0.1 mm rounding)."""
    steps, sizes = [], []
    for c in cols:
        for b in c["blocks"]:
            a = np.array(b)
            steps += list(np.hypot(*np.diff(a, axis=0).T))
            sizes.append(len(a))
    steps = np.array(steps)
    return dict(stitches=int(sum(sizes)), blocks=len(sizes), trims=len(sizes), colour_changes=len(cols) - 1,
                short_stitch_pct=round(100 * float((steps < 0.5).mean()), 2), longest_stitch_mm=round(float(steps.max()), 2),
                tiny_blocks=int(sum(1 for s in sizes if s <= 12)))


def lab(rgb):
    v = cv2.cvtColor(np.array([[rgb]], np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)[0, 0]
    return np.array([v[0] * 100 / 255.0, v[1] - 128, v[2] - 128])


def de(a, b):
    return float(np.linalg.norm(lab(a) - lab(b)))


def edge_truth(art, sew, d=1.0):
    """Share of the artwork outline with no stitched outline within d mm, and the other way round (%)."""
    ab, sb = art.boundary, sew.boundary
    lost = ab.difference(sb.buffer(d)).length / ab.length if not sew.is_empty else 1.0
    extra = sb.difference(ab.buffer(d)).length / sb.length if not sew.is_empty else 0.0
    return round(100 * lost, 2), round(100 * extra, 2)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases = []

    def add(case, variant, image, width, cols, truth, note=""):
        st = plan_stats(cols)
        cases.append(dict(name=case, variant=variant, image=image, width_mm=width, truth=truth, plan=st, note=note))

    for nm in ("square", "circle", "ring", "letter"):
        S = shape(nm)
        W = S.bounds[2] - S.bounds[0]
        img = raster([(S, RED)], S.bounds, name=nm)
        A = S.area
        P = S.boundary.length
        zero = dict(edge_offset_mm=0.0, edge_scatter_mm=0.0, edge_p95_mm=0.0, edge_wobble_mm=0.0, edge_wobble_p95_mm=0.0,
                    edge_rough2_pct=0.0, edge_rough_pct=0.0, pinholes_per_cm2=0.0, edge_extra_pct=0.0, edge_lost_pct=0.0,
                    bare_pct=0.0, spill_pct=0.0, colour_err_art=0.0, wrong_pct_art=0.0, ssim_art=1.0, satin_pct=0.0, fit_scale=1.0)
        # 1 perfect edges (outline run exactly on the artwork edge), two fill styles under it
        for style in ("rows", "zig"):
            cols = write_plan("perfect_" + style, nm, [dict(rgb=RED, blocks=perfect(S, style=style))])
            add(nm, "perfect_" + style, img, W, cols, dict(zero), "outline run on the artwork edge")
        # 1b the same without the outline run: row ends exactly on the outline, three row styles
        for tag, kw in (("ends_rows04", dict(pitch=0.4, style="rows")), ("ends_rows02", dict(pitch=0.2, style="rows")), ("ends_zig04", dict(pitch=0.4, style="zig"))):
            cols = write_plan(tag, nm, [dict(rgb=RED, blocks=perfect(S, run=False, **kw))])
            add(nm, tag, img, W, cols, dict(zero), "no run: needle points of every row end exactly on the artwork edge")
        # 2 constant growth 0.2 mm
        G = S.buffer(0.2, join_style=2, mitre_limit=5)
        cols = write_plan("grow02", nm, [dict(rgb=RED, blocks=perfect(G))])
        band = (G.area - A) / A
        add(nm, "grow02", img, W, cols, dict(zero, edge_offset_mm=0.2, colour_err_art=round(de(RED, PAGE) * (G.area - A) / G.area, 2),
                                             wrong_pct_art=round(100 * (G.area - A) / G.area, 2), ssim_art=None, fit_scale=None),
            "every edge 0.2 mm outside the artwork edge")
        # 3 saw-tooth 0.1 mm peak to peak, in the outline run (thread line = triangle wave, period 0.8 mm)
        cols = write_plan("saw_run", nm, [dict(rgb=RED, blocks=perfect(S, saw_run=0.05, inset=0.15))])
        add(nm, "saw_run", img, W, cols, dict(zero, edge_scatter_mm=0.037, edge_p95_mm=0.0475, edge_wobble_mm=0.025, edge_wobble_p95_mm=0.0475,
                                              edge_rough2_pct=3.1, edge_rough_pct=3.1, ssim_art=None, colour_err_art=None, wrong_pct_art=None),
            "edge thread zig-zags +-0.05 mm about the artwork edge every 0.4 mm (triangle wave: mean |dev| 0.025, MAD*1.48 0.037)")
        cols = write_plan("saw_run02", nm, [dict(rgb=RED, blocks=perfect(S, saw_run=0.10, inset=0.2))])
        add(nm, "saw_run02", img, W, cols, dict(zero, edge_scatter_mm=0.074, edge_p95_mm=0.095, edge_wobble_mm=0.05, edge_wobble_p95_mm=0.095,
                                                edge_rough2_pct=11.8, edge_rough_pct=11.8, ssim_art=None, colour_err_art=None, wrong_pct_art=None),
            "edge thread zig-zags +-0.10 mm about the artwork edge every 0.4 mm (twice the saw-tooth)")
        # 3b saw-tooth in the row ends: every other row 0.1 mm short
        cols = write_plan("saw_rows", nm, [dict(rgb=RED, blocks=perfect(S, run=False, saw_row=0.1))])
        add(nm, "saw_rows", img, W, cols, dict(zero, edge_offset_mm=-0.05, edge_scatter_mm="0.037-0.074", edge_p95_mm=0.05, edge_wobble_mm="0.025-0.05",
                                               edge_wobble_p95_mm=0.05, edge_rough2_pct=None, edge_rough_pct=None, ssim_art=None, colour_err_art=None, wrong_pct_art=None, bare_pct=None),
            "no run; every other row ends 0.1 mm short (only edges the rows run into; between triangle and square wave)")
        # 4 a part missing
        Mp = S.difference(missing_piece(nm)).buffer(0)
        cols = write_plan("missing", nm, [dict(rgb=RED, blocks=perfect(Mp))])
        lost, extra = edge_truth(S, Mp)
        miss = (A - Mp.area) / A
        add(nm, "missing", img, W, cols, dict(zero, bare_pct=round(100 * miss, 2), edge_lost_pct=lost, edge_extra_pct=extra,
                                              colour_err_art=round(de(RED, PAGE) * miss, 2), wrong_pct_art=round(100 * miss, 2), ssim_art=None),
            "%.1f %% of the shape is not stitched" % (100 * miss))
        # 5 wrong colour: the whole shape in blue thread that stands for blue
        cols = write_plan("wrong", nm, [dict(rgb=BLUE, blocks=perfect(S))])
        add(nm, "wrong", img, W, cols, dict(zero, edge_lost_pct=100.0, colour_err_art=round(de(RED, BLUE), 2), wrong_pct_art=100.0, ssim_art=None,
                                            wrong_colour_pct=100.0), "red artwork sewn in blue")
        # 6 white shape on a transparent sheet, sewn perfectly in white / not sewn at all.
        #   A thin red frame 6 mm away is sewn in both, so the plan can be laid over the artwork either way.
        bx = S.bounds
        frame = box(bx[0] - 8, bx[1] - 8, bx[2] + 8, bx[3] + 8).difference(box(bx[0] - 6, bx[1] - 6, bx[2] + 6, bx[3] + 6))
        imgw = raster([(S, WHITE), (frame, RED)], frame.bounds, transparent=True, name=nm + "_white")
        Ww = frame.bounds[2] - frame.bounds[0]
        cols = write_plan("white_sewn", nm + "_white", [dict(rgb=WHITE, blocks=perfect(S)), dict(rgb=RED, blocks=perfect(frame))])
        add(nm + "_white", "white_sewn", imgw, Ww, cols, dict(zero), "white shape on a transparent sheet, sewn perfectly in white")
        cols = write_plan("white_bare", nm + "_white", [dict(rgb=RED, blocks=perfect(frame))])
        tot = A + frame.area
        add(nm + "_white", "white_bare", imgw, Ww, cols, dict(zero, bare_pct=round(100 * A / tot, 2),
                                                               edge_lost_pct=round(100 * P / (P + frame.boundary.length), 2), ssim_art=None,
                                                               colour_err_art=None, wrong_pct_art=None),
            "the white shape is left unstitched (only the red frame is sewn)")
        # 7 scale error 2 %
        cols = write_plan("scale2", nm, [dict(rgb=RED, blocks=perfect(S))], scale=1.02)
        add(nm, "scale2", img, W, cols, dict(zero, fit_scale=0.98), "perfect plan delivered 2 % too large")

    # ---------------- special cases
    C = shape("circle")
    R = shape("ring")
    # growth sweep on the ring (a solid shape's growth can be swallowed by the scale fit)
    for g in (-0.10, -0.05, -0.025, 0.0, 0.025, 0.05, 0.075, 0.10, 0.125, 0.15, 0.20, 0.25, 0.30):
        for nm, S in (("ring", R), ("circle", C)):
            G = S.buffer(g, join_style=2, mitre_limit=5)
            tag = "sweep_%+.3f" % g
            cols = write_plan(tag, nm, [dict(rgb=RED, blocks=perfect(G))])
            add(nm, tag, "out/h2h/x-vruler/synth/art/%s.png" % nm, 30.0, cols, dict(edge_offset_mm=g, edge_scatter_mm=0.0, edge_p95_mm=0.0, edge_wobble_mm=0.0), "growth %+.3f mm" % g)
    # anti-aliasing grey: black disc + a small grey square; perfect plan with black and grey thread
    sq = box(36, 11, 44, 19)
    U = unary_union([C, sq])
    img = raster([(C, BLACK), (sq, GREY)], U.bounds, name="greyaa")
    cols = write_plan("perfect", "greyaa", [dict(rgb=BLACK, blocks=perfect(C)), dict(rgb=GREY, blocks=perfect(sq))])
    add("greyaa", "perfect", img, 44.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, bare_pct=0.0, edge_scatter_mm=0.0, edge_offset_mm=0.0),
        "black disc and a grey square on a white page, both sewn perfectly: no edge is lost")
    cols = write_plan("nogrey", "greyaa", [dict(rgb=BLACK, blocks=perfect(C))])
    lostg = sq.boundary.length / (sq.boundary.length + C.boundary.length)
    add("greyaa", "nogrey", img, 44.0, cols, dict(edge_lost_pct=round(100 * lostg, 2), edge_extra_pct=0.0, bare_pct=round(100 * sq.area / U.area, 2)),
        "the grey square is not sewn at all (and no grey thread exists): its edges are lost")
    # teeth: black disc with a cream tooth and a page-white tooth; sewn / left bare
    t1 = box(5, 11, 13, 16).buffer(1.0, 16)
    t2 = box(17, 11, 25, 16).buffer(1.0, 16)
    img = raster([(C, BLACK), (t1, CREAM), (t2, PAGE)], C.bounds, name="teeth")
    body = C.difference(unary_union([t1, t2]))
    cols = write_plan("sewn", "teeth", [dict(rgb=BLACK, blocks=perfect(body)), dict(rgb=(253, 251, 248), blocks=perfect(t1) + perfect(t2))])
    add("teeth", "sewn", img, 30.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, bare_pct=0.0, teeth_bare_mm2=0.0),
        "black disc with a cream and a page-white tooth; both teeth sewn in white thread")
    cols = write_plan("bare", "teeth", [dict(rgb=BLACK, blocks=perfect(body))])
    lt = (t1.boundary.length + t2.boundary.length) / (C.boundary.length + 2 * (t1.boundary.length + t2.boundary.length))
    add("teeth", "bare", img, 30.0, cols, dict(edge_lost_pct=">0 (the teeth's own edges: %.1f %% of all colour edges)" % (100 * lt), edge_extra_pct=0.0,
                                               bare_pct=round(100 * t1.area / C.area, 2), teeth_bare_mm2=round(t1.area + t2.area, 1)),
        "the same with both teeth left as bare fabric (cream tooth %.1f mm2 = %.1f %% of the design; white tooth as large)" % (t1.area, 100 * t1.area / C.area))
    # near-identical threads: black disc sewn half in (6,6,6), half in (0,0,0)
    img = raster([(C, BLACK)], C.bounds, name="nearid")
    left, right = C.intersection(box(-1, -1, 15, 31)), C.intersection(box(15, -1, 31, 31))
    cols = write_plan("two_blacks", "nearid", [dict(rgb=(6, 6, 6), blocks=perfect(left, run=False)), dict(rgb=(0, 0, 0), blocks=perfect(right, run=False) + outline(C))])
    add("nearid", "two_blacks", img, 30.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, bare_pct=0.0, edge_scatter_mm=0.0),
        "one black disc sewn with two nearly identical black threads (left / right half); nothing visible is wrong")
    cols = write_plan("one_black", "nearid", [dict(rgb=(6, 6, 6), blocks=perfect(C))])
    add("nearid", "one_black", img, 30.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, bare_pct=0.0, edge_scatter_mm=0.0), "the same disc with one black thread")
    # hairline: a 0.5 mm line sewn as one running stitch + a square for registration
    Sq = shape("square")
    ln = box(0, 35, 30, 35.5)
    img = raster([(Sq, RED), (ln, BLACK)], unary_union([Sq, ln]).bounds, name="hairline")
    run1 = [[[x, 35.25] for x in np.arange(0, 30.01, 2.0)]]
    cols = write_plan("run", "hairline", [dict(rgb=RED, blocks=perfect(Sq)), dict(rgb=BLACK, blocks=run1)])
    add("hairline", "run", img, 30.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, bare_pct="about 0.3 (a 0.4 mm thread on a 0.5 mm line leaves 20 % of 15 mm2 of 915)",
                                                 edge_scatter_mm=0.0), "a 0.5 mm black line sewn as one running stitch down its middle")
    # pinholes: 16 single-row gaps of 0.6 mm in a square fill
    holes = [(5 + 6.5 * i + 0.3, 4.2 + 7 * j + 0.8 * i) for i in range(4) for j in range(4)]      # 16 different rows
    cols = write_plan("pinholes16", "square", [dict(rgb=RED, blocks=perfect(Sq, pitch=0.4, gaps=holes))])
    add("square", "pinholes16", "out/h2h/x-vruler/synth/art/square.png", 30.0, cols, dict(pinholes_per_cm2=round(16 / 9.0, 2), bare_pct="about 0.2", edge_wobble_mm=0.0),
        "16 gaps of 0.6 mm in single rows of the fill: 16 pinholes in 9 cm2")
    # satin column 30 x 4 mm, and the same sewn as a fill
    col = box(0, 0, 30, 4)
    img = raster([(col, RED)], col.bounds, name="column")
    cols = write_plan("satin", "column", [dict(rgb=RED, blocks=satin(0, 0, 30, 4))])
    add("column", "satin", img, 30.0, cols, dict(satin_pct=100.0, edge_lost_pct=0.0, bare_pct=0.0, edge_wobble_mm=0.0), "a 4 mm satin column, zig-zag 0.4 mm")
    cols = write_plan("fill", "column", [dict(rgb=RED, blocks=perfect(col, run=False))])
    add("column", "fill", img, 30.0, cols, dict(satin_pct=0.0, edge_lost_pct=0.0, bare_pct=0.0, edge_wobble_mm=0.0), "the same column as fill rows")
    # overbuilt: the square fill laid 8 times
    cols = write_plan("layers12", "square", [dict(rgb=RED, blocks=perfect(Sq, run=False) * 12)])
    add("square", "layers12", "out/h2h/x-vruler/synth/art/square.png", 30.0, cols, dict(overbuilt_pct=100.0, bare_pct=0.0), "the same fill laid twelve times (30 mm of thread per mm2)")
    cols = write_plan("layers1", "square", [dict(rgb=RED, blocks=perfect(Sq, run=False))])
    add("square", "layers1", "out/h2h/x-vruler/synth/art/square.png", 30.0, cols, dict(overbuilt_pct=0.0, bare_pct=0.0), "one layer (2.5 mm of thread per mm2)")
    # registration stress: the right quarter of the square missing (the plan's middle moves 3.75 mm)
    Q = Sq.difference(box(22.5, -1, 31, 31))
    cols = write_plan("missing_side", "square", [dict(rgb=RED, blocks=perfect(Q))])
    lost, extra = edge_truth(Sq, Q)
    add("square", "missing_side", "out/h2h/x-vruler/synth/art/square.png", 30.0, cols, dict(bare_pct=25.0, edge_lost_pct=lost, edge_extra_pct=extra, edge_scatter_mm=0.0, fit_scale=1.0),
        "the right quarter is not stitched: the plan's bounding box moves 3.75 mm")
    # two-tone square, colours right / swapped
    Lh, Rh = box(0, 0, 15, 30), box(15, 0, 30, 30)
    img = raster([(Lh, RED), (Rh, BLUE)], Sq.bounds, name="twotone")
    cols = write_plan("right", "twotone", [dict(rgb=RED, blocks=perfect(Lh)), dict(rgb=BLUE, blocks=perfect(Rh))])
    add("twotone", "right", img, 30.0, cols, dict(edge_lost_pct=0.0, edge_extra_pct=0.0, colour_err_art=0.0, wrong_pct_art=0.0, wrong_colour_pct=0.0), "left half red, right half blue, sewn so")
    cols = write_plan("swapped", "twotone", [dict(rgb=BLUE, blocks=perfect(Lh)), dict(rgb=RED, blocks=perfect(Rh))])
    l1, e1 = edge_truth(Lh, Rh)
    add("twotone", "swapped", img, 30.0, cols, dict(edge_lost_pct=l1, edge_extra_pct=e1, colour_err_art=round(de(RED, BLUE), 2), wrong_pct_art=100.0, wrong_colour_pct=100.0), "the two colours swapped")
    cols = write_plan("all_red", "twotone", [dict(rgb=RED, blocks=perfect(Sq))])
    l2, e2 = edge_truth(Lh, Sq)
    n_edges = Lh.boundary.length + Rh.boundary.length
    add("twotone", "all_red", img, 30.0, cols, dict(edge_lost_pct=round((l2 * Lh.boundary.length + 100.0 * Rh.boundary.length) / n_edges, 2), colour_err_art=round(de(RED, BLUE) / 2, 2),
                                                    wrong_pct_art=50.0, wrong_colour_pct=50.0), "the blue half sewn in red too (one colour dropped)")
    # production numbers with exact counts: 3 colours, known short stitches and one long one
    b1 = [[0, 0], [3, 0], [6, 0], [6.3, 0], [6.6, 0], [9.6, 0], [18.6, 0]]            # 6 steps: 2 short (0.3), longest 9.0
    b2 = [[0, 5], [0.2, 5], [0.4, 5], [0.6, 5], [3.6, 5]]                              # 4 steps: 3 short
    b3 = [[x, 10 + (i % 2) * 3.0] for i, x in enumerate(np.arange(0, 12.01, 0.4))]     # 30 steps satin, none short
    b4 = [[x, 20] for x in np.arange(0, 30.01, 2.5)]                                   # 12 steps
    img = raster([(box(0, -0.2, 18.6, 0.2), BLACK), (box(0, 4.8, 3.6, 5.2), BLACK), (box(0, 10, 12, 13), RED), (box(0, 19.8, 30, 20.2), BLUE)], (0, -0.2, 30, 20.2), name="counts")
    cols = write_plan("counts", "counts", [dict(rgb=BLACK, blocks=[b1, b2]), dict(rgb=RED, blocks=[b3]), dict(rgb=BLUE, blocks=[b4])])
    add("counts", "counts", img, 30.0, cols, dict(stitches=7 + 5 + 31 + 13, trims=4, colour_changes=2, short_stitch_pct=round(100 * 5 / 52.0, 2), longest_stitch_mm=9.0, tiny_blocks=2,
                                                 satin_pct=round(100 * 30 / 52.0, 1)), "four runs with counted stitches: 56 needle points, 52 steps, 5 of them 0.2-0.3 mm, one 9 mm")
    (OUT / "cases.json").write_text(json.dumps(cases, indent=1))
    print("%d synthetic plans written under %s" % (len(cases), OUT))


if __name__ == "__main__":
    main()
