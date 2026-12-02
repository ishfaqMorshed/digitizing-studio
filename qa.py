#!/usr/bin/env python3
"""Companion scorer for bench.py: the acceptance numbers the benchmark table does not give.

    python qa.py --run out/bench/<name> [--only saints,bull]      prints tables, writes <run>/qa.json

It reads ONLY what a bench run (bench.py or bench_holdout.py) leaves in its --out folder
(<case>_stitches.json, <case>.dst, metrics.json) together with bench_ref/ (case lists, frozen
reference vectors, frozen reference reader). It never imports the engine under test and needs no
instrumented output, so an engine cannot move these numbers by changing its own report code.

Per case it reports ten things (all design-independent: no letters, palette indices or names are
hard-coded; colours are whatever the frozen reference vector holds):

  1 own thread on top   per artwork colour: share of its area whose top thread is that colour,
                        and the area of that thread lying on other colours
  2 thin detail         artwork narrower than 1.0 mm: share covered by its own thread, and into how
                        many separate fragments it was stitched
  3 enclosed regions    holes of 1-40 mm2 inside another colour (letter counters, pupils, ...):
                        stitched area / drawn area, worst five, share within +/-20 %
  4 shape erosion       regions of 15 mm2 or more: share of the area lost to other threads
  5 sharp tips          drawn points whose thread stops more than 0.5 mm short
  6 connectors          exposed run thread away from its own artwork colour (mm), blocks of 12
                        stitches or fewer, jumps left untrimmed
  7 pull overshoot      satin stitch length against drawn width, per side, by drawn-width bin
                        (method of diag/lead/hand_pull.py), next to the hand-digitized file
  8 stitch directions   how many distinct stitch directions each artwork region shows on top
  9 real thread cuts    trims + colour changes, a trim directly before a colour change counted once
 10 size                stitched size against the ordered size

Two simulations are used and every number says which one it comes from:
  * "pass sim"   = bench.simulate, the benchmark's own top-thread map (one layer per colour pass);
  * "stitch sim" = every satin/fill stitch drawn in sewing order at thread width, so that order
                   inside a pass counts (needed for connectors and for visible stitch direction).
Neither models thread pull, push or loft. Unless --no-pulled is given, numbers 1, 3 and 4 are also
given on a "pulled" pass sim in which every satin stitch is shortened at both ends by the pull the
hand-digitized file compensates for (0.13 mm on pique, scaled by the reference fabric table).
The raw simulation scores pull compensation as error; the pulled one scores its absence as error.
NOTHING HERE HAS BEEN SEWN: the pulled figures are a model, not a measurement.

Positions are (x, y) in mm from the top-left corner of the artwork, y downwards, as in the
benchmark pictures.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pyembroidery as pe
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent
REF = ROOT / "bench_ref"
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402  (the benchmark's simulation and module loader; not the engine under test)

QA_VERSION = 1
TOL = bench.TOL                 # mm; same edge tolerance as the benchmark (0.3)

# --- 2 thin detail
THIN_MM = 1.0                   # brief: "regions thinner than 1.0 mm"
THIN_MIN_LEN_MM = 2.0           # diag/keylines/kl_measure.py: shorter thin pieces are corner slivers of thick shapes
THIN_MIN_AREA_MM2 = 0.3         # diag/keylines/kl_measure.py: same purpose
THIN_FRAG_MIN_MM2 = 0.05        # 13 pixels at 16 px/mm; smaller covered specks are raster noise, not fragments
THIN_MIN_COLOUR_MM2 = 2.0       # a colour with less thin detail than this has no line work to report
THIN_GUARD_PX = 2               # diag/keylines/kl_measure.py: the thick part is grown 2 px so its rim is not called thin
# --- 3 enclosed regions
ENCLOSED_MIN_MM2, ENCLOSED_MAX_MM2 = 1.0, 40.0   # brief: "enclosed artwork region of 1-40 square mm"
ENCLOSED_RING_SHARE = 0.80      # four fifths of the boundary is one other colour (keylines under THIN_MM ignored)
ENCLOSED_MIN_RING = 0.30        # if under 30 % of the boundary is left after ignoring keylines, the keylines are the boundary
ENCLOSED_MARGIN_MM = 0.75       # search zone round the drawn hole; half the 1.5 mm of diag/lettering/lettershape.py,
#                                 so a neighbouring ground across a 1 mm stem is not counted as the counter
ENCLOSED_OK = 0.20              # brief: "share within +/-20%"
ENCLOSED_RING_PX = 2            # the boundary is judged on the 2 pixels (0.125 mm) round the region
ENCLOSED_CLOSED_UP = 0.5        # stitched at under half its drawn area, a hole reads as closed up
# --- 4 shape erosion
EROSION_MIN_MM2 = 15.0          # brief: "every artwork region of 15 square mm or more"
EROSION_FLAG_PCT = 8.0          # plan package 4 acceptance: "no letter loses more than 8% of its area"
EROSION_MAX_THIN_SHARE = 0.5    # a region that is mostly thin detail is line work, scored by number 2 instead
# --- 5 sharp tips (all from diag/review/tips.py, which this ports)
TIP_SHORT_MM = 0.5              # brief: "tips that end more than 0.5 mm short"
TIP_VERY_SHORT_MM = 1.0         # second threshold reported by tips.py
TIP_MIN_AREA_MM2 = 2.0          # shapes under 2 mm2 have no tips worth measuring
TIP_SPUR_MM = 1.0               # skeleton twigs under 1 mm are pruned
TIP_MIN_BRANCH_MM = 2.0         # the branch that ends in the tip is at least 2 mm long
TIP_END_HW_MM = 0.45            # half-width at the skeleton end: the shape really comes to a point
TIP_WIDEN = 1.6                 # 2 mm back from the end the shape is at least 1.6x wider
# --- 6 connectors
SMALL_BLOCK = 12                # brief: "blocks of 12 stitches or fewer" (needle points, as diag/keylines/blocks_stats.py)
RUN_SAMPLE_MM = 0.1             # run stitches are sampled every 0.1 mm (bench raster is 0.0625 mm)
EXPOSED_STRETCH_MM = 0.5        # an exposed stretch this long is listed (diag/sequencing/exposure.py)
THREAD_MM = 0.5                 # stitch sim line width: 0.4 mm thread + the gap bench.simulate closes between rows
JUMP_FLAG_MM = 2.0              # an untrimmed jump longer than this leaves a thread the operator must cut
# --- 7 pull
PULL_BINS = [(0.3, 0.7), (0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5), (4.5, 7.0)]  # hand_pull.py
PULL_MIN_N = 15                 # hand_pull.py: fewer stitches in a bin are not reported
PULL_RAY_MM = 8.0               # hand_pull.py: drawn width is searched this far each way
SATIN_DENSE_MAX_MM = 0.65       # top satin advances 0.38-0.48 mm per stitch pair, zigzag underlay 0.85 mm or more
PULL_SYMMETRY = 2.0             # drawn extent either side of the stitch midpoint differs by at most 2x: at a junction
PULL_SYMMETRY_SLACK_MM = 0.15   #   one ray runs off along a branch (diag/scorer/explore_pull.py: keeps 94 % of the hand file)
PULL_MIXED_MM = 0.3             # quartiles further apart than this (the benchmark tolerance) flag a mixed bin
HAND_DST = ROOT / "samples" / "manual_bull" / "bull_manual.dst"
HAND_CASE = dict(vector="bull", width_mm=67.0, fabric="pique")   # the hand file is the bull at 67 mm on pique
HAND_PULL_MM = 0.13             # diag/lead/hand_pull.py: hand file overshoot per side, flat across widths
# --- 8 stitch directions
DIR_MIN_AREA_MM2 = 4.0          # smaller regions hold too few stitches for a direction count
DIR_MAX_AREA_MM2 = 150.0        # larger regions are grounds / outline networks; listed separately
DIR_WINDOW_DEG = 45             # directions closer than this are one direction (a 0.6 mm satin zigzags +/-18 degrees)
DIR_MIN_SHARE = 0.10            # a direction counts when it shows on a tenth of the region's own thread
DIR_MIN_COVER = 0.50            # regions with under half their area in own thread are not judged
# --- pulled simulation
MIN_PULLED_STITCH_MM = 0.2      # a satin stitch is never shortened below this
# --- stitch types
COVER_WINDOW = 60               # stitches searched either way for a neighbouring row: two tatami rows of 120 mm
COVER_PARALLEL = 0.9            # |cos| of the angle between neighbouring rows (analyze_dst.py's "straight" limit)
COVER_LAT_MIN_MM = 0.1          # closer than this is the same line sewn twice (double / bean run), not a row beside it
COVER_LAT_MAX_MM = 0.7          # satin and tatami rows lie 0.2-0.5 mm apart; underlay rows (0.85 mm and up) do not cover
ZIGZAG_REVERSE = -0.75          # analyze_dst.py: cos of the turn at both ends of a satin stitch is below this
ZIGZAG_MIN_MM = 0.5             # analyze_dst.py: shorter reversing stitches are tie-offs, not satin


# ----------------------------------------------------------------- inputs

def load_cases():
    cases = {}
    for f in ("cases.json", "cases_holdout.json"):
        p = REF / f
        if p.exists():
            for c in json.loads(p.read_text()):
                cases.setdefault(c["name"], c)
    return cases


def fabric_of(case, ref):
    a = case.get("args", {})
    return a.get("fabric") or ref.PLACEMENT_FABRIC.get((a.get("placement") or "").lower(), "twill")


def expected_pull(fabric, ref):
    """Model pull per side for the pulled simulation: the hand file's 0.13 mm on pique, scaled to
    other fabrics by the frozen reference engine's own fabric table. Provisional until sewn."""
    f = ref.FABRICS
    return round(HAND_PULL_MM * f.get(fabric, f["pique"])["pull"] / f["pique"]["pull"], 3)


