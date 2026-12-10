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
SMALL_SCALE = 4     # small lettering (fine pieces under LEGIBLE_MM across) is drawn again from the artwork at this many times the working resolution
SMALL_RUN = 0.7     # mm, longest stitch along a small letter
SMALL_RUN_MIN = 0.45  # mm, shortest: a letter is sewn in about a sixth of its height per stitch, never shorter than this
SMALL_CORNER = 35.0 # degrees: where a centre line turns more than this over SMALL_CORNER_R, a needle point sits on the corner
SMALL_CORNER_R = 0.15  # mm
SMALL_SERIF = 0.3   # mm: an end twig shorter than this plus half the stroke at its junction is a serif or a corner spur
SMALL_SPECK = 0.04  # mm2, a piece of a small letter smaller than this is a speck of the trace, not stitched
SMALL_EVEN = 0.45   # a letter's strokes are even: the thin end of its stroke widths (10th percentile along the centre
                    # line) is at least this share of the typical width. Measured: letters 0.5-1.0 (FQS tagline 0.6-1.0,
                    # the frog's ATM 0.5-0.75, WESTSHORE 0.9); fur tufts and spikes, which taper to a point, 0.1-0.4
SMALL_SATIN = 0.55  # mm: a small letter whose strokes are at least this wide is sewn as narrow satin along its clean
                    # centre line; thinner strokes (the frog's ATM at 40 mm: 0.38-0.45) as a double run. Measured: FQS
                    # tagline at 75 mm 0.56-0.75 and the frog's ATM at 62 mm 0.59-0.69, both legible as satin
LEGIBLE_MM = 4.0    # mm, the usual smallest letter height that embroidery sews legibly (general practice for 40 wt thread)
MIN_OUTLINE = 1.1   # mm, outlines and borders are never stitched narrower than this
FILL_STITCH = 4.0   # mm
UNDERLAY_SPACING, UNDERLAY_STITCH = 1.9, 3.5
EDGE_RUN_MIN = 2.0      # mm2: every fill this big or bigger starts with a run just inside its outline and round its holes
EDGE_RUN_INSET = 0.5    # mm inside the drawn edge (the top stitches and their pull compensation cover it)
EDGE_RUN_STITCH = 2.0   # mm, so the run follows the curves of a small shape
EDGE_WALK_MIN = 2.0     # mm: a satin column this wide or wider gets an edge walk along both sides before its zig-zag
                        # (narrower columns have no room for two runs: they start with a run along their centre)
EDGE_WALK_INSET = 0.4   # mm inside each edge of the column
OUTLINE_SCALE = 4       # an element's outline is read from the artwork drawn at this many times the working grid (1/64 mm)
OUTLINE_TOL = 0.3       # mm: an outline is accurate where the stitched edge lies within this of it (the match report's tolerance)
OUTLINE_STEP = 0.1      # mm between the points an outline is checked at
SATIN_KINDS = ("satin column", "letter", "keyline")   # elements whose top stitches are satin (pull-compensated)
SATIN_SEW_MIN = 0.6     # mm: shorter stitches in a satin element are turns and moves, not stitches across the column
STAGES = ("outline", "underlay", "top", "travel")      # what each needle point of an element is for
PENDING, TAGS, ELEMENTS, EL_OPEN = {}, {}, [], [None, 0, None]   # the process record of the current digitize() call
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
SLIVER_MM2 = 1.0          # a piece under this size and narrower than the thread is nothing a needle can draw: left out
NO_TRIM = 1.5             # mm: a move shorter than this is one stitch, not a trim
TIP_FLOOR = 0.5           # mm: where a line runs out to a point the satin follows it down to this width, not to MIN_OUTLINE
TIP_MIN = 1.5             # mm: a taper shorter than this is a rounded end and is stitched as before
TIP_GROW = 0.04           # mm of half-width a taper gains over TIP_MIN of its length; less is an even line
ACROSS_MIN = 3.0          # a fill at least this many times longer than wide is stitched across its narrow side ...
ACROSS_WIDE = 12.0        # mm: ... when its mean width is no more than this; wider fills keep the colour's angle
ACROSS_EDGE = 0.5         # ... and at least this share of its outline runs along its length: one column, not a group
HUG_SHARE = 0.6           # a split-off leftover that touches the solid over more than this share of its own length is the solid's edge, not a line
STUB_ASPECT = 4.0         # a split-off leftover is a line only if its area is at least this many times its widest point squared (lettering lens)
FOLD_SHARE = 0.05         # long thin lines of a fill colour get their own later pass only if they hold this share of the colour (plan, layers step B)
SPLIT_LEN = 6.8     # mm, longest stitch left whole: 7 mm keeps the satin look (Wilcom); 6.8 because DST rounds every needle point to 0.1 mm
SPLIT_AT = (0.38, 0.50, 0.62)   # where a split stitch is pierced, as a share of its length from one fixed side of the column, cycled stitch by stitch (brick pattern; 0.12 apart = twice the 6 % "lined up" limit)
SPLIT_SAME_COLUMN = 0.5     # |cosine| between two split stitches above which they belong to one column (60 degrees; neighbours in a satin differ by a few degrees)
BAND_SATIN = True         # a free shape that is one long column (a swoosh, a tail, a ribbon) is a turning satin, as a digitizer stitches it
BAND_MAX = 7.0            # mm: the widest stroke (90th percentile along its centre line) such a shape may have; wider is a fill
BAND_LONG = 3.0           # each of its columns is at least this many times as long as it is wide: a blob, a wedge or an ear has nothing to turn with
BAND_CHAINS = 3           # at most this many columns; a shape of many arms stays a fill
BAND_MISS = 0.05          # share of the shape the columns may leave bare before it stays a fill
BAND_TURN = 0.7           # the stitch direction turns at most this share of the rate at which the stitches would pivot on the inside edge
BAND_CUT = 0.15           # share of the shape's outline that may be a cut inside its own colour: a band's edges are edges of the artwork
BAND_SPLIT = 0.05         # share of the satin stitches that may be longer than SPLIT_LEN (a few in a tight bend); more and the shape is too wide for satin
BAND_LAST = {}            # what the last shape tried as a band measured, and why it was refused (for BAND_LOG)
BAND_LOG = None           # set to a list to collect every shape tried as a band and what became of it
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


ALPHA_FRINGE_PX = 3     # source pixels: on a transparent picture, opaque pixels of the hidden background colour this close
                        # to the clear background are its anti-aliased edge; anything wider (a logo's white border, a snow
                        # cap) is ink. The wolf's white border is about 70 px wide, anti-aliasing 1-2 px.
FRINGE_DE = 30.0        # CIE Lab units: a colour that only forms thin bands is merged into a colour this close to it ...
FRINGE_BLEND = 20.0     # ... or into one of two colours it lies between (within this RGB distance of the line joining
                        # them): an anti-aliased edge. A distinct colour in thin bands (the wolf's green stripe, 53 Lab from
                        # the nearest navy) is a colour of its own.
PAGE_FRINGE = True      # the soft edge of a shape against the page is painted in the shape's colour, whatever ink its blend resembles
PAGE_FRINGE_SOLID = 0.05   # such a strip has at most this share of solid (flat) pixels; a real border has a solid middle
PAGE_FRINGE_THICK = 4.0    # px: its deepest point lies no further than this from its own edge (a strip up to about 8 px wide; the duck's are 2 to 6)
PAGE_FRINGE_RING = 0.25    # of what surrounds it, at least this share is page and at least this share is the one ink it is the edge of
EDGE_INK = [None]       # the last separate_colours(): its colour map with every soft-edge strip in the colour of the shape it is the edge of (None: no such strip)
NEAR_THREAD_DE = 12.0   # CIE Lab units: two thread colours closer than this are one thread. Set on the tiger, whose white
                        # page (253,251,248) survived as a second white 8.5 Lab from the cream (244,238,221) and cost 127
                        # trims; checked on 16 designs and the 12 flat-guard cases (diag/h2h/verify, checker vstudio).
TEXTURE_BLUR = 0.003    # of the picture's longer side: the window that smooths cloth weave and thread texture away on a
                        # photographed or mock-up artwork (9 px on a 2,750 px picture, 0.1 mm at 30 mm wide)
TEXTURE_MIN_DE = 18.0   # CIE Lab units: on such artwork the design stands at least this far from the cloth colour
TEXTURE_SHADE = 20.0    # ... and two of its colours closer than this, lightness counted at TEXTURE_L, are light and
TEXTURE_L = 0.5         # shadow on one thread (gold 208,169,108 and its shade 187,148,92), not two threads
TEXTURED = [False]      # the last separate_colours() call read its design this way (digitize() puts it on the worksheet)


def fringe_of(pal, k, j):
    """Can thin colour k be an edge of colour j: a near shade of it, or a blend of it and some third colour?"""
    if np.linalg.norm(lab_of(pal[k]) - lab_of(pal[j])) < FRINGE_DE:
        return True
    a, c = np.asarray(pal[j], float), np.asarray(pal[k], float)
    for i in range(len(pal)):
        if i in (k, j):
            continue
        b = np.asarray(pal[i], float)
        ab = b - a
        t = float(np.dot(c - a, ab) / max(np.dot(ab, ab), 1e-9))
        if 0.1 < t < 0.9 and np.linalg.norm(a + t * ab - c) < FRINGE_BLEND:
            return True
    return False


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
        for j in sorted(others, key=lambda i: np.linalg.norm(pal[k] - pal[i])):   # nearest first
            if np.linalg.norm(pal[k] - pal[j]) >= max_dist:
                break
            if fringe_of(pal, k, j):
                remap[k] = j
                break
    for k in range(len(pal)):                       # a shade merged into a shade that was itself merged
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and count[k] > 0]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    return lut[lab], pal[keep]


