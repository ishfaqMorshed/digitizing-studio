#!/usr/bin/env python3
"""Auto-digitizer prototype: logo image (PNG/JPG/WEBP) -> embroidery stitch file.

Usage:
  python digitize.py logo.png --height-mm 76 --machine "Brother PE800" \
      --fabric pique --placement left-chest --out out/logo

Pipeline: colour separation -> shape classification (run / satin / tatami fill)
-> underlay + pull compensation -> sequencing -> DST + machine format, preview,
worksheet.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import pyembroidery as pe
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union
from skimage.graph import route_through_array
from skimage.morphology import skeletonize

sys.setrecursionlimit(10000)

PPM = 16            # working resolution, pixels per mm
RPPM = 5            # routing raster resolution
BG = -1
DEBUG = False

FABRICS = {
    # spacing = satin spacing, fill = tatami spacing between forward rows (the thread lies twice per
    # spacing, as in Wilcom), pull = pull compensation per side; all in mm.
    # Calibrated on a hand-digitized reference: satin 0.42-0.48, tatami 0.39 with 4.0 mm stitches.
    "twill":  dict(spacing=0.42, fill=0.40, pull=0.15, overlap=0.70, note=""),
    "pique":  dict(spacing=0.42, fill=0.40, pull=0.25, overlap=0.75, note=""),
    "cap":    dict(spacing=0.42, fill=0.40, pull=0.30, overlap=0.80, note="Stitch centre-out, bottom-up on the cap frame."),
    "fleece": dict(spacing=0.40, fill=0.38, pull=0.35, overlap=0.80, note="Use water-soluble topping."),
    "towel":  dict(spacing=0.38, fill=0.36, pull=0.40, overlap=0.85, note="Use water-soluble topping; consider knockdown stitch."),
}
PLACEMENT_FABRIC = {"left-chest": "pique", "cap-front": "cap", "cap": "cap", "back": "twill",
                    "sleeve": "pique", "patch": "twill", "towel": "towel"}
MACHINE_FORMATS = [("brother", "pes"), ("babylock", "pes"), ("baby lock", "pes"), ("bernina", "exp"),
                   ("melco", "exp"), ("janome", "jef"), ("elna", "jef"), ("husqvarna", "vp3"),
                   ("viking", "vp3"), ("pfaff", "vp3"), ("singer", "xxx"), ("barudan", "u01"),
                   ("tajima", "dst"), ("ricoma", "dst"), ("swf", "dst"), ("happy", "dst"),
                   ("zsk", "dst"), ("toyota", "dst"), ("bai", "dst")]
FILL_ANGLES = [-45, 0, 45, 90, -20, 20]

MAX_SATIN = 7.5     # mm, widest satin before switching to tatami
MIN_SATIN = 0.5     # mm, narrower strokes become run stitches
MIN_OUTLINE = 1.1   # mm, outlines and borders are never stitched narrower than this
FILL_STITCH = 4.0   # mm
UNDERLAY_SPACING, UNDERLAY_STITCH = 1.9, 3.5
RUN_STITCH = 2.0
KEY_MIN = 1.0       # mm, satin sections of a keyline are never narrower than this
KEY_SATIN_ON, KEY_SATIN_OFF = 0.60, 0.45   # mm, local artwork width where a keyline turns into satin / back into run
KEY_RUN = 1.8       # mm, run stitch length along the hairline stretches of a keyline
MIXED = True        # experiment switch
KEY_BRIDGE = 12.0    # mm, longest run along a shared edge that joins two keyline pieces instead of a trim (0 = off)
KEY_CTX = {}        # label map for the bridge router (set by digitize)
DEBUG_PARTS = None
DROPPED = []        # (slice, mask) of pieces too small to stitch: their area is handed to the neighbours


# ----------------------------------------------------------------- colour separation

def load_image(path):
    im = Image.open(path).convert("RGBA")
    if max(im.size) < 1000:                       # small sources trace better upscaled
        f = 1000 / max(im.size)
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3:] / 255.0
    rgb = a[..., :3] * alpha + 255.0 * (1 - alpha)
    return rgb.astype(np.uint8), alpha[..., 0]


def detect_palette(rgb, flat, max_colors=12, merge_dist=30):
    px = rgb[flat].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sums = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1)
    cents = sums / cnt[:, None]
    min_count = max(40, int(1e-4 * rgb.shape[0] * rgb.shape[1]))
    pal = []                                      # [centroid, count]
    for i in np.argsort(-cnt):
        if cnt[i] < min_count:
            break
        c = cents[i]
        for p in pal:
            if np.linalg.norm(p[0] - c) < merge_dist:
                p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i])
                p[1] += cnt[i]
                break
        else:
            pal.append([c, cnt[i]])
    pal.sort(key=lambda p: -p[1])
    return np.array([p[0] for p in pal[:max_colors]])


def merge_fringe_colours(lab, pal, max_dist=110):
    """A colour that only ever appears as a thin band (no solid core anywhere) and is a near
    shade of another colour is an edge artefact or a hairline of that colour: merge it."""
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion(lab == k, iterations=r).sum() > 0.12 * count[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j
    for k in range(len(pal)):                       # a shade merged into a shade that was itself merged
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and count[k] > 0]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    return lut[lab], pal[keep]


def separate_colours(rgb, alpha):
    """Return (label map at source resolution, palette). Anti-aliased edge pixels take the
    label of the nearest solid pixel so they never become phantom colours."""
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    flat = (hi - lo).max(axis=2) <= 18
    pal = detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2)
    sure = flat | (d.min(axis=2) < 30)
    idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True)
    lab = lab[idx[0], idx[1]]
    lab, pal = merge_fringe_colours(lab, pal)
    # background: transparent pixels, plus the border colour where it touches the border
    bg = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    lab = lab.copy()
    lab[bg] = BG
    return lab, pal


def to_work_resolution(lab, ncol, width_mm, height_mm):
    ys, xs = np.where(lab != BG)
    lab = lab[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = lab.shape
    if width_mm and height_mm:
        scale = min(width_mm / w, height_mm / h)
    elif width_mm:
        scale = width_mm / w
    else:
        scale = height_mm / h
    W, H = max(1, round(w * scale * PPM)), max(1, round(h * scale * PPM))
    interp = cv2.INTER_AREA if W < w else cv2.INTER_LINEAR
    stack = [cv2.resize((lab == k).astype(np.float32), (W, H), interpolation=interp) for k in [BG] + list(range(ncol))]
    out = np.argmax(np.stack(stack, axis=2), axis=2) - 1
    pad = 2 * PPM
    return np.pad(out, pad, constant_values=BG), (W / PPM, H / PPM)


# ----------------------------------------------------------------- geometry helpers

def mask_to_polys(mask, off=(0, 0)):
    cnts, hier = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    if hier is None:
        return out
    hier = hier[0]
    shift = np.array([off[1], off[0]])
    for i, c in enumerate(cnts):
        if hier[i][3] != -1 or len(c) < 4:
            continue
        holes, j = [], hier[i][2]
        while j != -1:
            if len(cnts[j]) >= 4:
                holes.append((cnts[j][:, 0, :] + shift) / PPM)
            j = hier[j][0]
        p = Polygon((c[:, 0, :] + shift) / PPM, holes).buffer(0).simplify(0.05)
        out.extend(polys_of(p))
    return out


def polys_of(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def resample(pts, step):
    pts = np.asarray(pts, dtype=float)
    seg = np.hypot(*np.diff(pts[:, :2], axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    if cum[-1] < 1e-6:
        return pts[:1]
    n = max(1, int(round(cum[-1] / step)))
    t = np.linspace(0, cum[-1], n + 1)
    return np.stack([np.interp(t, cum, pts[:, i]) for i in range(pts.shape[1])], axis=1)


def run_points(pts, step=RUN_STITCH):
    return [tuple(p) for p in resample(pts, step)[:, :2]]


class Router:
    """Finds a travel path that stays inside a shape, so connecting runs get covered."""

    def __init__(self, poly):
        minx, miny, maxx, maxy = poly.bounds
        self.ox, self.oy = minx - 1, miny - 1
        w, h = int((maxx - minx + 2) * RPPM) + 1, int((maxy - miny + 2) * RPPM) + 1
        m = np.zeros((h, w), np.uint8)
        for p in polys_of(poly):
            cv2.fillPoly(m, [self._px(np.array(p.exterior.coords))], 1)
            for r in p.interiors:
                cv2.fillPoly(m, [self._px(np.array(r.coords))], 0)
        self.mask = m
        self.filled = np.zeros_like(m)
        self.edge = (m > 0) & (cv2.erode(m, np.ones((3, 3), np.uint8), iterations=3) == 0)
        self.poly = poly.buffer(0.25)

    def reset(self):
        self.filled[:] = 0

    def mark(self, pts):
        """Record stitched rows; later travel prefers unstitched area (it gets covered)."""
        cv2.polylines(self.filled, [self._px(np.array(pts))], False, 1, thickness=3)

    def _px(self, a):
        return np.round((a - [self.ox, self.oy]) * RPPM).astype(np.int32)

    def route(self, a, b):
        """Stitch points from a to b (excluding a). None if no inside path exists."""
        if dist(a, b) < 0.5:
            return [b]
        if not self.filled.any() and self.poly.contains(LineString([a, b])):
            return run_points([a, b], 2.5)[1:]
        h, w = self.mask.shape
        pa, pb = self._px(np.array([a]))[0], self._px(np.array([b]))[0]
        s = (int(np.clip(pa[1], 0, h - 1)), int(np.clip(pa[0], 0, w - 1)))
        e = (int(np.clip(pb[1], 0, h - 1)), int(np.clip(pb[0], 0, w - 1)))
        cost = np.where(self.mask == 0, 400.0, np.where(self.filled == 0, 1.0, np.where(self.edge, 4.0, 30.0)))
        path, _ = route_through_array(cost, s, e, fully_connected=True, geometric=True)
        path = np.array(path)
        if (self.mask[path[:, 0], path[:, 1]] == 0).sum() > 4:
            return None
        mm = np.stack([path[:, 1] / RPPM + self.ox, path[:, 0] / RPPM + self.oy], axis=1)
        line = LineString(np.vstack([[a], mm, [b]])).simplify(0.3)
        return run_points(list(line.coords), 2.5)[1:]


# ----------------------------------------------------------------- tatami fill

def row_segments(poly, spacing, min_len=0.3):
    minx, miny, maxx, maxy = poly.bounds
    rows, k = [], math.floor(miny / spacing)
    while (k + 0.5) * spacing <= maxy:
        y = (k + 0.5) * spacing
        if y >= miny:
            inter = poly.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
            segs = []
            for g in getattr(inter, "geoms", [inter]):
                if g.geom_type == "LineString" and g.length > min_len:
                    xs = [c[0] for c in g.coords]
                    segs.append((min(xs), max(xs)))
            rows.append((k, y, sorted(segs)))
        k += 1
    return rows


def build_sections(rows):
    """Group row segments into sections that can be stitched back-and-forth without a jump."""
    sections, prev = [], []            # prev: list of (seg, section index)
    for k, y, segs in rows:
        over = [[i for i, (p, _) in enumerate(prev) if p[0] < s[1] and s[0] < p[1]] for s in segs]
        new_prev = []
        for s, ov in zip(segs, over):
            sec = None
            if len(ov) == 1 and sum(1 for o in over if ov[0] in o) == 1:
                sec = prev[ov[0]][1]
            if sec is None:
                sec = len(sections)
                sections.append([])
            sections[sec].append((k, y, s[0], s[1]))
            new_prev.append((s, sec))
        prev = new_prev
    return sections


def section_points(sec, L, from_top, from_left):
    """Tatami: a forward pass along each row, then a return pass slanting to the start of the next
    row. Passes share their end points, so there are no tiny turn stitches, and the thread lies
    twice per row spacing."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8

    def between(a, b, n):                 # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = (0.0, 0.5, 0.25, 0.75)[n % 4] * L
        xs, x = [], math.ceil((lo - phase) / L) * L + phase
        while x < hi:
            xs.append(x)
            x += L
        if xb < xa:
            xs.reverse()
        return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]

    pts = []
    for i, (k, y, x0, x1) in enumerate(rows):
        a, b = ((x0, y), (x1, y)) if from_left else ((x1, y), (x0, y))
        if not pts:
            pts.append(a)
        pts += between(a, b, 2 * k) + [b]
        if i + 1 < len(rows):
            _, y2, x02, x12 = rows[i + 1]
            a2 = (x02, y2) if from_left else (x12, y2)
            pts += between(b, a2, 2 * k + 1) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            pts += between(b, a2, 2 * k + 1) + [a2]
    return pts


