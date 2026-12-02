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
from scipy.spatial import cKDTree            # painted artwork: nearest needle point for a side trip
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

# --- spike-layers (throwaway trial). Nothing below has been sewn; every number needs a sew-out.
PULL_FRAC = 0.15          # satin pull per side as a share of the column width (practice lens rule, engines/x-practice)
PULL_CAP_SCALE = 0.6      # fabric pull cap scaled to the hand-digitized bull: 0.13-0.15 mm measured on pique against 0.25 in FABRICS (diag/lead/hand_pull.py)
GROUND = True             # lay a dark ground under a lettering panel (False = the same engine without the new layering)
GROUND_SPAN = 3.0         # mm, closing radius that links dark solid pieces across a letter stroke (saints strokes: p90 5.5 mm at 88 mm, so 6 mm must be bridged)
GROUND_CARRY = 0.75       # a dark field is a ground when the lighter shapes on it are worth at least this share of its own dark area (measured: saints lettering 1.34-1.38 at 70-100 mm; the nearest other field, black round the cross alone, 0.43)
GROUND_BAND = 0.25        # dead band round GROUND_CARRY: inside it the decision is flagged 'marginal' on the worksheet for the reviewer
GROUND_LUM = 40           # luminance margin (0-255) by which the shapes on a ground must be lighter; the same 40 the base-layer test uses
GROUND_MIN_AREA = 40.0    # mm2 of dark solid area in a field; smaller is a detail, not a ground (the engine's own edge-run underlay limit)
INSIDE_ONE = 0.60         # a dark piece with this share of its rim on ONE lighter fill shape, or lying in its hole, is a detail on top (pupil, nostril)
HOST_SHARE = 0.50         # a lighter shape belongs to the panel when at least this share of its area lies inside the dark field
SET_IN = 0.80             # a shape is 'set in' the dark colour when this share of its 0.5 mm rim (other light shapes not counted) is that colour (measured: saints letters 0.94-1.00, frog shirt stripes 0.48-0.52, an orange flame core in red 0.68)
SIB_SEED = 0.10           # same-colour siblings of hosted shapes are added only if the hosted ones hold this share of the whole group (measured: saints silver 0.28 at every size)
GROUND_MIN_SHAPES = 2     # a ground carries shapes, plural; a dark piece with one highlight in it is not a panel
SHAPE_MIN = 4.0           # mm2, smaller pieces and shapes are not counted by the ground rule (a 2 x 2 mm speck)
RIM = 0.5                 # mm, width of the rim in which a shape's surroundings are read (wider than a hairline, narrower than an outline)
KEY_HUG = 1.0             # mm, a lighter shape lying this close to the hosted shapes (their keyline) rides on the ground with them
RULE_PPM = 4              # the ground rule works on a 4 px/mm copy of the label map (closing with a 3 mm disc at 16 px/mm costs seconds)
PANEL_GAP = 1.5           # mm, closing radius that fills the dark channels between letters into the panel (critic's ground.py used 1.5)
LETTER_ANGLE_MIN = 45     # degrees between the ground rows and the rows of the shapes stitched on it (critic's proposal)
LIGHT_ON_DARK = 1.10      # density factor for a light fill stitched on a dark ground (critic's proposal: about 10% closer)
LETTER_ROW_PULL = True    # extend the row ends of a fill stitched on top of the ground by the fabric pull cap (tatami pulls in along its rows)
GAP_SHARE = 0.25          # row-end pull may take at most this share of the gap to the facing edge (critic's clearance budget for counters)
KEY_MIN = 0.9             # mm, satin stretches of a keyline on a ground are never narrower than this (x-keylines used 1.0; 0.9 is two thread widths)
KEY_SATIN_ON, KEY_SATIN_OFF = 0.50, 0.40   # mm, drawn width where a keyline turns into satin / back into run (x-keylines used 0.60 / 0.45; one thread is 0.4 mm, so wider than that is a column)
ROUTE_INSET = 0.15        # mm, travel inside a fill keeps this far from its edge and is simplified by no more (was 0.25 outside / 0.3: links showed beside the letters)
KEY_RUN = 1.2             # mm, run stitch length on the hairline stretches of a keyline (x-keylines used 1.8, which cuts the curves of letters into chords)
KEY_LAP = 0.10            # mm, a keyline satin reaches this far onto the letter it follows (0.15 put 66 mm2 of gold on the letters in the simulation)
THREAD = 0.4              # mm, width of a 40 wt thread as it lies
STUB_ASPECT = 4.0         # a split-off leftover is a line only if its area is at least this many times its widest point squared (lettering lens)
FOLD_SHARE = 0.05         # long thin lines of a fill colour get their own later pass only if they hold this share of the colour (plan, layers step B)
SPLIT_LEN = 6.8     # mm, longest stitch left whole: 7 mm keeps the satin look (Wilcom); 6.8 because DST rounds every needle point to 0.1 mm
SPLIT_AT = (0.38, 0.50, 0.62)   # where a split stitch is pierced, as a share of its length from one fixed side of the column, cycled stitch by stitch (brick pattern; 0.12 apart = twice the 6 % "lined up" limit)
SPLIT_SAME_COLUMN = 0.5     # |cosine| between two split stitches above which they belong to one column (60 degrees; neighbours in a satin differ by a few degrees)
LETTER_SATIN = True       # letters on a ground are stitched as turning satin columns (False = one flat fill each)
LETTER_MAX_STROKE = 8.0   # mm, a letter whose strokes (90th percentile) are wider than this stays a fill
LETTER_LAP = 0.7          # mm, a column that joins another reaches this far under it
LETTER_TURN = 0.40        # two strokes at a junction run on as ONE column when the cosine of their turn is above this (about 66 degrees off straight)
LETTER_CORNER = 65.0      # degrees, a column is cut where its centreline turns more sharply than this
LETTER_MISS = 0.08        # share of a letter the columns may leave bare before it falls back to a flat fill
LETTER_SPILL = 0.05       # share of a letter's area the columns may stitch outside it before it falls back
LETTER_REACH = (1.9, 0.6) # a column looks for its edge up to 1.9 x its half-width + 0.6 mm from the centreline
KEY_BAND = True           # a keyline round letters on a ground is one satin band laid UNDER the letter's edge, stitched before the letter
KEY_UNDER = 0.5           # mm, the band reaches this far under the letter (the letter's satin edge then lies on it)
KEY_PEEK = 0.3            # mm of keyline left showing where the drawing has only a hairline (drawn about 0.2 mm; a thread is 0.4 mm wide, the rest of it lies under the letter). Not sewn yet: raise towards 0.4 if the line sinks into the pile
KEY_GAP_SHARE = 0.3       # the band (with its pull compensation) takes at most this share of the gap to the next shape, unless the drawing itself takes more
KEY_REACH = 2.5           # mm, a keyline (or the shadow it thickens into) is followed this far out from the letter
LETTER_LOG = None         # set to a list to collect the columns of each letter (debug drawings)
DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)
TOO_SMALL = ("At %.1f x %.1f mm nothing in this artwork is large enough to stitch. Sizes are in millimetres: "
             "for 5 cm enter 50, for 5 inches enter 127.")     # the one refusal of an order too small to stitch, for flat and painted artwork alike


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
        inner = poly.buffer(-ROUTE_INSET)                # a straight link must stay clear of the edge, or it shows beside the fill
        self.poly = inner if not inner.is_empty else poly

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
        cost = np.where(self.mask == 0, 400.0, np.where(self.filled == 0, np.where(self.edge, 3.0, 1.0), 30.0))
        path, _ = route_through_array(cost, s, e, fully_connected=True, geometric=True)
        path = np.array(path)
        if (self.mask[path[:, 0], path[:, 1]] == 0).sum() > 4:
            return None
        mm = np.stack([path[:, 1] / RPPM + self.ox, path[:, 0] / RPPM + self.oy], axis=1)
        line = LineString(np.vstack([[a], mm, [b]])).simplify(ROUTE_INSET)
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


def plan_sections(sections, pos, root=None):
    """Stitch order for the sections of one fill: a depth-first walk of the section graph, each
    section stitched only after everything beyond it (leaves first) and finishing on the side that
    touches its parent. Every travel run then crosses area that is still unstitched, so the rows
    that follow cover it. (engines/x-fills, option 'order') Returns [(section index, from_top, x-range of the parent's adjoining row)]."""
    n = len(sections)
    adj = [[] for _ in range(n)]                    # (neighbour, True if the neighbour lies above)
    first = {}
    for i, s in enumerate(sections):
        first.setdefault(s[0][0], []).append(i)
    for i, s in enumerate(sections):
        k, _, x0, x1 = s[-1]
        for j in first.get(k + 1, []):
            _, _, a0, a1 = sections[j][0]
            if a0 < x1 and x0 < a1:
                adj[i].append((j, False))           # j is below i
                adj[j].append((i, True))            # i is above j
    def near(i):
        if pos is None:
            return 0.0
        s = sections[i]
        return min(dist(pos, (r[c], r[1])) for r in (s[0], s[-1]) for c in (2, 3))
    if root is None and pos is not None:
        # try every section as the one stitched last; keep the plan that starts nearest to where we are
        best = None
        for r0 in range(n):
            plan = plan_sections(sections, pos, r0)
            i, top, _ = plan[0]
            row = sections[i][0] if top else sections[i][-1]
            d = min(dist(pos, (row[2], row[1])), dist(pos, (row[3], row[1])))
            if best is None or d < best[0]:
                best = (d, plan)
        return best[1]
    seen, out = set(), []
    todo = sorted(range(n), key=near)
    if root is not None:
        todo = [root] + [i for i in todo if i != root]
    for root in todo:
        if root in seen:
            continue
        # iterative depth-first walk; post-order
        stack = [(root, None, iter(sorted(adj[root], key=lambda e: near(e[0]))))]
        seen.add(root)
        while stack:
            i, above, it = stack[-1]
            for j, j_above in it:
                if j not in seen:
                    seen.add(j)
                    # j's parent is i: i lies above j exactly when j is below i
                    prow = sections[i][0] if j_above else sections[i][-1]     # parent's row next to j
                    stack.append((j, (not j_above, (prow[2], prow[3])), iter(sorted(adj[j], key=lambda e: near(e[0])))))
                    break
            else:
                stack.pop()
                if above is None:
                    top = True if pos is None else (dist(pos, (sections[i][0][2], sections[i][0][1]))
                                                    <= dist(pos, (sections[i][-1][2], sections[i][-1][1])))
                    out.append((i, top, None))
                else:
                    out.append((i, not above[0], above[1]))   # parent above -> start at the bottom, finish at the top
    return out


def fill_points(poly, angle, spacing, L, start, router, mark=False):
    """Tatami fill of one polygon. Returns blocks (lists of points); a new block means a trim."""
    rp = affinity.rotate(poly, -angle, origin=(0, 0))
    sections = [s for s in build_sections(row_segments(rp, spacing)) if s]
    rot = lambda p: affinity.rotate(LineString([p, p]), -angle, origin=(0, 0)).coords[0]
    unrot = lambda pts: [tuple(c) for c in affinity.rotate(LineString(pts + pts[:1]), angle, origin=(0, 0)).coords[:len(pts)]]
    blocks, cur, pos = [], [], (rot(start) if start else None)
    remaining = list(range(len(sections)))
    if mark and len(sections) > 1:                  # top layer: leaves first, so no travel lies on finished rows
        for i, top, pint in plan_sections(sections, pos):
            s = sections[i]
            r = s[0] if top else s[-1]
            left = True if pos is None else dist(pos, (r[2], r[1])) <= dist(pos, (r[3], r[1]))
            if pint is not None:                    # finish on the side that opens into the parent
                e = s[-1] if top else s[0]          # the row stitched last
                gap = lambda x: max(pint[0] - x, 0.0, x - pint[1])
                if abs(gap(e[2]) - gap(e[3])) > 0.5:
                    left = gap(e[2]) < gap(e[3])
            pts = unrot(section_points(s, L, top, left))
            if cur:
                link = router.route(cur[-1], pts[0])
                if link is None:
                    blocks.append(cur)
                    cur = []
                else:
                    cur.extend(link[:-1])
            cur.extend(pts)
            router.mark(pts)
            pos = rot(cur[-1])
        remaining = []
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


def tatami(poly, angle, fab, on_top=False):
    """on_top: a light fill stitched on a dark ground. The ground is its underlay, so it gets an edge
    run round every ring (outline and counters) and a closer top layer, and no tatami underlay."""
    blocks = []
    spacing = fab["fill"] / LIGHT_ON_DARK if on_top else fab["fill"]
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        router = Router(p)
        seq = []
        if on_top:
            for q in sorted(polys_of(p.buffer(-0.4)), key=lambda g: -g.area):
                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area > 1.0]:
                    seq.append([run_points(list(ring.coords), 2.0)])
        elif p.area > 40:                                   # edge-run underlay
            inner = polys_of(p.buffer(-0.5))
            if inner:
                seq.append([run_points(list(max(inner, key=lambda g: g.area).exterior.coords), 2.5)])
        if p.area > 15 and not on_top:                      # tatami underlay, across the top stitching
            for q in polys_of(p.buffer(-0.6)):
                seq.append(fill_points(q, angle + 45, UNDERLAY_SPACING, UNDERLAY_STITCH, None, router))
        cur = []
        for n, part in enumerate(seq + [None]):
            if part is None:                                # top layer, started where the underlay ended
                part = fill_points(p, angle, spacing, FILL_STITCH, cur[-1] if cur else None, router, True)
            for b in part:
                if not b:
                    continue
                if cur:                              # this link is stitched BEFORE the rows of `b`: route it as such
                    keep, router.filled = router.filled, np.zeros_like(router.filled)
                    link = router.route(cur[-1], b[0])
                    router.filled = keep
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

def pull_comp(width, cap, bold=0.0):
    """Pull compensation per side in mm for a satin stitch of drawn length `width`: proportional
    to the stitch, capped at the fabric value; the house 'bold' is added on top."""
    return np.minimum(cap, PULL_FRAC * np.maximum(width, 0.0)) + bold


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
    pull = lambda w: float(pull_comp(w, fab["pull"], fab.get("bold", 0.0)))
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]
    under = []
    step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
    for n, (y, x0, x1) in enumerate(spans[::step]):
        w = x1 - x0
        inset = min(0.4, w * 0.25)
        under.append((x0 + inset if n % 2 == 0 else x1 - inset, y) if w > 1.6 else ((x0 + x1) / 2, y))
    top = [((x0 - pull(x1 - x0)) if n % 2 == 0 else (x1 + pull(x1 - x0)), y) for n, (y, x0, x1) in enumerate(spans[::-1])]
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


def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,
                taper=(False, False), key_min=None, avoid=None, bridge=False, reach=None):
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
    raw = [np.minimum(r[:, 2], MAX_SATIN / 2 + 0.5)] * 2
    w = int(0.5 / fine_step) | 1                    # take out pixel jitter (0.5 mm window)
    smooth = lambda v, w=w: np.convolve(np.pad(v, w // 2, mode="edge"), np.ones(w) / w, mode="valid") if n >= w else v
    if mask is not None:                            # measure each side to the real edge, not an estimate
        tmax = np.clip(1.6 * r[:, 2] + 0.3, 0.9, MAX_SATIN / 2 + 0.5)
        if reach:                                   # a letter: its serifs flare well beyond the stem
            tmax = np.clip(reach[0] * r[:, 2] + reach[1], 1.0, MAX_SATIN / 2 + 0.5)
        raw = [None, None]
        for j, sign in enumerate((1.0, -1.0)):
            e = ray_edge(mask, r[:, :2], nrm * sign, tmax, off)
            ok = np.isfinite(e) & (e > 0.08)
            if bridge and ok.any():                 # across a junction the edge carries straight on
                idx = np.arange(n)
                raw[j] = smooth(np.interp(idx, idx[ok], e[ok]))
            else:
                raw[j] = smooth(np.where(ok, e, hw))
    if key_min:
        # a keyline: bring the column up to its minimum width on the side away from the shapes it
        # must not eat (the letters), so the extra thread lies on the ground
        deficit = np.maximum(0.0, key_min - (raw[0] + raw[1]))
        share = np.full(n, 0.5)
        if avoid is not None:
            hit = []
            for j, sign in enumerate((1.0, -1.0)):
                q = r[:, :2] + nrm * sign * (raw[j] + 0.3)[:, None]
                qx = np.clip(np.round(q[:, 0] * PPM).astype(int) - off[1], 0, avoid.shape[1] - 1)
                qy = np.clip(np.round(q[:, 1] * PPM).astype(int) - off[0], 0, avoid.shape[0] - 1)
                hit.append(avoid[qy, qx])
            share = np.where(hit[0] & ~hit[1], 0.0, np.where(hit[1] & ~hit[0], 1.0, 0.5))
            share = smooth(share, int(1.0 / fine_step) | 1)
            lap = [KEY_LAP * smooth(h.astype(float), int(1.0 / fine_step) | 1) for h in hit]
        else:
            lap = [0.0, 0.0]
        comp = np.where(deficit > 0, 0.0, pull_comp(raw[0] + raw[1], pull, bold) if pull > 0 else 0.0)
        left, right = raw[0] + deficit * share + np.maximum(comp, lap[0]), raw[1] + deficit * (1 - share) + np.maximum(comp, lap[1])
    else:
        # one continuous pull function; the minimum width is applied after it, so the stitched
        # width is continuous in the drawn width (no step at 1.2 mm)
        comp = pull_comp(raw[0] + raw[1], pull, bold) if pull > 0 else 0.0
        left, right = (np.maximum(sd + comp, min_hw) * width_scale - inset for sd in raw)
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


def split_sections(a, on=KEY_SATIN_ON, offw=KEY_SATIN_OFF, min_len=1.5):
    """Cut a centreline (x, y, half-width) where the line changes between satin width and hairline.
    Hysteresis stops flicker at the threshold; stretches shorter than min_len join their neighbours.
    Returns [(i0, i1, is_satin)] with shared end points. (engines/x-keylines)"""
    w = 2 * a[:, 2]
    cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a[:, :2], axis=0).T))])
    if cum[-1] < min_len:
        return [(0, len(a) - 1, bool(np.median(w) >= (on + offw) / 2))]
    kind, state = np.zeros(len(a), bool), bool(w[0] >= (on + offw) / 2)
    for i, wi in enumerate(w):
        if state and wi < offw:
            state = False
        elif not state and wi >= on:
            state = True
        kind[i] = state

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
        kind[i0:i1 + 1] = not sat
    return [(i0, min(i1 + 1, len(a) - 1), sat) for i0, i1, sat in rs]