def lab_of(c):
    """One RGB colour as CIE Lab (L 0-100)."""
    v = cv2.cvtColor(np.uint8([[np.clip(np.round(c), 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    return np.array([v[0] * 100.0 / 255.0, v[1] - 128.0, v[2] - 128.0])


def merge_near_colours(lab, pal, limit=NEAR_THREAD_DE):
    """Two palette colours closer than `limit` CIE Lab units are one thread: the smaller joins the larger.
    Counted on the design only (background pixels are already BG)."""
    count = [int((lab == k).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        near = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] >= count[k] and count[j] > 0
                and np.linalg.norm(lab_of(pal[k]) - lab_of(pal[j])) < limit]
        if near:
            remap[k] = max(near, key=lambda j: count[j])
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k]
    if len(keep) == len(pal):
        return lab, pal
    index = {k: i for i, k in enumerate(keep)}
    out = lab.copy()
    for k in range(len(pal)):
        out[lab == k] = index[remap[k]]
    return out, pal[keep]


def page_fringe(lab, pal, flat, page):
    """The soft edge of a shape against the page is a blend of the shape's colour and the page's. When the
    design has an ink close to that blend (a grey keyline, a black shield, a white or clear page), the edge
    pixels were read as that ink: a hairline of it all round the outside of the shape, stitched as lines of
    its own from about 70 mm. A piece of colour that lies along the page, has no solid pixel, is no thicker
    than a soft edge and whose colour is a blend of the page's and of the ink's on its other side is that
    ink's edge. Returns the colour map with those pieces in their ink's label (what flat_layers() paints them
    in), or None when there are none. page: the page's colour as the pixels were read (white for a clear one)."""
    bgm = lab == BG
    if not bgm.any() or bgm.all():
        return None
    page = np.asarray(page, float)
    eight = np.ones((3, 3), bool)
    near = ndi.binary_dilation(bgm, structure=eight)
    drop = np.zeros(lab.shape, bool)
    for k in range(len(pal)):
        m = lab == k
        if not (m & near).any():
            continue
        cc, n = ndi.label(m, structure=eight)
        idx = np.arange(1, n + 1)
        size = ndi.sum(m, cc, idx)
        ok = (ndi.sum(m & near, cc, idx) > 0) & (ndi.sum(m & flat, cc, idx) <= PAGE_FRINGE_SOLID * size)
        if not ok.any():
            continue
        ok &= ndi.maximum(ndi.distance_transform_edt(m), cc, idx) <= PAGE_FRINGE_THICK
        for i, sl in enumerate(ndi.find_objects(cc), 1):
            if not ok[i - 1]:
                continue
            sl = tuple(slice(max(0, a.start - 2), a.stop + 2) for a in sl)
            piece = cc[sl] == i
            nb = lab[sl][ndi.binary_dilation(piece, structure=eight) & ~piece]
            ink = nb[(nb != BG) & (nb != k)]
            if not ink.size or (nb == BG).sum() < PAGE_FRINGE_RING * nb.size:
                continue
            vals, cnts = np.unique(ink, return_counts=True)
            if cnts.max() < PAGE_FRINGE_RING * nb.size:
                continue
            a, c = np.asarray(pal[int(vals[cnts.argmax()])], float), np.asarray(pal[k], float)
            ab = page - a
            t = float(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9))
            if 0.03 < t < 0.97 and float(np.linalg.norm(a + t * ab - c)) < FRINGE_BLEND:
                drop[sl] |= piece
    if not drop.any() or (drop | bgm).all():
        return None
    idx = ndi.distance_transform_edt(drop | bgm, return_distances=False, return_indices=True)
    out = lab.copy()
    out[drop] = lab[idx[0], idx[1]][drop]
    return out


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
    page_rgb = (255.0, 255.0, 255.0)                # load_image() lays a clear page on white
    EDGE_INK[0] = None
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        page_rgb = tuple(float(v) for v in pal[b])
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page = np.isin(cc, edge[edge > 0])
        if bg.mean() > 0.05:
            # a transparent picture: its background is already gone, so a SOLID opaque area of the border colour
            # (white ink such as a snow cap) is ink; only thin opaque fringes of that colour stay background
            opaque = (lab == b) & (alpha >= 0.5)
            r = ALPHA_FRINGE_PX
            core = ndi.binary_erosion(opaque, iterations=r)
            if core.any():
                page &= ~(ndi.binary_dilation(core, iterations=r + 1) & opaque)
        bg |= page
    lab = lab.copy()
    lab[bg] = BG
    if not (lab != BG).any():                       # nothing but background: a photo or mock-up, not flat artwork
        tex = separate_textured(rgb, alpha)
        if tex is not None:
            TEXTURED[0] = True
            return tex
    lab, pal = merge_near_colours(lab, pal)
    if PAGE_FRINGE:                                 # the colour map stays as it is; flat_layers() only paints the strips
        EDGE_INK[0] = page_fringe(lab, pal, flat, page_rgb)
    return lab, pal


def separate_textured(rgb, alpha):
    """Photographed or mock-up artwork: a logo shown on woven cloth, with thread texture and soft shadows. Hardly any
    pixel of it is flat, so the flat-colour separation finds the cloth and nothing else. Here the texture is smoothed
    away, the cloth colour is read from the border of the picture, and the design is whatever stands clear of the cloth
    by contrast. Shades of one hue (light and shadow on thread) are one thread colour. Returns (label map, palette)
    like separate_colours(), or None when nothing stands out."""
    h, w = rgb.shape[:2]
    k = max(3, int(round(TEXTURE_BLUR * max(h, w))) | 1)
    sm = cv2.GaussianBlur(cv2.medianBlur(np.ascontiguousarray(rgb), k), (0, 0), k / 4.0)
    L = cv2.cvtColor(sm, cv2.COLOR_RGB2LAB).astype(np.float32)
    L[..., 0] *= 100.0 / 255.0
    L[..., 1:] -= 128.0
    band = max(4, int(round(0.02 * min(h, w))))
    edge = np.concatenate([L[:band].reshape(-1, 3), L[-band:].reshape(-1, 3),
                           L[:, :band].reshape(-1, 3), L[:, -band:].reshape(-1, 3)])
    ground = np.median(edge, axis=0)                 # the cloth
    dist = np.linalg.norm(L - ground, axis=2)
    spread = float(np.percentile(np.linalg.norm(edge - ground, axis=1), 99))   # how much the cloth itself varies
    otsu, _ = cv2.threshold(np.clip(dist * 2.55, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    design = (dist > max(otsu / 2.55, TEXTURE_MIN_DE, 1.5 * spread)) & (alpha >= 0.5)
    if not 2e-4 < design.mean() < 0.7:               # a speck, or most of the picture: no design on a ground
        return None
    core = cv2.erode(design.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))) > 0
    if core.sum() < 0.2 * design.sum():              # a design of hairlines has no core: read its colours everywhere
        core = design
    pal = detect_palette(sm, core)
    if not len(pal):
        pal = np.array([sm[core].mean(axis=0)])
    px = sm[core].astype(np.float32)
    count = np.bincount(np.stack([np.linalg.norm(px - c.astype(np.float32), axis=1) for c in pal], axis=1).argmin(axis=1),
                        minlength=len(pal))
    weight = np.array([TEXTURE_L, 1.0, 1.0])
    threads = []                                     # [rgb, weighted Lab, pixels], largest first
    for i in np.argsort(-count):
        c = lab_of(pal[i]) * weight
        for t in threads:
            if np.linalg.norm(t[1] - c) < TEXTURE_SHADE:
                t[0] = (t[0] * t[2] + pal[i] * count[i]) / max(1, t[2] + count[i])
                t[2] += count[i]
                break
        else:
            threads.append([np.asarray(pal[i], float), c, int(count[i])])
    lab = np.stack([np.linalg.norm(L * weight - t[1], axis=2) for t in threads], axis=2).argmin(axis=2)
    lab[~design] = BG
    return lab, np.array([t[0] for t in threads])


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


ONTOP_MAX = 6.0     # mm: a connecting run inside a fill may lie on rows already stitched for at most this length; a longer
                    # one would show across the fill, so the thread is trimmed instead (Linker.MAX_OWN_MM, between objects)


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
        step = np.r_[0.0, np.hypot(*np.diff(path, axis=0).T)] / RPPM
        if float(step[self.filled[path[:, 0], path[:, 1]] > 0].sum()) > ONTOP_MAX:
            return None                              # it would lie on finished rows, in full view: a trim instead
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


def section_points(sec, L, from_top, from_left, top=False):
    """Tatami: a forward pass along each row, then a return pass to the start of the next row. Passes share
    their end points, so there are no tiny turn stitches, and the thread lies twice per row spacing.
    Top layer (top=True): the needle offset steps a quarter stitch from pass to pass, counted by the pass's
    place in the shape and not by the sewing direction, and the return pass runs parallel to the rows, half a
    row spacing on. That gives the even twill of the hand-digitized reference instead of a pitted brick pattern
    (checked: same stitches and trims on 16 designs, diag/h2h/verify, checker vstudio)."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8
    table = (0.0, 0.25, 0.5, 0.75) if top else (0.0, 0.5, 0.25, 0.75)

    def between(a, b, n, level=None):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = table[n % 4] * L
        xs, x = [], math.ceil((lo - phase) / L) * L + phase
        while x < hi:
            xs.append(x)
            x += L
        if xb < xa:
            xs.reverse()
        if level is not None:
            return [(x, level) for x in xs]
        return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]

    pts = []
    for i, (k, y, x0, x1) in enumerate(rows):
        a, b = ((x0, y), (x1, y)) if from_left else ((x1, y), (x0, y))
        if not pts:
            pts.append(a)
        pts += between(a, b, 2 * k) + [b]
        if i + 1 < len(rows):
            k2, y2, x02, x12 = rows[i + 1]
            a2 = (x02, y2) if from_left else (x12, y2)
            n = 2 * min(k, k2) + 1 if top else 2 * k + 1     # the pass between rows k and k2
            pts += between(b, a2, n, (y + y2) / 2 if top else None) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            n = (2 * k + 1 if y > rows[i - 1][1] else 2 * k - 1) if top else 2 * k + 1
            pts += between(b, a2, n, a2[1] if top else None) + [a2]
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
        # parts that no row joins to the rest (a tip beyond a neck too thin for a stitch): the small ones first and
        # the largest last, each from where the one before ended, so the runs between them lie under rows to come
        part, parts = [-1] * n, []
        for s0 in range(n):
            if part[s0] >= 0:
                continue
            part[s0], members, stack = len(parts), [], [s0]
            while stack:
                i = stack.pop()
                members.append(i)
                for j, _ in adj[i]:
                    if part[j] < 0:
                        part[j] = len(parts)
                        stack.append(j)
            parts.append(sorted(members))
        if len(parts) > 1:
            rest = sorted(parts, key=lambda c: sum(r[3] - r[2] for i in c for r in sections[i]))
            main, out, p = rest.pop(), [], pos
            while main is not None:
                if rest:
                    c = min(rest, key=lambda c: min(dist(p, (r[x], r[1])) for i in c for r in (sections[i][0], sections[i][-1]) for x in (2, 3)))
                    rest.remove(c)
                else:
                    c, main = main, None
                out += [(c[i], top, pint) for i, top, pint in plan_sections([sections[i] for i in c], p)]
                i, top, _ = out[-1]
                r = sections[i][-1] if top else sections[i][0]         # the row stitched last
                p = ((r[2] + r[3]) / 2, r[1])
            return out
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
            pts = unrot(section_points(s, L, top, left, bool(mark)))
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
        pts = unrot(section_points(sections[i], L, top, left, bool(mark)))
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


def _key(p):
    return (round(float(p[0]), 5), round(float(p[1]), 5))


def stage_mark(pts, stage):
    """Record that these needle points are an outline run (0), underlay (1) or top stitching (2). Top stitching needs
    no mark where it comes last (a fill: outline, underlay, top); line work that is stitched out and back marks it,
    because there the satin of one branch is followed by the underlay run of the next. A top mark never replaces a
    run's mark on the same point."""
    for p in pts:
        if stage == 2:
            PENDING.setdefault(_key(p), 2)
        else:
            PENDING[_key(p)] = stage
    return pts


def el_open(c, name, start):
    """An element (one shape, as stitch_colour stitches it) begins; its blocks are items[start:] when it closes."""
    kind = ("keyline" if c.get("band") else "ground fill" if c.get("ground") else "letter" if c.get("whole")
            else "satin column" if c.get("stroke") else "fill")
    ELEMENTS.append(dict(m=c.get("m"), sl=c.get("sl"), name=name, kind=kind))
    PENDING.clear()
    EL_OPEN[:] = [len(ELEMENTS) - 1, start, c]


def el_close(items):
    k, start, c = EL_OPEN
    if k is None:
        return
    if c.get("small"):
        ELEMENTS[k]["kind"] = "small lettering"
    if c.get("satin"):
        ELEMENTS[k]["kind"] = "satin column"
    for blocks in items[start:]:
        for b in blocks:
            st = [PENDING.pop(_key(p), None) for p in b]
            nxt = None                               # an unmarked point before a marked one is a link into that run:
            for i in range(len(b) - 1, -1, -1):      # top stitching always comes after an element's runs
                if st[i] is None:
                    st[i] = nxt if nxt is not None else 2
                else:
                    nxt = st[i]
            for p, x in zip(b, st):
                TAGS[_key(p)] = (k, x)
    EL_OPEN[:] = [None, 0, None]


def tag_blocks(cleaned):
    """Final blocks of one colour (split_long applied, exactly as before) with their process tags: per block a
    run-length list [[first point, element, stage], ...]. Points no element sewed are travel between them."""
    blocks, tags = [], []
    for c in cleaned:
        t = [TAGS.get(_key(p)) for p in c]
        known = [i for i, x in enumerate(t) if x is not None]
        for i, x in enumerate(t):
            if x is None:
                prev = max((j for j in known if j < i), default=None)
                nxt = min((j for j in known if j > i), default=None)
                src = prev if prev is not None else nxt
                t[i] = (t[src][0] if src is not None else -1, 3)
        s = split_long(c)
        full, j = [], 0
        for p in s:                                  # split_long keeps the original points and inserts new ones
            if j < len(c) and p is c[j]:
                full.append(t[j])
                j += 1
            else:
                full.append(t[min(j, len(t) - 1)])   # an inserted point belongs to the stitch it divides
        rle = []
        for i, x in enumerate(full):
            if not rle or (rle[-1][1], rle[-1][2]) != x:
                rle.append([i, int(x[0]), int(x[1])])
        blocks.append(s)
        tags.append(rle)
    return blocks, tags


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
                    seq.append([stage_mark(run_points(list(ring.coords), 2.0), 0)])
        elif p.area >= EDGE_RUN_MIN:                        # edge-run underlay round the outline and every hole
            for q in sorted(polys_of(p.buffer(-EDGE_RUN_INSET)), key=lambda g: -g.area):
                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area >= 1.0]:
                    seq.append([stage_mark(run_points(list(ring.coords), EDGE_RUN_STITCH), 0)])
        if p.area > 15 and not on_top:                      # tatami underlay, across the top stitching
            for q in polys_of(p.buffer(-0.6)):
                seq.append([stage_mark(b, 1) for b in fill_points(q, angle + 45, UNDERLAY_SPACING, UNDERLAY_STITCH, None, router)])
        cur = []
        for n, part in enumerate(seq + [None]):
            top = part is None
            if top:                                         # top layer, started where the underlay ended
                part = fill_points(p, angle, spacing, FILL_STITCH, cur[-1] if cur else None, router, True)
            first = True
            for b in part:
                if not b:
                    continue
                if cur:                              # this link is stitched BEFORE the rows of `b`: route it as such
                    link = None                      # ... but between two blocks of the top layer fill_points() cut the
                    if first or not top:             # thread itself (the way on lies over finished rows): it stays cut
                        keep, router.filled = router.filled, np.zeros_like(router.filled)
                        link = router.route(cur[-1], b[0])
                        router.filled = keep
                    if link is None:
                        blocks.append(cur)
                        cur = []
                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
                first = False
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
    out = [tuple(p) for p in affinity.rotate(LineString(pts), ang, origin=(0, 0)).coords]
    stage_mark(out[:len(under)], 1)
    edge = []
    if min(e1, e2) >= EDGE_WALK_MIN:                 # outline first: a run just inside the shape's edge
        inner = polys_of(poly.buffer(-EDGE_WALK_INSET))
        if inner:
            edge = stage_mark(run_points(list(max(inner, key=lambda g: g.area).exterior.coords), EDGE_RUN_STITCH), 0)
    return [edge + out]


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


def edge_walk(a, inset=EDGE_WALK_INSET):
    """Underlay of a wide satin column: a run along one edge, EDGE_WALK_INSET inside it, from the start of centre line
    a (rows x, y, half-width in mm) to its end, then along the other edge back to the start."""
    a = np.asarray(a, float)
    if len(a) < 2:
        return []
    r = resample(a, 0.2)
    t = np.gradient(r[:, :2], axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    off = np.maximum(r[:, 2] - inset, 0.2)[:, None]
    left, right = r[:, :2] + nrm * off, r[:, :2] - nrm * off
    return run_points(left, 2.0) + run_points(right[::-1], 2.0)


def tip_floor(dr, step, point, min_hw):
    """The least half-width (mm) at each point of a satin column whose free ends may run out to a point.
    dr: the drawn half-width along the column, `step` mm apart. point: (start is a free end, end is a free end).
    From a free tip inwards, while the drawn width keeps growing and is still under the minimum, the line is a taper
    and may be stitched as narrow as TIP_FLOOR; the limit rises back to the minimum over the last TIP_MIN of it."""
    n = len(dr)
    floor = np.full(n, float(min_hw))
    k = max(1, int(round(TIP_MIN / step)))
    for end, on in enumerate(point):
        if not on or n <= k:
            continue
        d = dr if end == 0 else dr[::-1]             # from the tip inwards
        ok = np.zeros(n, bool)
        ok[:n - k] = (d[:n - k] <= min_hw) & (d[k:] >= d[:n - k] + TIP_GROW)
        z = n if ok.all() else int(np.argmin(ok))    # how far the taper runs from the tip
        if z * step < TIP_MIN:
            continue
        f = np.interp(np.arange(z), [0, max(z - k, 0), z], [TIP_FLOOR / 2, TIP_FLOOR / 2, min_hw])
        if end == 0:
            floor[:z] = np.minimum(floor[:z], f)
        else:
            floor[n - z:] = np.minimum(floor[n - z:], f[::-1])
    return floor


def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,
                taper=(False, False), key_min=None, avoid=None, bridge=False, reach=None, point=(False, False)):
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
    floor = min_hw                                  # the least half-width: lower where a free end runs out to a point
    if (point[0] or point[1]) and min_hw > TIP_FLOOR / 2:
        floor = tip_floor(r[:, 2], fine_step, point, min_hw)
    hw = np.clip(r[:, 2], floor, MAX_SATIN / 2 + 0.5)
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
        left, right = (np.maximum(sd + comp, floor) * width_scale - inset for sd in raw)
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
            out.extend(stage_mark(run_points(fwd, 2.0), 1) if sat else stage_mark(run_points(fwd, KEY_RUN), 2))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(stage_mark(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, off=off,
                                                  bold=fab.get("bold", 0.0), taper=(tb, ta), key_min=KEY_MIN, avoid=avoid), 2))
            else:
                out.extend(stage_mark(run_points(fwd[::-1], KEY_RUN), 2))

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

    def out_pass(a, pt):
        if as_run or fine:
            return stage_mark(run_points(a, 1.0), 1)
        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return stage_mark(edge_walk(a), 0) + stage_mark(satin_along(a, 3.0, 0, 0.6, point=pt), 1)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return stage_mark(run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6, point=pt), 1)     # zigzag underlay
        return stage_mark(run_points(a, 2.0), 1)                                           # centre-run underlay

    def back_pass(a, pt):
        if as_run:
            return stage_mark(run_points(a, 1.0), 2)
        return stage_mark(satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                                      bold=fab.get("bold", 0.0), point=pt), 2)

    def dfs(n, visited, out):
        for ei in adj[n]:
            if ei in used:
                continue
            used.add(ei)
            u, v, a = edges[ei]
            fwd, other = (a, v) if u == n else (a[::-1], u)
            out.extend(out_pass(fwd, (deg[n] == 1, deg[other] == 1)))      # which ends of this branch are free
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            out.extend(back_pass(fwd[::-1], (deg[other] == 1, deg[n] == 1)))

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