def fill_points(poly, angle, spacing, L, start, router, mark=False):
    """Tatami fill of one polygon. Returns blocks (lists of points); a new block means a trim."""
    rp = affinity.rotate(poly, -angle, origin=(0, 0))
    sections = [s for s in build_sections(row_segments(rp, spacing)) if s]
    rot = lambda p: affinity.rotate(LineString([p, p]), -angle, origin=(0, 0)).coords[0]
    unrot = lambda pts: [tuple(c) for c in affinity.rotate(LineString(pts + pts[:1]), angle, origin=(0, 0)).coords[:len(pts)]]
    blocks, cur, pos = [], [], (rot(start) if start else None)
    remaining = list(range(len(sections)))
    while remaining:
        best = None
        for i in remaining:
            s = sections[i]
            for top in (True, False):
                r = s[0] if top else s[-1]
                for left in (True, False):
                    entry = (r[2] if left else r[3], r[1])
                    d = dist(pos, entry) if pos else (0 if (top and left) else 1)
                    if best is None or d < best[0]:
                        best = (d, i, top, left)
        _, i, top, left = best
        remaining.remove(i)
        pts = unrot(section_points(sections[i], L, top, left))
        if cur:
            link = router.route(cur[-1], pts[0])
            if link is None:
                blocks.append(cur)
                cur = []
            else:
                cur.extend(link[:-1])
        cur.extend(pts)
        if mark:
            router.mark(pts)
        pos = rot(cur[-1])
    if cur:
        blocks.append(cur)
    return blocks


def tatami(poly, angle, fab):
    blocks = []
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        router = Router(p)
        seq = []
        if p.area > 40:                                     # edge-run underlay
            inner = polys_of(p.buffer(-0.5))
            if inner:
                seq.append([run_points(list(max(inner, key=lambda g: g.area).exterior.coords), 2.5)])
        if p.area > 15:                                     # tatami underlay, across the top stitching
            for q in polys_of(p.buffer(-0.6)):
                seq.append(fill_points(q, angle + 45, UNDERLAY_SPACING, UNDERLAY_STITCH, None, router))
        cur = []
        for n, part in enumerate(seq + [None]):
            if part is None:                                # top layer, started where the underlay ended
                part = fill_points(p, angle, fab["fill"], FILL_STITCH, cur[-1] if cur else None, router, True)
            for b in part:
                if not b:
                    continue
                if cur:
                    link = router.route(cur[-1], b[0])
                    if link is None:
                        blocks.append(cur)
                        cur = []
                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
        if cur:
            blocks.append(cur)
    return blocks


# ----------------------------------------------------------------- satin across a blob

def blob_satin(poly, fab):
    """Satin stitched across the short side of a small shape. None if the shape is unsuitable."""
    rect = poly.minimum_rotated_rectangle
    c = list(rect.exterior.coords)
    e1, e2 = dist(c[0], c[1]), dist(c[1], c[2])
    if min(e1, e2) > MAX_SATIN or any(Polygon(r).area > 0.2 for r in poly.interiors):
        return None
    a, b = (c[0], c[1]) if e1 >= e2 else (c[1], c[2])       # long edge
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) - 90   # rotate long axis to vertical
    rp = affinity.rotate(poly, -ang, origin=(0, 0))
    rows = row_segments(rp, fab["spacing"] / 2, 0.15)
    rows = [r for r in rows if r[2]]
    if len(rows) < 4 or sum(1 for r in rows if len(r[2]) > 1) > 0.15 * len(rows):
        return None
    pull = fab["pull"]
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]
    under = []
    step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
    for n, (y, x0, x1) in enumerate(spans[::step]):
        w = x1 - x0
        inset = min(0.4, w * 0.25)
        under.append((x0 + inset if n % 2 == 0 else x1 - inset, y) if w > 1.6 else ((x0 + x1) / 2, y))
    top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]
    pts = under + top
    return [[tuple(p) for p in affinity.rotate(LineString(pts), ang, origin=(0, 0)).coords]]


# ----------------------------------------------------------------- satin / run along a stroke

def skeleton_branches(mask, dt, min_spur=0):
    """Skeleton of a stroke-like mask as a graph: list of (node_a, node_b, [(r, c), ...])."""
    skel = skeletonize(mask)
    for _ in range(4):
        S = set(zip(*np.nonzero(skel)))
        nbrs = {}
        for (r, c) in S:
            out = []
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    q = (r + dr, c + dc)
                    if (dr or dc) and q in S:
                        if dr and dc and ((r + dr, c) in S or (r, c + dc) in S):
                            continue                           # skip diagonal shortcut
                        out.append(q)
            nbrs[(r, c)] = out
        nodes = {p for p in S if len(nbrs[p]) != 2}
        seen, branches = set(), []

        def walk(a, b):
            path, prev, cur = [a, b], a, b
            seen.add(frozenset((a, b)))
            while cur not in nodes:
                nxt = [q for q in nbrs[cur] if q != prev]
                if not nxt:
                    break
                seen.add(frozenset((cur, nxt[0])))
                path.append(nxt[0])
                prev, cur = cur, nxt[0]
            return path

        for n in list(nodes):
            for q in nbrs[n]:
                if frozenset((n, q)) not in seen:
                    branches.append(walk(n, q))
        for p in S:                                           # closed loops with no junction
            if len(nbrs[p]) == 2 and all(frozenset((p, q)) not in seen for q in nbrs[p]):
                nodes.add(p)
                branches.append(walk(p, nbrs[p][0]))
        # prune spurs: short twigs that sit inside the stroke's own width
        pruned = False
        if len(branches) > 1:
            for path in branches:
                for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                    if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3 and (len(pp) < 1.6 * dt[b] + 0.3 * PPM or len(pp) < min_spur):
                        for q in pp[:-1]:
                            skel[q] = False
                        pruned = True
        if not pruned:
            break
    return [(p[0], p[-1], p) for p in branches if len(p) >= 2]