def hug(a, avoid, off):
    """A hairline stretch of a keyline is one thread wide whatever the drawing says. Where the
    drawn line is wider than the thread, move the run towards the letter it follows until the
    thread touches the letter's edge, so no ground shows between letter and keyline."""
    if avoid is None or len(a) < 3:
        return a
    n, k = len(a), max(1, int(0.5 * PPM))
    i = np.arange(n)
    t = a[np.minimum(i + k, n - 1), :2] - a[np.maximum(i - k, 0), :2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    side = np.zeros(n)
    for sign in (1.0, -1.0):
        q = a[:, :2] + nrm * sign * (a[:, 2] + 0.3)[:, None]
        qx = np.clip(np.round(q[:, 0] * PPM).astype(int) - off[1], 0, avoid.shape[1] - 1)
        qy = np.clip(np.round(q[:, 1] * PPM).astype(int) - off[0], 0, avoid.shape[0] - 1)
        side += sign * avoid[qy, qx]
    w = min(n, int(1.0 * PPM) | 1)
    if n >= w:
        side = np.convolve(np.pad(side, w // 2, mode="edge"), np.ones(w) / w, mode="valid")[:n]
    out = a.copy()
    out[:, :2] += nrm * (side * np.maximum(a[:, 2] - THREAD / 2, 0.0))[:, None]     # thread edge on the letter edge
    return out


def mixed_stitches(edges, deg, mask, fab, off, avoid=None):
    """A keyline as a digitizer stitches it: one continuous path per connected line. Stretches at
    satin width are a satin column of at least KEY_MIN with pointed ends; hairline stretches are a
    double run that also carries the thread from one satin stretch to the next. (engines/x-keylines)"""
    parts = []                                       # (node a, node b, centreline, is_satin, taper at a, taper at b)
    for ei, (u, v, a) in enumerate(edges):
        secs = split_sections(a)
        prev = u
        for k, (i0, i1, sat) in enumerate(secs):
            nxt = v if k == len(secs) - 1 else ("cut", ei, k)
            ta = k > 0 or deg[u] == 1
            tb = k < len(secs) - 1 or deg[v] == 1
            parts.append((prev, nxt, a[i0:i1 + 1], sat, ta, tb))
            prev = nxt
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
            if not sat:
                fwd = hug(fwd, avoid, off)
            out.extend(run_points(fwd, 2.0 if sat else KEY_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, off=off, bold=fab.get("bold", 0.0),
                                       taper=(tb, ta), key_min=KEY_MIN, avoid=avoid))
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


def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, avoid=None):
    """Stitch a stroke network with no jumps: underlay runs out along each branch, satin comes back.
    mixed: a keyline on a ground. Each stretch is satin or run stitch by its own width, in one path."""
    branches = skeleton_branches(mask, dt, 0.5 * PPM if (fine or mixed) else 0)
    if not branches:
        return []
    deg = defaultdict(int)
    for u, v, _ in branches:
        deg[u] += 1
        deg[v] += 1
    edges = [(u, v, prep_branch(p, dt, deg[u] == 1, deg[v] == 1, fine, mask, off)) for u, v, p in branches]
    if mixed:                                        # keep the smooth path, but measure the width over 0.5 mm, not 1.5
        for (u, v, a), (_, _, p) in zip(edges, branches):
            w = prep_branch(p, dt, deg[u] == 1, deg[v] == 1, True, mask, off)
            if len(w) == len(a):
                a[:, 2] = w[:, 2]
    if mixed:
        return mixed_stitches(edges, deg, mask, fab, off, avoid)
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
        return satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                           bold=fab.get("bold", 0.0))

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


# ----------------------------------------------------------------- satin lettering

def _trace(skel):
    """Skeleton image -> (neighbours, branches): pixel paths between end points and junctions."""
    S = set(zip(*np.nonzero(skel)))
    nbrs = {}
    for (r, c) in S:
        out = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                q = (r + dr, c + dc)
                if (dr or dc) and q in S:
                    if dr and dc and ((r + dr, c) in S or (r, c + dc) in S):
                        continue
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
    for p in S:
        if len(nbrs[p]) == 2 and all(frozenset((p, q)) not in seen for q in nbrs[p]):
            nodes.add(p)
            branches.append(walk(p, nbrs[p][0]))
    return nbrs, [p for p in branches if len(p) >= 2]


def letter_branches(m, dt):
    """Skeleton of a letter with the twigs that are not columns of their own taken off:
    (a) stubs that never leave their junction;
    (b) serifs: a twig thinner than the stroke it sits on, lying within reach of that stroke's own
        stitches (the corner spurs of a flat end, a slab foot, a beak, a thorn): the stroke flares
        to cover it. A twig as thick as the stroke (the arm of a T) or out of its reach (a long
        spike) stays and becomes a column."""
    skel = skeletonize(m)
    for _ in range(8):
        nbrs, branches = _trace(skel)
        if len(branches) <= 1:
            break
        junc = defaultdict(list)
        for path in branches:
            for pp in ((path, path[::-1]) if path[0] != path[-1] else (path,)):
                if len(nbrs[pp[0]]) >= 3:
                    junc[pp[0]].append(pp)
        drop, seen_n = [], set()
        for n0 in list(junc):
            if n0 in seen_n:
                continue
            cluster, stack, outs = {n0}, [n0], []
            while stack:                              # junctions joined by a twig that never leaves them are one junction
                x = stack.pop()
                for pp in junc[x]:
                    if len(nbrs[pp[-1]]) >= 3 and len(pp) < max(1.3 * max(dt[pp[0]], dt[pp[-1]]), 4):
                        if pp[-1] not in cluster:
                            cluster.add(pp[-1])
                            stack.append(pp[-1])
                    else:
                        outs.append(pp)
            seen_n |= cluster
            twigs = [pp for pp in outs if len(nbrs[pp[-1]]) == 1]
            others = [pp for pp in outs if len(nbrs[pp[-1]]) != 1]
            if not twigs:
                continue
            wb = max(float(dt[q]) for q in cluster)
            arrive = []
            for st in others:                        # direction in which each stroke arrives, and its half-width
                k1 = min(len(st) - 1, int(dt[st[0]]))
                k2 = min(len(st) - 1, k1 + 2 * PPM)
                u = np.array([st[k1][1] - st[k2][1], st[k1][0] - st[k2][0]], float)
                arrive.append((u / max(np.linalg.norm(u), 1e-9), float(dt[st[k1]]), k2 > k1))
            one_stroke = bool(arrive) and all(a[2] for a in arrive) and (
                len(others) == 1 or (len(others) == 2 and float(np.dot(arrive[0][0], arrive[1][0])) < -0.7))
            for tw in twigs:
                L = len(tw)
                if L < 1.2 * wb + 0.2 * PPM:
                    drop.append(tw)
                elif one_stroke:
                    u, hw = arrive[0][0], min(a[1] for a in arrive)
                    v = np.array([tw[-1][1] - tw[0][1], tw[-1][0] - tw[0][0]], float)
                    fwd = float(v @ u)
                    lat = float(np.linalg.norm(v - fwd * u))
                    thin = float(np.median([dt[q] for q in tw[len(tw) // 3:]])) <= 0.75 * hw
                    at_end = len(others) == 1
                    near = lat <= 1.25 * hw + 0.25 * PPM         # it barely leaves the stroke's own column
                    short = L <= 3.2 * hw + 0.5 * PPM                  # a serif is short; a stroke that runs on is not one
                    if short and (thin or near) and lat <= 1.9 * hw + 0.3 * PPM and (not at_end or -0.5 * hw <= fwd <= 3 * hw + 0.5 * PPM):
                        drop.append(tw)
                elif dt[tw[-1]] < min(0.2 * wb, 0.25 * PPM) and L < 1.6 * wb + 0.3 * PPM:
                    drop.append(tw)                  # a corner spur where strokes meet: its tip lies ON the outline
        if not drop:
            break
        for tw in drop:
            for q in tw[1:]:
                skel[q] = False
    # a stroke end that still runs out into one corner of its serif (its twin spur went first):
    # cut it back to where the stroke has its full width; the column is run on straight from there
    nbrs, branches = _trace(skel)
    cut = False
    for path in branches:
        for pp in (path, path[::-1]):
            if len(nbrs[pp[0]]) != 1 or len(pp) < 8:
                continue
            d = np.array([dt[q] for q in pp])
            body = float(np.median(d[len(d) // 4:]))
            if d[0] > 0.45 * body:                   # the tip lies in the middle of the stroke: a true end
                continue
            k = 0
            while k < len(pp) - 1 and d[k] < 0.9 * body:
                k += 1
            if 0 < k < min(len(pp) - 4, 3 * body + 0.5 * PPM):
                for q in pp[:k]:
                    skel[q] = False
                cut = True
    return _trace(skel)[1] if cut else branches


def extend_tip(a, m, off, at_start):
    """Run a centreline (x, y, half-width) straight on to the edge of the shape."""
    b = a if at_start else a[::-1]
    cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(b[:, :2], axis=0).T))])
    j = min(len(b) - 1, int(np.searchsorted(cum, max(1.5, float(b[0, 2])))))
    v = b[0, :2] - b[j, :2]
    n = float(np.linalg.norm(v))
    if n < 1e-6:
        return a
    e = float(ray_edge(m, b[None, 0, :2], (v / n)[None], np.array([5 * b[0, 2] + 1.0]), off)[0])
    if not np.isfinite(e):
        e = 0.75 * float(b[0, 2]) + 0.1              # no edge straight ahead (the stroke turns): half a width on
    if e < 0.15:
        return a
    ext = np.array([[*(b[0, :2] + v / n * max(e - 0.1, 0.0)), b[0, 2]]])
    return np.vstack([ext, a]) if at_start else np.vstack([a, ext])


def letter_chains(m, dt, off):
    """A letter as satin columns. The skeleton is cut into chains: strokes that run straight on
    through a junction stay ONE chain, a stroke that only meets the junction ends there. A chain is
    cut at a sharp corner: the upright stroke (else the level one, else the longer) runs on to the
    tip of the corner and counts as running 'through' it, the other ends there. Returns (chains, at):
    chains = [dict(a=centreline (x, y, half-width) in mm, stops=[(index, node, kind)], closed, free)],
    at = node -> [(chain, index, kind)], kind 'through' or 'end'."""
    branches = letter_branches(m, dt)
    if not branches:
        return [], {}
    deg = defaultdict(int)
    for p in branches:
        deg[p[0]] += 1
        deg[p[-1]] += 1
    par = {}

    def find(x):
        while par.get(x, x) != x:
            x = par[x]
        return x

    kept = []
    for p in branches:                               # junctions joined by a twig that never leaves them are one junction
        u, v = p[0], p[-1]
        if u != v and deg[u] >= 3 and deg[v] >= 3 and len(p) < max(1.3 * max(dt[u], dt[v]), 3):
            par[find(u)] = find(v)
        else:
            kept.append(p)
    ends = defaultdict(list)                         # node -> [(branch, side)]
    for b, p in enumerate(kept):
        ends[find(p[0])].append((b, 0))
        ends[find(p[-1])].append((b, 1))

    def leave(b, side):                              # unit direction in which a branch leaves its junction
        pp = kept[b] if side == 0 else kept[b][::-1]
        k1 = min(len(pp) - 1, int(dt[pp[0]]))
        k2 = min(len(pp) - 1, k1 + int(1.5 * PPM))
        if k2 == k1:
            k1 = 0
        v = np.array([pp[k2][1] - pp[k1][1], pp[k2][0] - pp[k1][0]], float)
        return v / max(np.linalg.norm(v), 1e-9)

    link = {}
    for node, es in ends.items():
        if len(es) == 2 and es[0][0] != es[1][0]:
            link[es[0]], link[es[1]] = es[1], es[0]
        if len(es) < 3:
            continue
        d = [leave(b, s) for b, s in es]
        cand = sorted(((-float(np.dot(d[i], d[j])), i, j) for i in range(len(es)) for j in range(i + 1, len(es))), reverse=True)
        for score, i, j in cand:
            if score < LETTER_TURN:
                break
            if es[i] in link or es[j] in link or es[i][0] == es[j][0]:
                continue
            link[es[i]], link[es[j]] = es[j], es[i]

    used, raw = set(), []

    def follow(b, s):
        seq = []
        while b not in used:
            used.add(b)
            seq.append((b, s))
            nxt = link.get((b, 1 - s))
            if nxt is None:
                return seq, False
            b, s = nxt
        return seq, True

    for b in range(len(kept)):
        for s in (0, 1):
            if b not in used and (b, s) not in link:
                raw.append(follow(b, s))
    for b in range(len(kept)):
        if b not in used:
            raw.append(follow(b, 0))

    pieces, corners = [], defaultdict(list)          # pieces: [pixel path, marks, closed]; corners: node -> [(piece, at start?)]
    for seq, cyc in raw:
        path, marks = [], []
        for b, s in seq:
            pp = kept[b] if s == 0 else kept[b][::-1]
            if not path:
                path = list(pp)
                continue
            a0, b0 = path[-1], pp[0]
            g = max(abs(b0[0] - a0[0]), abs(b0[1] - a0[1]))
            for t in range(1, g):                    # merged junction: bridge the gap in a straight line
                path.append((int(round(a0[0] + (b0[0] - a0[0]) * t / g)), int(round(a0[1] + (b0[1] - a0[1]) * t / g))))
            marks.append((len(path) - (0 if g else 1), find(pp[0]), "through"))
            path.extend(pp if g else pp[1:])
        n0, n1 = find(path[0]), find(path[-1])
        if cyc:                                      # a ring of strokes: close it on its first junction
            if path[-1] != path[0]:
                path.append(path[0])
            marks.insert(0, (0, n0, "through"))
            closed = True
        else:
            closed = path[0] == path[-1] and len(ends[n0]) == 2
            if not closed:
                if len(ends[n0]) > 1:
                    marks.insert(0, (0, n0, "end"))
                if len(ends[n1]) > 1:
                    marks.append((len(path) - 1, n1, "end"))
        # sharp corners
        n = len(path)
        P = np.array(path, float)
        ang = np.zeros(n)
        for i in range(n):
            w = int(max(0.5 * dt[path[i]], 0.5 * PPM))
            if closed:
                ia, ib = (i - w) % (n - 1), (i + w) % (n - 1)
            elif i < 2 * w or i > n - 1 - 2 * w:
                continue
            else:
                ia, ib = i - w, i + w
            v1, v2 = P[i] - P[ia], P[ib] - P[i]
            d = np.linalg.norm(v1) * np.linalg.norm(v2)
            if d > 1e-9:
                ang[i] = math.degrees(math.acos(float(np.clip(np.dot(v1, v2) / d, -1, 1))))
        cuts = []
        for i in np.argsort(-ang):
            if ang[i] < LETTER_CORNER:
                break
            w = int(max(1.5 * dt[path[i]], 1.0 * PPM))
            if any(abs(i - j) < w for j in cuts) or any(abs(i - k) < w for k, _, _ in marks):
                continue
            cuts.append(int(i))
        cuts.sort()
        if not cuts:
            pieces.append([path, marks, closed])
            continue
        sid = len(pieces)
        if closed:                                   # open the ring at its first corner
            j = cuts[0]
            path = path[j:-1] + path[:j + 1]
            marks = sorted(((k - j) % (n - 1), nd, kd) for k, nd, kd in marks)
            bounds = [0] + [c - j for c in cuts[1:]] + [len(path) - 1]
            ids = [("corner", sid, 0)] + [("corner", sid, c) for c in bounds[1:-1]] + [("corner", sid, 0)]
        else:
            bounds = [0] + cuts + [n - 1]
            ids = [None] + [("corner", sid, c) for c in cuts] + [None]
        for k in range(len(bounds) - 1):
            lo, hi = bounds[k], bounds[k + 1]
            # the centre line rounds the corner: take the bend off both strokes, they are run on straight
            cb_lo = int(min(dt[path[lo]], 0.3 * (hi - lo))) if ids[k] else 0
            cb_hi = int(min(dt[path[hi]], 0.3 * (hi - lo))) if ids[k + 1] else 0
            sub = path[lo + cb_lo:hi - cb_hi + 1]
            mk = [(i - lo - cb_lo, nd, kd) for i, nd, kd in marks
                  if lo + cb_lo <= i <= hi - cb_hi and (lo < i < hi or (i == lo and not ids[k]) or (i == hi and not ids[k + 1]))]
            if ids[k]:
                mk.insert(0, (0, ids[k], "corner"))
                corners[ids[k]].append((len(pieces), True))
            if ids[k + 1]:
                mk.append((len(sub) - 1, ids[k + 1], "corner"))
                corners[ids[k + 1]].append((len(pieces), False))
            pieces.append([sub, mk, False])

    for node, pe_ in corners.items():                # who runs on to the tip of each corner
        def rank(item):
            pi, at_start = item
            pth = pieces[pi][0]
            k = min(len(pth) - 1, 3 * PPM)
            a, b = (pth[0], pth[k]) if at_start else (pth[-1], pth[-1 - k])
            v = np.array([a[1] - b[1], a[0] - b[0]], float)
            v /= max(np.linalg.norm(v), 1e-9)
            return (2 if abs(v[1]) >= 0.92 else 1 if abs(v[0]) >= 0.92 else 0, len(pth))
        best = max(pe_, key=rank)
        for item in pe_:
            pi, at_start = item
            i = 0 if at_start else len(pieces[pi][0]) - 1
            pieces[pi][1] = [(j, nd, ("through" if item == best else "end") if (nd == node and j == i and kd == "corner") else kd)
                             for j, nd, kd in pieces[pi][1]]

    chains, at = [], defaultdict(list)
    for path, marks, closed in pieces:
        if len(path) < 3:
            continue
        first = [(nd, kd) for i, nd, kd in marks if i == 0]
        last = [(nd, kd) for i, nd, kd in marks if i == len(path) - 1]
        is_corner = lambda nd: isinstance(nd, tuple) and len(nd) == 3 and nd[0] == "corner"
        free = (not closed and not first, not closed and not last)
        ext_a = not closed and (free[0] or any(is_corner(nd) for nd, kd in first))
        ext_b = not closed and (free[1] or any(is_corner(nd) for nd, kd in last))
        a = prep_branch(path, dt, False, False, False, m, off)
        shift, grew = 0, [False, False]
        if ext_a:
            b = extend_tip(a, m, off, True)
            shift, a = len(b) - len(a), b
            grew[0] = shift > 0
        if ext_b:
            b = extend_tip(a, m, off, False)
            grew[1], a = len(b) > len(a), b
        ci = len(chains)
        stops = [(i + shift, nd, kd) for i, nd, kd in marks]
        for i, nd, kd in stops:
            at[nd].append((ci, i, kd))
        chains.append(dict(a=a, stops=stops, closed=closed, free=free, ext=tuple(grew)))
    return chains, at


def column_edges(a, mask, off, step=0.03):
    """Edges of a satin column along centreline a (x, y, half-width), read off the shape itself.
    Row by row along the centreline the stitch is the chord of `mask` on the line across the
    column. Where the centre lies in the shape: from the centre out to the first edge on each
    side. Where it does not (beyond a slanted end, or under a column that lies on top): the chord
    that carries on from the row before, so the column follows the shape into its corners. A side
    with no edge within reach (a junction) is bridged from the rows either side of it.
    Returns (r, nrm, left, right) for the stretch that has stitches, or None."""
    r = resample(a, step)
    n = len(r)
    if n < 6:
        return None
    k = max(1, int(round(1.0 / step)))
    i = np.arange(n)
    t = r[np.minimum(i + k, n - 1), :2] - r[np.maximum(i - k, 0), :2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    tmax = np.clip(LETTER_REACH[0] * r[:, 2] + LETTER_REACH[1], 1.0, MAX_SATIN / 2 + 0.5)
    S = int(math.ceil(float(tmax.max()) * PPM * 2)) + 1
    ts = np.arange(-S, S + 1) * 0.5 / PPM
    x = np.round((r[:, None, 0] + nrm[:, None, 0] * ts) * PPM).astype(int) - off[1]
    y = np.round((r[:, None, 1] + nrm[:, None, 1] * ts) * PPM).astype(int) - off[0]
    h, w = mask.shape
    inb = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    ins = np.zeros(x.shape, bool)
    ins[inb] = mask[y[inb], x[inb]]
    lim = np.minimum(S, np.floor(tmax * PPM * 2).astype(int))      # reach, in samples either side of the centre
    centre = ins[:, S]
    outp, outm = ~ins[:, S + 1:], ~ins[:, :S][:, ::-1]
    fp = np.where(outp.any(axis=1), np.argmax(outp, axis=1), S)    # samples from the centre to the first gap, + side
    fm = np.where(outm.any(axis=1), np.argmax(outm, axis=1), S)
    lo, hi = S - fm, S + fp                                        # chord as sample indices (inclusive)
    row_ok = centre.copy()

    def follow(i, j):                                # row i has its centre off the shape: carry row j's chord on
        row = ins[i].copy()
        row[:S - lim[i]] = False
        row[S + lim[i] + 1:] = False
        a0, b0 = max(lo[j] - 2, 0), min(hi[j] + 2, 2 * S)
        idx = np.flatnonzero(row[a0:b0 + 1]) + a0
        if idx.size == 0:
            return False
        p = int(idx[np.argmin(np.abs(idx - S))])
        gaps = np.flatnonzero(~row)
        below, above = gaps[gaps < p], gaps[gaps > p]
        l2 = int(below[-1]) + 1 if below.size else 0
        h2 = int(above[0]) - 1 if above.size else 2 * S
        if h2 - l2 < 0.3 * PPM * 2:
            return False
        lo[i], hi[i] = l2, h2
        return True

    for i in range(1, n):
        if not row_ok[i] and row_ok[i - 1]:
            row_ok[i] = follow(i, i - 1)
    for i in range(n - 2, -1, -1):
        if not row_ok[i] and row_ok[i + 1]:
            row_ok[i] = follow(i, i + 1)
    if not row_ok.any():
        return None
    first, last = int(np.argmax(row_ok)), n - 1 - int(np.argmax(row_ok[::-1]))
    if last - first < 6:
        return None
    left = (hi - S + 0.5) * 0.5 / PPM                 # signed: a chord wholly on one side has one of them negative
    right = (S - lo + 0.5) * 0.5 / PPM
    okl = row_ok & (hi - S < lim)                      # an edge was really found (the chord stops short of the reach)
    okr = row_ok & (S - lo < lim)
    w = int(0.5 / step) | 1
    smooth = lambda v: np.convolve(np.pad(v, w // 2, mode="edge"), np.ones(w) / w, mode="valid") if len(v) >= w else v
    sl = slice(first, last + 1)
    out = []
    for val, good in ((left, okl), (right, okr)):
        v, g, ii = val[sl], good[sl], np.arange(last - first + 1)
        out.append(smooth(np.interp(ii, ii[g], v[g]) if g.any() else np.clip(r[sl, 2], 0.3, None)))
    return r[sl], nrm[sl], out[0], out[1]


def zigzag(L, R, spacing):
    """Needle points of a satin column between two edge lines. Stitches are spaced along the longer
    edge, so the outside of a curve stays covered; on the inside, where needle points would pile up
    on one spot, stitches are shortened in turn to different lengths."""
    n = len(L)
    accL = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(L, axis=0).T))])
    accR = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(R, axis=0).T))])
    step, sel, i = spacing / 2, [0], 0
    while i < n - 1:
        d = np.maximum(accL[i + 1:] - accL[i], accR[i + 1:] - accR[i])
        j = int(np.searchsorted(d, step))
        if j >= len(d):
            break
        i += j + 1
        sel.append(i)
    if sel[-1] != n - 1:
        sel.append(n - 1)
    pts = []
    for k, i in enumerate(sel):
        edge, acc = (L, accL) if k % 2 == 0 else (R, accR)
        q = edge[i]
        if k >= 2:
            crowd = (acc[i] - acc[sel[k - 2]]) / spacing
            f = (1.0, 0.55, 0.8, 0.65)[(k // 2) % 4] if crowd < 0.2 else (1.0, 0.6)[(k // 2) % 2] if crowd < 0.45 else 1.0
            if f < 1.0:
                mid = (L[i] + R[i]) / 2
                q = mid + (q - mid) * f
        pts.append((float(q[0]), float(q[1])))
    return pts


def letter_satin(m, fab, off, spacing, facing=None):
    """A letter stitched as a digitizer would: satin columns that turn with the strokes, in one
    continuous path where the letter allows it. Each column is run out with its underlay and
    stitched on the way back. Where columns meet, one lies on top, unbroken (the one that runs
    through the junction, or to the tip of a corner); the other is stitched first, only where the
    top one will not be, plus LETTER_LAP underneath it. Returns None when the columns do not cover
    the letter (the caller then stitches it as a flat fill)."""
    holes, nh = ndi.label(ndi.binary_fill_holes(m) & ~m)
    if nh:                                           # pinholes would put loops in the centre line
        small = np.flatnonzero(np.bincount(holes.ravel())[1:] < 0.5 * PPM ** 2) + 1
        m = m | np.isin(holes, small)
    dt = ndi.distance_transform_edt(m)
    chains, at = letter_chains(m, dt, off)
    if not chains:
        return None
    pull, bold = fab["pull"], fab.get("bold", 0.0)
    done, tops = [False] * len(chains), []
    length = [float(np.hypot(*np.diff(C["a"][:, :2], axis=0).T).sum()) for C in chains]
    shift = np.array([off[1], off[0]])
    lap = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(LETTER_LAP * PPM)) + 1,) * 2)
    foot = {}

    def beyond(seg, at_first):
        """The centreline carried on past the edge of the shape, so a slanted end is stitched to its corner."""
        b = seg if at_first else seg[::-1]
        v = b[0, :2] - b[1, :2]
        d = float(np.linalg.norm(v))
        if d < 1e-6:
            return seg
        ext = np.array([[*(b[0, :2] + v / d * (float(b[0, 2]) + 0.3)), b[0, 2]]])
        return np.vstack([ext, seg]) if at_first else np.vstack([seg, ext])

    def whole(ci):                                   # a chain's centreline with both run-on ends carried past the edge
        a, ext = chains[ci]["a"], chains[ci]["ext"]
        if ext[0]:
            a = beyond(a, True)
        if ext[1]:
            a = beyond(a, False)
        return a

    def blocked(ci):
        """Where chain ci's column lies when stitched on top, less LETTER_LAP round its rim."""
        if ci not in foot:
            F = np.zeros(m.shape, np.uint8)
            E = column_edges(whole(ci), m, off)
            if E is not None:
                r, nrm, left, right = E
                L = (r[:, :2] + nrm * left[:, None]) * PPM - shift
                R = (r[:, :2] - nrm * right[:, None]) * PPM - shift
                rows = np.round(np.stack([L, R], axis=1)).astype(np.int32)
                cv2.polylines(F, list(rows[::2]), False, 1, thickness=3)
            foot[ci] = cv2.erode(F, lap) > 0
        return foot[ci]

    def underlay(seg):
        if len(seg) < 2:
            return []
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6)     # zigzag
        return run_points(seg, 2.0)

    def span(ci, i0, i1, out, parent=None):
        """Stitch chain ci from index i0, where the needle is, to i1 and back again."""
        C = chains[ci]
        a, n = C["a"], len(C["a"])
        step = 1 if i1 >= i0 else -1
        sl = lambda p, q: a[p:q + 1] if q >= p else a[q:p + 1][::-1]
        stops = sorted((s for s in C["stops"] if min(i0, i1) <= s[0] <= max(i0, i1) and (parent is None or s[0] != i0)),
                       key=lambda s: step * s[0])
        prev = i0
        for idx, node, kind in stops:
            out.extend(underlay(sl(prev, idx)))
            prev = idx
            for cj, j, kj in list(at[node]):
                if cj == ci or done[cj]:
                    continue
                n2 = len(chains[cj]["a"])
                if kj == "through":
                    if kind == "through":            # two columns cross: the other one is joined under this one
                        done[cj] = True
                        if chains[cj]["closed"]:
                            b = chains[cj]["a"]
                            chains[cj]["a"] = np.vstack([b[j:], b[1:j + 1]])
                            chains[cj]["stops"] = [((i - j) % (n2 - 1), nd, kd) for i, nd, kd in chains[cj]["stops"]]
                            for nd in at:
                                at[nd] = [(c, (i - j) % (n2 - 1) if c == cj else i, kd) for c, i, kd in at[nd]]
                            span(cj, 0, n2 - 1, out, parent=ci)
                        else:
                            span(cj, j, 0, out, parent=ci)
                            span(cj, j, n2 - 1, out, parent=ci)
                    # kind == "end": we only meet that column. It is left for later and goes on top.
                else:
                    done[cj] = True
                    span(cj, j, n2 - 1 if j < n2 / 2 else 0, out, parent=ci)
        out.extend(underlay(sl(prev, i1)))
        # the satin, from the far end back to the near one; an end that was run on is stitched to its tip
        near = i0
        if C["ext"][0] and i0 == 1 and step > 0:
            near = 0
        if C["ext"][1] and i0 == n - 2 and step < 0:
            near = n - 1
        back = sl(i1, near)
        if (i1 == 0 and C["ext"][0]) or (i1 == n - 1 and C["ext"][1]):
            back = beyond(back, True)
        if (near == 0 and C["ext"][0]) or (near == n - 1 and C["ext"][1]):
            back = beyond(back, False)
        over = set() if parent is None else {parent}
        for idx, node, kind in C["stops"]:
            if kind == "end" and min(near, i1) <= idx <= max(near, i1):
                over |= {cj for cj, _, kj in at[node] if cj != ci and kj == "through"}
        mk = m
        if over:
            blk = np.zeros(m.shape, bool)
            for cj in over:
                blk |= blocked(cj)
            mk = m & ~blk
        E, top = column_edges(back, mk, off), []
        if E is not None:
            r, nrm, left, right = E
            width = left + right
            keep = np.flatnonzero(width >= 0.3)
            if keep.size > 6:
                s2 = slice(int(keep[0]), int(keep[-1]) + 1)
                comp = pull_comp(np.maximum(width[s2], 0.0), pull, bold)
                cl = cr = comp
                if facing is not None:
                    # an edge that faces another letter edge (a counter, the next letter) across a narrow
                    # gap takes at most GAP_SHARE of that gap, so the gap stays open
                    far = np.full(len(comp), 2.0)
                    gl = ray_edge(~facing, r[s2, :2] + nrm[s2] * (left[s2] + 0.05)[:, None], nrm[s2], far, off)
                    gr = ray_edge(~facing, r[s2, :2] - nrm[s2] * (right[s2] + 0.05)[:, None], -nrm[s2], far, off)
                    cl = np.minimum(comp, GAP_SHARE * np.where(np.isfinite(gl), gl, 99.0))
                    cr = np.minimum(comp, GAP_SHARE * np.where(np.isfinite(gr), gr, 99.0))
                L = r[s2, :2] + nrm[s2] * (left[s2] + cl)[:, None]
                R = r[s2, :2] - nrm[s2] * (right[s2] + cr)[:, None]
                top = zigzag(L, R, spacing)
        if len(top) > 1:
            # the needle now stands where the satin ended, at or under the column this one joins;
            # the next stitch goes straight to that column's own centre line, hidden beneath it
            tops.append(top)
            out.extend(top)
        else:                                        # nothing to stitch here: run back along the centre line
            out.extend(run_points(sl(i1, i0), 2.0))

    def rank(ci):
        """Which column to start with: one that lies on top everywhere (it never has to reach under
        another), and of those the one with most of the letter hanging off it."""
        C = chains[ci]
        under = any(kd == "end" and any(c != ci and k2 == "through" for c, _, k2 in at[nd]) for _, nd, kd in C["stops"])
        carries = sum(length[c] for _, nd, kd in C["stops"] if kd == "through" for c, _, k2 in at[nd] if c != ci and k2 == "end")
        return (not under, carries, sum(1 for s in C["stops"] if s[2] == "through"), any(C["free"]), length[ci])

    blocks = []
    for ci in sorted(range(len(chains)), key=rank, reverse=True):
        if done[ci]:
            continue
        done[ci] = True
        n, out = len(chains[ci]["a"]), []
        if chains[ci]["free"][1] and not chains[ci]["free"][0]:
            span(ci, n - 1, 0, out)
        else:
            span(ci, 0, n - 1, out)
        if len(out) > 1:
            blocks.append(out)
    if LETTER_LOG is not None:
        LETTER_LOG.append(dict(off=off, chains=chains, at=dict(at), blocks=blocks, tops=tops))
    if not tops:
        return None
    cov = np.zeros(m.shape, np.uint8)
    for b in tops:
        if len(b) > 1:
            cv2.polylines(cov, [np.round(np.array(b) * PPM - shift).astype(np.int32)], False, 1, thickness=int(0.5 * PPM))
    miss = ndi.binary_opening(m & (cov == 0), iterations=int(0.25 * PPM)).sum() / max(1, m.sum())
    spill = ((cov > 0) & ~ndi.binary_dilation(m, iterations=int(0.6 * PPM))).sum() / max(1, m.sum())
    if LETTER_LOG is not None:
        LETTER_LOG[-1].update(miss=float(miss), spill=float(spill))
    if miss > LETTER_MISS or spill > LETTER_SPILL:
        return None
    return uncovered_patches(m, tops, fab, off) + blocks