def classify(pts):
    """Stitch types of one block: 0 run, 1 satin (zigzag), 2 fill (other covering stitches).

    A stitch COVERS when parallel stitches of the same block lie beside it at row distance ON BOTH
    SIDES (the satin stitches two before and two after, or the tatami rows above and below), or on
    one side when that neighbour is itself covered on both (the first and last row of an area).
    Anything else is a run, whatever its length: a travel, an underlay run, an outline run, a
    double run (two threads side by side are a line, not an area) or a bean run. Satin is the
    covering zigzag, by the rule of analyze_dst.classify that diag/lead/hand_pull.py used: it
    reverses at both ends."""
    v = np.diff(pts, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    n = len(L)
    kind = np.zeros(n, np.int8)
    if n < 3:
        return kind, L
    u = v / np.maximum(L, 1e-9)[:, None]
    mid = (pts[:-1] + pts[1:]) / 2
    live = L > 1e-6
    left, right = np.zeros(n, bool), np.zeros(n, bool)
    pairs = []
    for s in range(1, min(COVER_WINDOW, n - 1) + 1):
        ua, ub = u[:n - s], u[s:]
        d = mid[s:] - mid[:n - s]
        par = np.abs(np.sum(ua * ub, axis=1)) >= COVER_PARALLEL
        la = ua[:, 0] * d[:, 1] - ua[:, 1] * d[:, 0]              # where the later stitch lies, seen from the earlier
        lb = -(ub[:, 0] * d[:, 1] - ub[:, 1] * d[:, 0])           # where the earlier lies, seen from the later
        ok = (par & (np.abs(la) >= COVER_LAT_MIN_MM) & (np.abs(la) <= COVER_LAT_MAX_MM) & live[:n - s] & live[s:]
              & (np.abs(np.sum(d * ua, axis=1)) <= (L[:n - s] + L[s:]) / 2))
        if ok.any():
            left[:n - s] |= ok & (la > 0)
            right[:n - s] |= ok & (la < 0)
            left[s:] |= ok & (lb > 0)
            right[s:] |= ok & (lb < 0)
            pairs.append((s, ok))
    cover = left & right
    edge = np.zeros(n, bool)
    for s, ok in pairs:
        edge[:n - s] |= ok & cover[s:]
        edge[s:] |= ok & cover[:n - s]
    cover |= edge
    dot = np.sum(u[:-1] * u[1:], axis=1)
    rev = np.concatenate([dot < ZIGZAG_REVERSE, [False]])
    rev_before = np.concatenate([[False], dot < ZIGZAG_REVERSE])
    kind[cover] = 2
    kind[cover & rev & rev_before & (L > ZIGZAG_MIN_MM)] = 1
    return kind, L


class Plan:
    """All stitches of a stitch plan in sewing order, in the reference raster's mm frame."""

    def __init__(self, seq, shift, pal):
        A, B, K, C, PS, BL, D = [], [], [], [], [], [], []
        self.block_sizes, self.block_colour = [], []
        bid = 0
        for pi, c in enumerate(seq):
            ci = bench.nearest(pal, c["rgb"])
            for b in c["blocks"]:
                pts = np.asarray(b, float) + shift
                self.block_sizes.append(len(pts))
                self.block_colour.append(ci)
                if len(pts) >= 2:
                    kind, L = classify(pts)
                    dense = np.zeros(len(L), bool)
                    if len(pts) >= 4:                # advance of the same-side needle points round each stitch
                        adv = np.hypot(*(pts[2:] - pts[:-2]).T)
                        dense[1:-1] = (adv[:-1] <= SATIN_DENSE_MAX_MM) & (adv[1:] <= SATIN_DENSE_MAX_MM)
                    A.append(pts[:-1]); B.append(pts[1:]); K.append(kind); D.append(dense)
                    C.append(np.full(len(L), ci)); PS.append(np.full(len(L), pi)); BL.append(np.full(len(L), bid))
                bid += 1
        cat = lambda x, dt: np.concatenate(x).astype(dt) if x else np.zeros((0,), dt)
        self.a = np.concatenate(A) if A else np.zeros((0, 2))
        self.b = np.concatenate(B) if B else np.zeros((0, 2))
        self.kind, self.col, self.pas, self.block = cat(K, np.int8), cat(C, np.int32), cat(PS, np.int32), cat(BL, np.int32)
        self.dense = cat(D, bool)
        d = self.b - self.a
        self.len = np.hypot(d[:, 0], d[:, 1])
        self.ang = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180).astype(np.int32) % 180


def stitch_sim(shape, plan, ppm):
    """Stitch sim: index of the last satin/fill stitch laid over every pixel (-1 = none)."""
    seqmap = np.full(shape, -1, np.int32)
    th = max(1, int(round(THREAD_MM * ppm)))
    a = np.round(plan.a * ppm).astype(np.int32)
    b = np.round(plan.b * ppm).astype(np.int32)
    for i in np.nonzero(plan.kind > 0)[0]:
        cv2.line(seqmap, (int(a[i, 0]), int(a[i, 1])), (int(b[i, 0]), int(b[i, 1])), int(i), thickness=th)
    return seqmap