def ray_edge(mask, P, D, tmax, off=(0, 0)):
    """Distance in mm from each point P, along unit direction D, to the edge of the shape.
    inf where no edge lies within tmax (a junction, or the ray runs along another branch)."""
    steps = int(math.ceil(float(np.max(tmax)) * PPM * 2)) + 1
    t = np.arange(1, steps + 1) * 0.5 / PPM
    x = np.round((P[:, None, 0] + D[:, None, 0] * t) * PPM).astype(int) - off[1]
    y = np.round((P[:, None, 1] + D[:, None, 1] * t) * PPM).astype(int) - off[0]
    h, w = mask.shape
    ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    inside = np.zeros(x.shape, bool)
    inside[ok] = mask[y[ok], x[ok]]
    first = np.argmax(~inside, axis=1)
    found = (~inside).any(axis=1) & (t[first] <= tmax)
    return np.where(found, t[first] - 0.25 / PPM, np.inf)


def prep_branch(path, dt, end_a, end_b, fine=False, mask=None, off=(0, 0)):
    """Smooth centreline + half-widths in mm; extend free ends to cover the stroke cap."""
    a = np.array([((c + off[1]) / PPM, (r + off[0]) / PPM, dt[r, c] / PPM) for r, c in path], dtype=float)
    if len(a) >= 7:
        closed = path[0] == path[-1]
        w = (int(1.5 * PPM) | 1) if (len(a) >= 3 * PPM and not fine) else (int(0.5 * PPM) | 1)
        k = np.ones(w) / w
        src = a[:-1] if closed else a
        sm = np.stack([np.convolve(np.pad(src[:, i], w // 2, mode="wrap" if closed else "edge"), k, mode="valid")
                       for i in range(3)], axis=1)
        if closed:
            sm = np.vstack([sm, sm[:1]])
        else:
            sm[0, :2], sm[-1, :2] = a[0, :2], a[-1, :2]
        a = sm
    for free, at_start in ((end_a, True), (end_b, False)):
        if free and len(a) >= 3:
            kk = int(0.4 * PPM)
            p, q = (a[0], a[min(kk, len(a) - 1)]) if at_start else (a[-1], a[max(-kk - 1, -len(a))])
            v = p[:2] - q[:2]
            n = np.linalg.norm(v)
            if n > 1e-6:
                reach = p[2] * 0.75
                if mask is not None:                # run the centreline right up to the tip of the shape
                    e = ray_edge(mask, p[None, :2], (v / n)[None], np.array([3 * p[2] + 0.5]), off)[0]
                    if np.isfinite(e):
                        reach = max(e - 0.1, 0.0)
                ext = np.array([*(p[:2] + v / n * reach), p[2] * 0.5])
                a = np.vstack([ext, a]) if at_start else np.vstack([a, ext])
    return a


def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), taper=(False, False)):
    """Satin column along a centreline. With `mask`, each needle point is placed on the real edge
    of the shape. Stitches are spaced along the longer (outer) edge, so curves and corners stay
    covered, and every other stitch is shortened where the inner edge would bunch up."""
    fine_step = min(spacing / 16, 0.03)
    r = resample(a, fine_step)
    if len(r) < 2:
        return []
    n, k = len(r), max(1, int(round(1.0 / fine_step)))
    i = np.arange(n)
    t = r[np.minimum(i + k, n - 1), :2] - r[np.maximum(i - k, 0), :2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    hw = np.clip(r[:, 2], min_hw, MAX_SATIN / 2 + 0.5)
    sides = [hw, hw]
    if mask is not None:                            # measure each side to the real edge, not an estimate
        tmax = np.clip(1.6 * r[:, 2] + 0.3, 0.9, MAX_SATIN / 2 + 0.5)
        for j, sign in enumerate((1.0, -1.0)):
            e = ray_edge(mask, r[:, :2], nrm * sign, tmax, off)
            sd = np.where(np.isfinite(e) & (e > 0.08), np.maximum(e, min_hw), hw)
            w = int(0.5 / fine_step) | 1               # take out pixel jitter (0.5 mm window)
            if n >= w:
                sd = np.convolve(np.pad(sd, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
            sides[j] = sd
    comp = np.where(sides[0] + sides[1] > 1.2, pull, 0.0)
    left, right = (sd * width_scale + comp - inset for sd in sides)
    if taper[0] or taper[1]:                        # run the column out to a point over the last 1.2 mm
        along = np.arange(n) * fine_step
        ramp = np.ones(n)
        if taper[0]:
            ramp = np.minimum(ramp, 0.35 + 0.65 * np.clip(along / 1.2, 0, 1))
        if taper[1]:
            ramp = np.minimum(ramp, 0.35 + 0.65 * np.clip((along[-1] - along) / 1.2, 0, 1))
        left, right = left * ramp, right * ramp
    L, R = r[:, :2] + nrm * left[:, None], r[:, :2] - nrm * right[:, None]
    accL = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(L, axis=0).T))])
    accR = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(R, axis=0).T))])
    step, sel, i = spacing / 2, [0], 0
    while i < n - 1:                                # advance until the longer edge has moved one step
        d = np.maximum(accL[i + 1:] - accL[i], accR[i + 1:] - accR[i])
        j = int(np.searchsorted(d, step))
        if j >= len(d):
            break
        i += j + 1
        sel.append(i)
    if sel[-1] != n - 1:
        sel.append(n - 1)
    pts = []
    for m, i in enumerate(sel):
        edge, acc = (L, accL) if m % 2 == 0 else (R, accR)
        q = edge[i]
        if m >= 2 and acc[i] - acc[sel[m - 2]] < 0.7 * step and (m // 2) % 2:   # inner edge bunching: short stitch
            q = r[i, :2] + (q - r[i, :2]) * 0.55
        pts.append((float(q[0]), float(q[1])))
    return pts


def split_sections(a, on=KEY_SATIN_ON, offw=KEY_SATIN_OFF, min_len=1.5, force_run=None):
    """Cut a centreline (x, y, half-width) where the line changes between satin width and hairline.
    Hysteresis stops flicker at the threshold; stretches shorter than min_len join their neighbours.
    Returns [(i0, i1, is_satin)] with shared end points."""
    w = 2 * a[:, 2]
    cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a[:, :2], axis=0).T))])
    if force_run is not None and force_run.mean() > 0.5 and cum[-1] < 2 * min_len:
        return [(0, len(a) - 1, False)]
    if cum[-1] < min_len:
        return [(0, len(a) - 1, bool(np.median(w) >= (on + offw) / 2))]
    kind, state = np.zeros(len(a), bool), bool(w[0] >= (on + offw) / 2)
    for i, wi in enumerate(w):
        if state and wi < offw:
            state = False
        elif not state and wi >= on:
            state = True
        kind[i] = state
    if force_run is not None:
        kind &= ~force_run

    def runs():
        out, s0 = [], 0
        for i in range(1, len(kind) + 1):
            if i == len(kind) or kind[i] != kind[s0]:
                out.append((s0, i - 1, bool(kind[s0])))
                s0 = i
        return out

    while True:
        rs = runs()
        short = [(cum[min(i1 + 1, len(a) - 1)] - cum[i0], k) for k, (i0, i1, _) in enumerate(rs)
                 if cum[min(i1 + 1, len(a) - 1)] - cum[i0] < min_len]
        if len(rs) == 1 or not short:
            break
        i0, i1, sat = rs[min(short)[1]]
        if force_run is not None and not sat and force_run[i0:i1 + 1].any():
            # a bridge between two pieces stays a run however short it is: widen it to min_len instead
            j0, j1 = i0, i1
            while cum[min(j1 + 1, len(a) - 1)] - cum[j0] < min_len and (j0 > 0 or j1 < len(a) - 1):
                j0, j1 = max(j0 - 1, 0), min(j1 + 1, len(a) - 1)
            kind[j0:j1 + 1] = False
            force_run = force_run.copy()
            force_run[j0:j1 + 1] = True
            continue
        kind[i0:i1 + 1] = not sat
    return [(i0, min(i1 + 1, len(a) - 1), sat) for i0, i1, sat in rs]