def key_bands(c, K, free, fab, shape, spacing):
    """The keyline that follows the edge of letter `c`, as a digitizer lays it: one satin band per
    ring of the letter's outline, stitched BEFORE the letter. Its inner edge lies KEY_UNDER inside
    the letter, where the letter's own satin will cover it and leave a crisp line; its outer edge is
    the drawn outer edge of the keyline (a drop shadow keeps its drawn thickness), and at least one
    thread beyond the letter where the drawing has only a hairline. Nothing is stitched where the
    drawing has no keyline. K = pixels of the keyline's colour; free = what the band may lie on
    (the keyline colour and the dark ground). Returns (blocks, footprint mask, its canvas slice)."""
    big = padded(c["sl"], shape, int((KEY_REACH + 0.7) * PPM))
    off = (big[0].start, big[1].start)
    Lm = np.zeros((big[0].stop - big[0].start, big[1].stop - big[1].start), bool)
    r0, c0 = c["sl"][0].start - off[0], c["sl"][1].start - off[1]
    Lm[r0:r0 + c["m"].shape[0], c0:c0 + c["m"].shape[1]] = c["m"]
    Kl, Fl = K[big], free[big]
    foot = np.zeros(Lm.shape, np.uint8)
    shift = np.array([off[1], off[0]])
    pull, bold = fab["pull"], fab.get("bold", 0.0)
    blocks = []
    cast = lambda mask, P, D, far: (lambda e: np.where(np.isfinite(e), e, far))(ray_edge(mask, P, D, np.full(len(P), far), off))
    for poly in mask_to_polys(Lm, off):
        for ring in [poly.exterior] + list(poly.interiors):
            if ring.length < 3.0:
                continue
            P = resample(np.array(ring.coords), 0.05)[:-1]
            n = len(P)
            if n < 40:
                continue
            i, k = np.arange(n), 8                    # tangent over +-0.4 mm
            t = P[(i + k) % n] - P[(i - k) % n]
            t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
            nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
            q = P + nrm * 0.2
            qx = np.clip(np.round(q[:, 0] * PPM).astype(int) - off[1], 0, Lm.shape[1] - 1)
            qy = np.clip(np.round(q[:, 1] * PPM).astype(int) - off[0], 0, Lm.shape[0] - 1)
            if Lm[qy, qx].mean() > 0.5:               # make the normal point away from the letter
                nrm = -nrm
            g = cast(Kl, P + nrm * 0.02, nrm, KEY_REACH)                  # drawn thickness of the keyline here
            g2 = cast(Kl, P + nrm * 0.12, nrm, KEY_REACH)                 # ... also where a dark sliver lies between
            g = np.maximum(g, np.where(g2 > 0.05, g2 + 0.1, 0.0))
            g = ndi.uniform_filter1d(ndi.median_filter(g, size=11, mode="wrap"), size=9, mode="wrap")
            has = np.tile(g >= 0.06, 3)
            has = ndi.binary_opening(ndi.binary_closing(has, structure=np.ones(25)), structure=np.ones(31))[n:2 * n]
            if not has.any():
                continue
            gap = cast(Fl, P + nrm * 0.02, nrm, 4.0)                      # room before the next shape
            thick = cast(Lm, P - nrm * 0.02, -nrm, 3.0)                   # the letter's own thickness behind the edge
            peek = np.maximum(g, KEY_PEEK)
            lapw = np.minimum(KEY_UNDER, 0.4 * thick)
            # two letters face each other across a narrow gap: each keyline may take a share of it, so
            # the ground still shows between them (a gap that closes up is the classic lettering fault)
            reach = np.minimum(peek + pull_comp(peek + lapw, pull, bold), np.maximum(g, KEY_GAP_SHARE * gap))
            reach = ndi.uniform_filter1d(reach, size=9, mode="wrap")
            lapw = ndi.uniform_filter1d(lapw, size=9, mode="wrap")
            outer, inner = P + nrm * reach[:, None], P - nrm * lapw[:, None]
            if has.all():
                arcs = [np.append(i, 0)]
            else:
                j0 = int(np.argmin(has))              # start the walk on a stretch without keyline
                rolled = np.roll(i, -j0)
                hr = has[rolled]
                edges_ = np.flatnonzero(np.diff(np.concatenate([[0], hr.astype(int), [0]])))
                arcs = [rolled[a:b] for a, b in zip(edges_[::2], edges_[1::2])]
            for idx in arcs:
                if len(idx) < 30:
                    continue
                L, R = outer[idx], inner[idx]
                mid = (L + R) / 2
                rows = np.round(np.stack([L, R], axis=1) * PPM - shift).astype(np.int32)
                cv2.polylines(foot, list(rows), False, 1, thickness=3)
                blocks.append(run_points(mid, 2.0) + zigzag(L[::-1], R[::-1], spacing))
    return [b for b in blocks if len(b) > 1], foot > 0, big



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


def could_be_mix(c, a, b, tol=45.0):
    """True if colour c lies near the straight line between colours a and b: an anti-aliasing or
    compression mix of the two, not an ink of its own. (engines/x-vector-blendtails)"""
    c, a, b = (np.asarray(v, float) for v in (c, a, b))
    ab = b - a
    t = float(np.clip(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0.0, 1.0))
    return float(np.linalg.norm(c - (a + t * ab))) < tol


def clean_tails(lab, ncol, pal=None):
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
            vals, cnts = np.unique(nb, return_counts=True)
            if nb.size and (cnts >= 0.2 * nb.size).sum() >= 2:
                two = [int(v) for v in vals[np.argsort(-cnts)[:2]]]
                if pal is not None and min(two) >= 0 and not could_be_mix(pal[k], pal[two[0]], pal[two[1]]):
                    continue                        # a real ink between two others (a keyline), not an edge artefact
                drop[sl] |= piece
    if drop.any():
        idx = ndi.distance_transform_edt(drop, return_distances=False, return_indices=True)
        lab = lab[idx[0], idx[1]]
    return lab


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
            if line and line["area"] < STUB_ASPECT * (2 * float(line["dt"].max()) / PPM) ** 2:
                line = None                          # a stub (its skeleton is mostly corner spurs), not a line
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


def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):
    """Split one colour into the pieces to stitch and measure each one.
    hosts: mask of the shapes that sit on a ground. whole: this is a fill colour, so each of its
    shapes on the ground (a letter) stays ONE piece: no split into stubs, counters left open."""
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            continue
        on = hosts is not None and hosts[sl][m].mean() >= 0.5
        if on and whole:
            c = measure(m)
            if c and c["med"] >= 1.2:                # not a thin line: a letter-like shape
                c.update(sl=sl, stroke=False, on_ground=True, whole=True)
                comps.append(c)
                continue
        if area >= 12:
            m = fill_thin_holes(m, lab[sl], fillable)
        for x in split_comp(m, sl, lab.shape):
            if on:                                   # the ground shows where a hairline is not stitched, so keep all but specks
                x["on_ground"] = True
                hair = x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
            else:
                hair = x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)
            if not hair:
                comps.append(x)
    return comps