def pulled_sequence(seq, pull):
    """Copy of the stitch plan with every satin stitch shortened by `pull` mm at both ends."""
    out = []
    for c in seq:
        blocks = []
        for b in c["blocks"]:
            pts = np.asarray(b, float)
            if len(pts) >= 3:
                kind, L = classify(pts)
                new = pts.copy()
                for i in range(len(pts)):
                    move = np.zeros(2)
                    for j, other in ((i - 1, i - 1), (i, i + 1)):       # stitch j joins point i to `other`
                        if 0 <= j < len(L) and kind[j] == 1 and L[j] > 1e-6:
                            s = min(pull, max(0.0, (L[j] - MIN_PULLED_STITCH_MM) / 2))
                            move += (pts[other] - pts[i]) / L[j] * s
                    n = np.hypot(*move)
                    if n > pull:                                     # a reversal point moves inward by `pull`, not 2x
                        move *= pull / n
                    new[i] = pts[i] + move
                pts = new
            blocks.append(pts.tolist())
        out.append(dict(c, blocks=blocks))
    return out


def components(mask):
    cc, n = ndi.label(mask)
    return cc, n, ndi.find_objects(cc)


def pad_slice(sl, shape, pad):
    return tuple(slice(max(0, s.start - pad), min(d, s.stop + pad)) for s, d in zip(sl, shape))


def hexname(ref, rgb):
    return "#%02x%02x%02x %s" % (int(rgb[0]), int(rgb[1]), int(rgb[2]), ref.colour_name(rgb))


# ----------------------------------------------------------------- the ten numbers

def own_on_top(lab, top, pal, ppm, ref):
    rows = []
    design = lab != -1
    for k, rgb in enumerate(pal):
        t = lab == k
        a = float(t.sum())
        if a == 0:
            continue
        thread = top == k
        rows.append(dict(colour=hexname(ref, rgb), drawn_mm2=round(a / ppm ** 2, 1),
                         own_on_top_pct=round(100 * float((t & thread).sum()) / a, 1),
                         other_on_top_pct=round(100 * float((t & ~thread & (top != -1)).sum()) / a, 1),
                         bare_pct=round(100 * float((t & (top == -1)).sum()) / a, 2),
                         thread_on_other_colours_mm2=round(float((thread & ~t & design).sum()) / ppm ** 2, 1),
                         thread_outside_design_mm2=round(float((thread & ~design).sum()) / ppm ** 2, 1)))
    return rows


def thin_masks(lab, pal, ppm):
    """Per colour: (raw thin mask = not reached by a THIN_MM disc, kept thin detail)."""
    r = int(round(THIN_MM / 2 * ppm))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    out = {}
    for k in range(len(pal)):
        m = lab == k
        if not m.any():
            continue
        opened = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, ker)
        raw = m & ~(opened > 0)
        thin = m & ~(cv2.dilate(opened, np.ones((2 * THIN_GUARD_PX + 1,) * 2, np.uint8)) > 0)
        lb, n = ndi.label(thin, structure=np.ones((3, 3)))
        keep = np.zeros_like(thin)
        for j, sl in enumerate(ndi.find_objects(lb), 1):
            p = lb[sl] == j
            if np.hypot(*p.shape) >= THIN_MIN_LEN_MM * ppm and p.sum() >= THIN_MIN_AREA_MM2 * ppm ** 2:
                keep[sl] |= p
        out[k] = (raw, keep)
    return out


def thin_detail(lab, top, pal, ppm, ref, thin):
    """Recall of thin detail and how broken it is. A fragment is a connected patch of thin detail
    with its own thread on top; breaks = fragments minus the drawn pieces that got any fragment."""
    rows, tot_a, tot_c = [], 0, 0
    s8 = np.ones((3, 3))
    for k, (_, keep) in thin.items():
        a = int(keep.sum())
        if a < THIN_MIN_COLOUR_MM2 * ppm ** 2:
            continue
        cov = keep & (top == k)
        lb, n = ndi.label(cov, structure=s8)
        sizes = np.asarray(ndi.sum(cov, lb, range(1, n + 1))) if n else np.zeros(0)
        real = np.nonzero(sizes >= THIN_FRAG_MIN_MM2 * ppm ** 2)[0] + 1
        plb, pieces = ndi.label(keep, structure=s8)
        hit = np.unique(plb[np.isin(lb, real)]) if len(real) else np.zeros(0, int)
        on = top[keep]
        instead = {("bare" if j < 0 else hexname(ref, pal[j])): round(100 * float((on == j).mean()), 1)
                   for j in np.unique(on) if j != k}
        rows.append(dict(colour=hexname(ref, pal[k]), thin_mm2=round(a / ppm ** 2, 1),
                         recall_pct=round(100 * float(cov.sum()) / a, 1), drawn_pieces=int(pieces),
                         pieces_with_no_thread=int(pieces - len(hit)), stitched_fragments=int(len(real)),
                         breaks=int(len(real) - len(hit)), on_top_instead_pct=instead))
        tot_a += a
        tot_c += int(cov.sum())
    return dict(colours=rows, all_thin_mm2=round(tot_a / ppm ** 2, 1),
                all_recall_pct=round(100 * tot_c / tot_a, 1) if tot_a else None,
                all_fragments=sum(r["stitched_fragments"] for r in rows),
                all_drawn_pieces=sum(r["drawn_pieces"] for r in rows),
                all_pieces_with_no_thread=sum(r["pieces_with_no_thread"] for r in rows),
                all_breaks=sum(r["breaks"] for r in rows))


def enclosed_regions(lab, pal, ppm, ref, thin, origin):
    """Holes of 1-40 mm2 inside another colour, found on the artwork only."""
    thin_all = np.zeros(lab.shape, bool)
    for raw, _ in thin.values():
        thin_all |= raw
    found = []
    h, w = lab.shape
    for k in range(-1, len(pal)):
        cc, n, objs = components(lab == k)
        if not n:
            continue
        areas = ndi.sum(lab == k, cc, range(1, n + 1)) / ppm ** 2
        for j in range(n):
            if not (ENCLOSED_MIN_MM2 <= areas[j] <= ENCLOSED_MAX_MM2):
                continue
            sl = pad_slice(objs[j], lab.shape, int(ENCLOSED_MARGIN_MM * ppm) + 4)
            m = cc[sl] == j + 1
            if 2 * ndi.distance_transform_edt(m).max() / ppm < THIN_MM:      # a line, not a region
                continue
            ring = ndi.binary_dilation(m, iterations=ENCLOSED_RING_PX) & ~m
            valid = ring & ~thin_all[sl]
            if valid.sum() < ENCLOSED_MIN_RING * ring.sum():         # bordered by keylines only: judge on those
                valid = ring
            vals, cnt = np.unique(lab[sl][valid], return_counts=True)
            b = int(vals[cnt.argmax()])
            if b == -1 or cnt.max() < ENCLOSED_RING_SHARE * cnt.sum():
                continue
            ys, xs = np.nonzero(m)
            found.append(dict(k=k, inside=b, sl=sl, m=m, area=float(areas[j]),
                              x=round((xs.mean() + sl[1].start) / ppm - origin[0], 1),
                              y=round((ys.mean() + sl[0].start) / ppm - origin[1], 1)))
    return found