def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, bridge=None):
    """Stitch a stroke network with no jumps: underlay runs out along each branch, satin comes back.
    mixed: a keyline. Each stretch is satin or run stitch by its own width, in one continuous path."""
    branches = skeleton_branches(mask, dt, 0.5 * PPM if fine else 0)
    if not branches:
        return []
    deg = defaultdict(int)
    for u, v, _ in branches:
        deg[u] += 1
        deg[v] += 1
    edges = [(u, v, prep_branch(p, dt, deg[u] == 1, deg[v] == 1, fine, mask, off)) for u, v, p in branches]
    if mixed:
        return mixed_stitches(edges, deg, mask, fab, off, bridge)
    adj = defaultdict(list)
    for i, (u, v, _) in enumerate(edges):
        adj[u].append(i)
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def out_pass(a):
        if as_run or fine:
            return run_points(a, 1.0)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6)     # zigzag underlay
        return run_points(a, 2.0)                                           # centre-run underlay

    def back_pass(a):
        if as_run:
            return run_points(a, 1.0)
        return satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off)

    def dfs(n, visited, out):
        for ei in adj[n]:
            if ei in used:
                continue
            used.add(ei)
            u, v, a = edges[ei]
            fwd, other = (a, v) if u == n else (a[::-1], u)
            out.extend(out_pass(fwd))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            out.extend(back_pass(fwd[::-1]))

    for start in sorted(adj, key=lambda n: deg[n]):          # start each piece at a free end
        if all(e in used for e in adj[start]):
            continue
        out = []
        dfs(start, {start}, out)
        if len(out) > 1:
            blocks.append(out)
    return blocks


def mixed_stitches(edges, deg, mask, fab, off, bridge=None):
    """A keyline as a digitizer stitches it: one continuous path per connected line. Stretches at
    satin width are a satin column of at least KEY_MIN with pointed ends; hairline stretches are a
    double run that also carries the thread from one satin stretch to the next (no trims)."""
    parts = []                                       # (node a, node b, centreline, is_satin, taper at a, taper at b)
    for ei, (u, v, a) in enumerate(edges):
        fr = None
        if bridge is not None:
            px = np.clip(np.round(a[:, 0] * PPM).astype(int) - off[1], 0, bridge.shape[1] - 1)
            py = np.clip(np.round(a[:, 1] * PPM).astype(int) - off[0], 0, bridge.shape[0] - 1)
            fr = bridge[py, px]
        secs = split_sections(a, force_run=fr)
        prev = u
        for k, (i0, i1, sat) in enumerate(secs):
            nxt = v if k == len(secs) - 1 else ("cut", ei, k)
            ta = k > 0 or deg[u] == 1
            tb = k < len(secs) - 1 or deg[v] == 1
            parts.append((prev, nxt, a[i0:i1 + 1], sat, ta, tb))
            prev = nxt
    if DEBUG_PARTS is not None:
        DEBUG_PARTS.extend((p[2].copy(), p[3]) for p in parts)
    adj, d2 = defaultdict(list), defaultdict(int)
    for i, (u, v, *_ ) in enumerate(parts):
        adj[u].append(i)
        d2[u] += 1
        d2[v] += 1
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def dfs(n, visited, out):
        for ei in adj[n]:
            if ei in used:
                continue
            used.add(ei)
            u, v, a, sat, ta, tb = parts[ei]
            if u == n:
                fwd, other = a, v
            else:
                fwd, other, ta, tb = a[::-1], u, tb, ta
            out.extend(run_points(fwd, 2.0 if sat else KEY_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, min_hw=KEY_MIN / 2, off=off,
                                       taper=(tb, ta)))
            else:
                out.extend(run_points(fwd[::-1], KEY_RUN))

    for start in sorted(adj, key=lambda n: d2[n]):
        if all(e in used for e in adj[start]):
            continue
        out = []
        dfs(start, {start}, out)
        if len(out) > 1:
            blocks.append(out)
    return blocks


# ----------------------------------------------------------------- planning

def fill_thin_holes(m, lab, fillable=None):
    """Close holes that are thin outlines or small details of another colour: the fill runs
    underneath and the detail is stitched on top later. Holes showing fabric stay open.
    `m` and `lab` cover the same cut-out of the canvas."""
    holes, n = ndi.label(ndi.binary_fill_holes(m) & ~m)
    out = m.copy()
    for k, sl in enumerate(ndi.find_objects(holes), 1):
        h = holes[sl] == k
        inside = lab[sl][h]
        if (inside == BG).mean() > 0.5:
            continue
        if fillable is not None and np.bincount(inside[inside >= 0]).argmax() not in fillable:
            continue
        if h.sum() / PPM ** 2 < 4 or 2 * ndi.distance_transform_edt(np.pad(h, 1)).max() / PPM < 2.6:
            out[sl] |= h
    return out


def uncovered_patches(m, blocks, fab, off=(0, 0)):
    """Where a stroke network swells into a blob the centreline satin leaves gaps; patch them
    with a small fill stitched first, underneath."""
    cov = np.zeros(m.shape, np.uint8)
    shift = np.array([off[1], off[0]])
    for b in blocks:
        cv2.polylines(cov, [np.round(np.array(b) * PPM - shift).astype(np.int32)], False, 1, thickness=int(0.5 * PPM))
    lbl, n = ndi.label(ndi.binary_opening(m & (cov == 0), iterations=int(0.3 * PPM)))
    out = []
    for k, sl in enumerate(ndi.find_objects(lbl), 1):
        if (lbl[sl] == k).sum() / PPM ** 2 < 1.0:
            continue
        for poly in mask_to_polys(ndi.binary_dilation(lbl == k, iterations=int(0.4 * PPM)), off):
            out.extend(blob_satin(poly, fab) or tatami(poly, 0, fab))
    return [b for b in out if len(b) > 1]


def clean_tails(lab, ncol):
    """A hairline tail hanging off a solid shape and squeezed between two other colours is an
    edge artefact of a soft or compressed image: give those pixels to the neighbouring colour.
    Only dead ends are removed. Free-standing thin details (text, borders) and thin stretches of a
    line that join the shape at both ends are left alone."""
    r = max(1, int(round(0.3 * PPM)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    ker2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 5, 2 * r + 5))
    drop = np.zeros(lab.shape, bool)
    for k in range(ncol):
        m = (lab == k).astype(np.uint8)
        if not m.any():
            continue
        body = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, ker), ker2) > 0
        pieces, n = ndi.label((m > 0) & ~body, structure=np.ones((3, 3)))
        for i, sl in enumerate(ndi.find_objects(pieces), 1):
            sl = tuple(slice(max(0, a.start - 3), a.stop + 3) for a in sl)
            piece = pieces[sl] == i
            if piece.sum() < 0.5 * PPM ** 2 or math.hypot(*piece.shape) < 2.0 * PPM + 6:
                continue
            ring = ndi.binary_dilation(piece, iterations=3) & ~piece
            joins = ndi.label(body[sl] & ring, structure=np.ones((3, 3)))[1]
            if joins != 1:                          # free-standing detail, or a bridge between two parts
                continue
            nb = lab[sl][ring]
            nb = nb[nb != k]
            # EXPERIMENT E1: a tail as wide as a thread or more is drawn artwork (keyline, rim), not an artefact
            wpx = 2 * ndi.distance_transform_edt(np.pad(m[sl] > 0, 1))[1:-1, 1:-1][skeletonize(piece)]
            if wpx.size and np.median(wpx) / PPM >= 0.2:
                continue
            if nb.size and (np.unique(nb, return_counts=True)[1] >= 0.2 * nb.size).sum() >= 2:
                drop[sl] |= piece
    if drop.any():
        idx = ndi.distance_transform_edt(drop, return_distances=False, return_indices=True)
        lab = lab[idx[0], idx[1]]
    return lab