def luminance(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def find_grounds(lab, pal, comps, base=None):
    """THE GROUND RULE, decided per dark piece (never per colour pair).
    A solid piece D of a colour A is part of a GROUND, laid first under the shapes that sit in it, when
      1. D is a non-stroke piece and A is not the base-layer colour;
      2. D is not a detail sitting inside ONE lighter shape (pupil, nostril, letter counter):
         less than INSIDE_ONE of its rim lies on one lighter fill shape and it is not in that shape's hole;
      3. together with the other such pieces of A within 2 x GROUND_SPAN it forms a field that
         carries lighter shapes: each at least GROUND_LUM lighter, not the base colour, and either at
         least HOST_SHARE inside the field or a same-colour sibling of such a shape (SIB_SEED), and
         in both cases set in the dark colour (SET_IN). At least GROUND_MIN_SHAPES must lie in the
         field itself, and all together they must be worth at least GROUND_CARRY of the field's own
         dark area, on at least GROUND_MIN_AREA of dark area.
    Returns (grounds, log): grounds = [dict(colour, panel, hosts, ...)], log = one row per piece and field."""
    k = PPM // RULE_PPM
    small = lab[::k, ::k]
    lums = [luminance(c) for c in pal]
    disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * RULE_PPM)) + 1,) * 2)
    thin = np.zeros(lab.shape, bool)                 # thin lines (keylines) are not 'a shape something sits inside'
    for ci, c in comps.items():
        for x in c:
            if x["stroke"] and x["med"] < 1.2:
                thin[x["sl"]] |= x["m"]
    thin_s = thin[::k, ::k]
    fills = {ci: ndi.label((small == ci) & ~thin_s, structure=np.ones((3, 3)))[0] for ci in comps}
    holes = {ci: ndi.binary_fill_holes(small == ci) & (small != ci) for ci in comps}
    line_colour = {ci for ci, c in comps.items()     # mostly line work (the engine's own 'outline' test)
                   if sum(x["area"] for x in c if x["stroke"]) > 0.5 * sum(x["area"] for x in c)}
    full = {}                                        # full-resolution connected shapes per colour, made on demand
    grounds, log = [], []
    for A, c in comps.items():
        lighter = [cj for cj in comps if cj != A and cj != base and lums[cj] >= lums[A] + GROUND_LUM]
        solid = [x for x in c if not x["stroke"] and x["area"] >= SHAPE_MIN and x["m"].shape != lab.shape]
        if A == base or not lighter or not solid:
            continue
        ids = np.zeros(lab.shape, np.int32)
        cand = []
        for i, x in enumerate(solid, 1):
            ids[x["sl"]][x["m"]] = i
        ids_s = ids[::k, ::k]
        for i, x in enumerate(solid, 1):
            d = ids_s == i
            if not d.any():
                continue
            rim = ndi.binary_dilation(d, structure=np.ones((3, 3))) & ~d
            inside = 0.0
            for cj in comps:
                if cj == A or lums[cj] <= lums[A]:
                    continue
                v = fills[cj][rim]
                v = v[v > 0]
                on_rim = float(np.bincount(v).max()) / max(int(rim.sum()), 1) if v.size else 0.0
                if on_rim >= INSIDE_ONE / 2:         # lying in the hole of a shape counts only if the piece also touches it
                    on_rim = max(on_rim, float((holes[cj] & d).sum()) / float(d.sum()))
                inside = max(inside, on_rim)
            row = dict(kind="piece", colour=colour_name(pal[A]), area_mm2=round(x["area"], 1),
                       at_mm=[x["sl"][1].start // PPM, x["sl"][0].start // PPM], inside_one=round(inside, 2))
            if inside >= INSIDE_ONE:
                row.update(decision="detail on top", margin=round(inside - INSIDE_ONE, 2))
            else:
                row.update(margin_inside=round(INSIDE_ONE - inside, 2))
                cand.append((i, x, row))
            log.append(row)
        if not cand:
            continue
        U = np.isin(ids_s, [i for i, _, _ in cand])
        light_s = np.isin(small, lighter)
        rim_share = {}
        pad = int(GROUND_SPAN * RULE_PPM) + 2
        F = cv2.morphologyEx(np.pad(U, pad).astype(np.uint8), cv2.MORPH_CLOSE, disc(GROUND_SPAN))[pad:-pad, pad:-pad] > 0
        fl, nf = ndi.label(F, structure=np.ones((3, 3)))
        fl_full = np.repeat(np.repeat(fl, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
        if fl_full.shape != lab.shape:
            fl_full = np.pad(fl_full, ((0, lab.shape[0] - fl_full.shape[0]), (0, lab.shape[1] - fl_full.shape[1])))
        for f in range(1, nf + 1):
            members = [(i, x, row) for i, x, row in cand if (fl[ids_s == i] == f).mean() > 0.5]
            if not members:
                continue
            dark = sum(x["area"] for _, x, _ in members)
            field = fl_full == f
            # (a) shapes sitting in the field AND set in the dark colour: of the 0.5 mm rim that is not
            # another light shape, at least SET_IN must be the dark colour (a letter in a panel: 1.0;
            # a white stripe between two red ones: its ends lie on the outline, 0.6-0.8)
            def set_in(cj, sid):
                key = (A, cj, sid)
                if key not in rim_share:
                    s = full[cj][2] == sid
                    rim = ndi.binary_dilation(s, structure=np.ones((3, 3)), iterations=int(RIM * RULE_PPM)) & ~s & ~light_s
                    rim_share[key] = float((small[rim] == A).mean()) if rim.sum() >= 4 else 1.0
                return rim_share[key]

            host_ids, seed_n, rows = {}, 0, []
            for cj in lighter:
                if cj not in full:
                    L = ndi.label(lab == cj, structure=np.ones((3, 3)))[0]
                    full[cj] = (L, np.bincount(L.ravel()), L[::k, ::k])
                L, tot, Ls = full[cj]
                ins = np.bincount(L[field], minlength=len(tot))
                ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0))[0]
                host_ids[cj] = set()
                for sid in (int(v) for v in ok[ok > 0]):
                    big = tot[sid] >= SHAPE_MIN * PPM ** 2
                    share = set_in(cj, sid) if big else 1.0
                    if share >= SET_IN:
                        host_ids[cj].add(sid)
                        seed_n += int(big)
                    if big:
                        rows.append(dict(kind="shape", colour=colour_name(pal[cj]), area_mm2=round(tot[sid] / PPM ** 2, 1),
                                         set_in_dark=round(share, 2), margin=round(share - SET_IN, 2), how="in the field",
                                         decision="on the ground" if share >= SET_IN else "not on the ground"))
            # (b) siblings: a same-colour neighbour set in the dark colour like a hosted shape is hosted
            # too, so a word is taken as a whole (the K of BOOK has only thin dark lines round it). The
            # shapes hosted by (a) must hold at least SIB_SEED of the grown group, or nothing is added.
            for cj in lighter:
                L, tot, Ls = full[cj]
                seed = set(host_ids[cj])
                grown, sib_rows = set(seed), []
                grew = bool(seed) and cj not in line_colour        # a word is made of fills; lines are judged one by one
                while grew:
                    grew = False
                    near = cv2.dilate(np.isin(Ls, list(grown)).astype(np.uint8), disc(2 * PANEL_GAP)) > 0
                    for sid in np.unique(Ls[near]):
                        sid = int(sid)
                        if sid == 0 or sid in grown or tot[sid] < SHAPE_MIN * PPM ** 2:
                            continue
                        share = set_in(cj, sid)
                        if share >= SET_IN:
                            grown.add(sid)
                            grew = True
                        sib_rows.append(dict(kind="shape", colour=colour_name(pal[cj]), area_mm2=round(tot[sid] / PPM ** 2, 1),
                                             set_in_dark=round(share, 2), margin=round(share - SET_IN, 2), how="sibling",
                                             decision="on the ground" if share >= SET_IN else "not on the ground"))
                if len(grown) > len(seed):
                    a_seed = sum(tot[s] for s in seed if tot[s] >= SHAPE_MIN * PPM ** 2)
                    a_all = sum(tot[s] for s in grown if tot[s] >= SHAPE_MIN * PPM ** 2)
                    seed_share = a_seed / max(a_all, 1)
                    keep = seed_share >= SIB_SEED
                    rows.append(dict(kind="siblings", colour=colour_name(pal[cj]), seed_mm2=round(a_seed / PPM ** 2, 1),
                                     group_mm2=round(a_all / PPM ** 2, 1), seed_share=round(seed_share, 2),
                                     margin=round(seed_share - SIB_SEED, 2), decision="word hosted as a whole" if keep else "siblings refused"))
                    if keep:
                        host_ids[cj] = grown
                        rows.extend(sib_rows)
            hosts, carried, nhost = np.zeros(lab.shape, bool), 0.0, 0
            for cj in lighter:
                L, tot, Ls = full[cj]
                ok = [s for s in host_ids[cj]]
                if ok:
                    hosts |= np.isin(L, ok)
                    big = [s for s in ok if tot[s] >= SHAPE_MIN * PPM ** 2]
                    carried += float(sum(tot[s] for s in big)) / PPM ** 2
                    nhost += len(big)
            # (c) lighter shapes that lie within 1 mm of the hosted shapes for at least HOST_SHARE of their
            # area (their keylines, drawn or too fine to stitch) ride on the ground with them
            if hosts.any():
                hug = cv2.dilate(hosts[::k, ::k].astype(np.uint8), disc(KEY_HUG)) > 0
                hug = np.repeat(np.repeat(hug, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
                if hug.shape != lab.shape:
                    hug = np.pad(hug, ((0, lab.shape[0] - hug.shape[0]), (0, lab.shape[1] - hug.shape[1])))
                for cj in lighter:
                    L, tot, Ls = full[cj]
                    ins = np.bincount(L[hug], minlength=len(tot))
                    ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0))[0]
                    ok = [int(s) for s in ok if s > 0 and s not in host_ids[cj]]
                    if ok:
                        hosts |= np.isin(L, ok)
            ratio = carried / max(dark, 1e-6)
            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA and seed_n >= GROUND_MIN_SHAPES)
            frow = dict(kind="field", colour=colour_name(pal[A]), pieces=len(members), dark_mm2=round(dark, 1),
                        carried_mm2=round(carried, 1), shapes_on_it=nhost, shapes_in_field=seed_n, ratio=round(ratio, 2),
                        margin=round(ratio - GROUND_CARRY, 2), marginal=bool(abs(ratio - GROUND_CARRY) < GROUND_BAND),
                        decision="ground" if is_ground else "stays on top")
            log.append(frow)
            log.extend(rows)
            for _, _, row in members:
                row.update(decision=frow["decision"], field_ratio=frow["ratio"], margin=frow["margin"])
            if not is_ground:
                continue
            # the panel: the dark pieces, the shapes on them, and the dark channels and counters between
            Um = np.zeros(lab.shape, bool)
            for _, x, _ in members:
                Um[x["sl"]] |= x["m"]
            base_s = (Um | hosts)[::k, ::k]
            pad = int(PANEL_GAP * RULE_PPM) + 2
            closed = cv2.morphologyEx(np.pad(base_s, pad).astype(np.uint8), cv2.MORPH_CLOSE, disc(PANEL_GAP))[pad:-pad, pad:-pad] > 0
            up = np.repeat(np.repeat(closed, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
            if up.shape != lab.shape:
                up = np.pad(up, ((0, lab.shape[0] - up.shape[0]), (0, lab.shape[1] - up.shape[1])))
            panel = Um | hosts | ((lab == A) & (up | ndi.binary_fill_holes(hosts)))    # channels, and counters inside the shapes
            pl, npn = ndi.label(panel)                # drop crumbs cut off from the panel
            if npn > 1:
                sizes = ndi.sum(panel, pl, range(1, npn + 1))
                panel &= np.isin(pl, [j + 1 for j in range(npn) if sizes[j] >= SHAPE_MIN * PPM ** 2])
            frow.update(panel_mm2=round(float(panel.sum()) / PPM ** 2, 1), panel_pieces=int(ndi.label(panel)[1]))
            grounds.append(dict(colour=A, panel=panel, hosts=hosts & panel, row=frow))
    return grounds, log


def extend_rows(m, others, angle, reach):
    """Pull compensation for a fill stitched on top: move each row end outwards by `reach` pixels
    along the stitch direction, but by no more than GAP_SHARE of the gap to the edge it faces
    (a counter or the next letter), so narrow gaps stay open."""
    if reach < 1:
        return m
    quarter = int(round(angle / 90.0)) % 2 if abs(angle / 90.0 - round(angle / 90.0)) < 1e-6 else None
    if quarter is None:                              # general angle: work on a rotated copy
        h, w = m.shape
        c = (w / 2.0, h / 2.0)
        R = cv2.getRotationMatrix2D(c, angle, 1.0)
        d = int(math.ceil(math.hypot(h, w)))
        R[0, 2] += d / 2.0 - c[0]
        R[1, 2] += d / 2.0 - c[1]
        rm = cv2.warpAffine(m.astype(np.uint8), R, (d, d), flags=cv2.INTER_NEAREST) > 0
        ro = cv2.warpAffine(others.astype(np.uint8), R, (d, d), flags=cv2.INTER_NEAREST) > 0
        ext = extend_rows(rm, ro, 0.0, reach)
        back = cv2.warpAffine(ext.astype(np.uint8), cv2.invertAffineTransform(R), (w, h), flags=cv2.INTER_NEAREST) > 0
        return m | (back & ~others)
    if quarter:
        return extend_rows(m.T, others.T, 0.0, reach).T
    X = m | others
    h, w = m.shape
    col = np.broadcast_to(np.arange(w), (h, w))
    left = np.maximum.accumulate(np.where(X, col, -10 ** 6), axis=1)             # nearest occupied column on the left
    right = np.minimum.accumulate(np.where(X, col, 10 ** 6)[:, ::-1], axis=1)[:, ::-1]
    dl, dr = col - left, right - col
    gap = np.clip(dl + dr - 1, 0, 10 ** 6)
    lim = np.minimum(reach, np.floor(GAP_SHARE * gap))
    rows = np.arange(h)[:, None]
    from_left = (left >= 0) & m[rows, np.clip(left, 0, w - 1)] & (dl <= lim)
    from_right = (right < w) & m[rows, np.clip(right, 0, w - 1)] & (dr <= lim)
    return m | (~X & (from_left | from_right))


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
    """Generate stitches for a set of pieces of one colour. `later` = area stitched afterwards:
    solid shapes are grown underneath it so no fabric shows at the joins.
    ctx (only when a ground exists): letters = mask of the fills stitched on a ground,
    dark = mask of the ground's own thread, ground_angle."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c.get("band"):                                    # a keyline band: its stitches were laid out with the letters
            items.append(c["blocks"])
            continue
        if c.get("ground"):                                  # one fill under the whole panel, never a satin
            # it reaches under what is stitched later, and into any sliver of its own colour left
            # beside it (a strip of outline too thin to be stitched would otherwise stay bare)
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl] | ctx["dark"][sl])
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area >= 0.25:
                    blocks.extend(tatami(poly, ctx["ground_angle"], fab))
            blocks = [b for b in blocks if len(b) > 1]
            if blocks:
                items.append(blocks)
            continue
        if c.get("whole"):                                   # a letter on the ground: ONE fill, one direction
            # no fabric can show here, the ground is underneath: no under-lap beneath the ground's
            # own thread, none beneath the keyline (it laps onto the letter instead, see KEY_LAP),
            # and only to the middle of any other lighter shape stitched later
            d1 = ndi.distance_transform_edt(~m)
            d2 = ndi.distance_transform_edt(m | later[sl])
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | (later[sl] & ~ctx["dark"][sl] & ~ctx["keys"][sl] & (d1 <= d2 + 0.1 * PPM)))
            blocks = None
            ctx["letter_count"] = ctx.get("letter_count", 0) + 1
            if LETTER_SATIN and c["p90"] <= LETTER_MAX_STROKE:
                # the letter as drawn: a satin column needs no under-lap (its pull compensation carries the
                # edge), and the fringe grown under a neighbouring shape would read as a stroke of its own
                blocks = letter_satin(m, fab, off, fab["spacing"] / LIGHT_ON_DARK, ctx["letters"][sl])
            if blocks is None:
                ctx["letter_flat"] = ctx.get("letter_flat", 0) + 1
                if LETTER_ROW_PULL:
                    grown = extend_rows(grown, ctx["letters"][sl] & ~m, angle, int(round(fab["pull"] * PPM)))
                blocks = []
                for poly in mask_to_polys(grown, off):
                    if poly.area >= 0.25:
                        blocks.extend(tatami(poly, angle, fab, on_top=True))
            blocks = [b for b in blocks if len(b) > 1]
            if blocks:
                items.append(blocks)
            continue
        if c["stroke"]:
            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            key = bool(thin and c.get("on_ground"))          # a keyline on a ground: satin or run stretch by stretch
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                     mixed=key, avoid=ctx["letters"][sl] if key else None)
            if key:
                thin = False                                 # no run-stitch warning: it is stitched as a keyline
            if blocks and not thin and not key:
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
    MAX_SHOWN_MM = 0.4          # a travel run may show for at most this length (one thread width); longer and it is a trim

    def __init__(self, own, cover):
        self.hidden = ndi.binary_dilation(own, iterations=max(1, int(0.15 * PPM))) | cover     # full resolution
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
        pts = run_points(list(line.coords), 2.2)
        # the thread lies along straight stitches, not along the routed path: check what it really crosses
        fine = resample(np.array(pts), 0.1)
        x = np.clip(np.round(fine[:, 0] * PPM).astype(int), 0, self.hidden.shape[1] - 1)
        y = np.clip(np.round(fine[:, 1] * PPM).astype(int), 0, self.hidden.shape[0] - 1)
        if (~self.hidden[y, x]).sum() * 0.1 > self.MAX_SHOWN_MM:
            return None
        return pts[1:]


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

def split_long(pts, max_len=None):
    """Divide every stitch longer than SPLIT_LEN, so no long float is left on the garment. The extra
    needle points form a brick pattern: their position is measured from one fixed side of the column
    (satin stitches run alternately left-right and right-left) and cycles through SPLIT_AT, so the
    points of neighbouring stitches never line up into a groove down the middle of the column."""
    max_len = SPLIT_LEN if max_len is None else max_len
    reach = 2 * max(SPLIT_AT)                        # longest part of a split stitch, as a share of length / parts
    out, ref, n = [pts[0]], None, 0                  # ref: unit vector across the column, from its fixed side
    for q in pts[1:]:
        p = out[-1]
        d = dist(p, q)
        if d > max_len:
            u = ((q[0] - p[0]) / d, (q[1] - p[1]) / d)
            dot = u[0] * ref[0] + u[1] * ref[1] if ref else 1.0
            if abs(dot) < SPLIT_SAME_COLUMN:         # stitch direction turned: another column, start afresh
                dot = 1.0
            back = dot < 0                           # this stitch runs towards the fixed side
            ref = (-u[0], -u[1]) if back else u
            k = max(2, int(math.ceil(reach * d / max_len)))
            shift = 2 * SPLIT_AT[n % len(SPLIT_AT)] - 1          # in parts: -0.24, 0, +0.24 for 38 / 50 / 62 %
            ts = [(j + shift) / k for j in range(1, k)]
            if back:
                ts = [1 - t for t in reversed(ts)]
            out.extend((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t) for t in ts)
            n += 1
        out.append(q)
    return out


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


# ================================================================= painted artwork
# Everything from here to "end of painted artwork" is the path for painted artwork (textured, many shades of
# one hue). It joins two prototypes: the detector, the loader and the thread palette of "paint-colour" and the
# stitch plan of "paint-layers", with the corrections two reviewers asked for. A flat-colour logo never
# reaches any of it: paint_measure() only reads the picture, and the places in digitize() that call this
# block are marked "painted artwork". Nothing here has been sewn: every number needs a sew-out. Colour
# distances are CIE Lab (L 0-100), sizes are millimetres; "muuu" is the painted test piece at 127 mm.
#
# Recognising painted artwork (from the artwork alone, no option):
PAINT_FLAT_MAX = 0.52      # artwork can be 'painted' only if under this share of its pixels is flat (3x3 range of 18 or less, as separate_colours counts them). Measured: flat logos 0.64-0.92, painted pieces 0.16-0.41
PAINT_FIT_MAX = 0.74       # ... and under this share of its pixels lies within 30 RGB units of the palette detect_palette() finds. Measured: flat logos 0.83-0.97, painted pieces 0.51-0.65
PAINT_KEPT_MAX = 0.42      # ... and under this share of its contrast (sum of luminance gradients) survives the blur below. Measured: flat logos 0.59-0.86 (also as 150-600 px or JPEG q40 copies), painted pieces 0.09-0.26 (also as 500-2000 px copies)
PAINT_KEPT_BLUR = 0.004    # that blur, Gaussian sigma as a share of the design's longer side: edges of flat shapes survive it, brush and print texture does not
PAINT_BAND = 0.05          # a decision this close under any of the three limits is flagged 'marginal' on the worksheet (the nearest test input, the title alone, is 0.093 under the second limit)
# Thread colours:
PAINT_BG_DE = 10.0         # Lab distance up to which a second palette colour on the border is the same background colour as the first (the two near-blacks behind the church picture are 6 apart; detect_palette keeps colours apart from 30 RGB units, which is up to 12 here; the off-white of the muuu JPEG is 7 from its paper white but never on the border)
PAINT_BG_ALSO = 0.05       # share of the border such a second colour must hold (on the church picture 0.22; a design that touches the border in a few places stays)
PAINT_VIEW = 0.20          # mm, Gaussian sigma of the blur under which the thread colours are worked out: half a thread width, the colour a thread lying there would have to show
PAINT_SMOOTH = 0.2         # mm, radius of the edge-keeping smoothing (median) after which every pixel takes its thread: print speckle goes, a 0.6 mm outline stays
PAINT_SAMPLE = 150000      # pixels of the design the thread colours are worked out on (every n-th pixel of a larger design)
PAINT_SEEDS = 24           # clusters the artwork's colours are first sorted into, before near shades are merged
PAINT_MAX_THREADS = 12     # most thread colours a design may use (a 12-needle machine)
PAINT_MERGE_DE = 13.0      # Lab distance (lightness counted at PAINT_L_WEIGHT) under which two colours are one thread. Set together with PAINT_RAMP_STEP: on muuu 13 keeps five fur shades 16.8-20.2 apart, which chain into one tone ramp; from 15 up they merge into three (the darkest 23.4 from the next), no ramp forms and the plan needs 237 trims instead of 179, with a colour error of 9.9 instead of 9.0
PAINT_L_WEIGHT = 0.7       # weight of a lightness difference when shades are merged: two shades of one hue merge before two hues do, which keeps small strong colours (leaves, tongues)
PAINT_MIN_COLOUR = 15.0    # mm2, a colour covering less than this is not worth a thread change and goes to its nearest neighbour
# Orders that are too small (most often a size typed in cm or inches):
PAINT_RAMP_MIN = 3         # shades: a tone ramp is a chain of at least this many colours (a dark, a middle and a light one)
PAINT_MIN_DESIGN = PAINT_RAMP_MIN * PAINT_MIN_COLOUR   # mm2 of design (45): under this there is no room for the three threads of one tone ramp, each worth a thread change, so nothing of a painted picture can be shown. Measured with paint_load: the test piece ordered at 5 x 5 mm has 12.2 mm2 and at 8 mm 31.0, the title at 8 mm wide 13.6, the dog at 5 mm high 11.1 (the flat path refuses all four); the dog at 8 mm wide has 58.8 and the test piece at 15 mm 109.7

# What can be stitched at all:
PAINT_GRAIN = 0.35         # mm, sigma of the window in which the tone map is taken down to what a needle can draw (a thread is 0.4 mm wide)
PAINT_MIN_AREA = 1.5       # mm2, a smaller piece of tone is not stitched as a shape: it joins its surroundings
PAINT_LINE_MIN = 3.0       # mm, a hairline shorter than this is not stitched
PAINT_INK_MIN = 1.0        # mm, a line or gap inside one colour is counted as lost detail on the worksheet from this length (a counter or a stroke of 4 mm lettering); print speckle is shorter (dots of 0.2 to 0.5 mm on muuu)
PAINT_ONE_GROUND = 0.67    # share of a line's sides that one thread must hold for the line to lie INSIDE that colour (the line between two teal letters of muuu: over 0.9; a rim between two colours: about 0.5)
PAINT_SATIN_ON = 0.60      # mm, drawn width at which a stretch of line becomes a satin column; thinner stretches are a run there and back. Tried on muuu: at 0.70 the 0.7 mm outlines of the lettering came out as hairlines (bare 1.7 %); at 0.50 every lock of fur became a column (53,000 stitches, overbuilt 6.4 %)
PAINT_SATIN_OFF = 0.50     # mm, drawn width at which it turns back into a run (hysteresis, like KEY_SATIN_ON / KEY_SATIN_OFF)
PAINT_SATIN_MIN = 1.0      # mm, a satin column is never stitched narrower than this
PAINT_RUN = 1.5            # mm, stitch length of a detail run (short enough to follow a curl of hair)
PAINT_COLUMN_MAX = 3.0     # mm, a band up to this wide is stitched as a column along its length (an outline with its shadow, a lock of fur); wider areas are fills
PAINT_COLUMN_ASPECT = 3.0  # a piece is such a band when it is at least this many times longer than wide
PAINT_BLOB_MAX = 120.0     # mm2, a shape smaller than this is tried as one satin across it before it becomes a fill (the same 120 as in stitch_colour)
PAINT_EDGE_PULL = 1.0      # a fill reaches this many times the fabric's pull compensation out over the open edge of the design (thread pulls in; the flat engine leaves tatami edges as drawn)
# Texture and tone ramps (what is one material):
PAINT_TEXTURE = 5.5        # mm of tone boundary per mm2 of the drawing as drawn: at or above this the place is texture (fur, foliage), not a flat shape (measured on muuu in the threads of paint_palette: fur median 9.7-9.9 with 87-95 % of it at or above 5.5; distressed lettering with its outlines median 2.0-3.7 with 0-7 % at or above)
PAINT_TEXTURE_R = 1.0      # mm, sigma of the window in which texture is measured
PAINT_RAMP_STEP = 22.0     # Lab distance between two neighbouring shades of one material (a tone ramp: fur, shading). Measured on muuu in the threads of paint_palette: its five fur shades lie 16.8-20.2 apart, the nearest thread that is not fur 24.7 from one of them; 20.5 to 24 give the same stitch plan
PAINT_WOVEN = 0.10         # two shades are woven together when they share this part of the smaller one's outline
PAINT_RAMP_SHARE = 0.60    # a place belongs to a ramp's tone field when the ramp's shades make up this share of the drawing round it (a dark outline beside a letter is not fur)
PAINT_NEAR_TONE = 25.0     # Lab distance up to which two threads are near shades (one can stand for the other in a small spot)
PAINT_SLIVER = 0.5         # mm, a part of a shade thinner than this (a thread and a bit) lying along a near shade outside the tone field is that shade's soft edge
# What is laid under what:
PAINT_BRIDGE = 2.0         # mm, a fill runs on under later colours across gaps up to twice this wide, unless an earlier fill already lies there
PAINT_BASE_OPEN = 1.5      # the ground a base lays under its tone field has this many times the normal row spacing (0.6 mm: threads 0.3 mm apart still close up, with two thirds of the thread). Measured on muuu: 1.5 leaves 1.4 % of the design bare with 7.0 % of it overbuilt, 1.75 leaves 1.8 % and 5.9 %, 2.0 leaves 2.1 % and 5.4 % (fabric shows wherever a hair on the ground is only a run stitch)
PAINT_BASE_L = 25.0        # CIE L (0-100): the open ground never lies under a fill more than this much lighter than itself, and a base is chosen so that no such shade lies on it; a darker ground would show through (the reviewers' limit; their show-through test counts 30 L and more)
PAINT_SPLIT_MIN = 30.0     # mm2, a shade is threaded twice (flat shapes and lines in one pass, texture shapes in another) only if each part is at least this big
# Joining pieces of one colour instead of trimming:
PAINT_JOIN_REACH = 40.0    # mm, longest joining run (a trim costs about 7 s, 40 mm of run about 2 s)
PAINT_JOIN_ROOM = 6.0      # mm of room round two pieces in which a covered way from one to the other is looked for
PAINT_JOIN_TRY = 6         # nearest pieces tried from the end of a block before a trim is accepted
PAINT_SIDE_REACH = 6.0     # mm, a piece this near to any needle point of a block is stitched as a side trip from there (run out, piece, run back)
PAINT_JOIN_SHOWN = 4.0     # mm, most a joining run may show in a tone field on another shade of its own ramp (one more hair of that fur; at 6.0 only 7 fewer trims on muuu for 190 mm more visible run)
PAINT_JOIN_BARE = 0.4      # mm, most it may show anywhere else (one thread width, as Linker.MAX_SHOWN_MM)
PAINT_TRIM_WORTH = 4.0     # mm2, pieces that could not be joined are worth a trim of their own from this size; smaller ones are left to a near shade under or beside them
PAINT_MIN_BLOCK = 13       # stitches: a lone block with fewer, lying on an earlier fill, is a speck not worth a trim and two tie-offs
PAINT_ON_FILL = 0.9        # share of such a piece that must lie on that fill for the fill to stand for it
PAINT_LOG = None           # set to a list to collect every joining run as (thread rgb, points, mm shown on a flat shape, mm shown in texture) for debug drawings
# The worksheet:
PAINT_THIN = 0.9           # mm, line work drawn thinner than this gets the flat path's warnings about fine detail (stitch_colour uses the same 0.9)
PAINT_THIN_LONG = 20.0     # mm, from this length such a line is an outline, shorter it is lettering or small detail (as in stitch_colour)
PAINT_STITCH_WARN = 50000  # stitches: a painted design above this carries a warning (the limit set for the test piece at 127 mm; the largest of the five test orders has 48,562)
PAINT_PLACE_TOL = 0.5      # mm, the vector and the drawing it was traced from may differ by this much in width or height and still be laid over each other
PAINT_LOST_WARN = 3.0      # mm2 of line work (paint_lines) the plan could not keep, from which the worksheet says so
# Thread names on the worksheet of a painted job (the flat path keeps colour_name, whose 16 stock names call charcoal 'navy' and leaf green 'grey'):
PAINT_GREY_C = 10.0        # Lab chroma under which a thread has no hue and is named by its lightness alone. Measured on muuu: charcoal 4.7, cream 7.5, grey 7.7; its dullest coloured thread, the dark brown, 21
PAINT_GREYS = ((15, "black"), (35, "charcoal"), (65, "grey"), (80, "light grey"), (101, "cream"))      # CIE L under which a hueless thread takes each name (muuu: charcoal 23, grey 53, cream 85)
PAINT_HUES = ((30, "red"), (85, "brown"), (110, "yellow"), (170, "green"), (215, "teal"), (290, "blue"), (330, "purple"), (361, "red"))      # Lab hue angle in degrees under which a coloured thread belongs to each family (muuu: tongue pink 20, browns and tans 68-77, leaf green 136, teal 192)
PAINT_VIVID = 55.0         # Lab chroma from which a thread of the brown family is an orange (muuu: the orange of the lettering 70, the strongest brown 43)
PAINT_DARK_L = 40.0        # CIE L under which a coloured thread is 'dark ...' (muuu: the darkest brown 35, the next 48)
PAINT_LIGHT_L = 65.0       # CIE L from which it is 'light ...' (muuu: the tans 66-70, tongue pink 67, the mid browns up to 62)
PAINT_RENAME = {"light red": "pink", "light brown": "tan", "dark blue": "navy", "light blue": "sky blue"}      # the trade's own words for four of those


def paint_lab(rgb):
    """RGB (0-255, any shape ending in 3) -> CIE Lab as float32 (L 0-100): colour distances are measured in it."""
    a = np.ascontiguousarray(np.clip(np.asarray(rgb, np.float32) / 255.0, 0, 1)).reshape(-1, 1, 3)
    return cv2.cvtColor(a, cv2.COLOR_RGB2Lab).reshape(np.shape(rgb))


def paint_rgb(lab):
    """CIE Lab -> RGB (0-255): the way back from paint_lab."""
    a = np.ascontiguousarray(np.asarray(lab, np.float32)).reshape(-1, 1, 3)
    return np.clip(cv2.cvtColor(a, cv2.COLOR_Lab2RGB).reshape(np.shape(lab)) * 255.0, 0, 255)


def paint_names(pal):
    """Thread names for the worksheet of a painted job, one per thread of the palette: what an operator would
    call the thread, read from its lightness and hue in Lab (a dark thread without hue is charcoal, never navy;
    a green hue is green), numbered from dark to light where two threads share a name, and always with the
    hex code, because the app prints this name beside each run."""
    names, plab = [], paint_lab(np.asarray(pal, np.float32))
    for L, a, b in plab:
        chroma = math.hypot(a, b)
        if chroma < PAINT_GREY_C:
            name = next(nm for top, nm in PAINT_GREYS if L < top)
        else:
            name = next(nm for top, nm in PAINT_HUES if math.degrees(math.atan2(b, a)) % 360 < top)
            if name == "brown" and chroma >= PAINT_VIVID:
                name = "orange"
            else:
                name = ("dark " if L < PAINT_DARK_L else "light " if L >= PAINT_LIGHT_L else "") + name
        names.append(PAINT_RENAME.get(name, name))
    for nm in set(names):
        same = sorted((i for i, x in enumerate(names) if x == nm), key=lambda i: plab[i][0])
        if len(same) > 1:
            for k, i in enumerate(same, 1):
                names[i] = "%s %d" % (nm, k)
    return ["%s #%02x%02x%02x" % ((nm,) + tuple(int(v) for v in c)) for nm, c in zip(names, pal)]


def paint_measure(rgb, alpha):
    """Is this painted artwork or a flat-colour logo? Three measurements of the picture as load_image() returns
    it, taken inside the design (not the clear or border-colour background):
      flat  share of pixels whose 3x3 neighbourhood is one colour (range of 18 or less)
      fit   share of pixels within 30 RGB units of the palette detect_palette() finds
      kept  share of the contrast that survives a small blur (PAINT_KEPT_BLUR): the edges of flat shapes
            do, texture does not. This one does not depend on how sharp or large the file is.
    The artwork is 'painted' only if all three are low; 'marginal' says that one of them was low by less than
    PAINT_BAND (for the worksheet). Changes nothing; flat logos go on as before."""
    one = np.ones((3, 3), np.uint8)
    flat = (cv2.dilate(rgb, one).astype(np.int16) - cv2.erode(rgb, one).astype(np.int16)).max(axis=2) <= 18
    pal = detect_palette(rgb, flat)
    out = dict(flat=1.0, fit=1.0, kept=1.0, painted=False, marginal=False)
    if not len(pal):
        return out
    s = max(1, int(round((rgb.shape[0] * rgb.shape[1] / 1.5e6) ** 0.5)))        # the colour test on about 1.5 million pixels
    sub = rgb[::s, ::s].astype(np.float32)
    d = np.stack([np.linalg.norm(sub - c.astype(np.float32), axis=2) for c in pal], axis=2)
    near, bg = d.argmin(axis=2), alpha[::s, ::s] < 0.5
    border = np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:             # the border colour where it touches the border, as separate_colours does
        cc, _ = ndi.label(near == vals[counts.argmax()])
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    design = ~bg
    if design.sum() < 100:
        return out
    ys, xs = np.nonzero(design)
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    slope = lambda g: np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))[::s, ::s][design].sum()
    sigma = PAINT_KEPT_BLUR * s * (max(np.ptp(ys), np.ptp(xs)) + 1)
    out.update(flat=float(flat[::s, ::s][design].mean()), fit=float((d.min(axis=2) < 30)[design].mean()),
               kept=float(slope(cv2.GaussianBlur(grey, (0, 0), sigma)) / max(float(slope(grey)), 1e-6)))
    gaps = (PAINT_FLAT_MAX - out["flat"], PAINT_FIT_MAX - out["fit"], PAINT_KEPT_MAX - out["kept"])      # how far under each limit
    out.update(painted=bool(min(gaps) > 0), marginal=bool(0 < min(gaps) < PAINT_BAND))
    return out


def paint_backdrop(rgb, alpha):
    """The background of a picture that has no clear border, found as the flat path finds it (separate_colours):
    every pixel takes the nearest colour of detect_palette(), a pixel that is neither flat nor near a palette
    colour (a grid line, an anti-aliased edge, JPEG noise) takes the colour of the nearest pixel that is, and the
    colour that holds 60 % of the border is background where it touches the border. Two things differ from the
    flat path. A second palette colour on the border counts as background too when it is the same colour to the
    eye (PAINT_BG_DE) and holds PAINT_BG_ALSO of the border: a dark background is often two palette colours.
    And near shades are NOT merged first (merge_fringe_colours): that takes the off-white of a design for the
    white of the paper. rgb, alpha: the picture as load_image() returns it. Returns the background mask."""
    one = np.ones((3, 3), np.uint8)
    flat = (cv2.dilate(rgb, one).astype(np.int16) - cv2.erode(rgb, one).astype(np.int16)).max(axis=2) <= 18
    pal = detect_palette(rgb, flat)
    bg = alpha < 0.5
    if not len(pal):
        return bg
    best, lab = np.full(rgb.shape[:2], np.inf, np.float32), np.zeros(rgb.shape[:2], np.int32)
    for k, c in enumerate(pal):                      # one colour at a time: the picture may be large
        dk = np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2)
        win = dk < best
        best[win], lab[win] = dk[win], k
    idx = ndi.distance_transform_edt(~(flat | (best < 30)), return_distances=False, return_indices=True)
    lab = lab[idx[0], idx[1]]
    share = np.bincount(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]), minlength=len(pal)) / (2.0 * sum(lab.shape))
    main = int(share.argmax())
    if share[main] > 0.6:
        same = (np.linalg.norm(paint_lab(pal) - paint_lab(pal)[main], axis=1) <= PAINT_BG_DE) & (share >= PAINT_BG_ALSO)
        same[main] = True
        cc, _ = ndi.label(same[lab])
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg = bg | np.isin(cc, edge[edge > 0])
    return bg


def paint_load(path, width_mm, height_mm):
    """The artwork at the ordered size, PPM pixels per mm: (rgb, design mask). A picture without a clear border
    loses its background (paint_backdrop). Transparency is handled with
    premultiplied colours, so a clear pixel never lends its (meaningless) colour to its neighbours and nothing
    is mixed with white. A pixel belongs to the design when it is at least half opaque: a soft halo ends where
    it is more fabric than ink, and inside that line it is stitched in its own ink colour."""
    a = np.asarray(Image.open(path).convert("RGBA"))
    alpha = a[..., 3].astype(np.float32) / 255.0
    bg = alpha < 0.5
    rim = np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]])
    if rim.mean() < 0.4:                             # no clear border: the background is what the flat path and the detector take for it
        back = paint_backdrop(*load_image(path))
        bg |= cv2.resize(back.astype(np.uint8), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        alpha = np.where(bg, 0.0, alpha).astype(np.float32)
    ys, xs = np.nonzero(~bg)
    if not len(ys):
        raise SystemExit("The image is empty.")
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    if width_mm and height_mm:
        mm = min(width_mm / (x1 - x0), height_mm / (y1 - y0))
    else:
        mm = width_mm / (x1 - x0) if width_mm else height_mm / (y1 - y0)
    W, H = max(1, int(round((x1 - x0) * mm * PPM))), max(1, int(round((y1 - y0) * mm * PPM)))
    al = alpha[y0:y1, x0:x1]
    prem = np.dstack([a[y0:y1, x0:x1, :3].astype(np.float32) * al[..., None], al])
    small = cv2.resize(prem, (W, H), interpolation=cv2.INTER_AREA if W < x1 - x0 else cv2.INTER_LINEAR)
    al = small[..., 3]
    rgb = small[..., :3] / np.maximum(al, 1e-3)[..., None]
    pad = int(round(1.0 * PPM))                      # a millimetre of background all round
    return np.pad(np.clip(rgb, 0, 255), ((pad, pad), (pad, pad), (0, 0))), np.pad(al >= 0.5, pad)


def paint_palette(px, mm2_per_px):
    """Thread colours for painted artwork. px: Lab colours of the design's pixels (or a sample of them), read at
    viewing distance; mm2_per_px: the area one of them stands for. All pixels count, not only flat ones. The
    colours are first sorted into PAINT_SEEDS clusters; then the two nearest are merged, again and again, until
    no two are closer than PAINT_MERGE_DE and at most PAINT_MAX_THREADS remain. Lightness counts for less than
    hue in that distance, so the many shades of one hue merge first and a small colour of another hue (a leaf, a
    tongue) survives. A colour too small to be worth a thread change (PAINT_MIN_COLOUR) is dropped."""
    px = np.ascontiguousarray(px, np.float32)
    k = int(min(PAINT_SEEDS, max(1, len(px) // 50)))
    cv2.setRNGSeed(11)                               # the same artwork always gives the same threads
    _, lbl, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2), 3, cv2.KMEANS_PP_CENTERS)
    n = np.bincount(lbl.ravel(), minlength=k).astype(np.float64)
    cen, n = cen[n > 0].astype(np.float64), n[n > 0]
    w = np.array([PAINT_L_WEIGHT, 1.0, 1.0])
    while len(cen) > 1:
        d = np.linalg.norm((cen[:, None] - cen[None]) * w, axis=2)
        np.fill_diagonal(d, np.inf)
        small = np.nonzero(n * mm2_per_px < PAINT_MIN_COLOUR)[0]
        if len(small):                               # too small for a thread of its own: into its nearest neighbour
            i = int(small[np.argmin(n[small])])
            j = int(np.argmin(d[i]))
        else:
            i, j = np.unravel_index(int(np.argmin(d)), d.shape)
            if d[i, j] >= PAINT_MERGE_DE and len(cen) <= PAINT_MAX_THREADS:
                break
        cen[j] = (cen[i] * n[i] + cen[j] * n[j]) / (n[i] + n[j])
        n[j] += n[i]
        cen, n = np.delete(cen, i, axis=0), np.delete(n, i)
    for _ in range(4):                               # settle the centres on the pixels they now stand for
        near = np.argmin(((px[:, None, :] - cen[None].astype(np.float32)) ** 2).sum(axis=2), axis=1)
        for j in range(len(cen)):
            if (near == j).any():
                cen[j] = px[near == j].mean(axis=0)
    return cen.astype(np.float32)


def paint_nearest(px, cen):
    """Index of the nearest palette colour (Lab) for every pixel."""
    best, out = np.full(len(px), np.inf, np.float32), np.zeros(len(px), np.int32)
    for k, c in enumerate(cen):
        d = ((px - c) ** 2).sum(axis=1)
        win = d < best
        best[win], out[win] = d[win], k
    return out


def paint_room(design):
    """An order too small to show painted artwork (PAINT_MIN_DESIGN) ends here, before any colour or stitch
    work, with the refusal the flat path gives. design: the design's pixels at the ordered size."""
    if design.sum() < PAINT_MIN_DESIGN * PPM ** 2:
        ys, xs = np.nonzero(design)
        raise SystemExit(TOO_SMALL % ((np.ptp(xs) + 1) / PPM if len(xs) else 0.0, (np.ptp(ys) + 1) / PPM if len(ys) else 0.0))


def paint_colours(path, width_mm, height_mm):
    """Stage 1 for painted artwork, first half: the drawing in thread colours, as (label map at PPM pixels per
    mm of the ordered size, palette as RGB, the same map hair by hair).
    The THREADS are worked out on the picture as seen at viewing distance (PAINT_VIEW), so each is a colour
    the eye sees. Each pixel then takes the thread nearest to its own colour after an edge-keeping smoothing
    (PAINT_SMOOTH), not after that blur: a blur turns a thin outline between two letters into a mix of both
    inks and print speckle in a letter into grey, and paint_simplify does the blending where it belongs (in
    fur). In the last map every pixel takes the thread nearest to its colour as it is: the drawing as drawn,
    on which texture is measured."""
    rgb, design = paint_load(path, width_mm, height_mm)
    paint_room(design)
    w = design.astype(np.float32)
    view = cv2.GaussianBlur(rgb * w[..., None], (0, 0), PAINT_VIEW * PPM) / np.maximum(
        cv2.GaussianBlur(w, (0, 0), PAINT_VIEW * PPM), 1e-3)[..., None]                    # blurred inside the design only
    px = paint_lab(view)[design]
    step = max(1, len(px) // PAINT_SAMPLE)
    cen = paint_palette(px[::step], step / PPM ** 2)
    idx = ndi.distance_transform_edt(~design, return_distances=False, return_indices=True)     # the design's own colours carried outwards, so the fabric lends none
    r = max(1, int(round(PAINT_SMOOTH * PPM)))
    smooth = cv2.medianBlur(rgb.astype(np.uint8)[idx[0], idx[1]], 2 * r + 1)
    near = paint_nearest(paint_lab(smooth)[design], cen)
    used = np.unique(near)                           # a thread no pixel is nearest to is not loaded
    lab, drawn = np.full(design.shape, BG, np.int32), np.full(design.shape, BG, np.int32)
    lab[design] = np.searchsorted(used, near)
    drawn[design] = paint_nearest(paint_lab(rgb)[design], cen[used])
    return lab, paint_rgb(cen[used]), drawn


def paint_lines(drawn, coarse, plab, fields):
    """Line work a simplified tone map (coarse) has lost: a thin line of ink, or a thin gap, that separates two
    shapes of ONE thread - the line between two letters, the slit between two strokes. Without it the two
    shapes become one. Looked for in the drawing as drawn, outside the tone fields (in fur a hair is tone, not
    ink): points whose thread is far (PAINT_NEAR_TONE) from the thread the simplified map has there (their
    ground), all darker or all lighter than it, and further than PAINT_GRAIN from every shape of such an ink in
    that map (nearer, the point is the rim of a shape the filter has rounded, not a line of its own). A stretch
    of such points is put back when it
      - has one thread on PAINT_ONE_GROUND of its sides: it lies inside one colour, not between two;
      - runs, with its rim, into a shape of its ink: stitched with that shape, it costs no trim;
      - is at least PAINT_LINE_MIN long (half its outline; print speckle and dither are shorter), or runs
        into two such shapes: it is the piece the filter took out of a line where the line was thinnest.
    Its ink is the thread of that shape when the thread it is mostly drawn in lies between that and the ground
    (a line three pixels wide is drawn in a mix of both), else the thread it is drawn in. Returns (the thread
    to put back at each point, BG elsewhere; the number of stretches from PAINT_INK_MIN long that lie inside
    one colour and are NOT put back; their mm2)."""
    n, one = len(plab), np.ones((3, 3), np.uint8)
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    r = int(round(PAINT_GRAIN * PPM))
    reach = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    grow = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 3, 2 * r + 3))
    both = (drawn != BG) & (coarse != BG) & ~fields
    d, c = drawn[both], coarse[both]
    back, gone, mm2 = np.full(drawn.shape, BG, np.int32), 0, 0.0
    for darker in (True, False):
        ink_of = (dE > PAINT_NEAR_TONE) & ((plab[:, None, 0] < plab[None, :, 0]) == darker)      # [thread, ground]: an ink on that ground
        lost = np.zeros(drawn.shape, bool)
        lost[both] = ink_of[d, c]
        by_shape = np.zeros(drawn.shape, bool)
        for g in np.unique(coarse[lost]):
            by_shape |= (coarse == g) & (cv2.dilate(np.isin(coarse, np.nonzero(ink_of[:, g])[0]).astype(np.uint8), reach) > 0)
        mk = lost & ~by_shape
        cc, m = ndi.label(mk, structure=one)
        if not m:
            continue
        rim = mk & ~(cv2.erode(mk.astype(np.uint8), one) > 0)
        length = np.bincount(cc[rim], minlength=m + 1) / 2.0 / PPM
        near = cv2.dilate(cc.astype(np.float32), one).astype(np.int32)
        ring = (near > 0) & ~mk & (coarse != BG)
        sides = np.stack([np.bincount(near[ring & (coarse == k)], minlength=m + 1) for k in range(n)])
        ground = sides.argmax(axis=0)
        inside = sides.max(axis=0) >= PAINT_ONE_GROUND * np.maximum(sides.sum(axis=0), 1)
        inside[0] = False
        whole = cv2.dilate(np.where(inside[cc], cc, 0).astype(np.float32), grow).astype(np.int32)     # each with its rim, back to the shapes it runs into
        whole[~lost] = 0
        drawn_in = np.stack([np.bincount(cc[mk & (drawn == k)], minlength=m + 1) for k in range(n)]).argmax(axis=0)
        meets = np.zeros((n, m + 1), np.int64)       # [thread, stretch]: how many shapes of that thread the stretch runs into
        for k in range(n):
            if ink_of[k].any():
                shapes = cv2.dilate(ndi.label(coarse == k, structure=one)[0].astype(np.float32), one).astype(np.int64)
                at = (whole > 0) & (shapes > 0)
                pairs = np.unique(whole[at] * (shapes.max() + 1) + shapes[at]) // (shapes.max() + 1)
                meets[k] = np.bincount(pairs, minlength=m + 1)
        meets *= ink_of[:, ground]
        shape = meets.argmax(axis=0)                 # the ink it runs into most
        between = (dE[drawn_in, shape] < dE[ground, shape]) & (dE[drawn_in, ground] < dE[ground, shape])
        ink = np.where(between, shape, drawn_in)
        joined = meets[ink, np.arange(m + 1)]
        keep = inside & ((joined >= 2) | ((joined == 1) & (length >= PAINT_LINE_MIN)))
        back[keep[whole]] = ink[whole[keep[whole]]]
        left = inside & ~keep & (length >= PAINT_INK_MIN)
        gone, mm2 = gone + int(left.sum()), mm2 + float(np.bincount(cc.ravel(), minlength=m + 1)[left].sum()) / PPM ** 2
    return back, gone, mm2


def paint_merge_small(lab, n):
    """A piece of tone under PAINT_MIN_AREA cannot be stitched as a shape: it joins the colours
    round it (each of its points takes the nearest stitchable neighbour). A piece that stands
    alone on the fabric stays, and is judged later like any small shape."""
    small = np.zeros(lab.shape, bool)
    for k in range(n):
        cc, m = ndi.label(lab == k)
        if m:
            bad = np.bincount(cc.ravel()) < PAINT_MIN_AREA * PPM ** 2
            bad[0] = False
            small |= bad[cc]
    if not small.any():
        return lab
    keep = (lab != BG) & ~small
    if not keep.any():
        return lab
    d, idx = ndi.distance_transform_edt(~keep, return_indices=True)
    cc, m = ndi.label(small, structure=np.ones((3, 3)))
    touch = np.zeros(m + 1, bool)
    touch[1:] = ndi.minimum(d, cc, range(1, m + 1)) <= 1.5      # it touches something stitchable
    move = touch[cc]
    out = lab.copy()
    out[move] = lab[idx[0][move], idx[1][move]]
    return out


def paint_texture(drawn):
    """Where the drawing as drawn is TEXTURE (fur, foliage, speckle) and not a flat shape: at least
    PAINT_TEXTURE mm of tone boundary per mm2, measured in a window of PAINT_TEXTURE_R."""
    edge = np.zeros(drawn.shape, np.float32)
    edge[:, 1:] += (drawn[:, 1:] != drawn[:, :-1]) & (drawn[:, 1:] >= 0) & (drawn[:, :-1] >= 0)
    edge[1:] += (drawn[1:] != drawn[:-1]) & (drawn[1:] >= 0) & (drawn[:-1] >= 0)
    dens = cv2.GaussianBlur(edge, (0, 0), PAINT_TEXTURE_R * PPM) * PPM          # mm of boundary per mm2
    return (dens >= PAINT_TEXTURE) & (drawn != BG)


def paint_simplify(lab, pal, drawn, seen=None):
    """The tone map as a needle can draw it (drawn: the same map before the viewing blur, for the texture
    measure); what is finer than a thread (single hairs, print texture, dither) is taken away in two ways:
      everywhere: a majority filter of PAINT_GRAIN, which keeps lines and edges where they are and
        invents no colour between two inks;
      in a tone field (paint_field: texture made of the shades of one ramp): every point takes the
        shade nearest to the MEAN of the ramp's shades round it (the same window), so interleaved
        hairs of two shades become the shade one sees from a step back, instead of whichever
        single ink happens to be the most frequent. Shades of different materials are never mixed.
    Line work that separates two shapes of one thread (paint_lines) is put back as it was drawn: thinner than
    the filter's window, it would vanish and the two letters or strokes beside it close up. seen: if given, the
    count and mm2 of such lines that could not be put back are noted in it, for the worksheet.
    Then pieces too small to stitch join their surroundings."""
    n, design = len(pal), lab != BG
    best = np.full(lab.shape, -1.0, np.float32)
    out, fields = lab.copy(), np.zeros(lab.shape, bool)
    for k in range(n):
        v = cv2.GaussianBlur((lab == k).astype(np.float32), (0, 0), PAINT_GRAIN * PPM)
        win = design & (v > best)
        out[win] = k
        best = np.maximum(best, v)
    tex, plab = paint_texture(drawn), paint_lab(pal)
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    for ramp in paint_ramps(lab, plab, area):
        own = np.isin(lab, ramp)
        where = paint_field(lab, ramp, tex, design)          # the ramp's tone field: only there are its shades blended
        if not where.any():
            continue
        img = np.zeros(lab.shape + (3,), np.float32)
        img[own] = np.asarray(pal, np.float32)[lab[own]]
        mean = cv2.GaussianBlur(img, (0, 0), PAINT_GRAIN * PPM) / np.maximum(
            cv2.GaussianBlur(own.astype(np.float32), (0, 0), PAINT_GRAIN * PPM)[..., None], 1e-3)
        px, shades = paint_lab(mean[where]), plab[ramp]
        near = np.empty(len(px), np.int32)
        for i in range(0, len(px), 200000):
            near[i:i + 200000] = ((px[i:i + 200000, None, :] - shades[None]) ** 2).sum(axis=2).argmin(axis=1)
        out[where] = np.asarray(ramp)[near]
        fields |= where
    back, gone, mm2 = paint_lines(drawn, out, plab, fields)      # line work stays as drawn: the majority filter is for tone, not for ink
    out[back != BG] = back[back != BG]
    if seen is not None:
        seen["closed"] = (gone, mm2)
    return paint_merge_small(out, n)


def paint_ramps(lab, plab, area):
    """Tone ramps: shades of one material. Two colours are neighbours on a ramp when they are close
    in Lab (PAINT_RAMP_STEP) AND woven together in the picture (they share PAINT_WOVEN of the smaller
    one's outline); a ramp is a chain of at least three such colours. Returns lists of colour numbers,
    the largest ramp first."""
    n = len(plab)
    B = np.zeros((n, n))
    for p, q in ((lab[:, 1:], lab[:, :-1]), (lab[1:], lab[:-1])):
        ok = (p != q) & (p >= 0) & (q >= 0)
        np.add.at(B, (p[ok], q[ok]), 1)
    B = B + B.T
    tot = np.maximum(B.sum(axis=1), 1)
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    root = list(range(n))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if area[i] > 0 and area[j] > 0 and dE[i, j] <= PAINT_RAMP_STEP and B[i, j] >= PAINT_WOVEN * min(tot[i], tot[j]):
                root[find(j)] = find(i)
    ramps = defaultdict(list)
    for i in range(n):
        if area[i] > 0:
            ramps[find(i)].append(i)
    return sorted((r for r in ramps.values() if len(r) >= PAINT_RAMP_MIN), key=lambda r: -sum(area[i] for i in r))


def paint_base(ramp, plab, area):
    """The shade of a tone ramp that may be laid as its open ground. area: the mm2 of each shade in the ramp's
    tone field (the same thread used for outlines elsewhere does not count). It is a MIDDLE shade, neither the
    ramp's darkest nor its lightest, so never the darkest thread; and one that has no ground's worth of a much
    lighter shade (PAINT_BASE_L) lying on it, or failing that the least of it, because a dark ground shows
    through the light shades laid on it. Among those, the one nearest the field's mean colour: the shade that
    has to be covered least."""
    mean = sum(plab[i] * area[i] for i in ramp) / sum(area[i] for i in ramp)
    mid = sorted(ramp, key=lambda i: plab[i][0])[1:-1]
    light = {i: sum(area[j] for j in ramp if plab[j][0] > plab[i][0] + PAINT_BASE_L) for i in mid}
    return min((i for i in mid if light[i] <= max(min(light.values()), GROUND_MIN_AREA)), key=lambda i: float(np.linalg.norm(plab[i] - mean)))


def paint_areas(m):
    """The parts of a mask that are areas: wider than PAINT_COLUMN_MAX, so stitched as fills, not as columns."""
    r = int(round(PAINT_COLUMN_MAX / 2 * PPM))
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0


def paint_far(lab, plab, base):
    """Where the colour drawn is more than PAINT_BASE_L lighter than this base: a darker ground would show
    through it. A darker colour may lie on the ground whatever its depth, it covers what is beneath (tried:
    with the ground cut away under dark areas too, muuu has 177 trims instead of 179 but 48,760 stitches and
    7.3 % of the design overbuilt instead of 48,562 and 7.0 %; its JPEG copy 211 trims and 47,052 stitches
    instead of 203 and 46,324)."""
    return np.append(plab[:, 0] - plab[base][0] > PAINT_BASE_L, False)[lab]


def paint_ground(lab, plab, base, field):
    """Where the open ground of a base lies: where its ramp's tone field is an area and not a strip (what is
    narrower is stitched as a column and needs no ground), less the areas of a shade much lighter than it
    (paint_far). Line work of such a shade - hairs, columns - stays on the ground: the ground's lap
    reaches under it from both sides anyway, and every hole cut into an open ground leaves slivers of fabric
    along its rim (measured on muuu while it still had paint-layers' twelve colours and a darker base: with a
    hole under every such point 0.30 % of the design was bare more than 0.6 mm inside it and light thread lay
    on a much darker one on 3.3 %; with holes under areas only 0.20 % and 3.9 %)."""
    return paint_areas(field) & ~paint_areas(paint_far(lab, plab, base))


def paint_split(m, sl, shape):
    """One connected shape -> the pieces to stitch, for painted artwork. As split_comp, but a band
    need not keep an even width to be stitched along its length: an outline that swells into a
    drop shadow, or a lock of fur, is one column whose edges follow the drawing (split_comp would
    make it a flat fill, whose rows cannot follow a band thinner than their spacing)."""
    c = measure(m)
    if c is None:
        return []
    c["sl"] = sl
    band = lambda x: x["length"] >= PAINT_COLUMN_ASPECT * x["med"] and x["med"] <= PAINT_COLUMN_MAX
    r = int(round(PAINT_COLUMN_MAX / 2 * PPM))
    thick = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    if thick.sum() < 0.08 * m.sum():                 # no real solid part: one piece, column or shape
        c["stroke"] = bool(band(c))
        return [c]
    solid = ndi.binary_dilation(thick, iterations=int(0.5 * PPM)) & m
    rest = m & ~ndi.binary_dilation(thick, iterations=int(0.3 * PPM))
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        piece = lbl[s2] == j
        if piece.sum() >= PAINT_MIN_AREA * PPM ** 2:
            pm, fs = recrop(piece, s2, sl, shape)
            line = measure(pm)
            if line and band(line) and line["length"] >= PAINT_LINE_MIN:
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


def paint_strokes(m, dt, fab, off):
    """Line work of painted artwork, one continuous path per connected line (no jumps): the thread
    runs out along each branch and comes back. A stretch drawn at least PAINT_SATIN_ON wide comes
    back as a satin column of at least PAINT_SATIN_MIN; a thinner stretch is a run there and back
    (two threads: a drawn hairline). Built from the engine's own stroke parts, with these widths."""
    branches = skeleton_branches(m, dt, 0.5 * PPM)
    if not branches:
        return []
    deg = defaultdict(int)
    for u, v, _ in branches:
        deg[u] += 1
        deg[v] += 1
    parts = []                                       # (node a, node b, centreline, is_satin, taper at a, taper at b)
    for ei, (u, v, p) in enumerate(branches):
        a = prep_branch(p, dt, deg[u] == 1, deg[v] == 1, False, m, off)
        w = prep_branch(p, dt, deg[u] == 1, deg[v] == 1, True, m, off)      # the smooth path, its width measured over 0.5 mm
        if len(w) == len(a):
            a[:, 2] = w[:, 2]
        secs, prev = split_sections(a, PAINT_SATIN_ON, PAINT_SATIN_OFF), u
        for k, (i0, i1, sat) in enumerate(secs):
            nxt = v if k == len(secs) - 1 else ("cut", ei, k)
            parts.append((prev, nxt, a[i0:i1 + 1], sat, k > 0 or deg[u] == 1, k < len(secs) - 1 or deg[v] == 1))
            prev = nxt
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
            out.extend(run_points(fwd, 2.0 if sat else PAINT_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=m, off=off, bold=fab.get("bold", 0.0),
                                       taper=(tb, ta), key_min=PAINT_SATIN_MIN))
            else:
                out.extend(run_points(fwd[::-1], PAINT_RUN))

    for start in sorted(adj, key=lambda n: d2[n]):   # start each line at a free end
        if all(e in used for e in adj[start]):
            continue
        out = []
        dfs(start, {start}, out)
        if len(out) > 1:
            blocks.append(out)
    return blocks


def paint_fill(poly, angle, fab, on_base, spacing=None):
    """A tatami fill. On a base the base is its underlay: top rows only, so three layers never stack.
    spacing: row spacing of an open ground (default: the fabric's fill spacing)."""
    if not on_base and spacing is None:
        return tatami(poly, angle, fab)
    blocks = []
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        blocks.extend(fill_points(p, angle, spacing or fab["fill"], FILL_STITCH, None, Router(p), True))
    return blocks


def paint_stitch(comps, lap, based, fab, angle, open_edge):
    """Stitches for the pieces of one colour. lap: where a shape may reach under a later colour.
    based: where an earlier fill already lies (a shape there needs no underlay of its own).
    open_edge: the fabric outside the design; a fill reaches PAINT_EDGE_PULL x the pull compensation onto it.
    Returns (items, owners): the blocks of each piece that got stitches, and that piece."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    rp = int(round(PAINT_EDGE_PULL * fab["pull"] * PPM))
    kpull = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rp + 1, 2 * rp + 1))
    items, owners = [], []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c["stroke"]:
            blocks = paint_strokes(m, c["dt"], fab, off)
            if blocks:                               # where the line swells into a blob, a small fill goes underneath
                blocks = uncovered_patches(m, blocks, fab, off) + blocks
        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | lap[sl])
            if rp:
                grown |= (cv2.dilate(m.astype(np.uint8), kpull) > 0) & open_edge[sl]
            on_base = bool(based[sl][m].mean() > 0.5)
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                if c.get("ground"):                  # the open ground of a tone field, rows across those of the shapes on it
                    blocks.extend(paint_fill(poly, angle + 90, fab, True, fab["fill"] * PAINT_BASE_OPEN))
                    continue
                b = blob_satin(poly, fab) if c["area"] < PAINT_BLOB_MAX else None
                blocks.extend(b or paint_fill(poly, angle, fab, on_base))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
            owners.append(c)
    return items, owners


def paint_place(drawn, lab):
    """The drawing as it was before simplification, laid over the tone map read back from the
    vector (same scale; matched by their bounding boxes). None if the two do not fit."""
    ys, xs = np.nonzero(lab != BG)
    yd, xd = np.nonzero(drawn != BG)
    if abs((ys.max() - ys.min()) - (yd.max() - yd.min())) > PAINT_PLACE_TOL * PPM or abs((xs.max() - xs.min()) - (xd.max() - xd.min())) > PAINT_PLACE_TOL * PPM:
        return None
    oy, ox = int(ys.min() - yd.min()), int(xs.min() - xd.min())
    placed = np.full(lab.shape, BG, np.int32)
    h, w = drawn.shape
    y0, x0, y1, x1 = max(0, oy), max(0, ox), min(lab.shape[0], oy + h), min(lab.shape[1], ox + w)
    placed[y0:y1, x0:x1] = drawn[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    return placed


class PaintLinker:
    """Joins two pieces of one colour with a running stitch instead of a trim, the way a digitizer
    joins fur strokes. cls says, for every point of the design, what a run of this thread does there:
    1 = it will be covered by a later colour; 2 = it lies in the thread's own fill;
    3 = it shows, but in the tone field of its own ramp, like one more hair of that fur (allowed for PAINT_JOIN_SHOWN);
    0 = it shows on fabric or on a flat shape (allowed for PAINT_JOIN_BARE only)."""
    COST = (1e4, 1.0, 2.0, 8.0)     # what a millimetre of run costs the router by class 0, 1, 2, 3: never across fabric or a flat shape, rather under a later colour than through its own fill, last through visible texture

    def __init__(self, cls, rgb=None):
        self.cls, self.rgb = cls, rgb
        size = (max(1, cls.shape[1] * RPPM // PPM), max(1, cls.shape[0] * RPPM // PPM))
        part = [cv2.resize((cls == k).astype(np.float32), size, interpolation=cv2.INTER_AREA) for k in range(4)]
        cost = sum(self.COST[k] * part[k] for k in (1, 2, 3)) / np.maximum(part[1] + part[2] + part[3], 1e-6)
        self.cost = np.where(part[0] > 0.5, self.COST[0], cost)

    def shown(self, pts):
        """(mm shown on a different colour, mm shown on a neighbouring shade) along straight stitches."""
        fine = resample(np.array(pts, dtype=float), 0.1)
        x = np.clip(np.round(fine[:, 0] * PPM).astype(int), 0, self.cls.shape[1] - 1)
        y = np.clip(np.round(fine[:, 1] * PPM).astype(int), 0, self.cls.shape[0] - 1)
        c = self.cls[y, x]
        return float((c == 0).sum()) * 0.1, float((c == 3).sum()) * 0.1

    def ok(self, pts):
        bare, tone = self.shown(pts)
        return bare <= PAINT_JOIN_BARE and tone <= PAINT_JOIN_SHOWN

    def route(self, a, b):
        d = dist(a, b)
        if d < 0.3:
            return [b]
        if d > PAINT_JOIN_REACH:
            return None
        straight = run_points([a, b], 2.2)
        if self.ok(straight):
            return self.done(a, straight[1:])
        h, w = self.cost.shape
        m = PAINT_JOIN_ROOM
        x0, x1 = int(max(0, (min(a[0], b[0]) - m) * RPPM)), int(min(w, (max(a[0], b[0]) + m) * RPPM + 1))
        y0, y1 = int(max(0, (min(a[1], b[1]) - m) * RPPM)), int(min(h, (max(a[1], b[1]) + m) * RPPM + 1))
        win = self.cost[y0:y1, x0:x1]
        if win.size == 0:
            return None
        cell = lambda q: (int(np.clip(q[1] * RPPM - y0, 0, win.shape[0] - 1)), int(np.clip(q[0] * RPPM - x0, 0, win.shape[1] - 1)))
        path, _ = route_through_array(win, cell(a), cell(b), fully_connected=True, geometric=True)
        path = np.array(path)
        if (win[path[:, 0], path[:, 1]] >= self.COST[0]).sum() > 2:
            return None
        mmp = np.stack([(path[:, 1] + x0 + 0.5) / RPPM, (path[:, 0] + y0 + 0.5) / RPPM], axis=1)
        line = LineString(np.vstack([[a], mmp, [b]])).simplify(0.25)
        if line.length > PAINT_JOIN_REACH:
            return None
        pts = run_points(list(line.coords), 2.2)
        return self.done(a, pts[1:]) if self.ok(pts) else None

    def done(self, a, link):
        if PAINT_LOG is not None:
            PAINT_LOG.append((self.rgb, [a] + list(link)) + self.shown([a] + list(link)))
        return link


def paint_join(items, pos, lk):
    """Order the pieces of one colour and join them with running stitches instead of trims.
    A block grows in two ways until neither works: (1) from its END the nearest pieces are tried
    in turn (PAINT_JOIN_TRY of them) and the first that an acceptable run reaches is stitched next;
    (2) from ANY needle point of the block a piece within PAINT_SIDE_REACH is stitched as a side
    trip - run out, the piece, run back - which is how a digitizer branches off to a fur stroke.
    What is left starts a new block after a trim.
    Returns (blocks, the piece numbers each block is made of, position)."""
    units = [(b, i) for i, it in enumerate(items) for b in it if len(b) > 1]      # one continuous path each
    if not units:
        return [], [], pos
    S = np.array([u[0][0] for u in units], dtype=float)
    left, out, made = list(range(len(units))), [], []
    while left:
        la = np.array(left)
        k = 0 if pos is None else int(np.argmin(np.hypot(S[la, 0] - pos[0], S[la, 1] - pos[1])))
        u = left.pop(k)
        cur, ids, grew = list(units[u][0]), {units[u][1]}, True
        while grew and left:
            grew = False
            while left:                               # (1) carry on from the end
                la = np.array(left)
                d = np.hypot(S[la, 0] - cur[-1][0], S[la, 1] - cur[-1][1])
                hit = None
                for j in np.argsort(d)[:PAINT_JOIN_TRY]:
                    if d[j] > PAINT_JOIN_REACH:
                        break
                    link = lk.route(cur[-1], tuple(S[la[j]]))
                    if link is not None:
                        hit = (int(j), link)
                        break
                if hit is None:
                    break
                u = left.pop(hit[0])
                cur += hit[1][:-1] + list(units[u][0])
                ids.add(units[u][1])
                grew = True
            if left:                                  # (2) side trips from any needle point
                la = np.array(left)
                dq, iq = cKDTree(np.array(cur)).query(S[la])
                trips = []
                for j in np.argsort(dq):
                    if dq[j] > PAINT_SIDE_REACH:
                        break
                    u, q = int(la[j]), cur[int(iq[j])]
                    b = units[u][0]
                    there = lk.route(q, b[0])
                    if there is None:
                        continue
                    back = (there[:-1][::-1] + [q]) if dist(b[0], b[-1]) < 0.5 else lk.route(b[-1], q)
                    if back is not None:
                        trips.append((int(iq[j]), u, there, back))
                for at, u, there, back in sorted(trips, key=lambda t: -t[0]):
                    cur[at + 1:at + 1] = there[:-1] + list(units[u][0]) + back
                    left.remove(u)
                    ids.add(units[u][1])
                    grew = True
        out.append(cur)
        made.append(ids)
        pos = cur[-1]
    return out, made, pos


def paint_field(lab, ramp, texture, design):
    """The tone field of a ramp: where the drawing is texture made of the ramp's shades (they make
    up PAINT_RAMP_SHARE of the drawing round the point). One animal's fur is a field; a dark outline
    round a letter, though it has a shade of the ramp, is not."""
    own = np.isin(lab, ramp)
    share = cv2.GaussianBlur(own.astype(np.float32), (0, 0), PAINT_TEXTURE_R * PPM) / np.maximum(
        cv2.GaussianBlur(design.astype(np.float32), (0, 0), PAINT_TEXTURE_R * PPM), 1e-3)
    return own & texture & (share >= PAINT_RAMP_SHARE)


def paint_strays(lab, plab, design, texture):
    """Outside its tone field a ramp has no shading to show. There,
      (a) a piece of one of its shades under PAINT_TRIM_WORTH takes the colour of the near shade
          (PAINT_NEAR_TONE) it shares most of its rim with: it is that neighbour's halo, not a shape;
      (b) the parts of a shade thinner than PAINT_SLIVER that lie along a near shade with more area
          in the design are that shade's soft edge (the brown rim a black outline gets from
          anti-aliasing) and are given to it, point by point. So an outline is stitched once, at
          its full drawn width, instead of as two hairlines side by side.
    Inside the field (an eye in the fur) nothing is touched. Returns the mm2 changed; `lab` is changed in place."""
    n, before = len(plab), lab.copy()
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    r = max(1, int(round(PAINT_SLIVER / 2 * PPM)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for ramp in paint_ramps(lab, plab, area):
        field = paint_field(lab, ramp, texture, design)
        for c in sorted(ramp, key=lambda i: area[i]):          # the rarest shade first: a rim is rarer than what it rims
            cc, _ = ndi.label(lab == c, structure=np.ones((3, 3)))
            for k, sl in enumerate(ndi.find_objects(cc), 1):
                sl = padded(sl, lab.shape, 3)
                piece = cc[sl] == k
                if piece.sum() >= PAINT_TRIM_WORTH * PPM ** 2 or field[sl][piece].mean() > 0.1:
                    continue
                rim = lab[sl][ndi.binary_dilation(piece, iterations=2) & ~piece]
                rim = rim[rim >= 0]
                rim = rim[dE[c, rim] <= PAINT_NEAR_TONE]
                if rim.size:
                    lab[sl][piece] = np.bincount(rim).argmax()
            own = lab == c
            bigger = [j for j in range(n) if j != c and area[j] > area[c] and dE[c, j] <= PAINT_NEAR_TONE]
            thin = own & ~field & ~(cv2.morphologyEx(own.astype(np.uint8), cv2.MORPH_OPEN, ker) > 0)
            if bigger and thin.any():
                d, idx = ndi.distance_transform_edt(~np.isin(lab, bigger), return_indices=True)
                move = thin & (d <= PAINT_SLIVER * PPM)
                lab[move] = lab[idx[0][move], idx[1][move]]
    return float((lab != before).sum()) / PPM ** 2


def paint_passes(lab, plab, area, design, texture):
    """The stitch order, as a list of (colour, mask of its pieces in this pass).
      1. The BASE of each tone ramp that has one (paint_base, paint_ground): a middle shade, laid as
         one open fill under the ramp's tone field where that is an area and no fill of a much
         lighter shade lies on it: per object, never under the whole design, never under a flat
         shape such as a letter. A ramp without such a ground of GROUND_MIN_AREA has no base.
      2. Everything that is not a shade of a based ramp in its tone field - flat shapes, line work,
         colours outside a ramp - from light to dark, so a dark thread never lies under a light one
         and the darkest (the drawing's ink: outlines) goes over the shapes it outlines.
      3. The other shades of each based ramp in its tone field - the shadow and highlight shapes
         of the texture. On the ground they cannot show fabric and they lap nothing, so
         their order is free, and it is chosen for the joins: a shade whose pieces lie far apart
         goes early, because its joining runs are then covered by the shades that follow; the
         shade that is woven most densely goes last, its pieces are a hair's length apart anyway.
         Coming after step 2, these shapes also cover the joining runs of every earlier colour.
    A shade with pieces of both kinds is threaded twice only if each part is worth it (PAINT_SPLIT_MIN).
    Returns (passes, bases, grounds, ramps, fields): grounds[i] is where the ground of bases[i] lies (the
    first len(bases) passes); fields[i] is the tone field of ramps[i], with or without a base."""
    ramps = paint_ramps(lab, plab, area)
    fields = [paint_field(lab, ramp, texture, design) for ramp in ramps]
    hop = int(round(PAINT_JOIN_SHOWN / 2 * PPM)) // 4          # measured on a quarter-size copy
    kh = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * hop + 1, 2 * hop + 1))
    bases, grounds, textured, rest = [], [], [], {}
    for ramp, field in zip(ramps, fields):
        if field.sum() < GROUND_MIN_AREA * PPM ** 2:
            continue                                 # smaller is a detail, not a ground (the flat path's own limit): no base, every shade of this ramp stays in the light-to-dark sequence
        b = paint_base(ramp, plab, np.bincount(lab[field], minlength=len(plab)) / PPM ** 2)
        ground = paint_ground(lab, plab, b, field)
        if ground.sum() < GROUND_MIN_AREA * PPM ** 2:
            continue
        bases.append(b)
        grounds.append(ground)
        for c in ramp:
            if c == b:
                continue
            m = lab == c
            on = m & field
            a_on, a_off = on.sum() / PPM ** 2, (m & ~on).sum() / PPM ** 2
            if a_on >= PAINT_SPLIT_MIN and a_off >= PAINT_SPLIT_MIN:
                rest[c] = m & ~on
            elif a_on >= a_off:
                on = m
            else:
                continue                             # all of it stays in the light-to-dark sequence
            apart = ndi.label(cv2.dilate(on[::4, ::4].astype(np.uint8), kh))[1]     # blocks it would need if only short hops were possible
            textured.append((-apart, c, on))
    done = set(bases) | {c for _, c, _ in textured if c not in rest}
    late = [(c, rest.get(c, lab == c)) for c in sorted(range(len(plab)), key=lambda i: -plab[i][0]) if area[c] > 0 and c not in done]
    passes = [(b, lab == b) for b in bases]
    for c, m in late + [(c, m) for _, c, m in sorted(textured, key=lambda t: t[:2])]:
        if passes[len(bases):] and passes[-1][0] == c:      # the same thread twice in a row is one pass
            passes[-1] = (c, passes[-1][1] | m)
        else:
            passes.append((c, m))
    return passes, bases, grounds, ramps, fields


def paint_plan(lab, pal, fab, warnings, notes, seen):
    """THE STITCH PLAN FOR PAINTED ARTWORK. `lab` is the tone map read back from the vector (changed
    in place: pieces the vector round trip left too small are merged). seen: what stage 1 measured
    (paint_measure) and the drawing as drawn. Returns (sequence, seq_ci) exactly as the flat-logo
    planner builds them, and writes what it decided to the worksheet (notes, warnings, DECISIONS)."""
    n = len(pal)
    plab, names = paint_lab(pal), paint_names(pal)
    design = lab != BG
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    drawn = paint_place(seen["drawn"], lab)
    if drawn is None:                                # nothing can count as texture: no tone ground, no joining run that shows
        warnings.add("The traced vector and the artwork differ in size by more than %.1f mm, so texture could not be "
                     "measured: the design is stitched as flat shapes, without a tone ground under fur. Review the result." % PAINT_PLACE_TOL)
    texture = paint_texture(drawn) if drawn is not None else np.zeros(lab.shape, bool)
    lab[:] = paint_merge_small(lab, n)
    strays = paint_strays(lab, plab, design, texture)
    lab[:] = paint_merge_small(lab, n)
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    passes, bases, gmask, ramps, fields = paint_passes(lab, plab, area, design, texture)
    # 1. what lies where. A base lies under its ground (paint_ground). Every pass's fill is its own
    # shapes, plus the gaps between them (up to 2 x PAINT_BRIDGE wide) that later passes will be
    # stitched on - unless an earlier fill already lies there. So outside the tone fields the
    # first colour of a place is that place's base (a letter under its outline, petals under
    # their veins), object by object, and nothing is ever laid under the whole design.
    r = int(round(PAINT_BRIDGE * PPM))
    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    floods, before, after = [], [], []
    under, later = np.zeros(lab.shape, bool), design.copy()
    first = np.full(lab.shape, BG, np.int32)         # the colour of the first fill laid at each point
    for i, (c, m) in enumerate(passes):
        later = later & ~m
        if i < len(bases):
            m = m | gmask[i]
        gaps = (cv2.morphologyEx(np.pad(m.astype(np.uint8), r), cv2.MORPH_CLOSE, kb)[r:-r, r:-r] > 0) & later & ~under
        if i < len(bases):                           # a base goes first whatever its shade, so it runs on only under colours near it in lightness
            gaps &= ~paint_far(lab, plab, c)
        before.append(under)
        after.append(later)
        floods.append(m | gaps)
        first[floods[-1] & ~under] = c
        under = under | floods[-1]
    sequence, seq_ci, pos, log = [], [], None, []
    left = dict(pieces=0, beneath=0, beside=0, mm2=0.0, hairs=0)     # what is not stitched as a piece of its own, for the worksheet
    thin = dict(lines=[], fine=[])                   # threads with line work under PAINT_THIN that is not a hair of fur, for the worksheet
    r = int(round(PAINT_TEXTURE_R * PPM))            # fur: in or beside a tone field (texture is measured in a window of this radius)
    fur = cv2.dilate(np.any(fields, axis=0).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0 if fields else under & False
    for rank, (c, _) in enumerate(passes):
        name = thread = names[c]
        angle = FILL_ANGLES[rank % len(FILL_ANGLES)]
        # 2. the pieces of this pass: solid parts are fills, long even stretches are lines.
        # A base is two things: the open ground under its tone field, then its own shapes on it.
        is_base = rank < len(bases)
        grounds, comps = [], []
        cc, m = ndi.label(passes[rank][1] if is_base else floods[rank], structure=np.ones((3, 3)))
        for k, sl in enumerate(ndi.find_objects(cc), 1):
            sl = padded(sl, lab.shape)
            piece = cc[sl] == k
            if piece.sum() < 0.25 * PPM ** 2:
                continue
            for x in paint_split(piece, sl, lab.shape):
                if x["stroke"] and x["med"] < MIN_SATIN and x["length"] < PAINT_LINE_MIN:
                    left["hairs"] += 1
                    continue                         # a hair too short to be worth a run
                comps.append(x)
                if x["stroke"] and x["med"] < PAINT_THIN and not (any(c in r_ for r_ in ramps) and fur[x["sl"]][x["m"]].mean() >= 0.5):
                    kind = thin["lines" if x["length"] >= PAINT_THIN_LONG else "fine"]
                    if thread not in kind:
                        kind.append(thread)
        if is_base:
            cc, m = ndi.label(floods[rank], structure=np.ones((3, 3)))
            for k, sl in enumerate(ndi.find_objects(cc), 1):
                sl = padded(sl, lab.shape)
                piece = cc[sl] == k
                if piece.sum() >= 0.25 * PPM ** 2:
                    grounds.append(dict(m=piece, sl=sl, dt=None, stroke=False, ground=True, area=piece.sum() / PPM ** 2,
                                        med=99.0, p10=99.0, p90=99.0, length=0.0))
        # 3. stitches. A shape reaches under later colours only where no earlier fill lies beneath
        # (there the base already keeps the fabric from showing, and a second lap would pile up),
        # and only to the middle of what lies on it (a fill must not come out on the far side of a thin line).
        h2 = (slice(None, None, 2), slice(None, None, 2))
        d1 = ndi.distance_transform_edt(~floods[rank][h2])
        d2 = ndi.distance_transform_edt((floods[rank] | after[rank])[h2])
        mid = np.repeat(np.repeat(d1 <= d2 + 0.05 * PPM, 2, axis=0), 2, axis=1)[:lab.shape[0], :lab.shape[1]]
        mid = np.pad(mid, ((0, lab.shape[0] - mid.shape[0]), (0, lab.shape[1] - mid.shape[1])))
        lap = after[rank] & ~before[rank] & mid
        # a base's own shapes lie on its ground like every other shade of the ramp: no lap there either
        # (measured on muuu: with that lap 7.9 % of the design holds over 16 mm of thread per mm2, without it 7.3 %)
        items, owners = paint_stitch(comps, lap & ~floods[rank] if is_base else lap, floods[rank] if is_base else before[rank], fab, angle, ~design)
        # 4. order and join
        cls = np.zeros(lab.shape, np.uint8)
        for r_, f in zip(ramps, fields):
            if c in r_:
                cls[f] = 3                           # the tone field of the thread's own ramp
        cls[floods[rank]] = 2
        for f in floods[rank + 1:]:
            cls[f] = 1
        lk = PaintLinker(cls, tuple(int(v) for v in pal[c]))
        under_blocks = []
        if grounds:                                  # the ground first, whole; its own shapes follow from where it ends
            g_items, _ = paint_stitch(grounds, lap, before[rank], fab, angle, ~design)
            under_blocks, _, pos = paint_join(g_items, pos, lk)
        blocks, made, _ = paint_join(items, pos, lk)
        # 5. is every trim worth it? A block that could not be joined to anything is not stitched in
        # this pass when it is a speck (under PAINT_MIN_BLOCK stitches) or its pieces are under
        # PAINT_TRIM_WORTH all told, and something can stand for it: the earlier fill it lies on
        # (any fill for a speck, a near shade for a small piece), or else a later pass of a near
        # shade that touches it and takes it over (finer detail is merged into its surroundings).
        kept, dropped = [], 0
        left["pieces"] += len(items)
        for b, ids in zip(blocks, made):
            mm2 = sum(owners[i]["area"] for i in ids)
            small = mm2 < PAINT_TRIM_WORTH
            speck = len(b) < PAINT_MIN_BLOCK
            if (small or speck) and len(blocks) > 1:
                under_it = np.concatenate([first[owners[i]["sl"]][owners[i]["m"]] for i in ids])
                on_fill = (under_it >= 0) & (under_it != c)
                near = on_fill.copy()
                near[on_fill] = dE[c, under_it[on_fill]] <= PAINT_NEAR_TONE
                if (speck and on_fill.mean() > PAINT_ON_FILL) or (small and near.mean() > PAINT_ON_FILL):
                    dropped += 1
                    left["beneath"] += len(ids)
                    left["mm2"] += mm2
                    continue
                # not on a fill: hand it to a later pass of a near shade that touches it, which then
                # stitches it as part of its own piece (no trim, no gap)
                heir = None
                for j in range(rank + 1, len(passes)):
                    if dE[c, passes[j][0]] <= PAINT_NEAR_TONE and all(
                            (floods[j][owners[i]["sl"]] & ndi.binary_dilation(owners[i]["m"], iterations=2)).any() for i in ids):
                        heir = j
                        break
                if heir is not None:
                    for i in ids:
                        floods[heir][owners[i]["sl"]] |= owners[i]["m"]
                    dropped += 1
                    left["beside"] += len(ids)
                    left["mm2"] += mm2
                    continue
            kept.append(b)
        if under_blocks and kept:                    # from the ground straight on to the first shape, if a run can
            link = lk.route(under_blocks[-1][-1], kept[0][0])
            if link is not None:
                kept[0] = under_blocks.pop() + link[:-1] + kept[0]
        blocks = [split_long(b) for b in (clean_block(b) for b in under_blocks + kept) if len(b) > 1]
        if blocks:
            pos = blocks[-1][-1]
        log.append(dict(colour=name, rgb=[int(v) for v in pal[c]], base=bool(rank < len(bases)), pieces=len(items),
                        blocks=len(blocks), left_out=dropped, fill_mm2=round(float(floods[rank].sum()) / PPM ** 2, 1)))
        if DEBUG:
            print("  paint %-10s %-16s %s pieces %4d blocks %4d left out %3d" % (
                name, tuple(int(v) for v in pal[c]), "BASE" if rank < len(bases) else "    ", len(items), len(blocks), dropped), file=sys.stderr)
        if blocks:
            sequence.append((tuple(int(v) for v in pal[c]), name, blocks))
            seq_ci.append(c)
    DECISIONS.clear()
    DECISIONS.append(dict(kind="paint", flat_share=round(seen["flat"], 3), palette_fit=round(seen["fit"], 3), contrast_kept=round(seen["kept"], 3),
                          marginal=seen["marginal"], texture_mm2=round(float((design & texture).sum()) / PPM ** 2, 1),
                          soft_edges_merged_mm2=round(strays, 1)))
    for r_ in ramps:                                 # a ramp without a base has no texture of its own that a middle shade may lie under
        b_ = [(b, g) for b, g in zip(bases, gmask) if b in r_]
        DECISIONS.append(dict(kind="paint ramp", shades=[names[i] for i in r_], rgb=[[int(v) for v in pal[i]] for i in r_],
                              base=names[b_[0][0]] if b_ else None, base_rgb=[int(v) for v in pal[b_[0][0]]] if b_ else None,
                              ground_mm2=round(float(b_[0][1].sum()) / PPM ** 2, 1) if b_ else 0.0))
        if DEBUG:
            print("  ramp: %s  base %s" % ([tuple(int(v) for v in pal[i]) for i in r_], DECISIONS[-1]["base_rgb"]), file=sys.stderr)
    DECISIONS.extend(dict(kind="paint pass", **row) for row in log)
    DECISIONS.append(dict(kind="paint left out", **{k: round(v, 1) if k == "mm2" else v for k, v in left.items()}))
    threads = len({s_[0] for s_ in sequence})
    notes.append("Painted artwork: treated as painted, not as a flat logo, because all three measures of the artwork are low: flat "
                 "pixels %.0f %% (limit %.0f), pixels the flat palette explains %.0f %% (limit %.0f), contrast kept under a blur %.0f %% "
                 "(limit %.0f)%s. Stitched as tonal layers in %d thread colours and %d passes. %s Not yet sewn." % (
                     100 * seen["flat"], 100 * PAINT_FLAT_MAX, 100 * seen["fit"], 100 * PAINT_FIT_MAX, 100 * seen["kept"], 100 * PAINT_KEPT_MAX,
                     "; MARGINAL - one measure is within %.0f points of its limit, review" % (100 * PAINT_BAND) if seen["marginal"] else "",
                     threads, len(sequence),
                     "An open ground of %s lies under the texture (fur)." % ", ".join(names[b] for b in bases)
                     if bases else "No ground is laid under any of it."))
    if threads < PAINT_RAMP_MIN:                     # an order just over PAINT_MIN_DESIGN: stitched, but it is no longer the picture
        warnings.add("Only %d thread colour%s left of the painted artwork at this size: its shading cannot be shown. "
                     "Check the ordered size (sizes are in millimetres)." % (threads, "s are" if threads != 1 else " is"))
    # the flat path's two warnings about thin detail, once each, with the threads they concern
    if thin["lines"]:
        warnings.add("Lines under %.1f mm wide in the artwork are stitched as run stitch or at the %.1f mm minimum (%s)."
                     % (PAINT_THIN, PAINT_SATIN_MIN, ", ".join(thin["lines"])))
    if thin["fine"]:
        warnings.add("Fine detail or lettering under %.1f mm wide is stitched as run stitch or at the %.1f mm minimum (%s). "
                     "Use fine thread (60 wt) and a small needle, and check legibility." % (PAINT_THIN, PAINT_SATIN_MIN, ", ".join(thin["fine"])))
    notes.append("Small pieces: %d of %d pieces were not worth a trim of their own (%.0f mm2 in all): %d are left to the fill they lie "
                 "on and %d are stitched in a neighbouring near shade. %d hairs under %.0f mm long were not stitched." % (
                     left["beneath"] + left["beside"], left["pieces"], left["mm2"], left["beneath"], left["beside"], left["hairs"], PAINT_LINE_MIN))
    return sequence, seq_ci


def paint_threads(pal, tc, warnings, notes):
    """The customer's thread list on a painted job: which thread (number in tc) each colour of the artwork is
    stitched in. It is the nearest one in Lab, the distance the painted path measures colour in (by the flat
    path's RGB distance the charcoal of muuu goes to a mid green before it goes to black). The worksheet says
    how the list was used, and names the colours that have no near thread in it (PAINT_NEAR_TONE): those come
    out in a visibly different colour."""
    d = np.linalg.norm(paint_lab(pal)[:, None] - paint_lab(tc)[None], axis=2)
    remap = [int(j) for j in d.argmin(axis=1)]
    off = ["#%02x%02x%02x as #%02x%02x%02x" % (tuple(pal[i]) + tuple(tc[j])) for i, j in enumerate(remap) if d[i, j] > PAINT_NEAR_TONE]
    notes.append("Thread list: the artwork's %d colours are stitched in %d of the %d threads given." % (len(pal), len(set(remap)), len(tc)))
    if off:
        warnings.add("Thread list: %d of the artwork's %d colours have no near thread in the list and are stitched in a visibly "
                     "different one (%s). Add threads for them, or review the result." % (len(off), len(pal), ", ".join(off)))
    return remap
# ================================================================= end of painted artwork


def finish(image, out, vector, is_vector, sequence, seq_ci, pal, target, machine, software, fabric, placement, fab,
           notes, warnings, limit=None):
    """The output step of digitize(), the same for flat and painted artwork: the stitch plan, the machine
    files, the preview, the match report and the worksheet. limit (painted artwork only): the stitch count
    above which the worksheet carries a warning."""
    centre = (target.shape[1] / PPM / 2, target.shape[0] / PPM / 2)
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
    if limit and cmds.count(pe.STITCH) > limit:
        warnings.add("%d stitches: more than the %d one design should stay under. It runs long and stitches up dense; "
                     "a smaller size or a simpler artwork brings it down." % (cmds.count(pe.STITCH), limit))
    ext = pat.bounds()
    per_colour = [dict(order=i + 1, name=name, hex="#%02x%02x%02x" % tuple(rgbc), stitches=sum(len(b) + 6 for b in blocks))
                  for i, (rgbc, name, blocks) in enumerate(sequence)]
    sheet = dict(source=str(image), placement=placement, fabric=fabric, machine=machine, software=software,
                 files=files, width_mm=round((ext[2] - ext[0]) / 10, 1), height_mm=round((ext[3] - ext[1]) / 10, 1),
                 stitches=cmds.count(pe.STITCH), colour_changes=cmds.count(pe.COLOR_CHANGE),
                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match,
                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings), decisions=list(DECISIONS))
    Path(str(out) + "_worksheet.json").write_text(json.dumps(sheet, indent=2))
    return sheet


def digitize(image, out, width_mm=None, height_mm=None, machine=None, software=None, fabric=None,
             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True, ground=None):
    is_vector = str(image).lower().endswith(".svg")
    if not is_vector and not width_mm and not height_mm:
        raise SystemExit("Give --width-mm and/or --height-mm")
    fabric = fabric or PLACEMENT_FABRIC.get((placement or "").lower(), "twill")
    fab = dict(FABRICS[fabric])
    fab["pull"] *= PULL_CAP_SCALE                # cap of the pull function, calibrated on the hand file (provisional)
    fab["bold"] = bold                           # house style: bolder outlines and satin edges, added outside the cap
    warnings, notes = set(), []
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    paint = None                                 # painted artwork: set in stage 1 when the artwork is painted, not flat

    # stage 1: image -> vector master (skipped when the client already sent a vector)
    vector = Path(image)
    if not is_vector:
        if min(Image.open(image).size) < 400:
            warnings.add("Source image is small - edges may trace roughly; a larger image is recommended.")
        rgb, alpha = load_image(image)
        pm = paint_measure(rgb, alpha)               # painted artwork: recognised from the artwork alone; a flat logo goes on exactly as before
        if pm["painted"]:
            lab0, pal0, drawn = paint_colours(image, width_mm, height_mm)
            paint = dict(pm, drawn=drawn)                # the drawing as drawn: the stitch plan measures texture on it
            lab0 = paint_simplify(lab0, pal0, drawn, paint)
        else:
            lab0, pal0 = separate_colours(rgb, alpha)
        vector = Path(str(out) + "_vector.svg")
        vectorize(lab0, pal0, vector, width_mm, height_mm)
    # stage 2: vector -> stitches
    lab, pal, (w_mm, h_mm) = read_svg(vector, width_mm, height_mm, warnings)
    if thread_colours:                           # snap detected colours to the client's thread list
        tc = [tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for h in thread_colours]
        remap = [min(range(len(tc)), key=lambda j: sum((a - b) ** 2 for a, b in zip(tc[j], c))) for c in pal]
        if paint:                                # painted artwork: nearest thread in Lab, and the worksheet says how the list was used
            remap = paint_threads(pal, tc, warnings, notes)
        new = np.full_like(lab, BG)
        for i, j in enumerate(remap):
            new[lab == i] = j
        lab, pal = new, tc
    target = lab.copy()                          # the artwork exactly as drawn, for the match report
    if paint:                                    # painted artwork has its own stitch plan
        if text:                                 # re-setting tiny lettering needs the flat path's letter pieces: not passed on, and said so
            warnings.add("The wording for tiny text was not used: lettering is not re-set on painted artwork. "
                         "All lettering is stitched as drawn.")
        sequence, seq_ci = paint_plan(lab, pal, fab, warnings, notes, paint)
        if not sequence:                         # a painted order ends like a flat one, with the engine's own refusal
            raise SystemExit(TOO_SMALL % (w_mm, h_mm))
        return finish(image, out, vector, is_vector, sequence, seq_ci, pal, target, machine, software, fabric, placement, fab,
                      notes, warnings, PAINT_STITCH_WARN)
    lab = clean_tails(lab, len(pal), pal)

    ground_of, fill_colour, hosts_mask = {}, set(), [None]    # ground label -> its record from find_grounds
    thr = lambda ci: ground_of[ci]["colour"] if ci in ground_of else ci      # the thread a label is stitched in

    def analyse_all(fillable=None):
        out = {}
        for ci in range(len(pal)):
            if ci in ground_of:                      # a ground: each connected part of the panel is one fill
                pl, npn = ndi.label(ground_of[ci]["panel"])
                out[ci] = []
                for k, sl in enumerate(ndi.find_objects(pl), 1):
                    sl = padded(sl, lab.shape)
                    m = pl[sl] == k
                    out[ci].append(dict(m=m, sl=sl, dt=None, stroke=False, ground=True, area=m.sum() / PPM ** 2,
                                        med=99.0, p10=99.0, p90=99.0, length=0.0))
            elif (lab == ci).any():
                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour)
                if c:
                    out[ci] = c
        return out

    too_small = TOO_SMALL % (w_mm, h_mm)
    comps = analyse_all()
    if not comps:
        raise SystemExit(too_small)
    if text:
        if reset_text(lab, comps, text):
            comps = analyse_all()
        else:
            text = None
            warnings.add("The wording for tiny text was not used: no group of letters under 6 mm tall was found. "
                         "Normal lettering is stitched as drawn.")
    total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
    outline = {ci: sum(x["area"] for x in c if x["stroke"]) > 0.5 * total[ci] for ci, c in comps.items()}
    lum = luminance
    design = lab != BG
    DECISIONS.clear()
    if (GROUND if ground is None else ground):
        top = max(total, key=total.get)              # the colour that will be the base layer, if any
        base_c = top if (base_fill and not outline[top] and lum(pal[top]) > 40
                         and total[top] >= 0.40 * design.sum() / PPM ** 2) else None
        grounds, glog = find_grounds(lab, pal, comps, base_c)
        DECISIONS.extend(glog)
        if grounds:
            pal = list(pal)
            fill_colour = {ci for ci in comps if not outline[ci]}
            hosts_mask[0] = np.zeros(lab.shape, bool)
            for G in grounds:
                g = len(pal)
                pal.append(tuple(pal[G["colour"]]))
                ground_of[g] = G
                lab[G["panel"] & (lab == G["colour"])] = g
                hosts_mask[0] |= G["hosts"]
                notes.append("Ground: %s is laid as one fill under the panel of %d lighter shapes (%.0f mm2); they are "
                             "stitched on top of it. Carry ratio %.2f against a limit of %.2f%s. Not yet sewn: check "
                             "show-through of the light thread." % (colour_name(pal[g]), G["row"]["shapes_on_it"],
                             G["row"]["panel_mm2"], G["row"]["ratio"], GROUND_CARRY,
                             " (MARGINAL - review)" if G["row"]["marginal"] else ""))
            comps = analyse_all()
            total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
            outline = {ci: (ci not in ground_of) and sum(x["area"] for x in c if x["stroke"]) > 0.5 * total[ci]
                       for ci, c in comps.items()}

    ground_threads = {G["colour"] for G in ground_of.values()}
    is_key = lambda x: bool(x["stroke"] and x.get("on_ground") and x["med"] < 0.9)      # a keyline on a ground

    def build_passes(comps):
        """Stitch order. 1: solid areas, lightest thread first, so a dark thread never lies under a
        light one. 2: line work (keylines, outlines, lettering), smallest first, so the main
        outline goes on last. 3: a border that runs round the outside of the design. A colour
        that is mostly line work keeps its small solid details with its lines, in one pass."""
        solids, lines, borders = [], [], []
        for ci, c in comps.items():
            for x in c:
                if x["stroke"] and "outer" not in x:
                    ring = ndi.binary_dilation(x["m"], iterations=3) & ~x["m"]
                    x["outer"] = bool(x["length"] >= 20 and (lab[x["sl"]][ring] == BG).mean() >= 0.35)
            shapes = [x for x in c if not x["stroke"]]
            strokes = [x for x in c if x["stroke"]]
            if outline[ci]:                          # a line colour: its small solid details ride with its lines
                details = [x for x in shapes if x["area"] < 60]
                big = [x for x in shapes if x["area"] >= 60]
                if ci in ground_threads:             # the ground's thread: whatever is not ground goes on last, in one pass
                    details, big = shapes, []
                own = details + [x for x in strokes if not x["outer"]]
            else:                                    # a fill colour: only long thin lines (keylines) go on later,
                own = [x for x in strokes if x["length"] >= 20 and x["med"] < 1.2 and not x["outer"]]
                if sum(x["area"] for x in own) < FOLD_SHARE * total[ci]:     # and only if they are worth a pass
                    own = []
                keep = {id(x) for x in own}
                big = shapes + [x for x in strokes if id(x) not in keep and not x["outer"]]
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
        keyp = []
        if ground_of:
            # lettering on a ground is stitched as one group, after the other solid areas (background
            # first, lettering late, as a digitizer orders it): the ground, then the keyline that is
            # laid under the letters' edges, then the letters
            on = lambda p: any(x.get("on_ground") for x in p[1])
            gnd = [p for p in solids if p[0] in ground_of]
            lets = [p for p in solids if p[0] not in ground_of and on(p)]
            rest = [p for p in solids if p[0] not in ground_of and not on(p)]
            if KEY_BAND and lets:
                keyp = [p for p in lines if any(is_key(x) for x in p[1])]
                lines = [p for p in lines if not any(is_key(x) for x in p[1])]
                for k, (ci, c) in enumerate(keyp):   # the keyline's thread is threaded once: its solid shapes ride with it
                    same = [p for p in rest if p[0] == ci]
                    if same:
                        rest.remove(same[0])
                        keyp[k] = (ci, same[0][1] + c)
            solids = rest + gnd + keyp + lets
        # line work, smallest first; the ground's own thread last of all (the thin dark outline network)
        seq = solids + sorted(lines, key=lambda p: (p[0] in ground_threads, area(p))) + sorted(borders, key=area)
        merged = []
        for ci, c in seq:                            # the same thread twice in a row is one pass
            if merged and thr(merged[-1][0]) == thr(ci) and (merged[-1][0] in ground_of) == (ci in ground_of):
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
    if not passes:
        raise SystemExit(too_small)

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

    # fill angle by position in the order WITHOUT the grounds, so a ground does not shift every other colour
    rank, k = {}, 0
    for n, (ci, _) in enumerate(passes):
        if ci not in ground_of:
            rank[n] = k
            k += 1
    ctx = None
    if ground_of:
        on_top = [FILL_ANGLES[rank[n] % len(FILL_ANGLES)] for n, (ci, c) in enumerate(passes) if any(x.get("whole") for x in c)]
        ctx = dict(letters=paste(lab.shape, [x for _, c in passes for x in c if x.get("whole")]),
                   dark=np.isin(lab, list(ground_of) + [G["colour"] for G in ground_of.values()]),
                   keys=paste(lab.shape, [x for _, c in passes for x in c if x["stroke"] and x.get("on_ground") and x["med"] < 0.9]),
                   ground_angle=(on_top[0] if on_top else 0) + 90)
        assert LETTER_ANGLE_MIN <= 90
    if ctx is not None and KEY_BAND:
        letters_c = [x for _, c in passes for x in c if x.get("whole")]
        first_letter = min([n for n, (_, c) in enumerate(passes) if any(x.get("whole") for x in c)], default=None)
        for n, (ci, c) in enumerate(passes):
            if first_letter is None or n > first_letter or not any(is_key(x) for x in c):
                continue                             # only a keyline that is stitched before the letters
            K = lab == ci
            foot, bands = np.zeros(lab.shape, bool), []
            for L in letters_c:
                blocks, fm, big = key_bands(L, K, K | ctx["dark"], fab, lab.shape, fab["spacing"] / LIGHT_ON_DARK)
                if blocks:
                    bands.append(dict(m=fm, sl=big, dt=None, stroke=True, band=True, blocks=blocks, on_ground=True, outer=False,
                                      area=fm.sum() / PPM ** 2, med=1.0, p10=1.0, p90=1.0, length=99.0))
                    foot[big] |= fm
            if not bands:
                continue
            taken, rest = ndi.binary_dilation(foot, iterations=int(0.2 * PPM)), []
            for x in c:                              # what is left of the keyline away from the letters is stitched as before
                if not is_key(x):
                    rest.append(x)
                    continue
                lbl, _ = ndi.label(x["m"] & ~taken[x["sl"]], structure=np.ones((3, 3)))
                for j, s2 in enumerate(ndi.find_objects(lbl), 1):
                    piece = lbl[s2] == j
                    if piece.sum() < 0.5 * PPM ** 2:
                        continue
                    pm, fs = recrop(piece, s2, x["sl"], lab.shape)
                    y = measure(pm)
                    if y and y["length"] >= 1.5 and y["p90"] >= 0.25:
                        y.update(sl=fs, stroke=True, on_ground=True, outer=False)
                        rest.append(y)
            passes[n] = (ci, bands + rest)
            notes.append("Keyline: %s round the lettering is one satin band laid under each letter's edge and stitched "
                         "before the letters (%d letters)." % (colour_name(pal[ci]), len(bands)))
        pmask = [paste(lab.shape, c) for _, c in passes]
    sequence, seq_ci, pos = [], [], None
    for n, (ci, pcomps) in enumerate(passes):
        later, cover = np.zeros(lab.shape, bool), np.zeros(lab.shape, bool)
        for (cj, _), mk in zip(passes[n + 1:], pmask[n + 1:]):
            later |= mk
            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= mk
        name = colour_name(pal[ci])
        angle = ctx["ground_angle"] if ci in ground_of else FILL_ANGLES[rank[n] % len(FILL_ANGLES)]
        if ctx is not None and ci not in ground_of:
            if abs((angle - ctx["ground_angle"] + 90) % 180 - 90) < LETTER_ANGLE_MIN:
                angle = ctx["ground_angle"] + LETTER_ANGLE_MIN      # rows parallel to the ground sink into it
        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx)
        blocks, pos = order_items(items, pos)
        own = pmask[n]
        if ctx is not None and any(x.get("whole") for x in pcomps):
            # letters on a ground: a travel run would lie on top of a finished letter or across the
            # ground, in plain view. Only the ground's own thread stitched later may hide one.
            own = own & ~ctx["letters"]
            cover = cover & ctx["dark"]
        blocks = link_blocks([b for b in blocks if len(b) > 1], own, cover)
        if not blocks:
            continue
        blocks = [split_long(c) for c in (clean_block(b) for b in blocks) if len(c) > 1]   # no one-point blocks, no stitch over SPLIT_LEN
        if not blocks:
            continue
        sequence.append((pal[ci], name, blocks))
        seq_ci.append(thr(ci))
        if DEBUG:
            print("  %-11s pieces %3d -> blocks %3d" % (name, len(items), len(blocks)), file=sys.stderr)

    if not sequence:
        raise SystemExit(too_small)
    if ctx is not None and ctx.get("letter_count"):
        flat = ctx.get("letter_flat", 0)
        notes.append("Lettering: %d of %d letters on the ground are stitched as satin columns that turn with the strokes%s. "
                     "Not yet sewn: check the joins and tips." % (ctx["letter_count"] - flat, ctx["letter_count"],
                     "; %d that the columns could not cover cleanly stay a flat fill (review these)" % flat if flat else ""))
    return finish(image, out, vector, is_vector, sequence, seq_ci, pal, target, machine, software, fabric, placement, fab,
                  notes, warnings)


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