def ease_turn(r, nrm, step):
    """Stitch directions along a band that turn no faster than its inside edge can follow.
    Straight across the centre line, the stitches of a hook all aim at the inside corner and cross one
    another there. A digitizer lays slanted angle lines so the turn is spread over a longer stretch: the
    direction follows the centre line's own, but turns at most BAND_TURN / half-width per mm (less where
    the stitches already lean), taken half before the bend and half after it."""
    th = np.unwrap(np.arctan2(nrm[:, 1], nrm[:, 0]))
    n = len(th)
    h = np.maximum(r[:, 2], 0.3)
    e = th
    for _ in range(2):
        cap = step * BAND_TURN * np.cos(np.clip(e - th, -1.2, 1.2)) ** 2 / h
        f, b = th.copy(), th.copy()
        for i in range(1, n):
            f[i] = f[i - 1] + min(max(th[i] - f[i - 1], -cap[i]), cap[i])
        for i in range(n - 2, -1, -1):
            b[i] = b[i + 1] + min(max(th[i] - b[i + 1], -cap[i]), cap[i])
        e = (f + b) / 2
    return np.stack([np.cos(e), np.sin(e)], axis=1)


def is_band(c, m, same=None):
    """Is this free shape a band: a ribbon, or a ring with an open middle? It is not a line (those are stitched
    along their centre line already), its strokes are no wider than BAND_MAX, its centre line is long for its
    width, it has no openings other than a ring's own middle (a face with eyes is a fill, not columns wound
    round each eye), and its outline is an edge of the artwork: a piece cut out of a larger area of its own
    colour (`same`: the pixels of this thread) is part of that area, and stays a fill like the rest of it."""
    BAND_LAST.clear()
    if c["stroke"] or c["p90"] > BAND_MAX or c["length"] < BAND_LONG * c["p90"]:
        BAND_LAST["why"] = "not long and narrow"
        return False
    holes, n = ndi.label(ndi.binary_fill_holes(m) & ~m)
    if n:
        big = np.bincount(holes.ravel())[1:] / PPM ** 2
        big = big[big >= 0.5]                          # pinholes are closed by letter_satin
        if len(big) > 1 or (len(big) == 1 and 2 * math.sqrt(float(big[0]) / math.pi) < c["p90"]):
            BAND_LAST["why"] = "openings"
            return False                               # a ring is at least as open as its band is wide
    if same is not None:
        rim = ndi.binary_dilation(m, iterations=2) & ~m
        BAND_LAST["cut"] = float((rim & same[c["sl"]]).sum()) / max(1, int(rim.sum()))
        if BAND_LAST["cut"] > BAND_CUT:
            BAND_LAST["why"] = "cut out of its own colour"
            return False
    return True


def blunt_end(a, m, off, at_start):
    """A band that ends blunt (a bar's square or slanted end): its skeleton runs out into one corner of the
    end, and a column laid along that turns its last stitches askew. The centre line (x, y, half-width) is
    taken back to where the band has its full width and run on straight to the edge. An end that runs out
    to a point is left alone: the column follows it. Returns (centre line, change in the index of its points)."""
    b = a if at_start else a[::-1]
    body = float(np.median(b[:, 2]))
    if b[0, 2] < 0.45 * body:
        return a, 0
    full = np.flatnonzero(b[:, 2] >= 0.97 * body)
    if not len(full) or full[0] == 0 or len(b) - full[0] < 8:
        return a, 0
    k = int(full[0])
    if float(np.hypot(*np.diff(b[:k + 1, :2], axis=0).T).sum()) > 2.5 * body + 1.0:
        return a, 0
    c = extend_tip(a[k:] if at_start else a[:len(a) - k], m, off, at_start)
    return c, (len(c) - len(a)) if at_start else 0