def merge_keylines(keys, shape, gap):
    """Keyline pieces become one network where the thread can get from one to the next unseen:
    across a hair-width break (straight), or along the edge both pieces sit on - the boundary between
    the same two colours, where the artwork's own hairline runs - for up to KEY_EDGE_MAX mm.
    The joins are stitched as run stitch. Nothing is ever joined across another shape."""
    L = np.zeros(shape, np.int32)
    for i, c in enumerate(keys, 1):
        L[c["sl"]][c["m"]] = i
    bridge = np.zeros(shape, np.uint8)
    # 1. hair-width breaks
    d, idx = ndi.distance_transform_edt(L == 0, return_indices=True)
    near = L[idx[0], idx[1]]
    best = {}
    for dy, dx in ((0, 1), (1, 0)):
        A, B = near[:shape[0] - dy, :shape[1] - dx], near[dy:, dx:]
        g = d[:shape[0] - dy, :shape[1] - dx] + d[dy:, dx:] + 1
        ys, xs = np.nonzero((A != B) & (g <= 0.6 * PPM))
        for y, x in zip(ys, xs):
            a, b = sorted((int(A[y, x]), int(B[y, x])))
            if (a, b) not in best or g[y, x] < best[(a, b)][0]:
                pa, pb = (idx[0][y, x], idx[1][y, x]), (idx[0][y + dy, x + dx], idx[1][y + dy, x + dx])
                best[(a, b)] = (g[y, x], pa, pb)
    for _, pa, pb in best.values():
        cv2.line(bridge, (int(pa[1]), int(pa[0])), (int(pb[1]), int(pb[0])), 1, thickness=3)
    # 2. along the shared edge
    lab = KEY_CTX.get("lab")
    flanks = defaultdict(list)
    for i, c in enumerate(keys, 1):
        if c.get("flank") and len(c["flank"]) == 2:
            flanks[c["flank"]].append(i)
    k5 = np.ones((5, 5), np.uint8)
    for fl, members in flanks.items():
        if lab is None or len(members) < 2 or not gap:
            continue
        f1, f2 = tuple(fl)
        band = (cv2.dilate((lab == f1).astype(np.uint8), k5) > 0) & (cv2.dilate((lab == f2).astype(np.uint8), k5) > 0)
        own = np.isin(L, members)
        G = np.where(own, L, 0)
        free = band & (L == 0)
        met = {}                                     # (a, b) -> meeting pixel, in order of geodesic distance
        for _ in range(int(gap / 2 * PPM)):
            grown = ndi.grey_dilation(G, size=(3, 3))
            new = free & (G == 0) & (grown > 0)
            if not new.any():
                break
            G = np.where(new, grown, G)
            for dy, dx in ((0, 1), (1, 0)):
                A, B = G[:shape[0] - dy, :shape[1] - dx], G[dy:, dx:]
                ys, xs = np.nonzero((A != B) & (A > 0) & (B > 0) & (new[:shape[0] - dy, :shape[1] - dx] | new[dy:, dx:]))
                for y, x in zip(ys, xs):
                    met.setdefault(tuple(sorted((int(A[y, x]), int(B[y, x])))), (y, x))
        cost_ok = band | own
        for (a, b), (y, x) in met.items():
            pad = int((gap / 2 + 1) * PPM)
            r0, r1, c0, c1 = max(0, y - pad), min(shape[0], y + pad), max(0, x - pad), min(shape[1], x + pad)
            cost = np.where(cost_ok[r0:r1, c0:c1], 1.0, 1e5)
            ends = []
            for k in (a, b):
                ys, xs = np.nonzero(L[r0:r1, c0:c1] == k)
                if not len(ys):
                    break
                j = np.argmin((ys - (y - r0)) ** 2 + (xs - (x - c0)) ** 2)
                ends.append((int(ys[j]), int(xs[j])))
            if len(ends) < 2:
                continue
            p1, t1 = route_through_array(cost, ends[0], (y - r0, x - c0), fully_connected=True, geometric=True)
            p2, t2 = route_through_array(cost, (y - r0, x - c0), ends[1], fully_connected=True, geometric=True)
            if t1 + t2 < 1e5:
                pts = np.array(p1 + p2)[:, ::-1] + [c0, r0]
                cv2.polylines(bridge, [pts.astype(np.int32)], False, 1, thickness=3)
    bridge = (bridge > 0) & (L == 0)
    lbl, n = ndi.label((L > 0) | bridge, structure=np.ones((3, 3)))
    out = []
    for k, sl in enumerate(ndi.find_objects(lbl), 1):
        sl = padded(sl, shape)
        part = measure(lbl[sl] == k)
        if part is None:
            continue
        part.update(sl=sl, stroke=True, key=True, outer=False, bridge=bridge[sl] & part["m"], merged=True)
        out.append(part)
    KEY_CTX["bridge_mm"] = KEY_CTX.get("bridge_mm", 0.0) + skeletonize(bridge).sum() / PPM
    return out


PADC = int(1.2 * PPM)                 # every shape is cut out of the canvas with this much room around it


def padded(sl, shape, pad=None):
    pad = PADC if pad is None else pad
    return tuple(slice(max(0, a.start - pad), min(n, a.stop + pad)) for a, n in zip(sl, shape))


def recrop(piece, inner, outer, shape):
    """`piece` covers slice `inner` of a cut-out that itself covers slice `outer` of the canvas.
    Return the piece on its own padded cut-out, with that cut-out's slice of the canvas."""
    r0, c0 = outer[0].start + inner[0].start, outer[1].start + inner[1].start
    fs = padded((slice(r0, r0 + piece.shape[0]), slice(c0, c0 + piece.shape[1])), shape)
    out = np.zeros((fs[0].stop - fs[0].start, fs[1].stop - fs[1].start), bool)
    out[r0 - fs[0].start:r0 - fs[0].start + piece.shape[0], c0 - fs[1].start:c0 - fs[1].start + piece.shape[1]] = piece
    return out, fs


def paste(shape, comps):
    out = np.zeros(shape, bool)
    for c in comps:
        out[c["sl"]] |= c["m"]
    return out


def measure(m):
    dt = ndi.distance_transform_edt(m)
    widths = 2 * dt[skeletonize(m)] / PPM
    if widths.size == 0:
        return None
    med, p10, p90 = (float(np.percentile(widths, q)) for q in (50, 10, 90))
    return dict(m=m, dt=dt, area=m.sum() / PPM ** 2, med=med, p10=p10, p90=p90, length=widths.size / PPM)


def is_linework(c):
    """A line to stitch as satin along its centre. Hairlines always are. Wider lines must keep an
    even width: outlines and keylines do, letters and flames (which swell and pinch) do not."""
    if c["length"] < 5 * c["med"]:
        return False
    if c["med"] < 1.2:
        return True
    return c["med"] <= 3.0 and c["p90"] <= 1.3 * c["med"]


def split_comp(m, sl, shape):
    """One connected shape -> the pieces to stitch. Areas wider than about 2.6 mm are solid and
    become fills. What is left over is kept as a line only where it is a long, even stretch;
    short or uneven leftovers (serifs, corners, necks) stay with the solid area."""
    c = measure(m)
    if c is None:
        return []
    c["sl"] = sl
    r = int(max(1.3, 0.9 * c["med"]) * PPM)
    thick = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    if thick.sum() < 0.08 * m.sum():                 # no real solid part: one piece, line or shape
        c["stroke"] = is_linework(c)
        return [c]
    solid = ndi.binary_dilation(thick, iterations=int(0.5 * PPM)) & m
    rest = m & ~ndi.binary_dilation(thick, iterations=int(0.3 * PPM))
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        piece = lbl[s2] == j
        if piece.sum() >= 1.5 * PPM ** 2:
            pm, fs = recrop(piece, s2, sl, shape)
            line = measure(pm)
            if line and is_linework(line) and line["length"] >= 5.0:
                line["sl"], line["stroke"] = fs, True
                out.append(line)
                continue
        solid[s2] |= piece
    lbl, _ = ndi.label(solid)
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        pm, fs = recrop(lbl[s2] == j, s2, sl, shape)
        part = measure(pm)
        if part and part["area"] >= 0.25:
            part["sl"], part["stroke"] = fs, False
            out.append(part)
    return out