def enclosed_scores(found, lab, top, pal, ppm, ref):
    rows = []
    it = int(round(ENCLOSED_MARGIN_MM * ppm))
    for f in found:
        sl, m, k = f["sl"], f["m"], f["k"]
        zone = ndi.binary_dilation(m, iterations=it)
        cand = (top[sl] == k) & zone & ~((lab[sl] == k) & ~m)       # not other drawn regions of the same colour
        lb, n = ndi.label(cand)
        ids = np.unique(lb[m & cand])
        ids = ids[ids > 0]
        st = float(np.isin(lb, ids).sum()) / ppm ** 2 if len(ids) else 0.0
        rows.append(dict(colour="fabric" if k < 0 else hexname(ref, pal[k]), inside=hexname(ref, pal[f["inside"]]),
                         x_mm=f["x"], y_mm=f["y"], drawn_mm2=round(f["area"], 1), stitched_mm2=round(st, 1),
                         ratio=round(st / f["area"], 2)))
    ok = [r for r in rows if abs(r["ratio"] - 1) <= ENCLOSED_OK]
    worst = sorted(rows, key=lambda r: -abs(math.log(max(r["ratio"], 0.01))))[:5]
    return dict(count=len(rows), within_20pct=len(ok),
                within_20pct_share=round(100 * len(ok) / len(rows), 1) if rows else None,
                closed_up=sum(1 for r in rows if r["ratio"] < ENCLOSED_CLOSED_UP), worst=worst, all=rows)


def erosion(lab, top, depth, pal, ppm, ref, origin, thin):
    """Regions of EROSION_MIN_MM2 or more that are shapes, not line work: a region with more than
    half its area in thin detail (number 2) is left to that number."""
    rows = []
    for k in range(len(pal)):
        cc, n, objs = components(lab == k)
        if not n:
            continue
        areas = ndi.sum(lab == k, cc, range(1, n + 1))
        for j in range(n):
            if areas[j] < EROSION_MIN_MM2 * ppm ** 2:
                continue
            sl = objs[j]
            m = cc[sl] == j + 1
            if k in thin and (m & thin[k][0][sl]).sum() > EROSION_MAX_THIN_SHARE * areas[j]:
                continue
            t = top[sl]
            lost = m & (t != k) & (t != -1)
            ys, xs = np.nonzero(m)
            rows.append(dict(colour=hexname(ref, pal[k]), x_mm=round((xs.mean() + sl[1].start) / ppm - origin[0], 1),
                             y_mm=round((ys.mean() + sl[0].start) / ppm - origin[1], 1),
                             area_mm2=round(float(areas[j]) / ppm ** 2, 1),
                             lost_pct=round(100 * float(lost.sum()) / areas[j], 1),
                             lost_beyond_tol_pct=round(100 * float((lost & (depth[sl] > TOL)).sum()) / areas[j], 1),
                             bare_pct=round(100 * float((m & (t == -1)).sum()) / areas[j], 1)))
    rows.sort(key=lambda r: -r["lost_pct"])
    return dict(regions=len(rows), over_8pct=sum(1 for r in rows if r["lost_pct"] > EROSION_FLAG_PCT),
                median_lost_pct=round(float(np.median([r["lost_pct"] for r in rows])), 1) if rows else None,
                worst=rows[:5], all=rows)