def one_way(E, O):
    """Edge E of a column (one needle point per row; O is the other edge) made to run one way only:
    where it doubles back along the column it waits at the furthest point it had reached, so the
    stitches fan from that point instead of crossing."""
    mid = (E + O) / 2
    t = np.gradient(mid, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    pos = np.concatenate([[0.0], np.cumsum((np.diff(E, axis=0) * t[:-1]).sum(axis=1))])
    held = pos < np.maximum.accumulate(pos) - 1e-9
    if not held.any():
        return E
    return E[np.maximum.accumulate(np.where(held, 0, np.arange(len(pos))))]


def column_edges(a, mask, off, step=0.03, ease=False):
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
    if ease:
        nrm = ease_turn(r, nrm, step)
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


def letter_satin(m, fab, off, spacing, facing=None, band=False, under=None):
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
    if band:                                         # a free shape: only true columns, each long for its width, are satin
        BAND_LAST["why"] = "columns"
        if len(chains) > BAND_CHAINS:
            return None
        for C in chains:
            run = float(np.hypot(*np.diff(C["a"][:, :2], axis=0).T).sum())
            if run < BAND_LONG * float(np.percentile(2 * C["a"][:, 2], 90)):
                return None
        for ci, C in enumerate(chains):              # a blunt end is stitched square, not into one of its corners
            for side in (0, 1):
                if not C["free"][side]:
                    continue
                a2, moved = blunt_end(C["a"], m, off, side == 0)
                if a2 is C["a"]:
                    continue
                C["a"] = a2
                if moved:
                    C["stops"] = [(i + moved, nd, kd) for i, nd, kd in C["stops"]]
                    for nd in at:
                        at[nd] = [(c, i + moved if c == ci else i, kd) for c, i, kd in at[nd]]
    ref = m if under is None else under              # the shape with its lap under what is stitched later
    pull, bold = fab["pull"], fab.get("bold", 0.0)
    done, tops, sides = [False] * len(chains), [], []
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
            E = column_edges(whole(ci), m, off, ease=band)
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
        if 2 * float(np.median(seg[:, 2])) >= EDGE_WALK_MIN:                 # edge walk, then zig-zag
            return stage_mark(edge_walk(seg), 0) + stage_mark(satin_along(seg, 3.0, 0, 0.6), 1)
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return stage_mark(run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6), 1)     # zigzag
        return stage_mark(run_points(seg, 2.0), 1)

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
        mk = ref
        if over:
            blk = np.zeros(m.shape, bool)
            for cj in over:
                blk |= blocked(cj)
            mk = ref & ~blk
        E, top = column_edges(back, mk, off, ease=band), []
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
                if band:
                    L, R = one_way(L, R), one_way(R, L)
                    sides.append((L, R))
                top = zigzag(L, R, spacing)
        if len(top) > 1:
            # the needle now stands where the satin ended, at or under the column this one joins;
            # the next stitch goes straight to that column's own centre line, hidden beneath it
            tops.append(top)
            out.extend(stage_mark(top, 2))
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
    spill = ((cov > 0) & ~ndi.binary_dilation(ref, iterations=int(0.6 * PPM))).sum() / max(1, m.sum())
    if LETTER_LOG is not None:
        LETTER_LOG[-1].update(miss=float(miss), spill=float(spill))
    if band:
        # satin has a longest stitch (SPLIT_LEN). A few longer ones in a tight bend are divided like any long
        # stitch; when many would be, the shape is too wide for satin and stays a fill.
        ln = np.concatenate([np.hypot(*np.diff(np.asarray(b, float), axis=0).T) for b in tops])
        run = lambda E: float(np.hypot(*np.diff(E, axis=0).T).sum())
        BAND_LAST.update(miss=float(miss), spill=float(spill), over=float((ln > SPLIT_LEN).mean()), longest=float(ln.max()),
                         fan=min(min(run(L), run(R)) / max(run(L), run(R), 1e-6) for L, R in sides) if sides else 1.0)
        BAND_LAST["why"] = ("too wide for satin" if BAND_LAST["over"] > BAND_SPLIT else
                            "columns leave it bare" if miss > BAND_MISS else "columns outside it" if spill > LETTER_SPILL else "")
        if BAND_LAST["why"]:
            return None
    if miss > (BAND_MISS if band else LETTER_MISS) or spill > LETTER_SPILL:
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
        if isinstance(fillable, np.ndarray):          # the pieces stitched later: is THIS hole's detail among them?
            if fillable[sl][h].mean() < 0.5:
                continue
            h_fill = h & fillable[sl]                 # and run under those parts only: a piece in the same hole that
        elif fillable is not None and np.bincount(inside[inside >= 0]).argmax() not in fillable:   # is stitched earlier
            continue                                                                         # stays uncovered
        else:
            h_fill = h
        if h.sum() / PPM ** 2 < 4 or 2 * ndi.distance_transform_edt(np.pad(h, 1)).max() / PPM < 2.6:
            out[sl] |= h_fill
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


PAGE = [None]             # the page (no ink) of the design being analysed, on the canvas: is_border looks at it
BORDER_EVEN = 1.6         # a border's width may vary this much (90th percentile over median); an even line is held to 1.3
BORDER_MAX = 4.0          # mm: the widest border (median width) stitched as satin along its centre; an even line inside a design is held to 3


def is_border(c, m, sl):
    """A long stroke with the page along it runs round the outside of the design: a border. A digitizer stitches a
    border as satin, also where it swells and tapers (the outline round the duck's hair tufts). `m` is the stroke
    on its own cut-out `sl` of the canvas."""
    page = PAGE[0]
    if page is None or c["length"] < 20 or c["length"] < 5 * c["med"] or c["med"] > BORDER_MAX or c["p90"] > BORDER_EVEN * c["med"]:
        return False
    ring = ndi.binary_dilation(m, iterations=3) & ~m
    return bool(ring.any() and page[sl][ring].mean() >= 0.35)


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
    rim = ndi.binary_dilation(thick, iterations=int(0.3 * PPM) + 2)       # the solid and two pixels past the cut
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        piece = lbl[s2] == j
        if piece.sum() >= 1.5 * PPM ** 2:
            pm, fs = recrop(piece, s2, sl, shape)
            line = measure(pm)
            if line and line["area"] < STUB_ASPECT * (2 * float(line["dt"].max()) / PPM) ** 2:
                line = None                          # a stub (its skeleton is mostly corner spurs), not a line
            if line and (piece & rim[s2]).sum() / 2.0 / PPM > HUG_SHARE * line["length"]:
                line = None                          # it lies against the solid along its length: the solid's own edge
            if line and (is_linework(line) or is_border(line, pm, fs)) and line["length"] >= 5.0:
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


def fleck(x):
    """Not a line, under SLIVER_MM2 and narrower than the thread: nothing a needle can draw."""
    return not x["stroke"] and x["area"] < SLIVER_MM2 and x["med"] < THREAD


def too_thin(x, on=False):
    """A line too thin to stitch. on: it sits on a ground; the ground shows where a hairline is not stitched, so
    there all but specks are kept. A fleck (see fleck) is left out wherever it lies."""
    if fleck(x):
        return True
    if on:
        return x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
    return x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)


def covers(x):
    """The piece is stitched to cover its shape: a fill or a satin. A line under the satin limit is run stitch along
    its centre (stitch_colour's as_run), which covers nothing."""
    return not x["stroke"] or x["med"] >= (MIN_SATIN if x["length"] < 20 else 0.7)


REOPEN_MIN = 1.0          # mm2: a covered patch smaller than this stays covered: a speck of a few stitches, not a detail


def reopen_buried(passes, lab, threads):
    """The hole rule, held piece by piece: a fill may run under another colour's detail only where that detail is
    stitched later, on top. Where a piece covers a shape that is stitched BEFORE it, the covered patch is taken out of
    the piece and what is left is split again as any shape is. threads: the thread of each label.
    Returns (passes, [(label of the piece, labels uncovered, mm2)])."""
    sewn = np.zeros(lab.shape, bool)                 # every earlier piece that covers its shape, on its own colour
    out, log = [], []
    for ci, c in passes:
        same = [cj for cj, t in enumerate(threads) if t == threads[ci]]
        kept = []
        for x in c:
            over = None
            if not (x.get("ground") or x.get("whole")):      # a ground and its letters are laid out on purpose
                lbl, k = ndi.label(x["m"] & sewn[x["sl"]] & ~np.isin(lab[x["sl"]], same))
                if k:
                    size = np.bincount(lbl.ravel())
                    over = np.isin(lbl, [j for j in range(1, k + 1) if size[j] >= REOPEN_MIN * PPM ** 2])
            if over is None or not over.any():
                kept.append(x)
                continue
            on, parts = bool(x.get("on_ground")), []
            lbl, _ = ndi.label(x["m"] & ~over, structure=np.ones((3, 3)))
            for j, s2 in enumerate(ndi.find_objects(lbl), 1):
                pm, fs = recrop(lbl[s2] == j, s2, x["sl"], lab.shape)
                if pm.sum() >= 0.25 * PPM ** 2:
                    parts.extend(split_comp(pm, fs, lab.shape))
            main = max(parts, key=lambda y: y["area"], default=None)
            for y in parts:
                if on:
                    y["on_ground"] = True
                if y["stroke"] and x.get("outer"):
                    y["outer"] = True
                if y is main or not too_thin(y, on):         # the main body was being stitched: it stays, however thin
                    kept.append(y)
            log.append((ci, sorted(set(lab[x["sl"]][over].tolist())), over.sum() / PPM ** 2))
        for x in kept:
            if covers(x):
                sewn[x["sl"]] |= x["m"] & np.isin(lab[x["sl"]], same)
        if kept:
            out.append((ci, kept))
    return out, log