def analyse_colour(lab, ci, fillable=None):
    """Split one colour into the pieces to stitch and measure each one."""
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            DROPPED.append((sl, m))
            continue
        if area >= 12:
            m = fill_thin_holes(m, lab[sl], fillable)
        for x in split_comp(m, sl, lab.shape):
            if MIXED:
                # a line that is hairline along its whole length and too short to be worth a run stitch
                hair = x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
            else:
                hair = x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)
            if hair:
                DROPPED.append((x["sl"], x["m"]))
            else:
                comps.append(x)
    return comps


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    """Generate stitches for a set of pieces of one colour. `later` = area stitched afterwards:
    solid shapes are grown underneath it so no fabric shows at the joins."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    if MIXED and KEY_BRIDGE:
        keys = [c for c in comps if c.get("key") and not c.get("outer") and c["m"].shape != later.shape
                and ((c["stroke"] and c["med"] < 0.9) or (not c["stroke"] and c["area"] < 8 and c["med"] < 1.3))]
        if len(keys) > 1 and any(c["stroke"] for c in keys):
            ids = {id(c) for c in keys}
            comps = [c for c in comps if id(c) not in ids] + merge_keylines(keys, later.shape, KEY_BRIDGE)
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c["stroke"]:
            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            key = MIXED and (thin or c.get("merged")) and c.get("key") and not c.get("outer")
            if c.get("outer"):
                as_run = False                               # a border round the design is always a satin column
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off, mixed=key, bridge=c.get("bridge"))
            if blocks and not thin:
                blocks = uncovered_patches(m, blocks, fab, off) + blocks
            if thin and not fine:
                warnings.add("%s: lines under 0.9 mm wide in the artwork are stitched as run stitch or at the %.1f mm minimum."
                             % (name, MIN_OUTLINE))
            if fine and not text_reset:
                warnings.add("%s: fine detail or lettering under 0.9 mm wide, stitched in its real shape. Use fine "
                             "thread (60 wt) and a small needle, and check legibility." % name)
        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items


def reset_text(lab, comps, text):
    """Tiny lettering cannot be stitched legibly from a trace. Replace it with the same words set
    in a clean font, at the same place, size and angle. Only a compact group of letter-sized pieces
    under about 6 mm tall qualifies; anything else is left exactly as drawn. Returns True if used."""
    letters = [(ci, x) for ci, c in comps.items() for x in c
               if x["stroke"] and x["med"] < 0.9 and x["length"] < 20
               and max(x["m"].shape) - 2 * PADC <= 8 * PPM]
    if len(letters) < 2:
        return False
    ci = max({c for c, _ in letters}, key=lambda k: sum(1 for c, _ in letters if c == k))
    mask = paste(lab.shape, [x for c, x in letters if c == ci])
    # letters of one word sit close together: keep the largest such group
    groups, n = ndi.label(ndi.binary_dilation(mask, iterations=int(1.5 * PPM)))
    sizes = ndi.sum(mask, groups, range(1, n + 1))
    mask &= groups == (int(np.argmax(sizes)) + 1)
    pieces = ndi.label(mask, structure=np.ones((3, 3)))[1]
    wanted = len(text.replace(" ", ""))
    (cx, cy), (w, h), ang = cv2.minAreaRect(np.argwhere(mask)[:, ::-1].astype(np.float32))
    if w < h:
        w, h, ang = h, w, ang + 90
    if h > 6 * PPM or pieces < 2 or not (0.4 * wanted <= pieces <= 2.5 * wanted):
        return False
    ang = (ang + 90) % 180 - 90
    w, h = w * 0.85, h * 0.85            # traced box includes serifs; keep clear of the outline
    ring = ndi.binary_dilation(mask, iterations=4) & ~mask
    vals, counts = np.unique(lab[ring], return_counts=True)
    lab[mask] = vals[counts.argmax()]
    font = ImageFont.load_default(size=240)
    box = font.getbbox(text)
    img = Image.new("L", (box[2] + 40, box[3] + 40), 0)
    ImageDraw.Draw(img).text((20, 20), text, fill=255, font=font)
    img = img.crop(img.getbbox()).resize((max(2, round(w)), max(2, round(h))), Image.LANCZOS)
    img = np.asarray(img.rotate(-ang, expand=True, resample=Image.BICUBIC)) > 110
    y0, x0 = int(round(cy - img.shape[0] / 2)), int(round(cx - img.shape[1] / 2))
    ys, xs = np.nonzero(img)
    ok = (ys + y0 >= 0) & (ys + y0 < lab.shape[0]) & (xs + x0 >= 0) & (xs + x0 < lab.shape[1])
    lab[ys[ok] + y0, xs[ok] + x0] = ci
    return True


class Linker:
    """Joins shapes of one colour with a travel run instead of a trim, when the run can hide
    under something stitched later (an outline or a darker shape)."""
    MAX_MM, MAX_OWN_MM = 15.0, 6.0

    def __init__(self, own, cover):
        size = (own.shape[1] * RPPM // PPM, own.shape[0] * RPPM // PPM)
        small = lambda a: cv2.resize(a.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0.5
        cov = small(cover)
        self.own = small(own) & ~cov
        self.own = ndi.binary_dilation(self.own, iterations=1) & ~cov      # never bridge a gap between shapes
        d = ndi.distance_transform_edt(cov)
        self.cost = np.where(cov, 1.0 + 4.0 / (d + 0.5), np.where(self.own, 8.0, 1e4))

    def route(self, a, b):
        if dist(a, b) < 0.3:
            return [b]
        h, w = self.cost.shape
        cell = lambda q: (int(np.clip(q[1] * RPPM, 0, h - 1)), int(np.clip(q[0] * RPPM, 0, w - 1)))
        path, _ = route_through_array(self.cost, cell(a), cell(b), fully_connected=True, geometric=True)
        path = np.array(path)
        c = self.cost[path[:, 0], path[:, 1]]
        if (c >= 1e4).any() or self.own[path[:, 0], path[:, 1]].sum() > self.MAX_OWN_MM * RPPM:
            return None
        line = LineString(np.vstack([[a], path[:, ::-1] / RPPM, [b]])).simplify(0.25)
        if line.length > self.MAX_MM:
            return None
        return run_points(list(line.coords), 2.2)[1:]


def link_blocks(blocks, own, cover):
    if len(blocks) < 2:
        return blocks
    lk, out = Linker(own, cover), [blocks[0]]
    for b in blocks[1:]:
        link = lk.route(out[-1][-1], b[0])
        if link is None:
            out.append(b)
        else:
            out[-1] = out[-1] + link[:-1] + b
    return out


def write_svg(path, layers, w_mm, h_mm):
    """Clean colour-separated vector, in stitch order, for converting to objects in Hatch."""
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">'
           % (w_mm, h_mm, w_mm, h_mm)]
    for rgb, name, mask in layers:
        d = []
        for poly in mask_to_polys(mask):
            for ring in [poly.exterior] + list(poly.interiors):
                d.append("M" + " L".join("%.2f,%.2f" % (x, y) for x, y in ring.coords) + "Z")
        out.append('<path id="%s" fill="#%02x%02x%02x" fill-rule="evenodd" d="%s"/>'
                   % (name.replace(" ", "-"), rgb[0], rgb[1], rgb[2], " ".join(d)))
    out.append("</svg>")
    Path(path).write_text("\n".join(out))


def order_items(items, pos):
    """Nearest-neighbour ordering of shapes within one colour."""
    out, left = [], list(items)
    while left:
        i = min(range(len(left)), key=lambda j: dist(pos, left[j][0][0]) if pos else 0)
        blocks = left.pop(i)
        out.extend(blocks)
        pos = blocks[-1][-1]
    return out, pos


def clean_block(pts, min_len=0.3):
    out = [pts[0]]
    for p in pts[1:-1]:
        if dist(out[-1], p) >= min_len:
            out.append(p)
    if dist(out[-1], pts[-1]) > 0.05:
        out.append(pts[-1])
    return out


def tie(a, b):
    d = dist(a, b)
    if d < 1e-6:
        return []
    q = (a[0] + (b[0] - a[0]) / d * 0.6, a[1] + (b[1] - a[1]) / d * 0.6)
    return [a, q, a, q]


# ----------------------------------------------------------------- output

def build_pattern(sequence, centre):
    pat = pe.EmbPattern()
    cx, cy = centre
    for n, (rgb, name, blocks) in enumerate(sequence):
        pat.add_thread({"hex": "#%02x%02x%02x" % tuple(rgb), "name": name})
        if n:
            pat.color_change()
        for b in blocks:
            pts = tie(b[0], b[1]) + b + tie(b[-1], b[-2])[1:]
            pat.move_abs((pts[0][0] - cx) * 10, (pts[0][1] - cy) * 10)
            for x, y in pts:
                pat.stitch_abs((x - cx) * 10, (y - cy) * 10)
            pat.trim()
    pat.end()
    return pat


def render_preview(pat, colours, path, scale=14, ss=2, margin=3.0):
    st = np.array(pat.stitches)
    xs, ys = st[:, 0] / 10.0, st[:, 1] / 10.0
    s = scale * ss
    W, H = int((xs.max() - xs.min() + 2 * margin) * s), int((ys.max() - ys.min() + 2 * margin) * s)
    img = Image.new("RGB", (W, H), (221, 221, 221))
    d = ImageDraw.Draw(img)
    ci, prev = 0, None
    w_out, w_in = max(2, round(0.44 * s)), max(1, round(0.26 * s))
    for x, y, cmd in pat.stitches:
        cmd &= pe.COMMAND_MASK
        p = ((x / 10.0 - xs.min() + margin) * s, (y / 10.0 - ys.min() + margin) * s)
        if cmd == pe.STITCH:
            if prev is not None:
                rgb = colours[min(ci, len(colours) - 1)]
                d.line([prev, p], fill=tuple(int(c * 0.80) for c in rgb), width=w_out)
                d.line([prev, p], fill=tuple(min(255, int(c * 0.97 + 8)) for c in rgb), width=w_in)
            prev = p
        else:
            prev = None
            if cmd == pe.COLOR_CHANGE:
                ci += 1
    img = img.resize((W // ss, H // ss), Image.LANCZOS)
    img.save(path)
    return img


# ----------------------------------------------------------------- vector stage

def vectorize(lab, pal, path, width_mm=None, height_mm=None):
    """Stage 1: colour-separated image -> clean vector (SVG). Curves are fitted to every edge and
    corners stay sharp. Colours are stacked largest-first, and each one reaches a little way under
    the colours above it, so every edge is drawn once (by the upper shape) and no gaps or stray
    slivers can appear between colours. The SVG is the master artwork: it can be checked or
    edited, and stage 2 stitches exactly what it shows."""
    import re
    import vtracer
    order = sorted((k for k in range(len(pal)) if (lab == k).any()), key=lambda k: -(lab == k).sum())
    rank = np.full(len(pal) + 1, -1)                # rank[-1] stays -1 for the background
    for r, k in enumerate(order):
        rank[k] = r
    above = rank[lab]
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    tmp, elements = str(path) + ".tmp", []
    for r, k in enumerate(order):
        m = lab == k
        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(tmp + ".png")
        vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4,
                                        corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                        splice_threshold=45, path_precision=3)
        fill = 'fill="#%02x%02x%02x"' % tuple(int(round(v)) for v in pal[k])
        elements += [e.replace('fill="#000000"', fill) for e in re.findall(r"<path[^>]*/>", Path(tmp + ".svg").read_text())]
    for ext in (".png", ".svg"):
        Path(tmp + ext).unlink()
    ys, xs = np.where(lab != BG)                    # give the file its real-world size
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    if width_mm and height_mm:
        mm = min(width_mm / bw, height_mm / bh)
    else:
        mm = width_mm / bw if width_mm else height_mm / bh
    h, w = lab.shape
    head = ('<?xml version="1.0" encoding="UTF-8"?>\n<svg version="1.1" xmlns="http://www.w3.org/2000/svg" '
            'width="%.3fmm" height="%.3fmm" viewBox="0 0 %d %d">' % (w * mm, h * mm, w, h))
    Path(path).write_text("\n".join([head] + elements + ["</svg>"]) + "\n")


def read_svg(path, width_mm, height_mm, warnings):
    """Stage 2 input: any SVG -> (label map at working resolution, palette, size in mm).
    Filled shapes are painted in document order; stroked lines are painted at their width."""
    from svgelements import SVG, Shape, Path as SvgPath, Move, Line, Close
    svg = SVG.parse(str(path), ppi=25.4)            # with physical units, 1 unit = 1 mm
    physical = any(str(svg.values.get(k, "")).strip().endswith(("mm", "cm", "in", "pt")) for k in ("width", "height"))
    shapes = []                                     # (rgb, [rings], stroke rgb, stroke width)
    for e in svg.elements():
        if not isinstance(e, Shape):
            continue
        fill = e.fill if (e.fill is not None and e.fill.value is not None and e.fill.alpha != 0) else None
        stroke = e.stroke if (e.stroke is not None and e.stroke.value is not None and (e.stroke_width or 0) > 0) else None
        if fill is None and stroke is None:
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
                    n = int(np.clip(sum(abs(b - a) for a, b in zip(ctrl, ctrl[1:])) / 2 + 2, 4, 48))
                    pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, n + 1)[1:])))
            if len(pts) >= 2:
                rings.append(np.array(pts, dtype=float))
        if rings:
            shapes.append(((fill.red, fill.green, fill.blue) if fill else None, rings,
                           (stroke.red, stroke.green, stroke.blue) if stroke else None, float(e.stroke_width or 0)))
    if not shapes:
        raise SystemExit("No filled shapes found in %s" % path)
    allp = np.vstack([r for s in shapes for r in s[1]])
    (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
    first = shapes[0]                               # a full-canvas backing rectangle is not part of the design
    if len(shapes) > 1 and first[0] and len(first[1]) == 1 and len(first[1][0]) <= 6:
        r = first[1][0]
        if np.ptp(r[:, 0]) * np.ptp(r[:, 1]) > 0.98 * (x1 - x0) * (y1 - y0):
            shapes = shapes[1:]
            allp = np.vstack([r for s in shapes for r in s[1]])
            (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
            warnings.add("Ignored a full-size background rectangle in the vector file.")
    if width_mm and height_mm:
        mm = min(width_mm / (x1 - x0), height_mm / (y1 - y0))
    elif width_mm or height_mm:
        mm = width_mm / (x1 - x0) if width_mm else height_mm / (y1 - y0)
    else:
        mm = 1.0 if physical else 25.4 / 96
    pad, k = 2.0, mm * PPM
    W, H = int(math.ceil((x1 - x0) * k + 2 * pad * PPM)), int(math.ceil((y1 - y0) * k + 2 * pad * PPM))
    lab = np.full((H, W), BG, np.int32)
    pal = []

    def index(rgb):
        for i, c in enumerate(pal):
            if sum((a - b) ** 2 for a, b in zip(c, rgb)) < 12 ** 2:
                return i
        pal.append(tuple(int(v) for v in rgb))
        return len(pal) - 1

    to_px = lambda r: np.round(((r - [x0, y0]) * k + pad * PPM) * 16).astype(np.int32)   # 1/16 px precision
    for fill, rings, stroke, sw in shapes:
        if fill:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], index(fill), shift=4)
        if stroke:
            cv2.polylines(lab, [to_px(r) for r in rings], False, index(stroke), thickness=max(1, int(round(sw * k))), shift=4)
    return lab, pal, ((x1 - x0) * mm, (y1 - y0) * mm)


def match_report(target, sequence, order, pal, path, tol=0.3):
    """Simulate the stitch-out (which thread ends up on top at every point) and compare it,
    edge for edge, with the vector artwork."""
    top = np.full(target.shape, BG, np.int32)
    # Thread is about 0.4 mm wide but ends at the needle hole, so draw each stitch thin and then
    # close the gaps between neighbouring rows: this covers like thread without overshooting edges.
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
    for ci, (_, _, blocks) in zip(order, sequence):
        layer = np.zeros(target.shape, np.uint8)
        for b in blocks:
            cv2.polylines(layer, [np.round(np.array(b) * PPM).astype(np.int32)], False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = int(ci)
    design = target != BG
    wrong, spill = design & (top != target), ~design & (top != BG)
    edges = np.zeros(target.shape, bool)
    edges[:, 1:] |= target[:, 1:] != target[:, :-1]
    edges[1:] |= target[1:] != target[:-1]
    d = ndi.distance_transform_edt(~edges) / PPM     # mm from the nearest edge of the artwork
    off = wrong | spill
    n = float(design.sum())
    stats = dict(tolerance_mm=tol,
                 exact_match_pct=round(100 * (1 - wrong.sum() / n), 2),
                 match_within_tolerance_pct=round(100 * (1 - (wrong & (d > tol)).sum() / n), 2),
                 outside_design_beyond_tolerance_pct=round(100 * (spill & (d > tol)).sum() / n, 2),
                 typical_edge_deviation_mm=round(float(np.percentile(d[off], 50)), 2) if off.any() else 0.0,
                 worst_edge_deviation_mm=round(float(np.percentile(d[off], 99.5)), 2) if off.any() else 0.0)
    colours = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    art, sim = colours[target + 1], colours[top + 1]
    diff = (0.35 * art + 0.65 * 255).astype(np.uint8)
    diff[off & (d <= tol)] = (255, 170, 0)           # inside tolerance: orange
    diff[off & (d > tol)] = (230, 0, 160)            # beyond tolerance: magenta
    h, w = target.shape
    sheet = Image.new("RGB", (3 * w + 40, h + 44), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (im, label) in enumerate(((art, "Vector artwork"), (sim, "Stitch simulation (top thread)"),
                                     (diff, "Difference: orange within %.1f mm, magenta beyond" % tol))):
        sheet.paste(Image.fromarray(im), (10 + i * (w + 10), 36))
        dr.text((14 + i * (w + 10), 6), label, fill="black", font=ImageFont.load_default(size=22))
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(path)
    return stats


def machine_format(machine):
    m = (machine or "").lower()
    for key, fmt in MACHINE_FORMATS:
        if key in m:
            return fmt
    return "dst"


def colour_name(rgb):
    names = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (230, 20, 20), "green": (30, 160, 60),
             "lime green": (190, 250, 20), "blue": (30, 70, 200), "navy": (20, 30, 90), "yellow": (250, 220, 30),
             "orange": (245, 130, 30), "pink": (255, 120, 200), "purple": (110, 30, 130), "brown": (120, 70, 40),
             "grey": (128, 128, 128), "gold": (200, 160, 60), "sky blue": (120, 190, 240), "teal": (20, 140, 140)}
    return min(names, key=lambda k: sum((a - b) ** 2 for a, b in zip(names[k], rgb)))


def digitize(image, out, width_mm=None, height_mm=None, machine=None, software=None, fabric=None,
             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True):
    is_vector = str(image).lower().endswith(".svg")
    if not is_vector and not width_mm and not height_mm:
        raise SystemExit("Give --width-mm and/or --height-mm")
    fabric = fabric or PLACEMENT_FABRIC.get((placement or "").lower(), "twill")
    fab = dict(FABRICS[fabric])
    fab["pull"] += bold                          # house style: bolder outlines and satin edges
    warnings, notes = set(), []
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    # stage 1: image -> vector master (skipped when the client already sent a vector)
    vector = Path(image)
    if not is_vector:
        if min(Image.open(image).size) < 400:
            warnings.add("Source image is small - edges may trace roughly; a larger image is recommended.")
        rgb, alpha = load_image(image)
        lab0, pal0 = separate_colours(rgb, alpha)
        vector = Path(str(out) + "_vector.svg")
        vectorize(lab0, pal0, vector, width_mm, height_mm)
    # stage 2: vector -> stitches
    lab, pal, (w_mm, h_mm) = read_svg(vector, width_mm, height_mm, warnings)
    if thread_colours:                           # snap detected colours to the client's thread list
        tc = [tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for h in thread_colours]
        remap = [min(range(len(tc)), key=lambda j: sum((a - b) ** 2 for a, b in zip(tc[j], c))) for c in pal]
        new = np.full_like(lab, BG)
        for i, j in enumerate(remap):
            new[lab == i] = j
        lab, pal = new, tc
    target = lab.copy()                          # the artwork exactly as drawn, for the match report
    lab = clean_tails(lab, len(pal))

    def analyse_all(fillable=None):
        out = {}
        for ci in range(len(pal)):
            if (lab == ci).any():
                c = analyse_colour(lab, ci, fillable(ci) if fillable else None)
                if c:
                    out[ci] = c
        return out

    DROPPED.clear()
    comps = analyse_all()
    if DROPPED:                                  # scraps that will not be stitched must not leave bare fabric
        gone = np.zeros(lab.shape, bool)
        for sl_, m_ in DROPPED:
            gone[sl_] |= m_
        gone &= lab != BG
        idx = ndi.distance_transform_edt(gone, return_distances=False, return_indices=True)
        lab = lab[idx[0], idx[1]]
        comps = analyse_all()
    if text:
        if reset_text(lab, comps, text):
            comps = analyse_all()
        else:
            text = None
            warnings.add("The wording for tiny text was not used: no group of letters under 6 mm tall was found. "
                         "Normal lettering is stitched as drawn.")
    total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
    outline = {ci: sum(x["area"] for x in c if x["stroke"]) > 0.5 * total[ci] for ci, c in comps.items()}
    lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    design = lab != BG

    def build_passes(comps):
        """Stitch order. 1: solid areas, lightest thread first, so a dark thread never lies under a
        light one. 2: line work (keylines, outlines, lettering), smallest first, so the main
        outline goes on last. 3: a border that runs round the outside of the design. A colour
        that is mostly line work keeps its small solid details with its lines, in one pass."""
        solids, lines, borders = [], [], []
        for ci, c in comps.items():
            for x in c:
                if "outer" not in x and x["m"].shape != lab.shape:
                    ring = ndi.binary_dilation(x["m"], iterations=3) & ~x["m"]
                    x["outer"] = bool(x["stroke"] and x["length"] >= 20 and (lab[x["sl"]][ring] == BG).mean() >= 0.35)
                    nb = lab[x["sl"]][ring]
                    nb = nb[nb != ci]
                    vals, cnts = np.unique(nb, return_counts=True) if nb.size else (np.array([]), np.array([]))
                    x["key"] = bool(nb.size and (cnts >= 0.2 * nb.size).sum() >= 2)
                    x["flank"] = frozenset(int(v) for v in vals[np.argsort(-cnts)[:2]]) if x["key"] else None
            shapes = [x for x in c if not x["stroke"]]
            strokes = [x for x in c if x["stroke"]]
            if outline[ci]:                          # a line colour: its small solid details ride with its lines
                details = [x for x in shapes if x["area"] < 60]
                big = [x for x in shapes if x["area"] >= 60]
                own = details + [x for x in strokes if not x["outer"]]
            else:                                    # a fill colour: only long lines (keylines) go on later
                big = shapes + [x for x in strokes if x["length"] < 20 and not x["outer"]]
                own = [x for x in strokes if x["length"] >= 20 and not x["outer"]]
            outer = [x for x in strokes if x["outer"]]
            if big:
                solids.append((ci, big))
            if own:
                lines.append((ci, own))
            if outer:
                borders.append((ci, outer))
        area = lambda p: sum(x["area"] for x in p[1])
        solids.sort(key=lambda p: -lum(pal[p[0]]))
        if solids:                                   # a dominant light colour goes first, as the base layer
            top = max(solids, key=area)
            if total[top[0]] >= 0.40 * design.sum() / PPM ** 2 and lum(pal[top[0]]) > 40:
                solids.remove(top)
                solids.insert(0, top)
        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
        merged = []
        for ci, c in seq:                            # the same thread twice in a row is one pass
            if merged and merged[-1][0] == ci:
                merged[-1] = (ci, merged[-1][1] + c)
            else:
                merged.append((ci, c))
        return merged

    passes = build_passes(comps)
    # holes stay open where the detail inside them is stitched earlier; they are filled over where
    # it is stitched later, on top
    first = {}
    for n, (ci, _) in enumerate(passes):
        first.setdefault(ci, n)
    comps = analyse_all(lambda ci: {cj for cj, _ in passes[first.get(ci, len(passes)) + 1:]})
    comps = {ci: c for ci, c in comps.items() if ci in outline}
    passes = build_passes(comps)

    # Base layer, as a digitizer would lay it: when one light colour makes up most of the design,
    # fill the whole silhouette with it in one go and stitch everything else on top.
    base = passes[0][0]
    if (base_fill and len(passes) > 1 and not outline[base] and lum(pal[base]) > 40
            and total[base] >= 0.40 * design.sum() / PPM ** 2):
        whole = dict(m=design, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=design.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
        passes[0] = (base, [whole])                  # the base covers this colour's own shapes and thin lines
        passes = [passes[0]] + [(ci, [x for x in c if not (ci == base and x["stroke"] and not x.get("outer"))])
                                for ci, c in passes[1:]]
        passes = [(ci, c) for ci, c in passes if c]
        notes.append("Base layer: %s fills the whole design; the other colours are stitched on top."
                     % colour_name(pal[base]))
    pmask = [paste(lab.shape, c) for _, c in passes]

    KEY_CTX["lab"] = lab
    sequence, seq_ci, pos = [], [], None
    for n, (ci, pcomps) in enumerate(passes):
        later, cover = np.zeros(lab.shape, bool), np.zeros(lab.shape, bool)
        for (cj, _), mk in zip(passes[n + 1:], pmask[n + 1:]):
            later |= mk
            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= mk
        name = colour_name(pal[ci])
        items = stitch_colour(pcomps, later, fab, FILL_ANGLES[n % len(FILL_ANGLES)], warnings, name, bool(text))
        blocks, pos = order_items(items, pos)
        blocks = link_blocks([b for b in blocks if len(b) > 1], pmask[n], cover)
        if not blocks:
            continue
        sequence.append((pal[ci], name, [clean_block(b) for b in blocks]))
        seq_ci.append(ci)
        if DEBUG:
            print("  %-11s pieces %3d -> blocks %3d" % (name, len(items), len(blocks)), file=sys.stderr)

    centre = (lab.shape[1] / PPM / 2, lab.shape[0] / PPM / 2)
    pat = build_pattern(sequence, centre)
    # the stitch plan itself, so any format can be exported later without running the pipeline again
    Path(str(out) + "_stitches.json").write_text(json.dumps({
        "centre": [float(centre[0]), float(centre[1])],
        "colours": [{"rgb": [int(v) for v in rgb], "name": name,
                     "blocks": [[[round(float(x), 2), round(float(y), 2)] for x, y in b] for b in blocks]}
                    for rgb, name, blocks in sequence]}))
    fmt = machine_format(machine)
    files = [] if is_vector else [vector.name]
    for f in dict.fromkeys(["dst", fmt]):
        pe.write(pat, str(out) + "." + f)
        files.append(out.name + "." + f)
    render_preview(pat, [s[0] for s in sequence], str(out) + "_preview.png")
    match = match_report(target, sequence, seq_ci, pal, str(out) + "_match.png")

    cmds = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
    ext = pat.bounds()
    per_colour, n = [], 0
    for rgbc, name, blocks in sequence:
        per_colour.append(dict(order=len(per_colour) + 1, name=name, hex="#%02x%02x%02x" % tuple(rgbc),
                               stitches=sum(len(b) + 6 for b in blocks)))
    sheet = dict(source=str(image), placement=placement, fabric=fabric, machine=machine, software=software,
                 files=files, width_mm=round((ext[2] - ext[0]) / 10, 1), height_mm=round((ext[3] - ext[1]) / 10, 1),
                 stitches=cmds.count(pe.STITCH), colour_changes=cmds.count(pe.COLOR_CHANGE),
                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match,
                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings))
    Path(str(out) + "_worksheet.json").write_text(json.dumps(sheet, indent=2))
    return sheet


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Auto-digitize a logo image into an embroidery file")
    ap.add_argument("image", help="logo as PNG/JPG/WEBP, or a vector SVG")
    ap.add_argument("--out", required=True, help="output path without extension")
    ap.add_argument("--width-mm", type=float)
    ap.add_argument("--height-mm", type=float)
    ap.add_argument("--machine", help='machine model, e.g. "Brother PE800" - picks the file format')
    ap.add_argument("--software", help="client's machine software (recorded on the worksheet)")
    ap.add_argument("--fabric", choices=sorted(FABRICS))
    ap.add_argument("--placement", help="left-chest, cap-front, back, sleeve, patch, towel")
    ap.add_argument("--text", help="words in the logo's small lettering; re-set cleanly instead of traced")
    ap.add_argument("--bold", type=float, default=0.0, help="extra satin width per side in mm (bolder outlines)")
    ap.add_argument("--no-base", action="store_true", help="never lay one colour under the whole design")
    ap.add_argument("--colors", help="comma-separated thread colours as hex, e.g. #000000,#ffffff")
    a = ap.parse_args()
    sheet = digitize(a.image, a.out, a.width_mm, a.height_mm, a.machine, a.software, a.fabric, a.placement,
                     a.colors.split(",") if a.colors else None, a.text, a.bold, not a.no_base)
    print(json.dumps(sheet, indent=2))