def find_tips(lab, pal, ppm, ref):
    """Sharp points of the artwork (port of diag/review/tips.py). -> list of (row, col, colour)."""
    out = []
    P = ppm
    for k in range(len(pal)):
        m = lab == k
        if not m.any():
            continue
        dt = ndi.distance_transform_edt(m)
        cc, n = ndi.label(m, structure=np.ones((3, 3)))
        for j, sl in enumerate(ndi.find_objects(cc), 1):
            sl = tuple(slice(max(0, a.start - 2), a.stop + 2) for a in sl)
            mm = cc[sl] == j
            if mm.sum() < TIP_MIN_AREA_MM2 * P * P:
                continue
            d = dt[sl] * mm
            br = ref.skeleton_branches(mm, d, TIP_SPUR_MM * P)
            deg = {}
            for u, v, p in br:
                deg[u] = deg.get(u, 0) + 1
                deg[v] = deg.get(v, 0) + 1
            back = int(TIP_MIN_BRANCH_MM * P)
            for u, v, p in br:
                for end, path in ((u, p), (v, p[::-1])):
                    if deg[end] != 1 or len(path) < back:
                        continue
                    r0 = d[path[0]] / P
                    r1 = d[path[min(len(path) - 1, back)]] / P
                    if r0 > TIP_END_HW_MM or r1 < TIP_WIDEN * r0:
                        continue
                    a = np.array(path[0], float)
                    b = np.array(path[min(len(path) - 1, P // 2)], float)
                    dirv = (a - b) / max(np.linalg.norm(a - b), 1e-9)
                    tip = a.copy()
                    for s in range(1, 4 * P):                        # walk on to the edge of the shape
                        q = np.round(a + dirv * s).astype(int)
                        if not (0 <= q[0] < mm.shape[0] and 0 <= q[1] < mm.shape[1]) or not mm[q[0], q[1]]:
                            break
                        tip = a + dirv * s
                    out.append((tip[0] + sl[0].start, tip[1] + sl[1].start, k))
    return out


def tip_scores(tips, top, pal, ppm, ref, origin):
    by, allsf, worst = {}, [], []
    for k in sorted({t[2] for t in tips}):
        dist = ndi.distance_transform_edt(top != k) / ppm
        pts = [t for t in tips if t[2] == k]
        sf = np.array([dist[min(top.shape[0] - 1, int(round(y))), min(top.shape[1] - 1, int(round(x)))] for y, x, _ in pts])
        allsf.extend(sf.tolist())
        by[hexname(ref, pal[k])] = dict(tips=len(sf), short_over_0p5=int((sf > TIP_SHORT_MM).sum()),
                                         short_over_1p0=int((sf > TIP_VERY_SHORT_MM).sum()),
                                         median_short_mm=round(float(np.median(sf)), 2))
        worst += [(float(s), hexname(ref, pal[k]), round(x / ppm - origin[0], 1), round(y / ppm - origin[1], 1))
                  for s, (y, x, _) in zip(sf, pts)]
    a = np.array(allsf) if allsf else np.zeros(0)
    worst.sort(reverse=True)
    return dict(tips=int(len(a)), short_over_0p5=int((a > TIP_SHORT_MM).sum()),
                short_over_0p5_pct=round(100 * float((a > TIP_SHORT_MM).mean()), 1) if len(a) else None,
                short_over_1p0=int((a > TIP_VERY_SHORT_MM).sum()), by_colour=by,
                worst=[dict(short_mm=round(s, 2), colour=c, x_mm=x, y_mm=y) for s, c, x, y in worst[:5]])


def connectors(lab, plan, seqmap, pal, ppm, ref, origin):
    """Exposed run thread: run stitches that are the top thread, lie on another colour's thread or
    on bare fabric, and are more than TOL away from artwork of their own colour. Stitch sim."""
    h, w = lab.shape
    col_of = np.concatenate([plan.col, [-1]])                        # index -1 -> no thread
    under_col = col_of[seqmap]
    far = {}
    runs = np.nonzero(plan.kind == 0)[0]
    total_run = float(plan.len[runs].sum())
    exposed, stretches, per_colour = 0.0, [], {}
    cur = None                                                       # an exposed stretch being followed
    for i in runs:
        L = plan.len[i]
        if L < 1e-6:
            continue
        k = int(plan.col[i])
        if k not in far:
            far[k] = ndi.distance_transform_edt(lab != k) / ppm > TOL
        n = max(1, int(round(L / RUN_SAMPLE_MM)))
        t = (np.arange(n) + 0.5) / n
        x = plan.a[i, 0] + (plan.b[i, 0] - plan.a[i, 0]) * t
        y = plan.a[i, 1] + (plan.b[i, 1] - plan.a[i, 1]) * t
        ix = np.clip(np.round(x * ppm).astype(int), 0, w - 1)
        iy = np.clip(np.round(y * ppm).astype(int), 0, h - 1)
        ex = (seqmap[iy, ix] < i) & (under_col[iy, ix] != k) & far[k][iy, ix]
        step = L / n
        for j in np.nonzero(ex)[0]:
            joined = cur is not None and cur["block"] == plan.block[i] and (
                cur["last"] == (i, j - 1) or (j == 0 and cur["last"] == (i - 1, cur["n_last"] - 1)))
            if not joined:                                           # a new exposed stretch starts here
                if cur is not None:
                    stretches.append(cur)
                cur = dict(block=int(plan.block[i]), mm=0.0, x=float(x[j]), y=float(y[j]), k=k)
            cur["mm"] += step
            cur["last"], cur["n_last"] = (i, int(j)), n
        e = float(ex.sum()) * step
        exposed += e
        if e:
            per_colour[k] = per_colour.get(k, 0.0) + e
    if cur is not None:
        stretches.append(cur)
    long = sorted([s for s in stretches if s["mm"] >= EXPOSED_STRETCH_MM], key=lambda s: -s["mm"])
    small = [n for n in plan.block_sizes if n <= SMALL_BLOCK]
    small_by = {}
    for n, k in zip(plan.block_sizes, plan.block_colour):
        if n <= SMALL_BLOCK:
            small_by[hexname(ref, pal[k])] = small_by.get(hexname(ref, pal[k]), 0) + 1
    return dict(run_thread_mm=round(total_run, 1), exposed_mm=round(exposed, 1),
                exposed_by_thread={hexname(ref, pal[k]): round(v, 1) for k, v in sorted(per_colour.items())},
                exposed_stretches_over_0p5mm=len(long),
                longest_exposed_mm=round(long[0]["mm"], 1) if long else 0.0,
                worst=[dict(mm=round(s["mm"], 1), thread=hexname(ref, pal[s["k"]]), x_mm=round(s["x"] - origin[0], 1),
                            y_mm=round(s["y"] - origin[1], 1)) for s in long[:5]],
                blocks=len(plan.block_sizes), small_blocks=len(small), small_blocks_by_thread=small_by)


def pull_rows(lab, a, b, col, ppm):
    """Per stitch (drawn width, stitch length) for satin stitches whose midpoint lies on artwork of
    colour `col[i]` (or of any colour where col[i] is None/-2): hand_pull.py's measurement."""
    if len(a) == 0:
        return np.zeros((0, 2)), 0
    h, w = lab.shape
    d = b - a
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / np.maximum(L, 1e-9)[:, None]
    mid = (a + b) / 2
    px = np.round(mid * ppm).astype(int)
    ok = (px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] >= 0) & (px[:, 1] < h)
    k = np.full(len(a), -1)
    k[ok] = lab[px[ok, 1], px[ok, 0]]
    ok &= k >= 0
    if col is not None:
        ok &= k == col
    t = np.arange(0, int(PULL_RAY_MM * ppm * 2)) * 0.5 / ppm
    ext = np.zeros((len(a), 2))
    good = ok.copy()
    for s, sgn in enumerate((1.0, -1.0)):
        qx = np.round((mid[:, None, 0] + sgn * u[:, None, 0] * t) * ppm).astype(int)
        qy = np.round((mid[:, None, 1] + sgn * u[:, None, 1] * t) * ppm).astype(int)
        inb = (qx >= 0) & (qx < w) & (qy >= 0) & (qy < h)
        inside = np.zeros(qx.shape, bool)
        inside[inb] = lab[qy[inb], qx[inb]] == np.broadcast_to(k[:, None], qx.shape)[inb]
        first = np.argmax(~inside, axis=1)
        good &= (~inside).any(axis=1)
        ext[:, s] = t[first]
    drawn = ext[:, 0] + ext[:, 1]
    sym = np.maximum(ext[:, 0], ext[:, 1]) <= PULL_SYMMETRY * np.minimum(ext[:, 0], ext[:, 1]) + PULL_SYMMETRY_SLACK_MM
    return np.stack([drawn[good & sym], L[good & sym]], axis=1), int((good & ~sym).sum())


def pull_table(measured):
    r, dropped = measured
    bins = []
    for lo, hi in PULL_BINS:
        s = r[(r[:, 0] >= lo) & (r[:, 0] < hi)]
        row = dict(drawn_mm="%.1f-%.1f" % (lo, hi), n=int(len(s)))
        if len(s) >= PULL_MIN_N:
            over = (s[:, 1] - s[:, 0]) / 2
            p25, p50, p75 = np.percentile(over, [25, 50, 75])
            row.update(stitched_median_mm=round(float(np.median(s[:, 1])), 2), over_p25=round(float(p25), 2),
                       over_median=round(float(p50), 2), over_p75=round(float(p75), 2))
        bins.append(row)
    med = [x["over_median"] for x in bins if "over_median" in x]
    return dict(satin_stitches=int(len(r)), dropped_at_junctions=dropped, bins=bins,
                median_range_mm=round(max(med) - min(med), 2) if med else None)


def pull_from_plan(lab, plan, ppm):
    sel = (plan.kind == 1) & plan.dense
    return pull_table(pull_rows(lab, plan.a[sel], plan.b[sel], plan.col[sel], ppm))


def pull_from_dst(path, lab, ppm):
    """Same measurement on a bare DST (no thread colours, no centre): aligned by the centre of its
    bounds on the centre of the artwork, colour = whatever artwork lies under the stitch midpoint."""
    p = pe.read(str(path))
    ys, xs = np.where(lab != -1)
    cx, cy = (xs.min() + xs.max()) / 2 / ppm, (ys.min() + ys.max()) / 2 / ppm
    bb = p.bounds()
    off = np.array([cx - (bb[0] + bb[2]) / 20, cy - (bb[1] + bb[3]) / 20])
    A, B = [], []
    seg = []

    def flush():
        if len(seg) >= 4:
            pts = np.array(seg) + off
            kind, L = classify(pts)
            adv = np.hypot(*(pts[2:] - pts[:-2]).T)
            dense = np.zeros(len(L), bool)
            dense[1:-1] = (adv[:-1] <= SATIN_DENSE_MAX_MM) & (adv[1:] <= SATIN_DENSE_MAX_MM)
            sel = (kind == 1) & dense
            A.append(pts[:-1][sel]); B.append(pts[1:][sel])
    for x, y, c in p.stitches:
        if c & pe.COMMAND_MASK == pe.STITCH:
            seg.append((x / 10, y / 10))
        else:
            flush()
            seg = [(x / 10, y / 10)] if c & pe.COMMAND_MASK == pe.JUMP else []
    flush()
    if not A:
        return pull_table((np.zeros((0, 2)), 0))
    return pull_table(pull_rows(lab, np.concatenate(A), np.concatenate(B), None, ppm))


def directions(lab, plan, seqmap, pal, ppm, ref, origin):
    """Distinct stitch directions visible on top inside each artwork region. Stitch sim.
    Over the pixels of a region whose top covering thread is the region's own colour, take the
    directions of that thread (0-179 degrees). Directions = how many DIR_WINDOW_DEG-wide windows are
    needed, each holding at least DIR_MIN_SHARE of those pixels (at most 180 / DIR_WINDOW_DEG = 4).
    One tatami angle gives 1; a column that turns, a fan or a patchwork gives more. main_share is
    the share in the fullest window: near 1.0 means one clean direction."""
    col_of = np.concatenate([plan.col, [-1]])
    ang_of = np.concatenate([plan.ang, [0]])
    rows, large = [], []
    half = DIR_WINDOW_DEG // 2
    for k in range(len(pal)):
        cc, n, objs = components(lab == k)
        if not n:
            continue
        areas = ndi.sum(lab == k, cc, range(1, n + 1)) / ppm ** 2
        for j in range(n):
            if areas[j] < DIR_MIN_AREA_MM2:
                continue
            sl = objs[j]
            m = cc[sl] == j + 1
            sm = seqmap[sl]
            own = m & (col_of[sm] == k)
            if own.sum() < DIR_MIN_COVER * m.sum():
                continue
            hist = np.bincount(ang_of[sm[own]], minlength=180).astype(float)
            tot = hist.sum()
            ext = np.concatenate([hist, hist, hist])
            cs = np.concatenate([[0], np.cumsum(ext)])
            shares = []
            for _ in range(180 // DIR_WINDOW_DEG):
                win = cs[180 - half + DIR_WINDOW_DEG:360 - half + DIR_WINDOW_DEG] - cs[180 - half:360 - half]
                c = int(np.argmax(win))                              # window centred on c degrees
                if win[c] < DIR_MIN_SHARE * tot:
                    break
                shares.append((round(float(win[c] / tot), 2), c))
                idx = np.arange(c - half, c - half + DIR_WINDOW_DEG) % 180
                hist[idx] = 0
                ext = np.concatenate([hist, hist, hist])
                cs = np.concatenate([[0], np.cumsum(ext)])
            ys, xs = np.nonzero(m)
            row = dict(colour=hexname(ref, pal[k]), x_mm=round((xs.mean() + sl[1].start) / ppm - origin[0], 1),
                       y_mm=round((ys.mean() + sl[0].start) / ppm - origin[1], 1), area_mm2=round(float(areas[j]), 1),
                       directions=len(shares), main_share=shares[0][0] if shares else 0.0,
                       angles_deg=[c for _, c in shares])
            (rows if areas[j] <= DIR_MAX_AREA_MM2 else large).append(row)
    counts = {}
    for r in rows:
        counts[str(r["directions"])] = counts.get(str(r["directions"]), 0) + 1
    worst = sorted(rows, key=lambda r: (-r["directions"], r["main_share"]))[:5]
    return dict(regions=len(rows), by_count=dict(sorted(counts.items())),
                one_direction_pct=round(100 * counts.get("1", 0) / len(rows), 1) if rows else None,
                three_or_more=sum(1 for r in rows if r["directions"] >= 3),
                mean_directions=round(float(np.mean([r["directions"] for r in rows])), 2) if rows else None,
                worst=worst, large_regions=large, all=rows)


def dst_cuts(path):
    """Real thread cuts: every stretch of sewing that ends in a trim, colour change, stop or the end
    of the file is one cut. A trim followed directly by a colour change is therefore one cut."""
    p = pe.read(str(path))
    cuts = trims = cc = trims_before_cc = 0
    sewn, last_cmd, prev = False, None, None
    jump_mm, long_jumps, pending = 0.0, 0, 0.0
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            if pending > 0:                                          # travelled without sewing and without a cut
                jump_mm += pending
                long_jumps += pending > JUMP_FLAG_MM
            pending, sewn = 0.0, True
        elif c == pe.JUMP:
            if sewn and prev is not None:
                pending += math.hypot(x - prev[0], y - prev[1]) / 10
        elif c in (pe.TRIM, pe.COLOR_CHANGE, pe.STOP, pe.END):
            trims += c == pe.TRIM
            if c in (pe.COLOR_CHANGE, pe.STOP):
                cc += 1
                trims_before_cc += last_cmd == pe.TRIM
            cuts += sewn
            sewn, pending = False, 0.0
        if c != pe.JUMP:
            last_cmd = c
        prev = (x, y)
    b = p.bounds()
    return dict(real_cuts=int(cuts), trims=int(trims), colour_changes=int(cc), trims_before_colour_change=int(trims_before_cc),
                untrimmed_jump_mm=round(jump_mm, 1), untrimmed_jumps_over_2mm=int(long_jumps),
                width_mm=round((b[2] - b[0]) / 10, 1), height_mm=round((b[3] - b[1]) / 10, 1))


# ----------------------------------------------------------------- one case

def score_case(case, run, ref, pulled=True):
    ppm = ref.PPM
    name = case["name"]
    vec = REF / (case.get("vector", name) + "_vector.svg")
    lab, pal, size = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    data = json.loads((run / (name + "_stitches.json")).read_text())
    seq = data["colours"]
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, seq, shift, pal, ppm)             # pass sim
    plan = Plan(seq, shift, pal)
    seqmap = stitch_sim(lab.shape, plan, ppm)                          # stitch sim
    ys, xs = np.where(lab != -1)
    origin = (xs.min() / ppm, ys.min() / ppm)                          # positions are mm from the artwork's top-left
    edges = np.zeros(lab.shape, bool)
    edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edges[1:] |= lab[1:] != lab[:-1]
    depth = ndi.distance_transform_edt(~edges) / ppm
    thin = thin_masks(lab, pal, ppm)
    found = enclosed_regions(lab, pal, ppm, ref, thin, origin)
    fabric = fabric_of(case, ref)
    out = dict(vector=vec.name, fabric=fabric, palette=[hexname(ref, c) for c in pal])
    out["own_on_top"] = own_on_top(lab, top, pal, ppm, ref)
    out["thin_detail"] = thin_detail(lab, top, pal, ppm, ref, thin)
    out["enclosed"] = enclosed_scores(found, lab, top, pal, ppm, ref)
    out["erosion"] = erosion(lab, top, depth, pal, ppm, ref, origin, thin)
    out["tips"] = tip_scores(find_tips(lab, pal, ppm, ref), top, pal, ppm, ref, origin)
    out["connectors"] = connectors(lab, plan, seqmap, pal, ppm, ref, origin)
    out["pull"] = pull_from_plan(lab, plan, ppm)
    out["directions"] = directions(lab, plan, seqmap, pal, ppm, ref, origin)
    dst = run / (name + ".dst")
    cuts = dst_cuts(dst)
    out["cuts"] = {k: cuts[k] for k in ("real_cuts", "trims", "colour_changes", "trims_before_colour_change",
                                         "untrimmed_jump_mm", "untrimmed_jumps_over_2mm")}
    out["connectors"].update(untrimmed_jump_mm=cuts["untrimmed_jump_mm"], untrimmed_jumps_over_2mm=cuts["untrimmed_jumps_over_2mm"])
    ow, oh = float(size[0]), float(size[1])
    out["size"] = dict(ordered_width_mm=round(ow, 1), ordered_height_mm=round(oh, 1),
                       stitched_width_mm=cuts["width_mm"], stitched_height_mm=cuts["height_mm"],
                       width_over_mm=round(cuts["width_mm"] - ow, 1), height_over_mm=round(cuts["height_mm"] - oh, 1),
                       asked=dict(width_mm=case.get("width_mm"), height_mm=case.get("height_mm")))
    cov_col = np.concatenate([plan.col, [-1]])[seqmap]
    deep = (lab != -1) & (depth > TOL)                                 # the two sims should agree away from edges
    out["sim_agreement_pct"] = round(100 * float((cov_col == top)[deep].mean()), 1)
    if pulled:
        pmm = expected_pull(fabric, ref)
        ptop = bench.simulate(lab.shape, pulled_sequence(seq, pmm), shift, pal, ppm)
        out["pulled"] = dict(pull_per_side_mm=pmm, own_on_top=own_on_top(lab, ptop, pal, ppm, ref),
                             enclosed=enclosed_scores(found, lab, ptop, pal, ppm, ref),
                             erosion=erosion(lab, ptop, depth, pal, ppm, ref, origin, thin),
                             bare_fabric_pct=round(100 * float(((lab != -1) & (ptop == -1)).sum()) / float((lab != -1).sum()), 2))
    return out


def hand_reference(ref):
    """Pull table of the hand-digitized bull, measured exactly as an engine's DST would be."""
    vec = REF / (HAND_CASE["vector"] + "_vector.svg")
    if not HAND_DST.exists() or not vec.exists():
        return None
    lab, pal, _ = ref.read_svg(vec, HAND_CASE["width_mm"], None, set())
    out = pull_from_dst(HAND_DST, lab, ref.PPM)
    out.update(file=str(HAND_DST.relative_to(ROOT)), fabric=HAND_CASE["fabric"], cuts=dst_cuts(HAND_DST))
    return out


# ----------------------------------------------------------------- printing

def fmt(v, spec="%s"):
    return "-" if v is None else spec % v


def print_case(name, q, bm, hand):
    print("\n" + "=" * 118)
    head = "%s   (%s, fabric %s)" % (name, q["vector"], q["fabric"])
    if bm:
        head += "   bench: within %.2f  exact %.2f  bare %.2f  stitches %d" % (
            bm.get("match_within_tol_pct", 0), bm.get("exact_match_pct", 0), bm.get("bare_fabric_pct", 0), bm.get("stitches", 0))
    print(head)
    print("=" * 118)
    pl = q.get("pulled")
    print(" 1 OWN THREAD ON TOP (pass sim%s)" % ("; 'pulled' = satin shortened %.2f mm per end, a model" % pl["pull_per_side_mm"] if pl else ""))
    print("   %-22s %9s %8s %8s %7s %12s %10s%s" % ("artwork colour", "drawn mm2", "own %", "other %", "bare %", "on others mm2",
                                                    "spill mm2", "   own % pulled" if pl else ""))
    for i, r in enumerate(q["own_on_top"]):
        print("   %-22s %9.1f %8.1f %8.1f %7.2f %12.1f %10.1f%s" % (
            r["colour"], r["drawn_mm2"], r["own_on_top_pct"], r["other_on_top_pct"], r["bare_pct"],
            r["thread_on_other_colours_mm2"], r["thread_outside_design_mm2"],
            "   %12.1f" % pl["own_on_top"][i]["own_on_top_pct"] if pl else ""))
    t = q["thin_detail"]
    print(" 2 THIN DETAIL under %.1f mm (pass sim): all colours %s mm2, recall %s %%, %d drawn pieces (%d with no thread) -> "
          "%d stitched fragments (%d breaks)" % (THIN_MM, t["all_thin_mm2"], fmt(t["all_recall_pct"]), t["all_drawn_pieces"],
                                                t["all_pieces_with_no_thread"], t["all_fragments"], t["all_breaks"]))
    for r in t["colours"]:
        inst = ", ".join("%s %.0f%%" % (k, v) for k, v in sorted(r["on_top_instead_pct"].items(), key=lambda kv: -kv[1])[:3])
        print("   %-22s %7.1f mm2  recall %5.1f %%  pieces %3d (no thread: %2d)  fragments %3d (breaks %2d)   instead: %s" % (
            r["colour"], r["thin_mm2"], r["recall_pct"], r["drawn_pieces"], r["pieces_with_no_thread"], r["stitched_fragments"],
            r["breaks"], inst))
    e = q["enclosed"]
    print(" 3 ENCLOSED REGIONS %g-%g mm2 (pass sim): %d found, within +/-20 %%: %d (%s %%), closed up (under half): %d%s" % (
        ENCLOSED_MIN_MM2, ENCLOSED_MAX_MM2, e["count"], e["within_20pct"], fmt(e["within_20pct_share"]), e["closed_up"],
        "   | pulled: within +/-20 %%: %d (%s %%)" % (pl["enclosed"]["within_20pct"], fmt(pl["enclosed"]["within_20pct_share"])) if pl else ""))
    for r in e["worst"]:
        print("   worst: %-16s in %-16s at (%5.1f,%5.1f)  drawn %5.1f mm2 -> stitched %5.1f mm2  ratio %.2f" % (
            r["colour"], r["inside"], r["x_mm"], r["y_mm"], r["drawn_mm2"], r["stitched_mm2"], r["ratio"]))
    s = q["erosion"]
    print(" 4 SHAPE EROSION, regions of %g mm2 or more (pass sim): %d regions, median lost %s %%, over %g %%: %d%s" % (
        EROSION_MIN_MM2, s["regions"], fmt(s["median_lost_pct"]), EROSION_FLAG_PCT, s["over_8pct"],
        "   | pulled: median %s %%, over %g %%: %d" % (fmt(pl["erosion"]["median_lost_pct"]), EROSION_FLAG_PCT, pl["erosion"]["over_8pct"]) if pl else ""))
    for r in s["worst"]:
        print("   worst: %-22s at (%5.1f,%5.1f)  %6.1f mm2  lost %5.1f %%  (beyond %.1f mm from its edge: %4.1f %%)  bare %4.1f %%" % (
            r["colour"], r["x_mm"], r["y_mm"], r["area_mm2"], r["lost_pct"], TOL, r["lost_beyond_tol_pct"], r["bare_pct"]))
    tp = q["tips"]
    print(" 5 SHARP TIPS (pass sim): %d drawn, short by more than %.1f mm: %d (%s %%), by more than %.1f mm: %d" % (
        tp["tips"], TIP_SHORT_MM, tp["short_over_0p5"], fmt(tp["short_over_0p5_pct"]), TIP_VERY_SHORT_MM, tp["short_over_1p0"]))
    print("   " + "; ".join("%s %d/%d" % (k, v["short_over_0p5"], v["tips"]) for k, v in tp["by_colour"].items()))
    c = q["connectors"]
    print(" 6 CONNECTORS (stitch sim): exposed run thread %.1f mm in %d stretches of %.1f mm or more (longest %.1f mm); "
          "run thread in all %.0f mm" % (c["exposed_mm"], c["exposed_stretches_over_0p5mm"], EXPOSED_STRETCH_MM,
                                         c["longest_exposed_mm"], c["run_thread_mm"]))
    print("   blocks %d, of %d stitches or fewer: %d %s; untrimmed jumps %.1f mm (%d over %g mm)" % (
        c["blocks"], SMALL_BLOCK, c["small_blocks"], json.dumps(c["small_blocks_by_thread"]) if c["small_blocks"] else "",
        c["untrimmed_jump_mm"], c["untrimmed_jumps_over_2mm"], JUMP_FLAG_MM))
    p = q["pull"]
    print(" 7 PULL OVERSHOOT per side, top satin stitches (%d measured): median by drawn width; spread of medians %s mm" % (
        p["satin_stitches"], fmt(p["median_range_mm"])))
    print("   %-18s" % "drawn width mm" + "".join("%10s" % b["drawn_mm"] for b in p["bins"]))
    cell = lambda b: ("%+.2f%s" % (b["over_median"], "*" if b["over_p75"] - b["over_p25"] > PULL_MIXED_MM else "")) if "over_median" in b else "n=%d" % b["n"]
    print("   %-18s" % "this run" + "".join("%10s" % cell(b) for b in p["bins"]))
    print("   %-18s" % "  stitches" + "".join("%10d" % b["n"] for b in p["bins"]))
    if hand:
        print("   %-18s" % "hand file (pique)" + "".join("%10s" % cell(b) for b in hand["bins"]))
    if any("over_median" in b and b["over_p75"] - b["over_p25"] > PULL_MIXED_MM for b in p["bins"] + (hand["bins"] if hand else [])):
        print("   * quartiles more than %.1f mm apart: the bin mixes two kinds of stitch, read the quartiles in qa.json" % PULL_MIXED_MM)
    d = q["directions"]
    print(" 8 STITCH DIRECTIONS on top, regions %g-%g mm2 (stitch sim): %d regions, one direction %s %%, by count %s, three or more: %d" % (
        DIR_MIN_AREA_MM2, DIR_MAX_AREA_MM2, d["regions"], fmt(d["one_direction_pct"]), json.dumps(d["by_count"]), d["three_or_more"]))
    for r in d["worst"][:5]:
        if r["directions"] >= 2:
            print("   most: %-22s at (%5.1f,%5.1f)  %6.1f mm2  %d directions %s, main one %.0f %%" % (
                r["colour"], r["x_mm"], r["y_mm"], r["area_mm2"], r["directions"], r["angles_deg"], 100 * r["main_share"]))
    k = q["cuts"]
    print(" 9 REAL THREAD CUTS: %d  (= %d trims + %d colour changes - %d trims directly before a colour change%s)" % (
        k["real_cuts"], k["trims"], k["colour_changes"], k["trims_before_colour_change"],
        "" if k["real_cuts"] == k["trims"] + k["colour_changes"] - k["trims_before_colour_change"] else ", + end of file"))
    z = q["size"]
    print("10 SIZE: ordered %.1f x %.1f mm, stitched %.1f x %.1f mm (%+.1f / %+.1f mm)" % (
        z["ordered_width_mm"], z["ordered_height_mm"], z["stitched_width_mm"], z["stitched_height_mm"], z["width_over_mm"], z["height_over_mm"]))


SUMMARY = [("own%min", lambda q: min(r["own_on_top_pct"] for r in q["own_on_top"])),
           ("thin%", lambda q: q["thin_detail"]["all_recall_pct"]),
           ("frags", lambda q: q["thin_detail"]["all_fragments"]),
           ("encl", lambda q: q["enclosed"]["count"]),
           ("encl20%", lambda q: q["enclosed"]["within_20pct_share"]),
           ("erode>8", lambda q: q["erosion"]["over_8pct"]),
           ("tips%", lambda q: q["tips"]["short_over_0p5_pct"]),
           ("expos_mm", lambda q: q["connectors"]["exposed_mm"]),
           ("blk<=12", lambda q: q["connectors"]["small_blocks"]),
           ("pull1-1.2", lambda q: q["pull"]["bins"][2].get("over_median")),
           ("pull2-3", lambda q: q["pull"]["bins"][5].get("over_median")),
           ("dirs>=3", lambda q: q["directions"]["three_or_more"]),
           ("cuts", lambda q: q["cuts"]["real_cuts"]),
           ("jump_mm", lambda q: q["cuts"]["untrimmed_jump_mm"]),
           ("w_over", lambda q: q["size"]["width_over_mm"]),
           ("h_over", lambda q: q["size"]["height_over_mm"])]


def print_summary(results):
    print("\n%-14s" % "case" + "".join("%-10s" % n for n, _ in SUMMARY))
    for name, q in results.items():
        if "error" in q:
            print("%-14sERROR %s" % (name, q["error"]))
            continue
        print("%-14s" % name + "".join("%-10s" % fmt(f(q)) for _, f in SUMMARY))
    print("columns: lowest own-thread-on-top % of any colour | thin-detail recall % | stitched fragments of thin detail | "
          "enclosed regions | % of those within +/-20 % | shapes >=15 mm2 losing over 8 % | % of sharp tips over 0.5 mm short | "
          "exposed connector mm | blocks of <=12 stitches | pull overshoot per side at drawn 1.0-1.2 and 2.0-3.0 mm | "
          "regions with 3+ stitch directions | real thread cuts | mm of jumps left untrimmed | stitched minus ordered width, height mm")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="folder written by bench.py / bench_holdout.py --out")
    ap.add_argument("--only", default="", help="comma-separated case names")
    ap.add_argument("--no-pulled", action="store_true", help="skip the pulled simulation")
    ap.add_argument("--quiet", action="store_true", help="summary table only")
    a = ap.parse_args()
    run = Path(a.run).resolve()
    ref = bench.load_module(REF / "digitize.py", "digitize_ref")
    cases = load_cases()
    bm = json.loads((run / "metrics.json").read_text()) if (run / "metrics.json").exists() else {}
    only = {x for x in a.only.split(",") if x}
    names = [n for n in cases if (run / (n + "_stitches.json")).exists() or n in bm]
    names = [n for n in names if not only or n in only]
    if not names:
        raise SystemExit("No known case found in %s" % run)
    hand = hand_reference(ref)
    results = {}
    for n in names:
        if "error" in bm.get(n, {}) or not (run / (n + "_stitches.json")).exists():
            results[n] = dict(error=bm.get(n, {}).get("error", "no stitch plan in the run folder"))
            continue
        try:
            results[n] = score_case(cases[n], run, ref, not a.no_pulled)
        except Exception as e:                                       # a broken output scores as a failure, not a stop
            results[n] = dict(error="%s: %s" % (type(e).__name__, e))
            continue
        if not a.quiet:
            print_case(n, results[n], bm.get(n), hand if cases[n].get("vector", n) == HAND_CASE["vector"] else None)
    print_summary(results)
    if hand:
        print("\nhand file %s (pique): pull overshoot per side by drawn width: %s; real thread cuts %d" % (
            hand["file"], "  ".join("%s %s" % (b["drawn_mm"], ("%+.2f" % b["over_median"]) if "over_median" in b else "n=%d" % b["n"])
                                    for b in hand["bins"]), hand["cuts"]["real_cuts"]))
    print("Nothing here has been sewn; every figure is from simulation.")
    prev = {}
    if (run / "qa.json").exists() and only:                          # --only updates the cases it ran, keeps the rest
        try:
            prev = json.loads((run / "qa.json").read_text()).get("cases", {})
        except ValueError:
            prev = {}
    prev.update(results)
    (run / "qa.json").write_text(json.dumps(dict(qa_version=QA_VERSION, run=str(run), hand_reference=hand, cases=prev), indent=1))


if __name__ == "__main__":
    main()