def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False, flecks=None):
    """Split one colour into the pieces to stitch and measure each one. flecks: a list that takes the flecks left out.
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
            m = fill_thin_holes(m, lab[sl], fillable[sl] if isinstance(fillable, np.ndarray) else fillable)
        for x in split_comp(m, sl, lab.shape):
            if on:
                x["on_ground"] = True
            if not too_thin(x, on):
                comps.append(x)
            elif flecks is not None and fleck(x):
                flecks.append(x)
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


def across_angle(m):
    """The stitch angle a digitizer gives a long, narrow fill: across its narrow side. The rows are short, the long
    edges are made of row ends (smooth, as on a satin) and a tail runs out to a point. None for a compact or a wide
    shape and for one that is long only as a group of shapes: those keep their colour's angle."""
    ys, xs = np.nonzero(m)
    if len(xs) < 4 * PPM ** 2:                       # under 4 mm2: blob_satin's size
        return None
    x, y = xs - xs.mean(), ys - ys.mean()
    val, vec = np.linalg.eigh(np.array([[np.mean(x * x), np.mean(x * y)], [np.mean(x * y), np.mean(y * y)]]))
    if val[0] <= 0 or math.sqrt(val[1] / val[0]) < ACROSS_MIN:
        return None
    length = math.sqrt(12.0 * val[1])                # of a bar with this spread along its long axis
    if len(xs) / length / PPM > ACROSS_WIDE:
        return None
    g = cv2.GaussianBlur(np.pad(m, 8).astype(np.float32), (0, 0), 2.0)        # 0.125 mm: takes the pixel steps out
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    w = np.hypot(gx, gy)                             # the outline, weighted by its length
    along = np.abs(gx * vec[0, 1] + gy * vec[1, 1]) < 0.5 * w                 # it runs within 30 degrees of the long axis
    if w[along].sum() < ACROSS_EDGE * w.sum():
        return None                                  # long only as a group (two ears, a body with limbs): not a column
    return (math.degrees(math.atan2(vec[1, 1], vec[0, 1])) + 180.0) % 180.0 - 90.0


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None, same=None):
    """Generate stitches for a set of pieces of one colour. `later` = area stitched afterwards:
    solid shapes are grown underneath it so no fabric shows at the joins.
    ctx (only when a ground exists): letters = mask of the fills stitched on a ground,
    dark = mask of the ground's own thread, ground_angle."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items, small_seen = [], []
    for c in comps:
        el_close(items)
        el_open(c, name, len(items))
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
            small = None
            if (fine or (c["length"] < 20 and not key)) and not text_reset:   # a letter-sized piece (the wolf's H: 1.0 mm strokes)
                ys, xs = np.nonzero(m)                        # letter-sized: under LEGIBLE_MM across its short side
                (_, _), (bw, bh), _ = cv2.minAreaRect(np.column_stack([xs, ys]).astype(np.float32))
                if as_run or min(bw, bh) / PPM < LEGIBLE_MM:
                    small = small_letter_runs(c, fab, as_run)
                    if small and not (fine and (as_run or float(np.median(small[1])) < LEGIBLE_MM)):
                        usual = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off)
                        if usual and plan_cover(m, small[0], off) < plan_cover(m, usual, off) - SMALL_COVER_TOL:
                            small = None
            if small:
                blocks, heights, n_satin, n_run = small
                c["small"] = True                             # a thin line covers nothing: no travel may hide in its shape
                tall = float(np.median(heights))
                small_seen.append((tall, n_satin, n_run))
            else:
                blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                         mixed=key, avoid=ctx["letters"][sl] if key else None)
            if key:
                thin = False                                 # no run-stitch warning: it is stitched as a keyline
            if blocks and not thin and not key:
                blocks = uncovered_patches(m, blocks, fab, off) + blocks
            if thin and not fine:
                warnings.add("%s: lines under 0.9 mm wide in the artwork are stitched as run stitch or at the %.1f mm minimum."
                             % (name, MIN_OUTLINE))
            if fine and not text_reset and not small:          # (small lettering has its own warning above)
                warnings.add("%s: fine detail or lettering under 0.9 mm wide, stitched in its real shape. Use fine "
                             "thread (60 wt) and a small needle, and check legibility." % name)
        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            own = across_angle(m)                    # a long, narrow shape: rows across it, not the colour's angle
            if own is not None and ctx is not None and abs((own - ctx["ground_angle"] + 90) % 180 - 90) < LETTER_ANGLE_MIN:
                own = None                           # on a ground: rows along the ground's rows would sink into it
            polys = [poly for poly in mask_to_polys(grown, off) if poly.area >= 0.25]
            quick = [blob_satin(poly, fab) if c["area"] < 120 else None for poly in polys]   # small and straight: satin straight across
            blocks = []
            if BAND_SATIN and polys and not all(quick):
                if is_band(c, m, same):
                    # it would be a flat fill, and it is one long column: satin that turns with the shape, edge to
                    # edge (a digitizer's column tool). Like the fill, it reaches under what is stitched later.
                    blocks = letter_satin(m, fab, off, fab["spacing"], band=True, under=grown) or []
                if BAND_LOG is not None:
                    BAND_LOG.append(dict(BAND_LAST, colour=name, area=c["area"], med=c["med"], p90=c["p90"], length=c["length"], satin=bool(blocks)))
                if blocks:
                    c["satin"] = True
            if not blocks:
                for poly, b in zip(polys, quick):
                    blocks.extend(b or tatami(poly, angle if own is None else own, fab))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    el_close(items)
    if small_seen:                                   # one warning for all the small lettering of this colour
        lo, hi = min(t for t, _, _ in small_seen), max(t for t, _, _ in small_seen)
        n_satin, n_run = sum(s for _, s, _ in small_seen), sum(r for _, _, r in small_seen)
        how = ("narrow satin along each letter's centre line" if n_satin and not n_run else
               "a fine double run along each letter's centre line" if n_run and not n_satin else
               "narrow satin or, where the strokes are thinner than %.2f mm, a fine double run" % SMALL_SATIN)
        size = "about %.1f mm" % hi if hi - lo < 0.3 else "%.1f to %.1f mm" % (lo, hi)
        if lo < LEGIBLE_MM:
            warnings.add("%s: lettering %s tall, under the %.0f mm that embroidery sews legibly; stitched as %s. Use "
                         "60 wt thread and a small needle. For full letters order the design about %.1f times larger."
                         % (name, size, LEGIBLE_MM, how, LEGIBLE_MM / max(lo, 0.1)))
        else:
            warnings.add("%s: small lettering stitched as %s; use 60 wt thread and a small needle, and check "
                         "legibility." % (name, how))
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
        if link is None and dist(out[-1][-1], b[0]) < NO_TRIM:
            out[-1] = out[-1] + b                    # too short a move to trim: one stitch joins the two
        elif link is None:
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


def render_preview(pat, colours, path, scale=14, ss=1.5, margin=3.0):
    """The stitch-out as it will look: every stitch a real, twisted thread lying over the ones sewn before it
    (trueview.py, the same thread model as the app's realistic view), drawn at ss times the size and scaled down
    (1.5: smooth thread edges at a third of the time 2 takes; a 30,000-stitch design draws in about 7 s)."""
    import trueview
    st = np.array(pat.stitches)
    xs, ys = st[:, 0] / 10.0, st[:, 1] / 10.0
    s = scale * ss
    W, H = int((xs.max() - xs.min() + 2 * margin) * s), int((ys.max() - ys.min() + 2 * margin) * s)
    blocks, ci, cur = [], 0, None
    for x, y, cmd in pat.stitches:
        cmd &= pe.COMMAND_MASK
        if cmd == pe.STITCH:
            if cur is None:
                cur = []
                blocks.append((colours[min(ci, len(colours) - 1)], [cur]))
            cur.append((x / 10.0, y / 10.0))
        else:
            cur = None
            if cmd == pe.COLOR_CHANGE:
                ci += 1
    img = Image.fromarray(trueview.render_blocks(blocks, s, xs.min() - margin, ys.min() - margin, H, W))
    img = img.resize((int(round(W / ss)), int(round(H / ss))), Image.LANCZOS)
    img.save(path)
    return img


# ----------------------------------------------------------------- vector stage

SPECK_PX = 16           # source pixels: a piece of one colour smaller than this is a speck, not a shape, and is left out
SOURCE_SMOOTH = 0.5     # source pixels: on a grid finer than the picture each layer is blurred by this much first, so a pixel staircase comes out as a slope
SOURCE_BOLD = 0.4       # source pixels: when a picture is enlarged (more than one grid pixel to a picture pixel) a shape's outer edge is taken this much further out and its openings this much larger (see lay_layers)
LAY_TILE = 1 << 22      # grid pixels painted in one go (larger maps are painted in strips, to keep the memory small)


def flat_layers(lab, pal, paint=None):
    """The colour-separated picture as the layers that are stitched, still on the picture's own pixels.
    Colours are stacked largest-first and each one reaches a little way under the colours above it, so every
    edge is drawn once (by the upper layer) and no gap or stray sliver can appear between colours. A piece of a
    layer under SPECK_PX pixels is a speck and is left out; the layer below shows there.
    paint: the colour map with every soft-edge strip in the colour of the shape it is the edge of (page_fringe).
    Such a strip stays where it is and takes that colour.
    Returns (layers, palette); layers in painting order, each (nest, (row, column) of the box, palette index).
    nest is the layer cut to its box as filled shapes one inside the other: the layer with its openings closed,
    those openings (with the islands in them closed), those islands, and so on. The layer itself is the first
    minus the second plus the third ..., which lets an outer edge and the edge of an opening be laid differently
    (lay_layers)."""
    order = sorted((k for k in range(len(pal)) if (lab == k).any()), key=lambda k: -(lab == k).sum())
    rank = np.full(len(pal) + 1, -1)                # rank[-1] stays -1 for the background
    for r, k in enumerate(order):
        rank[k] = r
    above = rank[lab]
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    layers, pal2 = [], []

    def index(rgb):
        for i, c in enumerate(pal2):
            if sum((a - b) ** 2 for a, b in zip(c, rgb)) < 12 ** 2:
                return i
        pal2.append(tuple(int(v) for v in rgb))
        return len(pal2) - 1

    for r, k in enumerate(order):
        m = lab == k
        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        parts = [(layer, k)]
        strip = m & (paint != k) if paint is not None else None
        if strip is not None and strip.any():
            # each connected piece is judged on its own: a piece that is mostly strip is the edge of another shape
            cc, n = ndi.label(layer, structure=np.ones((3, 3), bool))
            idx = np.arange(1, n + 1)
            edge = idx[ndi.sum(strip, cc, idx) > 0.5 * ndi.sum(m, cc, idx)]
            ink, box = {}, ndi.find_objects(cc)
            for i in edge:
                sl = box[i - 1]
                vals, cnts = np.unique(paint[sl][strip[sl] & (cc[sl] == i)], return_counts=True)
                ink.setdefault(int(vals[cnts.argmax()]), []).append(i)
            parts = [(layer & ~np.isin(cc, edge), k)] + [(np.isin(cc, ids), t) for t, ids in sorted(ink.items())]
        for bitmap, t in parts:
            if not bitmap.any():
                continue
            cc, n = ndi.label(bitmap)                # pieces joined along a pixel side
            keep = np.bincount(cc.ravel()) >= SPECK_PX
            keep[0] = False
            if not keep.any():
                continue
            kept = keep[cc]
            rows, cols = np.flatnonzero(kept.any(axis=1)), np.flatnonzero(kept.any(axis=0))
            r0, r1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
            m = kept[r0:r1, c0:c1]
            nest = [ndi.binary_fill_holes(m)]
            while len(nest) < 8:
                rest = nest[-1] & (~m if len(nest) % 2 else m)       # the openings of a shape, then the islands in an opening
                if not rest.any():
                    break
                nest.append(ndi.binary_fill_holes(rest))
            layers.append((nest, (r0, c0), index(tuple(int(round(v)) for v in pal[t]))))
    return layers, pal2


def lay_layers(layers, x0, y0, step, W, H, bold=0.0):
    """A label map of W x H pixels painted from the picture's layers (flat_layers): pixel (R, C) is the picture
    point (x0 + C * step, y0 + R * step), in source pixels (source pixel j covers j to j + 1). The layers are
    painted in order, each over the ones before. Nothing is fitted or redrawn; two things are kept from the way
    an outline used to be drawn round every shape, because the engine's width limits were set on them:
    - an edge covers every pixel it touches, so a shape is half a grid pixel bolder all round and a line thinner
      than a pixel stays a whole line;
    - the outline ran through the outer corners of a slanted edge's pixel staircase and round an opening the same
      way. That shows when a picture is enlarged, so for such a job (read_picture) a shape's outer edge lies
      `bold` source pixels further out and its openings are `bold` larger: a thin slanted line is that much
      bolder on both sides and a ring keeps its width.
    On a grid coarser than the picture a pixel takes the layers of the source pixels under it (the pixel's own
    square already reaches further along a slant); on a finer grid each shape is blurred by SOURCE_SMOOTH first,
    so a pixel staircase comes out as a slope. Outside the picture is background."""
    if W * H > LAY_TILE and H > 1:                   # in strips: the same picture, less memory
        n = max(1, LAY_TILE // W)
        return np.vstack([lay_layers(layers, x0, y0 + r * step, step, W, min(n, H - r), bold) for r in range(0, H, n)])
    out = np.full((H, W), BG, np.int32)
    g = 4 + int(math.ceil(max(step, 1.0) + bold))                    # source pixels: reach of the blur and of a pixel's square

    def at(p, n):
        p = np.clip(p, 0.0, float(n))
        i = np.minimum(p.astype(np.int64), n - 1)
        return i, p - i

    for nest, (r0, c0), idx in layers:
        h, w = nest[0].shape
        ca, cb = max(0, int(math.floor((c0 - g - x0) / step))), min(W, int(math.ceil((c0 + w + g - x0) / step)) + 1)
        ra, rb = max(0, int(math.floor((r0 - g - y0) / step))), min(H, int(math.ceil((r0 + h + g - y0) / step)) + 1)
        if cb <= ca or rb <= ra:
            continue                                 # this layer has nothing in the window
        xa, xb = int(math.floor(x0 + ca * step)) - g, int(math.ceil(x0 + (cb - 1) * step)) + g + 1
        ya, yb = int(math.floor(y0 + ra * step)) - g, int(math.ceil(y0 + (rb - 1) * step)) + g + 1
        sx0, sx1, sy0, sy1 = max(xa, c0), min(xb, c0 + w), max(ya, r0), min(yb, r0 + h)
        if sx1 <= sx0 or sy1 <= sy0:
            continue
        on = None
        for j, mask in enumerate(nest):
            sub = np.zeros((yb - ya, xb - xa), np.uint8)
            sub[sy0 - ya:sy1 - ya, sx0 - xa:sx1 - xa] = mask[sy0 - r0:sy1 - r0, sx0 - c0:sx1 - c0]
            if not sub.any():
                break                                # nothing of this shape here, so nothing of what lies inside it
            # how far this edge lies outside the shape's own, in source pixels: an outer edge, then an opening's
            d = 0.5 * step + bold if j % 2 == 0 else bold - 0.5 * step
            if step >= 1.0:                          # how much of the shape lies inside a square round each pixel, exactly
                I = cv2.integral(sub).astype(np.float64)             # I[r, c]: sum of sub[:r, :c]
                half = max(abs(d), 1e-3)
                px = x0 + (ca + np.arange(cb - ca)) * step - xa
                py = y0 + (ra + np.arange(rb - ra)) * step - ya
                (ia, ta), (ib, tb) = at(px - half, sub.shape[1]), at(px + half, sub.shape[1])
                D = (I[:, ib] * (1 - tb) + I[:, ib + 1] * tb) - (I[:, ia] * (1 - ta) + I[:, ia + 1] * ta)
                (ja, ua), (jb, ub) = at(py - half, sub.shape[0]), at(py + half, sub.shape[0])
                area = ((D[jb] * (1 - ub)[:, None] + D[jb + 1] * ub[:, None])
                        - (D[ja] * (1 - ua)[:, None] + D[ja + 1] * ua[:, None]))
                # further out: any of the shape within reach; further in: the shape all round the pixel
                part = area > 1e-6 if d > 0 else area > (2 * half) ** 2 - 1e-6
            else:
                f = cv2.GaussianBlur(sub.astype(np.float32), (0, 0), SOURCE_SMOOTH)
                M = np.float32([[step, 0, x0 + ca * step - 0.5 - xa], [0, step, y0 + ra * step - 0.5 - ya]])   # grid pixel -> pixel of the crop
                level = 0.5 * (1.0 + math.erf(-d / SOURCE_SMOOTH / math.sqrt(2.0)))      # the blurred shape's value d outside its edge
                part = cv2.warpAffine(f, M, (cb - ca, rb - ra), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                                      borderMode=cv2.BORDER_CONSTANT, borderValue=0) > level
            on = part if on is None else (on & ~part if j % 2 else on | part)
        if on is not None:
            out[ra:rb, ca:cb][on] = idx
    return out


def read_picture(lab0, pal0, width_mm, height_mm, paint=None):
    """Stage 1 for a picture: the colour-separated picture laid on the working grid, straight from its own pixels.
    Nothing is traced or redrawn in between (owner, 10 Dec 2026). The design is sized by the box round its ink.
    Returns what read_svg() returns: (label map at working resolution, palette, size in mm)."""
    layers, pal = flat_layers(lab0, pal0, paint)
    if not layers:
        raise SystemExit("No design found in the artwork: nothing in the picture is large enough to be a shape. "
                         "Send a larger, sharper picture.")
    by, bx = min(r for _, (r, c), _ in layers), min(c for _, (r, c), _ in layers)
    bh = max(r + m[0].shape[0] for m, (r, c), _ in layers) - by
    bw = max(c + m[0].shape[1] for m, (r, c), _ in layers) - bx
    if width_mm and height_mm:
        mm = min(width_mm / bw, height_mm / bh)
    else:
        mm = width_mm / bw if width_mm else height_mm / bh
    pad, k = 2.0, mm * PPM
    W, H = int(math.ceil(bw * k + 2 * pad * PPM)), int(math.ceil(bh * k + 2 * pad * PPM))
    bold = SOURCE_BOLD if k > 1.0 else 0.0          # an enlarged picture: see lay_layers
    lab = lay_layers(layers, bx - pad * PPM / k, by - pad * PPM / k, 1.0 / k, W, H, bold)
    VECTOR.clear()
    VECTOR.update(layers=layers, x0=float(bx), y0=float(by), k=k, pad=pad * PPM, bold=bold, remap=None)
    return lab, pal, (bw * mm, bh * mm)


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
    kept = []
    for fill, rings, stroke, sw in shapes:
        fi = index(fill) if fill else None
        si = index(stroke) if stroke else None
        if fill:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], fi, shift=4)
        if stroke:
            cv2.polylines(lab, [to_px(r) for r in rings], False, si, thickness=max(1, int(round(sw * k))), shift=4)
        kept.append((fi, rings, si, sw))
    boxes = []                                      # each shape's box on the working grid, its stroke included
    for fi, rings, si, sw in kept:
        q = np.vstack(rings)
        g = sw * k / 2 + 2
        boxes.append(((q[:, 0].min() - x0) * k + pad * PPM - g, (q[:, 1].min() - y0) * k + pad * PPM - g,
                      (q[:, 0].max() - x0) * k + pad * PPM + g, (q[:, 1].max() - y0) * k + pad * PPM + g))
    VECTOR.clear()
    VECTOR.update(shapes=kept, boxes=boxes, x0=x0, y0=y0, k=k, pad=pad * PPM, remap=None)
    return lab, pal, ((x1 - x0) * mm, (y1 - y0) * mm)


VECTOR = {}     # the artwork the working grid was read from, kept so small lettering can be drawn again finer: a client's vector file (read_svg) or a picture's own layers (read_picture, key "layers")


def vector_window(sl, scale):
    """Label map of the window sl (slices of the working label map) drawn again from the artwork at `scale`
    times the working resolution; hi-res pixel (R, C) lies at working pixel (r0 + R/scale, c0 + C/scale).
    The artwork is the client's vector file, or a picture's own pixels (lay_layers)."""
    if not VECTOR:
        return None
    v, r0, c0 = VECTOR, sl[0].start, sl[1].start
    if "layers" in v:
        lab = lay_layers(v["layers"], v["x0"] + (c0 - v["pad"]) / v["k"], v["y0"] + (r0 - v["pad"]) / v["k"],
                         1.0 / (v["k"] * scale), (sl[1].stop - c0) * scale, (sl[0].stop - r0) * scale, v["bold"])
        if v["remap"]:
            lab = np.where(lab == BG, BG, np.asarray(v["remap"], np.int32)[np.maximum(lab, 0)])
        return lab
    lab = np.full(((sl[0].stop - r0) * scale, (sl[1].stop - c0) * scale), BG, np.int32)
    to_px = lambda r: np.round((((r - [v["x0"], v["y0"]]) * v["k"] + v["pad"]) - [c0, r0]) * scale * 16).astype(np.int32)
    remap = v["remap"]
    r1, c1 = sl[0].stop, sl[1].stop
    for (fi, rings, si, sw), (bx0, by0, bx1, by1) in zip(v["shapes"], v.get("boxes") or [(-1e9, -1e9, 1e9, 1e9)] * len(v["shapes"])):
        if bx1 < c0 - 1 or bx0 > c1 + 1 or by1 < r0 - 1 or by0 > r1 + 1:
            continue                                 # this shape paints nothing in the window
        if fi is not None:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], remap[fi] if remap else fi, shift=4)
        if si is not None:
            cv2.polylines(lab, [to_px(r) for r in rings], False, remap[si] if remap else si,
                          thickness=max(1, int(round(sw * v["k"] * scale))), shift=4)
    return lab


def corner_run(a, step):
    """Run stitch along polyline a (mm) with a needle point on every corner, so a 2 mm letter keeps its V's and
    its square corners; each stretch between corners is divided evenly into stitches of about `step`."""
    a = np.asarray(a, float)
    if len(a) < 3:
        return run_points(a, step)
    seg = np.hypot(*np.diff(a, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    turn = np.zeros(len(a))
    for i in range(1, len(a) - 1):
        j0 = int(np.searchsorted(cum, cum[i] - SMALL_CORNER_R))
        j1 = min(len(a) - 1, int(np.searchsorted(cum, cum[i] + SMALL_CORNER_R)))
        u, v = a[i] - a[min(j0, i - 1)], a[max(j1, i + 1)] - a[i]
        nu, nv = np.hypot(*u), np.hypot(*v)
        if nu > 1e-6 and nv > 1e-6:
            turn[i] = math.degrees(math.acos(float(np.clip(np.dot(u, v) / (nu * nv), -1, 1))))
    cuts = [0]
    for i in range(1, len(a) - 1):                  # the sharpest point of each corner (a peak within SMALL_CORNER_R)
        near = (np.abs(cum - cum[i]) <= SMALL_CORNER_R)
        if turn[i] > SMALL_CORNER and turn[i] >= turn[near].max() and cum[i] - cum[cuts[-1]] > 0.3 * step:
            cuts.append(i)
    cuts.append(len(a) - 1)
    out = []
    for i0, i1 in zip(cuts, cuts[1:]):
        part = run_points(a[i0:i1 + 1], step)
        out.extend(part if not out else part[1:])
    return out


def end_forks(skel, dt, P):
    """The centre line of a square stroke end forks into two short arms running into its corners (a Y). Where a
    junction has exactly two such free arms and one stem, both arms short (under 2.5 half-widths + 0.2 mm), opening
    40-150 degrees and centred on the stem's own direction, both arms are taken off: the stem then runs straight on
    to the end of the stroke. A real arm (the arm of an r, a K's leg) is off to one side of the stem and stays."""
    nbrs, branches = _trace(skel)
    at = defaultdict(list)                           # junction -> [(free arm?, pixels from the junction outward)]
    for path in branches:
        for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
            if len(nbrs[b]) >= 3:
                at[b].append((len(nbrs[a]) == 1, pp[::-1]))
    length = lambda q: float(np.hypot(*np.diff(np.array(q, float), axis=0).T).sum()) / P

    def heading(q, reach):
        q = np.array(q, float)
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))]) / P
        d = q[min(len(q) - 1, int(np.searchsorted(L, reach)))] - q[0]
        n = float(np.hypot(*d))
        return d / n if n > 0 else None
    out = skel.copy()
    for j, arms in at.items():
        free = [q for f, q in arms if f]
        stem = [q for f, q in arms if not f]
        if len(free) != 2 or len(stem) != 1:
            continue
        hw = dt[j] / P
        if any(length(q) > 2.5 * hw + 0.2 for q in free):
            continue
        d1, d2, d3 = heading(free[0], 99), heading(free[1], 99), heading(stem[0], max(1.0, 2 * hw))
        if d1 is None or d2 is None or d3 is None:
            continue
        opening = math.degrees(math.acos(float(np.clip(np.dot(d1, d2), -1, 1))))
        mid = d1 + d2
        if not 40 <= opening <= 150 or np.hypot(*mid) < 1e-6:
            continue
        mid = mid / np.hypot(*mid)
        if math.degrees(math.acos(float(np.clip(np.dot(mid, -d3), -1, 1)))) <= 30:
            for q in free:
                for px in q[1:]:
                    out[px] = False
    return skeletonize(out) if (out != skel).any() else skel


SMALL_COVER_TOL = 0.02  # share of the drawn shape: the clean centre line may cover this much less than the usual stitches


def plan_cover(m, blocks, off):
    """Share of mask m (working grid, its top-left at pixel off) that stitches `blocks` (mm) cover, each stitch drawn
    0.4 mm wide and the gaps between neighbouring rows closed."""
    canvas = np.zeros(m.shape, np.uint8)
    for b in blocks:
        if len(b) > 1:
            q = np.round(np.asarray(b, float) * PPM - [off[1], off[0]]).astype(np.int32)
            cv2.polylines(canvas, [q], False, 1, thickness=max(1, int(round(0.4 * PPM))))
    r = max(1, int(round(0.2 * PPM)))
    canvas = cv2.morphologyEx(canvas, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return float((canvas.astype(bool) & m).sum()) / max(1, int(m.sum()))


def letter_skeleton(piece, dt, P):
    """A small letter's centre line: square-end forks off (end_forks), then serif twigs and corner spurs (an end
    twig shorter than SMALL_SERIF plus the half-width at its junction), at most three rounds."""
    skel = end_forks(skeletonize(piece), dt, P)
    for _ in range(3):
        nbrs, branches = _trace(skel)
        if len(branches) <= 1:
            break
        cut = False
        for path in branches:
            for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3:
                    length = float(np.hypot(*np.diff(np.array(pp, float), axis=0).T).sum()) / P
                    if length < SMALL_SERIF + dt[b] / P:
                        for q in pp[:-1]:
                            skel[q] = False
                        cut = True
        if not cut:
            break
        skel = skeletonize(skel)
    return skel


def small_letter_runs(c, fab, force=False):
    """Small lettering: each letter drawn again from the artwork at SMALL_SCALE (on the working grid small letters
    touch and their skeletons are full of serif twigs), its centre line with the serif twigs taken off, free ends
    carried to the letter's edge. A letter with strokes of SMALL_SATIN or more is sewn as narrow satin along that
    line (a short run out as its underlay, satin back), a thinner one as a double run (out along every branch and
    back) with a needle point on every corner. Returns (blocks, letter heights in mm, satin letters, run letters)."""
    S = SMALL_SCALE
    P = PPM * S
    hi = vector_window(c["sl"], S)
    if hi is None:
        return None
    near = cv2.resize(cv2.dilate(c["m"].astype(np.uint8), np.ones((5, 5), np.uint8)), (hi.shape[1], hi.shape[0]),
                      interpolation=cv2.INTER_NEAREST) > 0
    under = hi[near & (hi != BG) & (cv2.resize(c["m"].astype(np.uint8), (hi.shape[1], hi.shape[0]),
                                               interpolation=cv2.INTER_NEAREST) > 0)]
    if not under.size:
        return None
    m = near & (hi == np.bincount(under).argmax())          # the shape's own colour, as the artwork has it
    r0, c0 = c["sl"][0].start, c["sl"][1].start
    to_mm = lambda pts: np.array([((c0 + q / S) / PPM, (r0 + p / S) / PPM) for p, q in pts])
    pieces, n = ndi.label(m, structure=np.ones((3, 3)))
    letters = []
    for k in range(1, n + 1):
        piece = pieces == k
        if piece.sum() < SMALL_SPECK * P * P:
            continue
        ys, xs = np.nonzero(piece)
        (_, _), (bw, bh), _ = cv2.minAreaRect(np.column_stack([xs, ys]).astype(np.float32))
        dt = ndi.distance_transform_edt(piece)
        skel = letter_skeleton(piece, dt, P)                 # forks and serif twigs off: they run into corners
        w = dt[skel]
        even = w.size > 0 and np.percentile(w, 10) >= SMALL_EVEN * max(np.median(w), 1e-6)
        tall = max(bw, bh) if max(bw, bh) >= 2 * min(bw, bh) else min(bw, bh)   # an I is tall; an H or M as tall as wide
        letters.append((piece, tall / P, even, dt, skel))
    if not letters or sum(e for _, _, e, _, _ in letters) <= len(letters) / 2:
        return None                                          # tapering shapes (fur, spikes) are not lettering
    heights = [h for _, h, _, _, _ in letters]
    if not heights:
        return None
    blocks, n_satin, n_run = [], 0, 0
    for piece, tall, _, dt, skel in letters:
        step = float(np.clip(tall / 6.0, SMALL_RUN_MIN, SMALL_RUN))
        nbrs, branches = _trace(skel)
        if not branches:
            continue
        on = np.concatenate([np.array(p) for p in branches])
        satin = 2 * float(np.median(dt[on[:, 0], on[:, 1]])) / P >= SMALL_SATIN
        n_satin += satin
        n_run += not satin
        deg = defaultdict(int)
        for path in branches:
            deg[path[0]] += 1
            deg[path[-1]] += 1
        edges = []
        for path in branches:
            a = np.column_stack([to_mm(path), [dt[q] / P for q in path]])      # x, y, half-width in mm
            if len(a) >= 5:                                  # smooth the pixel staircase, keep the ends
                w = max(3, int(0.12 * P) | 1)
                ker = np.ones(w) / w
                sm = np.stack([np.convolve(np.pad(a[:, i], w // 2, mode="edge"), ker, mode="valid") for i in range(3)], axis=1)
                sm[0], sm[-1] = a[0], a[-1]
                a = sm
            for end, node in ((0, path[0]), (-1, path[-1])):  # carry a free end out to the letter's edge
                if deg[node] == 1 and len(a) >= 2:
                    nb = a[1] if end == 0 else a[-2]
                    d = a[end, :2] - nb[:2]
                    L = float(np.hypot(*d))
                    if L > 1e-6:
                        ext = np.append(a[end, :2] + d / L * 0.85 * dt[node] / P, a[end, 2])
                        a = np.vstack([ext[None], a]) if end == 0 else np.vstack([a, ext[None]])
            edges.append((path[0], path[-1], a))
        adj = defaultdict(list)
        for i, (u, v, _) in enumerate(edges):
            adj[u].append(i)
            if v != u:
                adj[v].append(i)
        used = set()

        def dfs(node, out):
            for ei in adj[node]:
                if ei in used:
                    continue
                used.add(ei)
                u, v, a = edges[ei]
                fwd, other = (a, v) if u == node else (a[::-1], u)
                out.extend(stage_mark(corner_run(fwd[:, :2], step), 1))
                dfs(other, out)
                if satin:
                    out.extend(stage_mark(satin_along(fwd[::-1], fab["spacing"], 0.0, min_hw=0.25, bold=fab.get("bold", 0.0)), 2))
                else:
                    out.extend(stage_mark(corner_run(fwd[::-1, :2], step), 2))

        for start in sorted(adj, key=lambda q: deg[q]):      # start each letter at a free end
            if all(e in used for e in adj[start]):
                continue
            out = []
            dfs(start, out)
            if len(out) > 1:
                blocks.append(out)
    return (blocks, heights, n_satin, n_run) if blocks else None


def match_report(target, sequence, order, pal, path, tol=0.3):
    """Simulate the stitch-out (which thread ends up on top at every point) and compare it,
    edge for edge, with the artwork."""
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
    for i, (im, label) in enumerate(((art, "Artwork"), (sim, "Stitch simulation (top thread)"),
                                     (diff, "Difference: orange within %.1f mm, magenta beyond" % tol))):
        sheet.paste(Image.fromarray(im), (10 + i * (w + 10), 36))
        dr.text((14 + i * (w + 10), 6), label, fill="black", font=ImageFont.load_default(size=22))
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(path)
    return stats


def element_outline(rec, target):
    """An element's outline: the part of the artwork in its thread colour that the element covers, read from the
    artwork at OUTLINE_SCALE times the working grid (1/64 mm). Where the shape meets another colour or the fabric this
    is the artwork's own edge; where it meets a sibling piece of its own colour, the seam between them. A key line or a
    fill that reaches under a neighbour sewn later is judged by its visible artwork only, not by the hidden overlap.
    Rings in mm, outer rings and holes."""
    m, sl = rec.get("m"), rec.get("sl")
    if m is None or sl is None or not m.any():
        return [], None
    L = rec.get("thread", rec.get("label"))          # a ground's label is not in the artwork: its thread colour is
    art = (target[sl] == L) & m
    if art.sum() < 4:
        return [], None
    S = OUTLINE_SCALE
    hi = vector_window(sl, S)
    if hi is None:
        return [], None
    up = cv2.resize(art.astype(np.uint8), (hi.shape[1], hi.shape[0]), interpolation=cv2.INTER_NEAREST)
    near = cv2.dilate(up, np.ones((2 * S + 1, 2 * S + 1), np.uint8)) > 0
    mk = (hi == L) & near
    if mk.sum() < 0.5 * up.sum():                    # the artwork has another colour here: keep the artwork map's shape
        mk = up > 0
    r0, c0 = sl[0].start, sl[1].start
    cnts, _ = cv2.findContours(mk.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    rings = []
    for cnt in cnts:
        if len(cnt) < 6:
            continue
        a = cv2.approxPolyDP(cnt, 1.0, True).reshape(-1, 2).astype(float)
        if len(a) >= 3:
            rings.append([((c0 + x / S) / PPM, (r0 + y / S) / PPM) for x, y in a])
    return rings, (mk, r0, c0)


def sewn_width(L, fab):
    """How much of a satin stitch of length L (mm) the fabric takes back on each side: the pull compensation
    satin_along added to it (pull_comp inverted), which the fabric pulls in again when it is sewn."""
    cap, bold = fab["pull"], fab.get("bold", 0.0)
    w = (L - 2 * bold) / (1 + 2 * PULL_FRAC)
    if PULL_FRAC * w > cap:
        w = L - 2 * (cap + bold)
    return float(np.clip((L - w) / 2, 0.0, 0.45 * L))


def element_report(target, sequence, order, seq_tags, pal, thr, fab):
    """Each element in sewing order: its outline and how accurately the stitched edge follows it. A point of the
    outline is judged where the outline is a visible edge (the colour beyond it is another thread or the fabric):
    accurate when the edge of the element's thread in the simulated stitch-out lies within OUTLINE_TOL. The
    simulation is match_report's, except that satin stitches are drawn as sewn: shorter by the pull compensation
    they were given, which the fabric takes back (as drawn, every satin edge would look that much too wide)."""
    top = np.full(target.shape, BG, np.int32)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
    for ci, (_, _, blocks), tags in zip(order, sequence, seq_tags):
        layer = np.zeros(target.shape, np.uint8)
        for b, rle in zip(blocks, tags):
            b = np.asarray(b, float)
            pulled = np.zeros(len(b), bool)              # top stitches of satin elements
            for j, (i0, k, st) in enumerate(rle):
                i1 = rle[j + 1][0] if j + 1 < len(rle) else len(b)
                if st == 2 and k >= 0 and ELEMENTS[k]["kind"] in SATIN_KINDS:
                    pulled[i0:i1] = True
            if not pulled.any():
                cv2.polylines(layer, [np.round(b * PPM).astype(np.int32)], False, 1, thickness=2)
                continue
            segs = []
            for i in range(len(b) - 1):
                p, q = b[i], b[i + 1]
                L = float(np.hypot(*(q - p)))
                if pulled[i + 1] and L > SATIN_SEW_MIN:
                    c = sewn_width(L, fab) * (q - p) / L
                    p, q = p + c, q - c
                segs.append(np.round(np.array([p, q]) * PPM).astype(np.int32))
            cv2.polylines(layer, segs, False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = int(ci)
    edge_dist = {}

    def dist_to_edge(t):
        if t not in edge_dist:
            R = (top == t).astype(np.uint8)
            B = R.astype(bool) & ~(cv2.erode(R, np.ones((3, 3), np.uint8)) > 0)
            edge_dist[t] = ndi.distance_transform_edt(~B) / PPM if B.any() else np.full(top.shape, 99.0)
        return edge_dist[t]
    first, seen = [], set()                          # elements in the order their stitches start
    for tags in seq_tags:
        for rle in tags:
            for _, k, st in rle:
                if k >= 0 and k not in seen and st != 3:
                    first.append(k)
                    seen.add(k)
    H, W = target.shape
    out, n_all, n_ok = [], 0, 0
    for new, k in enumerate(first):
        rec = ELEMENTS[k]
        rings, hi = element_outline(rec, target)
        t = rec.get("thread", rec.get("label"))
        ok_n = vis_n = 0
        misses = []
        if rings and hi is not None:
            mk, r0, c0 = hi
            S = OUTLINE_SCALE
            D = dist_to_edge(t)
            for ring in rings:
                q = np.array(ring + ring[:1], float)
                seg = np.hypot(*np.diff(q, axis=0).T)
                L = float(seg.sum())
                if L < 3 * OUTLINE_STEP:
                    continue
                cum = np.concatenate([[0], np.cumsum(seg)])
                s = np.arange(0, L, OUTLINE_STEP)
                p = np.stack([np.interp(s, cum, q[:, 0]), np.interp(s, cum, q[:, 1])], axis=1)
                tg = np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0)
                tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-9)
                nrm = np.stack([tg[:, 1], -tg[:, 0]], axis=1)
                probe = p + nrm * 0.15                   # outward is where the element's own mask is not
                px = np.clip(np.round((probe[:, 0] * PPM - c0) * S).astype(int), 0, mk.shape[1] - 1)
                py = np.clip(np.round((probe[:, 1] * PPM - r0) * S).astype(int), 0, mk.shape[0] - 1)
                nrm[mk[py, px]] *= -1
                po = p + nrm * 0.15
                ox = np.clip(np.round(po[:, 0] * PPM).astype(int), 0, W - 1)
                oy = np.clip(np.round(po[:, 1] * PPM).astype(int), 0, H - 1)
                beyond = target[oy, ox]
                visible = np.array([b == BG or thr(int(b)) != t for b in beyond])
                cx = np.clip(np.round(p[:, 0] * PPM).astype(int), 0, W - 1)
                cy = np.clip(np.round(p[:, 1] * PPM).astype(int), 0, H - 1)
                good = D[cy, cx] <= OUTLINE_TOL
                vis_n += int(visible.sum())
                ok_n += int((visible & good).sum())
                bad = visible & ~good
                run = []
                for i in range(len(p)):                  # missed stretches as polylines, for the review view
                    if bad[i]:
                        run.append([round(float(p[i, 0]), 2), round(float(p[i, 1]), 2)])
                    elif run:
                        misses.append(run)
                        run = []
                if run:
                    misses.append(run)
        n_all += vis_n
        n_ok += ok_n
        out.append(dict(id=new + 1, seq=rec.get("seq"), name=rec["name"], kind=rec["kind"],
                        hex="#%02x%02x%02x" % tuple(int(v) for v in pal[rec["label"]]) if rec.get("label") is not None else None,
                        outline=[[[round(x, 3), round(y, 3)] for x, y in r] for r in rings],
                        accuracy=round(100.0 * ok_n / vis_n, 1) if vis_n else None, edge_mm=round(vis_n * OUTLINE_STEP, 1),
                        misses=misses[:200]))
        rec["new"] = new
    remap = {k: ELEMENTS[k]["new"] for k in first}
    for tags in seq_tags:                            # tags carry the elements' sewing-order numbers (0-based)
        for rle in tags:
            for r in rle:
                r[1] = remap.get(r[1], -1)
    judged = [e for e in out if e["accuracy"] is not None]
    acc = dict(tolerance_mm=OUTLINE_TOL, elements=len(out),
               accurate_pct=round(100.0 * n_ok / n_all, 2) if n_all else 100.0,
               elements_at_100=sum(1 for e in judged if e["accuracy"] >= 100.0),
               elements_judged=len(judged),
               worst=[dict(id=e["id"], name=e["name"], kind=e["kind"], accuracy=e["accuracy"])
                      for e in sorted(judged, key=lambda e: e["accuracy"])[:5] if e["accuracy"] < 100.0])
    return out, acc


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
             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True, ground=None):
    is_vector = str(image).lower().endswith(".svg")
    if not is_vector and not width_mm and not height_mm:
        raise SystemExit("Give --width-mm and/or --height-mm")
    fabric = fabric or PLACEMENT_FABRIC.get((placement or "").lower(), "twill")
    fab = dict(FABRICS[fabric])
    fab["pull"] *= PULL_CAP_SCALE                # cap of the pull function, calibrated on the hand file (provisional)
    fab["bold"] = bold                           # house style: bolder outlines and satin edges, added outside the cap
    warnings, notes = set(), []
    PENDING.clear(); TAGS.clear(); ELEMENTS.clear(); EL_OPEN[:] = [None, 0, None]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    # stage 1: the artwork on the working grid. A picture is read straight from its own pixels; a vector file the
    # client sent is drawn as it is. Nothing is traced or redrawn in between (owner, 10 Dec 2026).
    if is_vector:
        lab, pal, (w_mm, h_mm) = read_svg(image, width_mm, height_mm, warnings)
    else:
        if min(Image.open(image).size) < 400:
            warnings.add("Source image is small - edges may come out rough; a larger image is recommended.")
        rgb, alpha = load_image(image)
        TEXTURED[0] = False
        lab0, pal0 = separate_colours(rgb, alpha)
        if not (lab0 != BG).any():
            raise SystemExit("No design found in the artwork: the whole picture reads as one background colour. "
                             "Send the logo on a plain background, with clear colours.")
        if TEXTURED[0]:
            warnings.add("The artwork is a photo or mock-up (cloth and thread texture), not flat colours: the design was "
                         "picked out from its background by contrast, and light and shadow of one colour were joined "
                         "into one thread. Check the shapes; flat artwork gives cleaner edges.")
        lab, pal, (w_mm, h_mm) = read_picture(lab0, pal0, width_mm, height_mm, EDGE_INK[0])
    # stage 2: artwork on the working grid -> stitches
    if thread_colours:                           # snap detected colours to the client's thread list
        tc = [tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for h in thread_colours]
        remap = [min(range(len(tc)), key=lambda j: sum((a - b) ** 2 for a, b in zip(tc[j], c))) for c in pal]
        VECTOR["remap"] = remap
        new = np.full_like(lab, BG)
        for i, j in enumerate(remap):
            new[lab == i] = j
        lab, pal = new, tc
    target = lab.copy()                          # the artwork exactly as drawn, for the match report
    lab = clean_tails(lab, len(pal), pal)
    PAGE[0] = lab == BG

    ground_of, fill_colour, hosts_mask = {}, set(), [None]    # ground label -> its record from find_grounds
    thr = lambda ci: ground_of[ci]["colour"] if ci in ground_of else ci      # the thread a label is stitched in

    flecks = [np.zeros(lab.shape, bool)]             # the flecks the last analysis left out (see fleck)

    def analyse_all(fillable=None):
        out, left = {}, []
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
                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour, left)
                if c:
                    out[ci] = c
        flecks[0] = paste(lab.shape, left)
        return out

    too_small = ("At %.1f x %.1f mm nothing in this artwork is large enough to stitch. Sizes are in millimetres: "
                 "for 5 cm enter 50, for 5 inches enter 127." % (w_mm, h_mm))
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
        # ... and a thread that also has a border last of the others, so that it is threaded once for both
        border_threads = {thr(ci) for ci, _ in borders}
        lines = sorted(lines, key=lambda p: (p[0] in ground_threads, thr(p[0]) in border_threads, area(p)))
        last = thr(lines[-1][0]) if lines else None
        seq = solids + lines + sorted(borders, key=lambda p: (thr(p[0]) != last, area(p)))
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
    # The order is rebuilt after the holes are filled, and it can differ from the order the decision was made on (the
    # wolf: black ran under navy fur that the rebuilt order stitches BEFORE the black, burying it). So: decide, rebuild,
    # and if a fill now runs under a piece stitched before it, decide again on the rebuilt order (at most 3 rounds).
    for _round in range(3):
        first = {}
        for n, (ci, _) in enumerate(passes):
            first.setdefault(ci, n)
        prev = passes
        comps = analyse_all(lambda ci, gone=flecks[0]: gone | paste(lab.shape, [x for _, c in prev[first.get(ci, len(prev)) + 1:] for x in c]))
        comps = {ci: c for ci, c in comps.items() if ci in outline}
        passes = build_passes(comps)
        buried = 0
        for n, (ci, c) in enumerate(passes):
            before = paste(lab.shape, [x for _, cc in passes[:n] for x in cc])
            for x in c:
                over = x["m"] & (lab[x["sl"]] != ci) & (lab[x["sl"]] != BG) & before[x["sl"]]
                buried += int(over.sum())
        if buried <= 0.5 * PPM ** 2:                 # under half a mm2 of earlier stitching lies under a later fill
            break
    else:
        # Three rounds and a fill still runs over stitching. The holes of a colour are decided for its FIRST pass; a
        # colour with a second, later pass (solid shapes early, line work last) has that line work filled over details
        # stitched in between (the duck: the black face outline, stitched last, over the whites of the eyes). So the
        # rule is held piece by piece: a covered patch that is stitched before the piece is opened again.
        passes, opened = reopen_buried(passes, lab, [thr(i) for i in range(len(pal))])
        for n in range(len(passes) - 1, 0, -1):      # a pass that emptied leaves its neighbours side by side: one pass
            (ca, a), (cb, b) = passes[n - 1], passes[n]
            if thr(ca) == thr(cb) and (ca in ground_of) == (cb in ground_of):
                passes[n - 1:n + 1] = [(ca, a + b)]
        for ci in dict.fromkeys(ci for ci, _, _ in opened):      # and the worksheet says so
            under = dict.fromkeys(colour_name(pal[cj]) for cc, cjs, _ in opened if cc == ci for cj in cjs)
            notes.append("Details kept: %s runs round the %s details that are stitched before it (%.1f mm2), not over them."
                         % (colour_name(pal[ci]), " and ".join(under), sum(a for cc, _, a in opened if cc == ci)))
    if not passes:
        raise SystemExit(too_small)

    # Base layer, as a digitizer would lay it: when one light colour makes up most of the design,
    # fill the whole silhouette with it in one go and stitch everything else on top.
    base = passes[0][0]
    if (base_fill and len(passes) > 1 and not outline[base] and lum(pal[base]) > 40
            and total[base] >= 0.40 * design.sum() / PPM ** 2):
        own = ndi.binary_fill_holes(lab == base) & design     # its own outline with what lies inside it, not the
        whole = dict(m=own, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,   # whole design
                     area=own.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
        passes[0] = (base, [whole])                  # the base covers this colour's own shapes and thin lines
        passes = [passes[0]] + [(ci, [x for x in c if not (ci == base and x["stroke"] and not x.get("outer"))])
                                for ci, c in passes[1:]]
        passes = [(ci, c) for ci, c in passes if c]
        notes.append("Base layer: %s fills its own outline; the other colours inside it are stitched on top."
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
    sequence, seq_ci, pos, seq_tags = [], [], None, []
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
        e0 = len(ELEMENTS)
        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx, same=lab == ci)
        blocks, pos = order_items(items, pos)
        own = pmask[n]
        thin = [x for x in pcomps if x.get("small")]
        if thin:                                     # small lettering is a line along each letter, not a cover
            own = own & ~paste(lab.shape, thin)
        if ctx is not None and any(x.get("whole") for x in pcomps):
            # letters on a ground: a travel run would lie on top of a finished letter or across the
            # ground, in plain view. Only the ground's own thread stitched later may hide one.
            own = own & ~ctx["letters"]
            cover = cover & ctx["dark"]
        blocks = link_blocks([b for b in blocks if len(b) > 1], own, cover)
        if not blocks:
            continue
        blocks, tags = tag_blocks([c for c in (clean_block(b) for b in blocks) if len(c) > 1])   # no one-point blocks, no stitch over SPLIT_LEN
        if not blocks:
            continue
        for rec in ELEMENTS[e0:]:
            rec.update(seq=len(sequence), label=ci, thread=thr(ci))
        sequence.append((pal[ci], name, blocks))
        seq_ci.append(thr(ci))
        seq_tags.append(tags)
        if DEBUG:
            print("  %-11s pieces %3d -> blocks %3d" % (name, len(items), len(blocks)), file=sys.stderr)

    if not sequence:
        raise SystemExit(too_small)
    if ctx is not None and ctx.get("letter_count"):
        flat = ctx.get("letter_flat", 0)
        notes.append("Lettering: %d of %d letters on the ground are stitched as satin columns that turn with the strokes%s. "
                     "Not yet sewn: check the joins and tips." % (ctx["letter_count"] - flat, ctx["letter_count"],
                     "; %d that the columns could not cover cleanly stay a flat fill (review these)" % flat if flat else ""))
    centre = (lab.shape[1] / PPM / 2, lab.shape[0] / PPM / 2)
    pat = build_pattern(sequence, centre)
    # the stitch plan itself, so any format can be exported later without running the pipeline again
    Path(str(out) + "_stitches.json").write_text(json.dumps({
        "centre": [float(centre[0]), float(centre[1])],
        "colours": [{"rgb": [int(v) for v in rgb], "name": name,
                     "blocks": [[[round(float(x), 2), round(float(y), 2)] for x, y in b] for b in blocks]}
                    for rgb, name, blocks in sequence]}))
    fmt = machine_format(machine)
    files = []
    for f in dict.fromkeys(["dst", fmt]):
        pe.write(pat, str(out) + "." + f)
        files.append(out.name + "." + f)
    render_preview(pat, [s[0] for s in sequence], str(out) + "_preview.png")
    match = match_report(target, sequence, seq_ci, pal, str(out) + "_match.png")
    elements, outline_acc = element_report(target, sequence, seq_ci, seq_tags, pal, thr, fab)
    Path(str(out) + "_elements.json").write_text(json.dumps(dict(centre=[float(centre[0]), float(centre[1])],
                                                                 elements=elements, tags=seq_tags, stages=list(STAGES))))

    cmds = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
    ext = pat.bounds()
    per_colour, n = [], 0
    for rgbc, name, blocks in sequence:
        per_colour.append(dict(order=len(per_colour) + 1, name=name, hex="#%02x%02x%02x" % tuple(rgbc),
                               stitches=sum(len(b) + 6 for b in blocks)))
    sheet = dict(source=str(image), placement=placement, fabric=fabric, machine=machine, software=software,
                 files=files, width_mm=round((ext[2] - ext[0]) / 10, 1), height_mm=round((ext[3] - ext[1]) / 10, 1),
                 stitches=cmds.count(pe.STITCH), colour_changes=cmds.count(pe.COLOR_CHANGE),
                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match, outline_accuracy=outline_acc,
                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings), decisions=list(DECISIONS))
    Path(str(out) + "_worksheet.json").write_text(json.dumps(sheet, indent=2))
    return sheet


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Auto-digitize a logo image into an embroidery file")
    ap.add_argument("image", help="logo as PNG/JPG/WEBP, or the client's own vector file (SVG)")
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
